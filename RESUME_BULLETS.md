# Resume bullet points – Retail Pharma Demand Forecasting & Stockout Prevention

**Retail Pharma Demand Forecasting & Stockout Prevention** | Python, SQL (SQLite), Power BI, Excel  ·  github.com/taniya-chakraborty-eng/pharma-demand-stockout-analytics

- Cleaned and modelled 6 years of daily pharmacy sales (2,106 days, 8 ATC drug classes) in Python into a 3-table star schema (16,848-row fact table) with data-quality audits and a rule-based stockout flag.
- Wrote 7 SQL queries (CTEs, RANK, LAG, rolling 7/28-day windows) for Pareto, seasonality, YoY growth and ABC-XYZ segmentation; found 3 of 8 classes drive 81% of revenue (assumed prices) and antihistamine demand peaks at 1.48× in spring.
- Designed a 2-page KPI dashboard and 13 Power BI DAX measures for lost revenue, YoY growth and safety-stock reorder points; flagged respiratory drugs as the top stockout risk (198 possible stockout days, est. 12.8% of class revenue lost at assumed prices).
  (After building the .pbix in Power BI, change "Designed" to "Built a 2-page Power BI dashboard".)

Interview note: say clearly that prices are assumed (the dataset has none) and that stockouts are inferred from zero-sales days.
