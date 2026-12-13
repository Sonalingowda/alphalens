# AlphaLens V6–V9 continuation report

**Date:** 2026-12-14  
**Decision:** FAIL — no candidate approved  
**Scope:** BTCUSDT Binance spot, long-only, advisory-only, completed 5-minute candles

The user authorized continued research after V5. Four bounded protocols were
run while preserving the existing acceptance gates, the verified January
2021–October 2026 development boundary, and the sealed November 2026 holdout.
No protocol read, downloaded, plotted, summarized, or used November. No
artifact was packaged, registered, activated, or deployed.

## Results

| Protocol | Family | Trades | Expectancy | Profit factor | After-tax total | Bootstrap lower bound | Decision |
|---|---|---:|---:|---:|---:|---:|---|
| V5 | HGB target-before-stop | 21 | +0.248R | 1.505 | +0.368R | −0.829R | FAIL: evidence, bootstrap, random, calibration |
| V6 | HGB lower-threshold grid | 21 | +0.248R | 1.505 | +0.368R | −0.847R | FAIL: same path remained sparse |
| V6 | Unweighted logistic | 0 | — | — | 0R | — | FAIL: no eligible candidate |
| V7 | ExtraTrees | 37 | −0.056R | 0.907 | −8.445R | −0.652R | FAIL: negative economics |
| V8 | XGBoost | 10 | −0.159R | 0.759 | −3.142R | −1.162R | FAIL: negative economics |
| V9 | Chronologically calibrated HGB | 0 | — | — | 0R | — | FAIL: no eligible candidate |

V6 expanded the abstention thresholds without weakening the cost gate. V7
tested a fixed non-linear tree family. V8 tested a fixed regularized XGBoost
family. V9 calibrated probabilities chronologically before applying the
expected-value gate. None produced evidence that satisfies all gates.

## What this means

This is not a deployment bug. The current development evidence does not show a
stable, calibrated, cost-positive BTCUSDT 5-minute long-only edge under the
specified assumptions. Continuing to add algorithms or thresholds after these
pre-registered failures would be algorithm shopping and would make an apparent
approval scientifically unreliable.

The requested “approved model” therefore does not exist yet. AlphaLens must
remain fail-closed and must not present these exploratory results as signals.

## Preserved safety state

- November 2026 remains sealed.
- The retired Ridge artifact remains retired.
- AlphaLens remains signals-only; no order path or exchange key was used.
- No AWS deployment or public endpoint was created.
- Prior V2, V3, V4, V5, and short-track evidence remains unchanged.

## Reproducibility

- Protocols: `SPOT_LONG_PROTOCOL_V6.md`, `SPOT_LONG_PROTOCOL_V7.md`,
  `SPOT_LONG_PROTOCOL_V8.md`, `SPOT_LONG_PROTOCOL_V9.md`
- Runners: `backend/scripts/autonomous_research_v6.py` through
  `backend/scripts/autonomous_research_v9.py`
- Results: `research/autonomous_v2/results/spot_long_protocol_v6_result.json`
  through `spot_long_protocol_v9_result.json`
- Result hashes:
  - V6 `22cafefb6afeea618131fb63f44ec092093906f1efa3dd4a0067e9ed8f89455a`
  - V7 `1ded78611e8f3fbe25bf1bb158cd860d24e683bbd68ac054118dbf444f25476a`
  - V8 `4c051e94cfab6474fe3056e8421e3aa3f277ffcbaedad214abd070054172ed93`
  - V9 `a5346d75769aa222b3757f7ea50252944e46eae41f8f7c9297a516d99644bc6d`
