"""Fresh V4 validation on the previously unused July-October 2026 period."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import subprocess
from pathlib import Path
from dataclasses import asdict
from datetime import datetime, timezone

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts.autonomous_research_v2 import (
    BOOTSTRAP_ALPHA,
    DOUBLED_SLIPPAGE_COST_RATE,
    FIVE_MINUTE_MS,
    NORMAL_COST_RATE,
    Trade,
    build_features,
    execute_trade,
    load_archives,
    sha256,
    sha256_path,
    trade_metrics,
    weekly_block_lower_bound,
)
from scripts.autonomous_research_v3 import feature_matrix, labels


PROTOCOL_SHA256 = "639b714980ae335b2e0764c8f4433964e630763cf390605d7a903303de4a2b1a"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
PROTECTED_START_MS = 1793491200000
FRESH_START_MS = int(datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp() * 1000)
FRESH_END_MS = PROTECTED_START_MS
HORIZONS = (12, 48, 288)
THRESHOLDS = (0.50, 0.55, 0.60)


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def simulate(scores: np.ndarray, threshold: float, indices: np.ndarray, market, minute, features, start_ms: int, end_ms: int, cost_rate: float = NORMAL_COST_RATE, delay_ms: int = 0):
    variant = __import__("scripts.autonomous_research_v2", fromlist=["Variant"]).Variant("V4", "v4_probability", {"stop_atr": 1.5, "target_r": 2.0})
    eligible = set(int(index) for index in indices)
    start = bisect.bisect_left(market.timestamps, start_ms)
    end = bisect.bisect_left(market.timestamps, end_ms)
    trades = []
    index = start
    while index < end:
        if index in eligible and scores[index] >= threshold:
            trade = execute_trade(index, variant, market, minute, features, delay_ms, cost_rate)
            if trade is not None and trade.entry_timestamp_ms >= start_ms and trade.exit_timestamp_ms < end_ms:
                trades.append(trade)
                index = bisect.bisect_right(market.timestamps, trade.exit_timestamp_ms)
                continue
        index += 1
    return trades


def year_expectancy(trades: list[Trade]) -> dict[str, float]:
    groups: dict[str, list[float]] = {}
    for trade in trades:
        year = datetime.fromtimestamp(trade.entry_timestamp_ms / 1000, timezone.utc).strftime("%Y")
        groups.setdefault(year, []).append(trade.net_r)
    return {year: sum(values) / len(values) for year, values in sorted(groups.items())}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--gap-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    protocol = repo_root / "SPOT_LONG_PROTOCOL_V4.md"
    if sha256(protocol) != PROTOCOL_SHA256:
        raise SystemExit("V4 protocol hash mismatch")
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
    timestamps = np.asarray(market.timestamps)
    output = {}
    for horizon in HORIZONS:
        y, label_valid = labels(market, features, horizon)
        train_mask = feature_valid & label_valid & (timestamps < FRESH_START_MS - 288 * FIVE_MINUTE_MS)
        test_mask = feature_valid & label_valid & (timestamps >= FRESH_START_MS) & (timestamps < FRESH_END_MS)
        train_indices = np.flatnonzero(train_mask)
        test_indices = np.flatnonzero(test_mask)
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, class_weight="balanced", max_iter=300, random_state=20261211))
        model.fit(X[train_indices], y[train_indices])
        train_prob = model.predict_proba(X[train_indices])[:, 1]
        test_prob = model.predict_proba(X[test_indices])[:, 1]
        scores = np.zeros(len(market), dtype=float)
        scores[train_indices] = train_prob
        scores[test_indices] = test_prob
        for threshold in THRESHOLDS:
            key = f"logistic_h{horizon}_threshold_{threshold:.2f}"
            normal = simulate(scores, threshold, test_indices, market, minute, features, FRESH_START_MS, FRESH_END_MS)
            doubled = simulate(scores, threshold, test_indices, market, minute, features, FRESH_START_MS, FRESH_END_MS, DOUBLED_SLIPPAGE_COST_RATE)
            delayed = simulate(scores, threshold, test_indices, market, minute, features, FRESH_START_MS, FRESH_END_MS, NORMAL_COST_RATE, 5 * 60 * 1000)
            metrics = trade_metrics(normal)
            metrics["bootstrap_lower_bound_r"] = weekly_block_lower_bound(normal)
            metrics["year_expectancy_r"] = year_expectancy(normal)
            metrics["positive_year_fraction"] = sum(value > 0 for value in metrics["year_expectancy_r"].values()) / len(metrics["year_expectancy_r"]) if metrics["year_expectancy_r"] else 0.0
            metrics["after_tax_total_r"] = sum(trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in normal)
            metrics["doubled_slippage"] = trade_metrics(doubled)
            metrics["delay_5m"] = trade_metrics(delayed)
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
            output[key] = {"horizon_bars": horizon, "threshold": threshold, "train_rows": len(train_indices), "test_rows": len(test_indices), "train_log_loss": float(log_loss(y[train_indices], train_prob, labels=[0, 1])), "metrics": metrics, "passed": all(metrics["passes"].values()), "trades": [asdict(trade) for trade in normal]}
    payload = {"schema": "alphalens.autonomous-research-v4.result.v1", "protocol_sha256": PROTOCOL_SHA256, "development_only": True, "protected_holdout_accessed": False, "fresh_period": {"start_ms": FRESH_START_MS, "end_ms": FRESH_END_MS}, "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)}, "candidates": json_safe(output), "candidate_passed": any(item["passed"] for item in output.values())}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: {"trades": value["metrics"]["trades"], "expectancy": value["metrics"]["net_expectancy_r"], "passed": value["passed"]} for key, value in output.items()}, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
