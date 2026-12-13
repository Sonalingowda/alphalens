# AlphaLens Spot-Long Protocol V9

**Status:** frozen pre-registration for the user-authorized continuation cycle  
**Frozen:** 2026-12-14 Asia/Kolkata  
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

V9 tests chronological Platt calibration of the fixed V5 histogram-gradient-
boosting family. V5–V8 showed that raw model scores were not calibrated well
enough for the cost-aware expected-value gate. V9 changes only the probability
calibration procedure; it preserves the verified data, causal features,
target-before-stop labels, exact execution, gap policy, costs, delays, tax,
walk-forward windows, and every approval gate.

## Fixed candidate grid

- base model: the frozen V5 histogram-gradient-boosting configuration;
- calibrator: unweighted logistic regression (`C=1`, `max_iter=300`) fitted
  only to base-model scores from the reserved chronological calibration block;
- stop distance: `2.0`, `3.0`, or `4.0` ATR14;
- target distance: `1.5R`, `2.0R`, or `2.5R`;
- horizon: `48` or `288` five-minute candles;
- calibrated probability threshold: `0.35`, `0.40`, `0.45`, `0.50`, `0.55`,
  or `0.60`.

There are 108 fixed candidates and the one-sided weekly-block bootstrap level
is `0.05 / 108`. No candidate, threshold, feature, or calibrator setting may
be added after results are seen.

## Data and execution

Use only January 2021 through October 2026 development archives and the
recorded quality and REST gap hashes. November 2026 must not be read,
downloaded, summarized, or plotted. Preserve Amendment 1 exactly.

Use the frozen V5 target-before-stop label on exact 1-minute data, completed
5-minute signals, next 1-minute entry, stop-first same-candle handling,
conservative gap fills, normal `0.30%` round-trip cost, doubled-slippage
`0.40%`, `0.75R` cost ceiling, `0.10R` expected-value floor, one open signal,
and a separate five-minute delay report.

## Chronological calibration and selection

For each existing 24-month train / 6-month test window, the first 18 months
are the base-model training block and the final six months are the calibration
and selection block. Fit the base model only on the first block. Fit the Platt
calibrator only on base scores and resolved labels from the final six-month
block. Use that calibrated block to select among the fixed geometry and
threshold candidates, requiring at least 30 selection trades and positive
after-tax selection total. Select by expectancy, drawdown, calibration log
loss, and candidate ID. Evaluate the calibrated model once on the untouched
outer six-month test block. The outer test never affects calibration or
selection.

## Approval and release

All existing gates must pass simultaneously: ≥200 pooled outer-test trades,
expectancy ≥+0.10R, adjusted bootstrap lower bound >0, profit factor ≥1.50,
drawdown ≤20R, positive expectancy in two thirds of calendar years, positive
after tax, positive with doubled slippage and five-minute delay, better than
equal-count random entries, and Brier score no worse than the constant
base-rate baseline.

Failure means FAIL with November sealed, no artifact, no activation, and no
deployment. A development pass still requires a clean rerun and the separate
sealed-holdout veto before approval. V9 never places orders.
