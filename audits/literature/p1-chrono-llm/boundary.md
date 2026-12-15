# P1 — Chronologically Consistent LLMs: boundary reconstruction

**Status:** pilot boundary, not a verdict.

## B1–B6

| # | Question | Finding | Evidence |
|---|---|---|---|
| B1 | Decision instant stated? | **pass** | News window ends 4:00 p.m. EST on day t; portfolio formed from that day's forecasts. |
| B2 | Publication time per source class? | **pass** | Dow Jones Newswire display timestamps, microsecond-level; news is assigned to the t−1→t window. |
| B3 | Universe reconstructable as of each decision? | **warn / U** | CRSP returns; exact universe and eligibility filters are not in the read text. |
| B4 | Restatements/vintages separated? | **n/a** | News/returns, not fundamentals. |
| B5 | Outcome window disjoint? | **pass** | Close-to-close return on t+1, after the 4:00 p.m. t decision. |
| B6 | Cost basis stated? | **not-stated** | No spread, commission, slippage, borrow, or “net” statement in the read text. |

## Provisional rubric

| Dimension | Score | Reason |
|---|---:|---|
| D1 Decision boundary | 2 | 4:00 p.m. EST instant plus microsecond newswire timestamps |
| D2 Outcome-window integrity | 2 | t+1 close-to-close, disjoint from the t decision |
| D3 Cost basis | 0 | No cost model in the read text, and the replication portfolio code (`table08_decile_portfolios.py`) applies no cost term |
| D4 Inference | 1 | Fama–MacBeth/ridge with date-level SEs and Ledoit–Wolf pairwise tests; the embedding variant is chosen by the highest H-L Sharpe over an expanding window, a specification choice on the outcome series; no multiplicity adjustment across the model/vintage grid |
| D5 Pretraining handling | 2 | Chrono checkpoints by year; pairwise Ledoit–Wolf Sharpe-difference tests and a vintage "envelope" contrast reported |
| D6 Reproducibility | 2 | Mendeley replication package `10.17632/s6yt64mrwb.2` (CC BY 4.0, 1,520 files): code, derived series, synthetic stand-ins with identical schemas, model checkpoints, README; Table 8 (Table 7 in arXiv v3) H-L Sharpe 4.80/4.92 re-ran from the shipped series; raw Dow Jones/CRSP not redistributed |
| D7 Power | 1 | ~3,900 trading days, 2008–2023; `n_dates` derivable but no MDES or power table in the read text |
| **Total** | **10 / 14** | **Rebuildable, boundary partial** |

> Rubric correction: an earlier draft scored D7 = 2 because the date count is large. The rubric requires a reported MDES or power table for 2; large `n` alone is D7 = 1. The total fell from 10 to 9. A later check of the Mendeley supplement raised D6 from 1 to 2 (code, derived data, synthetic stand-ins, checkpoints), so the total is **10**. The two corrections are independent; neither changes the band.

Hard gates: D1=2 and D2=2, so a performance statistic is reportable **with the cost caveat**. D3=0 means the Sharpe ratios cannot be called net. D6=2 means the paper's tables and figures can be reproduced from the shipped derived series; it does not mean the raw newswire/CRSP context can be rebuilt without licences.

## What a full audit would need

1. Cost treatment and execution assumptions; whether 4.80/4.92 is gross.
2. Universe definition and CRSP filters.
3. Per-checkpoint training cutoffs and data composition.
4. Code/prompt availability and the exact portfolio construction.
5. A live vintage check of the newswire timestamps.

## Permitted sentence

> "P1 has an unusually clean temporal boundary—a 4:00 p.m. EST newswire cutoff and a t+1 close-to-close outcome—but the read text does not state a cost model; the reported Sharpe ratios should be treated as gross until that is verified."

## Forbidden sentences

- "P1 leaks the future."
- "The 4.80 Sharpe is net."
- "The paper is reproducible" without code/data access.
