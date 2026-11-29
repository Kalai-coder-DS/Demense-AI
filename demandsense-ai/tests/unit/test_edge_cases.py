"""Phase 9: edge cases. Unusual inputs must give clear results or clear errors, never crashes."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from demandsense.analysis import eda
from demandsense.analysis.demand_class import product_patterns
from demandsense.evaluation.metrics import evaluate
from demandsense.exceptions import DataValidationError, InsufficientDataError
from demandsense.forecasting.engine import run_forecast
from demandsense.forecasting.ets import ETS
from demandsense.inventory.planning import InventoryInputs, plan_inventory
from demandsense.processing.cleaning import clean
from demandsense.processing.standardize import standardize
from demandsense.reporting import report_data as R
from demandsense.reporting.csv_export import to_csv_bytes
from demandsense.reporting.pdf_report import render_pdf
from demandsense.validation.checks import validate

MAP = {"date": "d", "product_id": "p", "quantity": "q"}


def _pipeline(raw, mapping=MAP, **kw):
    std = standardize(raw, mapping, **kw)
    return std, validate(raw, std, today=date(2030, 1, 1)), clean(std)


def test_single_row_dataset_flows_until_forecasting():
    raw = pd.DataFrame({"d": ["2024-03-01"], "p": ["A"], "q": [5]})
    std, report, res = _pipeline(raw)
    assert report.can_process and res.final_rows == 1 and res.reconciles()
    k = eda.compute_kpis(res.data)
    assert k.total_units == 5 and k.growth is None and k.n_days == 1
    with pytest.raises(InsufficientDataError):
        run_forecast(res.data, "A", "W", 4)


def test_all_zero_demand():
    raw = pd.DataFrame({"d": pd.date_range("2024-01-01", periods=120).astype(str), "p": "A", "q": 0})
    _, report, res = _pipeline(raw)
    assert {i.code for i in report.issues} == {"quantity_zero"}
    assert eda.compute_kpis(res.data).growth is None  # previous period is zero: undefined, not 0%
    assert evaluate([0, 0], [0, 0]).wape is None
    plan = plan_inventory(
        pd.Series([0.0] * 4, index=pd.date_range("2024-05-06", periods=4, freq="7D")),
        0.0,
        "W",
        InventoryInputs(10, 7),
    )
    assert plan.days_of_cover is None and plan.status.startswith("Overstock")


def test_only_returns_raises_clear_error():
    raw = pd.DataFrame({"d": ["2024-01-01", "2024-01-02"], "p": ["A", "A"], "q": [-1, -2]})
    std = standardize(raw, MAP)
    with pytest.raises(DataValidationError, match="No rows remain"):
        clean(std)


def test_unicode_names_survive_pipeline_csv_and_pdf():
    raw = pd.DataFrame(
        {
            "d": pd.date_range("2024-01-01", periods=30).astype(str),
            "p": "CAFÉ-01",
            "q": 3,
            "n": "Crème brûlée 中文 ☕",
        }
    )
    _, _, res = _pipeline(raw, {**MAP, "product_name": "n"})
    assert set(res.data["product_id"].astype(str)) == {"CAFÉ-01"}
    csv = to_csv_bytes(res.data.head(2)).decode("utf-8-sig")
    assert "Crème brûlée 中文 ☕" in csv
    section = R.Section("Products", [f"Top: {res.data['product_name'].iloc[0]}"])
    assert render_pdf(R.build_report("ü.csv", "", [section])).startswith(b"%PDF-")


def test_ambiguous_dates_are_reported_and_user_choice_wins():
    raw = pd.DataFrame({"d": ["01/02/2024", "03/04/2024", "05/06/2024"], "p": "A", "q": 1})
    std, report, _ = _pipeline(raw)
    assert "date_ambiguous" in {i.code for i in report.issues}
    std_day = standardize(raw, MAP, date_mode="dayfirst")
    assert std_day.data["date"].iloc[0] == pd.Timestamp("2024-02-01") and not std_day.date_ambiguous


def test_mixed_timezone_offsets_parse():
    raw = pd.DataFrame({"d": ["2024-01-01T10:00:00+05:30", "2024-01-02T10:00:00+00:00"], "p": "A", "q": 1})
    std, report, _ = _pipeline(raw)
    assert not std.flags["date_invalid"].any() and std.data["date"].dt.tz is None


def test_missing_category_labelled_and_logged():
    raw = pd.DataFrame({"d": ["2024-01-01", "2024-01-02"], "p": "A", "q": 1, "c": ["Toys", None]})
    _, report, res = _pipeline(raw, {**MAP, "category": "c"})
    assert "category_missing" in {i.code for i in report.issues}
    assert set(res.data["category"]) == {"Toys", "Unknown"}
    log = res.log_frame()
    assert list(log.columns) == ["Step", "Rows removed", "Units removed", "Reason"]
    assert log["Step"].str.contains("Unknown").any()


def test_ets_on_very_short_series_falls_back_safely():
    y = pd.Series([5.0, 7, 6, 8, 7, 9], index=pd.date_range("2024-01-01", periods=6, freq="7D"))
    m = ETS("W", 52).fit(y)
    fc = m.predict(3)
    assert len(fc.mean) == 3 and (fc.mean > 0).all() and m.form() == "ETS(A,N,N)"


def test_product_patterns_with_one_week_of_history():
    raw = pd.DataFrame({"d": pd.date_range("2024-01-01", periods=5).astype(str), "p": "A", "q": 2})
    _, _, res = _pipeline(raw)
    pat = product_patterns(res.data, "W")
    assert pat.loc[0, "pattern"] == "Insufficient data" and pat.loc[0, "trend"] == "Insufficient data"


# ---------------------------------------------------------------- report sections with real objects
@pytest.fixture(scope="module")
def real_objects():
    rng = np.random.default_rng(3)
    days = pd.date_range("2022-01-03", "2023-12-31")
    raw = pd.DataFrame(
        {
            "d": np.repeat(days.astype(str), 2),
            "p": np.tile(["A", "B"], len(days)),
            "q": rng.poisson(10, 2 * len(days)),
        }
    )
    raw.loc[3, "q"] = -4
    std, report, res = _pipeline(raw)
    run = run_forecast(res.data, "A", "W", 8)
    state = {"run": run, "freq": "W", "horizon": 8, "product": "A", "name": "", "recommended": run.chosen}
    return report, res, state


def test_quality_section_summarises_report_and_log(real_objects):
    report, res, _ = real_objects
    s = R.quality_section(report, res)
    titles = [t.title for t in s.tables]
    assert titles == ["Validation findings", "Cleaning log"] and "balanced" in s.paragraphs[-1]


def test_forecast_and_evaluation_sections(real_objects):
    _, _, state = real_objects
    f = R.forecast_section(state)
    assert len(f.tables[0].rows) == 8 and f.chart is not None and "Recommended model" in f.paragraphs[0]
    e = R.evaluation_section(state)
    assert sum(1 for row in e.tables[0].rows if row[-1] == "yes") == 1


def test_forecast_section_lists_interval_columns_for_ets(real_objects):
    _, _, state = real_objects
    from demandsense.forecasting.engine import refit_forecast

    ets_state = dict(state)
    run = state["run"]
    ets_run = type(run)(
        run.series,
        run.horizon,
        run.folds,
        run.results,
        "Exponential smoothing (ETS)",
        run.reason,
        refit_forecast(run.series, "Exponential smoothing (ETS)", run.horizon),
        run.warnings,
    )
    ets_state["run"] = ets_run
    assert R.forecast_section(ets_state).tables[0].columns == ["Period start", "Forecast", "Lower", "Upper"]


# ---------------------------------------------------------------- randomised robustness
def _random_history(rng, n_days: int, sparsity: float) -> pd.DataFrame:
    days = pd.date_range("2023-01-01", periods=n_days)
    keep = rng.random(n_days) > sparsity
    if not keep.any():
        keep[rng.integers(n_days)] = True
    q = rng.choice([0, 1, 2, 5, 50, 500], size=keep.sum(), p=[0.3, 0.3, 0.2, 0.1, 0.07, 0.03])
    return pd.DataFrame(
        {"date": days[keep], "product_id": pd.Categorical(["X"] * keep.sum()), "quantity": q * 1.0}
    )


@pytest.mark.parametrize(
    "seed", [*range(12), *(pytest.param(s, marks=pytest.mark.perf) for s in range(12, 60))]
)  # 12 everyday cases; 48 more with `pytest -m perf`
def test_random_histories_never_crash(seed):
    """Every random history must produce a forecast + plan + profile, or raise a clear DemandSense error."""
    from demandsense.analysis.product_insights import insights, product_profile
    from demandsense.exceptions import DemandSenseError
    from demandsense.forecasting.engine import choose
    from demandsense.inventory.planning import forecast_sigma

    rng = np.random.default_rng(seed)
    df = _random_history(rng, int(rng.integers(1, 800)), float(rng.uniform(0, 0.97)))
    insights(product_profile(df, "X"))
    for freq, h in (("D", 14), ("W", 8), ("M", 3)):
        try:
            run = run_forecast(df, "X", freq, h)
        except DemandSenseError:
            continue
        assert len(run.forecast.mean) == h and np.isfinite(run.forecast.mean).all()
        chosen, _, _ = choose(run.results, "best")
        preds = chosen.predictions()
        plan = plan_inventory(
            run.forecast.mean,
            forecast_sigma(preds["actual"], preds["forecast"]),
            freq,
            InventoryInputs(float(rng.integers(0, 500)), int(rng.integers(1, 60))),
        )
        assert plan.reorder_point >= 0 and plan.suggested_order >= 0
