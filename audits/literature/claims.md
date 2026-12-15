# Claims — consolidated extraction

**Status:** Stage 1 index, 2026-12-14. The **intake** in each folder is authoritative for quotes and locators; this file is the consolidated sheet a reader can scan. `V` = verified in the read text; `U` = not stated or not extracted. A `U` cell is empty evidence, not a defect.

Sample-size convention (protocol §3.2): `n_rows` is what the paper counts; `n_entities` is firms/tickers; `n_dates` is independent decision dates, which is the unit the audit's power section uses.

## P1 — Chronologically Consistent LLMs

| id | claim | locator | status |
|---|---|---|---|
| P1-C1 | Real-time ChronoBERT long-short decile Sharpe 4.80; ChronoGPT 4.92 | §3.4, Table 7 | `V` value; cost basis `U` |
| P1-C2 | Models trained only on text available at each date; checkpoints 1999–2024 | §2.4, abstract | `V` design; per-checkpoint composition `U` |
| P1-C3 | Sample January 2008–July 2023; daily rebalanced; equal-weighted deciles | §2.4.2, Table 7 note | `V` |
| P1-C4 | News window 4:00 p.m. EST t−1 to 4:00 p.m. EST t; outcome close-to-close t+1 | §2.4.2 | `V` |
| P1-C5 | Lookahead bias is "modest" in this application | abstract, §3.4 | `V` claim; counterfactual `U` |

**Sample size:** `n_rows` not stated; `n_entities` not stated (CRSP universe); `n_dates` ≈3,900 trading days.

## P2 — MarketSenseAI 2.0

| id | claim | locator | status |
|---|---|---|---|
| P2-C1 | S&P 100, 2023–2024: cumulative 125.9% vs index 73.5% | abstract, §V, Table V | `V` value; construction `U` |
| P2-C2 | S&P 100: equal-weighted 55.7% vs 42.3% | §V, Table V | `V` value; construction `U` |
| P2-C3 | S&P 500, 2024: 25.8% equal-weighted vs 12.8% benchmark | §V, Table VI | `V` value; construction `U` |
| P2-C4 | S&P 500: 33.8% higher Sortino than market | abstract, §V | `V` value; construction `U` |
| P2-C5 | Returns after transaction costs 10 bps/trade | Table V note | `V` note; fill/slippage/borrow `U` |

**Sample size:** `n_rows` not stated (monthly buy signals 35.1 ± 7.95 / 144.8 ± 30.8); `n_entities` ≈100 / ≈500; `n_dates` 24 monthly / 12.

## P3 — FinAgent

| id | claim | locator | status |
|---|---|---|---|
| P3-C1 | Six datasets: AAPL, AMZN, GOOGL, MSFT, TSLA, ETHUSD; 2022-06-01 to 2024-01-01, 398 days | §5.1, Table 3 | `V` |
| P3-C2 | Train 2022-06-01 to 2023-06-01; test 2023-06-01 to 2024-01-01 | §5.1 | `V` |
| P3-C3 | Daily buy/sell/hold; day-level OHLCV, news, Kline charts | §3.1, §5.1, Table 3 | `V` design; execution instant `U` |
| P3-C4 | 92.27% ARR on TSLA; 84.39% relative improvement | §6, Table 4 | `V` value; cost basis `U` |
| P3-C5 | "over 36% average improvement on profit"; baselines 12 in abstract, 9 in §6 | abstract vs §6 | **ambiguous in the paper** `V` |

**Sample size:** `n_rows` 398 per asset (≈150 test); `n_entities` 1 per run, 6 runs; `n_dates` 398 total, ≈150 test.

## P4 — FinCon

| id | claim | locator | status |
|---|---|---|---|
| P4-C1 | Data 2022-01-03 to 2023-06-10; train to 2022-10-04; test 2022-10-05 to 2023-06-10 | §4.1 | `V` |
| P4-C2 | Eight single-asset runs: AAPL, GOOG, NFLX, COIN, TSLA, AMZN, NIO, MSFT | §4.2.1, Table 1 header | `V` |
| P4-C3 | GPT-4-Turbo, temperature 0.3; median CR/SR over five epochs | §4.1 | `V` |
| P4-C4 | Two three-stock portfolios from a 42-stock pool, rebalanced daily | §4.2.2, Appendix A.9 | `V` design; pool `U` |
| P4-C5 | Beats DRL, LLM-agent, Markowitz, FinRL, equal-weight baselines on CR/SR/MDD | §4.2, Tables | `V` claim; per-cell values `U` |

**Sample size:** `n_rows` not stated; `n_entities` 8 single assets, 2 portfolios of 3; `n_dates` ≈170 test trading days.

## P5 — FinBen

| id | claim | locator | status |
|---|---|---|---|
| P5-C1 | 36 datasets, 24 tasks, 7 aspects | abstract, Table 1 | `V` |
| P5-C2 | 15 LLMs evaluated | abstract | `V` count; versions/cutoffs `U` |
| P5-C3 | GPT-4 strong on IE and stock trading | abstract, results | `V` claim; exact statistic `U` |
| P5-C4 | FinTrade: 10 stocks, one year, prices + news + sentiment | §3, Table 2 | `V`; actual panel not public |
| P5-C5 | "We use only test data for evaluation" | Table 2 note | `V` note; per-dataset construction `U` |

**Sample size:** `n_rows` 3,384 FinTrade samples (36 datasets overall); `n_entities` 10 stocks; `n_dates` not applicable.

## Cross-checks

- Every `V` locator is in the paper's read version; the versions and hashes are in [`SOURCES.md`](SOURCES.md).
- The scores that these claims feed are in [`scores.csv`](scores.csv); the synthesis is in [`SYNTHESIS.md`](SYNTHESIS.md).
- No claim above is a leakage finding. The `U` cells are what a Stage 3 rebuild would need.
