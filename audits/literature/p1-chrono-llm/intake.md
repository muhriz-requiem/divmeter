# P1 — Chronologically Consistent LLMs: intake

**Status:** pilot intake only. No leakage finding asserted.
**Paper:** Songrun He, Linying Lv, Asaf Manela, Jimmy Wu, "Chronologically Consistent Large Language Models."
**Identifier:** arXiv `2502.21206v3`; DOI `10.48550/arXiv.2502.21206`; published version DOI `10.1016/j.jfineco.2026.104374`, *Journal of Financial Economics* 185 (Nov 2026) 104374, CC BY 4.0 (Crossref, checked 2026-12-14).
**Version read:** arXiv HTML v3, retrieved 2026-12-14.
**Source hash:** `p1.html` SHA-256 `af47b69f…8c9c54`; `p1.txt` SHA-256 `fd596185…1a6cc3`, 91,257 chars; full values in [`../SOURCES.md`](../SOURCES.md).
**Access:** public arXiv HTML. No PDF committed.
**Data note:** the Mendeley supplement (`https://doi.org/10.17632/s6yt64mrwb.2`, CC BY 4.0, published 2026-09-01, 1,520 files) was inspected on 2026-12-14. It contains replication code, derived series, synthetic stand-ins for Dow Jones/CRSP with identical schemas, model checkpoints, and a README; the proprietary raw data are not redistributed. D6 is 2 (see `boundary.md`).

## Abstract claim `[V]`

> "ChronoBERT and ChronoGPT's real-time outputs achieve Sharpe ratios comparable to a much larger Llama model, indicating that lookahead bias is modest."

## Claims selected

| id | claim | locator | status |
|---|---|---|---|
| P1-C1 | Real-time ChronoBERT long-short decile Sharpe 4.80; ChronoGPT 4.92 | §3.4; Table 7 | `V` value, `U` cost basis |
| P1-C2 | Models trained only on text available at each date, checkpoints 1999–2024 | §2.4; abstract | `V` design, `U` exact per-checkpoint composition |
| P1-C3 | Sample January 2008–July 2023, daily rebalanced, equal-weighted deciles | §2.4.2; Table 7 note | `V` |
| P1-C4 | News window 4:00 p.m. EST t−1 to 4:00 p.m. EST t; outcome close-to-close t+1 | §2.4.2 | `V` |
| P1-C5 | Lookahead bias is "modest" in this application | abstract; §3.4 | `V` claim, `U` exact counterfactual |

## Sample size (protocol §3.2)

| n_rows | n_entities | n_dates | Source |
|---|---|---|---|
| Not stated (firm-day news observations) | Not stated (CRSP universe) | ≈3,900 trading days, Jan 2008–Jul 2023 | §2.4.2, §3.4, Table 7 |

## Methods quotes `[V]`

- "For each firm-day observation, we aggregate all news headlines related to the firm within the trading day window—spanning from 4:00 p.m. EST on day t−1 to 4:00 p.m. EST on day t."
- "After the embedding step, we merge the news dataset with close-to-close returns on trading day t+1 from CRSP."
- "Our dataset covers the period from January 2007 to July 2023. The first year serves as a burn-in period... final asset pricing test sample spanning January 2008 to July 2023."
- "Table 7... annualized performance metrics... Portfolios are rebalanced daily... All portfolios are equal-weighted."
- Dow Jones Newswire is described as having "precise display timestamps, with microsecond-level accuracy."

## What is not stated in the read text

- Transaction costs, spread, slippage, borrow, or whether Sharpe 4.80/4.92 is gross. `not-stated` in the read text.
- Exact universe count and eligibility filters (CRSP common stocks? price/size screens?). `U`
- Raw Dow Jones Newswires and CRSP data (not redistributed); the exact per-checkpoint corpus composition. `U`
- The exact per-checkpoint training cutoff and whether the 2024 checkpoint saw any 2024 text. `U`
- The mapping from the daily news window to the portfolio formation timestamp in the trading system. `V` window, `U` execution.

## Replication package `[V]`

The Mendeley package (`10.17632/s6yt64mrwb.2`) states that it "reproduces all tables and figures from the included derived series" and provides the asset-pricing and language-model pipeline. It includes:

- `table08_decile_portfolios.py` — daily-rebalanced, equal-weighted decile portfolios; **no transaction-cost term**.
- `table10_portfolio_alphas.py` — factor alphas with Newey–West SEs (21 lags).
- `tableOA2_OA3_appendix_portfolios.py`, `Sharpe.RData`, derived return series, monthly `.nml.gz` news archives.
- Synthetic stand-ins under `data/pseudo/` for Dow Jones and CRSP; the README describes `run_all.sh exhibits`, `smoke`, and `full`.

This is why D6 is 2 and D3 stays 0: the code is reproducible and the cost term is absent from the portfolio construction.

## Non-conclusions

This intake does **not** say the paper leaks, is wrong, or is underpowered. It says the temporal boundary is unusually well specified and the replication package is strong, while the cost basis is absent. The Sharpe ratios should not be compared to net-of-cost results until a cost treatment is added.
