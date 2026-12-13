# AlphaLens Autonomous Research Final Report

## FAIL — no production candidate

Amendment 1 was read and applied. Phase 2 was resumed and the complete
guide-defined V2 development run finished. No candidate satisfied the
predeclared acceptance criteria, so the run correctly stopped without opening
November 2026. This is a research failure, not a deployment approval.

V3 and V4 below are exploratory analyses performed outside the guide-defined
V2 run. They are reported for transparency only and are not guide results,
approvals, or production candidates.

The scope remained BTCUSDT spot, long-only, advisory-only, completed 5-minute
candles, one open signal, and no AWS or exchange execution during research.

## Data and Amendment 1

- Development data: Binance BTCUSDT spot, January 2021 through October 2026.
- 70 monthly 1-minute archives: 3,066,127 rows.
- 70 monthly 5-minute archives: 613,227 rows.
- Seven 1-minute continuity gaps totaling 1,073 missing candles, or 0.0350%.
- Every gap and corresponding 5-minute gap was absent from the Binance spot
  REST cross-check, so each was recorded as a source outage.
- No filling, interpolation, cross-exchange substitution, or future-aware
  skipping was used.
- The 1-minute gap rate stayed below Amendment 1's 0.5% inconclusive threshold.
- The development loader rejected timestamps on or after
  `2026-11-01T00:00:00Z`; `protected_holdout_accessed` is `false`.

Evidence hashes are bound in the frozen protocol:

- `data_quality.json`: `e8f1f64be4fc53b6bff83e3440888cdc243841cfebb06b4d5f74d98455fdffab`
- `gap_crosscheck.json`: `4fd2993758e33810c4996efa53c470d160d9cf843770b21a25adcc7b29a35083`
- frozen protocol commit: `f66d29ac71dc0cb77ff3f1b0e21ede0d17f33387`

## V1 diagnosis retained unchanged

| Diagnostic | Result |
|---|---:|
| Completed trades | 3,359 |
| Gross expectancy | `+0.0048R` |
| Net expectancy | `-0.5940R` |
| Mean cost | `0.5988R` per trade |
| Target / stop / timeout | `6.28% / 18.82% / 74.90%` |
| Profit factor | `0.1785` |
| Maximum drawdown | `1,995.33R` |

V1 was not activated, tuned, or replaced by the new run.

## V2 execution

All 24 pre-registered variants were evaluated with chronological 24-month
training and 6-month test windows. Selection used only preceding training data;
only selected test-window trades entered pooled metrics.

| Family | Test trades | Net expectancy | Profit factor | Max drawdown | Bootstrap lower bound | Result |
|---|---:|---:|---:|---:|---:|---|
| Trend pullback | 0 | N/A | N/A | 0.00R | N/A | FAIL |
| Volatility breakout | 0 | N/A | N/A | 0.00R | N/A | FAIL |
| Sweep reversal | 7 | `-0.1814R` | `0.7263` | `3.47R` | `-1.1589R` | FAIL |

The only selected sweep variants were SR06 in the first test fold, SR04 in
the next two folds, and none in the remaining folds. The trend-pullback and
volatility-breakout families never reached the minimum 30-training-trade
selection threshold.

The sweep family also failed the robustness checks: after-tax total
`-2.3214R`, 5-minute-delay total `-3.4878R`, and positive expectancy in only
half of the calendar years represented. Its doubled-slippage scenario was
positive, but that does not override the failed mandatory criteria.

### Acceptance gate

No family reached the required 200 trades, +0.10R expectancy, positive
adjusted bootstrap lower bound, 1.50 profit factor, two-thirds positive years,
positive after-tax result, and positive 5-minute-delay result together.
Therefore no family was eligible to open the November veto holdout.

### V2 filter-rejection audit

These counts replay the **selected walk-forward V2 test path only**. They use
the first blocking reason for each selected test-window candle; they are not a
count of every possible rejection across all 24 variants.

| V2 filter | Rejected / passed |
|---|---:|
| ATR unavailable | 14 rejected |
| Lookback not rebuilt after a gap | 562 rejected |
| Sweep-low condition not met | 154,457 rejected |
| Recovery confirmation not met | 787 rejected |
| Signal rule passed | 678 candidates |
| Cost gate (`>0.20R`) | 671 rejected |
| One-open-signal suppression | 1 additionally suppressed |
| Executed trades | 7 |

The execution bottleneck is therefore explicit: 671 of 678 processed V2
signal candidates were rejected because estimated round-trip cost exceeded the
fixed 0.20R limit. The one-open-signal count is additional: it occurred while
an accepted trade was already open and is not part of the 678 processed
candidates. The full audit is in `v2_filter_rejections.json`.

## Exploratory V3 — outside the guide

V3 was a genuinely different, pre-registered approach rather than a retune of
V2. It trained causal multi-horizon probability models with a fixed 0.60
abstention threshold and evaluated them under the same walk-forward and
execution rules.

