# Five-paper literature audit — protocol and plan

**Status:** protocol, not findings. Nothing in this file says that any paper leaks the future.
**Written:** 2026-12-14. **Executor:** to be named. **Chronofence commit:** record at execution time (the tree moves; see `audits/README.md` §9 on audit drift).
**Scope:** five published 2024–2026 papers on LLM equity analysis, analyst-style forecasting, or LLM trading, audited against Chronofence's point-in-time tests.
**Non-goals:** re-running the authors' full experiments; estimating their alpha; proving pretraining contamination; ranking authors.

> **Epistemic rule for this document.** Every factual statement about a paper carries a tag.
> `[V]` = verified by me on 2026-12-14 against the locator given (arXiv API entry, Crossref record, OpenReview record, or abstract text).
> `[U]` = unverified; must be extracted from the full text by the executor before it appears in any output.
> A cell marked `[U]` is **not** evidence of a defect. It is an empty cell.

---

## 1. What this audit can and cannot settle

Chronofence separates three failures (`docs/LEAKAGE.md`). The audit inherits that separation exactly, because collapsing them is how literature audits become accusations.

| Layer | Question | Decidable? | Chronofence instrument |
|---|---|---|---|
| **Pipeline leakage** | Did the prompt context contain a record that was not public at the decision instant? | Yes, given honest metadata | `store.snapshot(as_of)`, `audit_context`, `future_publication` (error) |
| **Evaluation leakage** | Is the scoring clean — outcome after decision, no overlap, dates not double-counted? | Mostly | `horizon_end`, `resolved_at` checks, `score` verdict caveats, MDES |
| **Model leakage** | Did the model already know the outcome from pretraining? | **No** | `cutoff_contrast`, `recall_probe`, post-cutoff holdout |

The audit's honest headline is therefore a **rebuildability rate**, not a leak rate:

> "Of five papers, *k* published enough temporal metadata to rebuild a decision context at all; of those, *j* reproduced their qualitative statistic with the fence on; and for *m* we can say nothing because the data or prompts are unavailable."

That sentence is publishable. "Three of five leak" is not, on this evidence.

---

## 2. Candidate set

Selection criteria: (a) published 2024–2026 with a verifiable identifier; (b) the unit of analysis is an equity decision, an earnings/analyst forecast, or a trading episode on equities; (c) there exists at least one *named* dataset, universe, or calendar window, so a snapshot boundary can in principle be drawn.

All seven identifiers below were resolved on 2026-12-14: the DOI redirect reached the expected publisher record (ACM and IEEE returned 403/202 bot walls at the correct DOI target; SSRN 403 likewise). A bot wall is not a missing record — re-check from a browser before claiming anything failed to resolve.

| # | Paper | Identifier (verified) | Venue / date | One-line reason it is auditable |
|---|---|---|---|---|
| P1 | He, Lv, Manela, Wu — *Chronologically consistent large language models* | DOI `10.1016/j.jfineco.2026.104374`; arXiv `2502.21206` | *Journal of Financial Economics*, 2026 `[V]` | The paper's own object is the knowledge boundary: it builds models trained only on text available at each date and reports next-day return prediction, so Chronofence's cutoff-contrast machinery can interrogate the claim that "lookahead bias is modest." `[V]` (abstract) |
| P2 | Fatouros, Metaxas, Soldatos, Karathanassis — *MarketSenseAI 2.0* | DOI `10.1109/icdmw69685.2025.00105`; arXiv `2502.00415` | IEEE ICDMW, 2025 `[V]` | Names an explicit universe and calendar window — S&P 100 over 2023–2024, plus S&P 500 in 2024 — which is the minimum needed to ask "what did the model know on each decision date?" `[V]` (abstract) |
| P3 | Zhang, Zhao, Xia, Sun, et al. — *A Multimodal Foundation Agent for Financial Trading* (FinAgent) | DOI `10.1145/3637528.3671801`; arXiv `2402.18485` | ACM SIGKDD, 2024 `[V]` | A trading agent with an explicit dual-level reflection and memory module over numerical, textual, and chart inputs — memory is exactly the component that can carry post-decision information into a decision. `[V]` (abstract) |
| P4 | Yu, Yao, Li, Deng, et al. — *FinCon* | DOI `10.52202/079017-4354`; arXiv `2407.06567` | NeurIPS 37, 2024 `[V]` | Multi-episode trading with "conceptual verbal reinforcement" that propagates beliefs between episodes; auditable question is whether belief updates are bounded by the decision date. `[V]` (abstract) |
| P5 | Xie, Han, Chen, Xiang, et al. — *FinBen* | OpenReview `loDHZstVP6` (NeurIPS 2024 Datasets & Benchmarks); arXiv `2402.12659` | NeurIPS 2024 D&B `[V]` | Aggregates 36 datasets and 24 tasks including stock trading, so leakage is a **dataset-level** property: which test sets were public before each evaluated model's cutoff. `[V]` (abstract, OpenReview venue) |

