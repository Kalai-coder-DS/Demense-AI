"""Evaluate forecasting across many products (used by the app and scripts/run_backtest.py).

Two views:
  * Leaderboard view: pooled backtest WAPE per model and product.
  * Honest last-fold view: a per-product "best" model is chosen on folds 1..k-1
    only and scored on fold k; the fixed combination and naive are scored on the
    same fold. Fold k plays no part in any choice, so these numbers are unbiased.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from demandsense.analysis.demand_class import pattern_of
from demandsense.config import FORECAST
from demandsense.evaluation.metrics import wape
from demandsense.exceptions import DemandSenseError
from demandsense.forecasting.baselines import Combination, Naive
from demandsense.forecasting.engine import DEFAULT_MODELS, ForecastRun, run_forecast
from demandsense.forecasting.intermittent import SBA, TSB

# Each strategy is scored on the last fold with two metrics:
#   *_wape   Σ|error| / Σ|actual|. Standard, but for products that rarely sell it rewards
#            forecasting zero (a zero forecast scores exactly 1.0).
#   *_srmse  RMSE / mean demand before the last fold. Rewards getting the average rate right,
#            which is what inventory planning needs; used alongside WAPE for intermittent demand.
STRATEGY_KEYS = ("picked", "naive", "combo", "sba", "tsb")
HOLDOUT_COLUMNS = [
    "product_id",
    "pattern",
    "picked",
    *[f"{k}_{m}" for k in STRATEGY_KEYS for m in ("wape", "srmse")],
]
INTERMITTENT_CLASSES = ("Intermittent", "Lumpy")


@dataclass
class PortfolioResult:
    per_model: pd.DataFrame  # product_id, model, wape, mase, chosen
    holdout: pd.DataFrame  # HOLDOUT_COLUMNS: last-fold WAPE per strategy + demand class
    skipped: list[tuple[str, str]]  # (product, reason)

    def summary(self) -> pd.DataFrame:
        res = self.per_model
        if res.empty:
            return pd.DataFrame()
        out = res.groupby("model").agg(
            median_wape=("wape", "median"), median_mase=("mase", "median"), products=("product_id", "nunique")
        )
        wins = res.loc[res.groupby("product_id")["wape"].idxmin(), "model"].value_counts()
        out["lowest_wape"] = wins.reindex(out.index).fillna(0).astype(int)
        return out.sort_values("median_wape")

    def holdout_summary(self, patterns: tuple[str, ...] | None = None) -> pd.DataFrame:
        """Last-fold comparison; `patterns` restricts it to products of those demand classes."""
        h = self.holdout.dropna(subset=["naive_wape"])
        if patterns is not None:
            h = h[h["pattern"].isin(patterns)]
        if h.empty:
            return pd.DataFrame()
        labels = {
            "naive": "Naive",
            "picked": "Per-product best (chosen on earlier folds)",
            "combo": "Combination (fixed default)",
            "sba": "SBA (fixed)",
            "tsb": "TSB (fixed)",
        }
        rows = []
        for key, label in labels.items():
            c = h.dropna(subset=[f"{key}_wape"])
            if c.empty:
                continue
            beats = None if key == "naive" else (c[f"{key}_wape"] < c["naive_wape"]).mean()
            rows.append((label, c[f"{key}_wape"].median(), beats, c[f"{key}_srmse"].median()))
        return pd.DataFrame(rows, columns=["strategy", "median_wape", "beats_naive", "median_srmse"])


def honest_holdout(run: ForecastRun) -> dict | None:
    k = run.folds
    if k < 2:
        return None
    early, late, late_rmse, complexity = {}, {}, {}, {}
    for r in run.results:
        by_fold = {f.number: f for f in r.folds}
        prior = [by_fold[n] for n in sorted(by_fold) if n < k]
        if k not in by_fold or not prior:
            continue
        early[r.model] = wape(
            pd.concat([f.actual for f in prior]).to_numpy(), pd.concat([f.forecast for f in prior]).to_numpy()
        )
        a, f = by_fold[k].actual.to_numpy(), by_fold[k].forecast.to_numpy()
        late[r.model] = wape(a, f)
        late_rmse[r.model] = float(np.sqrt(np.mean((a - f) ** 2)))
        complexity[r.model] = r.complexity
    early = {m: w for m, w in early.items() if w is not None and late.get(m) is not None}
    if not early or Naive.name not in late:
        return None
    best = min(early.values())
    near = [m for m, w in early.items() if w <= best * (1 + FORECAST.simplicity_tolerance)]
    pick = min(near, key=lambda m: (complexity[m], early[m]))
    # demand class and scale from the history BEFORE the last fold (known at decision time)
    before = run.series.y.to_numpy()[: len(run.series.y) - run.horizon]
    scale = float(before.mean()) if len(before) and before.mean() > 0 else np.nan
    out = {"product_id": run.series.product_id, "pattern": pattern_of(before), "picked": pick}
    names = {"picked": pick, "naive": Naive.name, "combo": Combination.name, "sba": SBA.name, "tsb": TSB.name}
    for key, model in names.items():
        out[f"{key}_wape"] = late.get(model)
        out[f"{key}_srmse"] = late_rmse[model] / scale if model in late_rmse else None
    return out


def evaluate_portfolio(
    df: pd.DataFrame,
    products: Iterable[str],
    freq: str = "W",
    horizon: int | None = None,
    models: tuple[str, ...] = DEFAULT_MODELS,
    folds: int | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> PortfolioResult:
    products = [str(p) for p in products]
    rows, holdout, skipped = [], [], []
    for i, pid in enumerate(products, start=1):
        if progress:
            progress(i, len(products), pid)
        try:
            run = run_forecast(df, pid, freq, horizon, models, folds)
        except (DemandSenseError, ValueError) as exc:
            skipped.append((pid, str(exc)))
            continue
        h = honest_holdout(run)
        if h:
            holdout.append(h)
        for r in run.results:
            if r.metrics is not None and r.metrics.wape is not None:
                rows.append(
                    {
                        "product_id": pid,
                        "model": r.model,
                        "wape": r.metrics.wape,
                        "mase": r.metrics.mase,
                        "chosen": r.model == run.chosen,
                    }
                )
    return PortfolioResult(
        per_model=pd.DataFrame(rows, columns=["product_id", "model", "wape", "mase", "chosen"]),
        holdout=pd.DataFrame(holdout, columns=HOLDOUT_COLUMNS),
        skipped=skipped,
    )
