# P5 — FinBen: intake

**Status:** pilot intake only. No leakage finding.
**Paper:** Qianqian Xie, Weiguang Han, Zhengyu Chen, Ruoyu Xiang, et al., "FinBen: A Holistic Financial Benchmark for Large Language Models."
**Identifier:** OpenReview `loDHZstVP6` (NeurIPS 2024 Datasets & Benchmarks); arXiv `2402.12659`.
**Version read:** arXiv HTML `2402.12659v2`, retrieved 2026-12-14.
**Access:** public arXiv HTML. No PDF committed.

## Abstract claims `[V]`

> "36 datasets spanning 24 financial tasks, covering seven critical aspects... the first evaluation of stock trading... evaluation of 15 representative LLMs."

> "GPT-4 excels in IE and stock trading, while Gemini is better at text generation and forecasting."

## Claims selected

| id | claim | locator | status |
|---|---|---|---|
| P5-C1 | 36 datasets, 24 tasks, 7 aspects | abstract; Table 1 | `V` |
| P5-C2 | 15 LLMs evaluated | abstract | `V` count, `U` versions/cutoffs |
| P5-C3 | GPT-4 strong on IE and stock trading | abstract; results | `V` claim, `U` exact statistic |
| P5-C4 | FinTrade: 10 stocks, one year, historical prices + news + sentiment | §3/Table 2 | `V` |
| P5-C5 | "We use only test data for evaluation" | Table 2 note | `V` note, `U` per-dataset construction |

## Why this is a different audit shape

FinBen is a **benchmark**, not a single trading strategy. There is no common decision instant across 24 tasks; each dataset has its own split, horizon, and provenance. The audit question is therefore **dataset-level**: were the test sets public before each evaluated model's cutoff, and is the stock-trading task temporally reconstructable?

The read text does not provide a common `as_of` or a per-dataset publication timeline for the test sets. That makes the benchmark **unauditable at run level**; a dataset-level leakage observation is the only permissible path.

## Sample size (protocol §3.2)

| n_rows | n_entities | n_dates | Source |
|---|---|---|---|
| 3,384 FinTrade samples; 36 datasets overall | 10 stocks in FinTrade | Not applicable (benchmark, no common cadence) | §2.3, Table 2 |

## What is not stated in the read text

- Per-model version and knowledge cutoff. `U`
- Per-dataset publication date of the test split. `U`
- FinTrade's decision timestamp, outcome window, and cost model. `U`
- Whether any test set overlaps a model's training data. `U`
- A single `n_dates` for the benchmark. `n/a` by construction.

## Non-conclusions

This intake does **not** say FinBen is contaminated, invalid, or unfair. It says the benchmark cannot be rebuilt as one point-in-time experiment. The right audit is a dataset-by-dataset provenance check, not a portfolio replay.
