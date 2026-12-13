"""Cross-check development archive gaps against Binance spot REST klines."""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path


REST_URL = "https://api.binance.com/api/v3/klines"


def check_gap(gap: dict[str, int], interval: str) -> dict[str, object]:
    step_ms = 60_000 if interval == "1m" else 300_000
    query = {
        "symbol": "BTCUSDT",
        "interval": interval,
        "startTime": gap["previous_timestamp_ms"] + step_ms,
        "endTime": gap["next_timestamp_ms"] - 1,
        "limit": 1000,
    }
    url = f"{REST_URL}?{urllib.parse.urlencode(query)}"
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                rows = json.load(response)
            return {
                "interval": interval,
                "requested_start_ms": query["startTime"],
                "requested_end_ms": query["endTime"],
                "expected_missing_count": gap["missing_candle_count"],
                "rest_rows": len(rows),
                "rest_first_timestamp_ms": rows[0][0] if rows else None,
                "rest_last_timestamp_ms": rows[-1][0] if rows else None,
                "source_has_missing_candles": len(rows) == 0,
                "source": REST_URL,
            }
        except Exception as error:  # pragma: no cover - network failure path
            last_error = str(error)
            if attempt < 2:
                time.sleep(1)
    return {
        "interval": interval,
        "requested_start_ms": query["startTime"],
        "requested_end_ms": query["endTime"],
        "expected_missing_count": gap["missing_candle_count"],
        "rest_rows": None,
        "source_has_missing_candles": None,
        "source": REST_URL,
        "error": last_error,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    quality = json.loads(args.quality_report.read_text(encoding="utf-8"))
    results = []
    for label, summary in quality["summaries"].items():
        interval = "1m" if label == "spot_1m" else "5m"
        for archive in summary["archives"]:
            for gap in archive["gaps"]:
                result = check_gap(gap, interval)
                result["archive"] = archive["file"]
                result["gap_previous_timestamp_ms"] = gap["previous_timestamp_ms"]
                result["gap_next_timestamp_ms"] = gap["next_timestamp_ms"]
                results.append(result)
    payload = {
        "schema": "alphalens.binance.gap-crosscheck.v1",
        "protected_holdout_accessed": False,
        "results": results,
        "all_gaps_confirmed_absent_from_rest": bool(results)
        and all(item["source_has_missing_candles"] is True for item in results),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: value for key, value in payload.items() if key != "results"}, indent=2))


if __name__ == "__main__":
    main()
