# P3 — FinAgent: intake

**Status:** pilot intake only. No leakage finding.
**Paper:** Wentao Zhang, Lingxuan Zhao, Haochong Xia, Shuo Sun, Jiaze Sun, Molei Qin, Xinyi Li, Yuqing Zhao, Yilei Zhao, Xinyu Cai, et al., "A Multimodal Foundation Agent for Financial Trading: Tool-Augmented, Diversified, and Generalist" (FinAgent).
**Identifier:** DOI `10.1145/3637528.3671801`; arXiv `2402.18485v3` (28 Jun 2024); ACM SIGKDD 2024.
**Version read:** arXiv HTML v3, retrieved 2026-12-14.
**Access:** public arXiv HTML, CC BY 4.0. No PDF committed.

## Abstract claims `[V]`

> "With comprehensive experiments on 6 financial datasets, including stocks and Crypto, FinAgent significantly outperforms 12 state-of-the-art baselines in terms of 6 financial metrics with over 36% average improvement on profit."

> "Specifically, a 92.27% return (a 84.39% relative improvement) is achieved on one dataset."

## Claims selected

| id | claim | locator | status |
|---|---|---|---|
| P3-C1 | Six datasets: AAPL, AMZN, GOOGL, MSFT, TSLA, ETHUSD; 2022-06-01 to 2024-01-01, 398 trading days | §5.1, Table 3 | `V` |
| P3-C2 | Train 2022-06-01 to 2023-06-01; test 2023-06-01 to 2024-01-01 | §5.1 | `V` |
| P3-C3 | Daily actions buy/sell/hold; day-level OHLCV plus daily news and Kline charts | §3.1, §5.1, Table 3 | `V` design, `U` execution instant |
| P3-C4 | 92.27% ARR on TSLA, 84.39% relative improvement | §6, Table 4 | `V` value |
| P3-C5 | "over 36% average improvement on profit"; number of baselines is 12 in the abstract, 9 in §6 | abstract vs §6 | **ambiguous in the paper** `[V]` |

## Methods quotes `[V]`

- "For dataset split, the data from the latter half of the year is allocated for testing (2023-06-01 ∼ 2024-01-01) purposes, while the data from the penultimate year is utilized for training (2022-06-01 ∼ 2023-06-01)."
- "The action space includes three choices to buy, sell or hold the asset."
- "Asset Price at the day-level, including price data for open, high, low, close, and adj close."
- "Asset News coverage with daily updates from various esteemed sources such as Bloomberg Technology, Seeking Alpha and CNBC Television."
- Table 3: AAPL/AMZN/GOOGL/MSFT/TSLA/ETHUSD, "Trading Date From 2022-06-01 to 2024-01-01 (398 trading days)"; news counts 9,748 / 10,007 / 7,923 / 8,178 / 10,076 / 2,611.

## Sample size (protocol §3.2)

| n_rows | n_entities | n_dates | Source |
|---|---|---|---|
| 398 daily rows per asset; ≈150 test rows per asset | 1 asset per run; 6 runs | 398 trading days total; ≈150 test days (2023-06-01–2024-01-01) | §5.1, Table 3 |

## What is not stated in the read text

- The intraday instant of the daily decision. The Kline chart includes the current day's close and is described as "today's date"; whether the trade fills at that close or the next open is `U`.
- A numeric commission, spread, slippage, or borrow assumption. The reward is described as using P&L "with consideration of commission fee", citing prior work, but no rate appears in the experimental setup. `not-stated`
- The exact GPT-4V version, snapshot, temperature, or knowledge cutoff. `U`
- A code repository or data-availability statement. The paper does not cite one. A public implementation exists at `https://github.com/DVampire/FinAgent` (MIT; code, prompts, configs; model string `gpt-4-vision-preview`; data downloaders require FMP/Polygon/RapidAPI keys), but the paper does not link it, so it is not a paper-provided reproduction path. `U`
- Whether the test split was ever exposed during prompt/tool development. `U`

## Non-conclusions

This intake does **not** say FinAgent leaks, overfits, or is unreproducible. It says the paper names its assets, dates, and sources precisely enough to draw a boundary, while the execution instant, cost basis, and model cutoff are not stated in the read text. The 92.27% TSLA ARR should not be compared to net-of-cost results.
