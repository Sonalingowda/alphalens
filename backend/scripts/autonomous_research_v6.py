"""Run the user-authorized V6 continuation research cycle.

Development-only: never reads November, registers an artifact, enables
inference, deploys, or places an order.
"""

from __future__ import annotations

import argparse
import math
import random
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts import autonomous_research_v5 as v5
from scripts.autonomous_research_v2 import (
    BOOTSTRAP_SAMPLES,
    FIVE_MINUTE_MS,
    Market,
    Trade,
    build_features,
    load_archives,
    sha256,
    sha256_path,
    trade_metrics,
    windows,
)
from scripts.autonomous_research_v3 import feature_matrix


PROTOCOL_PATH = Path("SPOT_LONG_PROTOCOL_V6.md")
PROTOCOL_SHA256 = "11e0aebfe3f1d5f62179a31ea8a8392094c1bb2e9fb334b406afebd79a86cae6"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
MODEL_TYPES = ("logistic_unweighted", "hist_gradient_boosting")
STOP_ATR_VALUES = (2.0, 3.0, 4.0)
TARGET_R_VALUES = (1.5, 2.0, 2.5)
HORIZON_VALUES = (48, 288)
THRESHOLDS = (0.35, 0.40, 0.45, 0.50, 0.55, 0.60)
CANDIDATE_COUNT = len(MODEL_TYPES) * len(STOP_ATR_VALUES) * len(TARGET_R_VALUES) * len(HORIZON_VALUES) * len(THRESHOLDS)
BOOTSTRAP_ALPHA = 0.05 / CANDIDATE_COUNT
SELECTION_MIN_TRADES = 30
SEED = 20261214


def candidate_id(model_type: str, stop_atr: float, target_r: float, horizon: int, threshold: float) -> str:
    return f"{model_type}.s{stop_atr:g}.t{target_r:g}.h{horizon}.p{threshold:.2f}"


def make_model(model_type: str):
    if model_type == "logistic_unweighted":
        return make_pipeline(
            StandardScaler(),
            LogisticRegression(C=1.0, max_iter=500, random_state=SEED),
        )
    return v5.make_model("hist_gradient_boosting")


def six_months_before(timestamp_ms: int) -> int:
    value = datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc)
    month = value.month - 6
    year = value.year
    if month <= 0:
        month += 12
        year -= 1
    return int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp() * 1000)


def weekly_block_lower_bound(trades: list[Trade]) -> float:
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
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [values[rng.randrange(len(values))] for _ in values]
        means.append(sum(sum(block) for block in sample) / sum(len(block) for block in sample))
    means.sort()
    return means[max(0, int(BOOTSTRAP_ALPHA * len(means)) - 1)]


def calibration(y: np.ndarray, probabilities: np.ndarray) -> dict[str, float | None]:
    return v5.calibration(y, probabilities)


def pass_gates(metrics: dict[str, object]) -> dict[str, bool]:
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
        "better_than_equal_count_random": (
            baseline is not None
            and baseline["trades"] == metrics["trades"]
            and metrics["net_total_r"] > baseline["net_total_r"]
        ),
        "calibration_beats_constant_baseline": (
            brier is not None and base_brier is not None and brier <= base_brier
        ),
    }


