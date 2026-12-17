# Independent audits

These are adversarial reviews by separate agents. They are **not source**; they
are evidence about the source, and none is human peer review. Line numbers refer
to the tree at review time and may drift after fixes. Reports dated before
2026-12-16 refer to the project by its former working name, Chronofence; the
package is now Divmeter 0.2.0. Dated reports and their quoted findings are kept
as historical records, while current code/probes use the new name.

| Audit | File | Status |
|---|---|---|
| Temporal semantics | [`temporal-audit.md`](temporal-audit.md) | Critical and high findings fixed; probes re-run |
| Product claims | [`product-audit.md`](product-audit.md) | Claims tightened; open items listed below |
| SEC EDGAR connector | [`edgar-audit.md`](edgar-audit.md) | High/medium connector findings fixed; redirect tested directly |
| Statistics / estimator | [`statistics-audit.md`](statistics-audit.md) | High/medium findings fixed; probes re-run |
| Security / robustness | [`security-audit.md`](security-audit.md) | High/medium findings fixed |
| Five-paper literature audit | [`literature/README.md`](literature/README.md); [`literature/SYNTHESIS.md`](literature/SYNTHESIS.md); [`literature/scores.csv`](literature/scores.csv) | All five pilot intakes, boundaries, and Stage 6 reviews; 1/5 rebuildable-partial, 3/5 partial, 1/5 unauditable; P1's headline table re-ran (4.80/4.92); no leakage findings |
| Self-audit: LLM analyst overlay | [`self-audit-llm-analyst-overlay.md`](self-audit-llm-analyst-overlay.md) | Same rubric on the project's own paper materials: **10/14**, boundary partial; price-slice PIT and model cutoff are the binding gaps; no leakage finding |
| Premise challenge (2026-12-14) | [`premise-challenge-2026-12-14.md`](premise-challenge-2026-12-14.md) | Adversarial self-audit plus independent agent pass; P0 verification/scoping/connector/runner/statistics defects fixed in 0.1.2 with regression tests; residual limits in [`docs/LIMITATIONS.md`](../docs/LIMITATIONS.md) |

The probes are in this folder and are read-only against the package. Some are
written as **defect detectors**: `[PASS]` means the defect is present, `[FAIL]`
means it is gone. Read the printed values, not the labels.

## Temporal audit — fixed

| Finding | Fix |
|---|---|
| T1 expired revision resurrected the original | Selection is now by `(published_at, version)` only; an expired revision is kept and flagged `expired_record` |
| T2 forecast could disagree with the stored decision | Decisions are immutable; forecasts are parsed from the persisted response |
| T3 model version bump reused the old run/cache | `model.version` and a full model fingerprint are in the run signature and cache key |
| T4 `strict=False` was not surfaced | `non_strict_run` and `contaminated_snapshot` are errors; manifest records `strict` and `contaminated` |
| T5 date-only/entity-case tags dropped records | Calendar-date comparison and casefolded entity matching |
| T6 `strict=False` always failed verify | Verifier replays the recorded mode |
| T7 snapshot hash ignored excluded rows | Hash covers selected and excluded records plus contamination |
| T8–T23 | Addressed where practical: empty filters, limit drops, late-ingest warning, duplicate logical ids, date-boundary cutoff, int dates, deterministic set hashing, prompt rebuild, cache-key check |

## EDGAR audit — fixed

| Finding | Fix |
|---|---|
| F1 future `valid_from` on DEF 14A | `valid_from = min(event_time, published_at)` |
| F2 re-ingest with `--include-text` conflicted | Text records are version 2; metadata is version 1 |
| F3 fallback used 23:59 UTC on an Eastern date | Fallback is 05:00 UTC the next day |
| F4 one bad filing aborted the batch | Per-row errors are collected; text failures keep metadata; `max_bytes` raised to 64 MB |
| F5 form filtering was brittle | Prefix matching covers `10-K`, `10-K/A`, `10-K405`, `10-KT`; `forms="all"` works |
| F6 redirect allowlist was checked after the request | A redirect handler validates the target before following; empty allowlist fails closed |

## Statistics audit — fixed

