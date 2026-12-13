# AlphaLens Spot-Long Protocol V7

**Status:** frozen pre-registration for the user-authorized continuation cycle  
**Frozen:** 2026-12-14 Asia/Kolkata  
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

V7 is a distinct, bounded model-family test after V5 and V6. It preserves the
same verified development data, causal V3 features, V5 target-before-stop
labels, exact 1-minute execution, Amendment 1 gap policy, costs, delays, tax,
walk-forward windows, and all approval gates. It tests only a fixed,
regularized extremely-randomized-tree classifier, which can represent
non-linear interactions that the V5/V6 linear and histogram models may miss.

## Fixed candidate grid

- model: `ExtraTreesClassifier(n_estimators=100, max_depth=8,
  min_samples_leaf=100, max_features="sqrt", class_weight="balanced_subsample",
  random_state=20261214, n_jobs=4)`;
- stop distance: `2.0`, `3.0`, or `4.0` ATR14;
- target distance: `1.5R`, `2.0R`, or `2.5R`;
- horizon: `48` or `288` five-minute candles;
- probability threshold: `0.35`, `0.40`, `0.45`, `0.50`, `0.55`, or `0.60`.

There are 108 fixed candidates and the one-sided weekly-block bootstrap level
is `0.05 / 108`. No threshold, feature, geometry, or model setting may be
added after results are seen.

## Data, execution, and walk-forward

Use January 2021 through October 2026 only. November 2026 must not be read,
downloaded, summarized, plotted, or used. Preserve the recorded data-quality
hashes and Amendment 1 source-gap treatment. Use completed 5-minute candles,
next 1-minute entry, exact 1-minute target-before-stop labels, stop-first
same-candle handling, conservative gap fills, `0.30%` normal round-trip cost,
`0.40%` doubled-slippage cost, the `0.75R` cost ceiling, the `0.10R`
cost-aware expected-value floor, one open signal, and a five-minute delayed
report.

For each existing 24-month train / 6-month test window, reserve the most recent
six training months for selection. Fit only on the earlier segment, require at
least 30 selection trades and positive after-tax selection total, then select
by selection expectancy, drawdown, log loss, and candidate ID. Refit the
selected candidate on the purged full training window and test it once.

## Approval and release

The candidate must simultaneously pass every existing gate: at least 200
pooled test trades, expectancy ≥ `+0.10R`, adjusted bootstrap lower bound > 0,
profit factor ≥ `1.50`, drawdown ≤ `20R`, positive expectancy in two thirds of
calendar years, positive after tax, positive with doubled slippage and a
five-minute delay, better than equal-count random entries, and Brier score no
worse than the constant base-rate baseline.

If no candidate passes, report FAIL and keep the model unavailable. A passing
development result still requires a clean rerun and the separate sealed
November veto before any artifact can be approved. V7 cannot activate,
deploy, or place trades.
