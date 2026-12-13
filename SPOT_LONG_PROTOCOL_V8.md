# AlphaLens Spot-Long Protocol V8

**Status:** frozen pre-registration for the user-authorized continuation cycle  
**Frozen:** 2026-12-14 Asia/Kolkata  
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

V8 tests one additional, materially distinct model family after V5–V7: a
regularized XGBoost probability model. V8 preserves the same verified
development data, causal features, target-before-stop labels, exact execution,
Amendment 1 gap handling, costs, delays, tax, walk-forward selection, and every
approval gate. November remains entirely inaccessible.

## Fixed candidate grid

- model: `XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.05,
  min_child_weight=50, subsample=0.80, colsample_bytree=0.80,
  reg_alpha=1, reg_lambda=10, tree_method="hist", random_state=20261214,
  n_jobs=4)`;
- stop distance: `2.0`, `3.0`, or `4.0` ATR14;
- target distance: `1.5R`, `2.0R`, or `2.5R`;
- horizon: `48` or `288` five-minute candles;
- probability threshold: `0.35`, `0.40`, `0.45`, `0.50`, `0.55`, or `0.60`.

There are 108 fixed candidates. The one-sided weekly-block bootstrap level is
`0.05 / 108`. Nothing may be added or tuned after results are observed.

## Data, execution, and walk-forward

Use January 2021 through October 2026 only and reuse the recorded quality and
REST gap hashes. Do not read, download, summarize, or plot November 2026.
Preserve Amendment 1 exactly: no filling, interpolation, substitution, or
future-aware skipping; invalid higher-timeframe bars after gaps; conservative
worse fills for open trades at gaps.

Use completed 5-minute signals, next 1-minute entry, target-before-stop labels
resolved on 1-minute candles, stop-first same-candle handling, normal `0.30%`
round-trip cost, doubled-slippage `0.40%`, `0.75R` cost ceiling, `0.10R`
cost-aware expected-value floor, one open signal, and a five-minute delayed
report.

For each existing 24-month train / 6-month test window, reserve the most recent
six training months for selection. Fit only on the earlier segment; require at
least 30 selection trades and positive after-tax selection total; select by
selection expectancy, drawdown, log loss, and candidate ID. Refit the selected
candidate on the purged full training window and test it once.

## Approval and release

All existing gates must pass simultaneously: ≥200 pooled test trades,
expectancy ≥+0.10R, adjusted bootstrap lower bound >0, profit factor ≥1.50,
drawdown ≤20R, positive expectancy in two thirds of calendar years, positive
after tax, positive under doubled slippage and five-minute delay, better than
equal-count random entries, and Brier score no worse than the constant baseline.

Failure means FAIL with November sealed, no artifact, no activation, and no
deployment. A development pass still requires a clean rerun and the separate
sealed-holdout veto before approval. V8 never places orders.
