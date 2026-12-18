# Changelog

## 0.2.1 — 2026-12-18

Integrity and external-panel follow-up from the 2026-12-18 evaluation.

- External panels: new `divmeter.evaluate.evaluate_panel(rows, ...)` scores an archived or third-party forecast panel (for example a paper's decision-audit CSV) with the same per-date rank IC, within-date and entity-block permutation nulls, MDES, power table, and entity-block verdict/fallback as `evaluate_run`. It is a statistical audit only (`verification_passed=None`) and does not verify prompts or snapshots.
- Forecast metadata: re-saving an existing forecast with refreshed metadata now updates the owning run's manifest ledger and `manifest_hash` in the same transaction, returns the refreshed metadata, and keeps `verify` passing. Previously a documented metadata-only refresh made the run `unverified` with a ledger mismatch.
- Verification: `verify_run` now reports a manifest mismatch when the stored `runs.config` column differs from `manifest["config"]` (for example a tampered `question` or `entities` field).
- Packaging: `MANIFEST.in` now includes the `research/` pilots (`*.md`, `*.py`, `*.csv`, `*.json`) in the source distribution.
- Docs: added [`docs/USE-CASES.md`](docs/USE-CASES.md) with worked recipes for the four README use cases; corrected the demo table count (7 user tables plus SQLite's internal `sqlite_sequence`) and the demo-row wording in `PORTFOLIO.md`.
- Tests: 176 tests; no runtime dependencies added.

## 0.2.0 — 2026-12-16

Rename release; no behavior changes from 0.1.2.

- Project, GitHub repository, distribution, import package and CLI renamed from Chronofence to **Divmeter**: `pip install divmeter`, `import divmeter`, `python -m divmeter`, console script `divmeter`.
- Compatibility surfaces renamed: base error class `DivmeterError`, default store path `divmeter.sqlite3`, environment variable `DIVMETER_USER_AGENT`, and run manifest/config key `divmeter_version` (was `chronofence_version`).
- Docs, current design notes, tests, CI, examples, audit probe scripts, and research runners updated to the new name; `CITATION.cff` version and title updated.
- Historical provenance retained: CHANGELOG entries before 0.2.0, dated audit reports, and research result files generated under 0.1.2 keep the former working name Chronofence.
- Name status: preliminary screen on 2026-12-16 found no exact package/registry, GitHub repository, company, or trademark match and no DNS on common domains; this is not legal clearance and common `.com` was not reserved. PyPI publication remains deferred.
- Tests: 172 tests; no runtime dependencies added.

## 0.1.2 — 2026-12-14

Premise-challenge follow-up (see `audits/premise-challenge-2026-12-14.md`); fixes the P0 defects found by the independent agent pass and primary probes.

- Verification: `runs.manifest_hash` binds manifest evidence; `verify` requires ledger, outcome anchor (`manifest["outcomes"]` over all outcome-event hashes), snapshot hashes for every configured date, and leakage-manifest consistency. Outcome wipe + forecast clear, manifest leakage/snapshot edits, and ledger removal now fail. `evaluate_run` verifies first and prefixes failures with `unverified run:`.
- Entity scoping: `ContextBundle.from_snapshot` and the runner share `scope.record_matches_entity`; matching normalises case/CIK/numeric ids; EDGAR records store `ticker` on ticker fetches; untagged records are excluded from entity contexts unless `allow_untagged=True` or `shared=True`, with an `untagged_record` warning in every entity run.
- EDGAR: `acceptanceDateTime` ending in `Z`/without offset is parsed as America/New_York wall time and converted to UTC (`acceptance_time_basis = eastern_assumed`, conservative late bias); explicit offsets honoured; fallback documented and coded as 05:00 UTC next day; provenance docs aligned (EDGAR `published_at_source`, FRED `published_at_basis`, GDELT raw `seendate`).
- GDELT: `query` excluded from payload identity; CLI skips URLs already stored across repeated queries and reports skipped counts; multi-query duplicate URL no longer raises `RecordConflict`.
- Runner/cache: parser fingerprint in run signature/config; a failed rerun never downgrades a `complete` run or overwrites its manifest; `CallableModel` fingerprint includes a static callable fingerprint; `EchoModel` fingerprint includes `cutoff`.
- Outcomes/statistics: `set_outcome` rejects `resolved_at < horizon_end`; `evaluate_run` flags resolved-before-horizon; entity-block reports `distinct_permutation_bound` and a small-panel warning for `n_common <= 7`.
- Docs: `docs/LIMITATIONS.md` rewritten for 0.1.2; README/PRODUCT/CONNECTORS/ARCHITECTURE/LEAKAGE/PORTFOLIO/ROADMAP claims aligned; v0.4 cloud and v1.0 standard/badge frozen; 172 tests including `tests/test_premise_fixes.py`.

## 0.1.1 — 2026-12-14

- Entity scoping: `ContextBundle.from_snapshot` now uses the same entity/date rule as the runner; records tagged for another entity or date are filtered out.
- Integrity: forecasts are immutable and re-saving preserves outcomes; outcomes are append-only hash-chained events in `outcome_events`; run manifests include a ledger hash. `verify` checks the ledger and outcome history. A rerun no longer wipes recorded outcomes.
- Runner: parse failures and `None` forecasts are stored as `unparsed_forecast` warnings, counted in `counts["unparsed"]`, and shown as a verdict caveat instead of aborting or disappearing.
- Leakage text scan: recognizes month-name dates and `YYYY/MM/DD` in addition to ISO dates and years.
- CLI: EDGAR exits 1 on partial filing/text errors; GDELT flags a full 250-record page and exits 1.
- Added `docs/LIMITATIONS.md`; 158 tests at that revision (172 now).

### Audit hardening (included in 0.1.1)

- Temporal audit: revision selection no longer resurrects a superseded original; decisions are immutable; model versions and fingerprints are in the run signature and cache key; `strict=False` is marked invalid; date-only context tags match calendar dates; snapshot hashes cover excluded records; prompts are rebuilt during verification.
- EDGAR audit: `valid_from` is bounded by publication; text and metadata coexist as versions; the fallback uses 05:00 UTC the next day; form families such as `10-K405` match; per-row errors do not abort a batch; redirect targets are validated before following.
- Security audit: decisions store `response_hash` and forecasts store `forecast_hash`; `verify` checks them and outcome timing; `demo --force` refuses non-demo files; provider key fallback is explicit; cross-host API redirects are refused; `set_outcome` rejects time travel.
- Statistics: degenerate panels are not "detected"; CIs clip to [-1,1]; entity-block permutation and randomization CI; Newey-West HAC reported; MDES requires three dates and supports `--design-sd`; validation for probability scores.
- FRED hardening: `release_id` switches to `/fred/release/dates`; non-default transforms get a `logical_id` suffix; CLI exposes `--lag-hours` and `--aggregation-method`; partial series/row errors exit 1, an uncaught error exits 2; fixture clients pass `require_key=False`.
- FRED live check: every row's `realtime_start` is the query date, not the first publication date. An explicit `--as-of` now uses the vintage date for `published_at`; only the latest query keeps `+1 day +5h`. The old rule made a 2019-01-31 vintage published 2019-02-01 and excluded all 291 records from their own snapshot; the live re-check now gives 291 usable at 2019-01-31 and 0 at 2019-01-30.
- Literature audit: five-paper protocol, five pilot intakes/boundaries, synthesis, source hashes, machine-checked score ledger, Stage 6 review, sensitivity note, and a workflow doc; no leakage findings.
- Self-audit: the same rubric applied to the project's own paper materials (10/14, partial boundary).
- Docs: claims tightened around asserted metadata, verification vs truth, prior art, statistical caveats, and the provisional name.
- 158 tests, including the FRED, literature-score, CLI-exit-code, empty-series, docs-link, replication-manifest, and hardening regressions.

## 0.1.0 — 2026-12-13

Initial alpha.

- Bitemporal SQLite store with immutable records, revisions, validity windows, and content hashes.
- Strict `snapshot(as_of)` with excluded-record evidence and an explicit contaminated mode.
- Leakage audit: future publication, future validity, expiry, multiple versions, future-dated text.
- Prompt perturbation and cutoff contrast.
- Deterministic prompt templates, context bundles, and prompt/context hashes.
- Model protocol, echo/callable adapters, OpenAI-compatible client with retries.
- Runner with response cache, decisions, forecasts, manifests, and a model-cutoff policy.
- Rank IC, within-date permutation null, t/CI, MDES, power table, Brier/log loss.
- Replay verifier with prompt/context hash checks and backfill-drift detection.
- CLI: `init`, `ingest`, `edgar`, `demo`, `runs`, `score`, `verify`, `audit`, `manifest`.
- SEC EDGAR connector with acceptance-time mapping, ticker-to-CIK resolution, archive files, rate limiting, host allowlist, and optional primary-document text.
- GDELT DOC 2.0 connector with `seendate` mapping, URL dedup, query modifiers, and the 250-record request cap.
- FRED/ALFRED connector: vintage observations, `realtime_start`/`realtime_end`, conservative date-only `published_at`, `vintages()`, `release_dates()`, offline fixtures, and partial-error handling.
- End-to-end demo: honest model, fenced cheater, leaky cheater, random model.
- 110 tests at release, including the temporal-, EDGAR-, security-, statistics-, and tooling-independence regressions.
