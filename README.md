# Retail Pharma Demand Forecasting & Stockout Prevention (ATC Therapeutic Categories)

**Author:** Taniya Chakraborty · B.Tech Biotechnology, Amity University Kolkata

![Python](https://img.shields.io/badge/Python-pandas-3776AB?logo=python&logoColor=white) ![SQL](https://img.shields.io/badge/SQL-SQLite%20·%20CTEs%20·%20window%20functions-003B57?logo=sqlite&logoColor=white) ![Power BI](https://img.shields.io/badge/Power%20BI-DAX-F2C811?logo=powerbi&logoColor=black) ![Excel](https://img.shields.io/badge/Excel-EDA-217346?logo=microsoftexcel&logoColor=white) ![Data](https://img.shields.io/badge/data-Kaggle%20CC%20BY--NC%204.0-1F3864)

End-to-end analytics project on **6 years of daily pharmacy sales (2014–2019, 8 ATC drug classes)**:
Python data cleaning and star-schema modelling → SQLite with interview-grade SQL (CTEs, window functions) →
Power BI dashboard → **weekly demand forecast with a backtest** (seasonal naive vs Holt-Winters vs SARIMA) →
business recommendations on stock levels, seasonality and stockout risk.

![Page 1](dashboard_preview/page1_commercial_overview.png)
![Page 2](dashboard_preview/page2_seasonality_stockout_risk.png)

## Live dashboard (Streamlit)
An interactive version of the dashboard (filters, hover tooltips, 4 tabs: commercial overview, seasonality &
stockout risk, forecast, about) runs in the browser, so no Power BI licence is needed to view it.

Live link: (add after deploying on share.streamlit.io)

Run it locally:
```bash
pip install -r requirements.txt
streamlit run app.py
```
The app reads only the committed CSVs in `cleaned_data/` and `sql_outputs/` (and `forecast_outputs/` if present).
How to put it online for free: [`docs/DEPLOY_STREAMLIT.md`](docs/DEPLOY_STREAMLIT.md).

## Problem statement
A retail pharmacy loses money in two ways: running out of fast-moving medicines (lost sales, patients go elsewhere)
and over-stocking slow, erratic ones (blocked cash, expiry). Questions answered:
1. Which therapeutic classes drive most of the revenue (Pareto 80/20)?
2. How predictable is demand for each class, and when does it surge (seasonality, weekdays vs weekends)?
3. How many days look like stockouts, and roughly how much revenue did they cost?
4. What reorder point should each class have?
5. How many units of each class will sell in the next 4 weeks, and how far off is that forecast likely to be?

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
![Data pipeline](docs/pipeline.png)

The forecast step (`forecast_demand.py`, not drawn in the diagram) reads `cleaned_data/fact_daily_sales.csv` and writes
`forecast_outputs/` (weekly actuals, backtest metrics, next-4-week forecast) for the dashboard.

### Data model
![Star schema](docs/star_schema.png)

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

### Inventory segmentation
![ABC-XYZ matrix](docs/abc_xyz_matrix.png)

## Forecasting
`forecast_demand.py` forecasts **weekly units for each of the 8 ATC classes, 4 weeks ahead**.

**Method in plain words**
1. **Weekly, not daily.** Daily sales are noisy (many 0–2 unit days) and a pharmacy orders weekly, so daily units are
   added up into Monday-start weeks. The first and last weeks are only partly in the data (4 and 2 days), so they are
   dropped: **300 full weeks**, 6 Jan 2014 – 30 Sep 2019.
2. **Three models per class:**
   - *Seasonal naive* (baseline): next week = the same week last year. A model is only useful if it beats this.
   - *Holt-Winters*: exponential smoothing with a damped trend and a 52-week yearly pattern.
   - *SARIMA(1,0,1)(0,1,1)52*: a small, fixed-order ARIMA model on the year-over-year change.
3. **Backtest (rolling origin):** stand at 13 points in the last 52 weeks, 4 weeks apart; using only the weeks before
   that point, forecast the next 4 weeks. Each of the last 52 weeks is forecast exactly once, 1–4 weeks ahead, like a
   real monthly ordering cycle. (SARIMA parameters are estimated once, before the test year, and re-used at each
   point with the new weeks added, to keep the run under 1 minute.)
4. **Error metric: WAPE** = sum of |actual − forecast| ÷ sum of actual. Unlike MAPE it does not blow up on weeks with
   very few units (N05C sells 3 units or fewer in half of all weeks). MAE (units off per week) is also saved.
5. The model with the lowest WAPE is chosen per class, refitted on all 300 weeks, and forecasts the next 4 weeks
   (weeks starting 7 Oct – 28 Oct 2019) with an **80% interval** (SARIMA: statsmodels interval; Holt-Winters: the
   10th–90th percentile of its 52 backtest errors added to the forecast). Forecasts are clipped at 0 units.

**Results** (backtest on the last 52 weeks, 4 weeks ahead)

| ATC | Chosen model | WAPE (chosen) | WAPE (seasonal naive) | Improvement vs baseline | Next 4 weeks forecast (units) |
|---|---|---|---|---|---|
| M01AB | Holt-Winters | 15.3% | 21.4% | −6.1 pts | 152 |
| M01AE | SARIMA | 26.8% | 28.1% | −1.3 pts | 107 |
| N02BA | Holt-Winters | 24.1% | 26.2% | −2.1 pts | 92 |
| N02BE | SARIMA | 17.9% | 20.4% | −2.5 pts | 984 |
| N05B | SARIMA | 18.9% | 27.0% | −8.1 pts | 267 |
| N05C | Holt-Winters | 48.6% | 67.9% | −19.3 pts | 19 |
| R03 | SARIMA | 41.2% | 47.2% | −6.0 pts | 167 |
| R06 | SARIMA | 24.7% | 35.1% | −10.4 pts | 62 |
| **All classes** | | **22.3%** | **26.8%** | **−4.5 pts (17% less error)** | **1,850** |

- The chosen model beats the "same week last year" baseline for **all 8 classes**. Holt-Winters and SARIMA are close
  (within 1 point) for M01AB, M01AE and N02BA, so for those the choice is practically a tie.
- **Stable, high-volume classes are forecast well** (N02BE paracetamol 17.9%, N05B anxiolytics 18.9%).
  **R03 inhalers (41%) and N05C hypnotics (49%) stay hard to forecast** – the same classes the CV table calls erratic,
  so they need safety stock rather than trust in the point forecast.
- Files: `forecast_outputs/backtest_metrics.csv`, `forecast_outputs/forecast_next_4_weeks.csv`,
  `forecast_outputs/weekly_actuals.csv`.

![Forecast accuracy by class](docs/forecast_accuracy.png)
![Weekly forecast overview](dashboard_preview/forecast_overview.png)

**Interview notes**
- *Why weekly?* Daily units are noisy and full of near-zero days; orders are placed weekly, so weekly is the level a
  buyer acts on, and the yearly pattern (52 weeks) is easy to model.
- *Why WAPE and not MAPE?* MAPE divides each week's error by that week's actual, so a week with 1 unit sold can give
  a 300% error. WAPE divides total error by total units, so big weeks count more – the way stock money works.
- *Why a backtest?* A model always fits the data it was trained on; the honest test is to hide the last year and
  forecast it step by step, as if it were live.
- *Why a naive baseline?* "Same week last year" is what a pharmacist could do in Excel. If a model can't beat it,
  it is not worth running.
- *Is the 22.3% optimistic?* Slightly: the best model was picked on the same 52 weeks it is scored on. A cleaner test
  would pick on one period and report on a later one.
- *What would improve it?* Holiday and flu-season indicators, prices and promotions, real stock data (so stockout
  weeks are not read as low demand), forecasting per drug instead of per class, and checking how often the 80%
  interval actually contains the actual.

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
python forecast_demand.py            # weekly forecast + backtest, saves forecast_outputs/ (about 30 seconds)
```
Then build the Power BI report with `POWERBI_GUIDE.md`.

## Limitations
- One pharmacy, outside India; findings show the method, not the Indian market.
- Revenue uses assumed prices; stockouts are inferred from zero-sales days, not from inventory records.
- The source data was pre-processed by its author (imputation, outlier treatment), so some variation was already smoothed.
- Reorder points assume a fixed 7-day lead time and normally distributed daily demand.
- The forecast covers one pharmacy at weekly, class level; it has no promotion, price or holiday data, possible
  stockout weeks are treated as real demand, and the 80% intervals are approximate (not checked for coverage).

## Credits
Data: Milan Zdravkovic, *Pharma sales data*, Kaggle, CC BY-NC 4.0 (used for non-commercial portfolio purposes).
