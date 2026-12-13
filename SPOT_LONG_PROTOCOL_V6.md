# AlphaLens Spot-Long Protocol V6

**Status:** frozen pre-registration for the user-authorized continuation cycle  
**Frozen:** 2026-12-14 Asia/Kolkata  
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

## Purpose

V6 preserves the verified V2 data boundary, Amendment 1 gap treatment, the V3
causal feature contract, V5 target-before-stop labels, execution costs, and all
approval gates. V5 was too sparse because its abstention grid began at 0.50
and its class-balanced logistic baseline produced poorly calibrated scores.
V6 therefore tests a bounded, pre-registered lower-threshold grid and an
unweighted logistic baseline. This is not a threshold change after seeing an
outer-test result: every V6 candidate and its adjusted significance level are
fixed before execution.

No claim of perfection or guaranteed profitability is permitted. The retired
Ridge artifact remains retired. No exchange orders, leverage, shorting, AWS
usage, deployment, or public signal endpoint is part of this cycle.

## Data and holdout

- Use only the verified Binance spot 1-minute and 5-minute archives from
  January 2021 through October 2026.
- Reuse the recorded quality and REST gap cross-checks. No November timestamp
  may be read, plotted, summarized, or used.
- Preserve Amendment 1 exactly: no filling, interpolation, cross-exchange
  substitution, or future-aware skipping; higher-timeframe bars touching a gap
  are invalid; an open trade at a gap receives the conservative worse fill.
- Any checksum, duplicate, timestamp, contradiction, or quality failure ends
  the run INCONCLUSIVE.

## Features, labels, and execution

Use exactly the frozen V3 15-feature causal matrix and completed-bar semantics.
The label is one only when the target is reached before the stop on exact
1-minute data after the completed 5-minute signal candle. Same-candle touches
count as stop-first; expiry is non-winning; missing future data invalidates the
row.

Use the V5 execution contract unchanged: next 1-minute open, void if price is
more than `0.15 * stop_distance` above the signal close, normal round-trip
cost `0.30%`, doubled-slippage cost `0.40%`, cost ceiling `0.75R`,
cost-aware expected-value floor `0.10R`, one open signal, and a separate
five-minute manual-delay report.

## Complete candidate grid

The grid is fixed before execution:

- stop distance: `2.0`, `3.0`, or `4.0` ATR14;
- target distance: `1.5R`, `2.0R`, or `2.5R`;
- maximum holding horizon: `48` or `288` five-minute candles;
- model: unweighted regularized logistic regression (`C=1`, standardized) or
  the fixed V5 histogram-gradient-boosting configuration;
- probability threshold: `0.35`, `0.40`, `0.45`, `0.50`, `0.55`, or `0.60`.

This is 216 fixed candidates. The one-sided weekly-block bootstrap level is
`0.05 / 216`. Lower thresholds do not bypass the cost or expected-value gates;
they only test whether V5 abstained before its economic gate could be applied.

## Walk-forward selection

Use the existing chronological 24-month-train / 6-month-test windows. Inside
each 24-month training window, reserve the most recent six months for
selection. Fit each candidate only on the earlier segment, require at least 30
resolved selection trades, require positive after-tax selection total, then
select by selection net expectancy, lower drawdown, lower log loss, and
candidate identifier. Refit only the selected candidate on the full purged
training window and evaluate once on the outer six-month test window.

Every candidate diagnostic and every fold abstention is retained. No outer
test result changes the grid or features.

## Approval gates

All gates remain unchanged and must pass simultaneously on pooled outer-test
trades:

- at least 200 trades;
- net expectancy at least `+0.10R`;
- adjusted one-sided weekly-block bootstrap lower bound above `0R`;
- profit factor at least `1.50`;
- maximum drawdown at most `20R`;
- positive expectancy in at least two thirds of tested calendar years;
- positive after-tax result reserving `31.2%` on every winning trade;
- positive with doubled slippage;
- positive after a five-minute entry delay;
- better than the deterministic random-entry baseline at the same trade count;
- out-of-sample Brier score no worse than the constant base-rate baseline.

If no candidate passes, report FAIL, keep November sealed, and do not create or
activate an artifact. A pass would still require a clean rerun and the
separate sealed-holdout veto before approval.

## Release boundary

Research code never changes the runtime registry. Even a passing candidate
cannot produce live signals until its artifact lineage, independent review,
clean rerun, holdout decision, and unchanged paper-trading requirements are
recorded.
