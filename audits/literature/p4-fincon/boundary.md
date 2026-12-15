# P4 — FinCon: boundary reconstruction

**Status:** pilot boundary, not a verdict.
**Domain:** eight single-asset runs plus two three-stock portfolios, daily decisions.

## B1–B6

| # | Question | Finding | Evidence / reason |
|---|---|---|---|
| B1 | Stated instant at which the information set closes? | **warn** | Daily decisions and daily rebalance are stated; no clock time and no explicit close-to-next-open rule. |
| B2 | Publication time per source class? | **not-stated** | Sources are named (Refinitiv news, EDGAR filings, Zacks, ECC audio), but no per-source publication timestamp or as-of filter is described. |
| B3 | Universe reconstructable as of each decision? | **warn** | Eight single assets are fixed. The 42-stock pool is selected by a stock-selection agent using "over 800 news articles during the combined training and testing periods", a criterion that references the test window; the pool is not listed in the read text. This is a universe-construction warning, not a leakage finding. |
| B4 | Restatements/vintages separated? | **not-stated** | 10-K/10-Q are named; no accession-time rule or restatement handling is described. |
| B5 | Outcome window disjoint from decision? | **warn** | Daily PnL and daily rebalance imply a one-day forward window; the fill price is not stated. |
| B6 | Gross or net, fills, spread, slippage, borrow? | **not-stated** | No fee, slippage, or borrow assumption appears; "cost" refers to communication cost. |

## Context map

| Source class | Named in paper | Publication-time rule | Status |
|---|---|---|---|
| Daily OHLCV | Yahoo Finance | None stated | `warn` |
| News | Refinitiv Real-Time News | None stated | `not-stated` |
| SEC filings | EDGAR, via SEC API | None stated; accession vs period not distinguished | `not-stated` |
| Analyst research | Zacks | None stated | `not-stated` |
| Earnings-call audio | ECC | None stated | `not-stated` |

## Provisional rubric

| Dimension | Score | Reason |
|---|---:|---|
| D1 Decision boundary | 1 | Daily cadence and exact test dates; no instant or publication rule |
| D2 Outcome-window integrity | 1 | Daily PnL implied; no explicit horizon end or fill |
| D3 Cost basis | 0 | No cost model in the read text; the full 30-page PDF appendix has no fee table |
| D4 Inference | 0 | Median of five epochs; no CI, clustering, or null |
| D5 Pretraining handling | 0 | GPT-4-Turbo named; no snapshot or contamination test |
| D6 Reproducibility | 1 | `The-FinAI/FinCon` has a README only; it says code release is delayed because the data agent relies on commercial APIs; data are not released |
| D7 Power | 1 | `n_dates` derivable: ~170 test trading days; no MDES |
| **Total** | **4 / 14** | **Partially auditable** |

Hard gates: D1 = 1, D2 = 1, so the CR/SR statistics are not automatically barred; D3 = 0 means they may not be called net. D5 = 0 blocks any model-specific contamination attribution.

## Permitted sentence

> "FinCon states an exact 2022–2023 train/test split and GPT-4-Turbo at temperature 0.3, but the read text gives no execution instant, cost model, model snapshot, or 42-stock pool; we classify it as partially auditable and make no leakage finding."

## Forbidden sentences

- "FinCon's belief updates leak future information."
- "The reported returns are net."
- "The paper is reproducible" without checking that the promised repo exists.

## Next action

If the repository exists, a boundary-only rebuild is plausible for the single-asset runs: daily bars and news are recoverable in principle. Do not attempt the portfolio task until the 42-stock pool and its membership dates are available; selecting a current pool would import survivorship and break B3.
