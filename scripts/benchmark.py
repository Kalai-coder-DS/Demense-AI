"""Time every pipeline stage on a large synthetic dataset and report peak memory.

Usage (project folder, virtual environment active):
    python scripts/benchmark.py                  # 1,000,000 rows, 4,000 products
    python scripts/benchmark.py --rows 200000 --products 500
    python scripts/benchmark.py --memory         # also measure peak memory per stage (slower)

Prints seconds per stage (and, with --memory, peak extra memory). Memory tracking
slows Python down considerably, so it runs as a separate pass and never distorts
the timings. Results depend on the machine; docs/testing.md records a reference run.
"""

from __future__ import annotations

import argparse
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demandsense.analysis import eda  # noqa: E402
from demandsense.analysis.demand_class import product_patterns  # noqa: E402
from demandsense.analysis.product_insights import product_profile  # noqa: E402
from demandsense.forecasting.engine import choose, run_forecast  # noqa: E402
from demandsense.ingestion.loader import read_csv_bytes  # noqa: E402
from demandsense.ingestion.schema_mapping import suggest_mapping  # noqa: E402
from demandsense.inventory.planning import InventoryInputs, forecast_sigma, plan_inventory  # noqa: E402
from demandsense.processing.aggregation import aggregate_demand  # noqa: E402
from demandsense.processing.cleaning import clean  # noqa: E402
from demandsense.processing.standardize import standardize  # noqa: E402
from demandsense.reporting import report_data as R  # noqa: E402
from demandsense.reporting.pdf_report import render_pdf  # noqa: E402
from demandsense.validation.checks import validate  # noqa: E402


def synthetic(rows: int, products: int) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    return pd.DataFrame(
        {
            "InvoiceDate": (
                pd.Timestamp("2009-12-01") + pd.to_timedelta(rng.integers(0, 740 * 24 * 60, rows), unit="min")
            ).strftime("%Y-%m-%d %H:%M"),
            "StockCode": rng.choice([str(c) for c in range(20000, 20000 + products)], rows),
            "Description": "ITEM",
            "Quantity": rng.integers(-5, 50, rows),
            "Price": rng.random(rows) * 10,
            "Country": rng.choice(["United Kingdom", "France", "Germany"], rows),
        }
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=1_000_000)
    ap.add_argument("--products", type=int, default=4000)
    ap.add_argument("--memory", action="store_true", help="second pass measuring peak memory per stage")
    args = ap.parse_args()

    results: list[tuple[str, float, float]] = []
    store: dict = {}

    def stage(name, fn):
        t = time.perf_counter()
        out = fn()
        secs = time.perf_counter() - t
        peak = None
        if args.memory:  # separate pass so tracking overhead never affects the timing
            tracemalloc.start()
            fn()
            peak = tracemalloc.get_traced_memory()[1] / 1024**2
            tracemalloc.stop()
        results.append((name, secs, peak))
        mem = f"{peak:8.0f} MB" if peak is not None else ""
        print(f"  {name:50s} {secs:7.2f}s  {mem}", flush=True)
        return out

    print(f"Benchmark: {args.rows:,} rows, {args.products:,} products")
    raw_df = synthetic(args.rows, args.products)
    csv = raw_df.to_csv(index=False).encode()
    del raw_df
    print(
        f"  (CSV size {len(csv) / 1024**2:.0f} MB; the app's 50 MB upload limit is lifted for this benchmark)"
    )
    import demandsense.ingestion.loader as loader
    from demandsense.config import DataSettings

    loader.DATA = DataSettings(max_upload_mb=1024)

    loaded = stage("Load CSV (encoding + delimiter detection)", lambda: read_csv_bytes(csv, "bench.csv"))
    raw = loaded.df
    mapping = suggest_mapping(raw.columns)
    std = stage("Standardise (parse dates, numbers, IDs)", lambda: standardize(raw, mapping))
    stage("Validate (quality report)", lambda: validate(raw, std))
    res = stage("Clean (logged, reconciled)", lambda: clean(std))
    df = res.data
    stage("Aggregate weekly by product", lambda: aggregate_demand(df, "W"))
    store["kpis"] = stage("Overview KPIs", lambda: eda.compute_kpis(df))
    store["patterns"] = stage("Demand patterns, all products (weekly)", lambda: product_patterns(df, "W"))
    top = df.groupby("product_id", observed=True)["quantity"].sum().idxmax()
    stage("Product profile (one product)", lambda: product_profile(df, str(top)))
    run = stage(
        "Forecast one product (8 models + combo, 3 folds)", lambda: run_forecast(df, str(top), "W", 12)
    )
    chosen, _, _ = choose(run.results, "combination")
    preds = chosen.predictions()
    stage(
        "Inventory plan (one product)",
        lambda: plan_inventory(
            run.forecast.mean,
            forecast_sigma(preds["actual"], preds["forecast"]),
            "W",
            InventoryInputs(500, 14),
        ),
    )
    weekly = eda.total_demand(df, "W")
    state = {
        "run": run,
        "freq": "W",
        "horizon": 12,
        "product": str(top),
        "name": "",
        "recommended": run.chosen,
    }
    stage(
        "PDF report (all sections)",
        lambda: render_pdf(
            R.build_report(
                "bench.csv",
                "",
                [
                    R.dataset_section(df, "bench.csv", mapping),
                    R.quality_section(None, res),
                    R.trends_section(store["kpis"], weekly, eda.breakdown(df, "product_id")),
                    R.forecast_section(state),
                    R.evaluation_section(state),
                    R.products_section(store["patterns"]),
                ],
            )
        ),
    )

    total = sum(s for _, s, _ in results)
    peaks = [m for *_, m in results if m is not None]
    extra = f"  peak stage memory {max(peaks):.0f} MB" if peaks else ""
    print(f"\n  {'Total':50s} {total:7.2f}s{extra}")


if __name__ == "__main__":
    main()
