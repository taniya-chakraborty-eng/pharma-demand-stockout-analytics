# Retail Pharma Demand Forecasting & Stockout Prevention (ATC Therapeutic Categories)

**Author:** Taniya Chakraborty · B.Tech Biotechnology, Amity University Kolkata

End-to-end analytics project on **6 years of daily pharmacy sales (2014–2019, 8 ATC drug classes)**:
Python data cleaning and star-schema modelling → SQLite with interview-grade SQL (CTEs, window functions) →
Power BI dashboard → business recommendations on stock levels, seasonality and stockout risk.

![Page 1](dashboard_preview/page1_commercial_overview.png)
![Page 2](dashboard_preview/page2_seasonality_stockout_risk.png)

## Problem statement
A retail pharmacy loses money in two ways: running out of fast-moving medicines (lost sales, patients go elsewhere)
and over-stocking slow, erratic ones (blocked cash, expiry). Questions answered:
1. Which therapeutic classes drive most of the revenue (Pareto 80/20)?
2. How predictable is demand for each class, and when does it surge (seasonality, weekdays vs weekends)?
3. How many days look like stockouts, and roughly how much revenue did they cost?
4. What reorder point should each class have?

## Data
- **Source:** [Kaggle – Pharma sales data](https://www.kaggle.com/datasets/milanzdravkovic/pharma-sales-data) by Milan Zdravkovic,
  licence **CC BY-NC 4.0**. Point-of-sale data of **one pharmacy**, 57 drugs grouped into 8 ATC classes, resampled to daily sales.
- **Period:** 2 Jan 2014 – 8 Oct 2019, **2,106 days**, no missing dates, no missing or negative values.
- The dataset author already treated outliers and imputed missing data, so some daily units are fractional.

**Important assumptions (said openly):**
- The data has **no prices**. `unit_price_inr` is an **assumed indicative Indian MRP per pack** for a typical product in each
  class (e.g. paracetamol ₹20, salbutamol inhaler ₹150). All revenue figures are therefore **illustrative**.
- The data has **no stock levels**. `is_stockout_flag` is a **proxy**: a high-velocity drug (average > 5 units/day) sold
  0 units on a day after a week averaging ≥ 5 units/day. This keeps normal seasonal lulls out of the count.
- The pharmacy is **not in India**, so seasons are meteorological (Winter = Dec–Feb), not Indian monsoon seasons.

## Architecture
```text
raw_data/salesdaily.csv (wide: 1 row per day, 8 ATC columns)
        │  phase2_clean_eda.py  (audit → melt → flags → star schema → Excel EDA)
        ▼
cleaned_data/  fact_daily_sales.csv  (16,848 rows: day × ATC)
               dim_drug_atc.csv      (8 rows: class, therapy area, CV, demand type, assumed price)
               dim_calendar.csv      (2,106 rows: year, month, quarter, weekday, weekend, season)
               pharma_eda_summary.xlsx (Pareto, CV, seasonal surge, yearly units, data quality)
        │  load_to_sqlite.py  (typed schema, PK/FK, CHECK constraints, orphan check)
        ▼
pharma_commercial.db ── queries.sql (7 queries) ── run_queries.py → sql_outputs/*.csv
        │
        ▼
Power BI (POWERBI_GUIDE.md: relationships, DAX, 2-page wireframe)  ·  dashboard_preview/*.png
```

## Key insights
| # | Insight | Evidence |
|---|---|---|
| 1 | **3 of 8 classes make 81% of revenue**: R03 respiratory (37.6%), N02BE paracetamol-type analgesics (27.2%), N05B anxiolytics (16.1%). | Q1 Pareto |
| 2 | **N02BE is the volume engine**: 49.4% of all units, ~30 units/day, and the most stable demand (CV 0.52). | Q1, CV table |
| 3 | **R03 (respiratory) is high-value but erratic** (CV 1.17): 198 possible stockout days, est. **₹2.24 lakh lost (12.8% of its revenue)** – the biggest stock risk. | Q4, Q7 |
| 4 | **Strong seasonality**: antihistamines (R06) peak in **spring at 1.48×** normal and drop to 0.54× in winter; N02BE and R03 peak in **winter at 1.30×**. | Q3 |
| 5 | **Weekend pattern differs by class**: N02BE +17.5% and M01AE +22.3% on weekends, but anxiolytics (N05B, prescription) −24.5%. | Q6 |
| 6 | **Demand grew 18.0%** in 2018 vs 2017 (units), led by R03 (+40.2%) and N05B (+27.8%). | yearly units |
| 7 | Total across all classes: **127,596 units, ₹46.3 lakh revenue (assumed prices), 281 possible stockout drug-days, ₹2.6 lakh est. lost revenue.** | KPI cards |

## Business recommendations
1. **R03 inhalers:** hold safety stock (reorder at **~67 units**, 7-day lead time, 95% service level) and raise stock
   **before winter**; review weekly because demand is erratic.
2. **N02BE analgesics:** automatic reorder at **~278 units**; add ~30% buffer in December–February (winter demand is 1.30× normal).
3. **R06 antihistamines:** build stock in **March**, cut orders after summer – spring demand is ~2.7× winter demand.
4. **Staffing and replenishment:** restock OTC pain relief before weekends; prescription anxiolytics sell mostly on weekdays.
5. **Low-value erratic classes (N05C):** order on demand with minimal stock instead of holding inventory.

## SQL queries (`queries.sql`)
| Query | Business question | SQL techniques |
|---|---|---|
| Q1 | Pareto revenue & volume contribution | CTE, `RANK()`, running `SUM() OVER (ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)`, `CASE` |
| Q2 | 7-day & 28-day moving averages, demand momentum (last 90 days) | `AVG() OVER (ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)`, 28-day window, `CASE` |
| Q3 | Seasonal surge index per ATC | 2 CTEs, multi-table join, `RANK() OVER (PARTITION BY …)` |
| Q4 | Estimated revenue lost to stockouts | trailing window `ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING`, correlated subquery |
| Q5 | Year-over-year monthly growth | `LAG() OVER (PARTITION BY atc_code, month_num ORDER BY year)` |
| Q6 | Weekend lift + safety stock & reorder point | conditional aggregation, parameter CTE, `CROSS JOIN` |
| Q7 | ABC-XYZ inventory segmentation + stocking policy | running share, `RANK()`, nested `CASE` |

Reorder point = average daily units × lead time + Z × daily std dev × √lead time (lead time 7 days, Z = 1.65).

## How to run
```bash
python -m venv .venv
source .venv/bin/activate            # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
python phase2_clean_eda.py           # cleaning, star schema, Excel EDA
python load_to_sqlite.py             # builds pharma_commercial.db
python run_queries.py                # runs queries.sql, saves sql_outputs/
python make_dashboard_preview.py     # dashboard preview images
python make_powerbi_workbook.py      # cleaned_data/powerbi_model.xlsx for Power BI on the web (Mac)
```
Then build the Power BI report with `POWERBI_GUIDE.md`.

## Limitations
- One pharmacy, outside India; findings show the method, not the Indian market.
- Revenue uses assumed prices; stockouts are inferred from zero-sales days, not from inventory records.
- The source data was pre-processed by its author (imputation, outlier treatment), so some variation was already smoothed.
- Reorder points assume a fixed 7-day lead time and normally distributed daily demand.

## Credits
Data: Milan Zdravkovic, *Pharma sales data*, Kaggle, CC BY-NC 4.0 (used for non-commercial portfolio purposes).
