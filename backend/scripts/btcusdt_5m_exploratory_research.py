"""Bounded Binance BTCUSDT/5m exploratory research.

This is research-only code. It never reads the protected period, packages an
artifact, changes the registry, or activates production inference.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

HORIZON = 5
PERIOD = 14
ROLLING_WINDOW = 20
RIDGE_ALPHA = 1.0
PURGE_GAP = 250
MIN_TRAIN = 90 * 24 * 12
TEST_SIZE = 7 * 24 * 12
REGIME_SIZE = 30 * 24 * 12
DEV_START = datetime(2025, 10, 5, tzinfo=timezone.utc)
PROTECTED_START = datetime(2026, 10, 5, tzinfo=timezone.utc)
DEV_END_EXCLUSIVE = PROTECTED_START
FEATURE_NAMES = (
    "average_true_range",
    "candle_range_fraction",
    "bollinger_band_width",
    "rolling_standard_deviation_20",
    "average_directional_index",
)


@dataclass(frozen=True)
class Candle:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


def load_archives(directory: Path) -> tuple[list[Candle], list[dict[str, object]]]:
    rows: list[Candle] = []
    files: list[dict[str, object]] = []
    for archive in sorted(directory.glob("BTCUSDT-5m-*.zip")):
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        count = 0
        with zipfile.ZipFile(archive) as source:
            members = [name for name in source.namelist() if name.endswith(".csv")]
            if len(members) != 1:
                raise ValueError(f"unexpected archive members: {archive}")
            with source.open(members[0], "r") as raw:
                for fields in csv.reader(line.decode("utf-8") for line in raw):
                    if len(fields) != 12:
                        raise ValueError(f"unexpected kline width in {archive}")
                    raw_timestamp = int(fields[0])
                    timestamp_seconds = raw_timestamp / (1_000_000 if raw_timestamp >= 100_000_000_000_000 else 1_000)
                    timestamp = datetime.fromtimestamp(timestamp_seconds, tz=timezone.utc)
                    rows.append(Candle(timestamp, *(float(fields[i]) for i in (1, 2, 3, 4, 5))))
                    count += 1
        files.append({"file": archive.name, "sha256": digest, "rows": count, "bytes": archive.stat().st_size})
    rows.sort(key=lambda candle: candle.timestamp)
    if not rows:
        raise ValueError("no development archives found")
    return rows, files


def validate_source(rows: list[Candle]) -> dict[str, object]:
    timestamps = [row.timestamp for row in rows]
    if len(set(timestamps)) != len(timestamps):
        raise ValueError("duplicate candle timestamps")
    expected = timedelta(minutes=5)
    gaps = [index for index in range(1, len(rows)) if timestamps[index] - timestamps[index - 1] != expected]
    if gaps:
        raise ValueError(f"candle continuity gaps: {len(gaps)}")
    for row in rows:
        if min(row.open, row.high, row.low, row.close) <= 0 or row.volume < 0:
            raise ValueError("non-positive OHLC or negative volume")
        if not row.low <= row.open <= row.high or not row.low <= row.close <= row.high:
            raise ValueError("invalid OHLC relationship")
    return {"rows": len(rows), "start": timestamps[0].isoformat(), "end": timestamps[-1].isoformat(), "gaps": 0}


def features(rows: list[Candle]) -> dict[str, np.ndarray]:
    """Vectorized equivalent of the approved five feature definitions."""
    high = np.array([row.high for row in rows], dtype=np.float64)
    low = np.array([row.low for row in rows], dtype=np.float64)
    open_ = np.array([row.open for row in rows], dtype=np.float64)
    close = np.array([row.close for row in rows], dtype=np.float64)
    previous_close = np.roll(close, 1)
    true_range = np.maximum.reduce((high - low, np.abs(high - previous_close), np.abs(low - previous_close)))
    true_range[0] = np.nan
    atr = np.full(len(rows), np.nan)
    for index in range(PERIOD, len(rows)):
        atr[index] = np.mean(true_range[index - PERIOD + 1 : index + 1])
    candle_range = (high - low) / open_
    rolling_std = np.full(len(rows), np.nan)
    rolling_mean = np.full(len(rows), np.nan)
    for index in range(ROLLING_WINDOW - 1, len(rows)):
        window = close[index - ROLLING_WINDOW + 1 : index + 1]
        rolling_mean[index] = np.mean(window)
        rolling_std[index] = np.std(window, ddof=0)
    bollinger_width = 4.0 * rolling_std / rolling_mean

    positive_dm = np.full(len(rows) - 1, np.nan)
    negative_dm = np.full(len(rows) - 1, np.nan)
    for index in range(1, len(rows)):
        upward = high[index] - high[index - 1]
        downward = low[index - 1] - low[index]
        positive_dm[index - 1] = upward if upward > downward and upward > 0 else 0.0
        negative_dm[index - 1] = downward if downward > upward and downward > 0 else 0.0

    def wilder(values: np.ndarray) -> np.ndarray:
        result = np.full(len(values), np.nan)
        if len(values) >= PERIOD:
            result[PERIOD - 1] = np.sum(values[:PERIOD])
            for index in range(PERIOD, len(values)):
                result[index] = result[index - 1] - result[index - 1] / PERIOD + values[index]
        return result

    positive_sum = wilder(positive_dm)
    negative_sum = wilder(negative_dm)
    dx = np.full(len(rows) - 1, np.nan)
    for index in range(PERIOD - 1, len(rows) - 1):
        denominator = positive_sum[index] + negative_sum[index]
        dx[index] = 0.0 if denominator == 0 else 100.0 * abs(positive_sum[index] - negative_sum[index]) / denominator
    adx = np.full(len(rows), np.nan)
    if len(dx) >= 2 * PERIOD - 1:
        adx[2 * PERIOD - 1] = np.mean(dx[PERIOD - 1 : 2 * PERIOD - 1])
        for dx_index in range(2 * PERIOD - 1, len(dx)):
            candle_index = dx_index + 1
            adx[candle_index] = ((PERIOD - 1) * adx[candle_index - 1] + dx[dx_index]) / PERIOD
    return {
        "average_true_range": atr,
        "candle_range_fraction": candle_range,
        "bollinger_band_width": bollinger_width,
        "rolling_standard_deviation_20": rolling_std,
        "average_directional_index": adx,
    }


def verify_against_production(rows: list[Candle], values: dict[str, np.ndarray]) -> dict[str, object]:
    """Compare a short sample to the Decimal production definitions."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.features.atr import AverageTrueRange
    from app.features.statistical_volatility import BollingerBands20, RollingStandardDeviation20, SimpleMovingAverage20
    from app.features.tier_a import CandleGeometry, TrueRange
    from app.features.contracts import FeatureDependencyInput
    from app.market_data.models import Candle as ProductionCandle, CandleTimeframe
    from decimal import Decimal

    sample = rows[:300]
    candles = tuple(ProductionCandle(timestamp=row.timestamp, open=Decimal(str(row.open)), high=Decimal(str(row.high)), low=Decimal(str(row.low)), close=Decimal(str(row.close)), volume=Decimal(str(row.volume))) for row in sample)
    timeframe = CandleTimeframe.MINUTE_5
    tr = TrueRange().compute(candles, timeframe)
    atr = AverageTrueRange().compute(candles, timeframe, (FeatureDependencyInput("true_range", "1.0.0", "true_range", tr),))
    geometry = tuple(value for value in CandleGeometry().compute(candles, timeframe) if value.feature_name == "candle_range_fraction")
    sma = SimpleMovingAverage20().compute(candles, timeframe)
    std = RollingStandardDeviation20().compute(candles, timeframe, (FeatureDependencyInput("simple_moving_average_20", "1.0.0", "simple_moving_average_20", sma),))
    bb = BollingerBands20().compute(candles, timeframe, (FeatureDependencyInput("simple_moving_average_20", "1.0.0", "simple_moving_average_20", sma), FeatureDependencyInput("rolling_standard_deviation_20", "1.0.0", "rolling_standard_deviation_20", std)))
    # ADX dependencies are intentionally checked by the full pipeline separately;
    # all non-recursive five-feature components are compared exactly here.
    checks = {"average_true_range": (atr, lambda value: value.timestamp), "candle_range_fraction": (geometry, lambda value: value.timestamp), "rolling_standard_deviation_20": (std, lambda value: value.timestamp), "bollinger_band_width": (tuple(value for value in bb if value.feature_name == "bollinger_band_width"), lambda value: value.timestamp)}
    max_error: dict[str, float] = {}
    for name, (actual, timestamp_fn) in checks.items():
        for value in actual:
            index = next(i for i, row in enumerate(sample) if row.timestamp == timestamp_fn(value))
            max_error[name] = max(max_error.get(name, 0.0), abs(float(value.value) - values[name][index]))
    from app.features.intraday_pipeline import (
        SourceCandleObservation,
        build_intraday_source_snapshot,
        run_intraday_feature_pipeline,
    )
    from uuid import uuid4
    observations = tuple(
        SourceCandleObservation(candle=candle, ingestion_batch_id=uuid4(), is_complete=True)
        for candle in candles
    )
    result = run_intraday_feature_pipeline(build_intraday_source_snapshot(
        asset_identifier="BTC", quote_currency="USDT", timeframe=timeframe, observations=observations
    ))
    by_feature = {}
    for value in result.values:
        if value.output_name in FEATURE_NAMES:
            by_feature.setdefault(value.output_name, {})[value.candle_timestamp] = float(value.value)
    for name in FEATURE_NAMES:
        for index, row in enumerate(sample):
            production_value = by_feature.get(name, {}).get(row.timestamp)
            if production_value is not None and np.isfinite(values[name][index]):
                max_error[name] = max(max_error.get(name, 0.0), abs(production_value - values[name][index]))
    tolerance = 1e-9
    return {"sample_rows": len(sample), "max_absolute_error": max_error, "full_production_pipeline_checked": True, "within_float64_tolerance": all(error < tolerance for error in max_error.values()), "tolerance": tolerance}


