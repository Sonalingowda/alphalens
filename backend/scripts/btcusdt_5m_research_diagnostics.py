"""Development-only diagnostics for the frozen BTCUSDT/5m Ridge study."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from btcusdt_5m_exploratory_research import (
    DEV_END_EXCLUSIVE,
    DEV_START,
    FEATURE_NAMES,
    HORIZON,
    MIN_TRAIN,
    PROTECTED_START,
    PURGE_GAP,
    RIDGE_ALPHA,
    TEST_SIZE,
    features,
    load_archives,
)


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    error = actual - predicted
    variance = np.sum((actual - np.mean(actual)) ** 2)
    return {
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "bias": float(np.mean(error)),
        "r2": float(1 - np.sum(error**2) / variance),
        "correlation": float(np.corrcoef(actual, predicted)[0, 1]),
    }


def effective_sample_size(values: np.ndarray) -> dict[str, object]:
    centered = values - np.mean(values)
    size = 1 << (2 * len(centered) - 1).bit_length()
    spectrum = np.fft.rfft(centered, size)
    autocorrelation = np.fft.irfft(spectrum * np.conjugate(spectrum), size)[: len(centered)]
    autocorrelation /= autocorrelation[0]
    positive = []
    for correlation in autocorrelation[1:]:
        if not np.isfinite(correlation) or correlation <= 0:
            break
        positive.append(float(correlation))
    integrated_time = 1.0 + 2.0 * sum(positive)
    return {"count": int(len(values)), "first_nonpositive_lag": int(len(positive) + 1), "positive_autocorrelations_used": int(len(positive)), "integrated_autocorrelation_time": float(integrated_time), "effective_sample_size": float(len(values) / integrated_time)}


def calibration(actual: np.ndarray, predicted: np.ndarray) -> list[dict[str, float]]:
    bins = np.quantile(predicted, np.arange(0.1, 1.0, 0.1))
    labels = np.digitize(predicted, bins, right=True)
    result = []
    for index in range(10):
        mask = labels == index
        result.append({"bin": index + 1, "count": int(np.count_nonzero(mask)), "mean_prediction": float(np.mean(predicted[mask])), "mean_target": float(np.mean(actual[mask])), "mae": float(np.mean(np.abs(actual[mask] - predicted[mask])))})
    return result


def main() -> None:
    directory = Path(sys.argv[1])
    rows, _ = load_archives(directory)
    values = features(rows)
    timestamps = np.array([row.timestamp for row in rows])
    closes = np.array([row.close for row in rows], dtype=np.float64)
    start = next(index for index, timestamp in enumerate(timestamps) if timestamp >= DEV_START)
    end = next((index for index, timestamp in enumerate(timestamps) if timestamp >= DEV_END_EXCLUSIVE), len(timestamps))
    target = np.full(len(rows), np.nan)
    target[:-HORIZON] = np.abs(np.log(closes[HORIZON:] / closes[:-HORIZON]))
    matrix = np.column_stack([values[name] for name in FEATURE_NAMES])
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(target)
    valid[:start] = False
    valid[end:] = False
    indices = np.flatnonzero(valid)
    development_targets = target[indices]
    block_count = len(development_targets) // 12
    block_targets = development_targets[: block_count * 12].reshape(-1, 12).mean(axis=1)

    actual_parts: list[np.ndarray] = []
    prediction_parts: list[np.ndarray] = []
    baseline_parts: list[np.ndarray] = []
    timestamp_parts: list[np.ndarray] = []
    coefficients: list[np.ndarray] = []
    contribution_parts: list[np.ndarray] = []
    fold_records: list[dict[str, object]] = []
    cursor = MIN_TRAIN
    while cursor < len(indices):
        test_indices = indices[cursor : cursor + TEST_SIZE]
        train_indices = indices[: max(0, cursor - PURGE_GAP)]
        if len(test_indices) == 0:
            break
        if len(train_indices) >= MIN_TRAIN:
            scaler = StandardScaler().fit(matrix[train_indices])
            model = Ridge(alpha=RIDGE_ALPHA).fit(scaler.transform(matrix[train_indices]), target[train_indices])
            prediction = model.predict(scaler.transform(matrix[test_indices]))
            atr = 1.5 * values["average_true_range"][test_indices] / closes[test_indices]
            actual_parts.append(target[test_indices])
            prediction_parts.append(prediction)
            baseline_parts.append(atr)
            timestamp_parts.append(timestamps[test_indices])
            coefficients.append(model.coef_)
            contribution_parts.append(scaler.transform(matrix[test_indices]) * model.coef_)
            fold_block_targets = target[test_indices][: (len(test_indices) // 12) * 12].reshape(-1, 12).mean(axis=1)
            fold_records.append({"train_labels": int(len(train_indices)), "test_labels": int(len(test_indices)), "validation_60m_blocks": int(len(fold_block_targets)), "validation_ess": effective_sample_size(fold_block_targets), "ridge": metrics(target[test_indices], prediction), "atr_x1_5": metrics(target[test_indices], atr)})
        cursor += TEST_SIZE

    actual = np.concatenate(actual_parts)
    prediction = np.concatenate(prediction_parts)
    atr = np.concatenate(baseline_parts)
    test_timestamps = np.concatenate(timestamp_parts)
    contributions = np.concatenate(contribution_parts)
    residual = actual - prediction
    correlation = np.corrcoef(matrix[indices].T)
    inverse_correlation = np.linalg.pinv(correlation)
    pooled_calibration = calibration(actual, prediction)
    regime: dict[str, object] = {}
    for regime_start in range(0, 365, 30):
        mask = np.array([(timestamp - DEV_START).days // 30 == regime_start // 30 for timestamp in test_timestamps])
        if np.count_nonzero(mask):
            regime[f"days_{regime_start:03d}_{min(regime_start + 29, 364):03d}"] = {"labels": int(np.count_nonzero(mask)), "ridge": metrics(actual[mask], prediction[mask]), "atr_x1_5": metrics(actual[mask], atr[mask])}
    raw_ess = effective_sample_size(development_targets)
    block_ess = effective_sample_size(block_targets)
    minimum_fold_ess = min(float(record["validation_ess"]["effective_sample_size"]) for record in fold_records)
    payload = {
        "policy": "binance-btcusdt-5m-approved-research-policy-20261130",
        "development_boundary": {"start": DEV_START.isoformat(), "end_exclusive": DEV_END_EXCLUSIVE.isoformat(), "protected_start": PROTECTED_START.isoformat(), "protected_rows_read": 0},
        "ess": {"raw_valid_labels": raw_ess, "non_overlapping_60m_blocks": block_ess, "frozen_development_ess_threshold": 2000, "frozen_validation_fold_ess_threshold": 100, "current_fold_60m_blocks": int(TEST_SIZE // 12), "minimum_observed_validation_fold_ess": minimum_fold_ess, "current_fold_ess_gate_passes": minimum_fold_ess >= 100},
        "pooled_metrics": {"ridge": metrics(actual, prediction), "atr_x1_5": metrics(actual, atr)},
        "residuals": {"count": int(len(residual)), "quantiles": {str(q): float(np.quantile(residual, q)) for q in (0, 0.01, 0.05, 0.5, 0.95, 0.99, 1)}, "absolute_quantiles": {str(q): float(np.quantile(np.abs(residual), q)) for q in (0.5, 0.9, 0.95, 0.99)}, "mean_absolute_residual": float(np.mean(np.abs(residual)))},
        "feature_correlation_matrix": {FEATURE_NAMES[i]: {FEATURE_NAMES[j]: float(correlation[i, j]) for j in range(len(FEATURE_NAMES))} for i in range(len(FEATURE_NAMES))},
        "feature_vif_from_correlation_inverse": {FEATURE_NAMES[i]: float(inverse_correlation[i, i]) for i in range(len(FEATURE_NAMES))},
        "standardized_ridge_coefficients": {FEATURE_NAMES[i]: {"mean": float(np.mean(np.array(coefficients)[:, i])), "std": float(np.std(np.array(coefficients)[:, i]))} for i in range(len(FEATURE_NAMES))},
        "mean_absolute_standardized_feature_contribution": {FEATURE_NAMES[i]: float(np.mean(np.abs(contributions[:, i]))) for i in range(len(FEATURE_NAMES))},
        "fold_count": len(fold_records),
        "folds": fold_records,
        "calibration_deciles": pooled_calibration,
        "regimes": regime,
        "material_change_status": "no alternative model or hyperparameter experiment executed; approval required before changing the frozen initial Ridge protocol",
    }
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
