# Methods critique — the audit auditing itself

**Status:** agent red-team of the audit's method, 2026-12-14. It is not a review of the five papers. No leakage finding. The point is to state the objections a skeptical reader will raise before they raise them.

## 1. The sample is purposive, so the rate is not a population estimate

**Objection:** five papers chosen because they name a universe and a date window cannot support "1 in 5 papers is rebuildable".

**Response:** accepted, and the synthesis says so. The headline is conditional on the selection rule and is an **upper bound** on the field. The correct sentence is "in this purposive sample", never "in LLM-finance papers". A random sample is the next study, not this one.

**Severity:** high for generalization, low for the artifact's actual claim (a protocol plus five worked examples).

## 2. Equal weights make a cost gap equal to a boundary gap

**Objection:** D3 (cost) and D1 (decision boundary) each contribute 0–2 to a 14-point total, so a paper with no cost model can tie a paper with no decision instant. That is not how evidential weight works.

**Response:** partly accepted. The two hard gates already encode the asymmetry: D2 = 0 bars the performance statistic, and D1 = 0 bars model-specific attribution. D3 = 0 does **not** bar the statistic; it bars the word "net". The total is a reporting-completeness index, not a truth score. The fix is to publish the **dimension profile** beside the total, which `scores.csv` does, and to quote the profile when the total would mislead.

**Severity:** medium. Do not rank papers by total alone.

## 3. "Rebuildability" conflates what is reported with what is accessible

**Objection:** P1 reports a clean boundary but depends on licensed CRSP and Dow Jones data; P2 reports less but its inputs are more accessible. A single word hides the difference between "the paper did not say" and "we cannot get the data".

**Response:** accepted in part. The boundary question (B1–B6) is about **reported** metadata; the Stage 3 question is about **access**. The audit currently stops at the first and calls the result rebuildability. A stricter vocabulary would separate:
- **reported** — the paper states the instant, sources, and costs;
- **accessible** — a third party can lawfully obtain the inputs;
- **rebuilt** — a context was actually reconstructed and audited.

None of the five reaches "rebuilt"; one reaches "reported + partially accessible"; three reach "reported partially"; one is "not reported". The synthesis should use this three-way distinction, not collapse it.

**Severity:** high for precision, medium for the headline (the counts would not change, but the label would).

## 4. HTML is not the paper

**Objection:** arXiv HTML drops table layout, equations, captions, and sometimes appendices. A `not-stated` cell may be stated in the PDF.

**Response:** partly mitigated. The P2 PDF was checked (10 pages, no appendix, same omissions); the P3/P4 HTML appendices were searched for cost strings with no hit. P1's and P5's appendices were read in the HTML. The published IEEE/Elsevier/NeurIPS versions remain unread. A `not-stated` cell means "not in the read text", which each intake says.

**Severity:** medium; the cost finding is an absence finding and is the most exposed.

## 5. One agent, no blinding, and the agent knows the hypothesis

**Objection:** the auditor is the instrument's author and knows the expected result (papers under-report). That is a conflict of interest.

**Response:** disclosed in the synthesis and in every review. Mitigations: every score cites a locator; the exact D1–D7 profiles are pinned by a test; an independent agent second pass corrected two cells; the same rubric applied to the project's own paper returns 10/14, not a clean score. None of these is a substitute for a human reader.

**Severity:** high until a human reads the package.

## 6. Scores can inflate or deflate, and the prose can drift from the ledger

**Objection:** a rubric is easy to game by writing reasons after the fact.

**Response:** the anti-Goodhart clause requires a locator per cell. Three cells were corrected after review: P1 D7 (2→1), P2 D3 (2→1), P5 D6 (2→1). The synthesis initially contradicted P1's D5 = 2 and P1's Ledoit–Wolf tests; both were fixed. The remaining risk is a **compensating pair** of edits; the test now pins each paper's full profile, so that specific failure is caught.

**Severity:** medium; human review is the remaining check.

## 7. The hard gates are asymmetric in a way a reader may miss

**Objection:** D2 = 0 bars the statistic, but D3 = 0 does not, so a paper with no cost model still gets a reportable number with a caveat. Why is an outcome-window failure worse than a cost failure?

**Response:** because the two failures are different kinds. An overlapping outcome window invalidates the **measurement** (the number does not measure what it claims); a missing cost model limits the **interpretation** (the number is gross, not net). The gate encodes that distinction. The caveat must travel with the number, which the permitted sentences enforce.

**Severity:** low, if the distinction is stated.

## 8. "No leakage finding" can be read as "no leakage"

**Objection:** the audit's most repeated sentence is a null, and a reader may hear "these papers are clean".

**Response:** the synthesis says "no pilot attempted a Stage 3 rebuild; four lack the metadata to try". That is the correct sentence. "No finding" is not "no leakage", and the package should never use the second.

**Severity:** high for public communication; the wording is already correct in the synthesis, but a journalist could still misquote it.

## What would convince a skeptical reader

1. **One Stage 3 rebuild**, even partial, on a paper with lawful inputs. None exists.
2. **A human second reader**, not an agent, on the five boundaries.
3. **Author replies** to the three specific asks (decision instant, publication rule, model/cost).
4. **A random sample**, or at least a sixth paper chosen without regard to auditability.
5. **The published PDFs**, not only the arXiv HTML.

## Verdict

The method is fit for a **reporting-completeness audit with a protocol and worked examples**. It is **not** fit for a leakage-rate estimate, a ranking of authors, or a claim about the field. The synthesis says this; this note says why a reader should believe it.
