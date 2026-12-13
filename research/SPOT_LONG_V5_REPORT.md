# AlphaLens V5 research report

**Run date:** 2026-12-13  
**Decision:** FAIL — no candidate approved  
**Scope:** BTCUSDT Binance spot, long-only, advisory-only, completed 5-minute candles

## What was tested

V5 was a newly authorized, pre-registered development protocol. It preserved
the existing causal feature set and data-quality policy, but changed the label
to the actual trading question: whether the target is reached before the stop.
It evaluated 144 fixed candidates across logistic regression and histogram
gradient boosting, with ATR-based stops and targets, 48- or 288-bar horizons,
probability thresholds, fees, slippage, five-minute entry delay, tax, walk-forward
selection, bootstrap uncertainty, an equal-count random baseline, and
calibration against a constant base-rate predictor.

The development data covered January 2021 through October 2026. November 2026
was not read, downloaded, summarized, or used. No model artifact was packaged,
registered, activated, or deployed.

## Results

The strongest V5 family was histogram gradient boosting. Its selected
configuration was `hist_gradient_boosting.s3.t1.5.h288.p0.55` and produced 21
test trades:

| Measure | Result | Gate |
|---|---:|---:|
| Net expectancy | +0.248R | PASS (required ≥ +0.10R) |
| Profit factor | 1.505 | PASS (required ≥ 1.50) |
| After-tax total | +0.368R | PASS |
| Five-minute delay | +0.284R expectancy | PASS |
| Doubled slippage | positive | PASS |
| Maximum drawdown | 4.06R | PASS (≤ 20R) |
| Trades | 21 | **FAIL** (required ≥ 200) |
| Bootstrap lower bound | −0.829R | **FAIL** |
| Equal-count random comparison | not better | **FAIL** |
| Calibration | worse than constant baseline | **FAIL** |

Logistic regression produced 13 trades with −0.021R expectancy, 0.961 profit
factor, negative after-tax result, negative five-minute-delay result, and
negative doubled-slippage result. It failed the economic and evidence gates.

Because every acceptance gate must pass simultaneously, the positive-looking
gradient-boosting numbers are insufficient evidence and are not a trading
signal source.

## Final state

- **Approved model:** none.
- **Runtime:** keep fail-closed with no predictive artifact loaded.
- **November holdout:** sealed.
- **Deployment:** none.
- **Exchange execution:** none; AlphaLens remains signals-only.
- **Prior V2, V3, V4, and short-track results:** preserved unchanged.

This result is a valid research outcome, not a failed software build. The
current evidence does not justify calling any AlphaLens model reliable or
using it with real money.

## Reproducibility

- Frozen protocol: `SPOT_LONG_PROTOCOL_V5.md`
- Runner: `backend/scripts/autonomous_research_v5.py`
- Result JSON: `research/autonomous_v2/results/spot_long_protocol_v5_result.json`
- Protocol SHA-256: `762f870e2b96b937bf39a7623addeebd2986fb80a90b497e4bc7dd8d5283614c`
- Result JSON SHA-256: `73fcfce14d291ca1f24424dd207490abd463d8762830e897d1c51b83959d20ab`
