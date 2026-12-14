# AlphaLens V11 edge-discovery report

**Run date:** 2026-12-14  
**Status:** development FAIL; no model approved  
**Scope:** BTCUSDT spot, long-only, completed 5-minute candles  
**Data:** real Binance spot OHLCV archives, January 2021 through October 2026  
**Holdout:** November 2026 remained sealed  

## What was completed

- Frozen `SPOT_LONG_PROTOCOL_V11.md` before execution and checked its SHA-256.
- Loaded real 5-minute candles and real one-minute candles only.
- Added causal candle anatomy, volatility regime, trend structure,
  support/resistance, breakout/retest, failed-breakout, and volume features.
- Tested one fixed ablation group at a time and evaluated fixed setup masks.
- Used the existing real-cost, one-open-signal, target-before-stop execution
  path with normal cost, doubled slippage, and five-minute delay stress.
- Preserved the runtime fail-closed state and did not package or activate an
  artifact.

## Validation result

The validation window was January 2025 through October 2026. No tested family
passed the approval gates. The least-negative family was support/resistance,
with 57 trades, -0.4543R expectancy, 0.5187 profit factor, and 28.44R maximum
drawdown. Breakout/retest produced 395 trades but -0.6551R expectancy and
0.3833 profit factor. The baseline produced 794 trades but -0.5651R expectancy
and 448.65R maximum drawdown. The failed-breakout reversal family produced no
executable trades.

Every family failed the mandatory economic and risk gates. The result does not
justify selecting a “best” model: the least-negative family is not a positive
edge and is not approved.

## Data availability

Historical 5-minute and one-minute OHLCV were available and validated. No
timestamp-aligned historical spread, trade-flow, or order-book archive was
available in the supplied research data, so those feature groups were not
fabricated and were not used in the result. They remain a paper-mode data
collection task, not a reason to pretend V11 is stronger than it is.

## Decision

V11 is recorded as a bounded research failure. November stays sealed. No
deployment, exchange connection, real-money use, or signal activation is
authorized. The next safe improvement is forward collection of real
spread/trade/order-book data in disabled paper-observation mode, followed by a
new pre-registered protocol only if that data is actually available.

The machine-readable evidence is
`research/autonomous_v2/results/edge_discovery_v11_result.json`.
