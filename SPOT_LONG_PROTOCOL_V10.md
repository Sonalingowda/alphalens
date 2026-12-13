# AlphaLens Spot-Long Protocol V10

**Status:** frozen pre-registration for the user-authorized continuation cycle  
**Frozen:** 2026-12-14 Asia/Kolkata  
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

V10 preserves V5/V6’s target-before-stop HGB research and every approval gate,
but corrects one selection-policy issue: earlier cycles abstained an entire
outer fold whenever no candidate had positive selection economics. The original
guide says to choose the best fixed variant on the prior training period and
judge it on the next test period; it does not require positive selection
economics. V10 therefore always selects the best candidate with at least 30
resolved selection trades. This increases evidence coverage without weakening
any outer-test pass criterion.

## Fixed grid and execution

Use the frozen V5 histogram-gradient-boosting configuration with:

- stop distance `2.0`, `3.0`, or `4.0` ATR14;
- target distance `1.5R`, `2.0R`, or `2.5R`;
- horizon `48` or `288` five-minute candles;
- probability threshold `0.35`, `0.40`, `0.45`, `0.50`, `0.55`, or `0.60`.

There are 108 fixed candidates; the bootstrap level is `0.05 / 108`. Use the
same causal V3 feature matrix, exact 1-minute target-before-stop labels,
completed 5-minute signals, next 1-minute entry, stop-first same-candle rule,
Amendment 1 gap handling, `0.30%` normal cost, `0.40%` doubled slippage,
`0.75R` cost ceiling, `0.10R` expected-value floor, one open signal, and
five-minute delay report.

## Data, selection, and holdout

Use January 2021 through October 2026 only. November 2026 must not be read,
downloaded, summarized, or plotted. For each existing 24-month train / 6-month
test window, fit candidates on the earlier training segment and evaluate their
selection-period net expectancy. Require at least 30 resolved selection trades,
then select the highest selection expectancy, lower drawdown, lower log loss,
and candidate ID, even if the selection expectancy is negative. Refit on the
purged full training window and test once on the outer six-month period.

## Approval gates

All unchanged gates must pass simultaneously on pooled outer-test trades:
at least 200 trades, expectancy ≥+0.10R, adjusted bootstrap lower bound >0,
profit factor ≥1.50, drawdown ≤20R, positive expectancy in two thirds of
calendar years, positive after tax, positive with doubled slippage and a
five-minute delay, better than equal-count random entries, and Brier score no
worse than the constant base-rate baseline.

If no candidate passes, report FAIL and keep November sealed, the artifact
unapproved, and runtime fail-closed. A development pass still requires a clean
rerun and the separate sealed-holdout veto. V10 never places orders.
