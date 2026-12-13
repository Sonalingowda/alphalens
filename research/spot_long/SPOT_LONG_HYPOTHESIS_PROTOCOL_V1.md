# AlphaLens Spot-Long Hypothesis Protocol v1

**Status:** pre-registered development hypothesis; not a production policy
**Locked:** 2026-12-11 Asia/Kolkata
**Scope:** Binance spot BTCUSDT, completed 5-minute candles

## Protected boundary

The final test month is reserved before any development backtest:

- protected period: `2026-11-01T00:00:00Z` through `2026-12-01T00:00:00Z`
- file: `research/spot_long/protected_holdout/BTCUSDT-5m-2026-11.zip`
- SHA-256: `f7ac48c7b863c431e25e80ff51eb0683138bb3ae2afdbc8d7f5c2c69a803033b`
- protected data must not be read by the development runner

Development data is limited to completed monthly Binance spot archives from
January through October 2026. The protected month is not used for feature
choices, thresholds, model choices, or acceptance decisions. It remains
sealed until the development and paper-trading gates pass.

## Hypothesis

After a completed candle, a long-only spot setup may have positive expectancy
when short-term trend, momentum, and price structure agree, provided that the
trade has enough room to cover realistic costs.

This is a hypothesis to test. It is not an approved model, signal guarantee,
or permission to trade.

## Exact signal and execution rules

1. Use only a completed 5-minute candle at timestamp `t`.
2. Features at `t` use candles at or before `t` only.
3. A candidate requires all of:
   - `EMA12(t) > EMA26(t)`;
   - `close(t) > EMA50(t)`; and
   - `RSI14(t) >= 55`.
4. The candidate executes at the next candle open, not at the signal close.
5. If the next open is more than `0.25 * stop_distance` above the signal
   close, the signal is void and is recorded as an invalidated entry.
6. `stop_distance = max(ATR14(t), 0.005 * entry_price)`.
7. Stop: `entry_price - stop_distance`.
8. Target: `entry_price + 2.0 * stop_distance`.
9. Expiry: 12 completed candles after entry (one hour).
10. Only one open position is allowed. New candidates are ignored while a
    position is open and are still counted in the audit log as suppressed.
11. If target and stop are both touched in the same 5-minute candle, the
    primary result counts the stop first. Ambiguous cases are reported.
12. If neither barrier is touched by expiry, exit at the next available
    completed close and classify the result as `TIMEOUT`.

## Cost and accounting assumptions

- spot trading fee: `0.10%` per side;
- adverse slippage: `0.05%` per side;
- all-in round-trip execution assumption: `0.30%` of notional before tax;
- one risk unit `R` equals the entry-to-stop price distance;
- the minimum 0.50% stop distance means the cost-adjusted target must clear
  the all-in execution hurdle; the runner reports the exact break-even win
  rate for the observed stop distances;
- all results must show gross, after execution costs, and a separate tax
  reserve scenario; the tax scenario is not a substitute for advice from an
  Indian chartered accountant.

## Predeclared development pass/fail gates

The development result passes only if every applicable criterion passes:

- at least `100` completed out-of-sample trades;
- at least `180` calendar days represented in development evaluation;
- net expectancy after execution costs at least `+0.15R` per completed trade;
- 95% bootstrap confidence interval lower bound for expectancy greater than
  `0R`;
- profit factor at least `1.20`;
- maximum peak-to-trough drawdown no greater than `10R`;
- no use of the protected month;
- no missing or fabricated candle data; and
- exact rerun reproduces the result hashes.

A failed criterion rejects this hypothesis. It must not be tuned against the
protected month.

## Paper-trading gate

Before any real-money consideration, paper trading must run for at least
`8 continuous calendar weeks` and must include at least `100` completed paper
trades. It must pass the same expectancy, confidence-interval, profit-factor,
drawdown, data-freshness, and signal-integrity gates. Phone notification delay
must be measured; a signal is expired if price has moved beyond the declared
entry-validity distance before acknowledgement.

## Notifications and access

The application remains signal-only. It must not place orders or hold exchange
trading keys. The dashboard may be private device access without an AlphaLens
login. A private notification channel such as Telegram may alert the owner,
but notification delivery and delay are part of paper validation.

## Holdout release rule

The protected month may be opened only after the development report, clean
rerun, and paper-trading gate are complete. It is then evaluated once as a
final untouched test and never used to tune the hypothesis.
