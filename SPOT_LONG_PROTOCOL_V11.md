# AlphaLens V11 — bounded edge-discovery protocol

**Status:** development research only; not an approval and not a runtime model

**Scope:** BTCUSDT spot, long-only, signals-only, completed 5-minute candles

**Data boundary:** January 2021 through October 2026 development data only.
November 2026 is a sealed holdout and must not be opened by this protocol.

## Purpose

V11 tests whether economically meaningful, causal market-structure features can
find a repeatable edge that the previous baseline feature set could not find.
It is deliberately bounded: six fixed setup families and one pre-declared
feature ablation sequence. No threshold mining, model shopping, or post-result
parameter changes are permitted.

## Safety and execution contract

- The product remains advisory-only. No exchange keys, order endpoints, or
  real-money execution are used.
- Signals are evaluated only after a completed 5-minute candle.
- One open signal at a time; a new signal is ignored while a prior one is open.
- Entry is the first real 1-minute open at or after the next 5-minute boundary.
- Stop is 1.5 ATR(14) below the entry; target is 2.0R above the entry.
- A signal expires after 48 five-minute bars. A gap is a fail-closed invalid
  result, never filled or interpolated.
- Costs are the same registered normal cost, doubled-slippage stress, and a
  five-minute entry-delay stress used by earlier approval cycles.
- The tax stress remains 31.2% of positive net R with no loss offset.
- Approval gates are unchanged: at least 200 test trades, net expectancy at
  least 0.10R, profit factor at least 1.50, drawdown at most 20R, positive
  calendar coverage, positive after-tax result, positive doubled-slippage and
  delayed results, positive block-bootstrap lower bound, and improvement over
  an equal-count random baseline.

## Feature groups, in fixed order

1. Existing causal baseline.
2. Candle anatomy: body, range, wick ratios, and close location.
3. Volatility: ATR ratio, causal rolling volatility regime, and expansion flag.
4. Trend structure: higher-high/lower-low structure and 1-hour/4-hour alignment.
5. Support/resistance: distances to prior rolling highs, lows, and swing levels.
6. Breakout/retest: prior breakout and causal retest confirmation.
7. Volume: relative volume confirmation.

Spread, trade-flow, and order-book imbalance are explicitly audited. They are
not included in historical V11 results unless real timestamp-aligned history is
present. If unavailable, the result records the omission and forward collection
is deferred to paper mode.

## Discovery and validation

- Discovery period: January 2021 through December 2024.
- Development validation period: January 2025 through October 2026.
- The strongest fixed family is selected using discovery data only.
- Validation is run once with unchanged rules and no retuning.
- November remains sealed. A V11 validation failure does not authorize a
  holdout read or runtime activation.
- A passing V11 result would still require a separate clean rerun, independent
  leakage review, and the sealed November test before approval.

## Evidence requirements

The result must include source hashes, feature-group hashes, data-quality
counts, family-level metrics, ablation metrics, stress metrics, and an explicit
list of unavailable data. A failed or inconclusive result is valid evidence and
must leave the runtime model unavailable.
