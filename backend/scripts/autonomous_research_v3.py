"""Run the pre-registered V3 causal directional-probability research cycle."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path
from dataclasses import asdict

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts.autonomous_research_v2 import (
    BOOTSTRAP_ALPHA,
    BOOTSTRAP_SAMPLES,
    DOUBLED_SLIPPAGE_COST_RATE,
    FIVE_MINUTE_MS,
    Market,
    NORMAL_COST_RATE,
    Trade,
    Variant,
    build_features,
    execute_trade,
    load_archives,
    previous_higher_index,
    rolling_max,
    rolling_mean,
    rolling_min,
    sha256,
    sha256_path,
    trade_metrics,
    weekly_block_lower_bound,
    windows,
)


PROTOCOL_PATH = Path("SPOT_LONG_PROTOCOL_V3.md")
PROTOCOL_SHA256 = "9560eee6ca455385121812c0cba2ed8858cd7ce031f26c13b7bc528f6959b5b6"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
PROTECTED_START_MS = 1793491200000
THRESHOLD = 0.60
HORIZONS = (12, 48, 288)
MODEL_TYPES = ("logistic", "hist_gradient_boosting")


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def feature_matrix(market: Market, features: dict[str, object]) -> tuple[np.ndarray, np.ndarray]:
    n = len(market)
    streak = features["streak"]
    atr_values = np.asarray(features["atr"], dtype=float)
    atr_mean = np.full(n, np.nan, dtype=float)
    for i in range(n):
        if streak[i] > 288:
            window = atr_values[i - 287 : i + 1]
            if np.isfinite(window).all():
                atr_mean[i] = float(window.mean())
    close = np.asarray(market.closes, dtype=float)
    volume = np.asarray(market.volumes, dtype=float)
    close_high = np.asarray(rolling_max(market.closes, 48, streak), dtype=float)
    close_low = np.asarray(rolling_min(market.closes, 48, streak), dtype=float)
    ema20 = np.asarray(features["ema20"], dtype=float)
    ema50 = np.asarray(features["ema50"], dtype=float)
    volume20 = np.asarray(features["volume20"], dtype=float)
    X = np.full((n, 15), np.nan, dtype=float)
    for i in range(n):
        if streak[i] <= 288 or not math.isfinite(atr_values[i]) or close[i] <= 0:
            continue
        values: list[float] = []
        valid = True
        for lag in (1, 3, 12, 48, 288):
            if market.timestamps[i] - market.timestamps[i - lag] != lag * FIVE_MINUTE_MS:
                valid = False
                break
            values.append(close[i] / close[i - lag] - 1.0)
        if not valid:
            continue
        hidx = previous_higher_index(market.timestamps[i], 3_600_000, features["hourly_map"])
        fidx = previous_higher_index(market.timestamps[i], 14_400_000, features["four_hour_map"])
        if hidx is None or fidx is None:
            continue
        hourly = features["hourly"]
        four_hour = features["four_hour"]
        hourly_fast = features["hourly_ema20"][hidx]
        hourly_slow = features["hourly_ema50"][hidx]
        four_fast = features["four_hour_ema12"][fidx]
        four_slow = features["four_hour_ema26"][fidx]
        if not all(math.isfinite(v) for v in (ema20[i], ema50[i], atr_mean[i], close_high[i], close_low[i], volume20[i], hourly_fast, hourly_slow, four_fast, four_slow)):
            continue
        values.extend(
            [
                (ema20[i] - ema50[i]) / close[i],
                atr_values[i] / close[i],
                atr_values[i] / atr_mean[i] if atr_mean[i] else math.nan,
                (close[i] - close_low[i]) / (close_high[i] - close_low[i]) if close_high[i] > close_low[i] else math.nan,
                volume[i] / volume20[i] if volume20[i] else math.nan,
                (hourly_fast - hourly_slow) / hourly.closes[hidx],
                (four_fast - four_slow) / four_hour.closes[fidx],
                hourly.closes[hidx] / hourly.closes[hidx - 1] - 1.0 if hidx > 0 else math.nan,
                four_hour.closes[fidx] / four_hour.closes[fidx - 1] - 1.0 if fidx > 0 else math.nan,
                1.0,
            ]
        )
        if len(values) == 15 and all(math.isfinite(v) for v in values):
            X[i] = values
    return X, np.isfinite(X).all(axis=1)


def array_from(values: np.ndarray):
    from array import array

    return array("d", (float(value) for value in values))


def labels(market: Market, features: dict[str, object], horizon: int) -> tuple[np.ndarray, np.ndarray]:
    close = np.asarray(market.closes, dtype=float)
    atr_values = np.asarray(features["atr"], dtype=float)
    y = np.full(len(market), -1, dtype=np.int8)
    valid = np.zeros(len(market), dtype=bool)
    for i in range(len(market) - horizon):
        if not math.isfinite(atr_values[i]) or market.timestamps[i + horizon] - market.timestamps[i] != horizon * FIVE_MINUTE_MS:
            continue
        margin = max(0.25 * atr_values[i], 0.001 * close[i])
        y[i] = int(close[i + horizon] - close[i] >= margin)
        valid[i] = True
    return y, valid


def make_model(model_type: str):
    if model_type == "logistic":
        return make_pipeline(
            StandardScaler(),
            LogisticRegression(C=1.0, class_weight="balanced", max_iter=300, random_state=20261211),
        )
    return HistGradientBoostingClassifier(
        learning_rate=0.05,
        max_iter=200,
        max_leaf_nodes=15,
        l2_regularization=1.0,
        random_state=20261211,
    )


def simulate_scores(scores: np.ndarray, indices: np.ndarray, market: Market, minute: Market, features: dict[str, object], start_ms: int, end_ms: int, cost_rate: float = NORMAL_COST_RATE, delay_ms: int = 0):
    variant = Variant("V3", "v3_directional_probability", {"stop_atr": 1.5, "target_r": 2.0})
    selected = set(int(index) for index in indices)
    start = int(np.searchsorted(market.timestamps, start_ms))
    end = int(np.searchsorted(market.timestamps, end_ms))
    trades = []
    index = start
    while index < end:
        if index in selected and scores[index] >= THRESHOLD:
            trade = execute_trade(index, variant, market, minute, features, delay_ms, cost_rate)
            if trade is not None and trade.entry_timestamp_ms >= start_ms and trade.exit_timestamp_ms < end_ms:
                trades.append(trade)
                index = int(np.searchsorted(market.timestamps, trade.exit_timestamp_ms, side="right"))
                continue
        index += 1
    return trades


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--gap-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    if PROTOCOL_SHA256 == "__SET_AFTER_FREEZE__" or sha256(repo_root / PROTOCOL_PATH) != PROTOCOL_SHA256:
        raise SystemExit("V3 protocol must be hashed and frozen before execution")
    if sha256(args.quality_report) != QUALITY_SHA256 or sha256(args.gap_report) != GAP_CROSSCHECK_SHA256:
        raise SystemExit("data evidence hash mismatch")
    quality = json.loads(args.quality_report.read_text(encoding="utf-8"))
    gap_report = json.loads(args.gap_report.read_text(encoding="utf-8"))
    if not gap_report["all_gaps_confirmed_absent_from_rest"]:
        raise SystemExit("gap cross-check failed")
    if sum(item["missing_candle_count"] for archive in quality["summaries"]["spot_1m"]["archives"] for item in archive["gaps"]) / quality["summaries"]["spot_1m"]["rows"] > 0.005:
        raise SystemExit("Amendment 1 gap threshold exceeded")
    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", 60_000)
    features = build_features(market)
    X, feature_valid = feature_matrix(market, features)
    result = {model_type: {"folds": [], "trades": [], "doubled_trades": [], "delay_trades": [], "candidate_diagnostics": {}} for model_type in MODEL_TYPES}
    for train_start, test_start, test_end, year in windows():
        purge_end = test_start - max(HORIZONS) * FIVE_MINUTE_MS
        for model_type in MODEL_TYPES:
            candidates = []
            for horizon in HORIZONS:
                y, label_valid = labels(market, features, horizon)
                train_mask = feature_valid & label_valid & (np.asarray(market.timestamps) >= train_start) & (np.asarray(market.timestamps) < purge_end)
                test_mask = feature_valid & label_valid & (np.asarray(market.timestamps) >= test_start) & (np.asarray(market.timestamps) < test_end)
                train_indices = np.flatnonzero(train_mask)
                test_indices = np.flatnonzero(test_mask)
                if len(train_indices) < 1000 or len(np.unique(y[train_indices])) < 2:
                    continue
                model = make_model(model_type)
                model.fit(X[train_indices], y[train_indices])
                train_scores = model.predict_proba(X[train_indices])[:, 1]
                test_scores = model.predict_proba(X[test_indices])[:, 1]
                full_scores = np.full(len(market), 0.0, dtype=float)
                full_scores[train_indices] = train_scores
                full_scores[test_indices] = test_scores
                train_trades = simulate_scores(full_scores, train_indices, market, minute, features, train_start, test_start)
                test_trades = simulate_scores(full_scores, test_indices, market, minute, features, test_start, test_end)
                train_metrics = trade_metrics(train_trades)
                candidates.append({"horizon": horizon, "model": model, "train_indices": train_indices, "test_indices": test_indices, "scores": full_scores, "train_trades": train_trades, "test_trades": test_trades, "train_metrics": train_metrics, "train_log_loss": float(log_loss(y[train_indices], train_scores, labels=[0, 1])), "test_metrics": trade_metrics(test_trades)})
                result[model_type]["candidate_diagnostics"].setdefault(str(year), {})[str(horizon)] = {"train_metrics": train_metrics, "train_log_loss": candidates[-1]["train_log_loss"], "test_metrics": candidates[-1]["test_metrics"]}
            eligible = [item for item in candidates if item["train_metrics"]["trades"] >= 30]
            selected = min(eligible, key=lambda item: (item["train_log_loss"], -item["train_metrics"]["profit_factor"], item["horizon"])) if eligible else None
            fold = {"year": year, "train_start_ms": train_start, "test_start_ms": test_start, "test_end_ms": test_end, "selected_horizon": selected["horizon"] if selected else None}
            if selected:
                test_trades = selected["test_trades"]
                double_trades = simulate_scores(selected["scores"], selected["test_indices"], market, minute, features, test_start, test_end, DOUBLED_SLIPPAGE_COST_RATE)
                delay_trades = simulate_scores(selected["scores"], selected["test_indices"], market, minute, features, test_start, test_end, NORMAL_COST_RATE, 5 * 60 * 1000)
                fold.update({"normal": trade_metrics(test_trades), "doubled_slippage": trade_metrics(double_trades), "delay_5m": trade_metrics(delay_trades)})
                result[model_type]["trades"].extend(asdict(trade) for trade in test_trades)
                result[model_type]["doubled_trades"].extend(asdict(trade) for trade in double_trades)
                result[model_type]["delay_trades"].extend(asdict(trade) for trade in delay_trades)
            else:
                fold.update({"normal": trade_metrics([]), "doubled_slippage": trade_metrics([]), "delay_5m": trade_metrics([])})
            result[model_type]["folds"].append(fold)
    for model_type, item in result.items():
        trades = []
        for raw in item["trades"]:
            from scripts.autonomous_research_v2 import Trade
            trades.append(Trade(**raw))
        metrics = trade_metrics(trades)
        metrics["bootstrap_lower_bound_r"] = weekly_block_lower_bound(trades)
        metrics["doubled_slippage"] = trade_metrics([Trade(**raw) for raw in item["doubled_trades"]])
        metrics["delay_5m"] = trade_metrics([Trade(**raw) for raw in item["delay_trades"]])
        metrics["year_expectancy_r"] = {}
        for trade in trades:
            year_key = str(np.datetime64(trade.entry_timestamp_ms, "ms").astype("datetime64[Y]"))
            metrics["year_expectancy_r"].setdefault(year_key, []).append(trade.net_r)
        metrics["year_expectancy_r"] = {year: sum(values) / len(values) for year, values in metrics["year_expectancy_r"].items()}
        metrics["positive_year_fraction"] = sum(value > 0 for value in metrics["year_expectancy_r"].values()) / len(metrics["year_expectancy_r"]) if metrics["year_expectancy_r"] else 0.0
        metrics["after_tax_total_r"] = sum(trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in trades)
        metrics["passes"] = {
            "trades_at_least_200": metrics["trades"] >= 200,
            "net_expectancy_at_least_0_10R": (metrics["net_expectancy_r"] or -math.inf) >= 0.10,
            "bootstrap_lower_bound_above_zero": (metrics["bootstrap_lower_bound_r"] or -math.inf) > 0,
            "profit_factor_at_least_1_50": metrics["profit_factor"] >= 1.50,
            "drawdown_at_most_20R": metrics["max_drawdown_r"] <= 20,
            "positive_expectancy_in_two_thirds_years": metrics["positive_year_fraction"] >= 2 / 3,
            "after_tax_positive": metrics["after_tax_total_r"] > 0,
            "doubled_slippage_positive": metrics["doubled_slippage"]["net_total_r"] > 0,
            "delay_5m_positive": metrics["delay_5m"]["net_total_r"] > 0,
        }
        item["pooled_metrics"] = metrics
        item["family_passed"] = all(metrics["passes"].values())
        item.pop("doubled_trades", None)
        item.pop("delay_trades", None)
    payload = {"schema": "alphalens.autonomous-research-v3.result.v1", "protocol_sha256": PROTOCOL_SHA256, "development_only": True, "protected_holdout_accessed": False, "scope": {"symbol": "BTCUSDT", "venue": "Binance spot", "signal_timeframe": "5m", "direction": "long-only"}, "git": {"commit": subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=repo_root, text=True).strip()}, "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)}, "model_candidates": [{"model_type": model_type, "horizon_bars": horizon, "threshold": THRESHOLD} for model_type in MODEL_TYPES for horizon in HORIZONS], "families": result}
    payload = json_safe(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: {"passed": value["family_passed"], "metrics": value["pooled_metrics"]} for key, value in result.items()}, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
