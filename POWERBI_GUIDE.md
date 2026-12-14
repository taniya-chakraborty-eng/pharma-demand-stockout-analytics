# Phase 3 – Power BI: data model, DAX measures and 2-page dashboard

Author: Taniya Chakraborty

Power BI Desktop is free but runs **only on Windows**. Build `pharma_dashboard.pbix` with these steps.
The PNGs in `dashboard_preview/` show the same KPIs and charts (made in Python); use them to check your numbers.

### On a Mac (no Power BI Desktop)
Use Power BI on the web: sign in at **app.powerbi.com** with a college/work email (Gmail is not accepted)
→ **My workspace → New → Upload a file → Excel** → choose `cleaned_data/powerbi_model.xlsx`
(made by `python make_powerbi_workbook.py`; it holds the 3 tables). Then **Open data model** to add the
relationships in step 2 and the measures in step 3, and build the 2 pages from step 4 in a new report.
If the web editor will not let you add relationships or measures, build the file on any Windows PC
(college lab) with Power BI Desktop using the steps below.

## 1. Load the data
1. Power BI Desktop → **Get data → Text/CSV** → load `cleaned_data/fact_daily_sales.csv`, `dim_drug_atc.csv`, `dim_calendar.csv`.
2. In **Transform data (Power Query)** set types:
   - `sale_date` → **Date** in both `fact_daily_sales` and `dim_calendar`
   - `units_sold`, `unit_price_inr`, `gross_revenue_inr`, `avg_daily_units`, `cv` → **Decimal number**
   - `is_stockout_flag`, `is_weekend`, `is_high_velocity`, `year`, `month_num`, `day_of_week_num` → **Whole number**
3. **Close & Apply**.

## 2. Star-schema relationships (Model view)
| From (many) | To (one) | Cardinality | Filter direction |
|---|---|---|---|
| `fact_daily_sales[sale_date]` | `dim_calendar[sale_date]` | Many-to-one | Single |
| `fact_daily_sales[atc_code]` | `dim_drug_atc[atc_code]` | Many-to-one | Single |

- Select `dim_calendar` → **Mark as date table** → `sale_date`.
- `dim_calendar[month_name]` → **Sort by column** → `month_num`; `day_of_week` → sort by `day_of_week_num`.
- Hide the foreign-key columns in the fact table (right-click → Hide in report view).

## 3. DAX measures
Create a blank table **_Measures** (Home → Enter data → name it `_Measures`), then add each measure (New measure):

```DAX
Total Revenue INR = SUM ( fact_daily_sales[gross_revenue_inr] )

Total Units = SUM ( fact_daily_sales[units_sold] )

Stockout Days = SUM ( fact_daily_sales[is_stockout_flag] )

Avg Daily Units =
AVERAGEX ( VALUES ( dim_calendar[sale_date] ), [Total Units] )

7-Day Moving Avg =
VAR LastDay = MAX ( dim_calendar[sale_date] )
RETURN
    CALCULATE (
        AVERAGEX ( VALUES ( dim_calendar[sale_date] ), [Total Units] ),
        DATESINPERIOD ( dim_calendar[sale_date], LastDay, -7, DAY )
    )

Estimated Lost Revenue INR =
SUMX (
    FILTER ( fact_daily_sales, fact_daily_sales[is_stockout_flag] = 1 ),
    VAR ThisDay = fact_daily_sales[sale_date]
    VAR ThisDrug = fact_daily_sales[atc_code]
    VAR Trailing7 =
        CALCULATE (
            AVERAGE ( fact_daily_sales[units_sold] ),
            FILTER (
                ALL ( fact_daily_sales ),
                fact_daily_sales[atc_code] = ThisDrug
                    && fact_daily_sales[sale_date] >= ThisDay - 7
                    && fact_daily_sales[sale_date] <= ThisDay - 1
            )
        )
    RETURN Trailing7 * fact_daily_sales[unit_price_inr]
)

Revenue PY INR =
CALCULATE ( [Total Revenue INR], SAMEPERIODLASTYEAR ( dim_calendar[sale_date] ) )

YoY Growth % =
DIVIDE ( [Total Revenue INR] - [Revenue PY INR], [Revenue PY INR] )

Daily Std Dev Units =
STDEVX.S ( VALUES ( dim_calendar[sale_date] ), [Total Units] )

Safety Stock Units =
VAR LeadTimeDays = 7
VAR Z = 1.65            -- 95% service level
RETURN Z * [Daily Std Dev Units] * SQRT ( LeadTimeDays )

Safety Stock Reorder Point =
VAR LeadTimeDays = 7
RETURN [Avg Daily Units] * LeadTimeDays + [Safety Stock Units]

Weekend Lift % =
VAR Weekend = CALCULATE ( [Avg Daily Units], dim_calendar[is_weekend] = 1 )
VAR Weekday = CALCULATE ( [Avg Daily Units], dim_calendar[is_weekend] = 0 )
RETURN DIVIDE ( Weekend - Weekday, Weekday )
```
Format: revenue measures → Currency (₹, 0 decimals); `YoY Growth %` and `Weekend Lift %` → Percentage (1 decimal).