| Finding | Fix |
|---|---|
| Zero-variance panel reported as certainty | `summarize_ic` marks it `degenerate`; the verdict says "not evidence"; no t or MDES is fabricated |
| CI escaped [-1, 1] | CI endpoints are clipped to the correlation range |
| Verdict depended on permutation budget | The verdict uses an entity-block null t and the CI; permutation p is reported beside it |
| Persistent entity effects inflated false positives | An entity-block permutation null and randomization interval are computed when an entity column exists |
| Degenerate date made the permutation `nan` | Degenerate dates are dropped from both observed and null |
| Permutation p depended on row order | Groups and pairs are sorted deterministically before shuffling |
| MDES from two dates was absurdly small | MDES/power require at least three dates and a non-zero between-date sd; `--design-sd` lets the researcher supply a defensible design value |
| Verdict still depended on permutation budget at very small B | The threshold is `max(0.05, 1/(B+1))`, so an extreme panel is labeled consistently |
| Entity-block null could fail silently | It now returns `usable`, `reason`, `n_common`, and `n_dates`; duplicate `(date, entity)` rows mark it unusable |
| `brier`/`log_loss` truncated silently | Length, range, and label validation; empty input returns `nan` |
| `spearman` accepted `NaN` | Non-finite input returns `nan` |
| Power-table seed collisions | Seeds are index-based |
| `resolved_rows` conflated with IC rows | The report prints `ic_rows` separately |

## Security audit — fixed

| Finding | Fix |
|---|---|
| S-01 `verify` did not attest the score | Decisions store `response_hash`; forecasts store `forecast_hash`; verify checks both and reports mismatches |
| S-02 `demo --force` deleted any file | Only a real SQLite demo store (all `source == "synthetic"`) can be replaced; research stores and non-SQLite files are refused |
| S-03 provider key fallback leaked the wrong credential | If `api_key_env` is set but unset, the client raises instead of falling back to `OPENAI_API_KEY` |
| S-04 `Authorization` followed cross-host redirects | A same-host redirect handler refuses cross-host redirects; `http://` base URLs require `allow_http=True` |
| S-08 outcome timing was unenforced | `set_outcome` rejects `resolved_at < as_of`; verify and score report outcome-timing errors |

## Product audit — claims tightened

- The fence is described as **explicit and auditable**, not as a validator of vendor timestamps.
- `valid_from`/`valid_to` are warnings, not knowledge gates. A future-effective policy is visible; an expired fact is stale, not dropped.
- The cache key is stored on each decision and covers the full model fingerprint.
- `verify_run` rebuilds prompts from the template and context, and checks the cache key.
- Cutoff contrast is wired to `chronofence score --cutoff`; the recall probe is documented as a manual helper.
- The demo is documented as a tautology; the quickstart no longer prints a rigged "detected."
- Statistical caveats (iid dates, approximate MDES, HAC/block bootstrap) are in the README and leakage doc.
- The name is marked provisional; a trademark/package check is required before launch.

## Still open

1. **Signed external manifest.** The current manifest is hash-linked but not signed or timestamped.
2. **Name clearance.** The working name is provisional; check trademarks/package names before public launch.
3. **Market-price, coverage, and prediction-market adapters.** Roadmap only.
4. **CI coverage under persistent effects.** The entity-block null calibrates the verdict and reports a randomization interval, but the printed iid/HAC CI is not a clustered CI. Overlapping horizons and strong entity persistence still need a block bootstrap or a dedicated panel model.
5. **Recall-probe automation.** The helper exists; a review queue does not.
6. **Snapshot performance.** A full-table scan plus Python grouping is fine for thousands of rows, not millions.
7. **Immutable run history.** A same-config rerun updates the manifest; use distinct run IDs for immutable evidence.
8. **Audit revision drift.** Reports pin earlier revisions; cite hashes, not line numbers; re-run before external publication.

## Reproduce

```powershell
python -m pytest -q
python audits/probe_core.py
python audits/probe_runner.py
python audits/probe_text.py
python audits/probe_runid.py
python audits/probe_edgar_offline.py
```

The EDGAR live probe needs a contact `User-Agent` and makes real SEC requests; run it sparingly.
