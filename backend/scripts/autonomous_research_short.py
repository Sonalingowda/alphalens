"""Run the frozen, signals-only short-side development research."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import random
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from dataclasses import asdict
from pathlib import Path

from scripts.autonomous_research_v2 import (
    BOOTSTRAP_ALPHA,
    BOOTSTRAP_SAMPLES,
    DOUBLED_SLIPPAGE_COST_RATE,
    FIVE_MINUTE_MS,
    MAX_COST_R,
    NORMAL_COST_RATE,
    ONE_MINUTE_MS,
    Trade,
    Variant,
    build_features,
    load_archives,
    previous_higher_index,
    sha256,
    sha256_path,
    trade_metrics,
    variants,
    windows,
)


PROTOCOL_SHA256 = "ceef775436cad21dd55343a6bd0f2cc3c2ec99314eae64b6e73287f8c7b81cf7"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
PROTECTED_START_MS = 1793491200000


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def short_variants() -> list[Variant]:
    result = []
    for item in variants():
        result.append(Variant(item.identifier, item.family, dict(item.params)))
    return result


def signal_at(index: int, variant: Variant, market, f) -> bool:
    streak = f["streak"]
    atr_values = f["atr"]
    if not math.isfinite(atr_values[index]):
        return False
    params = variant.params
    if variant.family == "trend_pullback":
        lookback = max(int(params["pullback_bars"]), 3)
        if streak[index] <= lookback:
            return False
        ema_values = f[f"ema{int(params['pullback_ema'])}"]
        if not math.isfinite(ema_values[index]) or index == 0:
            return False
        hidx = previous_higher_index(market.timestamps[index], 3_600_000, f["hourly_map"])
        if hidx is None:
            return False
        fast = f[f"hourly_ema{int(params['trend_fast'])}"][hidx]
        slow = f[f"hourly_ema{int(params['trend_slow'])}"][hidx]
        if not (math.isfinite(fast) and math.isfinite(slow) and fast < slow):
            return False
        start = index - lookback + 1
        return any(market.highs[item] >= ema_values[item] for item in range(start, index + 1)) and market.closes[index] < ema_values[index] and market.closes[index] < market.lows[index - 1]
    if variant.family == "volatility_breakout":
        range_bars = int(params["range_bars"])
        if streak[index] <= max(range_bars, 20):
            return False
        prior_low = min(market.lows[index - range_bars : index])
        hidx = previous_higher_index(market.timestamps[index], 14_400_000, f["four_hour_map"])
        if hidx is None:
            return False
        fast = f["four_hour_ema12"][hidx]
        slow = f["four_hour_ema26"][hidx]
        volume_average = sum(market.volumes[index - 20 : index]) / 20.0
        return math.isfinite(fast) and math.isfinite(slow) and fast <= slow and market.closes[index] < prior_low and market.volumes[index] > float(params["volume_factor"]) * volume_average
    if variant.family == "sweep_reversal":
        lookback = int(params["lookback"])
        if streak[index] <= lookback:
            return False
        prior_high = max(market.highs[index - lookback : index])
        return market.highs[index] > prior_high and market.closes[index] < prior_high - float(params["recovery_atr"]) * atr_values[index]
    raise ValueError(variant.family)


def execute_short(signal_index: int, variant: Variant, market, minute, f, delay_ms=0, cost_rate=NORMAL_COST_RATE):
    signal_close_ms = market.timestamps[signal_index] + FIVE_MINUTE_MS
    requested_entry_ms = signal_close_ms + delay_ms
    entry_index = bisect.bisect_left(minute.timestamps, requested_entry_ms)
    if entry_index >= len(minute):
        return None
    entry_price = minute.opens[entry_index]
    stop_distance = float(variant.params["stop_atr"]) * f["atr"][signal_index]
    if not math.isfinite(stop_distance) or stop_distance <= 0:
        return None
    if entry_price < market.closes[signal_index] - 0.15 * stop_distance:
        return None
    cost_r = cost_rate * entry_price / stop_distance
    if cost_r > MAX_COST_R:
        return None
    stop_price = entry_price + stop_distance
    target_price = entry_price - float(variant.params["target_r"]) * stop_distance
    expiry_ms = requested_entry_ms + 24 * 60 * 60 * 1000
    last_index = bisect.bisect_right(minute.timestamps, expiry_ms) - 1
    previous_timestamp = None
    for index in range(entry_index, min(last_index + 1, len(minute))):
        timestamp = minute.timestamps[index]
        if previous_timestamp is not None and timestamp - previous_timestamp > ONE_MINUTE_MS:
            exit_price = max(stop_price, minute.opens[index])
            gross_r = (entry_price - exit_price) / stop_distance
            return Trade(variant.family, variant.identifier, market.timestamps[signal_index], requested_entry_ms, timestamp, entry_price, stop_price, target_price, exit_price, stop_distance, gross_r, cost_r, gross_r - cost_r, "GAP_STOP", True, index - entry_index + 1)
        candle_open = minute.opens[index]
        candle_high = minute.highs[index]
        candle_low = minute.lows[index]
        if candle_high >= stop_price and candle_low <= target_price:
            exit_price = max(stop_price, candle_open)
            outcome = "AMBIGUOUS_STOP_FIRST"
        elif candle_high >= stop_price:
            exit_price = max(stop_price, candle_open)
            outcome = "STOP_HIT"
        elif candle_low <= target_price:
            exit_price = min(target_price, candle_open)
            outcome = "TARGET_HIT"
        elif timestamp >= expiry_ms:
            exit_price = minute.closes[index]
            outcome = "TIMEOUT"
        else:
            previous_timestamp = timestamp
            continue
        gross_r = (entry_price - exit_price) / stop_distance
        return Trade(variant.family, variant.identifier, market.timestamps[signal_index], requested_entry_ms, timestamp, entry_price, stop_price, target_price, exit_price, stop_distance, gross_r, cost_r, gross_r - cost_r, outcome, False, index - entry_index + 1)
    return None


def simulate(variant, market, minute, f, start_ms, end_ms, delay_ms=0, cost_rate=NORMAL_COST_RATE):
    start = bisect.bisect_left(market.timestamps, start_ms)
    end = bisect.bisect_left(market.timestamps, end_ms)
    trades = []
    index = start
    while index < end:
        if signal_at(index, variant, market, f):
            trade = execute_short(index, variant, market, minute, f, delay_ms, cost_rate)
            if trade is not None and trade.entry_timestamp_ms >= start_ms and trade.exit_timestamp_ms < end_ms:
                trades.append(trade)
                index = bisect.bisect_right(market.timestamps, trade.exit_timestamp_ms)
                continue
        index += 1
    return trades


def bootstrap_lower_bound(trades):
    if not trades:
        return math.nan
    blocks = defaultdict(list)
    for trade in trades:
        date = datetime.fromtimestamp(trade.entry_timestamp_ms / 1000, timezone.utc).date()
        iso = date.isocalendar()
        blocks[(iso.year, iso.week)].append(trade.net_r)
    block_values = list(blocks.values())
    rng = random.Random(20261213)
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [block_values[rng.randrange(len(block_values))] for _ in block_values]
        means.append(sum(sum(block) for block in sample) / sum(len(block) for block in sample))
    means.sort()
    return means[max(0, int(BOOTSTRAP_ALPHA * len(means)) - 1)]


def year_expectancy(trades):
    grouped = defaultdict(list)
    for trade in trades:
        grouped[datetime.fromtimestamp(trade.entry_timestamp_ms / 1000, timezone.utc).strftime("%Y")].append(trade.net_r)
    return {year: sum(values) / len(values) for year, values in sorted(grouped.items())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--gap-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    protocol = repo_root / "SPOT_SHORT_PROTOCOL_V1.md"
    if sha256(protocol) != PROTOCOL_SHA256:
        raise SystemExit("short protocol hash mismatch")
    if sha256(args.quality_report) != QUALITY_SHA256 or sha256(args.gap_report) != GAP_CROSSCHECK_SHA256:
        raise SystemExit("data evidence hash mismatch")
    quality = json.loads(args.quality_report.read_text(encoding="utf-8"))
    gap_report = json.loads(args.gap_report.read_text(encoding="utf-8"))
    if not gap_report["all_gaps_confirmed_absent_from_rest"]:
        raise SystemExit("gap cross-check failed")
    if sum(item["missing_candle_count"] for archive in quality["summaries"]["spot_1m"]["archives"] for item in archive["gaps"]) / quality["summaries"]["spot_1m"]["rows"] > 0.005:
        raise SystemExit("gap threshold exceeded")
    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", ONE_MINUTE_MS)
    features = build_features(market)
    all_variants = short_variants()
    result = {family: {"folds": [], "trades": [], "variant_diagnostics": {}} for family in ("trend_pullback", "volatility_breakout", "sweep_reversal")}
    for train_start, test_start, test_end, year in windows():
        for family in result:
            family_variants = [item for item in all_variants if item.family == family]
            diagnostics = {}
            eligible = []
            for variant in family_variants:
                train_trades = simulate(variant, market, minute, features, train_start, test_start)
                metrics = trade_metrics(train_trades)
                diagnostics[variant.identifier] = metrics
                if metrics["trades"] >= 30:
                    eligible.append((metrics["net_expectancy_r"], -metrics["max_drawdown_r"], variant.identifier, variant))
            selected = sorted(eligible, reverse=True)[0][3] if eligible else None
            result[family]["variant_diagnostics"][str(year)] = diagnostics
            fold = {"year": year, "train_start_ms": train_start, "test_start_ms": test_start, "test_end_ms": test_end, "selected_variant": selected.identifier if selected else None}
            if selected:
                normal = simulate(selected, market, minute, features, test_start, test_end)
                doubled = simulate(selected, market, minute, features, test_start, test_end, cost_rate=DOUBLED_SLIPPAGE_COST_RATE)
                delayed = simulate(selected, market, minute, features, test_start, test_end, delay_ms=5 * 60 * 1000)
                fold.update({"normal": trade_metrics(normal), "doubled_slippage": trade_metrics(doubled), "delay_5m": trade_metrics(delayed)})
                result[family]["trades"].extend(asdict(trade) for trade in normal)
            else:
                fold.update({"normal": trade_metrics([]), "doubled_slippage": trade_metrics([]), "delay_5m": trade_metrics([])})
            result[family]["folds"].append(fold)
    for family, item in result.items():
        trades = [Trade(**raw) for raw in item["trades"]]
        metrics = trade_metrics(trades)
        metrics["bootstrap_lower_bound_r"] = bootstrap_lower_bound(trades)
        metrics["year_expectancy_r"] = year_expectancy(trades)
        metrics["positive_year_fraction"] = sum(value > 0 for value in metrics["year_expectancy_r"].values()) / len(metrics["year_expectancy_r"]) if metrics["year_expectancy_r"] else 0.0
        metrics["after_tax_total_r"] = sum(trade.net_r - 0.312 * max(trade.net_r, 0.0) for trade in trades)
        doubled = []
        delayed = []
        for fold in item["folds"]:
            if fold["selected_variant"]:
                variant = next(candidate for candidate in all_variants if candidate.identifier == fold["selected_variant"])
                doubled.extend(simulate(variant, market, minute, features, fold["test_start_ms"], fold["test_end_ms"], cost_rate=DOUBLED_SLIPPAGE_COST_RATE))
                delayed.extend(simulate(variant, market, minute, features, fold["test_start_ms"], fold["test_end_ms"], delay_ms=5 * 60 * 1000))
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
        item["pooled_metrics"] = metrics
        item["family_passed"] = all(metrics["passes"].values())
    payload = {"schema": "alphalens.autonomous-research-short-v1.result.v1", "protocol_sha256": PROTOCOL_SHA256, "development_only": True, "protected_holdout_accessed": False, "scope": {"symbol": "BTCUSDT", "venue": "short-capable execution required", "signal_timeframe": "5m", "direction": "short-only"}, "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)}, "families": json_safe(result)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({family: {"passed": item["family_passed"], "metrics": item["pooled_metrics"]} for family, item in result.items()}, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