def pooled_metrics(result: dict[str, object]) -> dict[str, object]:
    trades = [Trade(**raw) for raw in result["trades"]]
    metrics = trade_metrics(trades)
    metrics["bootstrap_lower_bound_r"] = weekly_block_lower_bound(trades)
    metrics["doubled_slippage"] = trade_metrics([Trade(**raw) for raw in result["doubled_trades"]])
    metrics["delay_5m"] = trade_metrics([Trade(**raw) for raw in result["delay_trades"]])
    metrics["random_baseline"] = trade_metrics([Trade(**raw) for raw in result["baseline_trades"]]) if result["baseline_trades"] else None
    metrics["calibration"] = calibration(
        np.asarray(result["calibration_y"], dtype=np.int8),
        np.asarray(result["calibration_p"], dtype=float),
    )
    by_year: dict[str, list[float]] = {}
    for trade in trades:
        year = str(np.datetime64(trade.entry_timestamp_ms, "ms").astype("datetime64[Y]"))
        by_year.setdefault(year, []).append(trade.net_r)
    metrics["year_expectancy_r"] = {year: sum(values) / len(values) for year, values in by_year.items()}
    metrics["positive_year_fraction"] = (
        sum(value > 0 for value in metrics["year_expectancy_r"].values()) / len(metrics["year_expectancy_r"])
        if metrics["year_expectancy_r"] else 0.0
    )
    metrics["after_tax_total_r"] = sum(trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in trades)
    metrics["passes"] = pass_gates(metrics)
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
        raise SystemExit("V6 protocol hash mismatch: protocol must remain frozen")
    if sha256(args.quality_report) != QUALITY_SHA256 or sha256(args.gap_report) != GAP_CROSSCHECK_SHA256:
        raise SystemExit("data evidence hash mismatch")
    quality = json.loads(args.quality_report.read_text(encoding="utf-8"))
    gaps = json.loads(args.gap_report.read_text(encoding="utf-8"))
    if quality.get("protected_holdout_accessed") or gaps.get("protected_holdout_accessed"):
        raise SystemExit("protected November holdout evidence was accessed")
    if not gaps["all_gaps_confirmed_absent_from_rest"]:
        raise SystemExit("source gap cross-check failed")
    missing = sum(item["missing_candle_count"] for archive in quality["summaries"]["spot_1m"]["archives"] for item in archive["gaps"])
    if missing / quality["summaries"]["spot_1m"]["rows"] > 0.005:
        raise SystemExit("Amendment 1 gap threshold exceeded")

    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", 60_000)
    features = build_features(market)
    X, feature_valid = feature_matrix(market, features)
    timestamps = np.asarray(market.timestamps)
    label_cache: dict[tuple[float, float, int], np.ndarray] = {}
    results = {
        model_type: {
            "folds": [], "trades": [], "doubled_trades": [], "delay_trades": [],
            "baseline_trades": [], "candidate_diagnostics": {},
            "calibration_y": [], "calibration_p": [],
        }
        for model_type in MODEL_TYPES
    }

    for train_start, test_start, test_end, year in windows():
        selection_start = six_months_before(test_start)
        candidates = []
        for stop_atr in STOP_ATR_VALUES:
            for target_r in TARGET_R_VALUES:
                for horizon in HORIZON_VALUES:
                    geometry = (stop_atr, target_r, horizon)
                    if geometry not in label_cache:
                        label_cache[geometry] = v5.barrier_labels(market, minute, features, stop_atr, target_r, horizon)
                    labels = label_cache[geometry]
                    train_mask = feature_valid & (labels >= 0) & (timestamps >= train_start) & (timestamps < selection_start)
                    selection_mask = feature_valid & (labels >= 0) & (timestamps >= selection_start) & (timestamps < test_start)
                    train_indices = np.flatnonzero(train_mask)
                    selection_indices = np.flatnonzero(selection_mask)
                    if len(train_indices) < 1000 or len(selection_indices) == 0 or len(np.unique(labels[train_indices])) < 2:
                        continue
                    for model_type in MODEL_TYPES:
                        model = make_model(model_type)
                        model.fit(X[train_indices], labels[train_indices])
                        train_probabilities = model.predict_proba(X[train_indices])[:, 1]
                        selection_probabilities = model.predict_proba(X[selection_indices])[:, 1]
                        scores = np.full(len(market), np.nan, dtype=float)
                        scores[selection_indices] = selection_probabilities
                        for threshold in THRESHOLDS:
                            selection_trades = v5.simulate_scores(
                                scores, threshold, stop_atr, target_r, horizon,
                                market, minute, features, selection_start, test_start,
                            )
                            sm = trade_metrics(selection_trades)
                            candidates.append({
                                "model_type": model_type, "stop_atr": stop_atr, "target_r": target_r,
                                "horizon": horizon, "threshold": threshold,
                                "candidate_id": candidate_id(model_type, stop_atr, target_r, horizon, threshold),
                                "selection_metrics": sm, "inner_log_loss": float(log_loss(labels[train_indices], train_probabilities, labels=[0, 1])),
                            })
        for item in candidates:
            results[item["model_type"]]["candidate_diagnostics"].setdefault(str(year), {})[item["candidate_id"]] = {
                "selection_trades": item["selection_metrics"]["trades"],
                "selection_expectancy_r": item["selection_metrics"]["net_expectancy_r"],
                "selection_after_tax_total_r": item["selection_metrics"]["after_tax_total_r"],
                "inner_log_loss": item["inner_log_loss"],
            }
        eligible = [item for item in candidates if item["selection_metrics"]["trades"] >= SELECTION_MIN_TRADES and item["selection_metrics"]["after_tax_total_r"] > 0]
        selected = max(eligible, key=lambda item: (item["selection_metrics"]["net_expectancy_r"], -item["selection_metrics"]["max_drawdown_r"], item["candidate_id"])) if eligible else None
        if selected is None:
            for result in results.values():
                result["folds"].append({"year": year, "test_start_ms": test_start, "test_end_ms": test_end, "selected_candidate": None, "normal": trade_metrics([])})
            continue

        labels = label_cache[(selected["stop_atr"], selected["target_r"], selected["horizon"])]
        purge_end = test_start - selected["horizon"] * FIVE_MINUTE_MS
        full_mask = feature_valid & (labels >= 0) & (timestamps >= train_start) & (timestamps < purge_end)
        test_mask = feature_valid & (labels >= 0) & (timestamps >= test_start) & (timestamps < test_end)
        full_indices = np.flatnonzero(full_mask)
        test_indices = np.flatnonzero(test_mask)
        final_model = make_model(selected["model_type"])
        final_model.fit(X[full_indices], labels[full_indices])
        probabilities = final_model.predict_proba(X[test_indices])[:, 1]
        scores = np.full(len(market), np.nan, dtype=float)
        scores[test_indices] = probabilities
        normal = v5.simulate_scores(scores, selected["threshold"], selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end)
        doubled = v5.simulate_scores(scores, selected["threshold"], selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end, cost_rate=v5.DOUBLED_COST)
        delayed = v5.simulate_scores(scores, selected["threshold"], selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end, delay_ms=5 * 60 * 1000)
        baseline = v5.random_baseline(len(normal), selected["stop_atr"], selected["target_r"], selected["horizon"], market, minute, features, test_start, test_end)
        result = results[selected["model_type"]]
        result["trades"].extend(asdict(trade) for trade in normal)
        result["doubled_trades"].extend(asdict(trade) for trade in doubled)
        result["delay_trades"].extend(asdict(trade) for trade in delayed)
        result["baseline_trades"].extend(asdict(trade) for trade in baseline)
        result["calibration_y"].extend(labels[test_indices].astype(int).tolist())
        result["calibration_p"].extend(probabilities.astype(float).tolist())
        result["folds"].append({
            "year": year, "test_start_ms": test_start, "test_end_ms": test_end,
            "selected_candidate": selected["candidate_id"], "normal": trade_metrics(normal),
            "doubled_slippage": trade_metrics(doubled), "delay_5m": trade_metrics(delayed),
            "random_baseline": trade_metrics(baseline) if baseline else None,
            "calibration": calibration(labels[test_indices], probabilities),
        })

    families = {}
    for model_type, result in results.items():
        metrics = pooled_metrics(result)
        families[model_type] = {
            "folds": result["folds"], "candidate_diagnostics": result["candidate_diagnostics"],
            "pooled_metrics": metrics, "family_passed": all(metrics["passes"].values()),
        }
    payload = {
        "schema": "alphalens.autonomous-research-v6.result.v1",
        "protocol_sha256": PROTOCOL_SHA256, "development_only": True,
        "protected_holdout_accessed": False,
        "scope": {"symbol": "BTCUSDT", "venue": "Binance spot", "signal_timeframe": "5m", "direction": "long-only"},
        "candidate_count": CANDIDATE_COUNT,
        "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)},
        "families": families,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(__import__("json").dumps(v5.json_safe(payload), indent=2, sort_keys=True), encoding="utf-8")
    print(__import__("json").dumps({name: {"passed": data["family_passed"], "metrics": data["pooled_metrics"]} for name, data in families.items()}, indent=2, sort_keys=True))


if __name__ == "__main__":
    import json
    main()
