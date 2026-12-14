"""
Author: Taniya Chakraborty
Phase 3 helper: put the 3 star-schema tables into one Excel workbook, each as a
named Excel table, so the model can be loaded in Power BI on the web
(app.powerbi.com -> Upload -> Excel) from a Mac, where Power BI Desktop does not run.

Run:  python make_powerbi_workbook.py      (after phase2_clean_eda.py)
Output: cleaned_data/powerbi_model.xlsx
"""
from pathlib import Path

import pandas as pd
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

D = Path("cleaned_data")
tables = {
    "fact_daily_sales": pd.read_csv(D / "fact_daily_sales.csv", parse_dates=["sale_date"]),
    "dim_drug_atc": pd.read_csv(D / "dim_drug_atc.csv"),
    "dim_calendar": pd.read_csv(D / "dim_calendar.csv", parse_dates=["sale_date"]),
}
out = D / "powerbi_model.xlsx"
with pd.ExcelWriter(out, engine="openpyxl") as xw:
    for name, df in tables.items():
        df.to_excel(xw, sheet_name=name, index=False)
        ws = xw.sheets[name]
        ref = f"A1:{get_column_letter(df.shape[1])}{len(df) + 1}"
        t = Table(displayName=name, ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(t)
        if "sale_date" in df:
            col = get_column_letter(df.columns.get_loc("sale_date") + 1)
            for c in ws[col][1:]:
                c.number_format = "yyyy-mm-dd"
        print(f"{name}: {len(df):,} rows")
print(f"Saved {out}")
