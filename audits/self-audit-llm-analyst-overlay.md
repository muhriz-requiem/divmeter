# Self-audit — the LLM analyst overlay, by Chronofence's own protocol

**Status:** agent checklist, 2026-12-14. This is **not** paper prose and does not edit `papers/llm-analyst-overlay`. The author decides what, if anything, to use. No leakage finding.

**Sources read:** `STATUS.md`, `README.md`, `thesis.md`, `appendix-methods.md`, `claim-ledger.md` (C1–C36 and flags), `NEXT-STEPS.md`, `authorship-record.md`. The manuscript itself is unwritten, so this audits the **materials**, not published prose.

**Why do it:** the five-paper audit tests other people's reporting. The same rubric applied here is the honest check on whether the project practices what it measures.

## B1–B6

| # | Question | Finding | Evidence |
|---|---|---|---|
| B1 | Stated instant when the information set closes? | **warn** | "Bought near the close and sold at the next open" (`thesis.md`, abstract). A close-to-open window is a boundary, but the exact decision timestamp and fill are not stated, and the price slice's point-in-time property is explicitly unproven (`appendix-methods.md` A10 #2). |
| B2 | Publication time per source class? | **not-stated** | Seven slices (prices, fundamentals, news, filings, insider, institutional, options) are listed in A3, but no publication-time rule per slice appears in the appendix. The price slice is the known gap. |
| B3 | Universe reconstructable as of each decision? | **warn** | 51-ticker watchlist, 28 traded (`A1`); "the 28-name traded universe's selection date and survivorship rule — still unstated" (`A10` #3). |
| B4 | Restatements/vintages separated? | **not-stated** | The fundamentals analyst sees fundamentals (`A3`); no restatement/vintage rule is documented. |
| B5 | Outcome window disjoint from the decision? | **pass** | Close-to-next-open return; the decision is at the close, the outcome after it. No overlap across dates. |
| B6 | Gross or net, fills, spread, slippage, borrow? | **pass** | 10 bps round trip for the portfolio table; 16 bps = 10 spread + 2×3 slippage at signal level (C6, C9); fill is close-to-open. Long-only, so no borrow. |

## Context map

| Source class | Named | Publication-time rule | Status |
|---|---|---|---|
| Prices | Yes, daily bars | Close/open; PIT unproven | `warn` |
| Fundamentals | Yes, one slice | None documented | `not-stated` |
| News | Yes, one slice | None documented | `not-stated` |
| Filings (10-K/10-Q, Form 4/144) | Yes | Acceptance vs period not documented | `not-stated` |
| Institutional (13F/whale) | Yes | Filing lag not documented | `not-stated` |
| Options flow | Yes | Timestamp not documented | `not-stated` |

## Provisional rubric

| Dimension | Score | Reason |
|---|---:|---|
| D1 Decision boundary | 1 | Close-to-open stated; per-slice publication times and the PIT proof absent |
| D2 Outcome-window integrity | 2 | Overnight return, disjoint, explicit |
| D3 Cost basis | 2 | 10 bps round trip; 16 bps signal-level decomposition; fill stated |
| D4 Inference | 2 | Per-date IC, date-cluster t (df 9), permutation null, MDES/power simulation, 30-claim multiplicity check (C21, C30, C33, C35) |
| D5 Pretraining handling | 0 | Model version named (`deepseek-v4.1-flash`); no cutoff or contamination test |
| D6 Reproducibility | 1 | Code, frozen decision store, claim ledger, regenerable panel; prompts not quoted/hashed, price slice downloads at run time |
| D7 Power | 2 | `n_dates` = 10 stated; MDES 0.35 at 80% power; a 0.20 effect is shown to be missed |
| **Total** | **10 / 14** | **Rebuildable, boundary partial** |

Hard gates: D1 = 1 and D2 = 2, so the performance statistic is reportable **with the cost and PIT caveats**. D3 = 2 means the net figure is a real net figure under the stated 10 bps assumption, not a gross number.

## What a full audit would need

1. **A proof or disproof of the price slice's point-in-time property.** This is the binding gap. The retraction (C27) shows the team checked one path; it does not prove the slice.
2. **Publication-time rules for the six non-price slices**, especially filings and fundamentals, or an explicit "asserted event date" label.
3. **The model's knowledge cutoff** and a post-cutoff holdout or cutoff contrast.
4. **The 28-name selection rule and survivorship treatment.**
5. **Prompt hashes** so a third party can rebuild the exact contexts.

## What this does and does not show

- It does **not** show the paper leaks. It shows the boundary is partial, for the same reasons the five published pilots are partial.
- It does **not** show the paper is stronger than the five. The materials are unusually complete because the author controls them; a published paper with the same materials might score differently.
- It **does** show the rubric is not rigged against others: the project's own paper lands at 10/14, between P1 (10) and the clean band (12), with its own gaps named.

## Permitted sentence

> "Applied to the materials behind the LLM analyst overlay, the same 14-point rubric yields 10/14 — rebuildable with a partial boundary — with the price slice's point-in-time property, the non-price publication-time rules, and the model cutoff as the binding gaps; the cost basis and power reporting are stronger than in the five published pilots."

## Forbidden sentences

- "The overlay paper is leak-free."
- "The price slice is point-in-time."
- "The paper is better than the five published papers."

## Next action

The paper's own `NEXT-STEPS.md` already lists the price-slice proof and more dates. This checklist adds a third item: state the publication-time rule for each non-price slice, or label it as an asserted event date. That is a methods-appendix sentence, not new data.
