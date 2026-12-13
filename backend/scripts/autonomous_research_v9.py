"""Run the pre-registered V9 chronologically calibrated research cycle."""

from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss

from scripts import autonomous_research_v5 as v5
from scripts.autonomous_research_v2 import FIVE_MINUTE_MS, Trade, build_features, load_archives, sha256, sha256_path, trade_metrics, windows
from scripts.autonomous_research_v3 import feature_matrix
from scripts.autonomous_research_v6 import calibration, six_months_before


PROTOCOL_PATH = Path("SPOT_LONG_PROTOCOL_V9.md")
PROTOCOL_SHA256 = "066721731c4869eb997c1115336ac1a6ec1018f338544dd04312526a1fb1ef38"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
STOPS = (2.0, 3.0, 4.0)
TARGETS = (1.5, 2.0, 2.5)
HORIZONS = (48, 288)
THRESHOLDS = (0.35, 0.40, 0.45, 0.50, 0.55, 0.60)
CANDIDATE_COUNT = 108
BOOTSTRAP_ALPHA = 0.05 / CANDIDATE_COUNT
SEED = 20261214


def cid(stop: float, target: float, horizon: int, threshold: float) -> str:
    return f"calibrated_hgb.s{stop:g}.t{target:g}.h{horizon}.p{threshold:.2f}"


def calibrator(raw: np.ndarray, labels: np.ndarray) -> LogisticRegression:
    model = LogisticRegression(C=1.0, max_iter=300, random_state=SEED)
    model.fit(raw.reshape(-1, 1), labels)
    return model


def lower_bound(trades: list[Trade]) -> float:
    if not trades:
        return math.nan
    blocks: dict[tuple[int, int], list[float]] = {}
    for trade in trades:
        date = datetime.fromtimestamp(trade.entry_timestamp_ms / 1000, timezone.utc).date()
        iso = date.isocalendar()
        blocks.setdefault((iso.year, iso.week), []).append(trade.net_r)
    values = list(blocks.values())
    rng = random.Random(SEED)
    means = []
    for _ in range(v5.BOOTSTRAP_SAMPLES):
        sample = [values[rng.randrange(len(values))] for _ in values]
        means.append(sum(sum(block) for block in sample) / sum(len(block) for block in sample))
    means.sort()
    return means[max(0, int(BOOTSTRAP_ALPHA * len(means)) - 1)]


def gates(metrics: dict[str, object]) -> dict[str, bool]:
    doubled = metrics["doubled_slippage"]
    delayed = metrics["delay_5m"]
    baseline = metrics["random_baseline"]
    brier = metrics["calibration"].get("brier")
    base = metrics["calibration"].get("base_rate_brier")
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
        "better_than_equal_count_random": baseline is not None and baseline["trades"] == metrics["trades"] and metrics["net_total_r"] > baseline["net_total_r"],
        "calibration_beats_constant_baseline": brier is not None and base is not None and brier <= base,
    }


