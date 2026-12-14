# AlphaLens Autonomous Research Decisions

## 2026-12-11 — Autonomous guide execution

- Locked the guide's scope: BTCUSDT spot, long-only, advisory-only, completed
  5-minute signals, one open signal, no AWS during research.
- Preserved the November 2026 holdout and did not inspect its contents.
- Kept `spot_long_hypothesis_v1` unchanged after its documented failure.
- Acquired Binance public 1-minute and 5-minute development archives for
  January 2021 through October 2026.
- Treated any missing 1-minute or 5-minute candle inside a downloaded archive
  as a data-quality failure rather than filling, interpolating, or silently
  dropping the interval.
- Stopped before V2 protocol freezing and strategy backtesting because the
  guide explicitly requires an inconclusive report when research data fails
  quality checks.
- Did not use AWS, exchange credentials, order integration, deployment, or
  real money.

## 2026-12-11 — Amendment 1 resumed Phase 2 and completed development run

- Read Amendment 1 and kept November 2026 sealed. No November archive or
  timestamp was read by the development runner.
- Cross-checked all seven 1-minute gaps and their corresponding 5-minute gaps
  against Binance spot REST. All were absent from REST and were treated as
  source outages; no candles were filled, interpolated, substituted, or
  skipped by future-aware logic.
- Recorded the gap policy in the frozen `SPOT_LONG_PROTOCOL_V2.md` and
  committed it before the V2 result.
- Executed all 24 pre-registered variants in the chronological 24-month-train
  / 6-month-test walk-forward. No family passed the acceptance gate.
- Ran six focused guard/execution tests and a byte-identical clean rerun.
- Did not open the holdout, deploy, activate a model, connect an exchange, or
  place an order. Research stops with a well-evidenced development FAIL.

## 2026-12-11 — V3 directional-probability cycle

- Started a new pre-registered cycle rather than retuning V2 after its result.
- Evaluated six causal multi-horizon candidates: logistic regression and
  histogram gradient boosting at 1-hour, 4-hour, and 24-hour horizons.
- Used a fixed 0.60 probability threshold for abstention and retained all V2
  execution, cost, delay, tax, and drawdown rules.
- The logistic candidate produced positive preliminary economics on 23 test
  trades, but failed the mandatory 200-trade evidence requirement. The
  gradient-boosting candidate produced only 2 test trades.
- A clean V3 rerun was byte-identical. November stayed sealed and no candidate
  was promoted or deployed.

## 2026-12-11 — V4 fresh validation

- Pre-registered a fresh evaluation on July–October 2026, which had not been
  used by V2 or V3; November remained protected.
- Tested all nine fixed logistic probability candidates across three horizons
  and thresholds 0.50, 0.55, and 0.60.
- All nine produced zero executable trades after the real entry, cost, and
  one-open-signal rules. No candidate was eligible for holdout access.

## 2026-12-11 — Final reporting boundary

- V3 and V4 are explicitly classified as exploratory work outside the
  guide-defined V2 run; neither is an approval or production artifact.
- Added a V2-only selected-test-path filter-rejection audit. The dominant
  rejection was the fixed cost gate: 671 of 678 processed signal candidates;
  seven trades executed.
- Stopped all further research-version execution. November remains sealed and
  nothing is deployed.

## 2026-12-13 — Separate short-side track

- Added and froze a separate mirrored short protocol; long-side results were
  not changed.
- Tested mirrored trend pullback, volatility breakout, and sweep-reversal
  families under the same costs, delays, and acceptance gates.
- Trend and sweep produced no executable test trades; volatility breakout
  produced two losing trades. No short candidate passed.
- Kept the product signals-only. No margin/futures venue, exchange key, order
  path, short signal, or deployment was activated. November stayed sealed.

## 2026-12-13 — Intraday trading reference

