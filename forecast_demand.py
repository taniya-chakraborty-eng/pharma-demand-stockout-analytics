"""
Author: Taniya Chakraborty
Phase 4: weekly demand forecast for the 8 ATC drug classes, with an honest backtest.

What it does
1. Adds daily units up to WEEKLY units (Monday-start weeks). The first week (starts 30 Dec 2013,
   only 4 days of data) and the last week (starts 7 Oct 2019, only 2 days) are partial, so both are dropped.
   That leaves 300 full weeks (6 Jan 2014 - 30 Sep 2019).
2. Backtest on the last 52 weeks, "rolling origin": stand at 13 points in time, 4 weeks apart, use only the
   weeks before that point, and forecast the next 4 weeks. Every one of the last 52 weeks is forecast exactly once,
   1-4 weeks ahead - the same way a pharmacy would use a 4-week forecast to place orders.
3. Compares 3 models per class:
     a) Seasonal naive  - next week = the same week last year (the baseline every model must beat).
     b) Holt-Winters    - exponential smoothing with a damped additive trend and additive yearly seasonality (52 weeks),
                          fitted by least squares (the default optimiser often stopped early with a warning).
     c) SARIMA(1,0,1)x(0,1,1,52) - small fixed order. Its parameters are estimated once on the data before the
        test year and then re-used at each origin with the newly arrived weeks (refitting at all 13 origins would take
        about 4 minutes; Holt-Winters is fast enough to refit at every origin).
4. Error metrics: MAE (average units off per week) and WAPE = sum|actual - forecast| / sum(actual) x 100.
   WAPE is used instead of MAPE because some weeks have very few units, and MAPE divides by each week's actual.
5. Picks the model with the lowest WAPE for each class, refits it on all 300 weeks and forecasts the next 4 weeks
   with an 80% interval:
     - SARIMA: the interval from statsmodels (get_forecast().conf_int(alpha=0.2)).
     - Holt-Winters and seasonal naive: empirical - the 10th and 90th percentile of that model's 52 backtest
       errors are added to the forecast ("80% of past errors were this size or smaller").
   Units cannot be negative, so forecasts and lower bounds are clipped at 0.

Input : cleaned_data/fact_daily_sales.csv           (from phase2_clean_eda.py)
Output: forecast_outputs/weekly_actuals.csv, backtest_metrics.csv, forecast_next_4_weeks.csv
        dashboard_preview/forecast_overview.png, docs/forecast_accuracy.png

Run:  python forecast_demand.py      (after phase2_clean_eda.py; about 30 seconds)
"""
import time
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from statsmodels.tools.sm_exceptions import ConvergenceWarning, EstimationWarning
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

ROOT = Path(__file__).resolve().parent
CLEAN, OUT = ROOT / "cleaned_data", ROOT / "forecast_outputs"
PREVIEW, DOCS = ROOT / "dashboard_preview", ROOT / "docs"
for d in (OUT, PREVIEW, DOCS):
    d.mkdir(exist_ok=True)

SEASON = 52       # weeks in a year
TEST_WEEKS = 52   # backtest on the last year
HORIZON = 4       # forecast 4 weeks ahead
NAVY, RED, GREY, GREEN, LIGHT = "#1F3864", "#C53030", "#A0AEC0", "#2F855A", "#C9D3E6"
MODELS = ["Seasonal naive", "Holt-Winters", "SARIMA"]
FOOTER = "Taniya Chakraborty  |  Data: Kaggle 'Pharma sales data' (M. Zdravkovic, CC BY-NC 4.0)"

# Starting values for SARIMA are only a first guess; statsmodels warns when its guess is poor and then
# starts from zeros. That is harmless, so this one warning is hidden. Convergence problems are counted, not hidden.
warnings.filterwarnings("ignore", category=EstimationWarning)


