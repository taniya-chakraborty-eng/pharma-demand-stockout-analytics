"""
Author: Taniya Chakraborty
Phase 2a: load the 3 cleaned star-schema CSVs into a local SQLite database.

Run:  python load_to_sqlite.py      (after phase2_clean_eda.py)
Output: pharma_commercial.db
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
CLEAN = ROOT / "cleaned_data"
DB = ROOT / "pharma_commercial.db"

SCHEMA = """
DROP TABLE IF EXISTS fact_daily_sales;
DROP TABLE IF EXISTS dim_drug_atc;
DROP TABLE IF EXISTS dim_calendar;

CREATE TABLE dim_drug_atc (
    atc_code          TEXT PRIMARY KEY,
    therapeutic_class TEXT NOT NULL,
    therapy_area      TEXT NOT NULL,
    avg_daily_units   REAL NOT NULL,
    cv                REAL NOT NULL,
    demand_type       TEXT NOT NULL,
    is_high_velocity  INTEGER NOT NULL CHECK (is_high_velocity IN (0, 1)),
    unit_price_inr    REAL NOT NULL
);

CREATE TABLE dim_calendar (
    sale_date       TEXT PRIMARY KEY,          -- YYYY-MM-DD
    year            INTEGER NOT NULL,
    month_num       INTEGER NOT NULL,
    month_name      TEXT NOT NULL,
    quarter         TEXT NOT NULL,
    day_of_week     TEXT NOT NULL,
    day_of_week_num INTEGER NOT NULL,          -- Monday = 1
    is_weekend      INTEGER NOT NULL CHECK (is_weekend IN (0, 1)),
    season          TEXT NOT NULL
);

CREATE TABLE fact_daily_sales (
    sale_date         TEXT NOT NULL REFERENCES dim_calendar (sale_date),
    atc_code          TEXT NOT NULL REFERENCES dim_drug_atc (atc_code),
    units_sold        REAL NOT NULL CHECK (units_sold >= 0),
    is_stockout_flag  INTEGER NOT NULL CHECK (is_stockout_flag IN (0, 1)),
    unit_price_inr    REAL NOT NULL,
    gross_revenue_inr REAL NOT NULL,
    PRIMARY KEY (sale_date, atc_code)
);

CREATE INDEX idx_fact_atc_date ON fact_daily_sales (atc_code, sale_date);
"""

TABLES = ["dim_drug_atc", "dim_calendar", "fact_daily_sales"]  # dimensions first (foreign keys)

with sqlite3.connect(DB) as con:
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    for table in TABLES:
        frame = pd.read_csv(CLEAN / f"{table}.csv")
        frame.to_sql(table, con, if_exists="append", index=False)
        print(f"Loaded {table:<17} {len(frame):>6,} rows")

    orphans = con.execute("""
        SELECT COUNT(*) FROM fact_daily_sales f
        LEFT JOIN dim_calendar c ON c.sale_date = f.sale_date
        LEFT JOIN dim_drug_atc d ON d.atc_code = f.atc_code
        WHERE c.sale_date IS NULL OR d.atc_code IS NULL
    """).fetchone()[0]
    print(f"Fact rows without a matching dimension row: {orphans}")
    print(f"Database ready: {DB.name} (SQLite {sqlite3.sqlite_version})")
