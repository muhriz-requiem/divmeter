# Five-paper literature audit — synthesis

**Date:** 2026-12-14. **Status:** pilot synthesis, not a peer-reviewed finding.
**Protocol:** [`../literature-audit-plan.md`](../literature-audit-plan.md).
**Per-paper artifacts:** `literature/p1-chrono-llm/`, `p2-marketsenseai/`, `p3-finagent/`, `p4-fincon/`, `p5-finben/`.
**Provenance:** [`SOURCES.md`](SOURCES.md) pins the arXiv version, retrieval date, licence, and SHA-256 of each HTML/text; [`scores.csv`](scores.csv) is the machine-readable score ledger.

## 1. The one-paragraph result

Five 2024–2026 papers on LLM equity analysis were read against the same 14-point rubric. **One** (P1) published the temporal metadata for a partial-boundary rebuild, licence permitting. **Three** (P2, P3, P4) are partially auditable: the dates and assets are named, but the execution instant, the cost model, or the universe history is missing. **One** (P5) is unauditable at run level because it is a benchmark with no common decision instant. **No paper received the top band, and no paper is called a leak.** The binding constraint is not evidence that models knew the future; it is that most papers do not publish the cost basis and execution rule needed to check a performance number at all. One paper's headline statistic was reproduced from a public package; none was rebuilt.

## 2. Scores

Scores are provisional and evidence-tagged in each `boundary.md`. D1–D7 are 0/1/2; total 0–14. The machine-readable ledger is [`scores.csv`](scores.csv); `tests/test_literature_scores.py` recomputes every total, re-derives the band, requires an existing locator, and pins every cell profile, so a score change must be deliberate rather than silent.

| Paper | D1 boundary | D2 outcome | D3 cost | D4 inference | D5 pretraining | D6 repro | D7 power | Total | Band |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| P1 Chrono LLMs | 2 | 2 | 0 | 1 | 2 | 2 | 1 | **10** | Rebuildable, boundary partial |
| P2 MarketSenseAI | 1 | 1 | 1 | 1 | 0 | 0 | 1 | **5** | Partially auditable |
| P3 FinAgent | 1 | 1 | 0 | 0 | 0 | 1 | 1 | **4** | Partially auditable |
| P4 FinCon | 1 | 1 | 0 | 0 | 0 | 1 | 1 | **4** | Partially auditable |
| P5 FinBen | 0 | 0 | 0 | 1 | 0 | 1 | 0 | **2** | Unauditable at run level |

Bands: 12–14 rebuildable/boundary clean; 8–11 rebuildable/boundary partial; 4–7 partially auditable; 0–3 unauditable.

![D1–D7 score heatmap](scores.svg)

*Figure: the same ledger as a heatmap. Regenerate with `python audits/literature/render_scores_svg.py`; the source is [`scores.csv`](scores.csv).*

## 3. The rebuildability rate

**Vocabulary.** Three claims are kept separate:

- **reported** — the paper states the instant, the source publication times, and the costs.
- **accessible** — a third party can lawfully obtain the inputs.
- **rebuilt** — a context was actually reconstructed and audited.

The headline is a **reported-status** rate. No paper is rebuilt; P1 is reported with a partial boundary and partly accessible inputs; P2–P4 are partially reported; P5 is not reported at run level. "Rebuildability rate" is shorthand for "reported and plausibly rebuildable", not for "we rebuilt it". [`METHODS-CRITIQUE.md`](METHODS-CRITIQUE.md) §3 argues for keeping the three words apart, and [`ACCESS.md`](ACCESS.md) lists the licensed or private input behind each paper.

The protocol's headline is a rate, not an accusation. Two versions are defensible:

- **Strict:** 0 of 5 papers are "rebuildable, boundary clean" (12–14). No paper scores D3 ≥ 1 *and* D1 = 2 *and* D7 = 2.
- **Operational:** 1 of 5 is rebuildable with a partial boundary (P1, 10/14); 3 of 5 are partially auditable (P2–P4); 1 of 5 is unauditable (P5).

The operational rate is the one to quote, with its denominator: **1/5 rebuildable-partial, 3/5 partial, 1/5 unauditable, 0/5 clean.** It is an **upper bound** on the field, because the five papers were selected partly *because* they name a universe and a date window. A random sample would score no better and could score worse. [`SENSITIVITY.md`](SENSITIVITY.md) shows that a single ±1 is absorbed except at the 4/14 edge (P3/P4), and that five paper-level changes move the headline.

