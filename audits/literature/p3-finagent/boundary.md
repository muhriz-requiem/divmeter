# P3 — FinAgent: boundary reconstruction

**Status:** pilot boundary, not a verdict.
**Domain:** one asset per run, six runs (five US stocks, ETHUSD), daily decisions.

## B1–B6

| # | Question | Finding | Evidence / reason |
|---|---|---|---|
| B1 | Stated instant at which the information set closes? | **warn** | Decision is daily; the latest-intelligence prompt provides the current day's OHLC "if the day is not closed for trading", so the rendering is ambiguous in both directions. No clock time and no fill rule; the ARR definition `V_T/V_0` has no execution price. |
| B2 | Publication time per source class? | **not-stated** | News is "daily"; no publication timestamps. Price is day-level OHLCV; the bar's close is a period fact, not a publication time. |
| B3 | Universe reconstructable as of each decision? | **pass / n/a** | Each run is a single named asset; there is no index membership to reconstruct. Not a portfolio study. |
| B4 | Restatements/vintages separated? | **n/a** | Prices and news only; no fundamentals. |
| B5 | Outcome window disjoint from decision? | **warn** | Daily P&L implies a one-step forward return, but no explicit horizon end or fill price is given. |
| B6 | Gross or net, fills, spread, slippage, borrow? | **not-stated** | No rate in the experimental setup. A commission fee is mentioned only as a component of the cited reward definition. |

## Context map

| Source class | Named in paper | Publication-time rule | Status |
|---|---|---|---|
| Daily OHLCV (AAPL…TSLA, ETHUSD) | Yes, Financial Modeling Prep | Day-level bars; no timestamp | `warn` |
| News | Yes, FMP (Seeking Alpha and others), Bloomberg Technology, CNBC Television | "daily updates"; no timestamp | `not-stated` |
| Kline/trading charts | Yes, generated with pyecharts | Derived from the same daily bars | `n/a` |
| Expert guidance | Yes, Seeking Alpha | Not stated | `U` |
| Fundamentals | No | — | `n/a` |

## Provisional rubric

| Dimension | Score | Reason |
|---|---:|---|
| D1 Decision boundary | 1 | Daily cadence stated; execution instant and publication times not |
| D2 Outcome-window integrity | 1 | Forward daily P&L implied; no explicit horizon end or fill |
| D3 Cost basis | 0 | No commission rate, spread, slippage, or fill assumption in the setup; the full 43-page PDF appendix has no fee table |
| D4 Inference | 0 | Six metrics, no SE/CI, no date-cluster or null distribution |
| D5 Pretraining handling | 0 | GPT-4V named; no version, cutoff, or contamination test |
| D6 Reproducibility | 1 | Prompts and workflow code in appendix; a public implementation exists (`DVampire/FinAgent`, MIT) but the paper does not cite it, the data downloaders need commercial keys, and the model string is not a dated snapshot |
| D7 Power | 1 | `n_dates` derivable: ~150 test trading days per asset; no MDES |
| **Total** | **4 / 14** | **Partially auditable** |

Hard gates: D1 = 1, D2 = 1, so the ARR/SR statistics are not automatically barred; D3 = 0 means none of them may be called net. D5 = 0 and D1 = 1 mean no model-specific contamination attribution is permitted.

## Permitted sentence

> "FinAgent names its six assets and the 2022–2024 window and reports a 92.27% TSLA ARR on a roughly seven-month test split, but the read text does not state the execution instant, a cost model, or the GPT-4V cutoff; we classify it as partially auditable and make no leakage finding."

## Forbidden sentences

- "FinAgent leaks the future."
- "The 92.27% is inflated by look-ahead."
- "The result is net of transaction costs."

## Next action

A full audit would need the execution price rule, a cost rate, the GPT-4V snapshot, and the six per-asset daily return series. Without them, do not rebuild a proxy and attribute the result to the paper. The `n_dates` (~150) is large enough that a boundary-only rebuild would be informative **if** the fill rule were known; it is not.
