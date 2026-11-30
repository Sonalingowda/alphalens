"""Development-only feature feasibility screen; no model fitting or promotion."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from btcusdt_5m_exploratory_research import DEV_END_EXCLUSIVE, HORIZON, features as frozen_features, load_archives

START = __import__("datetime").datetime(2024, 10, 5, tzinfo=__import__("datetime").timezone.utc)


def rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    result = np.full(len(values), np.nan)
    for index in range(window - 1, len(values)):
        result[index] = np.mean(values[index - window + 1 : index + 1])
    return result


def rolling_std(values: np.ndarray, window: int) -> np.ndarray:
    result = np.full(len(values), np.nan)
    for index in range(window - 1, len(values)):
        result[index] = np.std(values[index - window + 1 : index + 1], ddof=0)
    return result


def ema(values: np.ndarray, period: int) -> np.ndarray:
    result = np.full(len(values), np.nan)
    result[period - 1] = np.mean(values[:period])
    weight = 2.0 / (period + 1)
    for index in range(period, len(values)):
        result[index] = weight * values[index] + (1 - weight) * result[index - 1]
    return result


def screen_features(rows):
    timestamp = np.array([row.timestamp for row in rows])
    open_ = np.array([row.open for row in rows], dtype=float)
    high = np.array([row.high for row in rows], dtype=float)
    low = np.array([row.low for row in rows], dtype=float)
    close = np.array([row.close for row in rows], dtype=float)
    volume = np.array([row.volume for row in rows], dtype=float)
    log_close = np.log(close)
    log_return = np.full(len(rows), np.nan)
    log_return[1:] = np.diff(log_close)
    target = np.full(len(rows), np.nan)
    target[:-HORIZON] = np.abs(np.log(close[HORIZON:] / close[:-HORIZON]))
    atr = np.full(len(rows), np.nan)
    tr = np.maximum.reduce((high - low, np.abs(high - np.roll(close, 1)), np.abs(low - np.roll(close, 1))))
    tr[0] = np.nan
    for index in range(14, len(rows)):
        atr[index] = np.mean(tr[index - 13 : index + 1])
    range_fraction = (high - low) / open_
    body_fraction = (close - open_) / open_
    upper_wick = (high - np.maximum(open_, close)) / open_
    lower_wick = (np.minimum(open_, close) - low) / open_
    vol20 = rolling_mean(volume, 20)
    vol_std20 = rolling_std(volume, 20)
    features = {
        **frozen_features(rows),
        "realized_vol_3": rolling_std(log_return, 3) * np.sqrt(3),
        "realized_vol_12": rolling_std(log_return, 12) * np.sqrt(12),
        "realized_vol_60": rolling_std(log_return, 60) * np.sqrt(60),
        "volatility_ratio_12_60": rolling_std(log_return, 12) / rolling_std(log_return, 60),
        "volume_ratio_20": volume / vol20,
        "volume_zscore_20": (volume - vol20) / vol_std20,
        "log_return_3": log_close - np.roll(log_close, 3),
        "log_return_12": log_close - np.roll(log_close, 12),
        "log_return_60": log_close - np.roll(log_close, 60),
        "candle_body_fraction": body_fraction,
        "upper_wick_fraction": upper_wick,
        "lower_wick_fraction": lower_wick,
        "range_fraction": range_fraction,
        "ema_gap_12_50": ema(close, 12) / ema(close, 50) - 1,
        "macd_histogram_fraction": (ema(close, 12) - ema(close, 26)) / close,
        "rolling_log_trend_60": (log_close - np.roll(log_close, 60)) / 60,
        "parkinson_volatility_20": rolling_std(np.log(high / low), 20) / np.sqrt(4 * np.log(2)),
        "garman_klass_volatility_20": np.sqrt(np.maximum(rolling_mean(0.5 * np.log(high / low) ** 2 - (2 * np.log(2) - 1) * np.log(close / open_) ** 2, 20), 0)),
    }
    features["volatility_regime_transition"] = features["realized_vol_12"] - features["realized_vol_60"]
    features["volume_range_interaction"] = features["volume_zscore_20"] * range_fraction
    features["momentum_volatility_interaction"] = features["log_return_12"] * features["volatility_ratio_12_60"]
    features["trend_regime_interaction"] = features["ema_gap_12_50"] * features["volatility_ratio_12_60"]
    return timestamp, target, features


def main() -> None:
    rows, archives = load_archives(Path(sys.argv[1]))
    timestamp, target, features = screen_features(rows)
    end = next((index for index, value in enumerate(timestamp) if value >= DEV_END_EXCLUSIVE), len(timestamp))
    start = next(index for index, value in enumerate(timestamp) if value >= START)
    usable_target = np.isfinite(target) & (np.arange(len(rows)) >= start) & (np.arange(len(rows)) < end)
    records = {}
    for name, values in features.items():
        usable = usable_target & np.isfinite(values)
        correlation = float(np.corrcoef(values[usable], target[usable])[0, 1]) if np.count_nonzero(usable) else float("nan")
        records[name] = {"valid_labels": int(np.count_nonzero(usable)), "coverage": float(np.count_nonzero(usable) / np.count_nonzero(usable_target)), "target_correlation": correlation}
    names = list(features)
    matrix = np.column_stack([features[name] for name in names])
    complete = np.isfinite(matrix).all(axis=1) & usable_target
    correlation_matrix = np.corrcoef(matrix[complete].T)
    redundant_pairs = [{"left": names[i], "right": names[j], "absolute_correlation": float(abs(correlation_matrix[i, j]))} for i in range(len(names)) for j in range(i + 1, len(names)) if abs(correlation_matrix[i, j]) >= 0.9]
    print(json.dumps({"screen": "development-only-nonlinear-feature-feasibility-v1", "source_archives": archives, "development_start": START.isoformat(), "protected_start": DEV_END_EXCLUSIVE.isoformat(), "protected_rows_read": 0, "valid_target_labels": int(np.count_nonzero(usable_target)), "feature_records": records, "redundant_pairs_abs_correlation_ge_0.9": redundant_pairs, "no_model_fitting": True}, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