**Independent spot-check (2026-12-14):** the parent session opened arXiv `2502.21206` (P1, v3) and `2502.00415` (P2, v2) and confirmed the titles, authors, and abstract claims used above. The other three remain `[V]` at the identifier level from the agent's Crossref/OpenReview checks; full-text claims remain `[U]`.

**Watchlist — deliberately excluded from the five**

| Paper | Identifier | Why not in the five |
|---|---|---|
| Kim, Muhn, Nikolaev — *Financial Statement Analysis with Large Language Models* | SSRN `10.2139/ssrn.4835311`; arXiv `2407.17866` | The arXiv record (v3, last revised 2025-02-20) carries a co-author comment stating that inconsistencies were found in the data and analyses and that the working paper was temporarily withdrawn from circulation. Verified by reading the abstract page on 2026-12-14 `[V]`. It is a strong candidate for a **reproducibility case study**, but using it as one of five "published results" would be unfair to the authors and would import its status into our headline number. |
| Xiao, Sun, Luo, Wang — *TradingAgents* | arXiv `2412.20138` | No Crossref DOI located for a proceedings version `[U — venue unverified]`. Held as alternate for P4 if P4's full text proves unauditable. |

**Alternate pool if a paper is dropped:** TradingAgents (`2412.20138`); FinMem (`2311.13743`, first posted 2023-11-23, so it fails the 2024–2026 window on first-publication date `[V]`).

---

## 2.1 Pilot status

All five candidates now have intake and boundary reconstructions:

- P1, *Chronologically Consistent LLMs*: `audits/literature/p1-chrono-llm/`
- P2, *MarketSenseAI 2.0*: `audits/literature/p2-marketsenseai/`
- P3, *FinAgent*: `audits/literature/p3-finagent/`
- P4, *FinCon*: `audits/literature/p4-fincon/`
- P5, *FinBen*: `audits/literature/p5-finben/`

| Paper | Total (of 14) | Band | Binding gap |
|---|---:|---|---|
| P1 Chrono LLMs | 10 | Rebuildable, boundary partial | No cost model; no power table; raw newswire/CRSP licensed |
| P2 MarketSenseAI | 5 | Partially auditable | Decision day, publication times, cutoff, membership, full cost stack |
| P3 FinAgent | 4 | Partially auditable | Execution instant, cost model, GPT-4V cutoff |
| P4 FinCon | 4 | Partially auditable | Execution instant, cost model, snapshot, 42-stock pool |
| P5 FinBen | 2 | Unauditable at run level | No common decision instant (benchmark) |

P1 is **rebuildable with a partial boundary**: clean 4:00 p.m. EST news cutoff and t+1 close-to-close outcome, but no cost model or power table in the read text. P2 is **partially auditable**: monthly cadence but missing decision day, publication-time rules, cutoff, fills, and membership history. P3 and P4 state exact date ranges and daily cadence but no cost model or execution instant. P5 is **unauditable at run level**: a benchmark with no common decision instant, so only dataset-level provenance applies.

