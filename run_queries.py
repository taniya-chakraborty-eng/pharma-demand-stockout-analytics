"""
Author: Taniya Chakraborty
Phase 2b: run every query in queries.sql against pharma_commercial.db,
print a preview and save each result to sql_outputs/<query_name>.csv.

Run:  python run_queries.py      (after load_to_sqlite.py)
"""
import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DB = ROOT / "pharma_commercial.db"
OUT = ROOT / "sql_outputs"
OUT.mkdir(exist_ok=True)

sql_text = (ROOT / "queries.sql").read_text(encoding="utf-8")
blocks = re.split(r"^-- @query\s+(\S+)\s*$", sql_text, flags=re.M)[1:]
queries = dict(zip(blocks[0::2], blocks[1::2]))

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)

with sqlite3.connect(DB) as con:
    for name, sql in queries.items():
        result = pd.read_sql_query(sql.strip().rstrip(";"), con)
        result.to_csv(OUT / f"{name}.csv", index=False)
        print("\n" + "=" * 100 + f"\n{name}  ({len(result):,} rows -> sql_outputs/{name}.csv)\n" + "=" * 100)
        print(result.head(12).to_string(index=False))
