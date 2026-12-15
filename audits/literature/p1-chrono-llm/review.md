# P1 — Stage 6 review

**Reviewer:** agent second pass, 2026-12-14, against `p1.txt` (arXiv `2502.21206v3`). Not a human peer review. No leakage finding.

## (i) What survives if the metadata is honest

D3 = 0 and B3 `warn` survive. The text contains no transaction-cost, commission, slippage, friction, or "we ignore costs" string. The one "spread" hit means the long-short portfolio spread, which is exactly the false positive a keyword audit would misread as a cost basis. Honest newswire timestamps could only strengthen D1 = 2.

## (ii) Rebuilt the paper, or an easier paper?

Partly an easier one. The audit scores the Table 7 next-day application, not the GLUE results. It also initially omitted that the embedding variant is chosen by the highest H-L Sharpe over an **expanding** window. That is not look-ahead, but it is a specification choice on the outcome series and is now recorded in D4's reason.

## (iii) Any `not-stated` cell actually stated?

No mislabelled cell in the read text. Two evidence additions, no score change: the models are released on HuggingFace, and the paper reports pairwise Ledoit–Wolf Sharpe-difference tests plus a vintage "envelope" contrast (now in D5's reason). A later check of the Mendeley supplement found a full replication package, so D6 rises to 2; the earlier "no code" note was wrong.

## Corrections applied

- D7 2 → 1 (no MDES/power table); total 10 → 9. Self-review.
- D6 1 → 2 after inspecting the Mendeley package (`10.17632/s6yt64mrwb.2`, CC BY 4.0): code, derived series, synthetic stand-ins, checkpoints. Total 9 → 10.
- **Stage 4:** ran `table08_decile_portfolios.py` on the shipped derived series. H-L Sharpe **4.80** (ChronoBERT) and **4.92** (ChronoGPT) reproduce exactly; lookahead counterparts 4.64/4.72. See [`replication.md`](replication.md).
- D3 reason adds that the replication portfolio code applies no cost term; D3 stays 0.
- D4 and D5 reasons extended; no score change.

## Remaining `U`

Per-checkpoint corpus composition; exact CRSP filters; the exact per-checkpoint training cutoff. Code and tables/figures are reproducible from the package; raw newswire/CRSP data are not.

## Sentences

See the permitted and forbidden sentences in [`boundary.md`](boundary.md). The permitted sentence must keep "unusually clean" attached to the news boundary, which is one source class.