**None of the five pilots makes a leakage finding.** The cross-paper synthesis is in [`SYNTHESIS.md`](literature/SYNTHESIS.md).

## 3. Claim-extraction sheet

One row per *claim*, not per paper. A paper that makes four numeric claims gets four rows. Extract **only** from the published text, with a locator (section, table, figure, page). No cell may be filled from memory or from another paper's summary of it.

### 3.1 Field definitions

| Field | Definition | Acceptable evidence | Reject |
|---|---|---|---|
| `claim_id` | `P2-C3` style | — | — |
| `claim` | The single sentence the paper asserts, quoted or tightly paraphrased | Verbatim quote + locator | "They show LLMs work" |
| `dataset` | Named source(s): vendor, table, or corpus | Data section, appendix, or data-availability statement | "financial data" |
| `decision_date` | The instant at which the model's information set closes | Explicit sentence, or inferable from a rebalance rule | Absence of any statement (record as `not stated`) |
| `outcome_window` | Start **and** end of the realized outcome | Method section; the `horizon_end` equivalent | "future returns" |
| `model_cutoff` | Knowledge cutoff of the **exact** model version used | Model card or paper, cited by version string | A family name ("GPT-4") with no version |
| `cost_basis` | Commissions, spread, slippage, borrow, fill assumption, rebalance friction | Backtest section | "returns are net of costs" with no number |
| `statistic` | The reported number and its unit | Table/figure locator | A number with no table |
| `sample_size` | **Independent units**, counted correctly | See §3.2 | Row count, firm-day count, or trade count |
| `locator` | Page/section/table | — | — |
| `status` | `V` (quoted from text I read) / `U` (not yet extracted) | — | — |

### 3.2 Counting rule for `sample_size` — the field most often got wrong

Chronofence's inference is by **date cluster**, not by row (`docs/LEAKAGE.md` §2; `README.md` "Why rank IC, not accuracy"). So the extraction sheet records *three* numbers, and the audit's power section uses the third:

1. `n_rows` — decisions, firm-days, or trades as the paper counts them;
2. `n_entities` — distinct firms/tickers;
3. `n_dates` — distinct independent decision dates (or non-overlapping windows).

A paper reporting "120,000 firm-month observations" has `n_dates = 120` (months), not 120,000. If the paper never states its decision cadence, `n_dates` is `not stated` and the paper is **power-unassessable** — a category, not a criticism.

### 3.3 Working sheet (pre-filled only where the abstract supports it)

> Everything below marked `U` is an empty cell. Read the paper; do not fill from this file.

| id | paper | claim (short) | dataset | decision_date | outcome_window | model_cutoff | cost_basis | statistic | n_rows / n_entities / n_dates | status |
|---|---|---|---|---|---|---|---|---|---|---|
| P1-C1 | He et al. | ChronoBERT/ChronoGPT, trained only on time-available text, reach Sharpe ratios comparable to a much larger Llama model in next-day return prediction from financial news | news corpus `U` | next-day horizon; rebalance rule `U` | next-day return `U` (exact definition) | per-model, from cited model cards `U` | `U` | Sharpe ratio `U` (value + table) | `U` / `U` / `U` | partial `V` (claim text), rest `U` |
| P1-C2 | He et al. | "lookahead bias is modest" — framed as model- and application-specific | as C1 | as C1 | as C1 | as C1 | `U` | comparison of Sharpe across chrono vs non-chrono models `U` | `U` | claim `V`, support `U` |
| P2-C1 | Fatouros et al. | S&P 100, 2023–2024: cumulative return 125.9% vs index 73.5% | S&P 100 constituents (as-of date `U`) | `U` | 2023–2024 `V` | `U` | `U` — critical: no cost statement in abstract | cumulative return `V` (abstract) | `U` / ~100 `U` / `U` | partial `V` |
| P2-C2 | Fatouros et al. | S&P 500, 2024: Sortino 33.8% higher than market | S&P 500 (membership date `U`) | `U` | 2024 `V` | `U` | `U` | Sortino ratio `V` (abstract) | `U` / ~500 `U` / `U` | partial `V` |
| P3-C1 | Zhang et al. | FinAgent outperforms 9 baselines on 6 datasets, >36% average profit improvement; 92.27% return on one dataset | 6 datasets (stocks + crypto) `V` (count only) | `U` | `U` | `U` | `U` | profit / return `V` (abstract) | `U` / `U` / `U` | partial `V` |
| P4-C1 | Yu et al. | Manager–analyst multi-agent with verbal reinforcement improves single-stock trading and portfolio management | `U` | `U` | `U` | `U` | `U` | `U` | `U` | claim `V`, support `U` |
| P5-C1 | Xie et al. | 36 datasets / 24 tasks; GPT-4 strong on IE and stock trading; models struggle on forecasting and generation | 36 named datasets (list in appendix) `V` (count only) | per-task; no common decision date `U` | per-task `U` | per evaluated model — 15 LLMs `V` (count only) | n/a (no trading P&L claimed in abstract) `U` | task metrics `U` | `U` / `U` / n/a | partial `V` |

