"""Approved development-only expanded nested research for BTCUSDT/5m."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import ElasticNet, HuberRegressor, Ridge
from sklearn.preprocessing import StandardScaler

from btcusdt_5m_exploratory_research import (
    DEV_END_EXCLUSIVE,
    FEATURE_NAMES,
    HORIZON,
    effective_sample_size,
    features,
    load_archives,
)

EXPANDED_START = __import__("datetime").datetime(2024, 10, 5, tzinfo=__import__("datetime").timezone.utc)
PROTECTED_START = DEV_END_EXCLUSIVE
MIN_TRAIN = 365 * 24 * 12
OUTER_TEST = 180 * 24 * 12
OUTER_STEP = OUTER_TEST
INNER_TEST = 90 * 24 * 12
PURGE_GAP = 250
RIDGE_ALPHAS = (0.01, 0.1, 1.0, 10.0, 100.0)
ELASTIC_ALPHAS = (0.00001, 0.0001, 0.001, 0.01, 0.1)
ELASTIC_L1_RATIOS = (0.1, 0.5, 0.9)
HUBER_EPSILONS = (1.35, 1.5, 2.0)
HUBER_ALPHAS = (0.000001, 0.00001, 0.0001, 0.001)


def metric(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    error = actual - predicted
    variance = np.sum((actual - np.mean(actual)) ** 2)
    correlation = float(np.corrcoef(actual, predicted)[0, 1]) if np.std(predicted) > 0 and np.std(actual) > 0 else float("nan")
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


def tail_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, object]:
    result = {}
    for quantile in (0.9, 0.95):
        threshold = np.quantile(actual, quantile)
        mask = actual >= threshold
        result[str(quantile)] = {"count": int(np.count_nonzero(mask)), "actual_threshold": float(threshold), "metrics": metric(actual[mask], predicted[mask])}
    return result


def fit_model(kind: str, params: tuple[float, ...], x: np.ndarray, y: np.ndarray):
    if kind == "ridge":
        return Ridge(alpha=params[0]).fit(x, y)
    if kind == "elastic_net":
        return ElasticNet(alpha=params[0], l1_ratio=params[1], max_iter=10000, tol=1e-6, random_state=0).fit(x, y)
    return HuberRegressor(epsilon=params[0], alpha=params[1], max_iter=1000, tol=1e-6).fit(x, y)


def candidates() -> list[tuple[str, tuple[float, ...]]]:
    return [("ridge", (alpha,)) for alpha in RIDGE_ALPHAS] + [("elastic_net", (alpha, ratio)) for alpha in ELASTIC_ALPHAS for ratio in ELASTIC_L1_RATIOS] + [("huber", (epsilon, alpha)) for epsilon in HUBER_EPSILONS for alpha in HUBER_ALPHAS]


def select_inner(kind: str, grid: list[tuple[str, tuple[float, ...]]], train_indices: np.ndarray, matrix: np.ndarray, target: np.ndarray) -> tuple[float, ...]:
    choices = [(params, metric(*_inner_score(kind, params, train_indices, matrix, target))["mae"]) for _, params in grid if _ == kind]
    return min(choices, key=lambda item: item[1])[0]


def _inner_score(kind: str, params: tuple[float, ...], train_indices: np.ndarray, matrix: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    split = len(train_indices) - INNER_TEST
    inner_train = train_indices[: max(0, split - PURGE_GAP)]
    inner_test = train_indices[split:]
    if len(inner_train) < INNER_TEST:
        inner_train = train_indices[: max(1, len(train_indices) - PURGE_GAP - INNER_TEST)]
    scaler = StandardScaler().fit(matrix[inner_train])
    model = fit_model(kind, params, scaler.transform(matrix[inner_train]), target[inner_train])
    return target[inner_test], model.predict(scaler.transform(matrix[inner_test]))


def main() -> None:
    directory = Path(sys.argv[1])
    rows, archives = load_archives(directory)
    values = features(rows)
    timestamps = np.array([row.timestamp for row in rows])
    closes = np.array([row.close for row in rows], dtype=np.float64)
    start = next(index for index, timestamp in enumerate(timestamps) if timestamp >= EXPANDED_START)
    end = next((index for index, timestamp in enumerate(timestamps) if timestamp >= PROTECTED_START), len(timestamps))
    target = np.full(len(rows), np.nan)
    target[:-HORIZON] = np.abs(np.log(closes[HORIZON:] / closes[:-HORIZON]))
    matrix = np.column_stack([values[name] for name in FEATURE_NAMES])
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(target)
    valid[:start] = False
    valid[end:] = False
    indices = np.flatnonzero(valid)
    grid = candidates()
    outer_records = []
    predictions: dict[str, list[np.ndarray]] = {"ridge": [], "elastic_net": [], "huber": [], "atr_x1_5": [], "rolling_mean_50": [], "actual": []}
    prediction_timestamps: list[np.ndarray] = []
    cursor = MIN_TRAIN + PURGE_GAP
    while cursor < len(indices):
        test_indices = indices[cursor : cursor + OUTER_TEST]
        train_indices = indices[: max(0, cursor - PURGE_GAP)]
        if len(test_indices) < OUTER_TEST or len(train_indices) < MIN_TRAIN:
            break
        selected = {}
        fold_metrics = {}
        for kind in ("ridge", "elastic_net", "huber"):
            params = select_inner(kind, grid, train_indices, matrix, target)
            scaler = StandardScaler().fit(matrix[train_indices])
            model = fit_model(kind, params, scaler.transform(matrix[train_indices]), target[train_indices])
            prediction = model.predict(scaler.transform(matrix[test_indices]))
            selected[kind] = params
            fold_metrics[kind] = metric(target[test_indices], prediction)
            predictions[kind].append(prediction)
        atr = 1.5 * values["average_true_range"][test_indices] / closes[test_indices]
        rolling = np.full(len(test_indices), np.mean(target[train_indices[-50:]]))
        predictions["atr_x1_5"].append(atr)
        predictions["rolling_mean_50"].append(rolling)
        predictions["actual"].append(target[test_indices])
        prediction_timestamps.append(timestamps[test_indices])
        blocks = target[test_indices][: (len(test_indices) // 12) * 12].reshape(-1, 12).mean(axis=1)
        outer_records.append({"train_labels": int(len(train_indices)), "test_labels": int(len(test_indices)), "test_start": timestamps[test_indices[0]].isoformat(), "test_end": timestamps[test_indices[-1]].isoformat(), "validation_60m_blocks": int(len(blocks)), "validation_ess": effective_sample_size(blocks), "selected": {name: list(params) for name, params in selected.items()}, "metrics": {**fold_metrics, "atr_x1_5": metric(target[test_indices], atr), "rolling_mean_50": metric(target[test_indices], rolling)}})
        cursor += OUTER_STEP
    actual = np.concatenate(predictions["actual"])
    pooled = {name: metric(actual, np.concatenate(predictions[name])) for name in ("ridge", "elastic_net", "huber", "atr_x1_5", "rolling_mean_50")}
    timestamps = np.concatenate(prediction_timestamps)
    calibration_results = {name: calibration(actual, np.concatenate(predictions[name])) for name in pooled}
    tails = {name: tail_metrics(actual, np.concatenate(predictions[name])) for name in pooled}
    regimes = {}
    for regime_start in range(0, 720, 30):
        mask = np.array([((timestamp - EXPANDED_START).days // 30) == regime_start // 30 for timestamp in timestamps])
        if np.count_nonzero(mask):
            regimes[f"days_{regime_start:03d}_{regime_start + 29:03d}"] = {name: metric(actual[mask], np.concatenate(predictions[name])[mask]) for name in pooled}
    payload = {"experiment_manifest": {"expanded_start": EXPANDED_START.isoformat(), "protected_start": PROTECTED_START.isoformat(), "min_train_days": 365, "outer_test_days": 180, "inner_test_days": 90, "purge_gap": PURGE_GAP, "ridge_alphas": RIDGE_ALPHAS, "elastic_net_alphas": ELASTIC_ALPHAS, "elastic_net_l1_ratios": ELASTIC_L1_RATIOS, "huber_epsilons": HUBER_EPSILONS, "huber_alphas": HUBER_ALPHAS, "selection": "inner chronological MAE only; no protected data; fold-local scaling", "contract": FEATURE_NAMES}, "source": {"archives": archives, "rows": len(rows), "valid_labels": int(len(indices)), "protected_rows_read": 0}, "outer_fold_count": len(outer_records), "outer_folds": outer_records, "pooled": pooled, "calibration": calibration_results, "tail_metrics": tails, "regimes": regimes, "development_ess": effective_sample_size(target[indices][: (len(indices) // 12) * 12].reshape(-1, 12).mean(axis=1)), "reproducibility": {"deterministic_random_state": 0, "python": sys.version}}
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
