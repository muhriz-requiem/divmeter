# Leakage: a taxonomy and a protocol

"Look-ahead bias" is too coarse a term. Three different failures hide under it, and they require different evidence.

## 1. Pipeline leakage

The context sent to the model contains a fact that was not public at the decision time.

| Subtype | Example | Detectable? |
|---|---|---|
| Publication vs event time | A Q1 10-Q filed May 2 is joined to March 31 | Yes, with `published_at` |
| Effective-date confusion | A known June policy is treated as if it applied in April | Warning, not exclusion: the fact is knowable |
| Expired fact | A 2024 policy is used in 2026 | Warning: `expired_record`; stale, not unknowable |
| Restatement | A 2026 restatement overwrites the 2025 original | Yes, with versions |
| Future-dated text | A document mentions an event after `as_of` | Partly; heuristic (ISO dates, `YYYY/MM/DD`, month-name dates with a year, and 19xx/20xx year tokens; same-year prose dates without a year and relative phrases are missed) |
| Survivorship | Today's index members are used in 2020 | Yes, if membership history is stored |
| Benchmark timing | Close-to-open returns compared to close-to-close | Yes, if the window is explicit |

Pipeline leakage is **decidable given honest metadata**. Given the records and `as_of`, the audit can say whether a record was public. It cannot say whether the vendor's `published_at` is true. That distinction is why EDGAR records `published_at_source`, FRED records `published_at_basis`, and GDELT preserves raw `seendate`; a CSV `published_at` is an assertion, not a proof.

In a strict run, the store is the enforcement: a future record never reaches the prompt. `audit_context` is the second line of defense for manual contexts and `strict=False` red-team runs.

## 2. Evaluation leakage

The context is clean but the scoring is not.

| Subtype | Example | Detectable? |
|---|---|---|
| Outcome overlap | The outcome window starts before the decision | Yes, with explicit horizons |
| Date clustering | Ten dates treated as ten independent observations | Partly; report the cluster |
| Multiple testing | Twenty model variants, the best reported | Partly; pre-register and adjust |
| Feature look-ahead | A feature is computed with future data | Yes, with a data audit |
| Peeking | The analyst sees results before choosing the specification | Only with pre-registration |

Chronofence handles the mechanical parts (explicit `horizon_end`, between-date IC, entity-block permutation, power/MDES). The human parts (pre-registration, multiple testing) remain yours. Dates are treated as independent; overlapping horizons and serial correlation require HAC/Newey-West or a block bootstrap, and the MDES is approximate.

## 3. Model leakage (pretraining contamination)

The context is clean, the evaluation is clean, but the model already knows the outcome because the event was in its training data.

This is **not decidable** from the prompt. You can only build evidence.

| Test | What it gives you | What it does not |
|---|---|---|
| **Cutoff contrast** | Pre-cutoff IC vs post-cutoff IC | Not proof; the pre-period may be easier |
| **Recall probe** | The model's own report of post-`as_of` facts | Not proof; models hallucinate |
| **Anonymization** | Removes names, tickers, dates | May also remove signal |
| **Post-cutoff holdout** | The cleanest test | Requires waiting or using recent events |
| **Prospective run** | The gold standard | Slow |

`cutoff_contrast` is a helper, not an automatic test. Run it from `chronofence score --cutoff ...` on a scored run. The recall probe is exposed as `leakage.recall_probe(model, entity, as_of)` and needs a human to read the output.

The honest sentence is: *"The result is consistent with skill on post-cutoff events, but pretraining contamination cannot be excluded; the cutoff contrast is X and the recall probe is Y."*

## Test matrix

| Test | Target | Severity | False positive |
|---|---|---|---|
| `future_publication` | Pipeline | Error | None |
| `future_valid_from` | Pipeline / forward-looking | Warning | A known announcement that takes effect later |
| `expired_record` | Pipeline | Warning | A deliberately historical context |
| `future_event_time` | Pipeline | Warning | A forecast published before the event |
| `future_date_in_text` | Pipeline / forward guidance | Warning | Legitimate guidance |
| `multiple_versions` | Pipeline / revision confusion | Warning | A deliberate comparison |
| `prompt_perturbation` | Pipeline / future-dated text | Report | Forward-looking language |
| `cutoff_contrast` | Pretraining | Report | Easier pre-period |
| `recall_probe` | Pretraining | Report | Hallucination |

## Protocol

1. **Ingest with both times.** If a source has only an event date, stop and find the publication date. If it truly has none, mark it and treat it as suspect.
2. **Snapshot strictly.** Never pass a raw dataframe to a prompt. Build a `ContextBundle` from `store.snapshot(as_of)`.
3. **Audit the context.** Errors block the run; warnings go in the report.
4. **Run with a pinned model version and a cutoff policy.** Record both. `warn` keeps the run and flags it; `error` refuses decisions inside the training window; `allow` is only for a deliberate retrospective exercise.
5. **Score with the date cluster.** Report the number of independent dates, not the number of rows.
6. **Report the MDES.** A null with an MDES of 0.35 is a different claim from a null with an MDES of 0.05.
7. **Run a cutoff contrast.** If the effect is much stronger before the model's cutoff, say so.
8. **Prefer a prospective validation.** Even a small one.
9. **Publish the manifest.** Let someone else verify the boundary.

## The cutoff policy

`Runner(model_cutoff=..., cutoff_policy=...)` turns the model's knowledge horizon into a recorded property of the run:

| Policy | Behaviour | Use |
|---|---|---|
| `warn` | Runs, but adds a `pre_cutoff_decision` warning to the manifest | Exploratory work; you will report the caveat |
| `error` | Refuses to run a decision whose outcome window ends inside the training data | A clean, prospective design |
| `allow` | No check | A retrospective study where contamination is the object of study |

The cutoff is compared to `as_of + horizon_days`, not just `as_of`. A decision before the model cutoff whose outcome is realized after it is allowed; a decision whose outcome is already in the training data is flagged. The cutoff and horizon are stored in the run config and signature, so a run with a different policy is a different run.

## Verification is not truth

`chronofence verify` rebuilds each prompt from the stored template and context, rehashes snapshots listed in the manifest, and checks the manifest hash, ledger, and outcome anchor. A pass means the stored run is internally consistent. It does not mean the inputs are correct. A vendor's `published_at` can be wrong, and a backfilled store can be internally consistent. Publish the connector provenance field (`published_at_source` for EDGAR, `published_at_basis` for FRED, `seendate` for GDELT) and the connector version beside the manifest.

## What not to say

- "The model has no information." It may have ordering but no stable direction.
- "The score is significant." Significant against what null, on how many independent dates?
- "We controlled for look-ahead." With what test, on which records?
- "The model could not have known." Unless the events are after its cutoff, you do not know that.
