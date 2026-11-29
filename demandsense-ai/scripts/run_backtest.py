"""Backtest every product in the sample (or any cleaned dataset) and summarise.

Usage (project folder, virtual environment active):
    python scripts/run_backtest.py                 # weekly, 12-week horizon, 3 folds
    python scripts/run_backtest.py --freq M --horizon 3
    python scripts/run_backtest.py --with-rf       # also evaluate random forest (slower)

Writes per-product results to data/processed/backtest_<freq>_h<horizon>.csv and
prints each model's median WAPE plus the honest last-fold comparison.
The same logic powers the "All products" view on the Evaluation page.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demandsense.config import PROCESSED_DIR, SAMPLE_FILE  # noqa: E402
from demandsense.evaluation.portfolio import evaluate_portfolio  # noqa: E402
from demandsense.forecasting.engine import DEFAULT_MODELS  # noqa: E402
from demandsense.ingestion.loader import read_path  # noqa: E402
from demandsense.ingestion.schema_mapping import suggest_mapping  # noqa: E402
from demandsense.processing.cleaning import clean  # noqa: E402
from demandsense.processing.standardize import standardize  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=SAMPLE_FILE)
    ap.add_argument("--freq", choices=["D", "W", "M"], default="W")
    ap.add_argument("--horizon", type=int, default=12)
    ap.add_argument("--folds", type=int, default=3)
    ap.add_argument("--with-rf", action="store_true")
    args = ap.parse_args()

    raw = read_path(args.input).df
    df = clean(standardize(raw, suggest_mapping(raw.columns))).data
    models = DEFAULT_MODELS + (("random_forest",) if args.with_rf else ())
    products = df.groupby("product_id", observed=True)["quantity"].sum().sort_values(ascending=False).index

    t0 = time.perf_counter()
    result = evaluate_portfolio(df, products, args.freq, args.horizon, models, args.folds)
    for pid, why in result.skipped:
        print(f"  skipped {pid}: {why}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out = PROCESSED_DIR / f"backtest_{args.freq}_h{args.horizon}.csv"
    result.per_model.to_csv(out, index=False)

    n = result.per_model["product_id"].nunique()
    print(
        f"\n{n} products · freq {args.freq} · horizon {args.horizon} · {args.folds} folds · "
        f"{time.perf_counter() - t0:.0f}s"
    )
    print(result.summary().to_string(float_format=lambda v: f"{v:.3f}"))

    hs = result.holdout_summary()
    if not hs.empty:
        print(f"\nLast fold only (never used for any choice), {len(result.holdout)} products — median WAPE:")
        for r in hs.itertuples():
            has_share = r.beats_naive is not None and r.beats_naive == r.beats_naive  # not None / NaN
            beats = f"  beats naive on {r.beats_naive:.0%}" if has_share else ""
            print(f"  {r.strategy:44s} {r.median_wape:.3f}{beats}")
    print(f"\nPer-product results: {out}")


if __name__ == "__main__":
    main()
