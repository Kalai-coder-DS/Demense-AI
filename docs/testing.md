# Testing and performance

## How to run

```bash
pytest                          # everyday suite: unit + UI (Streamlit AppTest) + integration
pytest -m perf                  # performance tests on ~1M rows + 48 extra randomised robustness cases
pytest --cov=demandsense        # line coverage of the core package (needs pytest-cov, in requirements-dev)
ruff check .                    # lint
python scripts/benchmark.py     # time every stage on 1,000,000 rows (add --memory for peak memory)
python scripts/run_backtest.py  # forecast accuracy across all sample products
```

GitHub Actions runs lint and the everyday suite on every push (Python 3.11 and 3.12). The performance suite can be started manually from the **Actions** tab ("Run workflow").

## What is tested

| Layer | Examples |
|---|---|
| **Data ingestion** | Delimiter and encoding detection, including a Windows-1252 character 170 KB into a file. Both Excel engines give the same frame, and the app falls back to openpyxl. Size limits, duplicate headers, empty files. |
| **Validation and cleaning** | Every quality check is counted on a hand-built messy file. Raw data is never modified. Unit totals reconcile (raw − removed = kept). Ambiguous and mixed-timezone dates. |
| **Analysis** | Growth, seasonality (including a growing series with a June peak), robust outliers, demand classes, and trend significance. Every case has an answer you can check by hand. |
| **Forecasting** | Exact baseline values. ETS levels, trends, intervals, reproducibility, and an optional cross-check against statsmodels. Ridge regression learns yearly seasonality. Croston and TSB recursions against hand-worked examples; SBA removes Croston's upward bias; TSB decays when a product stops selling; both beat naive on simulated intermittent demand. |
| **Leakage** | Every value after the first backtest cutoff is replaced with 10⁹. For all 10 models, fold-1 forecasts must not change. |
| **Model selection** | The simplicity tolerance, flagging when a model doesn't beat naive, and falling back to MAE when every backtest window is zero. |
| **Inventory** | Safety stock, reorder point, risk and order rounding against hand calculations. Every status, invalid inputs, real month lengths. |
| **Reports** | Sections are skipped when their inputs are missing. Text is made safe for the PDF font. The generated PDF is read back and checked. CSV formula-injection protection. |
| **UI structure** | Static checks on all 8 pages: header from the registry, the shared empty state, global filters, the error safety net, responsive CSS. All file reads are UTF-8. |
| **Pages** (Streamlit AppTest, on a machine with Streamlit) | Every page renders. The Data flow runs from load to process. Forecast state passes to Evaluation. Inventory, filters and the PDF build work. |
| **Integration** | One session: upload → map → validate → process → every page → PDF. |
| **Robustness** | A single row, all-zero demand, returns only, Unicode names, very short histories. Randomised histories (12 everyday + 48 in `-m perf`) must forecast, plan and profile, or raise a clear error. They must never crash. |

## Bugs found by the Phase 9 tests

1. **Empty history crash.** A product whose only sales fell in one unfinished week caused an `IndexError`. It now raises a clear "no complete periods" message. Found by an edge-case test.
2. **"Best model" with all-zero backtest windows.** WAPE was undefined for every model, so selection raised an error on the Forecast page. It now ranks by MAE and says why. Found by the randomised test.
3. **Windows-only encoding failure.** Files were read without `encoding="utf-8"`. Fixed, and a guard test scans every file.

## Performance

Reference run: 2-core cloud VM, 8 GB RAM, Python 3.13, pandas 3.0. Synthetic data: **1,000,000 transactions, 4,000 products, 2 years** (56 MB CSV).

| Stage | Time | Peak extra memory |
|---|---|---|
| Load CSV (encoding + delimiter detection) | 0.8 s | 121 MB |
| Standardise (parse dates, numbers, IDs) | 1.3 s | 142 MB |
| Validate (quality report) | 0.2 s | 63 MB |
| Clean (logged, reconciled) | 0.5 s | 119 MB |
| Aggregate weekly by product | 0.1 s | 79 MB |
| Overview KPIs | 0.2 s | 46 MB |
| Demand patterns, all 4,000 products | 2.4 s | 79 MB |
| Forecast one product (6 models, 3 folds) | 0.2 s | 17 MB |
| Inventory plan, one product | < 0.01 s | — |
| PDF report | 0.6 s | 35 MB |
| **Total** | **≈ 6.5 s** | **121–142 MB peak per stage** |

Results are cached per dataset and filter, so changing a chart option doesn't repeat this work.

### Optimisations made in Phase 9 (measured, same results)

| Change | Before | After |
|---|---|---|
| Excel reading with calamine (openpyxl as fallback), 200k rows | 11.4 s | 3.1 s |
| Clean each *distinct* ID and text value once and map back (4,000 IDs in 1M rows) | Standardise 4.1 s | 1.3 s |
| Let pandas decode CSV bytes while parsing, instead of building a full text copy | Load peak 403 MB | 121 MB |

Each change was checked on the real sample: it still gives 103,962 cleaned rows, 1,579,841 units and the same 6 inconsistent IDs. The forecast benchmark is unchanged (median WAPE: naive 0.481, per-product best 0.434, combination 0.420).

### Measurement note

Peak memory is measured with `tracemalloc` in a **separate pass**. Tracking memory slows Python down roughly 3×, and timing the same pass made Standardise look like 15 s instead of 1.3 s.

## Coverage

Run `pytest --cov=demandsense --cov-report=term-missing` locally. The forecasting, inventory, analysis, metrics and reporting modules were measured at **92–99% line coverage** with Python's built-in `trace` module. The Phase 9 tests then covered the gaps it showed: report sections built from real objects, the ambiguous-date warning, labelling of missing categories, very short ETS series, and the cleaning-log table.
