# AlphaLens Spot-Long Protocol V2

**Status:** frozen pre-registration for development research
**Frozen:** 2026-12-11 Asia/Kolkata
**Scope:** Binance BTCUSDT spot, long-only, advisory-only, completed 5-minute candles
**Holdout:** November 2026 remains sealed

## Amendment 1 and data boundary

Amendment 1 permits source gaps only when they are cross-checked against the
Binance spot REST klines endpoint and confirmed absent there. It prohibits
filling, interpolation, cross-exchange substitution, and future-aware skipping.

Development data is January 2021 through October 2026. The quality report is
`research/autonomous_v2/results/data_quality.json` with SHA-256
`e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab`.
The REST cross-check is
`research/autonomous_v2/results/gap_crosscheck.json` with SHA-256
`4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083`.

The seven development gaps total 1,073 missing 1-minute candles out of
3,066,127 (`0.0350%`), below the 0.5% stop threshold. Each was absent from
the public REST cross-check and is treated as a source outage. Any 5-minute or
higher-timeframe bar containing a missing source candle is invalid.

The November holdout is not read by any development runner. No timestamp from
`2026-11-01T00:00:00Z` onward is admissible without an explicit holdout flag.

## Common execution rules

1. A signal is evaluated only after a completed 5-minute candle closes.
2. Features and higher-timeframe bars use only completed candles at or before
   the signal candle.
3. Entry is the next available 1-minute open after the signal close.
4. Manual-delay scenarios use entry at the first 1-minute open at least 1
   minute or 5 minutes after the signal close.
5. A signal is void if entry is more than `0.15 * stop_distance` above the
   signal close.
6. V1 cost assumptions are retained: 0.10% fee per side and 0.05% adverse
   slippage per side. The normal round-trip cost rate is therefore 0.30%.
7. The doubled-slippage scenario keeps fees at 0.10% per side and doubles
   adverse slippage to 0.10% per side. Its round-trip cost rate is 0.40%.
8. Skip a setup when round-trip cost exceeds `0.20R`.
9. Stop and target are evaluated from 1-minute candles. If one candle touches
   both, stop is counted first. A stop gap fills at the worse available price.
10. A trade open when a source gap starts remains open. At the first candle
    after the gap, apply the stop at the worse available price; if that is not
    possible, exit at that open and flag the trade.
11. Indicators are reset after a gap and no new signal is allowed until every
    required lookback has been rebuilt from complete data.
12. Timeout exits occur at market at the end of the configured holding period,
    including costs.
13. Only one open signal is permitted. Candidates while a trade is open are
    recorded as suppressed and cannot become later trades.

## Volatility and trade plan

- ATR is Wilder ATR(14) on completed 5-minute candles.
- `stop_distance = stop_atr * ATR14`.
- Stop is `entry - stop_distance`.
- Target is `entry + target_R * stop_distance`.
- Maximum holding period is 24 hours (`288` five-minute candles).
- A trade is eligible only if its cost gate passes.

## Fixed strategy variants

All variants are declared before the first V2 result. No ML model is used.

### Family 1 — Trend pullback

The 1-hour trend is up when the completed 1-hour EMA fast is above the EMA
slow. On 5-minute candles, at least one low in the pullback window is at or
below the pullback EMA, and the current close is above that EMA and above the
previous candle high.

| Variant | 1h EMA fast/slow | Pullback EMA | Pullback bars | Stop ATR | Target R |
|---|---:|---:|---:|---:|---:|
| TP01 | 20/50 | 20 | 3 | 1.5 | 2.0 |
| TP02 | 20/50 | 20 | 6 | 1.5 | 2.0 |
| TP03 | 20/50 | 50 | 3 | 1.5 | 2.0 |
| TP04 | 20/50 | 50 | 6 | 1.5 | 2.0 |
| TP05 | 24/72 | 20 | 3 | 1.5 | 2.0 |
| TP06 | 24/72 | 20 | 6 | 1.5 | 2.0 |
| TP07 | 24/72 | 50 | 3 | 1.5 | 2.0 |
| TP08 | 24/72 | 50 | 6 | 1.5 | 2.0 |

