-- =====================================================================================
-- Retail Pharma Demand Forecasting & Stockout Prevention - business queries (SQLite)
-- Author: Taniya Chakraborty
-- Database: pharma_commercial.db  (built by load_to_sqlite.py)
-- Run all:  python run_queries.py   (saves every result to sql_outputs/)
-- Note: revenue uses ASSUMED indicative INR prices (dim_drug_atc.unit_price_inr).
-- Every query uses only core SQLite (no math extension), so it runs on any Python install.
-- =====================================================================================


-- @query q1_pareto_revenue_volume
-- Q1. Pareto (80/20): revenue and volume contribution with cumulative %, ranked.
WITH totals AS (
    SELECT f.atc_code,
           d.therapy_area,
           SUM(f.units_sold)        AS total_units,
           SUM(f.gross_revenue_inr) AS total_revenue_inr
    FROM fact_daily_sales f
    JOIN dim_drug_atc d ON d.atc_code = f.atc_code
    GROUP BY f.atc_code, d.therapy_area
)
SELECT atc_code,
       therapy_area,
       ROUND(total_units, 0)                                                        AS total_units,
       ROUND(total_revenue_inr, 0)                                                  AS total_revenue_inr,
       RANK() OVER (ORDER BY total_revenue_inr DESC)                                AS revenue_rank,
       ROUND(100.0 * total_revenue_inr / SUM(total_revenue_inr) OVER (), 2)         AS revenue_share_pct,
       ROUND(100.0 * SUM(total_revenue_inr) OVER (ORDER BY total_revenue_inr DESC
                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
             / SUM(total_revenue_inr) OVER (), 2)                                   AS cumulative_revenue_pct,
       ROUND(100.0 * total_units / SUM(total_units) OVER (), 2)                     AS volume_share_pct,
       CASE WHEN 100.0 * (SUM(total_revenue_inr) OVER (ORDER BY total_revenue_inr DESC
                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) - total_revenue_inr)
                 / SUM(total_revenue_inr) OVER () < 80
            THEN 'A - top 80% revenue' ELSE 'B/C - tail' END                         AS pareto_class
FROM totals
ORDER BY revenue_rank;


-- @query q2_rolling_averages_last_90_days
-- Q2. 7-day and 28-day rolling moving averages and short-term demand momentum
--     (last 90 days of data, all ATC codes).
WITH daily AS (
    SELECT atc_code,
           sale_date,
           units_sold,
           AVG(units_sold) OVER (PARTITION BY atc_code ORDER BY sale_date
                                 ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)  AS ma_7d,
           AVG(units_sold) OVER (PARTITION BY atc_code ORDER BY sale_date
                                 ROWS BETWEEN 27 PRECEDING AND CURRENT ROW) AS ma_28d,
           MAX(units_sold) OVER (PARTITION BY atc_code ORDER BY sale_date
                                 ROWS BETWEEN 27 PRECEDING AND CURRENT ROW)
         - MIN(units_sold) OVER (PARTITION BY atc_code ORDER BY sale_date
                                 ROWS BETWEEN 27 PRECEDING AND CURRENT ROW) AS range_28d
    FROM fact_daily_sales
)
SELECT atc_code,
       sale_date,
       ROUND(units_sold, 2)                                          AS units_sold,
       ROUND(ma_7d, 2)                                               AS ma_7d,
       ROUND(ma_28d, 2)                                              AS ma_28d,
       ROUND(CASE WHEN ma_28d > 0 THEN 100.0 * (ma_7d - ma_28d) / ma_28d END, 1) AS momentum_7d_vs_28d_pct,
       ROUND(CASE WHEN ma_28d > 0 THEN range_28d / ma_28d END, 2)    AS volatility_range_ratio_28d,
       CASE WHEN ma_28d = 0                    THEN 'No recent demand'
            WHEN ma_7d > 1.2 * ma_28d          THEN 'Demand rising'
            WHEN ma_7d < 0.8 * ma_28d          THEN 'Demand falling'
            ELSE 'Steady' END                                        AS demand_signal
FROM daily
WHERE sale_date >= (SELECT date(MAX(sale_date), '-89 day') FROM fact_daily_sales)
ORDER BY atc_code, sale_date;


-- @query q3_seasonal_surge_index
-- Q3. Seasonal Surge Index: average daily units in each season vs the ATC's all-year baseline.
WITH baseline AS (
    SELECT atc_code, AVG(units_sold) AS avg_all_year
    FROM fact_daily_sales
    GROUP BY atc_code
),
seasonal AS (
    SELECT f.atc_code, c.season, AVG(f.units_sold) AS avg_in_season
    FROM fact_daily_sales f
    JOIN dim_calendar c ON c.sale_date = f.sale_date
    GROUP BY f.atc_code, c.season
)
SELECT s.atc_code,
       d.therapy_area,
       s.season,
       ROUND(s.avg_in_season, 2)                                  AS avg_daily_units_in_season,
       ROUND(b.avg_all_year, 2)                                   AS avg_daily_units_all_year,
       ROUND(s.avg_in_season / b.avg_all_year, 2)                 AS surge_index,
       RANK() OVER (PARTITION BY s.atc_code ORDER BY s.avg_in_season DESC) AS season_rank,
       CASE WHEN s.avg_in_season / b.avg_all_year >= 1.20 THEN 'Surge - stock up'
            WHEN s.avg_in_season / b.avg_all_year <= 0.80 THEN 'Low season - reduce orders'
            ELSE 'Normal' END                                     AS planning_action
FROM seasonal s
JOIN baseline b     ON b.atc_code = s.atc_code
JOIN dim_drug_atc d ON d.atc_code = s.atc_code
ORDER BY s.atc_code, season_rank;


-- @query q4_estimated_lost_revenue_stockouts
-- Q4. Estimated revenue lost on flagged stockout days
--     = trailing 7-day average units (the 7 days BEFORE the stockout day) x assumed price.
WITH trailing AS (
    SELECT f.sale_date,
           f.atc_code,
           f.is_stockout_flag,
           f.unit_price_inr,
           AVG(f.units_sold) OVER (PARTITION BY f.atc_code ORDER BY f.sale_date
                                   ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING) AS trailing_7d_avg_units
    FROM fact_daily_sales f
)
SELECT t.atc_code,
       d.therapy_area,
       COUNT(*)                                                       AS stockout_days,
       ROUND(SUM(COALESCE(t.trailing_7d_avg_units, 0)), 1)            AS est_lost_units,
       ROUND(SUM(COALESCE(t.trailing_7d_avg_units, 0) * t.unit_price_inr), 0) AS est_lost_revenue_inr,
       ROUND(100.0 * SUM(COALESCE(t.trailing_7d_avg_units, 0) * t.unit_price_inr)
             / (SELECT SUM(gross_revenue_inr) FROM fact_daily_sales x WHERE x.atc_code = t.atc_code), 2)
                                                                      AS lost_as_pct_of_actual_revenue,
       RANK() OVER (ORDER BY SUM(COALESCE(t.trailing_7d_avg_units, 0) * t.unit_price_inr) DESC) AS loss_rank
FROM trailing t
JOIN dim_drug_atc d ON d.atc_code = t.atc_code
WHERE t.is_stockout_flag = 1
GROUP BY t.atc_code, d.therapy_area
ORDER BY loss_rank;


-- @query q5_yoy_monthly_growth
-- Q5. Year-over-Year monthly growth per therapeutic category (same month, previous year).
WITH monthly AS (
    SELECT f.atc_code,
           c.year,
           c.month_num,
           c.month_name,
           SUM(f.units_sold)        AS units,
           SUM(f.gross_revenue_inr) AS revenue_inr,
           COUNT(*)                 AS days_in_month
    FROM fact_daily_sales f
    JOIN dim_calendar c ON c.sale_date = f.sale_date
    GROUP BY f.atc_code, c.year, c.month_num, c.month_name
),
with_prev AS (
    SELECT m.*,
           LAG(units) OVER (PARTITION BY atc_code, month_num ORDER BY year)        AS units_prev_year,
           LAG(revenue_inr) OVER (PARTITION BY atc_code, month_num ORDER BY year)  AS revenue_prev_year,
           LAG(year) OVER (PARTITION BY atc_code, month_num ORDER BY year)         AS prev_year
    FROM monthly m
)
SELECT atc_code,
       year,
       month_num,
       month_name,
       ROUND(units, 1)                AS units,
       ROUND(units_prev_year, 1)      AS units_prev_year,
       ROUND(CASE WHEN units_prev_year > 0
                  THEN 100.0 * (units - units_prev_year) / units_prev_year END, 1) AS yoy_units_growth_pct,
       ROUND(revenue_inr, 0)          AS revenue_inr,
       CASE WHEN units_prev_year IS NULL OR prev_year <> year - 1 THEN 'No prior-year month'
            WHEN units > 1.10 * units_prev_year THEN 'Growing'
            WHEN units < 0.90 * units_prev_year THEN 'Declining'
            ELSE 'Flat' END           AS yoy_trend
FROM with_prev
WHERE days_in_month >= 28            -- skip the partial first/last months
ORDER BY atc_code, year, month_num;


-- @query q6_weekend_lift_and_reorder_point
-- Q6. Weekday vs weekend demand lift, plus a safety-stock reorder point per ATC.
--     Reorder point = avg daily units x lead time + Z x daily std dev x sqrt(lead time)
--     Assumptions: lead time 7 days, 95% service level (Z = 1.65), sqrt(7) = 2.6458.
--     Daily std dev = CV x average (both stored in dim_drug_atc), so no SQRT() is needed.
WITH day_type AS (
    SELECT f.atc_code,
           AVG(CASE WHEN c.is_weekend = 0 THEN f.units_sold END) AS avg_weekday_units,
           AVG(CASE WHEN c.is_weekend = 1 THEN f.units_sold END) AS avg_weekend_units
    FROM fact_daily_sales f
    JOIN dim_calendar c ON c.sale_date = f.sale_date
    GROUP BY f.atc_code
),
params AS (
    SELECT 7 AS lead_time_days, 1.65 AS z_95, 2.6458 AS sqrt_lead_time
)
SELECT d.atc_code,
       d.therapy_area,
       d.demand_type,
       ROUND(t.avg_weekday_units, 2)                                           AS avg_weekday_units,
       ROUND(t.avg_weekend_units, 2)                                           AS avg_weekend_units,
       ROUND(100.0 * (t.avg_weekend_units - t.avg_weekday_units) / t.avg_weekday_units, 1) AS weekend_lift_pct,
       ROUND(d.avg_daily_units, 2)                                             AS avg_daily_units,
       ROUND(d.cv * d.avg_daily_units, 2)                                      AS std_daily_units,
       ROUND(p.z_95 * d.cv * d.avg_daily_units * p.sqrt_lead_time, 1)          AS safety_stock_units,
       ROUND(d.avg_daily_units * p.lead_time_days
             + p.z_95 * d.cv * d.avg_daily_units * p.sqrt_lead_time, 1)        AS reorder_point_units
FROM dim_drug_atc d
JOIN day_type t ON t.atc_code = d.atc_code
CROSS JOIN params p
ORDER BY reorder_point_units DESC;


-- @query q7_abc_xyz_inventory_segmentation
-- Q7. ABC-XYZ segmentation: revenue importance (ABC) x demand predictability (XYZ),
--     with a stocking policy for each ATC code.
WITH rev AS (
    SELECT atc_code,
           SUM(gross_revenue_inr) AS revenue_inr
    FROM fact_daily_sales
    GROUP BY atc_code
),
ranked AS (
    SELECT r.atc_code,
           r.revenue_inr,
           RANK() OVER (ORDER BY r.revenue_inr DESC) AS revenue_rank,
           100.0 * (SUM(r.revenue_inr) OVER (ORDER BY r.revenue_inr DESC
                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) - r.revenue_inr)
                 / SUM(r.revenue_inr) OVER () AS revenue_pct_before
    FROM rev r
)
SELECT k.atc_code,
       d.therapy_area,
       k.revenue_rank,
       ROUND(k.revenue_inr, 0) AS revenue_inr,
       ROUND(d.cv, 2)          AS cv,
       CASE WHEN k.revenue_pct_before < 80 THEN 'A'
            WHEN k.revenue_pct_before < 95 THEN 'B'
            ELSE 'C' END       AS abc_class,
       CASE WHEN d.cv < 0.6 THEN 'X'
            WHEN d.cv < 1.0 THEN 'Y'
            ELSE 'Z' END       AS xyz_class,
       CASE WHEN k.revenue_pct_before < 80 AND d.cv >= 1.0 THEN 'High value, erratic: keep safety stock, review weekly'
            WHEN k.revenue_pct_before < 80                  THEN 'High value, predictable: automatic reorder, never stock out'
            WHEN d.cv >= 1.0                                THEN 'Low value, erratic: order on demand, minimal stock'
            ELSE 'Low value, predictable: periodic bulk orders' END AS stocking_policy
FROM ranked k
JOIN dim_drug_atc d ON d.atc_code = k.atc_code
ORDER BY k.revenue_rank;