# ------------------------------------------------------------------ 1. weekly series
def load_weekly() -> pd.DataFrame:
    fact = pd.read_csv(CLEAN / "fact_daily_sales.csv", parse_dates=["sale_date"])
    fact["week_start"] = fact["sale_date"].dt.to_period("W-SUN").dt.start_time  # Monday of that week
    weekly = (fact.groupby(["week_start", "atc_code"])
                  .agg(units=("units_sold", "sum"), days=("sale_date", "nunique"))
                  .reset_index())
    full = weekly.groupby("week_start")["days"].min() == 7
    weekly = weekly[weekly["week_start"].isin(full[full].index)]
    dropped = sorted(set(fact["week_start"]) - set(weekly["week_start"]))
    print(f"Weekly series: {weekly['week_start'].nunique()} full weeks "
          f"({weekly['week_start'].min():%d %b %Y} - {weekly['week_start'].max():%d %b %Y}); "
          f"dropped partial weeks starting {', '.join(f'{d:%d %b %Y}' for d in dropped)}")
    return weekly[["atc_code", "week_start", "units"]].sort_values(["atc_code", "week_start"])


# ------------------------------------------------------------------ 2. the three models
def seasonal_naive(train: pd.Series, h: int) -> np.ndarray:
    return train.iloc[-SEASON:-SEASON + h].to_numpy()


def holt_winters(train: pd.Series, h: int) -> np.ndarray:
    try:
        fit = ExponentialSmoothing(train, trend="add", damped_trend=True, seasonal="add",
                                   seasonal_periods=SEASON).fit(method="least_squares")
    except Exception:  # fall back to trend only if the seasonal fit fails
        fit = ExponentialSmoothing(train, trend="add", damped_trend=True).fit(method="least_squares")
    return np.asarray(fit.forecast(h))


def sarima_fit(train: pd.Series):
    model = SARIMAX(train, order=(1, 0, 1), seasonal_order=(0, 1, 1, SEASON))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        res = model.fit(disp=False, maxiter=200)
    converged = not any(issubclass(w.category, ConvergenceWarning) for w in caught)
    return res, converged


def wape(actual, pred) -> float:
    return float(np.abs(actual - pred).sum() / actual.sum() * 100)


# ------------------------------------------------------------------ 3. backtest
def backtest(y: pd.Series):
    """Rolling origin: 13 origins, 4 weeks apart, each forecasting the next 4 weeks."""
    n = len(y)
    origins = range(n - TEST_WEEKS, n, HORIZON)
    sarima_res, ok = sarima_fit(y.iloc[:n - TEST_WEEKS])  # parameters estimated once, before the test year
    preds = {m: [] for m in MODELS}
    for o in origins:
        train = y.iloc[:o]
        preds["Seasonal naive"].append(seasonal_naive(train, HORIZON))
        preds["Holt-Winters"].append(holt_winters(train, HORIZON))
        preds["SARIMA"].append(np.asarray(sarima_res.apply(train).forecast(HORIZON)))  # same parameters, new data
    test = y.iloc[n - TEST_WEEKS:]
    preds = {m: pd.Series(np.clip(np.concatenate(p), 0, None), index=test.index) for m, p in preds.items()}
    return test, preds, ok


# ------------------------------------------------------------------ 4. final forecast
def final_forecast(y: pd.Series, model: str, errors: pd.Series) -> pd.DataFrame:
    future = pd.date_range(y.index[-1] + pd.Timedelta(weeks=1), periods=HORIZON, freq="W-MON")
    if model == "SARIMA":
        res, _ = sarima_fit(y)
        fc = res.get_forecast(HORIZON)
        point = np.asarray(fc.predicted_mean)
        ci = np.asarray(fc.conf_int(alpha=0.2))
        lower, upper = ci[:, 0], ci[:, 1]
    else:
        point = seasonal_naive(y, HORIZON) if model == "Seasonal naive" else holt_winters(y, HORIZON)
        # errors = actual - forecast, so add the 10th / 90th percentile error to the forecast
        lower, upper = point + errors.quantile(0.10), point + errors.quantile(0.90)
    clip = lambda a: np.clip(np.asarray(a, dtype=float), 0, None).round(1)
    return pd.DataFrame({"week_start": future.strftime("%Y-%m-%d"), "forecast_units": clip(point),
                         "lower_80": clip(lower), "upper_80": clip(upper), "model": model})


