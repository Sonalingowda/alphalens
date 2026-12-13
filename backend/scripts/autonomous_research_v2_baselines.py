"""Compute frozen, non-tuned baselines for the completed V2 development run."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import random
from pathlib import Path

from scripts.autonomous_research_v2 import (
    NORMAL_COST_RATE,
    Variant,
    build_features,
    execute_trade,
    load_archives,
    trade_metrics,
    windows,
)


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    market = load_archives(args.five_minute, "5m", 300_000)
    minute = load_archives(args.one_minute, "1m", 60_000)
    features = build_features(market)
    result = json.loads(args.result.read_text(encoding="utf-8"))

    buy_hold = []
    for train_start, test_start, test_end, year in windows():
        start = bisect.bisect_left(market.timestamps, test_start)
        end = bisect.bisect_left(market.timestamps, test_end)
        if start >= end:
            continue
        gross_return = market.closes[end - 1] / market.opens[start] - 1.0
        buy_hold.append(
            {
                "test_year": year,
                "test_start_ms": test_start,
                "test_end_ms": test_end,
                "gross_return": gross_return,
                "net_return_after_round_trip_cost": gross_return - NORMAL_COST_RATE,
            }
        )

    rng = random.Random(20261212)
    random_variant = Variant(
        "RANDOM_BASELINE",
        "random_baseline",
        {"stop_atr": 1.5, "target_r": 2.0},
    )
    random_baselines = {}
    for family, family_result in result["families"].items():
        requested = int(family_result["pooled_metrics"]["trades"])
        selected = []
        for _, test_start, test_end, _ in windows():
            fold = next(
                item
                for item in family_result["folds"]
                if item["test_start_ms"] == test_start
            )
            for _ in range(int(fold["normal"]["trades"])):
                candidates = list(range(
                    bisect.bisect_left(market.timestamps, test_start),
                    bisect.bisect_left(market.timestamps, test_end),
                ))
                rng.shuffle(candidates)
                for index in candidates[:2000]:
                    if any(
                        trade.signal_timestamp_ms <= market.timestamps[index] <= trade.exit_timestamp_ms
                        for trade in selected
                    ):
                        continue
                    trade = execute_trade(
                        index,
                        random_variant,
                        market,
                        minute,
                        features,
                        0,
                        NORMAL_COST_RATE,
                    )
                    if trade is not None and test_start <= trade.entry_timestamp_ms and trade.exit_timestamp_ms < test_end:
                        selected.append(trade)
                        break
        random_baselines[family] = {
            "requested_trade_count": requested,
            "actual_trade_count": len(selected),
            "metrics": trade_metrics(selected),
        }

    payload = {
        "schema": "alphalens.autonomous-research-v2.baselines.v1",
        "protected_holdout_accessed": False,
        "buy_and_hold": buy_hold,
        "random_long_same_exit_rules": random_baselines,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = json_safe(payload)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
