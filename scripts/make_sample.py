"""Build the lightweight sample dataset from UCI Online Retail II.

Source : https://archive.ics.uci.edu/dataset/502/online+retail+ii
Licence: CC BY 4.0 (Daqing Chen, 2012). Attribution kept in data/sample/README.md.

What it does (nothing is invented or altered):
  1. Reads both yearly sheets of online_retail_II.xlsx (Dec 2009 – Dec 2011).
  2. Keeps merchandise rows only: stock codes that start with a 5-digit number
     (drops postage, fees, manual adjustments such as POST, DOT, M, BANK CHARGES).
  3. Picks the N products sold on the most distinct days (regular sellers suit forecasting).
  4. Keeps ALL raw rows for those products — including cancellations, negative
     quantities and duplicates — so the app's validation has real issues to report.
  5. Drops the Customer ID column (not needed; avoids storing customer identifiers).
  6. Writes a gzip-compressed CSV to data/sample/.

Usage (from the project folder, virtual environment active):
    python scripts/make_sample.py
    python scripts/make_sample.py --input data/raw/online_retail_II.xlsx --top 50
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demandsense.config import RAW_DIR, SAMPLE_FILE  # noqa: E402

COLUMNS = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Country"]


def read_source(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, usecols=COLUMNS, dtype={"StockCode": "string", "Invoice": "string"})
    print("Reading Excel sheets (this can take a few minutes)…", flush=True)
    sheets = pd.read_excel(path, sheet_name=None, usecols=COLUMNS, dtype={"StockCode": str, "Invoice": str})
    for name, frame in sheets.items():
        print(f"  sheet '{name}': {len(frame):,} rows")
    return pd.concat(sheets.values(), ignore_index=True)


def build_sample(df: pd.DataFrame, top: int) -> pd.DataFrame:
    code = df["StockCode"].astype("string").str.strip().str.upper()
    merchandise = code.str.match(r"^\d{5}").fillna(False).astype(bool)
    dates = pd.to_datetime(df["InvoiceDate"], errors="coerce").dt.normalize()
    sold = merchandise & (pd.to_numeric(df["Quantity"], errors="coerce") > 0)
    activity = pd.DataFrame({"code": code[sold], "day": dates[sold]}).drop_duplicates()
    chosen = activity.groupby("code").size().nlargest(top).index
    sample = df.loc[merchandise & code.isin(chosen), COLUMNS]
    return sample.sort_values("InvoiceDate", kind="stable").reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--input", type=Path, default=RAW_DIR / "online_retail_II.xlsx")
    parser.add_argument("--top", type=int, default=50, help="number of products to keep (default 50)")
    parser.add_argument("--output", type=Path, default=SAMPLE_FILE)
    args = parser.parse_args()

    if not args.input.is_file():
        sys.exit(
            f"Input not found: {args.input}\n"
            "Download it from https://archive.ics.uci.edu/dataset/502/online+retail+ii, "
            "unzip it and place online_retail_II.xlsx in data/raw/."
        )
    t0 = time.perf_counter()
    df = read_source(args.input)
    sample = build_sample(df, args.top)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(args.output, index=False, compression="gzip")
    size_mb = args.output.stat().st_size / 1024**2
    print(
        f"Wrote {len(sample):,} rows for {sample['StockCode'].astype(str).str.upper().nunique()} products "
        f"-> {args.output} ({size_mb:.1f} MB) in {time.perf_counter() - t0:.0f}s"
    )


if __name__ == "__main__":
    main()
