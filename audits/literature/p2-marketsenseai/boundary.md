# P2 — MarketSenseAI 2.0: boundary reconstruction

**Status:** pilot boundary, not a verdict. Values are `pass` / `warn` / `not-stated` / `n/a`.

## B1–B6

| # | Question | Finding | Evidence / reason |
|---|---|---|---|
| B1 | Is there a stated instant at which the information set closes? | **warn** | Monthly rebalance is stated; the exact day is not. A monthly cadence is a boundary, but the day matters for filings and news near month-end. |
| B2 | Publication time per source class? | **not-stated** | EDGAR API is named, but the text does not say whether `acceptanceDateTime` or the period date is used. News/transcripts/macro reports have no publication-time rule in the read text. |
| B3 | Universe reconstructable as of each decision? | **not-stated / warn** | S&P 100 and S&P 500 are named; membership as-of each month is not described. Survivorship cannot be ruled out. |
| B4 | Restatements/vintages separated? | **not-stated** | No revision or restatement rule is described for fundamentals. |
| B5 | Outcome window disjoint from decision? | **warn** | Monthly rebalance implies a forward month, but no explicit `horizon_end` or resolution date is given. |
| B6 | Gross or net, fills, spread, slippage, borrow? | **warn** | "10bps/trade" is stated in the Table V note; one-way vs round-trip, fill, slippage, and borrow are not. |

## Context map

| Source class | Named in paper | Publication-time rule | Status |
|---|---|---|---|
| SEC filings (10-K/10-Q) | Yes, EDGAR API | Not stated | `U` |
| Earnings call transcripts | Yes, RapidAPI (SeekingAlpha/MarketBeat) | Not stated | `U` |
| Financial news | Yes | Not stated | `U` |
| Company fundamentals | Yes | Not stated | `U` |
| Macro reports | Yes, scraped with Playwright and custom scripts | "publication date" metadata for macro documents, but not tied to the decision day | `warn` |
| Prices | Yes, historical price data | Not stated | `U` |

## Provisional rubric

Score what is evidenced, not what is plausible. This is a **pilot** score, not a published audit.

| Dimension | Score | Reason |
|---|---:|---|
| D1 Decision boundary | 1 | Monthly cadence and window stated; exact day and publication times not |
| D2 Outcome-window integrity | 1 | Monthly rebalance implies forward windows; no explicit horizon/resolution |
| D3 Cost basis | 1 | 10 bps/trade stated as an all-in cost in the Table V note; one-way vs round-trip, fill, spread, and slippage are not stated. Scored 1 under the conservative reading: a 2 needs the full cost stack. |
| D4 Inference | 1 | Performance metrics and factor regressions; no date-cluster inference or null |
| D5 Pretraining handling | 0 | GPT-4o named; no cutoff or contamination test in the read text |
| D6 Reproducibility | 0 | No code, prompts, or data-availability statement in the read text |
| D7 Power | 1 | `n_dates` inferable: 24 monthly rebalances for S&P 100, 12 for S&P 500 |
| **Total** | **5 / 14** | **Partially auditable** |

> Adversarial-review correction: D3 was 2 on the strength of the 10 bps/trade note. The rubric gives 2 only when commissions, spread/slippage, **and** fill are stated; the note does not say whether 10 bps is one-way, round-trip, or all-in. Total fell from 6 to 5; the band is unchanged.

Hard gates: D2 is 1, not 0, so a performance statistic is not automatically barred; D1 is 1, so a dataset-level note is permitted but a model-specific attribution is not. D3 = 1 means the returns are cost-adjusted at an all-in rate, not a fully specified net basis.

## What a full audit would need

1. Full paper and appendix, especially the data and backtest sections.
2. The exact monthly decision timestamp and the data-vendor extraction rule.
3. Filings' acceptance/publication timestamps, not fiscal periods.
4. Prompts, model version, and cutoff.
5. Fill/slippage/borrow assumptions and whether 10 bps is one-way.
6. Membership history for the S&P 100/500.

## Permitted sentence

> "MarketSenseAI 2.0 reports large excess returns, but the read text does not specify the monthly decision day, the publication-time rule for filings/news, or the exact model cutoff; we classify it as partially auditable and make no leakage finding."

## Forbidden sentences

- "MarketSenseAI leaks the future."
- "The 125.9% is fake."
- "The paper is underpowered" without computing its `n_dates` and design sd.

## Next action

Stop at `partially auditable` unless the authors provide the missing metadata or a full-text/appendix read resolves B1–B4. Do not rebuild a proxy and attribute the result to the paper.
