# AlphaLens Spot-Long Protocol V4

**Status:** frozen pre-registration for fresh development validation
**Frozen:** 2026-12-11 Asia/Kolkata
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles
**Fresh evaluation:** 2026-07-01 through 2026-11-01 exclusive
**Protected holdout:** November 2026 remains sealed

## Purpose

V3 showed encouraging economics but insufficient coverage: its best candidate
produced 23 trades against the required 200. V4 tests a pre-registered,
cost-aware abstention band using the same causal logistic probability model and
features, but on the previously unused July–October 2026 period. V3's exposed
January 2023–June 2026 test results are not reused as V4 evaluation evidence.

## Model and data

Use V3's causal feature construction and Amendment 1 gap policy unchanged.
Train logistic regression with `C=1`, balanced classes, `max_iter=300`, and
`random_state=20261211` on all eligible development rows from January 2021
through June 2026, with the 288-candle label purge. November is rejected by the
loader and is not read.

The only pre-registered decision candidates are the three fixed probability
thresholds `0.50`, `0.55`, and `0.60`, each paired with horizons of 1 hour,
4 hours, and 24 hours. No threshold or horizon is selected using July–October
outcomes. A candidate is eligible only if it independently passes every gate.

## Execution and gates

Use next available 1-minute entry, 1.5 ATR stop, 2R target, 24-hour maximum
holding period, one open signal, cost gate, same-candle stop-first handling,
source-gap worse-fill handling, normal and doubled slippage, 5-minute delay,
and the 31.2% winner tax reservation exactly as in V3.

The fresh period must produce at least 200 trades, net expectancy at least
`+0.10R`, adjusted one-sided weekly-block bootstrap lower bound above `0R`,
profit factor at least `1.50`, maximum drawdown at most `20R`, positive
expectancy in at least two thirds of represented calendar years, positive
after-tax total, positive doubled-slippage total, and positive five-minute
delay total. All nine gates are mandatory.

If a candidate passes, it may be evaluated once on the sealed November holdout
as a veto only. Fewer than 10 holdout trades is INCONCLUSIVE; holdout
expectancy below `-0.10R` or drawdown above `10R` vetoes it. No tuning is
allowed after holdout access. If no candidate passes fresh development, the
cycle ends without opening November.