**Filling discipline.** If a paper's own text is ambiguous, record the ambiguity verbatim in a `notes` column rather than resolving it in the paper's favour or against it. "We use all available information" is an ambiguity, not a boundary.

---

## 4. Point-in-time / leakage checklist, mapped to Chronofence tests

Run once per paper. Each row produces a finding of exactly one type: `pass` / `fail` / `warn` / `not-stated` / `n/a`. `not-stated` is not `fail`.

### 4.1 Boundary construction (before any test can run)

| # | Question | Chronofence instrument | If it fails |
|---|---|---|---|
| B1 | Is there a stated instant at which the information set closes? | the `as_of` argument to `snapshot()` | `not-stated` → paper is unauditable at run level; consider dataset-level audit (P5 path) |
| B2 | For every source class (filing, news, price, fundamentals), is a **publication** time given, or only an event/period time? | `SourceRecord.published_at` vs `event_time` | if only event time: `published_at_source` must be recorded as an assertion; expect the classic fiscal-date join |
| B3 | Can the universe be reconstructed as of the decision date (index membership, listing status)? | payload membership history `[gap: no adapter — see §7]` | survivorship cannot be ruled out; record as `warn`, never `pass` |
| B4 | Are restatements/vintages distinguished from originals? | `version`, `logical_id`, `multiple_versions` | restated fundamentals used in an original-period backtest cannot be excluded |
| B5 | Is the outcome window disjoint from the decision instant and from the context? | `horizon_end`, `resolved_at`; `score` emits `horizon_overlaps` / `outcome_timing` | `fail` → evaluation leakage, independent of any model question |
| B6 | Is the reported return gross or net, and does the paper state fills, spread, slippage, borrow? | the `cost_basis` claim cell | absence is `not-stated`; do not impute a cost model and then call the result "net" |

### 4.2 Context audit

| # | Test | Code | Severity | What a hit means in a *paper* audit |
|---|---|---|---|---|
| C1 | Record published after `as_of` in the context | `future_publication` | error | Pipeline look-ahead, if the rebuilt context is faithful |
| C2 | `valid_from` after `as_of` | `future_valid_from` | warn | Possibly legitimate forward guidance; read the text |
| C3 | `valid_to` before `as_of` | `expired_record` | warn | Stale input, not unknowable input |
| C4 | `event_time` after `as_of` | `future_event_time` | warn | A forecast published before the event is fine; a fact is not |
| C5 | Dates in text after `as_of` | `future_date_in_text` | warn | Heuristic; legitimate forward-looking language trips it |
| C6 | Two versions of one `logical_id` in one context | `multiple_versions` | warn | Revision confusion |
| C7 | `logical_id`s differing only by case | `duplicate_logical_id` | warn | Revisions will not dedupe |
| C8 | Strict mode off | `non_strict_run`, `contaminated_snapshot` | error | Red-team run only; the manifest records `strict` and `contaminated` |

