"""Focused tests for strict close-price lookup in expected-move validation."""

from datetime import datetime, timezone
import unittest

import numpy as np

from scripts.expected_move_validation import (
    FEATURE_NAMES,
    atr_baseline_predictions,
)


TIMESTAMP = datetime(2026, 10, 13, 0, 0, tzinfo=timezone.utc)
TIMESTAMP_MS = int(TIMESTAMP.timestamp() * 1000)


def _kline(close: object, timestamp_ms: int = TIMESTAMP_MS) -> list:
    return [
        timestamp_ms,
        "100.0",
        "101.0",
        "99.0",
        close,
        "10.0",
        timestamp_ms + 299999,
    ]


class ExpectedMoveValidationPriceTests(unittest.TestCase):
    def _features(self) -> np.ndarray:
        values = np.zeros((1, len(FEATURE_NAMES)), dtype=np.float64)
        values[:, FEATURE_NAMES.index("average_true_range")] = 2.0
        return values

    def test_valid_close_lookup_preserves_atr_baseline(self) -> None:
        predictions = atr_baseline_predictions(
            self._features(), [TIMESTAMP], [_kline("100.0")]
        )
        np.testing.assert_allclose(predictions, np.array([0.03]))

    def test_missing_timestamp_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "Missing close price"):
            atr_baseline_predictions(
                self._features(), [TIMESTAMP], [_kline("100.0", TIMESTAMP_MS + 300000)]
            )

    def test_nonpositive_close_fails_closed(self) -> None:
        for close in ("0.0", "-1.0"):
            with self.subTest(close=close):
                with self.assertRaisesRegex(ValueError, "Invalid close price"):
                    atr_baseline_predictions(
                        self._features(), [TIMESTAMP], [_kline(close)]
                    )

    def test_nonfinite_close_fails_closed(self) -> None:
        for close in ("nan", "inf", "-inf"):
            with self.subTest(close=close):
                with self.assertRaisesRegex(ValueError, "Invalid close price"):
                    atr_baseline_predictions(
                        self._features(), [TIMESTAMP], [_kline(close)]
                    )


if __name__ == "__main__":
    unittest.main()
