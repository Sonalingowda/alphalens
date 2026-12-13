"""Execute the frozen AlphaLens spot-long Protocol V2 research cycle.

The runner reads only the development archives, selects variants strictly from
preceding training windows, and never reads the November holdout.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import json
import math
import random
import subprocess
import zipfile
from array import array
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path


PROTOCOL_PATH = Path("SPOT_LONG_PROTOCOL_V2.md")
PROTOCOL_SHA256 = "51ea588f9d6fa8a447e013cd67461d801b913b599e951149d04f35854ce0c67b"
QUALITY_SHA256 = "e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab"
GAP_CROSSCHECK_SHA256 = "4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083"
PROTECTED_START_MS = 1793491200000  # 2026-11-01T00:00:00Z
FIVE_MINUTE_MS = 300_000
ONE_MINUTE_MS = 60_000
NORMAL_COST_RATE = 0.003
DOUBLED_SLIPPAGE_COST_RATE = 0.004
MAX_COST_R = 0.20
MAX_HOLD_BARS = 288
BOOTSTRAP_SEED = 20261211
BOOTSTRAP_SAMPLES = 5_000
BOOTSTRAP_ALPHA = 0.05 / 24


@dataclass(slots=True)
class Market:
    timestamps: array
    opens: array
    highs: array
    lows: array
    closes: array
    volumes: array

    def __len__(self) -> int:
        return len(self.timestamps)


@dataclass(frozen=True)
class Variant:
    identifier: str
    family: str
    params: dict[str, float | int]


@dataclass(frozen=True)
class Trade:
    family: str
    variant: str
    signal_timestamp_ms: int
    entry_timestamp_ms: int
    exit_timestamp_ms: int
    entry_price: float
    stop_price: float
    target_price: float
    exit_price: float
    stop_distance: float
    gross_r: float
    cost_r: float
    net_r: float
    outcome: str
    gap_flag: bool
    hold_bars: int


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_path(path: Path) -> str:
    """Hash a file or a directory of files deterministically."""
    if path.is_file():
        return sha256(path)
    digest = hashlib.sha256()
    for child in sorted(item for item in path.rglob("*") if item.is_file()):
        relative = child.relative_to(path).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        file_digest = sha256(child).encode("ascii")
        digest.update(file_digest)
    return digest.hexdigest()


def normalize_timestamp(raw: int) -> int:
    return raw // 1_000 if raw >= 100_000_000_000_000 else raw


def load_archives(directory: Path, prefix: str, expected_step_ms: int) -> Market:
    if "holdout" in directory.parts or "protected" in directory.parts:
        raise ValueError("protected holdout directory is forbidden")
    paths = sorted(directory.glob(f"BTCUSDT-{prefix}-202[1-6]-*.zip"))
    timestamps = array("q")
    opens = array("d")
    highs = array("d")
    lows = array("d")
    closes = array("d")
    volumes = array("d")
    for path in paths:
        with zipfile.ZipFile(path) as archive:
            members = [member for member in archive.namelist() if member.endswith(".csv")]
            if len(members) != 1:
                raise ValueError(f"unexpected archive members: {path}")
            with archive.open(members[0], "r") as raw:
                for fields in csv.reader(line.decode("utf-8") for line in raw):
                    if not fields or not fields[0].strip().isdigit():
                        continue
                    timestamp = normalize_timestamp(int(fields[0]))
                    if timestamp >= PROTECTED_START_MS:
                        raise ValueError("development loader encountered protected timestamp")
                    timestamps.append(timestamp)
                    opens.append(float(fields[1]))
                    highs.append(float(fields[2]))
                    lows.append(float(fields[3]))
                    closes.append(float(fields[4]))
                    volumes.append(float(fields[5]))
    if not timestamps:
        raise ValueError(f"no candles in {directory}")
    for index in range(1, len(timestamps)):
        if timestamps[index] - timestamps[index - 1] == 0:
            raise ValueError("duplicate candle timestamp")
        if timestamps[index] < timestamps[index - 1]:
            raise ValueError("non-chronological candles")
    return Market(timestamps, opens, highs, lows, closes, volumes)


def continuity(market: Market, step_ms: int) -> list[int]:
    streak = [1] * len(market)
    for index in range(1, len(market)):
        if market.timestamps[index] - market.timestamps[index - 1] == step_ms:
            streak[index] = streak[index - 1] + 1
    return streak


def ema(values: array, period: int, streak: list[int]) -> list[float]:
    result = [math.nan] * len(values)
    alpha = 2.0 / (period + 1.0)
    for index, value in enumerate(values):
        if streak[index] == 1:
            result[index] = value
        elif math.isfinite(result[index - 1]):
            result[index] = alpha * value + (1 - alpha) * result[index - 1]
    return result


def atr(market: Market, period: int, streak: list[int]) -> list[float]:
    result = [math.nan] * len(market)
    true_range = [math.nan] * len(market)
    for index in range(1, len(market)):
        previous_close = market.closes[index - 1]
        true_range[index] = max(
            market.highs[index] - market.lows[index],
            abs(market.highs[index] - previous_close),
            abs(market.lows[index] - previous_close),
        )
        if streak[index] >= period + 1:
            if streak[index] == period + 1:
                result[index] = sum(true_range[index - period + 1 : index + 1]) / period
            elif math.isfinite(result[index - 1]):
                result[index] = ((period - 1) * result[index - 1] + true_range[index]) / period
    return result


def rolling_max(values: array, window: int, streak: list[int]) -> list[float]:
    result = [math.nan] * len(values)
    queue: deque[int] = deque()
    for index, value in enumerate(values):
        if streak[index] <= 1:
            queue.clear()
        while queue and queue[0] <= index - window:
            queue.popleft()
        while queue and values[queue[-1]] <= value:
            queue.pop()
        queue.append(index)
        if streak[index] > window:
            result[index] = values[queue[0]]
    return result


def rolling_min(values: array, window: int, streak: list[int]) -> list[float]:
    result = [math.nan] * len(values)
    queue: deque[int] = deque()
    for index, value in enumerate(values):
        if streak[index] <= 1:
            queue.clear()
        while queue and queue[0] <= index - window:
            queue.popleft()
        while queue and values[queue[-1]] >= value:
            queue.pop()
        queue.append(index)
        if streak[index] > window:
            result[index] = values[queue[0]]
    return result


def rolling_mean(values: array, window: int, streak: list[int]) -> list[float]:
    result = [math.nan] * len(values)
    running = 0.0
    for index, value in enumerate(values):
        if streak[index] <= 1:
            running = 0.0
        running += value
        if streak[index] > window:
            running -= values[index - window]
            result[index] = running / window
    return result


def build_higher(market: Market, interval_ms: int, streak_5m: list[int]) -> tuple[Market, list[int], dict[int, int]]:
    timestamps = array("q")
    opens = array("d")
    highs = array("d")
    lows = array("d")
    closes = array("d")
    volumes = array("d")
    expected_count = interval_ms // FIVE_MINUTE_MS
    index = 0
    while index < len(market):
        bucket = (market.timestamps[index] // interval_ms) * interval_ms
        start = index
        while index < len(market) and (market.timestamps[index] // interval_ms) * interval_ms == bucket:
            index += 1
        group = range(start, index)
        valid = len(group) == expected_count and all(
            market.timestamps[start + offset] == bucket + offset * FIVE_MINUTE_MS
            for offset in range(expected_count)
        )
        if not valid:
            continue
        timestamps.append(bucket)
        opens.append(market.opens[start])
        highs.append(max(market.highs[item] for item in group))
        lows.append(min(market.lows[item] for item in group))
        closes.append(market.closes[index - 1])
        volumes.append(sum(market.volumes[item] for item in group))
    higher = Market(timestamps, opens, highs, lows, closes, volumes)
    higher_streak = continuity(higher, interval_ms)
    mapping = {timestamp: position for position, timestamp in enumerate(timestamps)}
    return higher, higher_streak, mapping


def build_features(market: Market) -> dict[str, object]:
    streak = continuity(market, FIVE_MINUTE_MS)
    features = {
        "streak": streak,
        "atr": atr(market, 14, streak),
        "ema20": ema(market.closes, 20, streak),
        "ema50": ema(market.closes, 50, streak),
        "range12": rolling_max(market.highs, 12, streak),
        "range24": rolling_max(market.highs, 24, streak),
        "low288": rolling_min(market.lows, 288, streak),
        "low576": rolling_min(market.lows, 576, streak),
        "volume20": rolling_mean(market.volumes, 20, streak),
    }
    hourly, hourly_streak, hourly_map = build_higher(market, 3_600_000, streak)
    four_hour, four_hour_streak, four_hour_map = build_higher(market, 14_400_000, streak)
    features.update(
        {
            "hourly": hourly,
            "hourly_streak": hourly_streak,
            "hourly_map": hourly_map,
            "hourly_ema20": ema(hourly.closes, 20, hourly_streak),
            "hourly_ema24": ema(hourly.closes, 24, hourly_streak),
            "hourly_ema50": ema(hourly.closes, 50, hourly_streak),
            "hourly_ema72": ema(hourly.closes, 72, hourly_streak),
            "four_hour": four_hour,
            "four_hour_streak": four_hour_streak,
            "four_hour_map": four_hour_map,
            "four_hour_ema12": ema(four_hour.closes, 12, four_hour_streak),
            "four_hour_ema26": ema(four_hour.closes, 26, four_hour_streak),
        }
    )
    return features


def variants() -> list[Variant]:
    result: list[Variant] = []
    for fast, slow in ((20, 50), (24, 72)):
        for pullback_ema in (20, 50):
            for pullback_bars in (3, 6):
                result.append(Variant(f"TP{len(result)+1:02d}", "trend_pullback", {"trend_fast": fast, "trend_slow": slow, "pullback_ema": pullback_ema, "pullback_bars": pullback_bars, "stop_atr": 1.5, "target_r": 2.0}))
    for range_bars in (12, 24):
        for volume_factor in (1.2, 1.5):
            for stop_atr in (1.5, 2.0):
                result.append(Variant(f"VB{len(result)-7:02d}", "volatility_breakout", {"range_bars": range_bars, "volume_factor": volume_factor, "stop_atr": stop_atr, "target_r": 2.0}))
    for lookback in (288, 576):
        for recovery in (0.0, 0.25):
            for stop_atr in (1.5, 2.0):
                result.append(Variant(f"SR{len(result)-15:02d}", "sweep_reversal", {"lookback": lookback, "recovery_atr": recovery, "stop_atr": stop_atr, "target_r": 2.0}))
    if len(result) != 24:
        raise AssertionError("variant budget mismatch")
    return result


def previous_higher_index(timestamp: int, interval_ms: int, mapping: dict[int, int]) -> int | None:
    bucket = (timestamp // interval_ms) * interval_ms - interval_ms
    return mapping.get(bucket)


def signal_at(index: int, family: str, variant: Variant, market: Market, f: dict[str, object]) -> bool:
    streak = f["streak"]
    atr_values = f["atr"]
    if not math.isfinite(atr_values[index]):
        return False
    params = variant.params
    if family == "trend_pullback":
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
        if not (math.isfinite(fast) and math.isfinite(slow) and fast > slow):
            return False
        start = index - lookback + 1
        return any(market.lows[item] <= ema_values[item] for item in range(start, index + 1)) and market.closes[index] > ema_values[index] and market.closes[index] > market.highs[index - 1]
    if family == "volatility_breakout":
        range_bars = int(params["range_bars"])
        if streak[index] <= max(range_bars, 20):
            return False
        prior_high = max(market.highs[index - range_bars : index])
        volume_average = sum(market.volumes[index - 20 : index]) / 20.0
        hidx = previous_higher_index(market.timestamps[index], 14_400_000, f["four_hour_map"])
        if hidx is None:
            return False
        fast = f["four_hour_ema12"][hidx]
        slow = f["four_hour_ema26"][hidx]
        return math.isfinite(fast) and math.isfinite(slow) and fast >= slow and market.closes[index] > prior_high and market.volumes[index] > float(params["volume_factor"]) * volume_average
    if family == "sweep_reversal":
        lookback = int(params["lookback"])
        if streak[index] <= lookback:
            return False
        prior_low = min(market.lows[index - lookback : index])
        return market.lows[index] < prior_low and market.closes[index] > prior_low + float(params["recovery_atr"]) * atr_values[index]
    raise ValueError(f"unknown family: {family}")


def execute_trade(signal_index: int, variant: Variant, market: Market, minute: Market, f: dict[str, object], delay_ms: int, cost_rate: float) -> Trade | None:
    signal_close_ms = market.timestamps[signal_index] + FIVE_MINUTE_MS
    requested_entry_ms = signal_close_ms + delay_ms
    entry_index = bisect.bisect_left(minute.timestamps, requested_entry_ms)
    if entry_index >= len(minute):
        return None
    entry_price = minute.opens[entry_index]
    stop_distance = float(variant.params["stop_atr"]) * f["atr"][signal_index]
    if not math.isfinite(stop_distance) or stop_distance <= 0:
        return None
    if entry_price > market.closes[signal_index] + 0.15 * stop_distance:
        return None
    cost_r = cost_rate * entry_price / stop_distance
    if cost_r > MAX_COST_R:
        return None
    stop_price = entry_price - stop_distance
    target_price = entry_price + float(variant.params["target_r"]) * stop_distance
    expiry_ms = requested_entry_ms + 24 * 60 * 60 * 1000
    last_index = bisect.bisect_right(minute.timestamps, expiry_ms) - 1
    previous_timestamp = None
    gap_flag = False
    for index in range(entry_index, min(last_index + 1, len(minute))):
        timestamp = minute.timestamps[index]
        if previous_timestamp is not None and timestamp - previous_timestamp > ONE_MINUTE_MS:
            exit_price = min(stop_price, minute.opens[index])
            gross_r = (exit_price - entry_price) / stop_distance
            return Trade(variant.family, variant.identifier, market.timestamps[signal_index], requested_entry_ms, timestamp, entry_price, stop_price, target_price, exit_price, stop_distance, gross_r, cost_r, gross_r - cost_r, "GAP_STOP", True, index - entry_index + 1)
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
        return Trade(variant.family, variant.identifier, market.timestamps[signal_index], requested_entry_ms, timestamp, entry_price, stop_price, target_price, exit_price, stop_distance, gross_r, cost_r, gross_r - cost_r, outcome, gap_flag, index - entry_index + 1)
    return None


def simulate(variant: Variant, market: Market, minute: Market, f: dict[str, object], start_ms: int, end_ms: int, delay_ms: int = 0, cost_rate: float = NORMAL_COST_RATE) -> list[Trade]:
    start_index = bisect.bisect_left(market.timestamps, start_ms)
    end_index = bisect.bisect_left(market.timestamps, end_ms)
    trades: list[Trade] = []
    index = start_index
    while index < end_index:
        if signal_at(index, variant.family, variant, market, f):
            trade = execute_trade(index, variant, market, minute, f, delay_ms, cost_rate)
            if trade is not None and trade.entry_timestamp_ms >= start_ms and trade.exit_timestamp_ms < end_ms:
                trades.append(trade)
                index = bisect.bisect_right(market.timestamps, trade.exit_timestamp_ms)
                continue
        index += 1
    return trades


def trade_metrics(trades: list[Trade]) -> dict[str, object]:
    values = [trade.net_r for trade in trades]
    positive = [value for value in values if value > 0]
    negative = [value for value in values if value < 0]
    equity = peak = drawdown = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return {
        "trades": len(trades),
        "net_expectancy_r": sum(values) / len(values) if values else math.nan,
        "net_total_r": sum(values),
        "profit_factor": sum(positive) / abs(sum(negative)) if negative else math.inf,
        "max_drawdown_r": drawdown,
        "positive_trades": sum(value > 0 for value in values),
        "after_tax_total_r": sum(value - (0.312 * max(value, 0.0)) for value in values),
        "gap_flagged_trades": sum(trade.gap_flag for trade in trades),
        "outcomes": {outcome: sum(trade.outcome == outcome for trade in trades) for outcome in ("TARGET_HIT", "STOP_HIT", "AMBIGUOUS_STOP_FIRST", "TIMEOUT", "GAP_STOP")},
    }


def weekly_block_lower_bound(trades: list[Trade]) -> float:
    if not trades:
        return math.nan
    blocks: dict[tuple[int, int], list[float]] = defaultdict(list)
    for trade in trades:
        date = datetime.fromtimestamp(trade.entry_timestamp_ms / 1000, timezone.utc).date()
        iso = date.isocalendar()
        blocks[(iso.year, iso.week)].append(trade.net_r)
    block_values = list(blocks.values())
    rng = random.Random(BOOTSTRAP_SEED)
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [block_values[rng.randrange(len(block_values))] for _ in block_values]
        means.append(sum(sum(block) for block in sample) / sum(len(block) for block in sample))
    means.sort()
    return means[max(0, int(BOOTSTRAP_ALPHA * len(means)) - 1)]


def year_metrics(trades: list[Trade]) -> dict[str, float]:
    groups: dict[str, list[Trade]] = defaultdict(list)
    for trade in trades:
        year = datetime.fromtimestamp(trade.entry_timestamp_ms / 1000, timezone.utc).strftime("%Y")
        groups[year].append(trade)
    return {year: trade_metrics(items)["net_expectancy_r"] for year, items in sorted(groups.items())}


def select_variant(variants_for_family: list[Variant], market: Market, minute: Market, f: dict[str, object], start_ms: int, end_ms: int) -> tuple[Variant | None, dict[str, dict[str, object]]]:
    diagnostics = {}
    eligible = []
    for variant in variants_for_family:
        trades = simulate(variant, market, minute, f, start_ms, end_ms)
        metrics = trade_metrics(trades)
        diagnostics[variant.identifier] = metrics
        if metrics["trades"] >= 30:
            eligible.append((metrics["net_expectancy_r"], -metrics["max_drawdown_r"], variant.identifier, variant))
    if not eligible:
        return None, diagnostics
    eligible.sort(reverse=True)
    return eligible[0][3], diagnostics


def windows() -> list[tuple[int, int, int, int]]:
    result = []
    for year in range(2023, 2027):
        for month in (1, 7):
            test_start = datetime(year, month, 1, tzinfo=timezone.utc)
            if month == 1:
                test_end = datetime(year, 7, 1, tzinfo=timezone.utc)
            else:
                test_end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
            if test_end.year > 2026 or (test_end.year == 2026 and test_end.month > 7):
                continue
            train_start = datetime(test_start.year - 2, test_start.month, 1, tzinfo=timezone.utc)
            result.append((int(train_start.timestamp() * 1000), int(test_start.timestamp() * 1000), int(test_end.timestamp() * 1000), year))
    return result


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
        raise SystemExit("protocol hash mismatch: protocol is frozen")
    if sha256(args.quality_report) != QUALITY_SHA256 or sha256(args.gap_report) != GAP_CROSSCHECK_SHA256:
        raise SystemExit("data evidence hash mismatch")
    quality = json.loads(args.quality_report.read_text(encoding="utf-8"))
    gap_report = json.loads(args.gap_report.read_text(encoding="utf-8"))
    if not gap_report["all_gaps_confirmed_absent_from_rest"]:
        raise SystemExit("not all source gaps were confirmed absent from REST")
    if sum(item["missing_candle_count"] for archive in quality["summaries"]["spot_1m"]["archives"] for item in archive["gaps"]) / quality["summaries"]["spot_1m"]["rows"] > 0.005:
        raise SystemExit("1-minute gap rate exceeds Amendment 1 threshold")
    market = load_archives(args.five_minute, "5m", FIVE_MINUTE_MS)
    minute = load_archives(args.one_minute, "1m", ONE_MINUTE_MS)
    features = build_features(market)
    all_variants = variants()
    results = {family: {"variant_diagnostics": {}, "folds": [], "trades": []} for family in ("trend_pullback", "volatility_breakout", "sweep_reversal")}
    for train_start, test_start, test_end, year in windows():
        for family in results:
            family_variants = [item for item in all_variants if item.family == family]
            selected, diagnostics = select_variant(family_variants, market, minute, features, train_start, test_start)
            results[family]["variant_diagnostics"][str(year)] = diagnostics
            fold = {"train_start_ms": train_start, "test_start_ms": test_start, "test_end_ms": test_end, "selected_variant": selected.identifier if selected else None}
            if selected:
                normal = simulate(selected, market, minute, features, test_start, test_end)
                doubled = simulate(selected, market, minute, features, test_start, test_end, cost_rate=DOUBLED_SLIPPAGE_COST_RATE)
                delayed = simulate(selected, market, minute, features, test_start, test_end, delay_ms=5 * 60 * 1000)
                fold.update({"normal": trade_metrics(normal), "doubled_slippage": trade_metrics(doubled), "delay_5m": trade_metrics(delayed)})
                results[family]["trades"].extend(asdict(item) for item in normal)
            else:
                fold.update({"normal": trade_metrics([]), "doubled_slippage": trade_metrics([]), "delay_5m": trade_metrics([])})
            results[family]["folds"].append(fold)
    for family, result in results.items():
        trades = [Trade(**item) for item in result["trades"]]
        normal = trade_metrics(trades)
        doubled = []
        delayed = []
        for fold in result["folds"]:
            if fold["selected_variant"]:
                variant = next(item for item in all_variants if item.identifier == fold["selected_variant"])
                doubled.extend(simulate(variant, market, minute, features, fold["test_start_ms"], fold["test_end_ms"], cost_rate=DOUBLED_SLIPPAGE_COST_RATE))
                delayed.extend(simulate(variant, market, minute, features, fold["test_start_ms"], fold["test_end_ms"], delay_ms=5 * 60 * 1000))
        normal["bootstrap_lower_bound_r"] = weekly_block_lower_bound(trades)
        normal["year_expectancy_r"] = year_metrics(trades)
        normal["positive_year_fraction"] = sum(value > 0 for value in normal["year_expectancy_r"].values()) / len(normal["year_expectancy_r"]) if normal["year_expectancy_r"] else 0.0
        normal["doubled_slippage"] = trade_metrics(doubled)
        normal["delay_5m"] = trade_metrics(delayed)
        normal["passes"] = {
            "trades_at_least_200": normal["trades"] >= 200,
            "net_expectancy_at_least_0_10R": normal["net_expectancy_r"] >= 0.10,
            "bootstrap_lower_bound_above_zero": normal["bootstrap_lower_bound_r"] > 0,
            "profit_factor_at_least_1_50": normal["profit_factor"] >= 1.50,
            "drawdown_at_most_20R": normal["max_drawdown_r"] <= 20,
            "positive_expectancy_in_two_thirds_years": normal["positive_year_fraction"] >= (2 / 3),
            "after_tax_positive": normal["after_tax_total_r"] > 0,
            "doubled_slippage_positive": normal["doubled_slippage"]["net_total_r"] > 0,
            "delay_5m_positive": normal["delay_5m"]["net_total_r"] > 0,
        }
        result["pooled_metrics"] = normal
        result["family_passed"] = all(normal["passes"].values())
    payload = {
        "schema": "alphalens.autonomous-research-v2.result.v1",
        "protocol_sha256": PROTOCOL_SHA256,
        "development_only": True,
        "protected_holdout_accessed": False,
        "scope": {"symbol": "BTCUSDT", "venue": "Binance spot", "signal_timeframe": "5m", "direction": "long-only"},
        "git": {"commit": subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=repo_root, text=True).strip(), "tree": subprocess.check_output(("git", "rev-parse", "HEAD^{tree}"), cwd=repo_root, text=True).strip()},
        "data": {"five_minute_sha256": sha256_path(args.five_minute), "one_minute_sha256": sha256_path(args.one_minute), "quality_report_sha256": sha256(args.quality_report), "gap_report_sha256": sha256(args.gap_report)},
        "variants": [asdict(item) for item in all_variants],
        "windows": [
            {"train_start_ms": train_start, "test_start_ms": test_start, "test_end_ms": test_end, "label_year": year}
            for train_start, test_start, test_end, year in windows()
        ],
        "families": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({family: {"passed": value["family_passed"], "metrics": value["pooled_metrics"]} for family, value in results.items()}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
