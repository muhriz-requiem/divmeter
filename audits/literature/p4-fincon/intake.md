# P4 — FinCon: intake

**Status:** pilot intake only. No leakage finding.
**Paper:** Yangyang Yu, Zhiyuan Yao, Haohang Li, Zhiyang Deng, Yuechen Jiang, Yupeng Cao, Zhi Chen, Jordan W. Suchow, Zhenyu Cui, Rong Liu, Zhaozhuo Xu, Denghui Zhang, Koduvayur Subbalakshmi, Guojun Xiong, Yueru He, Jimin Huang, Dong Li, Qianqian Xie, "FinCon: A Synthesized LLM Multi-Agent System with Conceptual Verbal Reinforcement for Enhanced Financial Decision Making."
**Identifier:** DOI `10.52202/079017-4354`; arXiv `2407.06567v3` (7 Nov 2024); NeurIPS 37, 2024.
**Version read:** arXiv HTML v3, retrieved 2026-12-14.
**Access:** public arXiv HTML, CC BY-NC-SA 4.0. No PDF committed.

## Abstract claim `[V]`

> "FinCon generalizes well across tasks, including single stock trading and portfolio management."

## Claims selected

| id | claim | locator | status |
|---|---|---|---|
| P4-C1 | Data from 2022-01-03 to 2023-06-10; train 2022-01-03 to 2022-10-04; test 2022-10-05 to 2023-06-10 | §4.1 | `V` |
| P4-C2 | Eight single-asset runs: AAPL, GOOG, NFLX, COIN, TSLA, AMZN, NIO, MSFT | §4.2.1, Table 1 header | `V` |
| P4-C3 | All LLM agents use GPT-4-Turbo, temperature 0.3; median CR/SR over five repeated epochs | §4.1 | `V` |
| P4-C4 | Portfolio task: two three-stock portfolios drawn from a 42-stock pool, rebalanced daily | §4.2.2; Appendix A.9 | `V` |
| P4-C5 | FinCon beats DRL, LLM-agent, Markowitz, FinRL, and equal-weight baselines on CR/SR/MDD | §4.2; Tables | `V` claim, `U` exact numbers per cell |

## Methods quotes `[V]`

- "We construct a market environment representation using real-world financial data, including stock prices, daily news, company filings (Form 10-Q, Form 10-K, etc.), and ECC audio from January 3, 2022, to June 10, 2023."
- "FinCon is trained from January 3, 2022, to October 4, 2022, and tested from October 5, 2022, to June 10, 2023."
- "All LLM-based agents use GPT-4-Turbo, with temperature set at 0.3."
- "Performance is based on the median CR and SR from five repeated epochs."
- "We note that portfolio weights are rebalanced on daily basis."
- Data sources in Appendix A.8: Yahoo Finance daily OHLCV; Refinitiv Real-Time News; SEC EDGAR 10-K/10-Q; Zacks; earnings-call audio.
- Footnote 1: "We will release the code and demo in the following repo https://github.com/The-FinAI/FinCon."

## Sample size (protocol §3.2)

| n_rows | n_entities | n_dates | Source |
|---|---|---|---|
| Not stated; eight single-asset runs plus two three-stock portfolios | 8 single assets; 2 portfolios of 3 | ≈170 test trading days (2022-10-05–2023-06-10) | §4.1, §4.2.2 |

## What is not stated in the read text

- Any commission, spread, slippage, borrow, or fill assumption. The word "cost" appears only in "communication costs" and in a cited paper title. `not-stated`
- The intraday execution instant. Daily PnL and daily rebalance are stated; the fill price is not. `U`
- The GPT-4-Turbo snapshot or knowledge cutoff. `U`
- Whether the code was actually released at the v3 date; the text says "will release". `U`
- The exact 42-stock pool and its membership dates. `U`
- Whether prompt development used the test window. `U`

## Non-conclusions

This intake does **not** say FinCon leaks or is unreproducible. It says the paper gives a precise date range, a daily cadence, model temperature, and data sources, while the cost basis, fill rule, model snapshot, and the 42-stock pool are not stated in the read text.
