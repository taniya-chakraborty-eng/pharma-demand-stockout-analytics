"""
Author: Taniya Chakraborty
Python preview of the 2-page Power BI dashboard (same KPIs and charts as POWERBI_GUIDE.md).
Use it to check the numbers, or as screenshots if Power BI Desktop is not installed.

Run:  python make_dashboard_preview.py      (after run_queries.py)
Output: dashboard_preview/page1_commercial_overview.png, page2_seasonality_stockout_risk.png
"""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
CLEAN, SQL, OUT = ROOT / "cleaned_data", ROOT / "sql_outputs", ROOT / "dashboard_preview"
OUT.mkdir(exist_ok=True)
NAVY, RED, GREY, GREEN = "#1F3864", "#C53030", "#A0AEC0", "#2F855A"

fact = pd.read_csv(CLEAN / "fact_daily_sales.csv", parse_dates=["sale_date"])
drug = pd.read_csv(CLEAN / "dim_drug_atc.csv")
pareto = pd.read_csv(SQL / "q1_pareto_revenue_volume.csv")
surge = pd.read_csv(SQL / "q3_seasonal_surge_index.csv")
lost = pd.read_csv(SQL / "q4_estimated_lost_revenue_stockouts.csv")
rop = pd.read_csv(SQL / "q6_weekend_lift_and_reorder_point.csv")


def lakh(x: float) -> str:
    return f"₹{x / 1e5:,.1f} L"


def kpi(ax, title, value, note=""):
    ax.axis("off")
    ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc="#F3F5F9", ec="#D6DCE8"))
    ax.text(0.5, 0.68, value, ha="center", va="center", fontsize=20, weight="bold", color=NAVY, transform=ax.transAxes)
    ax.text(0.5, 0.36, title, ha="center", va="center", fontsize=10, color="#333", transform=ax.transAxes)
    if note:
        ax.text(0.5, 0.14, note, ha="center", va="center", fontsize=8, color="#777", transform=ax.transAxes)


# ------------------------------------------------------------------ page 1
fig = plt.figure(figsize=(16, 9))
fig.suptitle("Page 1 - Commercial Overview & Pareto Mix   (Python preview of the Power BI page)", fontsize=15, weight="bold", color=NAVY, x=0.02, ha="left")
gs = fig.add_gridspec(3, 4, height_ratios=[0.8, 2.2, 2.2], hspace=0.45, wspace=0.6)
kpi(fig.add_subplot(gs[0, 0]), "Total Revenue (assumed INR prices)", lakh(fact["gross_revenue_inr"].sum()))
kpi(fig.add_subplot(gs[0, 1]), "Total Units Sold", f"{fact['units_sold'].sum():,.0f}", "2 Jan 2014 - 8 Oct 2019")
kpi(fig.add_subplot(gs[0, 2]), "Possible Stockout Days", f"{int(fact['is_stockout_flag'].sum()):,}", "drug-days")
kpi(fig.add_subplot(gs[0, 3]), "Est. Lost Revenue", lakh(lost["est_lost_revenue_inr"].sum()), "trailing 7-day avg x price")

ax = fig.add_subplot(gs[1:, :2])
p = pareto.sort_values("revenue_rank")
ax.bar(p["atc_code"], p["total_revenue_inr"] / 1e5, color=[NAVY if c.startswith("A") else GREY for c in p["pareto_class"]])
ax.set_ylabel("Revenue (₹ lakh)")
ax.set_title("Pareto: revenue by ATC (red = cumulative %)", loc="left", weight="bold")
ax2 = ax.twinx()
ax2.plot(p["atc_code"], p["cumulative_revenue_pct"], color=RED, marker="o")
ax2.axhline(80, color=RED, ls="--", lw=0.8)
ax2.set_ylim(0, 105)
ax2.tick_params(axis="y", colors=RED)

ax = fig.add_subplot(gs[1, 2:])
monthly = fact.set_index("sale_date").groupby(pd.Grouper(freq="MS"))["gross_revenue_inr"].sum()
monthly = monthly.iloc[1:-1]  # drop partial first and last month
ax.plot(monthly.index, monthly / 1e3, color=NAVY)
ax.set_title("Monthly revenue trend (₹ thousand)", loc="left", weight="bold")