- Added `research/INTRADAY_TRADING_REFERENCE.md` as an engineering reference
  for candle semantics, long/short direction, execution costs, sizing, model
  validation, alerts, and fail-closed operation.
- The reference explicitly preserves the five-minute chart interval as an
  observation interval rather than a five-minute target deadline.
- It does not claim permanent model training or trading expertise, and it does
  not change any acceptance gate, reopen November, approve a model, or enable
  exchange execution.

## 2026-12-13 — V5 authorized research cycle

- Preserved V2, V3, V4, and the separate short-track results; no prior report
  was rewritten.
- Froze `SPOT_LONG_PROTOCOL_V5.md` before execution. V5 evaluated 144 fixed
  candidates using the causal feature set, target-before-stop labels, realistic
  costs, five-minute delay, tax, walk-forward selection, bootstrap uncertainty,
  an equal-count random baseline, and calibration.
- Used only January 2021 through October 2026 development data. November 2026
  remained sealed and was not read, downloaded, summarized, or used.
- The strongest gradient-boosting candidate had 21 trades and positive raw
  expectancy, but failed the 200-trade minimum, bootstrap lower-bound,
  equal-count random, and calibration gates. Logistic regression also failed
  the economic and evidence gates.
- No candidate was approved. No artifact was packaged, registered, activated,
  deployed, or connected to exchange execution. Runtime remains fail-closed.

## 2026-12-14 — V6–V9 authorized continuation cycles

- Continued only after explicit owner authorization, while preserving every
  prior result and the unchanged approval gates.
- V6 expanded the fixed threshold grid and tested an unweighted logistic
  baseline; it left the same 21-trade HGB path as the strongest result and
  produced no eligible logistic candidate.
- V7 tested a fixed ExtraTrees family: 37 trades, -0.056R expectancy, 0.907
  profit factor, and negative after-tax and doubled-slippage results.
- V8 tested a fixed regularized XGBoost family: 10 trades, -0.159R expectancy,
  0.759 profit factor, and negative after-tax and doubled-slippage results.
- V9 applied chronological Platt calibration to HGB probabilities; no eligible
  candidate survived selection.
- No candidate passed. November remained sealed, no model artifact was
  packaged or activated, and no deployment or exchange execution occurred.
- Further unbounded algorithm or threshold additions would be algorithm
  shopping rather than valid confirmation of a model; the current evidence is
  recorded as FAIL.

## 2026-12-14 — V10 coverage diagnostic

- Tested the original-guide selection behavior without the extra requirement
  that the selection block be profitable, while leaving every outer approval
  gate unchanged.
- V10 produced 228 pooled trades, proving that low trade count was not the
  underlying blocker. It returned -0.316R expectancy, 0.650 profit factor,
  -113.832R after-tax total, and 81.3R drawdown.
- The development evidence therefore indicates a missing underlying edge, not
  a software, calibration, or fold-coverage problem. No model was approved;
  November remains sealed and runtime remains fail-closed.

## 2026-12-14 — V11 bounded edge discovery

- Froze `SPOT_LONG_PROTOCOL_V11.md` before execution and used only real Binance
  spot OHLCV archives from January 2021 through October 2026. November stayed
  sealed.
- Added and tested causal candle anatomy, volatility regime, trend structure,
  support/resistance, breakout/retest, failed-breakout, and volume groups in a
  fixed ablation sequence.
- Used real one-minute candles for entry and barrier resolution with the same
  costs, doubled-slippage stress, five-minute delay, and one-open-signal rule.
- All validation families failed: the least-negative family was still
  -0.4543R expectancy with 57 trades and 28.44R drawdown; the failed-breakout
  reversal family produced zero executable trades.
- No historical spread, trade-flow, or order-book archive was present. Those
  inputs were marked unavailable rather than synthesized.
- No artifact was approved, packaged, activated, deployed, or connected to an
  exchange. The webapp now exposes this research-gate state directly while
  continuing to show no predictive signals.
