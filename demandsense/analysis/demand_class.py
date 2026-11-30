"""Per-product demand pattern: variability, intermittency class and trend.

Demand classes follow Syntetos & Boylan (2005), widely used in inventory
planning:
  ADI  = average number of periods between non-zero demands
  CV²  = squared coefficient of variation of the NON-ZERO demand sizes
  Smooth       ADI < 1.32 and CV² < 0.49  -> regular; most methods work well
  Erratic      ADI < 1.32 and CV² ≥ 0.49  -> regular timing, very variable size
  Intermittent ADI ≥ 1.32 and CV² < 0.49  -> many zero periods, stable size
  Lumpy        ADI ≥ 1.32 and CV² ≥ 0.49  -> many zeros and variable size; hardest
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from demandsense.processing.aggregation import period_start

ADI_CUTOFF = 1.32
CV2_CUTOFF = 0.49
MIN_PERIODS_TREND = 8
TREND_P_VALUE = 0.05
TREND_MIN_CHANGE = 0.20  # fitted change over the history must be at least ±20% of the mean


def product_series(df: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    """Wide table: rows = periods, columns = products.

    Each product's series starts at its first sale (no zeros before launch) and
    runs to the last date in the dataset (zeros after its last sale are real).
    Cells outside a product's life are NaN.
    """
    p = df.assign(period=period_start(df["date"], freq))
    wide = p.pivot_table(
        index="period", columns="product_id", values="quantity", aggfunc="sum", observed=True
    )
    step = {"D": "D", "W": "7D", "M": "MS"}[freq]
    wide = wide.reindex(pd.date_range(wide.index.min(), wide.index.max(), freq=step))
    first = p.groupby("product_id", observed=True)["period"].min().reindex(wide.columns)
    before_launch = wide.index.to_numpy()[:, None] < first.to_numpy()[None, :]
    wide = wide.fillna(0.0).mask(before_launch)
    wide.columns = wide.columns.astype(str)
    return wide


def classify(adi: float, cv2: float) -> str:
    if np.isnan(adi) or np.isnan(cv2):
        return "Insufficient data"
    if adi < ADI_CUTOFF:
        return "Smooth" if cv2 < CV2_CUTOFF else "Erratic"
    return "Intermittent" if cv2 < CV2_CUTOFF else "Lumpy"


def adi_cv2(y: np.ndarray) -> tuple[float, float]:
    """ADI and CV² of a demand series (NaNs ignored); NaN when undefined."""
    y = np.asarray(y, dtype=float)
    y = y[~np.isnan(y)]
    nonzero = y[y > 0]
    adi = len(y) / len(nonzero) if len(nonzero) else np.nan
    cv2 = (nonzero.std(ddof=1) / nonzero.mean()) ** 2 if len(nonzero) > 1 else np.nan
    return adi, cv2


def pattern_of(y: np.ndarray) -> str:
    """Syntetos–Boylan class of one series ('Insufficient data' if fewer than 8 periods)."""
    y = np.asarray(y, dtype=float)
    if np.count_nonzero(~np.isnan(y)) < MIN_PERIODS_TREND:
        return "Insufficient data"
    return classify(*adi_cv2(y))


def trend_label(values: np.ndarray) -> tuple[str, float, float]:
    """(label, relative change over the history, p-value) from a linear fit."""
    y = values[~np.isnan(values)]
    if len(y) < MIN_PERIODS_TREND or y.mean() == 0:
        return "Insufficient data", np.nan, np.nan
    fit = stats.linregress(np.arange(len(y)), y)
    rel_change = fit.slope * (len(y) - 1) / y.mean()
    if fit.pvalue < TREND_P_VALUE and rel_change >= TREND_MIN_CHANGE:
        label = "Increasing"
    elif fit.pvalue < TREND_P_VALUE and rel_change <= -TREND_MIN_CHANGE:
        label = "Decreasing"
    else:
        label = "Stable"
    return label, float(rel_change), float(fit.pvalue)


def product_patterns(df: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    """One row per product: volume, mean, CV, ADI, CV², demand class, trend."""
    wide = product_series(df, freq)
    rows = []
    for product in wide.columns:
        y = wide[product].to_numpy(dtype=float)
        y = y[~np.isnan(y)]
        n = len(y)
        mean = y.mean() if n else np.nan
        cv = y.std(ddof=1) / mean if n > 1 and mean > 0 else np.nan
        adi, cv2 = adi_cv2(y)
        label, change, pval = trend_label(y)
        rows.append(
            {
                "product_id": product,
                "periods": n,
                "units": float(y.sum()),
                "mean": mean,
                "cv": cv,
                "adi": adi,
                "cv2": cv2,
                "zero_share": float((y == 0).mean()) if n else np.nan,
                "pattern": classify(adi, cv2) if n >= MIN_PERIODS_TREND else "Insufficient data",
                "trend": label,
                "trend_change": change,
                "trend_p": pval,
            }
        )
    out = pd.DataFrame(rows).sort_values("units", ascending=False).reset_index(drop=True)
    if "product_name" in df.columns:
        names = df.groupby("product_id", observed=True)["product_name"].agg(
            lambda s: s.mode().iloc[0] if not s.mode().empty else ""
        )
        names.index = names.index.astype(str)
        out.insert(1, "name", out["product_id"].map(names))
    return out


def attention_list(patterns: pd.DataFrame) -> pd.DataFrame:
    """Products worth a planner's attention, with the reason."""
    reasons = []
    for _, r in patterns.iterrows():
        why = []
        if r["trend"] == "Decreasing":
            why.append("Declining demand")
        if r["pattern"] in ("Lumpy", "Erratic"):
            why.append("Highly variable")
        if r["pattern"] == "Intermittent":
            why.append("Intermittent")
        reasons.append(", ".join(why))
    out = patterns.assign(reason=reasons)
    return out[out["reason"] != ""].reset_index(drop=True)
