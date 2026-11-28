"""Backtest every product in the sample (or any cleaned dataset) and summarise.

Usage (project folder, virtual environment active):
    python scripts/run_backtest.py                 # weekly, 12-week horizon, 3 folds
    python scripts/run_backtest.py --freq M --horizon 3
    python scripts/run_backtest.py --with-rf       # also evaluate random forest (slower)

Writes per-product results to data/processed/backtest_<freq>_h<horizon>.csv and
prints which model wins how often and each model's median WAPE.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demandsense.config import FORECAST, PROCESSED_DIR, SAMPLE_FILE  # noqa: E402
from demandsense.evaluation.metrics import wape  # noqa: E402
from demandsense.exceptions import DemandSenseError  # noqa: E402
from demandsense.forecasting.engine import DEFAULT_MODELS, run_forecast  # noqa: E402
from demandsense.ingestion.loader import read_path  # noqa: E402
from demandsense.ingestion.schema_mapping import suggest_mapping  # noqa: E402
from demandsense.processing.cleaning import clean  # noqa: E402
from demandsense.processing.standardize import standardize  # noqa: E402


def honest_holdout(run) -> dict | None:
    """Select the model on folds 1..k-1 only, then score it on fold k.

    The leaderboard WAPE of the selected model is optimistic, because the same
    folds are used both to choose and to score it. This gives an unbiased estimate.
    """
    k = run.folds
    if k < 2:
        return None
    early, late = {}, {}
    complexity = {}
    for r in run.results:
        by_fold = {f.number: f for f in r.folds}
        if k not in by_fold or not any(n < k for n in by_fold):
            continue
        prior = [by_fold[n] for n in by_fold if n < k]
        a = pd.concat([f.actual for f in prior]).to_numpy()
        fc = pd.concat([f.forecast for f in prior]).to_numpy()
        early[r.model] = wape(a, fc)
        late[r.model] = wape(by_fold[k].actual.to_numpy(), by_fold[k].forecast.to_numpy())
        complexity[r.model] = r.complexity
    early = {m: w for m, w in early.items() if w is not None}
    if not early or "Naive" not in late:
        return None
    best = min(early.values())
    near = [m for m, w in early.items() if w <= best * (1 + FORECAST.simplicity_tolerance)]
    pick = min(near, key=lambda m: (complexity[m], early[m]))
    return {
        "product_id": run.series.product_id,
        "picked": pick,
        "picked_wape": late[pick],
        "naive_wape": late["Naive"],
        "combo_wape": late.get("Combination (naive + MA + ETS)"),
    }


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

    rows, holdout, t0 = [], [], time.perf_counter()
    for pid in products:
        try:
            run = run_forecast(df, str(pid), args.freq, args.horizon, models, args.folds)
        except DemandSenseError as exc:
            print(f"  skipped {pid}: {exc}")
            continue
        holdout.append(honest_holdout(run))
        for r in run.results:
            if r.metrics is not None:
                rows.append(
                    {
                        "product_id": str(pid),
                        "model": r.model,
                        "wape": r.metrics.wape,
                        "mase": r.metrics.mase,
                        "chosen": r.model == run.chosen,
                    }
                )
    res = pd.DataFrame(rows)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out = PROCESSED_DIR / f"backtest_{args.freq}_h{args.horizon}.csv"
    res.to_csv(out, index=False)

    n = res["product_id"].nunique()
    summary = res.groupby("model").agg(
        median_wape=("wape", "median"), median_mase=("mase", "median"), times_chosen=("chosen", "sum")
    )
    best = res.loc[res.groupby("product_id")["wape"].idxmin()]["model"].value_counts().rename("lowest_wape")
    summary = summary.join(best).fillna({"lowest_wape": 0}).sort_values("median_wape")
    naive = res[res["model"] == "Naive"].set_index("product_id")["wape"]
    chosen = res[res["chosen"]].set_index("product_id")["wape"]
    beat = (chosen < naive.reindex(chosen.index)).mean()

    print(
        f"\n{n} products · freq {args.freq} · horizon {args.horizon} · {args.folds} folds · "
        f"{time.perf_counter() - t0:.0f}s"
    )
    print(summary.to_string(float_format=lambda v: f"{v:.3f}"))
    print(
        f"\nSelected model beats naive on {beat:.0%} of products. "
        f"Median WAPE: selected {chosen.median():.3f} vs naive {naive.median():.3f}."
    )
    ho = pd.DataFrame(
        [h for h in holdout if h and h["picked_wape"] is not None and h["naive_wape"] is not None]
    )
    if not ho.empty:
        print(f"\nLast fold only (never used for any choice), {len(ho)} products — median WAPE:")
        print(f"  naive                          {ho['naive_wape'].median():.3f}")
        print(
            f"  per-product best (chosen on earlier folds) {ho['picked_wape'].median():.3f}"
            f"  beats naive on {(ho['picked_wape'] < ho['naive_wape']).mean():.0%}"
        )
        if ho["combo_wape"].notna().all():
            print(
                f"  combination (fixed default)    {ho['combo_wape'].median():.3f}"
                f"  beats naive on {(ho['combo_wape'] < ho['naive_wape']).mean():.0%}"
            )
    print(f"Per-product results: {out}")


if __name__ == "__main__":
    main()
