# AlphaLens model-approval gate

**Status: NOT APPROVED — keep signal generation disabled**  
**Scope:** BTCUSDT spot, long-only, advisory-only, completed 5-minute candles  
**Holdout:** November 2026 remains sealed

## Decision

No predictive artifact is eligible for activation. The runtime must remain
fail-closed with `UNAVAILABLE_WITHOUT_APPROVED_ARTIFACT` and must not display
signals from an unapproved candidate.

This is a successful gate decision, not a missing dashboard feature: the live
collector and persistence path may run while prediction remains disabled.

## Evidence checked

| Track | Result | Blocking evidence |
|---|---|---|
| Guide-defined V2 long families | FAIL | Trend pullback: 0 trades; volatility breakout: 0 trades; sweep reversal: 7 trades, -0.1814R expectancy, 0.7263 profit factor, negative bootstrap lower bound, negative after-tax result, and negative 5-minute-delay result |
| V3 logistic exploratory candidate | NOT APPROVABLE | 23 trades; it met the other recorded gates but failed the mandatory 200-trade minimum |
| V3 gradient-boosting exploratory candidate | NOT APPROVABLE | 2 trades; failed the mandatory 200-trade minimum |
| V4 exploratory candidates | FAIL | 0 executable trades for every candidate |
| Short-side exploratory track | FAIL | No eligible family; the only executed family had 2 losing trades and -1.1490R expectancy |

The strongest exploratory result is therefore evidence for continued
evaluation only, not evidence for production approval. It was run outside the
guide and remains disabled.

## Required gates before approval

An artifact can be approved only after a newly frozen, pre-registered
evaluation supplies at least 200 eligible test trades and simultaneously
passes every existing gate: positive net expectancy, positive one-sided block
bootstrap lower bound, profit factor at least 1.50, drawdown at most 20R,
positive calendar-year coverage, positive after-tax result, positive result
with doubled slippage, and positive result after a 5-minute entry delay.

No gate has been weakened, and no result has been taken from the sealed
November holdout.

## Runtime state

The private BTCUSDT/5m collector is running from Binance public market data
with completed-candle processing, persistence available, trading disabled,
and no approved artifact loaded. The corrected runtime checkpoint is
integrity-bound to the SHA-256 identity of the local source contract. This
collector is for forward evidence and health monitoring; it is not a trading
engine and does not create signals while this gate is closed.

## Next eligible action

The owner-authorized V5–V10 continuation cycles were executed. None produced
an eligible candidate. V10 deliberately removed only the extra fold-abstention
rule and produced 228 trades, but failed the economic, bootstrap, drawdown,
random-baseline, and calibration gates. This confirms that the current blocker
is missing trading edge, not insufficient trade count. Keep the model
unavailable, keep November sealed, and do not deploy or paper-present signals
as if they were approved.

## V11 edge-discovery result

The bounded V11 protocol added causal candle anatomy, volatility-regime, trend,
support/resistance, breakout/retest, failed-breakout, and volume groups and ran
them on real January 2021–October 2026 OHLCV with real one-minute execution
data. It failed on the 2025–October 2026 validation window: all tested families
had negative expectancy and failed the economic/risk gates. Historical
spread/trade/order-book data was unavailable and was not fabricated or used.
The detailed report is `research/V11_EDGE_DISCOVERY_REPORT.md` and the raw
evidence is `research/autonomous_v2/results/edge_discovery_v11_result.json`.