# ------------------------------------------------------------------ 5. charts
def style(ax):
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.tick_params(labelsize=8)


def plot_overview(weekly, backtests, forecasts, chosen, metrics):
    fig, axes = plt.subplots(2, 4, figsize=(16, 8))
    for ax, atc in zip(axes.flat, sorted(chosen)):
        y = weekly[weekly["atc_code"] == atc].set_index("week_start")["units"].iloc[-78:]
        bt = backtests[atc]
        fc = forecasts[forecasts["atc_code"] == atc]
        fdates = pd.to_datetime(fc["week_start"])
        ax.axvspan(bt.index[0], bt.index[-1], color="#F3F5F9", zorder=0)
        ax.plot(y.index, y.values, color="#222", lw=0.9)
        ax.plot(bt.index, bt.values, color=NAVY, lw=1.6)
        ax.fill_between(fdates, fc["lower_80"], fc["upper_80"], color=LIGHT, lw=0)
        ax.plot(fdates, fc["forecast_units"], color=RED, lw=2, marker="o", ms=3)
        w = metrics[(metrics["atc_code"] == atc) & metrics["chosen"]].iloc[0]
        ax.set_title(f"{atc}  -  {w['model']}, WAPE {w['wape_pct']:.0f}%", loc="left", fontsize=10,
                     weight="bold", color=NAVY)
        ax.set_ylim(bottom=0)
        ax.xaxis.set_major_locator(plt.matplotlib.dates.MonthLocator(bymonth=[1, 7]))
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%b %y"))
        style(ax)
    for ax in axes[:, 0]:
        ax.set_ylabel("Units per week", fontsize=9)
    handles = [Line2D([], [], color="#222", lw=0.9, label="Actual weekly units"),
               Line2D([], [], color=NAVY, lw=1.6, label="Backtest forecast, chosen model (4 weeks ahead)"),
               Patch(facecolor="#F3F5F9", edgecolor="#D6DCE8", label="Backtest year (last 52 weeks)"),
               Line2D([], [], color=RED, lw=2, marker="o", ms=3, label="Next 4 weeks forecast"),
               Patch(color=LIGHT, label="80% interval")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.02, 0.95), ncol=5, frameon=False, fontsize=9)
    fig.suptitle("Weekly demand forecast by ATC class - backtest on the last 52 weeks and next 4 weeks",
                 fontsize=15, weight="bold", color=NAVY, x=0.02, y=0.985, ha="left")
    fig.subplots_adjust(top=0.875, bottom=0.08, left=0.05, right=0.99, hspace=0.32, wspace=0.2)
    fig.text(0.02, 0.02, FOOTER + ". Forecasts clipped at 0 units.", fontsize=8, color="#666")
    fig.savefig(PREVIEW / "forecast_overview.png", dpi=130, bbox_inches="tight")
    plt.close(fig)