| Candidate family | Test trades | Net expectancy | Profit factor | Bootstrap lower bound | Result |
|---|---:|---:|---:|---:|---|
| Logistic probability | 23 | `+0.6139R` | `2.3417` | `+0.1173R` | FAIL: fewer than 200 trades |
| Histogram gradient boosting | 2 | `+0.3236R` | `1.5485` | `+0.3236R` | FAIL: fewer than 200 trades |

The logistic candidate also remained positive after tax (`+6.4311R` total),
under doubled slippage (`+1.8484R`), and with a five-minute delay (`+9.2519R`).
That is encouraging but not sufficient: 23 observations can be luck, and the
predeclared minimum is 200 trades. The gradient-boosting result is even less
informative at two trades. Neither candidate was eligible for the November
veto evaluation or production promotion.

The V3 result reproduced byte-for-byte in a clean rerun with SHA-256
`e3c9007bb7ee427948990c0c658d6eebdcf7c5afd6ade0f685e63bb90e329c81`.

## Exploratory V4 — outside the guide

To test whether V3's problem was merely an overly strict abstention threshold,
I pre-registered a fresh evaluation on July–October 2026. This period had not
been used by V2 or V3. Nine logistic candidates were tested: three horizons
combined with thresholds 0.50, 0.55, and 0.60.

All nine produced **zero executable trades** after applying the real entry,
cost gate, one-open-signal rule, and 24-hour exit rules. Therefore none could
pass the 200-trade minimum, and November was not opened.

## Short-side track — separate result

The screenshot-style lower target was handled as a separate short-only
research track. It was not mixed into the long-side model and it did not alter
the signals-only product boundary. A lower target than entry requires a
short-capable venue such as margin or futures; ordinary spot cannot open that
position.

| Short family | Test trades | Net expectancy | Profit factor | Result |
|---|---:|---:|---:|---|
| Mirrored trend pullback | 0 | N/A | N/A | FAIL: no executable trades |
| Mirrored volatility breakout | 2 | `-1.1490R` | `0.0000` | FAIL |
| Mirrored sweep reversal | 0 | N/A | N/A | FAIL: no executable trades |

No short candidate passed the acceptance criteria. The November holdout was
not opened, no short-capable exchange was connected, and no short signal was
activated or deployed.

## Independent checks

- Six focused tests passed: holdout boundary protection, same-candle
  stop-first handling, source-gap worse-fill handling, cost gate, and causal
  indicator checks.
- A clean rerun produced a byte-identical result file with SHA-256
  `48b629e6b64ecac91bbfe685b41adff1c05309cce44e396a01480b9c3757eb43`.
- Baselines were recorded. Buy-and-hold was positive after the assumed
  round-trip cost in five of seven development folds and negative in two; it
  is not a directly comparable signal strategy. A deterministic random-long
  baseline produced six trades and `+1.3213R` expectancy in the sweep-sized
  sample, which is too small to establish an edge and reinforces why the
  predeclared 200-trade gate is necessary.

## Final boundary

AlphaLens is not trade-ready and no predictive artifact is approved. The
November holdout remains sealed. No deployment, AWS spend, exchange key,
paper-trading clock, or real-money order was started. No further research
versions were run after this audit. V3 and V4 must not be used to justify
trading or represented as guide-compliant approvals.

The intraday operating reference is documented in
`research/INTRADAY_TRADING_REFERENCE.md`. It records the product boundary,
five-minute candle semantics, long/short mechanics, entry/stop/target/expiry
rules, spread/fee/slippage treatment, position sizing, causal validation,
alerts, and fail-closed live operation. It is guidance for future engineering,
not evidence of a profitable strategy and not a model approval.

## Evidence artifacts

- `SPOT_LONG_PROTOCOL_V2.md`
- `research/autonomous_v2/results/spot_long_protocol_v2_result.json`
- `research/autonomous_v2/results/data_quality.json`
- `research/autonomous_v2/results/gap_crosscheck.json`
- `research/autonomous_v2/results/v2_filter_rejections.json`
- `research/autonomous_v2/results/phase4_baselines.json`
- `SPOT_LONG_PROTOCOL_V3.md`
- `research/autonomous_v2/results/spot_long_protocol_v3_result.json`
- `backend/scripts/autonomous_research_v3.py`
- `SPOT_LONG_PROTOCOL_V4.md`
- `research/autonomous_v2/results/spot_long_protocol_v4_result.json`
- `backend/scripts/autonomous_research_v4.py`
- `SPOT_SHORT_PROTOCOL_V1.md`
- `research/autonomous_v2/results/spot_short_protocol_v1_result.json`
- `backend/scripts/autonomous_research_short.py`
- `backend/scripts/autonomous_research_v2.py`
- `backend/scripts/autonomous_research_v2_baselines.py`
- `backend/tests/test_autonomous_research_guard.py`
- `backend/tests/test_autonomous_research_v2.py`
- `research/INTRADAY_TRADING_REFERENCE.md`
