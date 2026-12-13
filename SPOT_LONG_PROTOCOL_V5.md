# AlphaLens Spot-Long Protocol V5

**Status:** frozen pre-registration for the user-authorized research cycle  
**Frozen:** 2026-12-13 Asia/Kolkata  
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

## Purpose and boundary

This cycle preserves the verified V2 data boundary, Amendment 1 gap handling,
causal V3 feature set, realistic execution assumptions, walk-forward testing,
and the existing acceptance standard. It changes only the research question:
the model predicts the actual trade outcome (target before stop) rather than a
looser future-close direction label.

This is a hypothesis to test, not a promise of a perfect or permanently
reliable model. No result from this cycle may activate the runtime unless the
full approval gate passes.

The retired Ridge artifact remains retired. No exchange order path, leverage,
shorting, AWS deployment, or public signal endpoint is part of this cycle.

## Data and holdout rules

- Use the verified Binance spot BTCUSDT 1-minute and 5-minute development
  archives from January 2021 through October 2026.
- Reuse the already recorded quality and REST gap cross-checks. November is
  rejected by the loader and is not read, plotted, summarized, or used for
  selection.
- Preserve Amendment 1 exactly: source gaps are listed and cross-checked;
  no filling, interpolation, cross-exchange substitution, or future-aware
  skipping is allowed; features reset after gaps; open trades receive the
  conservative worse-fill treatment.
- A corrupt file, checksum mismatch, duplicate, timestamp-unit error, or
  contradictory REST result stops the cycle as INCONCLUSIVE.

## Causal features

Reuse the frozen V3 feature contract without adding discretionary indicators:

- close returns over 1, 3, 12, 48, and 288 completed 5-minute candles;
- EMA20/EMA50 spread divided by close;
- ATR14 divided by close;
- ATR14 divided by its trailing 288-candle mean;
- close position in the trailing 48-candle high-low range;
- current volume divided by trailing 20-candle volume;
- prior completed 1-hour EMA20/EMA50 spread divided by 1-hour close;
- prior completed 4-hour EMA12/EMA26 spread divided by 4-hour close;
- prior completed 1-hour and 4-hour returns.

Rows with incomplete lookbacks, non-contiguous candles, invalid higher-timeframe
bars, or non-finite features are excluded. A prefix-causality test must prove
that changing future candles does not change earlier features or scores.

## Trade geometry grid

The complete grid is frozen before execution. No parameter may be added after
seeing test results:

- stop distance: `2.0`, `3.0`, or `4.0` ATR14;
- target distance: `1.5R`, `2.0R`, or `2.5R`;
- maximum holding horizon: 4 hours (`48` candles) or 24 hours (`288` candles);
- model: regularized logistic regression (`C=1`, class-balanced, standardized)
  or the fixed V3 histogram-gradient-boosting configuration;
- abstention threshold: `0.50`, `0.55`, `0.60`, or `0.65`.

This is 144 pre-registered model/geometry/threshold candidates. The adjusted
one-sided bootstrap level is `0.05 / 144`.

## Outcome labels

For each candidate geometry, the label is generated only from the future after
the completed signal candle:

- entry is the next available 1-minute open;
- target and stop are evaluated on 1-minute candles;
- if one candle touches both, the stop is first;
- a gap through the stop receives the worse available fill;
- an expiry without target is a non-winning outcome;
- a missing future interval invalidates the row under Amendment 1.

The model label is `1` only when the target is reached before the stop within
the candidate horizon; every other resolved outcome is `0`. Labels are never
used across a training/test boundary.

## Execution and cost-aware abstention

- Signals are evaluated only after completed 5-minute candles.
- Entry is the next 1-minute open. A second report uses a 5-minute manual
  delay. The signal is void if entry is more than `0.15 * stop_distance`
  above the signal close.
- Fees remain `0.10%` per side and adverse slippage remains `0.05%` per side:
  normal round-trip cost is `0.30%`; doubled-slippage cost is `0.40%`.
- A candidate may not emit a signal when cost exceeds `0.75R`.
- It must also satisfy the cost-aware expected-value gate at signal time:

  `p * target_R - (1 - p) - cost_R >= 0.10R`.

- Only one open signal is allowed. All suppressed candidates are counted.
- Signals are immutable after issuance and expire at the declared horizon.

The `0.75R` ceiling is deliberately explicit and is not a relaxation of the
profitability gates: the result must still be positive with normal costs,
doubled slippage, five-minute delay, and the after-tax scenario.

## Walk-forward selection

Use the same seven chronological 24-month-train / 6-month-test windows as V2.
For each outer fold:

1. Split the 24-month training window chronologically into an inner training
   segment and a final six-month selection segment.
2. Fit every pre-registered candidate only on the inner segment.
3. Select one candidate using only the selection segment, requiring at least
   30 resolved selection trades and ranking by net expectancy, then lower
   drawdown, then identifier. A candidate must also have non-negative
   after-tax selection expectancy; otherwise the fold abstains.
4. Refit the selected candidate on the complete 24-month training window.
5. Evaluate it once on the untouched six-month outer test window.

No outer-test result influences feature choice, geometry, model, threshold, or
selection. Every candidate diagnostic and every rejection reason is retained.

## Approval criteria

All criteria are required on pooled outer-test trades:

- at least 200 trades;
- net expectancy at least `+0.10R`;
- adjusted one-sided weekly-block bootstrap lower bound above `0R`;
- net profit factor at least `1.50`;
- maximum drawdown no greater than `20R`;
- positive net expectancy in at least two thirds of tested calendar years;
- positive after-tax result after reserving `31.2%` on every winning trade,
  with no loss offset and surcharge exclusion flagged;
- positive with doubled slippage;
- positive with a five-minute manual entry delay;
- no worse than the deterministic random-entry baseline on the same eligible
  trade count; and
- an out-of-sample probability calibration report is present, with no claim
  of reliability beyond the observed sample and confidence bounds.

If no candidate passes, the cycle ends FAIL and November stays sealed. Only a
candidate passing every criterion may open November once as a veto test. A
holdout veto or fewer than ten holdout trades prevents approval.

## Verification and release boundary

Before any artifact can be packaged, the cycle must pass unit tests for causal
features, labels, entry/exit, same-candle handling, cost-aware abstention,
gap handling, and the holdout guard; a clean-checkout rerun must be
byte-identical; and the runtime must remain fail-closed until the explicit
approval record and artifact lineage are complete.

Even a passing research result does not promise profit. It authorizes only the
next separate steps: artifact packaging, independent review, and at least
eight weeks and 50 completed signals of unchanged paper trading before any
real-money consideration.