ax = fig.add_subplot(gs[2, 2:])
area = fact.merge(drug[["atc_code", "therapy_area"]]).groupby("therapy_area")["gross_revenue_inr"].sum().sort_values()
ax.barh(area.index, area / 1e5, color=NAVY)
ax.set_title("Revenue by therapy area (₹ lakh)", loc="left", weight="bold")
for spine in ("top", "right"):
    for a in fig.axes:
        a.spines[spine].set_visible(False)
fig.text(0.02, 0.01, "Taniya Chakraborty  |  Data: Kaggle 'Pharma sales data' (M. Zdravkovic, CC BY-NC 4.0), one pharmacy. Prices are assumed indicative INR MRP, so revenue is illustrative.", fontsize=8, color="#666")
fig.savefig(OUT / "page1_commercial_overview.png", dpi=130, bbox_inches="tight")
plt.close(fig)

# ------------------------------------------------------------------ page 2
fig = plt.figure(figsize=(16, 9))
fig.suptitle("Page 2 - Seasonality, Volatility & Stockout Risk   (Python preview of the Power BI page)", fontsize=15, weight="bold", color=NAVY, x=0.02, ha="left")
gs = fig.add_gridspec(2, 2, hspace=0.4, wspace=0.25)

ax = fig.add_subplot(gs[0, 0])
heat = surge.pivot(index="atc_code", columns="season", values="surge_index")[["Winter", "Spring", "Summer", "Autumn"]]
im = ax.imshow(heat.values, cmap="RdBu_r", vmin=0.5, vmax=1.5, aspect="auto")
ax.set_xticks(range(4), heat.columns)
ax.set_yticks(range(len(heat)), heat.index)
for i in range(heat.shape[0]):
    for j in range(heat.shape[1]):
        ax.text(j, i, f"{heat.values[i, j]:.2f}", ha="center", va="center", fontsize=9)
ax.set_title("Seasonal surge index (1.00 = normal)", loc="left", weight="bold")
fig.colorbar(im, ax=ax, fraction=0.03)

ax = fig.add_subplot(gs[0, 1])
d = drug.sort_values("cv")
ax.barh(d["atc_code"], d["cv"], color=[RED if t == "Erratic" else NAVY for t in d["demand_type"]])
ax.axvline(1.0, color=RED, ls="--", lw=0.8)
ax.set_title("Demand volatility - CV (red = erratic, CV >= 1)", loc="left", weight="bold")

ax = fig.add_subplot(gs[1, 0])
l = lost.sort_values("est_lost_revenue_inr")
ax.barh(l["atc_code"], l["est_lost_revenue_inr"] / 1e3, color=RED)
for y, (v, days) in enumerate(zip(l["est_lost_revenue_inr"], l["stockout_days"])):
    ax.text(v / 1e3, y, f"  ₹{v / 1e3:,.0f}k ({days} days)", va="center", fontsize=9)
ax.set_title("Estimated revenue lost to possible stockouts (₹ thousand)", loc="left", weight="bold")
ax.set_xlim(0, l["est_lost_revenue_inr"].max() / 1e3 * 1.35)

ax = fig.add_subplot(gs[1, 1])
r = rop.sort_values("reorder_point_units")
ax.barh(r["atc_code"], r["avg_daily_units"] * 7, color=NAVY, label="Lead-time demand (7 days)")
ax.barh(r["atc_code"], r["safety_stock_units"], left=r["avg_daily_units"] * 7, color=GREEN, label="Safety stock (95%)")
ax.set_title("Reorder point (units) = 7-day demand + safety stock", loc="left", weight="bold")
ax.legend(frameon=False, fontsize=9)
for a in fig.axes:
    for spine in ("top", "right"):
        a.spines[spine].set_visible(False)
fig.text(0.02, 0.01, "Taniya Chakraborty  |  Data: Kaggle 'Pharma sales data' (M. Zdravkovic, CC BY-NC 4.0). Prices are assumed indicative INR MRP, so revenue is illustrative.", fontsize=8, color="#666")
fig.savefig(OUT / "page2_seasonality_stockout_risk.png", dpi=130, bbox_inches="tight")
plt.close(fig)
print("Saved dashboard_preview/page1_commercial_overview.png and page2_seasonality_stockout_risk.png")
