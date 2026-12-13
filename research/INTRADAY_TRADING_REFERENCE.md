# AlphaLens Intraday Trading Reference

**Status:** research and engineering reference, not a trading guarantee
**Scope:** BTCUSDT first; signals only; the human decides whether to trade
**Chart convention:** five-minute candles are the observation interval, not a five-minute target deadline

## 1. What AlphaLens is and is not

AlphaLens is an advisory signal system. It reads completed market data and may
show a qualified opportunity with a direction, entry zone, invalidation/stop,
target, expiry, estimated probability, expected move, costs, and evidence. It
does not place orders, hold exchange keys, size a user's account automatically,
or promise a win rate.

The correct product question is not “can it predict every candle?” It is:

> Does a clearly defined setup, selected without future information, produce a
> positive and sufficiently stable result after realistic costs, execution
> delay, and the user’s chosen venue?

If the answer is not demonstrated, AlphaLens must abstain and show no signal.

## 2. Market and candle mechanics

- A candle contains open, high, low, close, and volume for one interval.
- A five-minute chart means each completed candle summarizes five minutes. It
  does not require the target to be hit within five minutes; a setup can have a
  multi-candle holding horizon with a separate expiry.
- Indicators must use only data available at the signal timestamp. The current
  still-forming candle must not be treated as final.
- Higher-timeframe context (for example 1-hour trend) must be built from the
  last completed higher-timeframe candle, never from a future close.
- A live feed needs freshness, sequence/gap checks, and a REST or archive
  cross-check. If freshness or continuity is outside policy, the system fails
  closed.

## 3. Directions and instruments

### Long

The signal expects the asset to rise. A typical plan is entry near `E`, stop
below `E`, and target above `E`.

### Short

The signal expects the asset to fall. A typical plan is entry near `E`, stop
above `E`, and target below `E`—the kind of opportunity shown in the supplied
TradingView screenshot.

Short research must remain separate from long research. Ordinary spot buying
does not by itself create a short position; shorting requires a venue and
product that support it, with its own fees, borrow/funding, margin, and
liquidation rules. Until that is researched and accepted, AlphaLens may display
short research as disabled rather than pretending it is tradable.

For the current AlphaLens evidence, no long or short predictive artifact is
approved and no signal is activated.

## 4. Entry, stop, target, and expiry

Every signal must define these before its outcome is known:

1. **Entry rule:** exact price or bounded zone, plus the maximum adverse move
   allowed before the signal is void.
2. **Stop/invalidation:** the price or condition that disproves the setup.
3. **Target:** the planned favorable exit; target distance must be meaningful
   relative to volatility and execution costs, not an arbitrary handful of
   points.
4. **Expiry:** a maximum number of candles or a market condition after which
   the setup is no longer valid.
5. **Outcome rule:** target-first, stop-first, or timeout. If the available
   data cannot determine an intra-candle order, use a conservative policy or
   obtain finer data; never choose the favorable side after the fact.

The displayed opportunity should not flip long/short every minute merely
because an unfinished candle moved. Recompute on completed candles, apply a
cooldown and minimum-change rule, and keep each issued signal immutable.

## 5. Execution reality: spread, fees, and slippage

- **Spread** is the gap between the best bid and best ask.
- **Fee** is charged by the venue according to the actual maker/taker tier and
  product.
- **Slippage** is the difference between the expected price and the executed
  price. It tends to worsen in fast or illiquid markets.