def aggregate(result: dict[str, object]) -> dict[str, object]:
    trades = [Trade(**raw) for raw in result["trades"]]
    metrics = trade_metrics(trades)
    metrics["bootstrap_lower_bound_r"] = lower_bound(trades)
    metrics["doubled_slippage"] = trade_metrics([Trade(**raw) for raw in result["doubled_trades"]])
    metrics["delay_5m"] = trade_metrics([Trade(**raw) for raw in result["delay_trades"]])
    metrics["random_baseline"] = trade_metrics([Trade(**raw) for raw in result["baseline_trades"]]) if result["baseline_trades"] else None
    metrics["calibration"] = calibration(np.asarray(result["calibration_y"], dtype=np.int8), np.asarray(result["calibration_p"], dtype=float))
    years: dict[str, list[float]] = {}
    for trade in trades:
        year = str(np.datetime64(trade.entry_timestamp_ms, "ms").astype("datetime64[Y]"))
        years.setdefault(year, []).append(trade.net_r)
    metrics["year_expectancy_r"] = {year: sum(values) / len(values) for year, values in years.items()}
    metrics["positive_year_fraction"] = sum(value > 0 for value in metrics["year_expectancy_r"].values()) / len(metrics["year_expectancy_r"]) if metrics["year_expectancy_r"] else 0.0
    metrics["after_tax_total_r"] = sum(trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in trades)
    metrics["passes"] = gates(metrics)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--gap-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    if sha256(root / PROTOCOL_PATH) != PROTOCOL_SHA256:
        raise SystemExit("V9 protocol hash mismatch")
    if sha256(args.quality_report) != QUALITY_SHA256 or sha256(args.gap_report) != GAP_CROSSCHECK_SHA256:
        raise SystemExit("data evidence hash mismatch")
    quality = json.loads(args.quality_report.read_text())
    gap = json.loads(args.gap_report.read_text())
    if quality.get("protected_holdout_accessed") or gap.get("protected_holdout_accessed") or not gap["all_gaps_confirmed_absent_from_rest"]:
        raise SystemExit("holdout or gap guard failed")
    missing = sum(item["missing_candle_count"] for archive in quality["summaries"]["spot_1m"]["archives"] for item in archive["gaps"])
    if missing / quality["summaries"]["spot_1m"]["rows"] > 0.005:
        raise SystemExit("Amendment 1 threshold exceeded")

    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", 60_000)
    features = build_features(market)
    X, feature_valid = feature_matrix(market, features)
    timestamps = np.asarray(market.timestamps)
    labels_cache: dict[tuple[float, float, int], np.ndarray] = {}
    result: dict[str, object] = {"folds": [], "trades": [], "doubled_trades": [], "delay_trades": [], "baseline_trades": [], "candidate_diagnostics": {}, "calibration_y": [], "calibration_p": []}

    for train_start, test_start, test_end, year in windows():
        selection_start = six_months_before(test_start)
        candidates = []
        for stop in STOPS:
            for target in TARGETS:
                for horizon in HORIZONS:
                    geometry = (stop, target, horizon)
                    if geometry not in labels_cache:
                        labels_cache[geometry] = v5.barrier_labels(market, minute, features, stop, target, horizon)
                    labels = labels_cache[geometry]
                    base_indices = np.flatnonzero(feature_valid & (labels >= 0) & (timestamps >= train_start) & (timestamps < selection_start))
                    selection_indices = np.flatnonzero(feature_valid & (labels >= 0) & (timestamps >= selection_start) & (timestamps < test_start))
                    if len(base_indices) < 1000 or not len(selection_indices) or len(np.unique(labels[base_indices])) < 2 or len(np.unique(labels[selection_indices])) < 2:
                        continue
                    base_model = v5.make_model("hist_gradient_boosting")
                    base_model.fit(X[base_indices], labels[base_indices])
                    raw_selection = base_model.predict_proba(X[selection_indices])[:, 1]
                    probability_model = calibrator(raw_selection, labels[selection_indices])
                    calibrated_selection = probability_model.predict_proba(raw_selection.reshape(-1, 1))[:, 1]
                    scores = np.full(len(market), np.nan, dtype=float)
                    scores[selection_indices] = calibrated_selection
                    for threshold in THRESHOLDS:
                        selected_trades = v5.simulate_scores(scores, threshold, stop, target, horizon, market, minute, features, selection_start, test_start)
                        sm = trade_metrics(selected_trades)
                        candidates.append({"stop": stop, "target": target, "horizon": horizon, "threshold": threshold, "candidate_id": cid(stop, target, horizon, threshold), "metrics": sm, "log_loss": float(log_loss(labels[selection_indices], calibrated_selection, labels=[0, 1]))})
        for item in candidates:
            result["candidate_diagnostics"].setdefault(str(year), {})[item["candidate_id"]] = {"selection_trades": item["metrics"]["trades"], "selection_expectancy_r": item["metrics"]["net_expectancy_r"], "selection_after_tax_total_r": item["metrics"]["after_tax_total_r"], "inner_log_loss": item["log_loss"]}
        eligible = [item for item in candidates if item["metrics"]["trades"] >= 30 and item["metrics"]["after_tax_total_r"] > 0]
        selected = max(eligible, key=lambda item: (item["metrics"]["net_expectancy_r"], -item["metrics"]["max_drawdown_r"], -item["log_loss"], item["candidate_id"])) if eligible else None
        if selected is None:
            result["folds"].append({"year": year, "test_start_ms": test_start, "test_end_ms": test_end, "selected_candidate": None, "normal": trade_metrics([])})
            continue
        labels = labels_cache[(selected["stop"], selected["target"], selected["horizon"])]
        base_indices = np.flatnonzero(feature_valid & (labels >= 0) & (timestamps >= train_start) & (timestamps < selection_start))
        selection_indices = np.flatnonzero(feature_valid & (labels >= 0) & (timestamps >= selection_start) & (timestamps < test_start))
        test_indices = np.flatnonzero(feature_valid & (labels >= 0) & (timestamps >= test_start) & (timestamps < test_end))
        base_model = v5.make_model("hist_gradient_boosting")
        base_model.fit(X[base_indices], labels[base_indices])
        probability_model = calibrator(base_model.predict_proba(X[selection_indices])[:, 1], labels[selection_indices])
        probabilities = probability_model.predict_proba(base_model.predict_proba(X[test_indices])[:, 1].reshape(-1, 1))[:, 1]
        scores = np.full(len(market), np.nan, dtype=float)
        scores[test_indices] = probabilities
        normal = v5.simulate_scores(scores, selected["threshold"], selected["stop"], selected["target"], selected["horizon"], market, minute, features, test_start, test_end)
        doubled = v5.simulate_scores(scores, selected["threshold"], selected["stop"], selected["target"], selected["horizon"], market, minute, features, test_start, test_end, cost_rate=v5.DOUBLED_COST)
        delayed = v5.simulate_scores(scores, selected["threshold"], selected["stop"], selected["target"], selected["horizon"], market, minute, features, test_start, test_end, delay_ms=5 * 60 * 1000)
        baseline = v5.random_baseline(len(normal), selected["stop"], selected["target"], selected["horizon"], market, minute, features, test_start, test_end)
        result["trades"].extend(asdict(trade) for trade in normal)
        result["doubled_trades"].extend(asdict(trade) for trade in doubled)
        result["delay_trades"].extend(asdict(trade) for trade in delayed)
        result["baseline_trades"].extend(asdict(trade) for trade in baseline)
        result["calibration_y"].extend(labels[test_indices].astype(int).tolist())
        result["calibration_p"].extend(probabilities.astype(float).tolist())
        result["folds"].append({"year": year, "test_start_ms": test_start, "test_end_ms": test_end, "selected_candidate": selected["candidate_id"], "normal": trade_metrics(normal), "doubled_slippage": trade_metrics(doubled), "delay_5m": trade_metrics(delayed), "random_baseline": trade_metrics(baseline) if baseline else None, "calibration": calibration(labels[test_indices], probabilities)})

    metrics = aggregate(result)
    payload = {"schema": "alphalens.autonomous-research-v9.result.v1", "protocol_sha256": PROTOCOL_SHA256, "development_only": True, "protected_holdout_accessed": False, "scope": {"symbol": "BTCUSDT", "venue": "Binance spot", "signal_timeframe": "5m", "direction": "long-only"}, "candidate_count": CANDIDATE_COUNT, "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)}, "folds": result["folds"], "candidate_diagnostics": result["candidate_diagnostics"], "pooled_metrics": metrics}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(v5.json_safe(payload), indent=2, sort_keys=True))
    print(json.dumps(v5.json_safe({"passed": all(metrics["passes"].values()), "metrics": metrics}), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
