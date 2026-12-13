from datetime import datetime, timezone

import pytest

from scripts.validate_binance_archives import (
    PROTECTED_START_MS,
    validate_timestamp_boundary,
)


def test_development_loader_rejects_protected_holdout_by_default() -> None:
    with pytest.raises(ValueError, match="protected November 2026 holdout"):
        validate_timestamp_boundary(PROTECTED_START_MS)


def test_explicit_holdout_flag_is_required_to_open_boundary() -> None:
    validate_timestamp_boundary(PROTECTED_START_MS, allow_holdout=True)
    before = int(
        datetime(2026, 10, 31, 23, 55, tzinfo=timezone.utc).timestamp() * 1000
    )
    validate_timestamp_boundary(before)
