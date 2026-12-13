"""Validate downloaded Binance kline archives without running a backtest."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path


EXPECTED_MONTHS = [
    f"{year}-{month:02d}"
    for year in range(2021, 2027)
    for month in range(1, 13)
    if not (year == 2026 and month >= 11)
]
PROTECTED_START_MS = int(datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp() * 1000)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_timestamp_boundary(timestamp_ms: int, allow_holdout: bool = False) -> None:
    if timestamp_ms >= PROTECTED_START_MS and not allow_holdout:
        raise ValueError(
            "protected November 2026 holdout encountered without explicit holdout flag"
        )


def validate_archive(
    path: Path, expected_step_ms: int, allow_holdout: bool = False
) -> dict[str, object]:
    count = 0
    duplicate_count = 0
    gap_count = 0
    gaps: list[dict[str, int]] = []
    first_timestamp = None
    last_timestamp = None
    previous_timestamp = None
    units: set[str] = set()
    with zipfile.ZipFile(path) as archive:
        members = [member for member in archive.namelist() if member.endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"{path}: expected exactly one CSV member")
        with archive.open(members[0], "r") as raw:
            for fields in csv.reader(line.decode("utf-8") for line in raw):
                if not fields or not fields[0].strip().isdigit():
                    continue
                raw_timestamp = int(fields[0])
                if raw_timestamp >= 100_000_000_000_000:
                    timestamp_ms = raw_timestamp // 1_000
                    units.add("microseconds")
                else:
                    timestamp_ms = raw_timestamp
                    units.add("milliseconds")
                validate_timestamp_boundary(timestamp_ms, allow_holdout)
                if previous_timestamp is not None:
                    if timestamp_ms == previous_timestamp:
                        duplicate_count += 1
                    elif timestamp_ms - previous_timestamp != expected_step_ms:
                        gap_count += 1
                        gaps.append(
                            {
                                "previous_timestamp_ms": previous_timestamp,
                                "next_timestamp_ms": timestamp_ms,
                                "missing_candle_count": max(
                                    0,
                                    (timestamp_ms - previous_timestamp)
                                    // expected_step_ms
                                    - 1,
                                ),
                            }
                        )
                first_timestamp = timestamp_ms if first_timestamp is None else first_timestamp
                last_timestamp = timestamp_ms
                previous_timestamp = timestamp_ms
                count += 1
    if not count:
        raise ValueError(f"{path}: no kline rows")
    return {
        "file": path.name,
        "sha256": sha256(path),
        "bytes": path.stat().st_size,
        "rows": count,
        "first_timestamp_ms": first_timestamp,
        "last_timestamp_ms": last_timestamp,
        "timestamp_units": sorted(units),
        "duplicate_count": duplicate_count,
        "gap_count": gap_count,
        "gaps": gaps,
        "quality_passed": duplicate_count == 0 and gap_count == 0 and units <= {"milliseconds", "microseconds"},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--one-minute", type=Path, required=True)
    parser.add_argument("--five-minute", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-holdout", action="store_true")
    args = parser.parse_args()
    summaries = {}
    for label, directory, step in (
        ("spot_1m", args.one_minute, 60_000),
        ("spot_5m", args.five_minute, 300_000),
    ):
        archives = sorted(directory.glob("BTCUSDT-*-202[1-6]-*.zip"))
        months = sorted("-".join(path.stem.split("-")[-2:]) for path in archives)
        if months != sorted(EXPECTED_MONTHS):
            raise SystemExit(f"{label}: expected exactly Jan 2021-Oct 2026 archives")
        reports = [
            validate_archive(path, step, allow_holdout=args.allow_holdout)
            for path in archives
        ]
        summaries[label] = {
            "archive_count": len(reports),
            "rows": sum(int(report["rows"]) for report in reports),
            "all_archives_passed": all(bool(report["quality_passed"]) for report in reports),
            "archives": reports,
        }
    payload = {
        "schema": "alphalens.binance.archive-quality.v1",
        "source": "https://data.binance.vision/",
        "scope": "BTCUSDT spot, Jan 2021 through Oct 2026 inclusive",
        "protected_holdout_accessed": False,
        "expected_month_count": len(EXPECTED_MONTHS),
        "summaries": summaries,
        "quality_passed": all(item["all_archives_passed"] for item in summaries.values()),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: value for key, value in payload.items() if key != "summaries"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
