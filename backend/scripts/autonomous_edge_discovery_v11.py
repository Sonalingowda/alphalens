"""Run the bounded V11 edge-discovery protocol on real development archives.

This script is deliberately not a model trainer and never writes an approved
artifact.  It evaluates fixed, causal setup families on January 2021 through
October 2026 only.  The November holdout guard lives in the shared archive
loader and is repeated here so a path mistake fails closed.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from scripts import autonomous_research_v5 as v5
from scripts.autonomous_research_v2 import (
    FIVE_MINUTE_MS,
    Market,
    build_features as build_baseline_features,
    load_archives,
    rolling_max,
    rolling_mean,
    rolling_min,
    sha256,
    sha256_path,
    trade_metrics,
)


PROTOCOL_PATH = Path("SPOT_LONG_PROTOCOL_V11.md")
PROTOCOL_SHA256 = "3130b240d3bb541bb9edc42e99a83748f7b9d0305cb0e79527e63b262b74e6ad"
PROTECTED_START_MS = 1793491200000
DISCOVERY_END_MS = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
VALIDATION_END_MS = int(datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp() * 1000)
STOP_ATR = 1.5
TARGET_R = 2.0
HORIZON_BARS = 48


def _timestamp(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def _finite(values: np.ndarray) -> np.ndarray:
    return np.isfinite(values)


def _array(values: object) -> np.ndarray:
    return np.asarray(values, dtype=float)


def _atr_ratio(atr: np.ndarray, streak: list[int], window: int = 288) -> np.ndarray:
    result = np.full(len(atr), np.nan)
    for index in range(len(atr)):
        if streak[index] <= window or not math.isfinite(atr[index]):
            continue
        sample = atr[index - window + 1 : index + 1]
        if np.isfinite(sample).all() and float(sample.mean()) > 0:
            result[index] = atr[index] / float(sample.mean())
    return result


def _previous_breakout_retest(market: Market, atr: np.ndarray, streak: list[int]) -> np.ndarray:
    """Return only retests of a prior, already completed 12-bar breakout."""
    result = np.zeros(len(market), dtype=bool)
    prior_high = np.asarray(rolling_max(market.highs, 12, streak), dtype=float)
    breakout = np.zeros(len(market), dtype=bool)
    for index in range(len(market)):
        if not math.isfinite(prior_high[index]) or index == 0:
            continue
        previous_level = prior_high[index - 1]
        breakout[index] = (
            math.isfinite(previous_level)
            and market.closes[index] > previous_level
            and market.closes[index - 1] <= previous_level
        )
    for index in range(len(market)):
        if not math.isfinite(atr[index]) or streak[index] < 8:
            continue
        for breakout_index in range(max(0, index - 6), index):
            if not breakout[breakout_index]:
                continue
            level = prior_high[breakout_index]
            tolerance = max(0.15 * atr[index], 0.0005 * market.closes[index])
            if market.lows[index] <= level + tolerance and market.closes[index] > level:
                result[index] = True
                break
    return result


def build_edge_features(market: Market) -> dict[str, np.ndarray | list[int] | object]:
    baseline = build_baseline_features(market)
    streak = baseline["streak"]
    close = _array(market.closes)
    open_price = _array(market.opens)
    high = _array(market.highs)
    low = _array(market.lows)
    volume = _array(market.volumes)
    atr = _array(baseline["atr"])
    candle_range = high - low
    safe_range = np.where(candle_range > 0, candle_range, np.nan)
    body = close - open_price
    prior_high_48 = _array(rolling_max(market.highs, 48, streak))
    prior_low_48 = _array(rolling_min(market.lows, 48, streak))
    prior_high_12 = _array(rolling_max(market.highs, 12, streak))
    prior_low_12 = _array(rolling_min(market.lows, 12, streak))
    atr_ratio = _atr_ratio(atr, streak)
    hourly = baseline["hourly"]
    four_hour = baseline["four_hour"]
    hourly_map = baseline["hourly_map"]
    four_hour_map = baseline["four_hour_map"]

    htf_trend = np.zeros(len(market), dtype=bool)
    htf_fast = np.full(len(market), np.nan)
    htf_slow = np.full(len(market), np.nan)
    four_fast = np.full(len(market), np.nan)
    four_slow = np.full(len(market), np.nan)
    for index, timestamp in enumerate(market.timestamps):
        hidx = baseline_higher_index(timestamp, 3_600_000, hourly_map)
        fidx = baseline_higher_index(timestamp, 14_400_000, four_hour_map)
        if hidx is None or fidx is None:
            continue
        htf_fast[index] = baseline["hourly_ema20"][hidx]
        htf_slow[index] = baseline["hourly_ema50"][hidx]
        four_fast[index] = baseline["four_hour_ema12"][fidx]
        four_slow[index] = baseline["four_hour_ema26"][fidx]
        htf_trend[index] = (
            math.isfinite(htf_fast[index])
            and math.isfinite(htf_slow[index])
            and math.isfinite(four_fast[index])
            and math.isfinite(four_slow[index])
            and htf_fast[index] > htf_slow[index]
            and four_fast[index] > four_slow[index]
        )

    higher_high = np.zeros(len(market), dtype=bool)
    higher_low = np.zeros(len(market), dtype=bool)
    for index in range(6, len(market)):
        if market.timestamps[index] - market.timestamps[index - 6] != 6 * FIVE_MINUTE_MS:
            continue
        higher_high[index] = high[index] > high[index - 3] and high[index - 3] > high[index - 6]
        higher_low[index] = low[index] > low[index - 3] and low[index - 3] > low[index - 6]

    body_fraction = body / open_price
    range_fraction = candle_range / open_price
    close_location = (close - low) / safe_range
    upper_wick_fraction = (high - np.maximum(open_price, close)) / open_price
    lower_wick_fraction = (np.minimum(open_price, close) - low) / open_price
    volume_mean = _array(rolling_mean(market.volumes, 20, streak))
    relative_volume = volume / volume_mean
    distance_from_resistance = (prior_high_48 - close) / atr
    distance_from_support = (close - prior_low_48) / atr
    breakout_retest = _previous_breakout_retest(market, atr, streak)
    failed_downside_breakout = (
        _finite(prior_low_48)
        & _finite(atr)
        & (low < prior_low_48)
        & (close > prior_low_48)
        & (close_location > 0.60)
    )
    trend_alignment = (
        _finite(_array(baseline["ema20"]))
        & _finite(_array(baseline["ema50"]))
        & (close > _array(baseline["ema20"]))
        & (_array(baseline["ema20"]) > _array(baseline["ema50"]))
        & htf_trend
        & higher_high
        & higher_low
    )
    return {
        **baseline,
        "body_fraction": body_fraction,
        "range_fraction": range_fraction,
        "close_location": close_location,
        "upper_wick_fraction": upper_wick_fraction,
        "lower_wick_fraction": lower_wick_fraction,
        "atr_ratio": atr_ratio,
        "htf_trend": htf_trend,
        "higher_high": higher_high,
        "higher_low": higher_low,
        "relative_volume": relative_volume,
        "distance_from_resistance": distance_from_resistance,
        "distance_from_support": distance_from_support,
        "breakout_retest": breakout_retest,
        "failed_downside_breakout": failed_downside_breakout,
        "trend_alignment": trend_alignment,
        "prior_high_12": prior_high_12,
        "prior_low_12": prior_low_12,
    }


def baseline_higher_index(timestamp: int, interval_ms: int, mapping: dict[int, int]) -> int | None:
    bucket = (timestamp // interval_ms) * interval_ms - interval_ms
    return mapping.get(bucket)


def setup_masks(market: Market, f: dict[str, object]) -> dict[str, np.ndarray]:
    close = _array(market.closes)
    atr = _array(f["atr"])
    ema20 = _array(f["ema20"])
    ema50 = _array(f["ema50"])
    body = _array(f["body_fraction"])
    close_location = _array(f["close_location"])
    atr_ratio = _array(f["atr_ratio"])
    volume = _array(f["relative_volume"])
    support = _array(f["distance_from_support"])
    resistance = _array(f["distance_from_resistance"])
    valid = np.isfinite(close) & np.isfinite(atr) & (atr > 0)
    base = valid & (close > ema20) & (ema20 > ema50) & (body > 0)
    anatomy = base & (close_location >= 0.65) & (body >= 0.00025) & (body / np.maximum(_array(f["range_fraction"]), 1e-12) >= 0.45)
    volatility = anatomy & np.isfinite(atr_ratio) & (atr_ratio >= 1.0) & (atr_ratio <= 2.5)
    trend = volatility & _array(f["trend_alignment"]).astype(bool)
    support_resistance = trend & np.isfinite(support) & np.isfinite(resistance) & (support >= 0.75) & (resistance >= 0.50)
    breakout_retest = valid & _array(f["breakout_retest"]).astype(bool) & (volume >= 1.0) & (resistance >= 0.25)
    failed_reversal = valid & _array(f["failed_downside_breakout"]).astype(bool) & (body > 0)
    volume_confirmed = support_resistance & np.isfinite(volume) & (volume >= 1.20)
    return {
        "baseline": base,
        "candle_anatomy": anatomy,
        "volatility_regime": volatility,
        "trend_structure": trend,
        "support_resistance": support_resistance,
        "breakout_retest": breakout_retest,
        "volume_confirmation": volume_confirmed,
        "failed_breakout_reversal": failed_reversal,
    }


def evaluate(mask: np.ndarray, market: Market, minute: Market, features: dict[str, object], start_ms: int, end_ms: int) -> dict[str, object]:
    scores = np.full(len(market), np.nan)
    scores[mask] = 1.0
    normal = v5.simulate_scores(scores, 0.5, STOP_ATR, TARGET_R, HORIZON_BARS, market, minute, features, start_ms, end_ms)
    doubled = v5.simulate_scores(scores, 0.5, STOP_ATR, TARGET_R, HORIZON_BARS, market, minute, features, start_ms, end_ms, cost_rate=v5.DOUBLED_COST)
    delayed = v5.simulate_scores(scores, 0.5, STOP_ATR, TARGET_R, HORIZON_BARS, market, minute, features, start_ms, end_ms, delay_ms=5 * 60 * 1000)
    metrics = trade_metrics(normal)
    metrics["doubled_slippage"] = trade_metrics(doubled)
    metrics["delay_5m"] = trade_metrics(delayed)
    return metrics


def _json_safe(value: object) -> object:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    if sha256(root / PROTOCOL_PATH) != PROTOCOL_SHA256:
        raise SystemExit("V11 protocol hash mismatch")
    if "protected" in args.five_minute.parts or "holdout" in args.five_minute.parts or "protected" in args.one_minute.parts or "holdout" in args.one_minute.parts:
        raise SystemExit("protected holdout paths are forbidden")
    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", 60_000)
    if max(market.timestamps) >= PROTECTED_START_MS or max(minute.timestamps) >= PROTECTED_START_MS:
        raise SystemExit("development loader reached the sealed November boundary")
    features = build_edge_features(market)
    masks = setup_masks(market, features)
    start_ms = market.timestamps[0]
    discovery = {name: evaluate(mask, market, minute, features, start_ms, DISCOVERY_END_MS) for name, mask in masks.items()}
    validation = {name: evaluate(mask, market, minute, features, DISCOVERY_END_MS, VALIDATION_END_MS) for name, mask in masks.items()}
    raw_names = {path.name.lower() for path in args.one_minute.parent.iterdir() if path.is_file()}
    order_flow_available = any(token in name for name in raw_names for token in ("trade", "book", "depth", "aggtrade"))
    payload = {
        "schema": "alphalens.autonomous-edge-discovery-v11.result.v1",
        "protocol_sha256": PROTOCOL_SHA256,
        "development_only": True,
        "protected_holdout_accessed": False,
        "scope": {"symbol": "BTCUSDT", "venue": "Binance spot", "signal_timeframe": "5m", "direction": "long-only"},
        "execution": {"stop_atr": STOP_ATR, "target_r": TARGET_R, "horizon_bars": HORIZON_BARS, "one_open_signal": True, "normal_cost_rate": v5.NORMAL_COST, "doubled_cost_rate": v5.DOUBLED_COST, "delay_ms": 300000},
        "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "start_ms": start_ms, "end_ms_exclusive": max(market.timestamps) + FIVE_MINUTE_MS},
        "availability": {"ohlcv_5m": True, "ohlcv_1m": True, "historical_spread": False, "historical_trades": order_flow_available, "historical_order_book": order_flow_available, "order_flow_used_in_results": False, "unavailable_reason": "No timestamp-aligned trade, spread, or order-book archive was supplied."},
        "feature_groups": list(masks),
        "ablation_discovery": discovery,
        "validation": validation,
        "approval_status": "NOT_APPROVED",
        "approval_blockers": ["No order-flow history; not used", "V11 is development-only and has not opened November", "All existing approval gates remain mandatory"],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(_json_safe(payload), indent=2, sort_keys=True) + "\n")
    print(json.dumps(_json_safe({"approval_status": payload["approval_status"], "validation": validation}), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
