# P5 — FinBen: boundary reconstruction

**Status:** pilot boundary, not a verdict.

## B1–B6

| # | Question | Finding | Reason |
|---|---|---|---|
| B1 | Stated instant at which the information set closes? | **not-stated** | No common decision instant across 24 tasks; per-dataset splits only. |
| B2 | Publication time per source class? | **not-stated** | Test-set publication dates and news/filing timestamps are not given per task in the read text. |
| B3 | Universe reconstructable as of each decision? | **n/a / not-stated** | Benchmark tasks, not one universe. FinTrade is 10 stocks over one year. |
| B4 | Restatements/vintages separated? | **n/a** | Mostly static NLP tasks; no revision model. |
| B5 | Outcome window disjoint? | **not-stated** | Per-task metrics; FinTrade's trade horizon is not specified in the read text. |
| B6 | Cost basis? | **not-stated** | FinTrade reports CR/SR, so a cost model is applicable; none is stated in the read text. |

## Provisional rubric

| Dimension | Score | Reason |
|---|---:|---|
| D1 Decision boundary | 0 | No common instant; per-dataset splits |
| D2 Outcome-window integrity | 0 | No explicit horizon for the trading task; per-task metrics |
| D3 Cost basis | 0 | Not stated |
| D4 Inference | 1 | Benchmark metrics, with 95% confidence intervals for the trading table; no date-cluster inference |
| D5 Pretraining handling | 0 | Model versions/cutoffs not specified per result |
| D6 Reproducibility | 1 | Code public; a fake sample only, actual FinTrade inputs are private/keyed (Refinitiv, SEC API, Alpaca); prompts/versions not pinned |
| D7 Power | 0 | No common `n_dates`; benchmark, not a panel |
| **Total** | **2 / 14** | **Unauditable at run level** |

> Adversarial-review correction: D6 was 2 because data and code are released. The rubric gives 2 only when prompts/versions are also pinned; they are not. Total fell from 3 to 2; the band is unchanged.

Hard gates: D1=0 and D2=0, so no performance statistic is reportable as a point-in-time trading result. D6=1 does not override the temporal gates.

## Permitted sentence

> "FinBen is a benchmark with released data and code, but it has no common decision instant or per-task publication timeline in the read text; we classify it as unauditable at run level and make no leakage finding."

## Forbidden sentences

- "FinBen is contaminated."
- "GPT-4's stock-trading score is look-ahead."
- "The benchmark is invalid."

## Next action

Dataset-level provenance only: pick one task (FinTrade), obtain its split date and model cutoffs, and audit that dataset. Do not replay the benchmark as a portfolio.
