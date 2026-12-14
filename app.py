"""
Author: Taniya Chakraborty

Interactive Streamlit version of the 2-page Power BI dashboard in POWERBI_GUIDE.md
(commercial overview, seasonality and stockout risk), plus a demand-forecast tab and an About tab.
It reads only committed files (cleaned_data/*.csv, sql_outputs/*.csv and, if present,
forecast_outputs/*.csv), so it runs on Streamlit Community Cloud without the pipeline.

Run:  streamlit run app.py
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
CLEAN, SQL = ROOT / "cleaned_data", ROOT / "sql_outputs"
FORECAST = Path(os.environ.get("FORECAST_DIR", ROOT / "forecast_outputs"))
REPO_URL = "https://github.com/taniya-chakraborty-eng/pharma-demand-stockout-analytics"

NAVY, NAVY_LIGHT, GREY, RED, INK, MUTED = "#1F3864", "#8FA3C7", "#A0AEC0", "#C53030", "#1A202C", "#5A6475"
SEASONS = ["Winter", "Spring", "Summer", "Autumn"]

st.set_page_config(page_title="Pharma Demand & Stockout Analytics", page_icon="💊", layout="wide")


# ------------------------------------------------------------------ formatting helpers
def indian(n: float, decimals: int = 0) -> str:
    """Indian digit grouping: 1234567 -> 12,34,567."""
    neg = n < 0
    n = abs(round(n, decimals))
    whole, _, frac = f"{n:.{decimals}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + (f".{frac}" if frac else "")


def rupees(n: float) -> str:
    return f"₹{indian(n)}"


def lakh(n: float, decimals: int = 1) -> str:
    return f"₹{n / 1e5:,.{decimals}f} L"


def money(n: float) -> str:
    """KPI money: lakh for big values, full rupees below ₹1 lakh."""
    return lakh(n) if abs(n) >= 1e5 else rupees(n)


def style(fig: go.Figure, title: str, height: int = 380) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", font=dict(size=15, color=INK)),
        height=height,
        margin=dict(l=8, r=8, t=56, b=8),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Inter, -apple-system, Segoe UI, sans-serif", size=12, color=INK),
        hoverlabel=dict(bgcolor="white", font_size=12, bordercolor="#D6DCE8"),
        showlegend=False,
    )
    fig.update_xaxes(showgrid=False, linecolor="#D6DCE8", tickfont=dict(color=MUTED), title_font=dict(color=MUTED))
    fig.update_yaxes(gridcolor="#EDF0F5", zeroline=False, tickfont=dict(color=MUTED), title_font=dict(color=MUTED))
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False, "responsive": True})


# ------------------------------------------------------------------ data
@st.cache_data
def load_core():
    fact = pd.read_csv(CLEAN / "fact_daily_sales.csv", parse_dates=["sale_date"])
    drug = pd.read_csv(CLEAN / "dim_drug_atc.csv")
    cal = pd.read_csv(CLEAN / "dim_calendar.csv", parse_dates=["sale_date"])
    # Estimated lost revenue, exactly like queries.sql Q4: average units of the 7 days BEFORE the day
    # (per ATC, over the full history) x assumed price, counted only on stockout-flag days.
    fact = fact.sort_values(["atc_code", "sale_date"]).reset_index(drop=True)
    trailing = fact.groupby("atc_code")["units_sold"].transform(
        lambda s: s.shift(1).rolling(7, min_periods=1).mean()
    ).fillna(0)
    fact["est_lost_revenue_inr"] = np.where(fact["is_stockout_flag"] == 1, trailing * fact["unit_price_inr"], 0.0)
    fact = fact.merge(drug[["atc_code", "therapy_area"]], on="atc_code").merge(
        cal[["sale_date", "season", "is_weekend"]], on="sale_date"
    )
    return fact, drug


@st.cache_data
def load_sql():
    return (
        pd.read_csv(SQL / "q6_weekend_lift_and_reorder_point.csv"),
        pd.read_csv(SQL / "q7_abc_xyz_inventory_segmentation.csv"),
    )


@st.cache_data
def load_forecast(folder: str):
    folder = Path(folder)
    names = ["forecast_next_4_weeks.csv", "backtest_metrics.csv", "weekly_actuals.csv"]
    if not all((folder / n).exists() for n in names):
        return None
    fc, metrics, actuals = (pd.read_csv(folder / n) for n in names)
    fc["week_start"] = pd.to_datetime(fc["week_start"])
    actuals["week_start"] = pd.to_datetime(actuals["week_start"])
    return fc, metrics, actuals


fact, drug = load_core()
rop, abc = load_sql()
label = dict(zip(drug["atc_code"], drug["atc_code"] + " · " + drug["therapy_area"]))

# ------------------------------------------------------------------ sidebar filters
st.sidebar.header("Filters")
dmin, dmax = fact["sale_date"].min().date(), fact["sale_date"].max().date()
picked = st.sidebar.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax, format="DD/MM/YYYY")
start, end = (picked if isinstance(picked, (list, tuple)) and len(picked) == 2 else (dmin, dmax))
areas_all = sorted(drug["therapy_area"].unique())
areas = st.sidebar.multiselect("Therapy area", areas_all, placeholder="All therapy areas")
atc_options = sorted(drug.loc[drug["therapy_area"].isin(areas or areas_all), "atc_code"])
atcs = st.sidebar.multiselect("ATC class", atc_options, format_func=lambda c: label[c], placeholder="All ATC classes")
st.sidebar.caption("Empty filter = all. Revenue uses assumed Indian prices (illustrative).")

sel = fact[(fact["sale_date"].dt.date >= start) & (fact["sale_date"].dt.date <= end)]
if areas:
    sel = sel[sel["therapy_area"].isin(areas)]
if atcs:
    sel = sel[sel["atc_code"].isin(atcs)]

# ------------------------------------------------------------------ header
st.markdown(
    f"<h2 style='color:{NAVY};margin-bottom:0'>Retail Pharma Demand & Stockout Analytics</h2>"
    f"<p style='color:{MUTED};margin-top:4px'>One pharmacy · 8 ATC drug classes · daily sales "
    f"{start:%d %b %Y} – {end:%d %b %Y} · by Taniya Chakraborty</p>",
    unsafe_allow_html=True,
)

if sel.empty:
    st.warning("No sales match these filters. Widen the date range or clear a filter.")
    st.stop()

tab1, tab2, tab3, tab4 = st.tabs(["Commercial overview", "Seasonality & stockout risk", "Forecast", "About"])

# ------------------------------------------------------------------ tab 1
with tab1:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total revenue", money(sel["gross_revenue_inr"].sum()), help="Units × assumed Indian price per pack.")
    k2.metric("Units sold", indian(sel["units_sold"].sum()))
    k3.metric(
        "Possible stockout days", indian(sel["is_stockout_flag"].sum()),
        help="Drug-days where a fast-moving class (> 5 units/day) sold 0 after a week averaging ≥ 5/day. A proxy: the data has no stock levels.",
    )
    k4.metric(
        "Est. lost revenue", money(sel["est_lost_revenue_inr"].sum()),
        help="On each stockout-flag day: average units of the 7 days before × assumed price.",
    )

    by_atc = (
        sel.groupby("atc_code", as_index=False)
        .agg(revenue=("gross_revenue_inr", "sum"), units=("units_sold", "sum"))
        .sort_values("revenue", ascending=False)
    )
    by_atc["share"] = 100 * by_atc["revenue"] / by_atc["revenue"].sum()
    by_atc["cum"] = by_atc["share"].cumsum()
    by_atc["label"] = by_atc["atc_code"].map(label)

    c1, c2 = st.columns([1.1, 1])
    with c1:
        fig = go.Figure()
        fig.add_bar(
            x=by_atc["atc_code"], y=by_atc["share"], name="Share of revenue",
            marker=dict(color=[NAVY if c - sh < 80 else NAVY_LIGHT for c, sh in zip(by_atc["cum"], by_atc["share"])],
                        cornerradius=4),
            customdata=np.stack([by_atc["label"], by_atc["revenue"].map(rupees), by_atc["cum"]], axis=-1),
            hovertemplate="<b>%{customdata[0]}</b><br>Revenue %{customdata[1]}<br>Share %{y:.1f}%"
                          "<br>Cumulative %{customdata[2]:.1f}%<extra></extra>",
        )
        fig.add_scatter(
            x=by_atc["atc_code"], y=by_atc["cum"], name="Cumulative share", mode="lines+markers",
            line=dict(color=RED, width=2), marker=dict(size=8), hoverinfo="skip",
        )
        fig.add_hline(y=80, line=dict(color=MUTED, width=1, dash="dot"),
                      annotation_text="80%", annotation_position="top left", annotation_font_color=MUTED)
        style(fig, "Pareto: revenue share by ATC class", 420)
        fig.update_yaxes(range=[0, 105], ticksuffix="%", title="Share of revenue")
        fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.12, x=0))
        show(fig)
    with c2:
        monthly = sel.set_index("sale_date").groupby(pd.Grouper(freq="MS")).agg(
            revenue=("gross_revenue_inr", "sum"), days=("gross_revenue_inr", lambda s: s.index.normalize().nunique())
        )
        full = monthly["days"] == monthly.index.days_in_month
        if full.any():
            monthly = monthly[full]  # drop partial first / last month so the line does not dip
        fig = go.Figure(go.Scatter(
            x=monthly.index, y=monthly["revenue"] / 1e5, mode="lines", line=dict(color=NAVY, width=2),
            customdata=monthly["revenue"].map(rupees),
            hovertemplate="%{x|%b %Y}<br>Revenue %{customdata}<extra></extra>",
        ))
        style(fig, "Monthly revenue (₹ lakh)", 220)
        fig.update_layout(hovermode="x")
        fig.update_yaxes(tickprefix="₹", ticksuffix=" L", tickformat=".1f")
        show(fig)

        area = sel.groupby("therapy_area", as_index=False)["gross_revenue_inr"].sum().sort_values("gross_revenue_inr")
        fig = go.Figure(go.Bar(
            y=area["therapy_area"], x=area["gross_revenue_inr"] / 1e5, orientation="h",
            marker=dict(color=NAVY, cornerradius=4),
            text=area["gross_revenue_inr"].map(lambda v: lakh(v)), textposition="outside", cliponaxis=False,
            customdata=area["gross_revenue_inr"].map(rupees),
            hovertemplate="<b>%{y}</b><br>Revenue %{customdata}<extra></extra>",
        ))
        style(fig, "Revenue by therapy area (₹ lakh)", 220)
        fig.update_xaxes(showticklabels=False, range=[0, area["gross_revenue_inr"].max() / 1e5 * 1.25])
        fig.update_yaxes(showgrid=False)
        show(fig)

# ------------------------------------------------------------------ tab 2
with tab2:
    c1, c2 = st.columns(2)
    with c1:
        base = sel.groupby("atc_code")["units_sold"].mean()
        season = sel.groupby(["atc_code", "season"])["units_sold"].mean().unstack()
        heat = season.div(base, axis=0).reindex(columns=[s for s in SEASONS if s in season.columns])
        heat = heat.loc[heat.max(axis=1).sort_values().index]
        fig = go.Figure(go.Heatmap(
            z=heat.values, x=heat.columns, y=heat.index, zmid=1, zmin=0.5, zmax=1.5,
            colorscale=[[0, "#2B6CB0"], [0.5, "#F2F2F2"], [1, RED]],
            text=np.round(heat.values, 2), texttemplate="%{text:.2f}", textfont=dict(size=12),
            xgap=2, ygap=2, colorbar=dict(title="Index", thickness=10, len=0.8),
            hovertemplate="<b>%{y}</b> in %{x}<br>Surge index %{z:.2f}<extra></extra>",
        ))
        style(fig, "Seasonal surge index (1.00 = normal)", 400)
        fig.update_yaxes(showgrid=False)
        show(fig)
    with c2:
        wk = sel.groupby(["atc_code", "is_weekend"])["units_sold"].mean().unstack()
        if {0, 1} <= set(wk.columns):
            lift = (100 * (wk[1] - wk[0]) / wk[0]).dropna().sort_values()
            fig = go.Figure(go.Bar(
                y=lift.index, x=lift.values, orientation="h",
                marker=dict(color=[NAVY if v >= 0 else GREY for v in lift.values], cornerradius=4),
                text=[f"{v:+.1f}%" for v in lift.values], textposition="outside", cliponaxis=False,
                customdata=np.stack([wk.loc[lift.index, 0], wk.loc[lift.index, 1]], axis=-1),
                hovertemplate="<b>%{y}</b><br>Weekday avg %{customdata[0]:.1f} units/day"
                              "<br>Weekend avg %{customdata[1]:.1f} units/day<br>Lift %{x:+.1f}%<extra></extra>",
            ))
            pad = max(abs(lift).max() * 1.35, 5)
            style(fig, "Weekend lift vs weekdays (units/day)", 400)
            fig.update_xaxes(range=[-pad if lift.min() < 0 else 0, pad], ticksuffix="%", zeroline=True,
                             zerolinecolor="#B8C2D3")
            fig.update_yaxes(showgrid=False)
            show(fig)
        else:
            st.info("Pick a date range that includes both weekdays and weekends to see the weekend lift.")

    so = (
        sel.groupby("atc_code", as_index=False)
        .agg(days=("is_stockout_flag", "sum"), lost=("est_lost_revenue_inr", "sum"))
        .query("days > 0").sort_values("days")
    )
    if so.empty:
        st.info("No possible stockout days in this selection.")
    else:
        fig = go.Figure(go.Bar(
            y=so["atc_code"], x=so["days"], orientation="h", marker=dict(color=RED, cornerradius=4),
            text=[f"{int(d)} days · {rupees(v)} lost" for d, v in zip(so["days"], so["lost"])],
            textposition="auto", insidetextanchor="end", cliponaxis=False,
            insidetextfont=dict(color="white"), outsidetextfont=dict(color=INK),
            customdata=np.stack([so["atc_code"].map(label), so["lost"].map(rupees)], axis=-1),
            hovertemplate="<b>%{customdata[0]}</b><br>Possible stockout days %{x}"
                          "<br>Est. lost revenue %{customdata[1]}<extra></extra>",
        ))
        style(fig, "Possible stockout days by ATC class", 90 + 46 * len(so))
        fig.update_xaxes(range=[0, so["days"].max() * 1.45], title="Drug-days")
        fig.update_yaxes(showgrid=False)
        show(fig)

    st.markdown("##### Inventory policy (full period 2014–2019; not affected by filters)")
    in_sel = sel["atc_code"].unique()
    t = abc[abc["atc_code"].isin(in_sel)][["atc_code", "therapy_area", "abc_class", "xyz_class", "cv", "revenue_inr", "stocking_policy"]].copy()
    t["revenue_inr"] = t["revenue_inr"].map(rupees)
    st.caption("ABC-XYZ segmentation · ABC = revenue rank, XYZ = demand predictability (CV)")
    st.dataframe(
        t.rename(columns={"atc_code": "ATC", "therapy_area": "Therapy area", "abc_class": "ABC", "xyz_class": "XYZ",
                          "cv": "CV", "revenue_inr": "Revenue", "stocking_policy": "Stocking policy"}),
        hide_index=True, width="stretch",
    )
    t = rop[rop["atc_code"].isin(in_sel)][["atc_code", "demand_type", "avg_daily_units", "safety_stock_units", "reorder_point_units",
                   "weekend_lift_pct"]]
    st.caption("Reorder point = avg daily units × 7-day lead time + 1.65 × daily std dev × √7 (95% service)")
    st.dataframe(
        t.rename(columns={"atc_code": "ATC", "demand_type": "Demand", "avg_daily_units": "Avg units/day",
                          "safety_stock_units": "Safety stock", "reorder_point_units": "Reorder point",
                          "weekend_lift_pct": "Weekend lift %"}),
        hide_index=True, width="stretch",
        column_config={"Safety stock": st.column_config.NumberColumn(format="%.1f"),
                   "Reorder point": st.column_config.NumberColumn(format="%.1f"),
                   "Weekend lift %": st.column_config.NumberColumn(format="%+.1f%%")},
    )

# ------------------------------------------------------------------ tab 3
with tab3:
    data = load_forecast(str(FORECAST))
    if data is None:
        st.info("Run forecast_demand.py to generate forecasts")
    else:
        fc, metrics, actuals = data
        classes = sorted(set(fc["atc_code"]) & set(actuals["atc_code"]))
        if not classes:
            st.info("The forecast files have no ATC class in common. Run forecast_demand.py again.")
        else:
            default = next((c for c in (atcs or []) if c in classes), "N02BE" if "N02BE" in classes else classes[0])
            code = st.selectbox("ATC class", classes, index=classes.index(default), format_func=lambda c: label.get(c, c))
            a = actuals[actuals["atc_code"] == code].sort_values("week_start").tail(52)
            f = fc[fc["atc_code"] == code].sort_values("week_start")
            model = f["model"].iloc[0] if len(f) else ""
            fig = go.Figure()
            fig.add_scatter(
                x=pd.concat([f["week_start"], f["week_start"][::-1]]), y=pd.concat([f["upper_80"], f["lower_80"][::-1]]),
                fill="toself", fillcolor="rgba(31,56,100,0.15)", mode="lines", line=dict(width=0), hoverinfo="skip", name="80% range",
            )
            fig.add_scatter(
                x=a["week_start"], y=a["units"], mode="lines", line=dict(color=GREY, width=2), name="Actual units",
                hovertemplate="Week of %{x|%d %b %Y}<br>Actual %{y:,.0f} units<extra></extra>",
            )
            fig.add_scatter(
                x=f["week_start"], y=f["forecast_units"], mode="lines+markers", line=dict(color=NAVY, width=2),
                marker=dict(size=8), name="Forecast",
                customdata=np.stack([f["lower_80"], f["upper_80"]], axis=-1),
                hovertemplate="Week of %{x|%d %b %Y}<br>Forecast %{y:,.0f} units"
                              "<br>80% range %{customdata[0]:,.0f}–%{customdata[1]:,.0f}<extra></extra>",
            )
            style(fig, f"Weekly units and 4-week forecast · {code}", 420)
            fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.15, x=0), hovermode="closest")
            fig.update_yaxes(title="Units per week", rangemode="tozero")
            show(fig)
            st.caption(f"Chosen model: {model}. Shaded band = 80% prediction interval.")

            m = metrics[metrics["atc_code"] == code].sort_values("wape_pct")
            st.markdown("##### Backtest accuracy (lower WAPE = better)")
            st.dataframe(
                m.rename(columns={"atc_code": "ATC", "model": "Model", "wape_pct": "WAPE %", "mae_units": "MAE (units)",
                                  "chosen": "Chosen"}),
                hide_index=True, width="stretch",
                column_config={"WAPE %": st.column_config.NumberColumn(format="%.1f"),
                               "MAE (units)": st.column_config.NumberColumn(format="%.1f")},
            )

# ------------------------------------------------------------------ tab 4
with tab4:
    st.markdown(
        f"""
