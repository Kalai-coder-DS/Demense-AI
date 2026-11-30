"""Backtest every product in the sample (or any cleaned dataset) and summarise.

Usage (project folder, virtual environment active):
    python scripts/run_backtest.py                 # weekly, 12-week horizon, 3 folds
    python scripts/run_backtest.py --freq M --horizon 3
    python scripts/run_backtest.py --with-rf       # also evaluate random forest (slower)
    python scripts/run_backtest.py --input data/raw/online_retail_II.xlsx --select slow --n 100
                                                   # 100 slow-moving products from the full dataset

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

import pandas as pd  # noqa: E402

from demandsense.config import PROCESSED_DIR, SAMPLE_FILE  # noqa: E402
from demandsense.evaluation.portfolio import INTERMITTENT_CLASSES, evaluate_portfolio  # noqa: E402
from demandsense.forecasting.engine import DEFAULT_MODELS  # noqa: E402
from demandsense.ingestion.loader import read_path  # noqa: E402
from demandsense.ingestion.schema_mapping import suggest_mapping  # noqa: E402
from demandsense.processing.cleaning import clean  # noqa: E402
from demandsense.processing.standardize import standardize  # noqa: E402


def select_products(df, how: str, n: int, seed: int) -> list:
    """Products to evaluate. 'slow': sold in fewer than 1 in 4 weeks of their life, at least 8 weeks
    with sales (so a backtest is possible); a random sample of n is drawn reproducibly."""
    volume = df.groupby("product_id", observed=True)["quantity"].sum().sort_values(ascending=False)
    if how == "top":
        return list(volume.index[:n] if n else volume.index)
    week = df["date"].dt.to_period("W")
    g = df.assign(week=week).groupby("product_id", observed=True)["week"]
    weeks_sold = g.nunique()
    life = (g.max() - g.min()).apply(lambda d: d.n) + 1
    last = week.max()
    life = ((last - g.min()).apply(lambda d: d.n) + 1).clip(lower=life)
    slow = weeks_sold[(weeks_sold / life < 0.25) & (weeks_sold >= 8)].index
    slow = pd.Series(list(slow))
    if n and len(slow) > n:
        slow = slow.sample(n, random_state=seed)
    print(f"Selected {len(slow)} slow-moving products (sold in < 25% of weeks, ≥ 8 weeks with sales).")
    return list(slow)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=SAMPLE_FILE)
    ap.add_argument("--freq", choices=["D", "W", "M"], default="W")
    ap.add_argument("--horizon", type=int, default=12)
    ap.add_argument("--folds", type=int, default=3)
    ap.add_argument("--with-rf", action="store_true")
    ap.add_argument(
        "--select",
        choices=["top", "slow"],
        default="top",
        help="top = highest volume; slow = products selling in fewer than 1 in 4 weeks (intermittent)",
    )
    ap.add_argument("--n", type=int, default=0, help="number of products (0 = all)")
    ap.add_argument("--seed", type=int, default=42, help="random seed for --select slow")
    args = ap.parse_args()

    raw = read_path(args.input).df
    df = clean(standardize(raw, suggest_mapping(raw.columns))).data
    models = DEFAULT_MODELS + (("random_forest",) if args.with_rf else ())
    products = select_products(df, args.select, args.n, args.seed)
    if not products:
        print("No products match this selection (the bundled sample holds only frequent sellers;")
        print("use --input with the full Online Retail II file for slow movers).")
        return

    t0 = time.perf_counter()
    result = evaluate_portfolio(df, products, args.freq, args.horizon, models, args.folds)
    for pid, why in result.skipped:
        print(f"  skipped {pid}: {why}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out = PROCESSED_DIR / f"backtest_{args.freq}_h{args.horizon}.csv"
    result.per_model.to_csv(out, index=False)

    if result.per_model.empty:
        print("No product had enough history to evaluate.")
        return
    n = result.per_model["product_id"].nunique()
    print(
        f"\n{n} products · freq {args.freq} · horizon {args.horizon} · {args.folds} folds · "
        f"{time.perf_counter() - t0:.0f}s"
    )
    print(result.summary().to_string(float_format=lambda v: f"{v:.3f}"))

    print(
        "\nDemand classes (history before the last fold):", result.holdout["pattern"].value_counts().to_dict()
    )
    for title, patterns in (("all products", None), ("intermittent + lumpy only", INTERMITTENT_CLASSES)):
        hs = result.holdout_summary(patterns)
        if hs.empty:
            continue
        n_h = len(result.holdout if patterns is None else result.holdout.query("pattern in @patterns"))
        print(f"\nLast fold only (never used for any choice), {title}, {n_h} products:")
        print(f"  {'strategy':44s} {'med WAPE':>9s} {'beats naive':>12s} {'med scaled RMSE':>16s}")
        for r in hs.itertuples():
            has_share = r.beats_naive is not None and r.beats_naive == r.beats_naive  # not None / NaN
            beats = f"{r.beats_naive:.0%}" if has_share else "—"
            print(f"  {r.strategy:44s} {r.median_wape:9.3f} {beats:>12s} {r.median_srmse:16.3f}")
    print(f"\nPer-product results: {out}")


if __name__ == "__main__":
    main()