### 4.3 Model-adjacent tests — suspicion only

| # | Test | Invocation | Permitted conclusion | Forbidden conclusion |
|---|---|---|---|---|
| M1 | Cutoff contrast (pre- vs post-cutoff IC) | `chronofence score --db … --run-id … --cutoff YYYY-MM-DD` | "Skill is concentrated before the cutoff; contamination cannot be excluded" | "The model cheated" |
| M2 | Recall probe | `leakage.recall_probe(model, entity, as_of)` — manual review | "The model volunteered post-`as_of` facts; reviewed by a human" | "Therefore the paper leaks" |
| M3 | Prompt perturbation | `leakage.prompt_perturbation` | "Result is/is not stable to surface changes" | "Stable ⇒ uncontaminated" |
| M4 | Post-cutoff holdout | design choice at rebuild time | the cleanest available evidence | proof, unless the holdout is genuinely prospective |
| M5 | Anonymization | strip ticker/name/date | removes one channel of recall | removes nothing if the numbers are identifying |

**Order matters.** M1–M5 are only interpretable *after* C1–C8 pass. A cutoff contrast on a context that already failed `future_publication` measures nothing.

---

## 5. Audit procedure

Eight stages. Each stage writes an artifact into `audits/literature/<slug>/`. A stage does not start until the previous stage's artifact exists, because the most common failure in this kind of audit is a conclusion that outruns its ledger.

**Stage 0 — Intake (30 min/paper).**
Confirm identifier and version (arXiv v-number *and* the published version — they differ). Download the published PDF where lawful; otherwise record the DOI, the version you read, and the access date. Record the retrieval date in `intake.md`.

**Stage 1 — Claim extraction (60–90 min/paper).**
Fill §3.3. Target: 3–6 claims per paper. Stop at the claims that carry the paper's headline. Every cell either quoted-with-locator (`V`) or `U`.

**Stage 2 — Boundary reconstruction (60–120 min/paper).**
Answer B1–B6. Produce `boundary.md` containing: the decision instant, the source classes, the publication-time source for each, and an explicit list of what could not be reconstructed. This file is the audit's real product.

**Stage 3 — Rebuild (variable).**
Map the paper's information set onto `SourceRecord`s; ingest with `event_time` **and** `published_at`; snapshot at each decision date; run `audit_context` on every context. Use the EDGAR connector for filings (`acceptance timestamp` → `published_at`, `period of report` → `event_time`), GDELT (`seendate`) for news, and FRED/ALFRED vintages for macro series. Prices and index membership are still roadmap adapters — where absent, say so and downgrade the claim (§7).

**Stage 4 — Re-run the paper's statistic.**
Where prompts and model versions are recoverable, replay. Where they are not, recompute the *statistic* from the paper's stated construction using our own snapshot. Record which of the two you did; they are not the same evidence.

**Stage 5 — Score and power.**
`chronofence score --run-id … --design-sd … --cutoff …`. Report: mean rank IC, `n_dates`, permutation p (entity-block where usable), randomization interval, MDES at 80%, and the power table. Never report a mean IC without `n_dates` and MDES beside it.

**Stage 6 — Adversarial self-review (45 min/paper).**
A second reader answers, in writing: (i) which of my findings would survive if the paper's own metadata were honest? (ii) did I rebuild the paper, or a paper I found easier to rebuild? (iii) is any `not-stated` cell actually stated somewhere I did not read? Question (ii) is the one that kills literature audits.

**Stage 7 — Publication package.**
`claims.md` (extracted), `boundary.md`, `score.json`, `manifest.json`, `repro.md` (exact commands, versions, hashes), `review.md` (adversarial pass), and a three-sentence summary that a journalist could not misquote.

**Stop rules.** Stop and report `unauditable` if (a) the licensed data cannot be lawfully obtained; (b) the paper does not state a decision cadence and no cadence can be inferred from its rebalance rule; (c) prompts or model versions are unavailable **and** the claim depends on model-specific behaviour. Substituting a proxy dataset and then reporting the paper as failed is prohibited.

