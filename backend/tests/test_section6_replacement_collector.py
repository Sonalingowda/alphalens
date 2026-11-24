"""Offline tests for the separately identified Section 6 replacement design."""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from scripts.section6_replacement_collector import (
    CANDLE_MS,
    CollectorState,
    CollectorValidationError,
    DEVELOPMENT_END_MS,
    PROTECTED_TEST_START_MS,
    append_response,
    checkpoint_document,
    decode_checkpoint,
    parse_engineering_fixture,
)


FIXTURE_PATH = Path(__file__).parents[1] / "scripts" / "fixtures" / "binance_btcusdt_5m_closed.json"


def engineering_candle(open_ms: int, *, closed: bool = True) -> dict:
    """Create synthetic engineering data; this is never research evidence."""

    document = {
        "fixture_identity": "engineering-only-section6-replacement-v1",
        "stream": "btcusdt@kline_5m",
        "data": {
            "e": "kline",
            "E": open_ms + 299000,
            "s": "BTCUSDT",
            "k": {
                "t": open_ms,
                "T": open_ms + 299999,
                "s": "BTCUSDT",
                "i": "5m",
                "o": "100.00000000",
                "c": "101.00000000",
                "h": "102.00000000",
                "l": "99.00000000",
                "v": "10.00000000",
                "n": 3,
                "x": closed,
            },
        },
    }
    return document


class Section6ReplacementCollectorTests(unittest.TestCase):
    def test_labeled_fixture_is_closed_and_in_scope(self) -> None:
        with FIXTURE_PATH.open(encoding="utf-8") as handle:
            fixture = json.load(handle)
        candle, raw_bytes = parse_engineering_fixture(fixture)
        self.assertTrue(candle.closed)
        self.assertGreater(len(raw_bytes), 0)

    def test_append_is_deterministic_and_checkpoint_round_trips(self) -> None:
        first = engineering_candle(1_760_328_000_000)
        second = engineering_candle(1_760_328_000_000 + CANDLE_MS)
        state = append_response(CollectorState(), first)
        state = append_response(state, second)
        checkpoint = checkpoint_document(state)
        self.assertEqual(checkpoint, checkpoint_document(decode_checkpoint(checkpoint)))
        self.assertEqual(state.checkpoint_sequence, 2)

    def test_exact_duplicate_is_idempotent(self) -> None:
        document = engineering_candle(1_760_328_000_000)
        state = append_response(CollectorState(), document)
        duplicate = append_response(state, deepcopy(document))
        self.assertEqual(state, duplicate)

    def test_conflicting_duplicate_fails_closed(self) -> None:
        document = engineering_candle(1_760_328_000_000)
        state = append_response(CollectorState(), document)
        conflict = deepcopy(document)
        conflict["data"]["k"]["c"] = "100.50000000"
        with self.assertRaisesRegex(CollectorValidationError, "Conflicting duplicate"):
            append_response(state, conflict)

    def test_gap_fails_closed(self) -> None:
        state = append_response(CollectorState(), engineering_candle(1_760_328_000_000))
        with self.assertRaisesRegex(CollectorValidationError, "gap or reordering"):
            append_response(state, engineering_candle(1_760_328_000_000 + 2 * CANDLE_MS))

    def test_open_candle_fails_closed(self) -> None:
        with self.assertRaisesRegex(CollectorValidationError, "Only closed"):
            append_response(CollectorState(), engineering_candle(1_760_328_000_000, closed=False))

    def test_protected_boundary_fails_closed(self) -> None:
        protected_candle = engineering_candle(PROTECTED_TEST_START_MS)
        with self.assertRaisesRegex(CollectorValidationError, "protected-test"):
            append_response(CollectorState(), protected_candle)

    def test_development_end_is_inclusive(self) -> None:
        state = append_response(CollectorState(), engineering_candle(DEVELOPMENT_END_MS))
        self.assertEqual(state.last_open_ms, DEVELOPMENT_END_MS)

    def test_checkpoint_tampering_fails_closed(self) -> None:
        checkpoint = checkpoint_document(
            append_response(CollectorState(), engineering_candle(1_760_328_000_000))
        )
        checkpoint["checkpoint_sequence"] = 99
        with self.assertRaisesRegex(CollectorValidationError, "Checkpoint hash"):
            decode_checkpoint(checkpoint)


if __name__ == "__main__":
    unittest.main()