### About this project
**Problem.** A retail pharmacy loses money in two ways: running out of fast-moving medicines (lost sales,
patients go elsewhere) and over-stocking slow, erratic ones (blocked cash, expiry). This dashboard answers:
which drug classes drive revenue, how predictable and seasonal their demand is, how many days look like
stockouts and what they cost, and what reorder point each class should have.

**Data.** [Pharma sales data](https://www.kaggle.com/datasets/milanzdravkovic/pharma-sales-data) by
Milan Zdravkovic on Kaggle, licence **CC BY-NC 4.0** (used for a non-commercial portfolio). Point-of-sale
data of one pharmacy, 57 drugs grouped into 8 ATC classes, daily sales from 2 Jan 2014 to 8 Oct 2019.

**Assumptions (said openly).**
- The data has **no prices**: revenue uses an **assumed indicative Indian MRP per pack** for each class
  (e.g. paracetamol ₹20, salbutamol inhaler ₹150), so all ₹ figures are illustrative.
- The data has **no stock levels**: a *possible stockout* is a proxy — a fast-moving class (> 5 units/day)
  sold 0 units on a day after a week averaging ≥ 5 units/day.
- **Estimated lost revenue** = on each stockout-flag day, the average units of the 7 days before × assumed price.
- **Reorder point** assumes a fixed 7-day lead time and a 95% service level (Z = 1.65).
- The pharmacy is not in India, so seasons are meteorological (Winter = Dec–Feb).

**Built with.** Python (pandas) → SQLite (CTEs, window functions) → Power BI (DAX) design → this Streamlit app (Plotly).

**Code:** [{REPO_URL.split('github.com/')[1]}]({REPO_URL})

**Author:** Taniya Chakraborty · B.Tech Biotechnology, Amity University Kolkata
"""
    )