**A separate Stage 4 result.** P1's Table 8 (Table 7 in arXiv v3) H-L Sharpe ratios reproduce from its public package at the paper's two-decimal precision: **4.80** (ChronoBERT) and **4.92** (ChronoGPT), with lookahead counterparts 4.64/4.72. This is a statistic re-run from the authors' derived series, not a context rebuild; the other four papers have no public derived series to re-run. See [`p1-chrono-llm/replication.md`](p1-chrono-llm/replication.md).

## 4. Four cross-cutting gaps

### 4.1 Cost basis is the modal gap (5/5 lack a complete model)

| Paper | What the read text states | Verdict |
|---|---|---|
| P1 | No spread, commission, slippage, or borrow in the asset-pricing section | `not-stated` |
| P2 | "10bps/trade" in the Table V note; one-way vs round-trip, fill, spread, and slippage not stated | `warn` |
| P3 | A commission fee is named only inside the cited reward definition; no rate in the experiment | `not-stated` |
| P4 | "Cost" appears only as communication cost and in a cited paper title | `not-stated` |
| P5 | FinTrade reports CR/SR, so a cost model is applicable; none is stated | `not-stated` |

So **one paper states an all-in per-trade rate, and none states a complete cost model.** A Sharpe ratio or ARR reported without one is a gross number or an unknown number; it is not a net number. This is the **modal gap**, and it is a reporting omission, not a fault: `not-stated` is a category, and the protocol does not count it as `fail`. It is also the gap most likely to be closed by a supplement or a later version, which the audit did not read.

P1 is the test case. Its derived series imply a gross 24.2 bps/day; at 10 bps/day with full turnover the 4.80 falls to 2.81, and at 16 bps/day to 1.63, with breakeven near 24 bps/day. The result stays positive, but it is not 4.80 net, and the paper states no cost. See [`p1-chrono-llm/replication.md`](p1-chrono-llm/replication.md).

### 4.2 Exact decision instants are rare (1/5)

P1 is the only paper that states an exact information cutoff: the news window closes at 4:00 p.m. EST on day *t*, with microsecond newswire timestamps. P2 states a monthly cadence but not the day; P3 and P4 state daily decisions but not the clock time or fill; P5 has no common instant. A daily cadence is a boundary, but it is not an *instant*: the difference between "daily" and "at the close" is the difference between a rebuildable and a partly rebuildable context.

### 4.3 Model cutoffs are named but rarely pinned (1/5 at D5 = 2)

Only P1 scores 2: its object *is* the knowledge boundary, it builds yearly checkpoints, and it reports pairwise Ledoit–Wolf Sharpe-difference tests plus a vintage "envelope" contrast. P2–P4 name a model family ("GPT-4o", "GPT-4V", "GPT-4-Turbo") without a snapshot; P5 does not pin a per-task cutoff table. Even P1 does not publish the per-checkpoint corpus composition in the read text, so D5 = 2 is not a claim that contamination was ruled out.

This is the gap Chronofence cannot close from outside. It is also the gap that makes "the model could not have known" unsayable in every one of these audits.

### 4.4 Date-clustered nulls and MDES are absent (0/5 at D4 = 2)

P1 uses Fama–MacBeth/ridge with date-level standard errors and pairwise Ledoit–Wolf Sharpe-difference tests; P2 uses factor regressions; P3 and P4 report metrics; P5 reports benchmark task metrics with 95% confidence intervals for the trading table. No paper combines a date-clustered null (each date is one independent unit) with multiplicity control across its model grid and a reported MDES. P1 comes closest: its SEs are date-level and its Sharpe tests are pairwise, but the many-model, many-vintage grid is not multiplicity-adjusted and no MDES is reported. For a daily panel, the effective number of independent observations is the number of dates, not the number of firm-days; a point estimate without an MDES leaves its own power unstated.

## 5. What the synthesis does not show

- **It makes no leakage finding.** No pilot attempted a Stage 3 rebuild: P1 has the metadata and a replication package for its tables, but not the raw licensed newswire/CRSP context; P2–P4 lack the metadata; P5 has no single context to rebuild. P1's headline statistic was re-run (Stage 4); that is not a context rebuild.
- **It does not show the results are wrong.** A gross Sharpe can be a correct gross Sharpe. The finding is about what the number means, not whether the arithmetic is right.
- **It does not rank authors.** Every per-paper file names a paper, a version, and a locator, never a person as careless.
- **It does not generalize to the field.** Five papers, selected for auditability, one reader, arXiv HTML versions. The rate is conditional and provisional.
- **It does not override availability.** Paywalled data, closed code, and missing prompts are ordinary; unavailability is recorded as `U`, not as a defect. [`ACCESS.md`](ACCESS.md) lists the licensed or private input behind each paper; P5 is the concrete example: the code is public, the sample is fake, and the actual FinTrade inputs are private or keyed ([`literature/p5-finben/provenance.md`](p5-finben/provenance.md)).

