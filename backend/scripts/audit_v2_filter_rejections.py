"""Audit rejection counts for the already-completed V2 walk-forward run.

This is reporting only: it does not fit, tune, or execute a new research
version. It replays the frozen V2 selected test path and classifies the first
blocking filter for every selected test-window candidate.
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from scripts.autonomous_research_v2 import (
    FIVE_MINUTE_MS,
    MAX_COST_R,
    NORMAL_COST_RATE,
    build_features,
    execute_trade,
    load_archives,
    previous_higher_index,
    variants,
)


def signal_reason(index, variant, market, f) -> str:
    """Return the first V2 signal-stage filter that rejects this candle."""
    family = variant.family
    params = variant.params
    streak = f["streak"]
    atr_values = f["atr"]
    if not math.isfinite(atr_values[index]):
        return "atr_unavailable"
    if family == "trend_pullback":
        lookback = max(int(params["pullback_bars"]), 3)
        if streak[index] <= lookback:
            return "lookback_rebuild"
        ema_values = f[f"ema{int(params['pullback_ema'])}"]
        if not math.isfinite(ema_values[index]) or index == 0:
            return "pullback_ema_unavailable"
        hidx = previous_higher_index(market.timestamps[index], 3_600_000, f["hourly_map"])
        if hidx is None:
            return "higher_tf_bar_unavailable"
        fast = f[f"hourly_ema{int(params['trend_fast'])}"][hidx]
        slow = f[f"hourly_ema{int(params['trend_slow'])}"][hidx]
        if not (math.isfinite(fast) and math.isfinite(slow)):
            return "higher_tf_ema_unavailable"
        if not fast > slow:
            return "higher_tf_trend_gate"
        start = index - lookback + 1
        if not any(market.lows[item] <= ema_values[item] for item in range(start, index + 1)):
            return "pullback_touch"
        if market.closes[index] <= ema_values[index]:
            return "pullback_reclaim"
        if market.closes[index] <= market.highs[index - 1]:
            return "previous_high_break"
        return "signal_pass"
    if family == "volatility_breakout":
        range_bars = int(params["range_bars"])
        if streak[index] <= max(range_bars, 20):
            return "lookback_rebuild"
        hidx = previous_higher_index(market.timestamps[index], 14_400_000, f["four_hour_map"])
        if hidx is None:
            return "higher_tf_bar_unavailable"
        fast = f["four_hour_ema12"][hidx]
        slow = f["four_hour_ema26"][hidx]
        if not (math.isfinite(fast) and math.isfinite(slow)):
            return "higher_tf_ema_unavailable"
        if fast < slow:
            return "higher_tf_trend_gate"
        prior_high = max(market.highs[index - range_bars : index])
        if market.closes[index] <= prior_high:
            return "range_breakout"
        volume_average = sum(market.volumes[index - 20 : index]) / 20.0
        if market.volumes[index] <= float(params["volume_factor"]) * volume_average:
            return "volume_confirmation"
        return "signal_pass"
    if family == "sweep_reversal":
        lookback = int(params["lookback"])
        if streak[index] <= lookback:
            return "lookback_rebuild"
        prior_low = min(market.lows[index - lookback : index])
        if market.lows[index] >= prior_low:
            return "sweep_low"
        if market.closes[index] <= prior_low + float(params["recovery_atr"]) * atr_values[index]:
            return "recovery_confirmation"
        return "signal_pass"
    raise ValueError(f"unknown family: {family}")


def execution_reason(index, variant, market, minute, f, start_ms, end_ms):
    signal_close_ms = market.timestamps[index] + FIVE_MINUTE_MS
    entry_index = bisect.bisect_left(minute.timestamps, signal_close_ms)
    if entry_index >= len(minute):
        return "entry_unavailable", None
    stop_distance = float(variant.params["stop_atr"]) * f["atr"][index]
    if not math.isfinite(stop_distance) or stop_distance <= 0:
        return "stop_distance_invalid", None
    if minute.opens[entry_index] > market.closes[index] + 0.15 * stop_distance:
        return "entry_too_far_above_signal_close", None
    cost_r = NORMAL_COST_RATE * minute.opens[entry_index] / stop_distance
    if cost_r > MAX_COST_R:
        return "cost_gate", None
    trade = execute_trade(index, variant, market, minute, f, 0, NORMAL_COST_RATE)
    if trade is None:
        return "no_exitable_outcome", None
    if trade.entry_timestamp_ms < start_ms or trade.exit_timestamp_ms >= end_ms:
        return "test_boundary_purge", trade
    return "executed", trade


def replay_variant(variant, market, minute, features, start_ms, end_ms):
    counts = Counter()
    start = bisect.bisect_left(market.timestamps, start_ms)
    end = bisect.bisect_left(market.timestamps, end_ms)
    index = start
    while index < end:
        reason = signal_reason(index, variant, market, features)
        counts[f"signal_filter.{reason}"] += 1
        if reason != "signal_pass":
            index += 1
            continue
        counts["signal_candidates"] += 1
        execution, trade = execution_reason(index, variant, market, minute, features, start_ms, end_ms)
        counts[f"execution_filter.{execution}"] += 1
        if execution == "executed":
            counts["accepted_trades"] += 1
            next_index = bisect.bisect_right(market.timestamps, trade.exit_timestamp_ms)
            for suppressed_index in range(index + 1, min(next_index, end)):
                if signal_reason(suppressed_index, variant, market, features) == "signal_pass":
                    counts["execution_filter.one_open_signal_suppression"] += 1
            index = next_index
        else:
            index += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--v2-result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", 60_000)
    features = build_features(market)
    by_family = defaultdict(Counter)
    fold_reports = []
    variant_by_id = {item.identifier: item for item in variants()}
    v2 = json.loads(args.v2_result.read_text(encoding="utf-8"))
    for family, family_result in v2["families"].items():
        for fold in family_result["folds"]:
            selected_id = fold["selected_variant"]
            if selected_id is None:
                fold_reports.append({"family": family, "test_start_ms": fold["test_start_ms"], "selected_variant": None, "counts": {}})
                continue
            counts = replay_variant(variant_by_id[selected_id], market, minute, features, fold["test_start_ms"], fold["test_end_ms"])
            by_family[family].update(counts)
            fold_reports.append({"family": family, "test_start_ms": fold["test_start_ms"], "selected_variant": selected_id, "counts": dict(sorted(counts.items()))})
    payload = {
        "schema": "alphalens.v2-filter-rejection-audit.v1",
        "research_version": "V2 only",
        "protected_holdout_accessed": False,
        "scope": "selected walk-forward test path; first blocking reason per selected test-window candle",
        "family_totals": {family: dict(sorted(counter.items())) for family, counter in sorted(by_family.items())},
        "all_selected_totals": dict(sorted(sum(by_family.values(), Counter()).items())),
        "folds": fold_reports,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(payload["all_selected_totals"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
