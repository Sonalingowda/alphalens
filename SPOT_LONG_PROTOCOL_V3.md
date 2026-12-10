# AlphaLens Spot-Long Protocol V3

**Status:** frozen pre-registration for a new research cycle
**Frozen:** 2026-12-11 Asia/Kolkata
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles
**Holdout:** November 2026 remains sealed

## Research question

Can a causal multi-horizon directional-probability model identify a small set
of BTCUSDT long opportunities whose target-before-stop outcomes remain positive
after costs, a five-minute manual delay, tax reservation, and realistic
walk-forward evaluation?

This is a new approach. It does not reuse V2's hand-authored trend pullback,
breakout, or sweep-reversal entry rules. It will not train on November 2026.

## Data and gap policy

Use the already verified Binance spot 1-minute and 5-minute archives for
January 2021 through October 2026. The Amendment 1 cross-check and gap policy
from `SPOT_LONG_PROTOCOL_V2.md` remain binding: no filling, interpolation,
cross-exchange substitution, or future-aware skipping. Features reset after a
gap and no signal is allowed until the required lookback is rebuilt. November
timestamps are rejected by the loader.

## Causal features

For each completed 5-minute candle, use only data at or before that candle:

- close returns over 1, 3, 12, 48, and 288 candles;
- EMA20/EMA50 spread divided by close;
- ATR14 divided by close;
- ATR14 divided by its trailing 288-candle mean;
- close position in the trailing 48-candle high-low range;
- current volume divided by trailing 20-candle volume;
- prior completed 1-hour EMA20/EMA50 spread divided by 1-hour close;
- prior completed 4-hour EMA12/EMA26 spread divided by 4-hour close;
- prior completed 1-hour and 4-hour returns.

Rows with incomplete lookbacks, invalid higher-timeframe bars, or non-finite
features are excluded. Feature generation is tested for prefix causality.

## Labels and candidate models

For horizons of 1 hour (12 candles), 4 hours (48 candles), and 24 hours
(288 candles), the label is positive when the future close is at least
`max(0.25 * ATR14, 0.10% of close)` above the signal close. A label is used
only when the exact future timestamp exists and the intervening 5-minute
sequence is continuous.

The six pre-registered candidates are:

1. Logistic regression, horizon 12, `C=1`, balanced classes;
2. Logistic regression, horizon 48, `C=1`, balanced classes;
3. Logistic regression, horizon 288, `C=1`, balanced classes;
4. Histogram gradient boosting, horizon 12, learning rate 0.05,
   200 iterations, max 15 leaves, L2 regularization 1;
5. Histogram gradient boosting, horizon 48, same fixed parameters;
6. Histogram gradient boosting, horizon 288, same fixed parameters.

All candidates use `random_state=20261211`. No hyperparameter search is
permitted. The probability threshold is fixed at 0.60; below it the model
abstains and emits no opportunity.

## Execution

Signals are evaluated after a completed 5-minute candle. Entry is the next
available 1-minute open. A signal is void when entry is more than 0.15 stop
distances above signal close. Stop distance is `1.5 * ATR14`, target is `2R`,
maximum holding time is 24 hours, and only one signal may be open. Costs,
same-candle stop-first handling, gap worse-fill handling, normal and doubled
slippage, and 5-minute delay follow V2 exactly.

## Walk-forward and selection

Use the same seven chronological 24-month-train / 6-month-test windows as V2.
The final 288-candle label horizon is purged from the end of every training
window. Within each family of model type, the candidate with the lowest
training log loss among candidates with at least 30 executed training trades
is selected for that fold. Ties resolve by higher training Brier score, then
identifier. Test data is never used for selection.

## Acceptance criteria

Every criterion must pass for a candidate: at least 200 pooled test trades,
net expectancy at least +0.10R, adjusted one-sided weekly-block bootstrap
lower bound above 0R, profit factor at least 1.50, maximum drawdown no greater
than 20R, positive expectancy in at least two thirds of tested years, positive
after-tax result using 31.2% on winners with no loss offset, positive under
doubled slippage, and positive with a 5-minute manual delay.

If no candidate passes, the cycle ends with FAIL and no holdout access. Only a
candidate passing every criterion may open November once for the veto test.