## 6. Threats to validity

1. **Read text only.** P1–P5 were read as arXiv HTML; the publisher versions of record may contain the missing metadata. The full arXiv PDFs for P3 (43 pages) and P4 (30 pages) were searched for cost strings and numeric rates, with no hit, so the cost gap survives the appendix check; publisher versions remain unread. Each intake records what was read and when.
2. **No human second pass.** The protocol requires a Stage 6 adversarial review before publication; `ADVERSARIAL-REVIEW.md`, `SYNTHESIS-REVIEW.md`, `REPLICATION-REVIEW.md`, and the five `review.md` files record agent second passes, which are not a human peer review. Scores remain provisional.
3. **No right of reply.** The protocol commits to a 14-day author response before publication. None has been sent.
4. **Rubric judgment.** D1 and D2 are the most consequential and the most judgment-dependent. Each score cites a locator, but two readers could differ by ±1 on a paper.
5. **Selection.** The sample is not random; it over-represents papers that name a dataset. The 1/5 rate is an upper bound.
6. **Version drift.** arXiv versions change. The hashes and retrieval dates in each intake pin what was read, not what is current.
7. **The instrument is interested.** Chronofence is the audit tool and would benefit from a leak finding. The absence of a leakage finding is evidence against the instrument's commercial premise, which is the relevant check. As a calibration, the same rubric applied to the project's own paper materials yields **10/14**, not a clean score, with the price-slice PIT and model cutoff as its binding gaps ([`../self-audit-llm-analyst-overlay.md`](../self-audit-llm-analyst-overlay.md)).
8. **P2's supplement is the largest single unknown.** If a supplement or later version states the monthly decision day, an EDGAR acceptance-time rule, and a GPT-4o snapshot, D1 → 2, D5 → 1, D6 → 1, and P2 reaches 9–10, which moves it into rebuildable-partial and changes the headline to 2/5. The arXiv v2 PDF (10 pages) has no appendix, and the IEEE version is the same 10 pages (pp. 883–892), so the risk is a separate supplement or a later version, not the paper as read.

## 7. What would change the conclusion

- **Authors supply the missing metadata.** If P2–P4 publish the decision timestamp, cost model, and model snapshot, their scores rise and the rebuildability rate rises with them. That is the intended effect: the audit is a checklist, not a verdict.
- **A P2 supplement or later version supplies three facts.** A decision day, an EDGAR acceptance-time rule, and a GPT-4o snapshot would move P2 from 5/14 to 9–10 and the headline from 1/5 to 2/5. The arXiv v2 PDF and the IEEE version are both 10 pages, so this requires a separate supplement or a later version, not the paper as read.
- **A second reader disagrees on D1/D2.** A ±1 shift on one paper does not change the band; a shift on three would.
- **A sixth paper is clean.** One clean paper in six would make the rate 1/6, not a qualitative change; the modal cost gap would remain.
- **A rebuilt context fails `future_publication`.** That would be the first actual pipeline-leakage finding, and it would require a Stage 3 artifact. None exists yet.

## 8. Decision

Do not add a sixth paper yet. The marginal value is now in depth, not breadth:

1. The agent adversarial pass is in [`ADVERSARIAL-REVIEW.md`](ADVERSARIAL-REVIEW.md); it corrected P2 D3 and P5 D6. A human second reader and author replies are still needed.
2. P1's Table 8/7 is reproduced from its public package; the next step is a Stage 3 context rebuild, not another table.
3. Do not write the student manuscript for the student: `papers/llm-analyst-overlay/authorship-record.md` prohibits agent-drafted prose. Chronofence can supply evidence and order, not sentences.
4. Keep the FRED live check as the only open instrument item; it does not block the literature result.

The publishable sentence, with its denominator intact:

> "In a purposive sample of five 2024-2026 LLM-equity papers, one published the temporal metadata for a partial-boundary rebuild, licence permitting, and its headline decile table's Sharpe ratios reproduce from a public package; three were partially auditable; and one was unauditable at run level. None stated a complete cost model (one gave an all-in per-trade rate), and none reported an MDES or combined a date-clustered null with multiplicity control. We make no leakage finding."
