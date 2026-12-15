# Literature audit — decision log

Every score change and stop decision, dated. Line numbers are not cited; the locator is a file plus a section, because the tree moves.

## Stage decisions

| Date | Paper | Stage reached | Decision | Reason | Artifact |
|---|---|---|---|---|---|
| 2026-12-14 | P1 | Stage 2 (boundary) + Stage 6 | Keep at **10/14**, rebuildable-partial | Clean 4:00 p.m. EST cutoff and t+1 outcome; Mendeley package gives D6=2; no cost model or MDES; raw newswire/CRSP licensed | `p1-chrono-llm/boundary.md` |
| 2026-12-14 | P1 | Stage 4 | **Table 8 (arXiv Table 7) re-ran** | 4.80/4.92 reproduced from shipped derived series; not a context rebuild | `p1-chrono-llm/replication.md` |
| 2026-12-14 | P2 | Stage 2 + Stage 6 | Keep at **5/14**, partially auditable | Monthly cadence but no decision day, publication-time rule, cutoff, membership history, or full cost stack | `p2-marketsenseai/boundary.md` |
| 2026-12-14 | P3 | Stage 2 + Stage 6 | Keep at **4/14**, partially auditable | Exact dates and daily cadence; no execution instant, cost model, or GPT-4V snapshot; no repo | `p3-finagent/boundary.md` |
| 2026-12-14 | P4 | Stage 2 + Stage 6 | Keep at **4/14**, partially auditable | Exact train/test split; no execution instant, cost model, snapshot, or 42-stock pool; repo promised only | `p4-fincon/boundary.md` |
| 2026-12-14 | P5 | Stage 2 + Stage 6 | **Unauditable at run level**, 2/14 | Benchmark with no common decision instant; code public but actual FinTrade inputs private/keyed, only a fake sample released; dataset-level provenance only | `p5-finben/provenance.md` |
| 2026-12-14 | All | Stage 2 | **No Stage 3 rebuild** | No paper has both a reconstructable information set and lawful access to all inputs; substituting a proxy is prohibited | `SYNTHESIS.md` §5 |
| 2026-12-14 | All | Stage 7 | **No author contact yet** | Right of reply is a publication step; the package is not final and no human has reviewed it | `REPLY-REQUEST-TEMPLATE.md` (draft) |

## Score changes

| Date | Paper | Change | Reason | Locator | Source |
|---|---|---|---|---|---|
| 2026-12-14 | P1 | D7 2 → 1; total 10 → 9 | No MDES or power table in the read text; large `n_dates` alone is D7 = 1 | `p1-chrono-llm/boundary.md` D7 | Self-review, anti-Goodhart |
| 2026-12-14 | P1 | D6 1 → 2; total 9 → 10 | Mendeley replication package `10.17632/s6yt64mrwb.2` (CC BY 4.0): code, derived series, synthetic stand-ins, checkpoints | `p1-chrono-llm/boundary.md` D6; `SOURCES.md` | Main-session check of the package |
| 2026-12-14 | P2 | D3 2 → 1; total 6 → 5 | "10bps/trade" is an all-in rate; one-way/round-trip, fill, spread, slippage not stated | `p2-marketsenseai/boundary.md` D3 | Agent Stage 6 + main-session check of `p2.txt` |
| 2026-12-14 | P5 | D6 2 → 1; total 3 → 2 | Data and code released; prompts/versions not pinned per task | `p5-finben/boundary.md` D6 | Agent Stage 6 |

Neither Stage 6 change moves a band or the headline counts. The P1 change also moves no band.

## Boundary corrections (no score change)

| Paper | Correction | Locator |
|---|---|---|
| P1 | D4 reason adds the expanding-window H-L Sharpe selection; D6 reason adds released HuggingFace models | `p1-chrono-llm/boundary.md` |
| P3 | B1 records the "if the day is not closed for trading" template ambiguity and the absence of an execution price | `p3-finagent/boundary.md` B1 |
| P4 | B3 records the 42-stock selection rule ("over 800 news articles during the combined training and testing periods") as a universe-construction warning | `p4-fincon/boundary.md` B3 |
| P5 | B6 changes `n/a` to `not-stated` because FinTrade reports CR/SR | `p5-finben/boundary.md` B6 |
| P3/P4 | Full PDF appendices searched for a fee table; none found, so D3 = 0 survives the appendix test | `SOURCES.md` PDF cross-checks |
| P3/P4 | Repository search: `DVampire/FinAgent` is public but uncited; `The-FinAI/FinCon` is README-only with code delayed. D6 unchanged (1) | `REPOS.md` |
| Synthesis | "Any single ±1 is absorbed" corrected to "except at the 4/14 edge"; P5 +2 counts fixed; "zero-leak result" corrected to "absence of a leakage finding" | `SYNTHESIS-REVIEW.md`, `SENSITIVITY.md` |
| P1 | A Table 9 p-value note was removed: the package matrix is two-sided, the published table one-sided; no score change | `REPLICATION-REVIEW.md`, the internal worklog |

## Standing decisions

1. **No sixth paper.** Depth before breadth: a human reader, author replies, and one live FRED check.
2. **No agent-drafted student prose.** `papers/llm-analyst-overlay/authorship-record.md` prohibits it; Chronofence supplies evidence and order only.
3. **No "leak" without a Stage 3 artifact.** The word does not appear as a finding for any of the five.
4. **No score without a locator.** A rubric cell with no file/section is void.
