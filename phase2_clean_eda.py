"""
Author: Taniya Chakraborty
Retail Pharma Demand Forecasting & Stockout Prevention (ATC Therapeutic Categories)
Phase 1: data cleaning, star-schema normalisation and Excel EDA.

Input : raw_data/salesdaily.csv  (Kaggle "Pharma sales data", Milan Zdravkovic, CC BY-NC 4.0)
Output: cleaned_data/fact_daily_sales.csv, dim_drug_atc.csv, dim_calendar.csv,
        cleaned_data/pharma_eda_summary.xlsx

Run:  python phase2_clean_eda.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data" / "salesdaily.csv"
OUT = ROOT / "cleaned_data"
OUT.mkdir(exist_ok=True)

ATC_CODES = ["M01AB", "M01AE", "N02BA", "N02BE", "N05B", "N05C", "R03", "R06"]
HIGH_VELOCITY_THRESHOLD = 5.0  # avg units/day above which a zero-sales day is a possible stockout

# ATC descriptions come from the Kaggle dataset description.
# unit_price_inr = ASSUMED indicative Indian retail MRP per pack for a typical product in the class.
# The dataset has NO prices; revenue figures are therefore illustrative, not real sales value.
DRUG_INFO = {
    "M01AB": ("Anti-inflammatory (NSAID) - acetic acid derivatives, e.g. diclofenac", "Pain & inflammation", 30.0),
    "M01AE": ("Anti-inflammatory (NSAID) - propionic acid derivatives, e.g. ibuprofen", "Pain & inflammation", 25.0),
    "N02BA": ("Analgesic - salicylic acid derivatives, e.g. aspirin", "Pain & fever", 15.0),
    "N02BE": ("Analgesic - pyrazolones and anilides, e.g. paracetamol", "Pain & fever", 20.0),
    "N05B": ("Psycholeptic - anxiolytics, e.g. alprazolam", "Mental health (Rx)", 40.0),
    "N05C": ("Psycholeptic - hypnotics and sedatives, e.g. zolpidem", "Mental health (Rx)", 90.0),
    "R03": ("Drugs for obstructive airway diseases, e.g. salbutamol inhaler", "Respiratory", 150.0),
    "R06": ("Antihistamines for systemic use, e.g. cetirizine", "Allergy", 20.0),
}

# Meteorological seasons. The data comes from a single pharmacy outside India,
# so Indian seasons (monsoon etc.) would not match the real weather behind these sales.
SEASON_BY_MONTH = {12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
                   6: "Summer", 7: "Summer", 8: "Summer", 9: "Autumn", 10: "Autumn", 11: "Autumn"}


def banner(title: str) -> None:
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


# ---------------------------------------------------------------- 1. load + audit
raw = pd.read_csv(RAW)
raw["sale_date"] = pd.to_datetime(raw["datum"], format="%m/%d/%Y")
df = raw[["sale_date"] + ATC_CODES].sort_values("sale_date").reset_index(drop=True)

banner("1. DATA QUALITY AUDIT")
full_range = pd.date_range(df["sale_date"].min(), df["sale_date"].max(), freq="D")
missing_dates = full_range.difference(df["sale_date"])
quality = pd.DataFrame({
    "check": ["Rows (days) in file", "First date", "Last date", "Days in calendar range",
              "Missing calendar dates", "Duplicate dates", "Missing (NaN) values", "Negative values",
              "Zero-sales cells (all drugs)"],
    "result": [len(df), df["sale_date"].min().date(), df["sale_date"].max().date(), len(full_range),
               len(missing_dates), int(df["sale_date"].duplicated().sum()),
               int(df[ATC_CODES].isna().sum().sum()), int((df[ATC_CODES] < 0).sum().sum()),
               int((df[ATC_CODES] == 0).sum().sum())],
})
print(quality.to_string(index=False))
if len(missing_dates):
    print("Missing dates:", ", ".join(str(d.date()) for d in missing_dates[:20]))
if df[ATC_CODES].isna().any().any() or (df[ATC_CODES] < 0).any().any():
    raise SystemExit("Raw data has missing or negative sales values - fix the source before continuing.")

# ---------------------------------------------------------------- 2. star schema
long = df.melt(id_vars="sale_date", value_vars=ATC_CODES, var_name="atc_code", value_name="units_sold")
avg_daily = long.groupby("atc_code")["units_sold"].mean()
std_daily = long.groupby("atc_code")["units_sold"].std()
cv = (std_daily / avg_daily).rename("cv")
high_velocity = avg_daily[avg_daily > HIGH_VELOCITY_THRESHOLD].index.tolist()


def demand_type(c: float) -> str:
    if c < 0.5:
        return "Stable"
    if c < 1.0:
        return "Variable"
    return "Erratic"


dim_drug = pd.DataFrame([
    {"atc_code": code, "therapeutic_class": info[0], "therapy_area": info[1],
     "avg_daily_units": round(avg_daily[code], 3), "cv": round(cv[code], 3),
     "demand_type": demand_type(cv[code]), "is_high_velocity": int(code in high_velocity),
     "unit_price_inr": info[2]}
    for code, info in DRUG_INFO.items()
])

# Possible stockout = a high-velocity drug sells 0 units on a day when it was still selling
# well in the 7 days before (trailing 7-day avg >= threshold). The second condition keeps out
# normal seasonal lulls (e.g. inhalers in summer), which are low demand, not missing stock.
long = long.sort_values(["atc_code", "sale_date"])
long["trailing_7d_avg"] = (long.groupby("atc_code")["units_sold"]
                           .transform(lambda s: s.shift(1).rolling(7, min_periods=7).mean()))
long["is_stockout_flag"] = ((long["units_sold"] == 0)
                            & long["atc_code"].isin(high_velocity)
                            & (long["trailing_7d_avg"] >= HIGH_VELOCITY_THRESHOLD)).astype(int)
long = long.merge(dim_drug[["atc_code", "unit_price_inr"]], on="atc_code")
long["gross_revenue_inr"] = (long["units_sold"] * long["unit_price_inr"]).round(2)
fact = long.sort_values(["sale_date", "atc_code"])[
    ["sale_date", "atc_code", "units_sold", "is_stockout_flag", "unit_price_inr", "gross_revenue_inr"]]

cal = pd.DataFrame({"sale_date": full_range})
cal["year"] = cal["sale_date"].dt.year
cal["month_num"] = cal["sale_date"].dt.month
cal["month_name"] = cal["sale_date"].dt.strftime("%b")
cal["quarter"] = "Q" + cal["sale_date"].dt.quarter.astype(str)
cal["day_of_week"] = cal["sale_date"].dt.day_name()
cal["day_of_week_num"] = cal["sale_date"].dt.day_of_week + 1  # Monday = 1
cal["is_weekend"] = (cal["day_of_week_num"] >= 6).astype(int)
cal["season"] = cal["month_num"].map(SEASON_BY_MONTH)

for frame in (fact, cal):
    frame["sale_date"] = frame["sale_date"].dt.strftime("%Y-%m-%d")
fact.to_csv(OUT / "fact_daily_sales.csv", index=False)
dim_drug.to_csv(OUT / "dim_drug_atc.csv", index=False)
cal.to_csv(OUT / "dim_calendar.csv", index=False)

banner("2. STAR SCHEMA WRITTEN TO cleaned_data/")
print(f"fact_daily_sales.csv : {len(fact):,} rows ({len(df):,} days x {len(ATC_CODES)} ATC codes)")
print(f"dim_drug_atc.csv     : {len(dim_drug)} rows")
print(f"dim_calendar.csv     : {len(cal):,} rows")
print(f"High-velocity drugs (avg > {HIGH_VELOCITY_THRESHOLD:g} units/day): {', '.join(high_velocity)}")
print(f"Possible stockout days flagged: {int(fact['is_stockout_flag'].sum()):,}")

# ---------------------------------------------------------------- 3. EDA tables
f = fact.merge(cal, on="sale_date")

pareto = (f.groupby("atc_code").agg(total_units=("units_sold", "sum"), total_revenue_inr=("gross_revenue_inr", "sum"))
          .sort_values("total_revenue_inr", ascending=False).reset_index())
pareto["revenue_share_pct"] = 100 * pareto["total_revenue_inr"] / pareto["total_revenue_inr"].sum()
pareto["cumulative_revenue_pct"] = pareto["revenue_share_pct"].cumsum()
pareto["volume_share_pct"] = 100 * pareto["total_units"] / pareto["total_units"].sum()
pareto["pareto_class"] = np.where(pareto["cumulative_revenue_pct"].shift(fill_value=0) < 80, "A (top 80%)", "B/C (tail)")
pareto = pareto.round(2)

volatility = dim_drug[["atc_code", "therapeutic_class", "avg_daily_units", "cv", "demand_type", "is_high_velocity"]].copy()
volatility["std_daily_units"] = volatility["atc_code"].map(std_daily).round(3)
volatility["zero_sales_days"] = volatility["atc_code"].map(f[f["units_sold"] == 0].groupby("atc_code").size()).fillna(0).astype(int)
volatility["stockout_flag_days"] = volatility["atc_code"].map(f.groupby("atc_code")["is_stockout_flag"].sum()).astype(int)
volatility = volatility.sort_values("cv")

season_avg = f.pivot_table(index="atc_code", columns="season", values="units_sold", aggfunc="mean")
season_avg = season_avg[["Winter", "Spring", "Summer", "Autumn"]]
surge = season_avg.div(avg_daily, axis=0).round(2)
surge["peak_season"] = surge.idxmax(axis=1)
surge["peak_surge_index"] = surge[["Winter", "Spring", "Summer", "Autumn"]].max(axis=1)
surge = surge.reset_index().sort_values("peak_surge_index", ascending=False)

yearly = f.pivot_table(index="year", columns="atc_code", values="units_sold", aggfunc="sum").round(0)
yearly["days_in_data"] = f.groupby("year")["sale_date"].nunique()
yearly = yearly.reset_index()

banner("3. PARETO (80/20) - REVENUE (assumed INR prices) & VOLUME")
print(pareto.to_string(index=False))
banner("4. DEMAND VOLATILITY - COEFFICIENT OF VARIATION (CV = std / mean)")
print(volatility.drop(columns="therapeutic_class").to_string(index=False))
banner("5. SEASONAL DEMAND SURGE INDEX (season avg / overall avg, 1.00 = normal)")
print(surge.to_string(index=False))
banner("6. UNITS SOLD PER YEAR (2014 starts 2 Jan, 2019 ends 8 Oct - partial years)")
print(yearly.to_string(index=False))

# ---------------------------------------------------------------- 4. Excel summary
notes = pd.DataFrame({"note": [
    "Project by Taniya Chakraborty - Retail Pharma Demand Forecasting & Stockout Prevention.",
    "Source: Kaggle 'Pharma sales data' by Milan Zdravkovic (CC BY-NC 4.0); daily sales of 57 drugs in 8 ATC classes, one pharmacy, 2014-2019.",
    "The source data was already pre-processed by its author (outlier treatment, missing-data imputation), so units can be fractional.",
    "Prices (unit_price_inr) are ASSUMED indicative Indian MRP per pack; the dataset has no prices. Revenue is illustrative.",
    f"is_stockout_flag = 1 when a high-velocity drug (avg > {HIGH_VELOCITY_THRESHOLD:g} units/day) sold 0 units on a day after a week averaging >= {HIGH_VELOCITY_THRESHOLD:g} units/day. It is a proxy: the data has no stock levels.",
    "Seasons are meteorological (Winter = Dec-Feb). The pharmacy is not in India, so Indian seasons are not used.",
    "Demand type: CV < 0.5 Stable, 0.5-1.0 Variable, >= 1.0 Erratic.",
]})
xlsx = OUT / "pharma_eda_summary.xlsx"
with pd.ExcelWriter(xlsx, engine="openpyxl") as xw:
    sheets = {"Read_Me": notes, "Data_Quality": quality.astype(str), "Pareto_80_20": pareto,
              "Volatility_CV": volatility, "Seasonal_Surge": surge, "Yearly_Units": yearly}
    for name, table in sheets.items():
        table.to_excel(xw, sheet_name=name, index=False)
        ws = xw.sheets[name]
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F3864")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for idx, col in enumerate(table.columns, start=1):
            width = max(len(str(col)), *(len(str(v)) for v in table[col].head(200))) + 2
            ws.column_dimensions[get_column_letter(idx)].width = min(width, 110)
            if pd.api.types.is_float_dtype(table[col]):
                for row in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
                    row[0].number_format = "#,##0.00"
        ws.freeze_panes = "A2"

banner("DONE")
print(f"Excel summary: {xlsx.relative_to(ROOT)}")