---

## 6. Scoring rubric

Score each dimension 0/1/2. Total 0–14. Score what is **evidenced**, not what is plausible.

| # | Dimension | 0 | 1 | 2 |
|---|---|---|---|---|
| D1 | Decision boundary | No instant stated | Instant stated, sources' publication times not | Instant + publication time per source class, restatements versioned |
| D2 | Outcome-window integrity | Window overlaps decision | Disjoint, start ambiguous | Disjoint, explicit `horizon_end`, no overlap across decisions |
| D3 | Cost basis | None | "Net of costs" with no numbers | Commissions + spread/slippage + fill assumption stated; borrow if short |
| D4 | Inference | Point estimate only | SE/CI, no date clustering | Date-cluster inference, null distribution, multiplicity acknowledged |
| D5 | Pretraining handling | Not mentioned | Cutoff mentioned, no test | Post-cutoff holdout or cutoff contrast reported; cutoff per model version |
| D6 | Reproducibility | No code/data | Code or data, not both | Code + data access path + prompts/versions pinned + hashable artifacts |
| D7 | Power | No `n_dates` | `n_dates` derivable | `n_dates` stated, MDES or power reported, nulls interpreted against it |

**Bands (deliberately conservative):**

| Total | Band | Meaning |
|---|---|---|
| 12–14 | **Rebuildable, boundary clean** | Statistic can be checked; report survives or attenuates with a stated reason |
| 8–11 | **Rebuildable, boundary partial** | Rebuild possible with recorded substitutions; findings carry `warn`s |
| 4–7 | **Partially auditable** | One or two tests runnable; publish as `partial`, with the missing cells named |
| 0–3 | **Unauditable** | Report `unauditable`. **Not** a negative finding about the authors |

**Two hard gates, independent of total:**

1. If D2 = 0, no performance statistic from that paper is reportable in the audit, regardless of D1/D3–D7.
2. If D1 = 0 **and** the paper's claim is model-specific, the audit may report a *dataset-level* leakage observation (P5 path) but must not attribute anything to the paper's method.

**Anti-Goodhart clause.** An executor who knows the rubric can raise a score by writing prose. The defence is Stage 6 and the requirement that every D-score cites a locator. A rubric score with no locator is void.

---

## 7. Power, MDES, and what a null would mean

### 7.1 The numbers that constrain the audit

From `audits/statistics-audit.md` (R3 and §C), these are properties of the tool as it stands:

- MDES requires **at least three dates** and a non-zero between-date sd; below that it returns `nan` (correctly).
- MDES computed from the **observed** sd is post-hoc and understates the design requirement. The audit's own example: a near-constant six-date panel reports `MDES_80 = 0.082`, while the same design at a plausible sd of 0.35 requires roughly `0.49`. Realized power at the reported MDES was 0.74–0.78 for n = 3–6, not 0.80.
- Therefore: **always pass `--design-sd`** when auditing someone else's panel, and state the design sd as an assumption, not a measurement.
- The HAC interval is reported but is not the verdict gate at small n (anti-conservative there). The entity-block randomization test is the gate when usable.

### 7.2 Practical consequences for five-paper audits

1. **Most papers will be underpowered at the audit's n, not at theirs.** A monthly-rebalanced two-year study has ~24 dates; a daily one has ~500 rows that behave like far fewer independent observations. Compute `n_dates` before computing anything else.
2. **A "null" in our rebuild is almost never evidence against the paper.** With `n_dates` in the low tens and sd ≈ 0.35, MDES sits in the 0.2–0.5 rank-IC range. Reporting "no signal" there means "no signal above ~0.3", which is compatible with a real but modest effect.
3. **A "detected" result in our rebuild is also weak**, because a rebuild that inherits the paper's own selection of specification inherits its multiple-testing problem. One specification, one dataset, one null.
4. **Zero between-date variance is a degenerate panel** and is reported as "not evidence", never as certainty (`evaluate.py` verdict `degenerate: … not evidence`).

