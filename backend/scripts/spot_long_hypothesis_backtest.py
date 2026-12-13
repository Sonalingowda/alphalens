"""Run the pre-registered BTCUSDT spot-long development backtest.

This runner is deliberately independent of the protected holdout. It reads
only the directory supplied with --data-dir and refuses non-development
monthly archives. It is a development hypothesis test, not production
inference or an order executor.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import subprocess
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


PROTOCOL = Path("research/spot_long/SPOT_LONG_HYPOTHESIS_PROTOCOL_V1.md")
EXPECTED_MONTHS = {f"2026-{month:02d}" for month in range(1, 11)}
PERIOD = 14
ENTRY_GAP_FRACTION = 0.25
MIN_STOP_FRACTION = 0.005
TARGET_R = 2.0
COST_RATE = 0.003
MAX_HOLD_BARS = 12
BOOTSTRAP_SEED = 20261211
BOOTSTRAP_SAMPLES = 5_000


@dataclass(frozen=True)
class Candle:
    timestamp_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class Trade:
    signal_timestamp: str
    entry_timestamp: str
    exit_timestamp: str
    entry_price: float
    stop_price: float
    target_price: float
    exit_price: float
    stop_distance: float
    gross_r: float
    cost_r: float
    net_r: float
    outcome: str
    hold_bars: int


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def iso(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def load_archive(path: Path) -> list[Candle]:
    rows: list[Candle] = []
    with zipfile.ZipFile(path) as archive:
        csv_members = [name for name in archive.namelist() if name.endswith(".csv")]
        if len(csv_members) != 1:
            raise ValueError(f"expected one CSV member in {path}")
        with archive.open(csv_members[0], "r") as raw:
            reader = csv.reader(line.decode("utf-8") for line in raw)
            for fields in reader:
                if not fields or not fields[0].strip().isdigit():
                    continue
                if len(fields) < 6:
                    raise ValueError(f"invalid kline width in {path}")
                raw_timestamp = int(fields[0])
                # Binance archives may use microseconds for newer files and
                # milliseconds for older files. Store milliseconds internally.
                timestamp_ms = (
                    raw_timestamp // 1_000
                    if raw_timestamp >= 100_000_000_000_000
                    else raw_timestamp
                )
                rows.append(
                    Candle(
                        timestamp_ms=timestamp_ms,
                        open=float(fields[1]),
                        high=float(fields[2]),
                        low=float(fields[3]),
                        close=float(fields[4]),
                        volume=float(fields[5]),
                    )
                )
    return rows


def load_development_data(data_dir: Path) -> tuple[list[Candle], list[dict[str, object]]]:
    archives = sorted(data_dir.glob("BTCUSDT-5m-2026-*.zip"))
    actual_months = {path.stem.rsplit("-", 1)[-1] for path in archives}
    expected_suffixes = {month.split("-", 1)[1] for month in EXPECTED_MONTHS}
    if actual_months != expected_suffixes:
        raise ValueError(
            f"development directory must contain exactly Jan-Oct 2026 archives; got {sorted(actual_months)}"
        )

    all_rows: list[Candle] = []
    manifest: list[dict[str, object]] = []
    for archive in archives:
        rows = load_archive(archive)
        manifest.append(
            {
                "file": archive.name,
                "sha256": sha256_file(archive),
                "rows": len(rows),
                "bytes": archive.stat().st_size,
            }
        )
        all_rows.extend(rows)

    all_rows.sort(key=lambda row: row.timestamp_ms)
    if not all_rows:
        raise ValueError("development dataset is empty")
    expected_step = 5 * 60 * 1000
    timestamps = [row.timestamp_ms for row in all_rows]
    if len(set(timestamps)) != len(timestamps):
        raise ValueError("duplicate development candle timestamps")
    gaps = [
        index
        for index in range(1, len(timestamps))
        if timestamps[index] - timestamps[index - 1] != expected_step
    ]
    if gaps:
        raise ValueError(f"development candle continuity gaps: {len(gaps)}")
    for row in all_rows:
        if min(row.open, row.high, row.low, row.close) <= 0 or row.volume < 0:
            raise ValueError("non-positive OHLC or negative volume")
        if not row.low <= row.open <= row.high or not row.low <= row.close <= row.high:
            raise ValueError("invalid OHLC relationship")
    return all_rows, manifest


def ema(values: list[float], period: int) -> list[float]:
    result = [math.nan] * len(values)
    if not values:
        return result
    alpha = 2.0 / (period + 1.0)
    result[0] = values[0]
    for index in range(1, len(values)):
        result[index] = alpha * values[index] + (1 - alpha) * result[index - 1]
    return result


def rsi(values: list[float], period: int) -> list[float]:
    result = [math.nan] * len(values)
    if len(values) <= period:
        return result
    gains = [max(values[index] - values[index - 1], 0.0) for index in range(1, len(values))]
    losses = [max(values[index - 1] - values[index], 0.0) for index in range(1, len(values))]
    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period

    def value() -> float:
        if average_loss == 0:
            return 100.0 if average_gain > 0 else 50.0
        return 100.0 - (100.0 / (1.0 + average_gain / average_loss))

    result[period] = value()
    for index in range(period + 1, len(values)):
        gain = gains[index - 1]
        loss = losses[index - 1]
        average_gain = ((period - 1) * average_gain + gain) / period
        average_loss = ((period - 1) * average_loss + loss) / period
        result[index] = value()
    return result


def atr(rows: list[Candle], period: int) -> list[float]:
    result = [math.nan] * len(rows)
    true_ranges = [math.nan] * len(rows)
    for index in range(1, len(rows)):
        previous_close = rows[index - 1].close
        true_ranges[index] = max(
            rows[index].high - rows[index].low,
            abs(rows[index].high - previous_close),
            abs(rows[index].low - previous_close),
        )
    if len(rows) <= period:
        return result
    average = sum(true_ranges[1 : period + 1]) / period
    result[period] = average
    for index in range(period + 1, len(rows)):
        average = ((period - 1) * average + true_ranges[index]) / period
        result[index] = average
    return result


def bootstrap_ci(values: list[float]) -> tuple[float, float]:
    if not values:
        return math.nan, math.nan
    rng = random.Random(BOOTSTRAP_SEED)
    sample_size = len(values)
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        means.append(sum(values[rng.randrange(sample_size)] for _ in range(sample_size)) / sample_size)
    means.sort()
    lower = means[int(0.025 * (len(means) - 1))]
    upper = means[int(0.975 * (len(means) - 1))]
    return lower, upper


def metrics(trades: list[Trade]) -> dict[str, object]:
    net = [trade.net_r for trade in trades]
    gross = [trade.gross_r for trade in trades]
    positive = [value for value in net if value > 0]
    negative = [value for value in net if value < 0]
    equity = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for value in net:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    lower, upper = bootstrap_ci(net)
    profit_factor = sum(positive) / abs(sum(negative)) if negative else math.inf
    positive_gain_tax_reserve = sum(positive) * 0.312
    return {
        "completed_trades": len(trades),
        "target_hit_rate": sum(trade.outcome == "TARGET_HIT" for trade in trades) / len(trades) if trades else math.nan,
        "positive_net_rate": sum(value > 0 for value in net) / len(net) if net else math.nan,
        "gross_expectancy_r": sum(gross) / len(gross) if gross else math.nan,
        "net_expectancy_r": sum(net) / len(net) if net else math.nan,
        "net_total_r": sum(net),
        "profit_factor": profit_factor,
        "max_drawdown_r": max_drawdown,
        "bootstrap_expectancy_95pct_ci_r": {"lower": lower, "upper": upper},
        "tax_reserve_scenario_rate": 0.312,
        "tax_reserve_scenario_total_r": positive_gain_tax_reserve,
        "tax_reserve_scenario_net_total_r": sum(net) - positive_gain_tax_reserve,
        "average_hold_bars": sum(trade.hold_bars for trade in trades) / len(trades) if trades else math.nan,
        "ambiguous_same_candle_count": sum(trade.outcome == "AMBIGUOUS_STOP_FIRST" for trade in trades),
        "outcomes": {
            outcome: sum(trade.outcome == outcome for trade in trades)
            for outcome in ("TARGET_HIT", "STOP_HIT", "AMBIGUOUS_STOP_FIRST", "TIMEOUT")
        },
    }


def run_backtest(rows: list[Candle]) -> list[Trade]:
    closes = [row.close for row in rows]
    ema12 = ema(closes, 12)
    ema26 = ema(closes, 26)
    ema50 = ema(closes, 50)
    rsi14 = rsi(closes, 14)
    atr14 = atr(rows, 14)
    trades: list[Trade] = []
    index = 50
    while index < len(rows) - MAX_HOLD_BARS - 1:
        if not all(math.isfinite(value) for value in (ema12[index], ema26[index], ema50[index], rsi14[index], atr14[index])):
            index += 1
            continue
        if not (ema12[index] > ema26[index] and closes[index] > ema50[index] and rsi14[index] >= 55.0):
            index += 1
            continue
        entry_index = index + 1
        entry_price = rows[entry_index].open
        stop_distance = max(atr14[index], MIN_STOP_FRACTION * entry_price)
        if abs(entry_price - closes[index]) > ENTRY_GAP_FRACTION * stop_distance:
            index += 1
            continue
        stop_price = entry_price - stop_distance
        target_price = entry_price + TARGET_R * stop_distance
        exit_index = None
        exit_price = None
        outcome = None
        for probe in range(entry_index, min(len(rows), entry_index + MAX_HOLD_BARS + 1)):
            candle = rows[probe]
            target_touched = candle.high >= target_price
            stop_touched = candle.low <= stop_price
            if target_touched and stop_touched:
                exit_index, exit_price, outcome = probe, stop_price, "AMBIGUOUS_STOP_FIRST"
                break
            if stop_touched:
                exit_index, exit_price, outcome = probe, stop_price, "STOP_HIT"
                break
            if target_touched:
                exit_index, exit_price, outcome = probe, target_price, "TARGET_HIT"
                break
        if exit_index is None:
            exit_index = min(len(rows) - 1, entry_index + MAX_HOLD_BARS)
            exit_price = rows[exit_index].close
            outcome = "TIMEOUT"
        gross_r = (exit_price - entry_price) / stop_distance
        cost_r = COST_RATE * entry_price / stop_distance
        trades.append(
            Trade(
                signal_timestamp=iso(rows[index].timestamp_ms),
                entry_timestamp=iso(rows[entry_index].timestamp_ms),
                exit_timestamp=iso(rows[exit_index].timestamp_ms),
                entry_price=entry_price,
                stop_price=stop_price,
                target_price=target_price,
                exit_price=exit_price,
                stop_distance=stop_distance,
                gross_r=gross_r,
                cost_r=cost_r,
                net_r=gross_r - cost_r,
                outcome=outcome,
                hold_bars=exit_index - entry_index + 1,
            )
        )
        index = exit_index + 1
    return trades


def git_identity(repo_root: Path) -> dict[str, str]:
    def git(*args: str) -> str:
        return subprocess.check_output(("git", *args), cwd=repo_root, text=True).strip()

    return {"commit": git("rev-parse", "HEAD"), "tree": git("rev-parse", "HEAD^{tree}")}


def passes(result: dict[str, object]) -> dict[str, bool]:
    stats = result["metrics"]
    ci = stats["bootstrap_expectancy_95pct_ci_r"]
    return {
        "minimum_100_completed_trades": stats["completed_trades"] >= 100,
        "minimum_180_calendar_days": result["calendar_days"] >= 180,
        "net_expectancy_at_least_0_15R": stats["net_expectancy_r"] >= 0.15,
        "bootstrap_lower_bound_above_zero": ci["lower"] > 0.0,
        "profit_factor_at_least_1_20": stats["profit_factor"] >= 1.20,
        "maximum_drawdown_at_most_10R": stats["max_drawdown_r"] <= 10.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    data_dir = args.data_dir.resolve()
    if "protected_holdout" in data_dir.parts or "holdout" in data_dir.name:
        raise SystemExit("protected holdout directories are forbidden")
    rows, manifest = load_development_data(data_dir)
    trades = run_backtest(rows)
    result = {
        "schema": "alphalens.spot-long-hypothesis-backtest.v1",
        "protocol": str(PROTOCOL),
        "protocol_sha256": sha256_file(repo_root / PROTOCOL),
        "git": git_identity(repo_root),
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "scope": {"venue": "Binance spot", "symbol": "BTCUSDT", "timeframe": "5m", "direction": "long-only"},
        "development_data": manifest,
        "development_data_sha256": sha256_bytes("\n".join(item["sha256"] for item in manifest).encode()),
        "protected_holdout_accessed": False,
        "protected_holdout_sha256_from_protocol_only": "f7ac48c7b863c431e25e80ff51eb0683138bb3ae2afdbc8d7f5c2c69a803033b",
        "calendar_days": (rows[-1].timestamp_ms - rows[0].timestamp_ms) / 86_400_000,
        "assumptions": {"cost_rate": COST_RATE, "target_r": TARGET_R, "min_stop_fraction": MIN_STOP_FRACTION, "max_hold_bars": MAX_HOLD_BARS, "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_samples": BOOTSTRAP_SAMPLES},
        "metrics": metrics(trades),
        "pass_fail": {},
        "trades": [asdict(trade) for trade in trades],
    }
    result["pass_fail"] = passes(result)
    result["development_gate_passed"] = all(result["pass_fail"].values())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"development_gate_passed": result["development_gate_passed"], "metrics": result["metrics"], "pass_fail": result["pass_fail"]}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