**Check your numbers** against the SQL outputs: Total Revenue ≈ ₹46.3 lakh, Total Units ≈ 127,596, Stockout Days = 281,
Estimated Lost Revenue ≈ ₹2.6 lakh, N02BE reorder point ≈ 277.5 units (`sql_outputs/q6_weekend_lift_and_reorder_point.csv`).

## 4. Dashboard wireframe

### Page 1 – Commercial Overview & Pareto Mix
| Area | Visual | Fields |
|---|---|---|
| Top row | 4 **Card** visuals | Total Revenue INR · Total Units · Stockout Days · Estimated Lost Revenue INR |
| Left (large) | **Line and clustered column chart** (Pareto) | X: `dim_drug_atc[atc_code]` sorted by Total Revenue desc · Column: Total Revenue INR · Line: cumulative % (add measure below) |
| Top right | **Line chart** | X: `dim_calendar[sale_date]` (Month hierarchy) · Y: Total Revenue INR |
| Bottom right | **Bar chart** | Y: `dim_drug_atc[therapy_area]` · X: Total Revenue INR |
| Slicers | **Slicer** (dropdown) | `dim_calendar[year]`, `dim_drug_atc[therapy_area]` |

Cumulative % measure for the Pareto line:
```DAX
Cumulative Revenue % =
VAR ThisRevenue = [Total Revenue INR]
VAR Running =
    SUMX (
        FILTER ( ALL ( dim_drug_atc[atc_code] ),
                 CALCULATE ( [Total Revenue INR] ) >= ThisRevenue ),
        CALCULATE ( [Total Revenue INR] )
    )
RETURN DIVIDE ( Running, CALCULATE ( [Total Revenue INR], ALL ( dim_drug_atc[atc_code] ) ) )
```

### Page 2 – Seasonality, Volatility & Stockout Risk
| Area | Visual | Fields |
|---|---|---|
| Top left | **Matrix** with background colour (conditional formatting → gradient) | Rows: `atc_code` · Columns: `dim_calendar[season]` · Values: Avg Daily Units |
| Top right | **Bar chart** | Y: `atc_code` · X: `dim_drug_atc[cv]` (Average) · Legend: `demand_type` |
| Bottom left | **Bar chart** | Y: `atc_code` · X: Estimated Lost Revenue INR · Tooltip: Stockout Days |
| Bottom right | **Table** | `atc_code`, Avg Daily Units, Safety Stock Units, Safety Stock Reorder Point, Weekend Lift % |
| Extra | **Line chart** | X: `sale_date` · Y: Total Units and 7-Day Moving Avg, slicer on `atc_code` |

Colour rule: one navy for normal values, red only for risk (erratic CV, lost revenue). Add a text box with the data
source and "prices are assumed, revenue is illustrative".

Save as `pharma_dashboard.pbix` and export both pages as PNG (File → Export → PDF, or screenshot) for the README.
