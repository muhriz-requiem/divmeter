# P4 — Stage 6 review

**Reviewer:** agent second pass, 2026-12-14, against `p4.txt` (arXiv `2407.06567v3`). Not a human peer review. No leakage finding.

## (i) What survives if the metadata is honest

D3 = 0 and D5 = 0 survive. "Cost" occurs only as communication cost and in the reference title "Commission fee is not enough". No fee, slippage, or borrow assumption is stated. The daily CR/SR figures are gross or unknown.

## (ii) Rebuilt the paper, or an easier paper?

The same paper, not an easier one. The audit did not attempt the portfolio task's 42-stock pool and did not treat the promised repository as released.

## (iii) Any `not-stated` cell actually stated?

One `U` is partly stated. B3 said the 42-stock pool "is not listed", which is true, but §4.2.2 gives the selection criterion: assets chosen by the stock-selection agent from a pool of 42 stocks, each with "over 800 news articles during the combined training and testing periods". That criterion references the test window, so B3 now records it as a `warn`: a universe-construction observation, not a leakage finding, and D1 does not move.

## Corrections applied

None to the score. B3 evidence added; no band or total change. The full 30-page PDF was checked after the review: no fee table, so D3 = 0 survives the appendix test. The promised repo was checked: `The-FinAI/FinCon` has a README only and says code release is delayed because the data agent relies on commercial APIs; D6 = 1 is confirmed.

## Remaining `U`

42-stock names and membership dates; fill and execution instant; GPT-4-Turbo snapshot; whether the promised repository exists at the v3 date.

## Sentences

See [`boundary.md`](boundary.md). Do not call the returns net, and do not call the code released without checking the repo.
