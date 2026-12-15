# P5 — Stage 6 review

**Reviewer:** agent second pass, 2026-12-14, against `p5.txt` (arXiv `2402.12659v2`). Not a human peer review. No leakage finding.

## (i) What survives if the metadata is honest

D1 = D2 = 0 survive. The shape is structural: a benchmark of 36 datasets and 24 tasks has no common decision instant, so no run-level context can be rebuilt. Honest metadata for one task would not make the benchmark a single point-in-time experiment.

## (ii) Rebuilt the paper, or an easier paper?

No substitution. The audit scored it as a benchmark, which is the right unit, and stopped at dataset-level provenance.

## (iii) Any `not-stated` cell actually stated?

Two corrections. D4 = 1 is better supported than its reason said: the trading table reports 95% confidence intervals. The release statement is verifiable at the repository level, but a provenance check shows the actual FinTrade inputs are private or keyed (Refinitiv news, SEC API, Alpaca), and the public sample is explicitly fake. That is why D6 stays 1, not 2; see [`provenance.md`](provenance.md). B6 changes from `n/a` to `not-stated` because FinTrade reports CR/SR; a cost model is applicable and absent.

## Corrections applied

- D6 2 → 1; total 3 → 2. Band unchanged.

## Remaining `U`

Per-task model versions and cutoffs; FinTrade's decision timestamp, horizon, and cost model; whether any test set post-dates a model's cutoff.

## Sentences

See [`boundary.md`](boundary.md). "Unauditable at run level" is a category, not a finding about the authors. The next step is one dataset's provenance, not a portfolio replay.