def plot_accuracy(metrics):
    order = (metrics[metrics["chosen"]].sort_values("wape_pct")["atc_code"].tolist())
    colors = {"Seasonal naive": GREY, "Holt-Winters": "#5B7DB1", "SARIMA": NAVY}
    fig, ax = plt.subplots(figsize=(11, 5.5))
    width = 0.26
    for i, m in enumerate(MODELS):
        d = metrics[metrics["model"] == m].set_index("atc_code").loc[order]
        x = np.arange(len(order)) + (i - 1) * width
        bars = ax.bar(x, d["wape_pct"], width, color=colors[m], label=m)
        for b, (v, ch) in zip(bars, zip(d["wape_pct"], d["chosen"])):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.6, f"{v:.1f}", ha="center", va="bottom", fontsize=7.5,
                    weight="bold" if ch else "normal", color=RED if ch else "#444")
            if ch:
                b.set_edgecolor(RED)
                b.set_linewidth(1.8)
    ax.set_xticks(np.arange(len(order)), order)
    ax.set_ylabel("WAPE % (lower is better)")
    ax.set_ylim(0, metrics["wape_pct"].max() * 1.12)
    ax.set_title("Forecast error by ATC class - backtest on the last 52 weeks, 4 weeks ahead",
                 loc="left", fontsize=13, weight="bold", color=NAVY)
    handles = [Patch(color=colors[m], label=m) for m in MODELS]
    handles.append(Patch(facecolor="white", edgecolor=RED, linewidth=1.8, label="Chosen model (red outline and label)"))
    ax.legend(handles=handles, frameon=False, fontsize=9, ncol=4, loc="upper left")
    style(ax)
    fig.text(0.01, 0.01, FOOTER + ". WAPE = sum |actual - forecast| / sum actual.", fontsize=8, color="#666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(DOCS / "forecast_accuracy.png", dpi=130, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ main
def main():
    start = time.time()
    weekly = load_weekly()
    weekly.assign(week_start=weekly["week_start"].dt.strftime("%Y-%m-%d"), units=weekly["units"].round(2)) \
          .to_csv(OUT / "weekly_actuals.csv", index=False)

    rows, forecasts, backtests, chosen, not_converged = [], [], {}, {}, []
    tot = {"actual": 0.0, "naive": 0.0, "chosen": 0.0}  # for the all-classes WAPE
    for atc, g in weekly.groupby("atc_code"):
        y = g.set_index("week_start")["units"].asfreq("W-MON")
        test, preds, ok = backtest(y)
        if not ok:
            not_converged.append(atc)
        scores = {m: (wape(test, p), float(np.abs(test - p).mean())) for m, p in preds.items()}
        best = min(scores, key=lambda m: scores[m][0])
        chosen[atc], backtests[atc] = best, preds[best]
        tot["actual"] += test.sum()
        tot["naive"] += np.abs(test - preds["Seasonal naive"]).sum()
        tot["chosen"] += np.abs(test - preds[best]).sum()
        for m, (wp, mae) in scores.items():
            rows.append({"atc_code": atc, "model": m, "wape_pct": round(wp, 1), "mae_units": round(mae, 1),
                         "chosen": m == best})
        forecasts.append(final_forecast(y, best, test - preds[best]).assign(atc_code=atc))
        print(f"  {atc}: done ({time.time() - start:.0f}s)")

    metrics = pd.DataFrame(rows)
    fc = pd.concat(forecasts)[["atc_code", "week_start", "forecast_units", "lower_80", "upper_80", "model"]]
    metrics.to_csv(OUT / "backtest_metrics.csv", index=False)
    fc.to_csv(OUT / "forecast_next_4_weeks.csv", index=False)
    plot_overview(weekly, backtests, fc, chosen, metrics)
    plot_accuracy(metrics)

    # ---- readable summary
    piv = metrics.pivot(index="atc_code", columns="model", values="wape_pct")[MODELS]
    summary = pd.DataFrame({
        "chosen_model": pd.Series(chosen),
        "wape_naive_%": piv["Seasonal naive"],
        "wape_hw_%": piv["Holt-Winters"],
        "wape_sarima_%": piv["SARIMA"],
        "wape_chosen_%": piv.min(axis=1),
        "next_4wk_units": fc.groupby("atc_code")["forecast_units"].sum().round(0),
    })
    summary["vs_naive_pts"] = (summary["wape_chosen_%"] - summary["wape_naive_%"]).round(1)
    print("\nBacktest (last 52 weeks, 4 weeks ahead) - WAPE % by model, and next-4-week forecast")
    print(summary.to_string())

    # overall WAPE across all classes (unit-weighted): chosen model vs seasonal naive
    print(f"\nAll classes together: WAPE {tot['naive'] / tot['actual'] * 100:.1f}% (seasonal naive) -> "
          f"{tot['chosen'] / tot['actual'] * 100:.1f}% (chosen model per class)")
    if not_converged:
        print(f"Note: SARIMA optimiser did not fully converge for {', '.join(not_converged)}.")
    print(f"\nSaved forecast_outputs/*.csv, dashboard_preview/forecast_overview.png, docs/forecast_accuracy.png "
          f"in {time.time() - start:.0f}s")


if __name__ == "__main__":
    main()
