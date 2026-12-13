from array import array

from scripts.autonomous_research_v2 import (
    Market,
    Variant,
    execute_trade,
    ema,
    rolling_max,
)


def _market(rows: list[tuple[int, float, float, float, float]]) -> Market:
    return Market(
        array("q", (row[0] for row in rows)),
        array("d", (row[1] for row in rows)),
        array("d", (row[2] for row in rows)),
        array("d", (row[3] for row in rows)),
        array("d", (row[4] for row in rows)),
        array("d", (1.0 for _ in rows)),
    )


def _variant() -> Variant:
    return Variant(
        "TEST",
        "test",
        {"stop_atr": 1.0, "target_r": 2.0},
    )


def test_same_minute_target_and_stop_is_stop_first() -> None:
    signal = _market([(0, 100.0, 101.0, 99.0, 100.0)])
    minute = _market([(300_000, 100.0, 121.0, 89.0, 100.0)])
    trade = execute_trade(
        0,
        _variant(),
        signal,
        minute,
        {"atr": [10.0]},
        0,
        0.0,
    )
    assert trade is not None
    assert trade.outcome == "AMBIGUOUS_STOP_FIRST"
    assert trade.exit_price == 90.0


def test_gap_exits_at_worse_post_gap_open_and_flags_trade() -> None:
    signal = _market([(0, 100.0, 101.0, 99.0, 100.0)])
    minute = _market(
        [
            (300_000, 100.0, 101.0, 99.0, 100.0),
            (420_000, 80.0, 81.0, 79.0, 80.0),
        ]
    )
    trade = execute_trade(
        0,
        _variant(),
        signal,
        minute,
        {"atr": [10.0]},
        0,
        0.0,
    )
    assert trade is not None
    assert trade.outcome == "GAP_STOP"
    assert trade.gap_flag is True
    assert trade.exit_price == 80.0


def test_cost_gate_rejects_expensive_setup() -> None:
    signal = _market([(0, 100.0, 101.0, 99.0, 100.0)])
    minute = _market([(300_000, 100.0, 101.0, 99.0, 100.0)])
    assert (
        execute_trade(
            0,
            _variant(),
            signal,
            minute,
            {"atr": [1.0]},
            0,
            0.003,
        )
        is None
    )


def test_indicator_values_are_causal() -> None:
    values = array("d", (1.0, 2.0, 4.0, 3.0, 5.0, 6.0))
    streak = [1, 2, 3, 4, 5, 6]
    full_ema = ema(values, 3, streak)
    full_high = rolling_max(values, 3, streak)
    prefix = array("d", values[:5])
    prefix_streak = streak[:5]
    assert full_ema[:5] == ema(prefix, 3, prefix_streak)
    assert full_high[:5] == rolling_max(prefix, 3, prefix_streak)