### Family 2 — Volatility breakout

The setup requires a completed 5-minute close above the high of the previous
range window, current volume above the previous 20-candle average multiplied by
the variant volume factor, and completed 4-hour EMA12 at least EMA26 (4-hour
trend not down).

| Variant | Range bars | Volume factor | Stop ATR | Target R |
|---|---:|---:|---:|---:|
| VB01 | 12 | 1.2 | 1.5 | 2.0 |
| VB02 | 12 | 1.2 | 2.0 | 2.0 |
| VB03 | 12 | 1.5 | 1.5 | 2.0 |
| VB04 | 12 | 1.5 | 2.0 | 2.0 |
| VB05 | 24 | 1.2 | 1.5 | 2.0 |
| VB06 | 24 | 1.2 | 2.0 | 2.0 |
| VB07 | 24 | 1.5 | 1.5 | 2.0 |
| VB08 | 24 | 1.5 | 2.0 | 2.0 |

### Family 3 — Sweep reversal

The completed 5-minute candle makes a low below the prior rolling low and
closes back above that prior low. Variants use the declared lookback, minimum
recovery above the prior low in ATR units, and stop multiplier.

| Variant | Prior-low bars | Recovery above low | Stop ATR | Target R |
|---|---:|---:|---:|---:|
| SR01 | 288 (24h) | 0.00 ATR | 1.5 | 2.0 |
| SR02 | 288 (24h) | 0.00 ATR | 2.0 | 2.0 |
| SR03 | 288 (24h) | 0.25 ATR | 1.5 | 2.0 |
| SR04 | 288 (24h) | 0.25 ATR | 2.0 | 2.0 |
| SR05 | 576 (48h) | 0.00 ATR | 1.5 | 2.0 |
| SR06 | 576 (48h) | 0.00 ATR | 2.0 | 2.0 |
| SR07 | 576 (48h) | 0.25 ATR | 1.5 | 2.0 |
| SR08 | 576 (48h) | 0.25 ATR | 2.0 | 2.0 |

## Walk-forward selection and evaluation

Use full 24-month training windows followed by full 6-month test windows,
rolling by 6 months. The first test window is January–June 2023 and the last
complete test window is January–June 2026. Only trades fully contained within
the test window count in pooled test metrics. Trades crossing a boundary are
purged.

For each family and fold, select the variant with the highest training net
expectancy among variants with at least 30 completed training trades. Ties are
resolved by lower training drawdown, then variant identifier. Only the selected
variant's test-window trades count toward the family result. Every variant's
training and test diagnostics are retained.

The weekly block-bootstrap uses Monday-to-Sunday blocks, seed `20261211`,
5,000 resamples, and a one-sided lower bound with adjusted alpha `0.05 / 24`.

## Acceptance criteria

Every criterion must pass for a family to be eligible:

- at least 200 pooled test trades;
- net expectancy at least `+0.10R`;
- adjusted one-sided bootstrap lower bound above `0R`;
- net profit factor at least `1.50`;
- maximum drawdown no greater than `20R`;
- positive net expectancy in at least two thirds of tested calendar years;
- positive after-tax scenario after reserving 31.2% on every winning trade with
  no loss offset, with surcharge exclusion explicitly flagged;
- positive under doubled slippage; and
- positive with a 5-minute manual entry delay.

If multiple families pass, select the highest lower bound. A failed family is
not retuned after seeing test results.

## Holdout and build boundary

Only a family passing every criterion may open November once. The holdout is a
veto only: fewer than 10 trades is INCONCLUSIVE; otherwise net expectancy below
`-0.10R` or drawdown above `10R` vetoes the family. No tuning is allowed after
opening it. If no family passes, stop and write the final report without
deployment.