### 7.3 Null interpretation table — write one of these, verbatim, in every per-paper report

| Situation | Permitted sentence | Forbidden sentence |
|---|---|---|
| Fence on, effect present, `n_dates` ≥ 20 | "With the fence on, the reported statistic survives at n = X independent dates (MDES = Y)." | "The paper is valid." |
| Fence on, effect absent, `n_dates` < 20 | "We do not detect the reported effect at n = X; the MDES is Y, so effects smaller than Y are not excluded." | "The result does not replicate." |
| Effect present pre-cutoff, absent post-cutoff | "Skill is concentrated in the pre-cutoff period; pretraining contamination cannot be excluded." | "The model memorized the answers." |
| Cannot rebuild | "The paper does not publish enough temporal metadata to rebuild a decision context; we report it as unauditable." | "The paper hides its data." |

### 7.4 What a null would mean for the *product* claim

`docs/PRODUCT.md` asserts that "a striking number of results are unfalsifiable" and `docs/ROADMAP.md` lists "how many published LLM-finance results survive a strict fence?" as an open question. This audit is the first test of that premise, and it must be allowed to return **zero**. If all five papers are rebuildable and boundary-clean, the finding is: *the leak problem is not demonstrated in this sample*, and the product's market claim needs re-scoping to the pipeline-level failures Chronofence can actually decide. A protocol that cannot return that answer is not an audit.

---

## 8. Ethics, licensing, reproducibility

### 8.1 Ethics

1. **Audit the artifact, not the author.** Every public sentence names a paper, a version, and a locator; none names a person as careless.
2. **Right of reply before publication.** Send the draft finding and the reproduction commands to the corresponding author, with a 14-day window, and record the response verbatim in `review.md`. Publish the response whether or not it is favourable.
3. **No "leak" without a rebuilt context.** The word `leak` in an output requires a Stage 3 artifact and a Chronofence finding code. Otherwise the word is `unreconstructible`.
4. **Recall probes are private until reviewed.** Model output that appears to recite post-`as_of` events can be fluent hallucination; it is also potentially defamatory when attached to a named paper. Two humans read it before it leaves the folder, and public outputs use entity codes, not tickers.
5. **Do not imply misconduct from unavailability.** Paywalled data, withdrawn code, and missing prompts are ordinary.
6. **Disclose the conflict.** Chronofence is the instrument *and* the interested party; `docs/PRODUCT.md` wants this literature to be leaky. That is stated in the paper-level report, not buried.
7. **Corrections log.** A `CORRECTIONS.md` in the audit folder, append-only, each entry dated with what changed and why.

### 8.2 Licensing and data handling

| Item | Rule |
|---|---|
| Published PDFs (Elsevier, IEEE, ACM) | Do **not** commit the PDF. Commit the DOI, version, access date, and a content hash. Quote only what fair use / the publisher's terms allow, and keep quotes short. |
| arXiv versions | Check the per-paper license before redistributing anything beyond a quote; default to hash + locator. |
| CRSP / Compustat / IBES / Refinitiv | Licensed, non-redistributable. Derive statistics only; never commit rows. If the audit's rebuild needs them, either obtain a licence or declare the paper `partially auditable`. |
| SEC EDGAR | Public; the connector's rate limit and `User-Agent` requirement still apply. |
| GDELT | Public; the 250-article request cap and noisy relevance are documented limits (`docs/CONNECTORS.md`), not hidden ones. |
| Author code | Use under its stated licence; never vendor it into Chronofence; record the commit hash you ran. |
| API keys | Never in the repo or in a manifest. `FRED_API_KEY` is not stored in the repository; build fixtures first. |

### 8.3 Reproducibility contract — required in `repro.md`

Every per-paper report must let a third party reproduce the audit without asking us anything:

