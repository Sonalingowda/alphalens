"""Bounded nonlinear BTCUSDT/5m development experiment."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.preprocessing import StandardScaler

from btcusdt_5m_exploratory_research import DEV_END_EXCLUSIVE, effective_sample_size
from btcusdt_5m_nonlinear_feature_screen import START, screen_features
from btcusdt_5m_exploratory_research import load_archives

MIN_TRAIN = 365 * 24 * 12
OUTER_TEST = 180 * 24 * 12
PURGE_GAP = 250
INNER_TEST = 90 * 24 * 12
LEARNING_RATES = (0.03, 0.05)
MAX_LEAF_NODES = (7, 15)
MIN_SAMPLES_LEAF = (100, 250)
L2_REGULARIZATION = (0.0, 0.001)

FEATURE_SETS = {
    "control_five": ("average_true_range", "candle_range_fraction", "bollinger_band_width", "rolling_standard_deviation_20", "average_directional_index"),
    "volatility_horizons": ("realized_vol_3", "realized_vol_12", "realized_vol_60", "volatility_ratio_12_60", "volatility_regime_transition", "parkinson_volatility_20", "garman_klass_volatility_20"),
    "volume_anomalies": ("volume_ratio_20", "volume_zscore_20", "volume_range_interaction"),
    "momentum_trend": ("log_return_3", "log_return_12", "log_return_60", "ema_gap_12_50", "macd_histogram_fraction", "rolling_log_trend_60", "trend_regime_interaction"),
    "candle_geometry": ("candle_body_fraction", "upper_wick_fraction", "lower_wick_fraction", "range_fraction"),
    "combined_thematic": ("average_true_range", "candle_range_fraction", "bollinger_band_width", "rolling_standard_deviation_20", "average_directional_index", "realized_vol_3", "realized_vol_12", "realized_vol_60", "volatility_ratio_12_60", "volatility_regime_transition", "parkinson_volatility_20", "garman_klass_volatility_20", "volume_ratio_20", "volume_zscore_20", "volume_range_interaction", "log_return_3", "log_return_12", "log_return_60", "ema_gap_12_50", "macd_histogram_fraction", "rolling_log_trend_60", "trend_regime_interaction", "candle_body_fraction", "upper_wick_fraction", "lower_wick_fraction", "range_fraction", "momentum_volatility_interaction"),
}


def metric(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    error = actual - predicted
    variance = np.sum((actual - np.mean(actual)) ** 2)
    correlation = float(np.corrcoef(actual, predicted)[0, 1]) if np.std(actual) > 0 and np.std(predicted) > 0 else float("nan")
    return {"mae": float(np.mean(np.abs(error))), "r2": float(1 - np.sum(error**2) / variance), "correlation": correlation, "bias": float(np.mean(error))}


def calibration(actual: np.ndarray, predicted: np.ndarray) -> dict[str, object]:
    edges = np.quantile(predicted, np.arange(0.1, 1.0, 0.1))
    labels = np.digitize(predicted, edges, right=True)
    bins = []
    for index in range(10):
        mask = labels == index
        bins.append({"count": int(np.count_nonzero(mask)), "mean_prediction": float(np.mean(predicted[mask])) if np.count_nonzero(mask) else None, "mean_target": float(np.mean(actual[mask])) if np.count_nonzero(mask) else None})
    means = [entry["mean_target"] for entry in bins if entry["mean_target"] is not None]
    return {"monotonic_target_means": all(left <= right for left, right in zip(means, means[1:])), "bins": bins}


def tail(actual: np.ndarray, predicted: np.ndarray) -> dict[str, object]:
    output = {}
    for quantile in (0.9, 0.95):
        mask = actual >= np.quantile(actual, quantile)
        output[str(quantile)] = metric(actual[mask], predicted[mask])
    return output


def configurations() -> list[dict[str, object]]:
    return [{"learning_rate": rate, "max_leaf_nodes": leaves, "min_samples_leaf": minimum, "l2_regularization": l2} for rate in LEARNING_RATES for leaves in MAX_LEAF_NODES for minimum in MIN_SAMPLES_LEAF for l2 in L2_REGULARIZATION]


def fit(config: dict[str, object], x: np.ndarray, y: np.ndarray) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(**config, max_iter=200, early_stopping=False, random_state=0).fit(x, y)


def inner_select(feature_names, config_grid, train_indices, matrix, target):
    split = len(train_indices) - INNER_TEST
    inner_train = train_indices[: split - PURGE_GAP]
    inner_test = train_indices[split:]
    scores = []
    for config in config_grid:
        model = fit(config, matrix[inner_train], target[inner_train])
        scores.append((float(np.mean(np.abs(target[inner_test] - model.predict(matrix[inner_test])))), config))
    return min(scores, key=lambda item: item[0])


def main() -> None:
    started = time.monotonic()
    rows, archives = load_archives(Path(sys.argv[1]))
    timestamps, target, all_features = screen_features(rows)
    end = next((index for index, value in enumerate(timestamps) if value >= DEV_END_EXCLUSIVE), len(timestamps))
    start = next(index for index, value in enumerate(timestamps) if value >= START)
    usable = np.isfinite(target) & (np.arange(len(rows)) >= start) & (np.arange(len(rows)) < end)
    for names in FEATURE_SETS.values():
        usable &= np.column_stack([np.isfinite(all_features[name]) for name in names]).all(axis=1)
    indices = np.flatnonzero(usable)
    configs = configurations()
    predictions = {name: [] for name in FEATURE_SETS}
    actual_parts = []
    fold_records = []
    importance_records = []
    cursor = MIN_TRAIN + PURGE_GAP
    while cursor < len(indices):
        test_indices = indices[cursor : cursor + OUTER_TEST]
        train_indices = indices[: cursor - PURGE_GAP]
        if len(test_indices) < OUTER_TEST or len(train_indices) < MIN_TRAIN:
            break
        fold = {"test_start": timestamps[test_indices[0]].isoformat(), "test_end": timestamps[test_indices[-1]].isoformat(), "test_labels": int(len(test_indices)), "selected": {}, "metrics": {}}
        blocks = target[test_indices][: (len(test_indices) // 12) * 12].reshape(-1, 12).mean(axis=1)
        fold["validation_ess"] = effective_sample_size(blocks)
        actual_parts.append(target[test_indices])
        for set_name, names in FEATURE_SETS.items():
            matrix = np.column_stack([all_features[name] for name in names])
            scaler = StandardScaler().fit(matrix[train_indices])
            train_scaled = scaler.transform(matrix[train_indices])
            test_scaled = scaler.transform(matrix[test_indices])
            score, config = inner_select(names, configs, train_indices, matrix, target)
            model = fit(config, train_scaled, target[train_indices])
            prediction = model.predict(test_scaled)
            predictions[set_name].append(prediction)
            fold["selected"][set_name] = {"inner_mae": score, "config": config, "feature_count": len(names)}
            fold["metrics"][set_name] = metric(target[test_indices], prediction)
            if set_name == "combined_thematic":
                permutation = permutation_importance(model, test_scaled, target[test_indices], scoring="neg_mean_absolute_error", n_repeats=3, random_state=0)
                importance_records.append({"fold": len(fold_records) + 1, "features": {name: float(value) for name, value in zip(names, permutation.importances_mean, strict=True)}})
        fold_records.append(fold)
        cursor += OUTER_TEST
    actual = np.concatenate(actual_parts)
    pooled = {name: metric(actual, np.concatenate(values)) for name, values in predictions.items()}
    pooled_calibration = {name: calibration(actual, np.concatenate(values)) for name, values in predictions.items()}
    pooled_tail = {name: tail(actual, np.concatenate(values)) for name, values in predictions.items()}
    payload = {"manifest": {"feature_sets": FEATURE_SETS, "grid": configurations(), "outer_min_train_days": 365, "outer_test_days": 180, "inner_test_days": 90, "purge_gap": PURGE_GAP, "max_fits": len(FEATURE_SETS) * len(configs) * 2, "protected_rows_read": 0}, "source": {"archives": archives, "rows": len(rows), "valid_labels": int(len(indices)), "development_start": START.isoformat(), "protected_start": DEV_END_EXCLUSIVE.isoformat()}, "fold_count": len(fold_records), "folds": fold_records, "pooled": pooled, "calibration": pooled_calibration, "tail": pooled_tail, "combined_feature_permutation_importance": importance_records, "runtime_seconds": time.monotonic() - started, "reproducibility": {"random_state": 0, "python": sys.version, "screen_source": "btcusdt_5m_nonlinear_feature_screen.py"}}
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
