"""Run the user-authorized V5 target-before-stop research cycle.

This runner is development-only.  It never reads November, packages an
artifact, changes the registry, or enables runtime inference.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import random
import subprocess
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from numba import njit, prange
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts.autonomous_research_v2 import (
    BOOTSTRAP_SAMPLES,
    DOUBLED_SLIPPAGE_COST_RATE,
    FIVE_MINUTE_MS,
    Market,
    NORMAL_COST_RATE,
    Trade,
    build_features,
    load_archives,
    sha256,
    sha256_path,
    trade_metrics,
    weekly_block_lower_bound,
    windows,
)
from scripts.autonomous_research_v3 import feature_matrix


PROTOCOL_PATH = Path("SPOT_LONG_PROTOCOL_V5.md")
PROTOCOL_SHA256 = "762f870e2b96b937bf39a7623addeebd2986fb80a90b497e4bc7dd8d5283614c"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
FIVE_MINUTE = FIVE_MINUTE_MS
ONE_MINUTE = 60_000
PROTECTED_START_MS = 1793491200000
NORMAL_COST = NORMAL_COST_RATE
DOUBLED_COST = DOUBLED_SLIPPAGE_COST_RATE
MAX_COST_R = 0.75
EXPECTED_VALUE_FLOOR_R = 0.10
MODEL_TYPES = ("logistic", "hist_gradient_boosting")
STOP_ATR_VALUES = (2.0, 3.0, 4.0)
TARGET_R_VALUES = (1.5, 2.0, 2.5)
HORIZON_VALUES = (48, 288)
THRESHOLDS = (0.50, 0.55, 0.60, 0.65)
SELECTION_MIN_TRADES = 30
BOOTSTRAP_SEED = 20261213
V5_BOOTSTRAP_ALPHA = 0.05 / 144


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def candidate_id(model_type: str, stop_atr: float, target_r: float, horizon: int, threshold: float) -> str:
    return (
        f"{model_type}.s{stop_atr:g}.t{target_r:g}.h{horizon}.p{threshold:.2f}"
    )


def make_model(model_type: str):
    if model_type == "logistic":
        return make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=1.0,
                class_weight="balanced",
                max_iter=300,
                random_state=BOOTSTRAP_SEED,
            ),
        )
    return HistGradientBoostingClassifier(
        learning_rate=0.05,
        max_iter=200,
        max_leaf_nodes=15,
        l2_regularization=1.0,
        random_state=BOOTSTRAP_SEED,
    )


def _entry_index(signal_index: int, market: Market, minute: Market, delay_ms: int) -> int | None:
    requested = market.timestamps[signal_index] + FIVE_MINUTE + delay_ms
    index = bisect.bisect_left(minute.timestamps, requested)
    return index if index < len(minute) else None


def resolve_trade(
    signal_index: int,
    stop_atr: float,
    target_r: float,
    horizon_bars: int,
    market: Market,
    minute: Market,
    features: dict[str, object],
    *,
    delay_ms: int = 0,
    cost_rate: float = NORMAL_COST,
) -> Trade | None:
    entry_index = _entry_index(signal_index, market, minute, delay_ms)
    if entry_index is None:
        return None
    atr = float(features["atr"][signal_index])
    entry_price = float(minute.opens[entry_index])
    stop_distance = stop_atr * atr
    if not math.isfinite(atr) or atr <= 0 or not math.isfinite(stop_distance):
        return None
    if entry_price > market.closes[signal_index] + 0.15 * stop_distance:
        return None
    cost_r = cost_rate * entry_price / stop_distance
    stop_price = entry_price - stop_distance
    target_price = entry_price + target_r * stop_distance
    expiry_ms = minute.timestamps[entry_index] + horizon_bars * FIVE_MINUTE
    last_index = bisect.bisect_right(minute.timestamps, expiry_ms) - 1
    previous_timestamp = None
    for index in range(entry_index, min(last_index + 1, len(minute))):
        timestamp = minute.timestamps[index]
        if previous_timestamp is not None and timestamp - previous_timestamp > ONE_MINUTE:
            exit_price = min(stop_price, minute.opens[index])
            gross_r = (exit_price - entry_price) / stop_distance
            return Trade(
                "v5_target_before_stop",
                "v5",
                market.timestamps[signal_index],
                minute.timestamps[entry_index],
                timestamp,
                entry_price,
                stop_price,
                target_price,
                exit_price,
                stop_distance,
                gross_r,
                cost_r,
                gross_r - cost_r,
                "GAP_STOP",
                True,
                index - entry_index + 1,
            )
        candle_open = minute.opens[index]
        candle_high = minute.highs[index]
        candle_low = minute.lows[index]
        if candle_high >= target_price and candle_low <= stop_price:
            exit_price = min(stop_price, candle_open)
            outcome = "AMBIGUOUS_STOP_FIRST"
        elif candle_low <= stop_price:
            exit_price = min(stop_price, candle_open)
            outcome = "STOP_HIT"
        elif candle_high >= target_price:
            exit_price = max(target_price, candle_open)
            outcome = "TARGET_HIT"
        elif timestamp >= expiry_ms:
            exit_price = minute.closes[index]
            outcome = "TIMEOUT"
        else:
            previous_timestamp = timestamp
            continue
        gross_r = (exit_price - entry_price) / stop_distance
        return Trade(
            "v5_target_before_stop",
            "v5",
            market.timestamps[signal_index],
            minute.timestamps[entry_index],
            timestamp,
            entry_price,
            stop_price,
            target_price,
            exit_price,
            stop_distance,
            gross_r,
            cost_r,
            gross_r - cost_r,
            outcome,
            False,
            index - entry_index + 1,
        )
    return None


@njit(parallel=True, cache=False)
def _barrier_labels_numba(
    signal_timestamps: np.ndarray,
    signal_closes: np.ndarray,
    atr_values: np.ndarray,
    minute_timestamps: np.ndarray,
    minute_opens: np.ndarray,
    minute_highs: np.ndarray,
    minute_lows: np.ndarray,
    minute_closes: np.ndarray,
    entry_indices: np.ndarray,
    stop_atr: float,
    target_r: float,
    horizon_minutes: int,
) -> np.ndarray:
    labels = np.full(len(signal_timestamps), -1, dtype=np.int8)
    for signal_index in prange(len(signal_timestamps)):
        entry_index = entry_indices[signal_index]
        if entry_index < 0 or entry_index >= len(minute_timestamps):
            continue
        atr = atr_values[signal_index]
        entry_price = minute_opens[entry_index]
        stop_distance = stop_atr * atr
        if not np.isfinite(stop_distance) or stop_distance <= 0:
            continue
        if entry_price > signal_closes[signal_index] + 0.15 * stop_distance:
            continue
        stop_price = entry_price - stop_distance
        target_price = entry_price + target_r * stop_distance
        end_index = min(len(minute_timestamps), entry_index + horizon_minutes + 1)
        if end_index <= entry_index:
            continue
        previous_timestamp = minute_timestamps[entry_index]
        resolved = False
        valid_sequence = True
        for minute_index in range(entry_index, end_index):
            timestamp = minute_timestamps[minute_index]
            if minute_index > entry_index and timestamp - previous_timestamp > 60000:
                valid_sequence = False
                break
            candle_open = minute_opens[minute_index]
            candle_high = minute_highs[minute_index]
            candle_low = minute_lows[minute_index]
            if candle_high >= target_price and candle_low <= stop_price:
                labels[signal_index] = 0
                resolved = True
                break
            if candle_low <= stop_price:
                labels[signal_index] = 0
                resolved = True
                break
            if candle_high >= target_price:
                labels[signal_index] = 1
                resolved = True
                break
            if minute_index == end_index - 1:
                # Expiry is a resolved non-winning outcome.
                _ = candle_open
                _ = minute_closes[minute_index]
                labels[signal_index] = 0
                resolved = True
                break
            previous_timestamp = timestamp
        if not valid_sequence or not resolved:
            labels[signal_index] = -1
    return labels


def barrier_labels(
    market: Market,
    minute: Market,
    features: dict[str, object],
    stop_atr: float,
    target_r: float,
    horizon_bars: int,
) -> np.ndarray:
    """Build exact 1-minute target-before-stop labels using compiled loops."""
    signal_timestamps = np.asarray(market.timestamps, dtype=np.int64)
    minute_timestamps = np.asarray(minute.timestamps, dtype=np.int64)
    entry_indices = np.searchsorted(minute_timestamps, signal_timestamps + FIVE_MINUTE)
    return _barrier_labels_numba(
        signal_timestamps,
        np.asarray(market.closes, dtype=np.float64),
        np.asarray(features["atr"], dtype=np.float64),
        minute_timestamps,
        np.asarray(minute.opens, dtype=np.float64),
        np.asarray(minute.highs, dtype=np.float64),
        np.asarray(minute.lows, dtype=np.float64),
        np.asarray(minute.closes, dtype=np.float64),
        entry_indices.astype(np.int64),
        stop_atr,
        target_r,
        horizon_bars * 5,
    )


def simulate_scores(
    scores: np.ndarray,
    threshold: float,
    stop_atr: float,
    target_r: float,
    horizon_bars: int,
    market: Market,
    minute: Market,
    features: dict[str, object],
    start_ms: int,
    end_ms: int,
    *,
    delay_ms: int = 0,
    cost_rate: float = NORMAL_COST,
) -> list[Trade]:
    trades: list[Trade] = []
    index = bisect.bisect_left(market.timestamps, start_ms)
    end_index = bisect.bisect_left(market.timestamps, end_ms)
    while index < end_index:
        probability = float(scores[index])
        if math.isfinite(probability) and probability >= threshold:
            trade = resolve_trade(
                index,
                stop_atr,
                target_r,
                horizon_bars,
                market,
                minute,
                features,
                delay_ms=delay_ms,
                cost_rate=cost_rate,
            )
            if trade is not None:
                cost_r = trade.cost_r
                expected = probability * target_r - (1.0 - probability) - cost_r
                if cost_r <= MAX_COST_R and expected >= EXPECTED_VALUE_FLOOR_R:
                    if trade.entry_timestamp_ms >= start_ms and trade.exit_timestamp_ms < end_ms:
                        trades.append(trade)
                        index = bisect.bisect_right(market.timestamps, trade.exit_timestamp_ms)
                        continue
        index += 1
    return trades


def random_baseline(
    count: int,
    stop_atr: float,
    target_r: float,
    horizon_bars: int,
    market: Market,
    minute: Market,
    features: dict[str, object],
    start_ms: int,
    end_ms: int,
) -> list[Trade]:
    start = bisect.bisect_left(market.timestamps, start_ms)
    end = bisect.bisect_left(market.timestamps, end_ms)
    indices = list(range(start, end))
    random.Random(BOOTSTRAP_SEED + start).shuffle(indices)
    result: list[Trade] = []
    occupied_until = start_ms
    for index in indices:
        if len(result) >= count or market.timestamps[index] < occupied_until:
            continue
        trade = resolve_trade(
            index,
            stop_atr,
            target_r,
            horizon_bars,
            market,
            minute,
            features,
            cost_rate=NORMAL_COST,
        )
        if trade is None or trade.cost_r > MAX_COST_R:
            continue
        if trade.entry_timestamp_ms < start_ms or trade.exit_timestamp_ms >= end_ms:
            continue
        result.append(trade)
        occupied_until = trade.exit_timestamp_ms
    return result


def calibration(y: np.ndarray, probabilities: np.ndarray) -> dict[str, float | None]:
    if len(y) == 0:
        return {"rows": 0, "brier": None, "log_loss": None, "base_rate_brier": None}
    rate = float(np.mean(y))
    return {
        "rows": int(len(y)),
        "brier": float(brier_score_loss(y, probabilities)),
        "log_loss": float(log_loss(y, probabilities, labels=[0, 1])),
        "base_rate_brier": float(rate * (1.0 - rate)),
    }


def weekly_block_lower_bound_v5(trades: list[Trade]) -> float:
    if not trades:
        return math.nan
    blocks: dict[tuple[int, int], list[float]] = {}
    for trade in trades:
        date = datetime.fromtimestamp(
            trade.entry_timestamp_ms / 1000, timezone.utc
        ).date()
        iso = date.isocalendar()
        blocks.setdefault((iso.year, iso.week), []).append(trade.net_r)
    block_values = list(blocks.values())
    rng = random.Random(BOOTSTRAP_SEED)
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [block_values[rng.randrange(len(block_values))] for _ in block_values]
        means.append(sum(sum(block) for block in sample) / sum(len(block) for block in sample))
    means.sort()
    return means[max(0, int(V5_BOOTSTRAP_ALPHA * len(means)) - 1)]


def six_months_before(timestamp_ms: int) -> int:
    value = datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc)
    month = value.month - 6
    year = value.year
    if month <= 0:
        month += 12
        year -= 1
    return int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp() * 1000)


def passes(metrics: dict[str, object]) -> dict[str, bool]:
    doubled = metrics["doubled_slippage"]
    delayed = metrics["delay_5m"]
    baseline = metrics["random_baseline"]
    brier = metrics["calibration"].get("brier")
    base_brier = metrics["calibration"].get("base_rate_brier")
    return {
        "trades_at_least_200": metrics["trades"] >= 200,
        "net_expectancy_at_least_0_10R": (metrics["net_expectancy_r"] or -math.inf) >= 0.10,
        "bootstrap_lower_bound_above_zero": (metrics["bootstrap_lower_bound_r"] or -math.inf) > 0,
        "profit_factor_at_least_1_50": metrics["profit_factor"] >= 1.50,
        "drawdown_at_most_20R": metrics["max_drawdown_r"] <= 20,
        "positive_expectancy_in_two_thirds_years": metrics["positive_year_fraction"] >= 2 / 3,
        "after_tax_positive": metrics["after_tax_total_r"] > 0,
        "doubled_slippage_positive": doubled["net_total_r"] > 0,
        "delay_5m_positive": delayed["net_total_r"] > 0,
        "better_than_random_baseline": (
            baseline is not None
            and baseline["trades"] == metrics["trades"]
            and metrics["net_total_r"] > baseline["net_total_r"]
        ),
        "calibration_beats_constant_baseline": brier is not None and base_brier is not None and brier <= base_brier,
    }


def enrich_metrics(
    trades: list[Trade],
    doubled: list[Trade],
    delayed: list[Trade],
    baseline: list[Trade],
    calibration_report: dict[str, float | None],
) -> dict[str, object]:
    metrics = trade_metrics(trades)
    metrics["bootstrap_lower_bound_r"] = weekly_block_lower_bound(trades)
    metrics["doubled_slippage"] = trade_metrics(doubled)
    metrics["delay_5m"] = trade_metrics(delayed)
    metrics["random_baseline"] = trade_metrics(baseline) if baseline else None
    metrics["calibration"] = calibration_report
    by_year: dict[str, list[float]] = {}
    for trade in trades:
        year = str(np.datetime64(trade.entry_timestamp_ms, "ms").astype("datetime64[Y]"))
        by_year.setdefault(year, []).append(trade.net_r)
    metrics["year_expectancy_r"] = {year: sum(values) / len(values) for year, values in by_year.items()}
    metrics["positive_year_fraction"] = (
        sum(value > 0 for value in metrics["year_expectancy_r"].values())
        / len(metrics["year_expectancy_r"])
        if metrics["year_expectancy_r"]
        else 0.0
    )
    metrics["after_tax_total_r"] = sum(
        trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in trades
    )
    metrics["passes"] = passes(metrics)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--gap-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    if sha256(repo_root / PROTOCOL_PATH) != PROTOCOL_SHA256:
        raise SystemExit("V5 protocol hash mismatch: protocol must remain frozen")
    if sha256(args.quality_report) != QUALITY_SHA256 or sha256(args.gap_report) != GAP_CROSSCHECK_SHA256:
        raise SystemExit("data evidence hash mismatch")
    quality = json.loads(args.quality_report.read_text(encoding="utf-8"))
    gaps = json.loads(args.gap_report.read_text(encoding="utf-8"))
    if quality.get("protected_holdout_accessed") or gaps.get("protected_holdout_accessed"):
        raise SystemExit("protected November holdout evidence was accessed")
    if not gaps["all_gaps_confirmed_absent_from_rest"]:
        raise SystemExit("source gap cross-check failed")
    missing = sum(
        item["missing_candle_count"]
        for archive in quality["summaries"]["spot_1m"]["archives"]
        for item in archive["gaps"]
    )
    if missing / quality["summaries"]["spot_1m"]["rows"] > 0.005:
        raise SystemExit("Amendment 1 gap threshold exceeded")

    market = load_archives(args.five_minute, "5m", FIVE_MINUTE)
    minute = load_archives(args.one_minute, "1m", ONE_MINUTE)
    features = build_features(market)
    X, feature_valid = feature_matrix(market, features)
    timestamps = np.asarray(market.timestamps)
    label_cache: dict[tuple[float, float, int], np.ndarray] = {}
    results = {
        model_type: {
            "folds": [],
            "trades": [],
            "doubled_trades": [],
            "delay_trades": [],
            "baseline_trades": [],
            "candidate_diagnostics": {},
            "_calibration_y": [],
            "_calibration_p": [],
        }
        for model_type in MODEL_TYPES
    }
    all_candidate_count = len(MODEL_TYPES) * len(STOP_ATR_VALUES) * len(TARGET_R_VALUES) * len(HORIZON_VALUES) * len(THRESHOLDS)

    for train_start, test_start, test_end, year in windows():
        selection_end = test_start
        selection_start = six_months_before(test_start)
        inner_train_end = selection_start
        candidates = []
        for stop_atr in STOP_ATR_VALUES:
            for target_r in TARGET_R_VALUES:
                for horizon in HORIZON_VALUES:
                    geometry = (stop_atr, target_r, horizon)
                    if geometry not in label_cache:
                        label_cache[geometry] = barrier_labels(
                            market, minute, features, stop_atr, target_r, horizon
                        )
                    labels = label_cache[geometry]
                    base_train = feature_valid & (labels >= 0) & (timestamps >= train_start) & (timestamps < inner_train_end)
                    selection_mask = feature_valid & (labels >= 0) & (timestamps >= selection_start) & (timestamps < selection_end)
                    inner_indices = np.flatnonzero(base_train)
                    selection_indices = np.flatnonzero(selection_mask)
                    if len(inner_indices) < 1000 or len(np.unique(labels[inner_indices])) < 2:
                        continue
                    for model_type in MODEL_TYPES:
                        model = make_model(model_type)
                        model.fit(X[inner_indices], labels[inner_indices])
                        inner_probabilities = model.predict_proba(X[inner_indices])[:, 1]
                        selection_probabilities = model.predict_proba(X[selection_indices])[:, 1]
                        scores = np.full(len(market), np.nan, dtype=float)
                        scores[selection_indices] = selection_probabilities
                        for threshold in THRESHOLDS:
                            selection_trades = simulate_scores(
                                scores,
                                threshold,
                                stop_atr,
                                target_r,
                                horizon,
                                market,
                                minute,
                                features,
                                selection_start,
                                selection_end,
                            )
                            selection_metrics = trade_metrics(selection_trades)
                            candidates.append(
                                {
                                    "model_type": model_type,
                                    "stop_atr": stop_atr,
                                    "target_r": target_r,
                                    "horizon": horizon,
                                    "threshold": threshold,
                                    "candidate_id": candidate_id(model_type, stop_atr, target_r, horizon, threshold),
                                    "model": model,
                                    "inner_indices": inner_indices,
                                    "selection_indices": selection_indices,
                                    "selection_scores": scores,
                                    "selection_trades": selection_trades,
                                    "selection_metrics": selection_metrics,
                                    "selection_calibration": calibration(labels[selection_indices], selection_probabilities),
                                    "inner_log_loss": float(log_loss(labels[inner_indices], inner_probabilities, labels=[0, 1])),
                                }
                            )
        eligible = [
            item
            for item in candidates
            if item["selection_metrics"]["trades"] >= SELECTION_MIN_TRADES
            and item["selection_metrics"]["after_tax_total_r"] > 0
        ]
        selected = max(
            eligible,
            key=lambda item: (
                item["selection_metrics"]["net_expectancy_r"],
                -item["selection_metrics"]["max_drawdown_r"],
                -item["inner_log_loss"],
                item["candidate_id"],
            ),
        ) if eligible else None
        fold_by_model = {model_type: {"selected": None, "normal": trade_metrics([]), "doubled_slippage": trade_metrics([]), "delay_5m": trade_metrics([])} for model_type in MODEL_TYPES}
        if selected is not None:
            selected_labels = label_cache[(selected["stop_atr"], selected["target_r"], selected["horizon"])]
            full_train_mask = feature_valid & (selected_labels >= 0) & (timestamps >= train_start) & (timestamps < test_start - selected["horizon"] * FIVE_MINUTE)
            test_mask = (
                feature_valid
                & (selected_labels >= 0)
                & (timestamps >= test_start)
                & (timestamps < test_end)
            )
            full_indices = np.flatnonzero(full_train_mask)
            test_indices = np.flatnonzero(test_mask)
            final_model = make_model(selected["model_type"])
            final_model.fit(X[full_indices], selected_labels[full_indices])
            test_probabilities = final_model.predict_proba(X[test_indices])[:, 1]
            scores = np.full(len(market), np.nan, dtype=float)
            scores[test_indices] = test_probabilities
            normal = simulate_scores(scores, selected["threshold"], selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end)
            doubled = simulate_scores(scores, selected["threshold"], selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end, cost_rate=DOUBLED_COST)
            delayed = simulate_scores(scores, selected["threshold"], selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end, delay_ms=5 * 60 * 1000)
            baseline = random_baseline(len(normal), selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end)
            calibration_report = calibration(selected_labels[test_indices], test_probabilities)
            model_result = results[selected["model_type"]]
            model_result["trades"].extend(asdict(trade) for trade in normal)
            model_result["doubled_trades"].extend(asdict(trade) for trade in doubled)
            model_result["delay_trades"].extend(asdict(trade) for trade in delayed)
            model_result["baseline_trades"].extend(asdict(trade) for trade in baseline)
            model_result["_calibration_y"].extend(selected_labels[test_indices].astype(int).tolist())
            model_result["_calibration_p"].extend(test_probabilities.astype(float).tolist())
            model_result["folds"].append({
                "year": year,
                "train_start_ms": train_start,
                "selection_start_ms": selection_start,
                "test_start_ms": test_start,
                "test_end_ms": test_end,
                "selected_candidate": selected["candidate_id"],
                "normal": trade_metrics(normal),
                "doubled_slippage": trade_metrics(doubled),
                "delay_5m": trade_metrics(delayed),
                "random_baseline": trade_metrics(baseline) if baseline else None,
                "calibration": calibration_report,
            })
        else:
            for model_type in MODEL_TYPES:
                results[model_type]["folds"].append({
                    "year": year,
                    "train_start_ms": train_start,
                    "selection_start_ms": selection_start,
                    "test_start_ms": test_start,
                    "test_end_ms": test_end,
                    "selected_candidate": None,
                    "normal": trade_metrics([]),
                    "doubled_slippage": trade_metrics([]),
                    "delay_5m": trade_metrics([]),
                    "random_baseline": None,
                    "calibration": calibration([], np.array([])),
                })
        for item in candidates:
            results[item["model_type"]]["candidate_diagnostics"].setdefault(str(year), {})[item["candidate_id"]] = {
                "selection_trades": item["selection_metrics"]["trades"],
                "selection_expectancy_r": item["selection_metrics"]["net_expectancy_r"],
                "selection_after_tax_total_r": item["selection_metrics"]["after_tax_total_r"],
                "selection_calibration": item["selection_calibration"],
                "inner_log_loss": item["inner_log_loss"],
            }

    for model_type, result in results.items():
        trades = [Trade(**raw) for raw in result["trades"]]
        metrics = trade_metrics(trades)
        metrics["bootstrap_lower_bound_r"] = weekly_block_lower_bound_v5(trades)
        metrics["after_tax_total_r"] = sum(trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in trades)
        metrics["doubled_slippage"] = trade_metrics(
            [Trade(**raw) for raw in result["doubled_trades"]]
        )
        metrics["delay_5m"] = trade_metrics(
            [Trade(**raw) for raw in result["delay_trades"]]
        )
        metrics["random_baseline"] = (
            trade_metrics([Trade(**raw) for raw in result["baseline_trades"]])
            if result["baseline_trades"]
            else None
        )
        metrics["calibration"] = calibration(
            np.asarray(result["_calibration_y"], dtype=np.int8),
            np.asarray(result["_calibration_p"], dtype=float),
        )
        metrics["positive_year_fraction"] = 0.0
        year_values: dict[str, list[float]] = {}
        for trade in trades:
            year = str(np.datetime64(trade.entry_timestamp_ms, "ms").astype("datetime64[Y]"))
            year_values.setdefault(year, []).append(trade.net_r)
        metrics["year_expectancy_r"] = {year: sum(values) / len(values) for year, values in year_values.items()}
        metrics["positive_year_fraction"] = sum(value > 0 for value in metrics["year_expectancy_r"].values()) / len(metrics["year_expectancy_r"]) if metrics["year_expectancy_r"] else 0.0
        metrics["passes"] = passes(metrics)
        result["pooled_metrics"] = metrics
        result["family_passed"] = False
        result.pop("trades", None)
        result.pop("doubled_trades", None)
        result.pop("delay_trades", None)
        result.pop("baseline_trades", None)
        result.pop("_calibration_y", None)
        result.pop("_calibration_p", None)

    payload = {
        "schema": "alphalens.autonomous-research-v5.result.v1",
        "protocol_sha256": PROTOCOL_SHA256,
        "development_only": True,
        "protected_holdout_accessed": False,
        "scope": {"symbol": "BTCUSDT", "venue": "Binance spot", "signal_timeframe": "5m", "direction": "long-only"},
        "candidate_count": all_candidate_count,
        "git": {"commit": subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=repo_root, text=True).strip()},
        "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)},
        "model_candidates": [
            {"model_type": model_type, "stop_atr": stop_atr, "target_r": target_r, "horizon_bars": horizon, "threshold": threshold}
            for model_type in MODEL_TYPES for stop_atr in STOP_ATR_VALUES for target_r in TARGET_R_VALUES for horizon in HORIZON_VALUES for threshold in THRESHOLDS
        ],
        "families": results,
    }
    payload = json_safe(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: {"passed": value["family_passed"], "metrics": value["pooled_metrics"]} for key, value in results.items()}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
