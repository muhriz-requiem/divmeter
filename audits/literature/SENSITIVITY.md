# Score sensitivity — how fragile is the headline?

**Purpose:** the synthesis reports **1/5 rebuildable-partial, 3/5 partial, 1/5 unauditable, 0/5 clean**. This note asks which single-cell or single-paper change would move that headline. It is a deterministic sensitivity, not a confidence interval: the sample is purposive, so a sampling interval would be misleading.

## Band distances

Bands: 0–3 unauditable; 4–7 partially auditable; 8–11 rebuildable, boundary partial; 12–14 rebuildable, boundary clean.

| Paper | Total | Next band up | Next band down | Most uncertain cells |
|---|---:|---|---|---|
| P1 Chrono LLMs | 10 | 12 (clean), +2 | 7 (partial), −3 | D3 cost (0), D7 MDES (1), D4 multiplicity (1) |
| P2 MarketSenseAI | 5 | 8 (rebuildable-partial), +3 | 3 (unauditable), −2 | D1 decision day (1), D5 cutoff (0), D6 code/prompts (0) |
| P3 FinAgent | 4 | 8 (rebuildable-partial), +4 | 3 (unauditable), **−1** | D6 prompt appendix (1), D7 n_dates (1), D4 metrics only (0) |
| P4 FinCon | 4 | 8 (rebuildable-partial), +4 | 3 (unauditable), **−1** | D6 promised repo (1), D7 n_dates (1), D4 metrics only (0) |
| P5 FinBen | 2 | 4 (partial), +2 | 0 (unauditable), −2 (floor) | D1/D2 are structural zeros; D6 version pinning (1) |

## Headline scenarios

| Scenario | Clean | Rebuildable-partial | Partial | Unauditable | Plausibility |
|---|---:|---:|---:|---:|---|
| Base | 0 | 1 | 3 | 1 | — |
| P1 gains 2 (a full cost stack, or a partial cost model + MDES) | 1 | 0 | 3 | 1 | Low; the read text and portfolio code have no cost term |
| P2 gains 3 (a supplement or later version: decision day, EDGAR time, GPT-4o snapshot) | 0 | 2 | 2 | 1 | **Highest**; the arXiv and IEEE versions are both 10 pages, so this needs a separate supplement |
| P5 gains 2 (a common decision instant appears) | 0 | 1 | 4 | 0 | Very low; the benchmark shape is structural |
| P3 loses 1 (prompt appendix does not evidence reproducibility) | 0 | 1 | 2 | 2 | Medium; the public repo exists but is uncited |
| P4 loses 1 (promised repo does not contain code) | 0 | 1 | 2 | 2 | Medium; the README says code is delayed |

## What this means

1. **A single ±1 is absorbed by a band, except at an edge.** P1, P2, and P5 can move by one point without crossing a band. P3 and P4 sit at 4/14, one point above "unauditable"; a −1 moves either of them, and the headline, to 2/5 partial + 2/5 unauditable.
2. **Five paper-level changes move the headline:** P1 +2, P2 +3, P5 +2, P3 −1, P4 −1. All five change a paper's band: P1 +2 and P2 +3 move a paper up (P1 to clean), P5 +2 moves P5 to partial, P3/P4 −1 move one down.
3. **The most likely movement is upward for P2, not downward for the others.** That would make the sample 2/5 rebuildable-partial, which strengthens rather than weakens the audit's premise.
4. **0/5 clean is still the most secure count.** No single ±1 reaches 12; P1 at 10 is the closest and would need two points, most plausibly a cost basis plus an MDES.

## What would not change it

- A second reader differing by ±1 on P1, P2, or P5.
- Re-reading the same arXiv HTML.
- Adding a sixth paper: the rate would become k/6, not a different kind of claim.
- A FRED live check: the instrument item is independent of the paper scores.

A −1 on P3 or P4 **would** change the headline, because both sit on the 4/14 edge; +1 would not.

## Reproduce

The distances are arithmetic from [`scores.csv`](scores.csv); the band thresholds are in [`../literature-audit-plan.md`](../literature-audit-plan.md) §6 and `tests/test_literature_scores.py`. Change a score, run the test, and this table must be recomputed by hand — it is not pinned, by design, because it is an analysis of the ledger rather than part of it.