1. Chronofence commit hash **and** `chronofence --version`.
2. The exact commands, in order, including `--design-sd` and `--cutoff`.
3. The run's `manifest.json` and its hash; the SQLite store hash after `close()` (checkpointed, so the `-wal` file is not part of the artifact — `README.md` design principle 5).
4. `published_at_source` for every connector-sourced row, and the connector version. A CSV `published_at` is an assertion, not a proof (`docs/LEAKAGE.md` §"Verification is not truth").
5. Model identity as a **version string**, plus temperature/seed/parameters, the prompt hash, and the cache key.
6. `verify` output. State plainly: verification means the same inputs produce the same prompts and scores. **It does not mean the inputs are true.**
7. The retrieval date for every external artifact, and the paper's arXiv v-number alongside its published version.
8. A `divergences.md`: every place our rebuild knowingly differs from the paper's construction, and the direction of the expected bias.

### 8.4 "Do not write" list

- "The model could not have known." — Unless the events post-date its cutoff, you do not know that.
- "We controlled for look-ahead." — With what test, on which records?
- "The score is significant." — Against what null, on how many independent dates?
- "The paper's data is unavailable, so the result is unsupported." — Unavailable is not unsupported.
- "Chronofence verified the paper." — The manifest verifies prompts and scores, never data.

---

## 9. Known gaps that limit this audit

Recorded here so the executor does not discover them mid-run and improvise.

| Gap | Consequence | Mitigation |
|---|---|---|
| No price adapter (roadmap: Polymarket, prices); FRED/ALFRED now exists | Outcome windows and any return statistic cannot be rebuilt end-to-end | Rebuild the **boundary** only; score nothing; mark the performance claim `partially auditable` |
| No index-membership history | Survivorship cannot be tested (B3) | Never score D1 = 2 when the universe is a current-membership list; State the limitation |
| `published_at` is asserted, not proven | A faithful rebuild of a dishonest timestamp still passes the fence | Publish `published_at_source`; report the assertion, not a verdict |
| Pretraining contamination undecidable | M1–M3 produce suspicion only | Phrase every model-leakage finding as suspicion with the test named |
| HAC/CI not clustered under persistent effects (`audits/README.md` open item 4) | Printed intervals are not clustered CIs | Use the entity-block gate; report the iid/HAC numbers as transparency only |
| Manifests unsigned | "Verified" ≠ attested by a third party | Say "manifest verified", never "data verified" |
| Audit drift (`audits/README.md` §9) | Line numbers and hashes move | Cite commit hashes, re-run probes before external publication |

---

## 10. Decision log (fill during execution)

| Date | Paper | Stage reached | Decision | Reason | Artifact |
|---|---|---|---|---|---|
| | | | | | |

---

## 11. The five most important protocol decisions

1. **Report a rebuildability rate, not a leak rate.** The only decidable question at paper level is whether a point-in-time context can be reconstructed; the headline number is "k of 5 rebuildable", and pretraining contamination is reported as suspicion with the test named. This is the single decision that keeps the audit publishable.

2. **`not-stated` is a distinct finding from `fail`, and only `fail` counts against a paper.** Every checklist row resolves to `pass` / `fail` / `warn` / `not-stated` / `n/a`, and the score sheet records the empty cells as empty. Collapsing the two is how a literature audit becomes an accusation.

3. **No performance statistic is scored until `horizon_end`/`resolved_at` integrity passes.** D2 = 0 hard-gates the paper's headline number regardless of every other dimension, because evaluation leakage invalidates a statistic even when the context is clean.

4. **Power is computed from `n_dates` with a supplied `--design-sd`, and every null is published beside its MDES.** The statistics audit shows the observed-sd MDES understates the design requirement by roughly 6× in a near-constant panel; a null without MDES therefore misrepresents the evidence rather than merely omitting detail.

5. **The protocol must be able to return "the premise is not supported".** If all five papers survive, the finding is that pipeline leakage is not demonstrated in this sample and `PRODUCT.md`'s market claim needs re-scoping — stated in advance, in this file, so that the result cannot be quietly reinterpreted after the fact.
