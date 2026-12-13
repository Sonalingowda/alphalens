# AlphaLens Spot-Short Protocol V1

**Status:** frozen pre-registration for short-side development research
**Frozen:** 2026-12-13 Asia/Kolkata
**Scope:** Binance BTCUSDT spot short-capable execution model, advisory-only,
completed 5-minute candles
**Holdout:** November 2026 remains sealed

## Purpose and boundary

This is a separate short-opportunity track. It does not activate short signals,
place orders, or change the long-side model. A lower target than entry is valid
only for a short-capable venue such as futures or margin; ordinary spot cannot
open a naked short. The application remains signals-only.

Development data is January 2021 through October 2026. The Amendment 1 source
gap policy, holdout guard, costs, one-open-signal rule, and chronological
walk-forward procedure from `SPOT_LONG_PROTOCOL_V2.md` are binding. November
2026 is not read.

## Mirrored short rules

The 24 V2 variants are mirrored without changing their declared parameter
values:

- Trend pullback: completed 1-hour EMA fast below slow; at least one high in
  the pullback window reaches the pullback EMA; current close is below the EMA
  and below the previous candle low.
- Volatility breakout: completed 5-minute close below the previous range low,
  volume confirmation, and completed 4-hour EMA12 at or below EMA26.
- Sweep reversal: the candle makes a high above the prior rolling high and
  closes back below that high by the declared recovery amount.

For a short signal, entry is the next available 1-minute open, stop is
`entry + stop_atr * ATR14`, and target is
`entry - target_R * stop_distance`. A signal is void if price has already moved
more than `0.15 * stop_distance` below the signal close before entry. Stops,
targets, gaps, same-candle ambiguity, timeout, costs, and manual five-minute
delay are evaluated with the exact short-side mirror of the long protocol.

## Walk-forward and acceptance

Use the seven chronological 24-month-train / 6-month-test windows from V2.
Select only from preceding training data, require at least 30 training trades,
and count only selected test-window trades. Every family must satisfy all
predeclared gates: at least 200 trades, net expectancy at least +0.10R,
adjusted one-sided bootstrap lower bound above 0R, profit factor at least 1.50,
maximum drawdown at most 20R, positive expectancy in at least two thirds of
years, positive after-tax result, positive doubled-slippage result, and
positive five-minute-delay result.

No short candidate may open the November holdout unless every development gate
passes. No candidate may be deployed or treated as a real-money approval from
this development run alone.