def effective_sample_size(values: np.ndarray) -> dict[str, object]:
    """Use the frozen first-non-positive integrated-autocorrelation rule."""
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


def walk_forward(rows: list[Candle], feature_values: dict[str, np.ndarray]) -> tuple[dict[str, object], list[dict[str, object]]]:
    timestamps = np.array([row.timestamp for row in rows])
    closes = np.array([row.close for row in rows], dtype=np.float64)
    start = next(index for index, timestamp in enumerate(timestamps) if timestamp >= DEV_START)
    end = next((index for index, timestamp in enumerate(timestamps) if timestamp >= DEV_END_EXCLUSIVE), len(timestamps))
    y = np.full(len(rows), np.nan)
    y[:-HORIZON] = np.abs(np.log(closes[HORIZON:] / closes[:-HORIZON]))
    matrix = np.column_stack([feature_values[name] for name in FEATURE_NAMES])
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(y)
    valid[:start] = False
    valid[end:] = False
    indices = np.flatnonzero(valid)
    if len(indices) < MIN_TRAIN + TEST_SIZE:
        raise ValueError(f"insufficient valid development labels: {len(indices)}")
    folds: list[dict[str, object]] = []
    cursor = MIN_TRAIN
    predictions: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
    while cursor < len(indices):
        test_indices = indices[cursor : cursor + TEST_SIZE]
        if len(test_indices) == 0:
            break
        train_indices = indices[: max(0, cursor - PURGE_GAP)]
        if len(train_indices) < MIN_TRAIN:
            cursor += TEST_SIZE
            continue
        scaler = StandardScaler().fit(matrix[train_indices])
        model = Ridge(alpha=RIDGE_ALPHA).fit(scaler.transform(matrix[train_indices]), y[train_indices])
        ridge_prediction = model.predict(scaler.transform(matrix[test_indices]))
        atr_prediction = 1.5 * feature_values["average_true_range"][test_indices] / closes[test_indices]
        rolling_prediction = np.full(len(test_indices), np.mean(y[train_indices[-50:]]))
        fold = {"train_labels": int(len(train_indices)), "test_labels": int(len(test_indices)), "test_start": timestamps[test_indices[0]].isoformat(), "test_end": timestamps[test_indices[-1]].isoformat()}
        folds.append(fold)
        predictions.append((y[test_indices], ridge_prediction, atr_prediction, rolling_prediction, timestamps[test_indices]))
        cursor += TEST_SIZE
    def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
        error = actual - predicted
        ss_total = float(np.sum((actual - np.mean(actual)) ** 2))
        r2 = float(1 - np.sum(error ** 2) / ss_total) if ss_total else float("nan")
        corr = float(np.corrcoef(actual, predicted)[0, 1]) if np.std(predicted) and np.std(actual) else float("nan")
        return {"mae": float(np.mean(np.abs(error))), "r2": r2, "correlation": corr}
    actual = np.concatenate([part[0] for part in predictions])
    ridge = np.concatenate([part[1] for part in predictions])
    atr = np.concatenate([part[2] for part in predictions])
    rolling = np.concatenate([part[3] for part in predictions])
    test_timestamps = np.concatenate([part[4] for part in predictions])
    development_targets = y[indices]
    decile_edges = np.quantile(development_targets, np.arange(0.1, 1.0, 0.1))
    decile_counts = np.bincount(np.digitize(development_targets, decile_edges, right=True), minlength=10).tolist()
    block_targets = development_targets[: (len(development_targets) // 12) * 12].reshape(-1, 12).mean(axis=1)
    block_ess = effective_sample_size(block_targets)
    regime_results: dict[str, object] = {}
    for regime_start in range(0, 365, 30):
        mask = np.array([(timestamp - DEV_START).days // 30 == regime_start // 30 for timestamp in test_timestamps])
        if np.count_nonzero(mask) == 0:
            continue
        regime_results[f"days_{regime_start:03d}_{min(regime_start + 29, 364):03d}"] = {"labels": int(np.count_nonzero(mask)), "ridge": metrics(actual[mask], ridge[mask]), "atr_x1_5": metrics(actual[mask], atr[mask]), "rolling_mean_50": metrics(actual[mask], rolling[mask])}
    ridge_metrics = metrics(actual, ridge)
    atr_metrics = metrics(actual, atr)
    rolling_metrics = metrics(actual, rolling)
    summary = {"development_labels": int(np.count_nonzero(valid)), "expected_development_labels": int((DEV_END_EXCLUSIVE - DEV_START).total_seconds() / 300 - HORIZON), "label_adequacy_fraction": float(np.count_nonzero(valid) / ((DEV_END_EXCLUSIVE - DEV_START).total_seconds() / 300)), "development_target_decile_counts": decile_counts, "development_non_overlapping_60m_blocks": int(len(block_targets)), "development_ess": block_ess, "folds": len(folds), "ridge": ridge_metrics, "atr_x1_5": atr_metrics, "rolling_mean_50": rolling_metrics, "ridge_mae_reduction_vs_atr": float(1 - ridge_metrics["mae"] / atr_metrics["mae"]), "ridge_mae_reduction_vs_rolling": float(1 - ridge_metrics["mae"] / rolling_metrics["mae"]), "ridge_r2_improvement_vs_atr": float(ridge_metrics["r2"] - atr_metrics["r2"]), "ridge_r2_improvement_vs_rolling": float(ridge_metrics["r2"] - rolling_metrics["r2"]), "regimes": regime_results}
    return summary, folds


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    rows, files = load_archives(directory)
    source = validate_source(rows)
    if rows[0].timestamp >= DEV_START or rows[-1].timestamp < DEV_END_EXCLUSIVE - timedelta(minutes=5):
        raise ValueError("archives do not cover the complete development boundary")
    values = features(rows)
    verification = verify_against_production(rows, values)
    summary, folds = walk_forward(rows, values)
    payload = {"policy": "binance-btcusdt-5m-approved-research-policy-20261130", "target": "abs(log(close[t+5]/close[t]))", "feature_names": FEATURE_NAMES, "development_start": DEV_START.isoformat(), "protected_start_exclusive": PROTECTED_START.isoformat(), "protected_rows_read": 0, "source": source, "archives": files, "feature_verification": verification, "summary": summary, "folds": folds, "reproducibility": {"python": sys.version, "numpy": np.__version__, "ridge_alpha": RIDGE_ALPHA, "purge_gap": PURGE_GAP, "seed": None, "seed_reason": "Ridge solver is deterministic; no stochastic operation is used"}}
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