- A market order favors immediacy but leaves price uncertain. A limit order
  controls price but may not fill. Conditional orders add triggers but can also
  fail to fill or fill differently than expected. Binance’s order-type guide
  documents these trade-offs: [Binance spot order types](https://www.binance.com/en/support/faq/detail/8a2973eef1de429dbfad38ab878aa3eb).
- Current venue fee schedules must be read at run time or pinned in a dated
  configuration. For example, Binance publishes its spot maker/taker table at
  [Spot Trading Fee Rate](https://www.binance.com/en/fee/trading).

Backtests must model entry and exit fees, spread, an adverse slippage scenario,
and any funding/borrow or withdrawal cost that applies to the chosen product.
The signal is acceptable only if it still meets the declared gate after those
costs.

## 6. Risk and position sizing

Define risk in currency before quantity. If the maximum planned loss is `R`,
the stop distance is `D` per unit, and the reserve for fees/slippage is `C`,
then a conservative quantity is approximately:

```text
quantity <= R / (D + C)
```

The exact formula must include the venue’s lot size, minimum notional, fees,
and whether the stop can gap. Risk limits must be expressed independently of
confidence: a “90%” model score never authorizes unlimited size.

Required controls for any future paper or real-money workflow:

- maximum risk per signal and maximum aggregate open risk;
- maximum daily loss and a kill switch;
- no averaging down by default;
- no leverage unless separately approved and tested;
- explicit handling for gaps, outages, duplicate alerts, and stale prices;
- manual confirmation remains the final trading decision.

## 7. Measuring a setup

Use `R` as the planned stop risk. For each signal, record the immutable
prediction first, then the eventual result:

- direction, symbol, timestamp, model/version, and feature/data snapshot;
- entry, stop, target, expiry, and estimated probability;
- fill assumption or actual paper fill, fees, spread, and slippage;
- whether target or stop came first, or whether it timed out;
- gross P/L, net P/L, and net `R`.

Win rate alone is insufficient. Report net expectancy, profit factor, drawdown,
number of trades, positive/negative calendar periods, calibration, and the
distribution of returns. For a target of `+T` and a stop of `-S`, the simple
pre-cost break-even win rate is `S / (S + T)`; real costs raise it.

## 8. Research discipline AlphaLens must enforce

1. Freeze the protocol and acceptance numbers before inspecting the protected
   test period.
2. Split data chronologically: development/training, validation, and a sealed
   final holdout. November 2026 remains sealed in the current project.
3. Generate features causally and select thresholds only from prior data.
4. Compare against strong simple baselines, including no-trade, buy-and-hold
   where relevant, and a deterministic random or shuffled control.
5. Use walk-forward out-of-sample evaluation, not a random train/test split.
6. Count every candidate and every rejection reason, not only winning signals.
7. Stress costs, delayed entry, worse fills, and data outages.
8. Require enough trades and a confidence interval before promotion. A tiny
   positive sample is an observation, not proof.
9. Re-run from a clean environment and compare hashes/results.
10. Promote only an artifact that passes every predeclared gate. Otherwise keep
    the system abstaining and record the failure honestly.

The current research report follows this rule: the guide-defined long track
and the separate mirrored short track both failed their gates, so no model is
approved or deployed.

## 9. Live signal operation

The live path should be:

```text
market feed -> freshness/gap gate -> completed candle -> features
-> approved model -> probability/calibration/abstention gate
-> cost/risk/duplicate gate -> immutable opportunity record -> phone alert
```

If any gate fails, AlphaLens shows no opportunity and explains the operational
reason locally (for example stale feed or no approved artifact). Alerts must
carry the signal timestamp and expire when the entry zone has moved too far.
The web interface may show all qualifying opportunities over the day, while
overlap and aggregate-risk rules prevent a stream of correlated bets from
quietly exceeding the declared risk.

## 10. Venue-specific notes

Spot, margin, and perpetual futures are different products. Perpetual futures
can charge funding and insufficient margin can affect liquidation; see
[Binance Futures funding rates](https://www.binance.com/en/support/faq/detail/360033525031).
Do not reuse spot backtest results for futures or shorting. Rebuild the data,
cost model, execution rules, and acceptance report for that venue.

Crypto remains high risk. Investor.gov warns that the risk of loss in crypto
asset transactions can be significant: [Crypto Asset-Related Investments](https://www.investor.gov/introduction-investing/investing-basics/investment-products/crypto-asset-related-investments).
This reference is engineering guidance, not financial, tax, or legal advice.

## 11. How this reference is used in AlphaLens

This document is a maintained design reference, not model training data and
not evidence that a strategy works. The executable evidence is the frozen
protocol, scripts, tests, result JSON, and paper-trading records. Future model
work may use these rules to reject invalid signals, but it may not silently
change the acceptance gates or reopen the sealed holdout.
