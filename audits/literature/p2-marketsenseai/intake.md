# P2 — MarketSenseAI 2.0: intake

**Status:** pilot intake only. No leakage finding is asserted.
**Paper:** George Fatouros, Kostas Metaxas, John Soldatos, Manos Karathanassis, "MarketSenseAI 2.0: Enhancing Stock Analysis through LLM Agents."
**Identifier:** arXiv `2502.00415v2`; DOI `10.48550/arXiv.2502.00415`. Published at 2025 IEEE ICDMW, pp. 883–892, DOI `10.1109/ICDMW69685.2025.00105` (published 2025-11-12); the arXiv v2 comments (3 Oct 2025) still say "Under review at Financial Innovation". The audit read the arXiv v2; the IEEE version is 10 pages, the same length as the arXiv PDF, and was not read.
**Version read:** arXiv HTML v2, retrieved 2026-12-14.
**Source hash:** `p2.html` SHA-256 `8ca65eaa4b341bd34ad092a114ef6d0fff3fcdd363cd3ed2ea1f8e8239fd7ad0`; extracted text `p2.txt` SHA-256 `3160aadbe142fb96e9abd1f5804bfd527116020addfdff6aa0850f1a157fab5a`.
**Access:** public arXiv HTML. No PDF committed.

## Abstract claim `[V]`

> "Empirical evaluation on S&P 100 stocks over two years (2023-2024) shows MarketSenseAI achieving cumulative returns of 125.9% compared to the index return of 73.5%, while maintaining comparable risk profiles. Further validation on S&P 500 stocks during 2024 demonstrates the framework's scalability, delivering a 33.8% higher Sortino ratio than the market."

## Claims selected for extraction

| id | claim | locator | status |
|---|---|---|---|
| P2-C1 | S&P 100, 2023–2024: cumulative return 125.9% vs index 73.5% | abstract; §V; Table V | `V` value, `U` construction |
| P2-C2 | S&P 100: equal-weighted 55.7% vs 42.3% | §V; Table V | `V` value, `U` construction |
| P2-C3 | S&P 500, 2024: 25.8% equal-weighted vs 12.8% benchmark | §V; Table VI | `V` value, `U` construction |
| P2-C4 | S&P 500: 33.8% higher Sortino than market | abstract; §V | `V` value, `U` construction |
| P2-C5 | Returns after transaction costs 10 bps/trade | Table V note | `V` note, `U` fill/slippage/borrow |

## What the methods text states `[V]`

- "Monthly trading signals were generated to align with established portfolio rebalancing practices." (§IV)
- S&P 100 covers January 2023 to December 2024; S&P 500 covers calendar 2024. (§IV)
- GPT-4o is the primary LLM; the architecture is LLM-agnostic. (§IV)
- Backtesting uses VectorBTPro, "accounting from transaction costs." (§IV)
- Long-only portfolios from MarketSenseAI buy signals; equal- and cap-weighted; monthly rebalance. (§V, Table IV)
- Table V note: "Values in parentheses represent the total returns (%) after transaction costs (10bps/trade)."

## Sample size (protocol §3.2)

| n_rows | n_entities | n_dates | Source |
|---|---|---|---|
| Not stated (monthly buy signals: 35.1 ± 7.95 for S&P 100; 144.8 ± 30.8 for S&P 500) | ≈100 (S&P 100); ≈500 (S&P 500) | 24 monthly rebalances (2023–2024); 12 for S&P 500 (2024) | §IV–§V, Table V |

## What is not stated in the read text

- The exact monthly decision day (first trading day, month-end, or other). `U`
- Whether SEC filings are timestamped by acceptance/publication rather than period. `U`
- Whether index membership is reconstructed as of each decision date. `U`
- The GPT-4o model version and cutoff used for the evaluation. `U`
- The fill assumption, slippage, borrow, and whether 10 bps is one-way or round-trip. `U`
- Code, prompts, or data-availability statement. `not-stated` in the HTML read.

## Why this paper is auditable at all

It names a universe (S&P 100/500), a calendar window, a rebalance cadence (monthly), a model family, and a cost number. That is enough to draw a **partial** boundary and to say what cannot be rebuilt. It is not enough to replay the paper.

## Non-conclusions

This intake does **not** say the paper leaks the future, is underpowered, or is wrong. It says the temporal construction is only partially specified. The next step is `boundary.md`; a full audit would require the full text (including any appendix), the prompts, and the data.
