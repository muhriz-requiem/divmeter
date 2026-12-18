# Limitations

This note separates **limits of the method** from **limits of this
implementation** and **limits of the current evidence**. It describes 0.2.1.

## Fixed in 0.2.1

- **Forecast metadata refresh keeps verification.** Re-saving an existing
  forecast with refreshed metadata now refreshes the owning run's manifest
  ledger and `manifest_hash` in the same transaction, and returns the refreshed
  metadata. Before 0.2.1 the ledger (which includes forecast metadata) went
  stale and `verify` reported a ledger mismatch.
- **Stored config is bound to the manifest.** `verify_run` reports a manifest
  mismatch when the `runs.config` column differs from `manifest["config"]`
  (for example a changed `question` or `entities` field). Before 0.2.1 some
  config fields could be edited without failing verification.
- **External panels can be scored statistically.** `evaluate_panel` applies the
  same rank-IC, permutation, power, and verdict logic to arbitrary rows without
  a stored run. It verifies nothing: `verification_passed` is `None`.
- **Source distribution includes `research/`.** The leakage-inflation and
  FRED-vintage pilots are now packaged in the sdist as well as the repository.
- **`ingested_at` remains unbound.** `sources.ingested_at` is operational
  metadata (used for the `late_ingest` warning) and is not part of a record's
  content hash or a snapshot hash, so verification does not re-check it. Like
  every hash in a self-attested store, a determined editor with write access
  can still rewrite the manifest and its `manifest_hash` together.

## Renamed in 0.2.0

- The project and package are renamed from Chronofence to Divmeter: distribution and import package `divmeter`, CLI `divmeter`, error base class `DivmeterError`, default store `divmeter.sqlite3`, environment variable `DIVMETER_USER_AGENT`, and manifest/config key `divmeter_version`. There are no behavior changes from 0.1.2. Historical audit reports, CHANGELOG entries, and research results produced under the working name Chronofence keep that name as provenance.

## Fixed in 0.1.2 (premise-challenge follow-up)

- **Verification covers manifest evidence and outcomes.** `runs.manifest_hash`
  binds the stored manifest to a hash outside itself; `verify_run` checks it,
  requires `manifest.ledger` and `manifest.outcomes` (a commitment over every
  outcome-event hash in the run), requires a snapshot hash for every configured
  date, and checks leakage-manifest internal consistency. Deleting all
  outcome events and clearing the forecast outcome now fails verification.
- **`score` verifies first.** `evaluate_run` calls `verify_run`; a failing run
  gets an `unverified run:` verdict prefix and `verification_passed=False`.
- **Entity scoping is consistent on connector-like records.** The runner and
  `ContextBundle.from_snapshot` share `divmeter/scope.py`. Entity matching
  normalises case, a leading `CIK`, and zero-padded numeric ids; EDGAR records
  keep `ticker` when fetched through `fetch_ticker`. Untagged records are
  excluded from every entity context unless `allow_untagged=True` or
  `payload["shared"] is True`, and generate an `untagged_record` warning.
- **EDGAR time and fallback are explicit.** `acceptanceDateTime` values ending
  in `Z` or lacking an offset are parsed as America/New_York wall time and
  converted to UTC (`payload["acceptance_time_basis"]="eastern_assumed"`); this
  is a conservative late bias if the provider meant true UTC. Explicit numeric
  offsets are honoured. Missing acceptance still falls back to 05:00 UTC the
  next day (`filing_date_conservative`). Docs now match the code.
- **GDELT multi-query ingestion no longer collides.** `query` is not part of the
  record payload; CLI skips URLs already stored and reports skipped counts.
  `payload["published_at_source"]` is EDGAR-only; FRED uses
  `published_at_basis`; GDELT keeps raw `seendate`; docs say so.
- **Runner/cache identity is stronger.** Parser fingerprint (module, qualname,
  source/bytecode/constants/defaults/closure) is in the run signature and
  config; a failed rerun never downgrades a `complete` run or overwrites its
  manifest; `CallableModel` fingerprint includes a callable fingerprint;
  `EchoModel` fingerprint includes `cutoff`.
- **Outcome horizon is enforced consistently.** `set_outcome` rejects a
  `resolved_at` before `horizon_end`; `evaluate_run` flags the same timing.
  Entity-block reports `distinct_permutation_bound` and a small-panel warning
  when `n_common <= 7`.
- **0.1.1 changes retained and corrected:** forecasts are immutable and
  re-saving preserves outcomes; outcome corrections are append-only hash-chained
  events in `outcome_events` (legacy stores are backfilled on open); unparseable
  output is warned, counted, and shown as a verdict caveat; EDGAR/GDELT partial
  results exit 1; the future-date scan recognizes month-name dates with a year
  and `YYYY/MM/DD`.

## Inherent limits

- **`published_at` is an assertion.** The store enforces the timestamp it is
  given; it cannot verify that a vendor's publication time is true. A
  fiscal-date join with a wrong `published_at` passes the fence.
- **Pretraining contamination is not decidable from the context.** Cutoff
  contrast, recall probe, and prompt perturbation are suspicion, not proof.
  Use post-cutoff prospective outcomes for the clean test.
- **Reproducibility is not truth.** `verify_run` proves internal consistency
  against stored prompts, hashes, ledger, manifest evidence, snapshots, and
  outcome history. It does not re-contact a data source, re-run the model, or
  recompute a fresh score.
- **Hashes are self-attested.** There is no signature, timestamp authority, or
  transparency log. Someone who can rewrite the store, manifests, and
  `runs.manifest_hash` can recompute everything; the checks detect ordinary
  tampering and accidental drift, not a determined forger with write access.
- **No causal identification.** A clean snapshot removes look-ahead, not
  confounding.
- **The demo is synthetic.** It proves the fence blocks a known leak, not that
  a market result is real.

## Temporal-model limits

- **Date-only means midnight UTC.** A day-stamped decision does not see an
  intraday filing or article from later that day. Use timestamps for both the
  record and the decision, or accept the UTC-midnight convention.
- **Zero-horizon outcomes have no stored horizon.** With `horizon_days=0`,
  Runner stores `horizon_end=None`; an outcome resolved at the decision instant
  is not flagged as a horizon overlap. A zero-horizon run is a nowcast, not a
  forward-window forecast. The synthetic probe in
  [`research/leakage-inflation/`](../research/leakage-inflation/README.md)
  documents this boundary.
- **EDGAR acceptance time is an Eastern-assumed parse, not a live-verified
  boundary.** SEC submissions JSON is treated as America/New_York wall time
  even when it ends in `Z`; it is not yet validated against the SGML header or
  index `Accepted` time. This can be late (false-negative) when the value was
  truly UTC; no test compares against a live header.
- **Explicit FRED vintages are date-level.** A same-day release enters a
  snapshot at 00:00 UTC; only the latest query adds the conservative
  `+1 day +5h` lag. Neither is a release timestamp. The live vintage pilot in
  [`research/fred-vintage/`](../research/fred-vintage/README.md) verifies the
  explicit-vintage boundary and date-level release-calendar agreement for
  `GDPC1`, `UNRATE`, and `CPIAUCSL` in 2019–2023; whether ALFRED's vintage
  date is the source release date or its load date remains unverified, and a
  mis-stamped latest join still passes the metadata audit.
- **Revisions are selected by `(published_at, version)` per `logical_id`.**
  Two unrelated facts with the same `logical_id` collapse into one chain;
  case-only differences are warned, not repaired.
- **Stale records are warnings, not exclusions.** `valid_to` flags
  `expired_record`; the caller decides whether to drop the fact.
- **Text scan is heuristic.** Same-year prose dates without a year ("by
  December 25"), relative phrases ("next quarter"), and non-English dates are
  missed; future-looking years such as "the 2030 maturity" can be false
  positives. Findings are warnings, not blocks.
- **Recall probe is keyword matching.** A model can echo
  `NO POST-CUTOFF FACTS` and still leak, or refuse in other words and be
  flagged. Read the output manually.
- **Cutoff contrast uses a fixed `pre - post > 0.10` screen** with at least
  two dates each and no uncertainty interval. The pre-period may simply be
  easier.

## Statistical limits

- **Dates are treated as independent.** HAC/Newey-West is reported but not
  the verdict gate; non-positive outcome windows (`horizon_end <= as_of`) are
  flagged, but genuinely overlapping consecutive decision horizons are not
  currently checked.
- **The entity-block permutation needs a balanced panel.** It uses the
  intersection of entities across usable dates (at least 5 common entities,
  2 dates, no duplicate `(date, entity)` rows); otherwise the verdict falls
  back to the iid t/CI. The within-date permutation is reported but not used
  as that fallback gate.
- **The entity-block verdict is computed on the balanced intersection.** When
  at least five entities appear on every usable date, the verdict word comes
  from the entity-block randomization test on those common entities only; the
  iid t/CI is reported beside it but is not the gate. In an unbalanced panel
  the balanced subset can have a different mean IC from the full panel, and the
  randomization interval is much narrower than the between-date interval: a
  real 10-date, 51-ticker overlay panel produced a `detected` verdict for one
  score on 23 common tickers (observed −0.119, p = 0.029) while the full
  479-row panel gave mean IC −0.069, t = −0.50, 95% CI [−0.382, +0.244]. Read
  `permutation_entity["observed"]`, `n_common`, the iid CI, and the
  date-permutation p beside the verdict, and do not quote the verdict word
  alone as a finding.
- **Small entity panels have a bounded permutation distribution.** For 5 common
  entities there are at most `5! = 120` distinct outcome paths; 2000 Monte
  Carlo draws cannot create more. The `1/(B+1) ≈ 0.0005` p floor applies to
  within-date permutations, not to a small entity-block panel.
- **Fixed conventions:** at least 5 finite pairs per date, equal weight per
  date, 2000 permutation draws, Gaussian power simulation, approximate MDES
  (unavailable for fewer than 3 dates or observed between-date `sd < 0.05`
  unless `design_sd` is passed). No multiple-testing correction.
- **One forecast and one outcome horizon per decision.** `horizon_days` is
  calendar days, not trading sessions. Brier, log loss, and calibration
  helpers are not part of `evaluate_run`'s verdict.

## Connector and data limits

- **Only EDGAR, GDELT, and FRED/ALFRED ship.** No prices, index membership or
  survivorship, prediction markets, XBRL facts, exhibits, or article bodies.
- **EDGAR:** primary document only with `include_text=True`; no exhibits or
  XBRL; archive files optional; partial failures keep what succeeded and exit 1.
- **GDELT:** 250-record cap per request, newest-first (older items in a range
  can be truncated; a full page sets `last_truncated` and CLI exits 1);
  headlines only; exact-URL dedupe across stored queries by the CLI; `seendate`
  is GDELT's indexing time rather than first publication.
- **FRED/ALFRED:** no automatic pagination beyond the request cap.
- **Ingest:** CSV only, no JSONL or schema report; connectors are synchronous.

## Operational limits

- **Snapshots load every matching row into Python.** The strict snapshot also
  returns all future records as `excluded` evidence, so it reads the whole
  candidate set even when few records are usable. At 480 demo rows this is
  fast; at millions of rows or thousands of dates it will not be. There is no
  lazy/streamed excluded set yet.
- **No prompt-size management.** All matching records render in full; only
  EDGAR caps individual filing text. Token counting, truncation policy, and
  context-window guards are not implemented.
- **Sequential runner.** One model call at a time, no async, no token/cost
  ledger, no budget enforcement. The OpenAI-compatible adapter retries
  transient errors locally; other adapters must handle their own.
- **One model adapter shape.** OpenAI-compatible `/chat/completions` over
  `urllib`; no native Anthropic/Google clients, streaming, or logprobs. Model
  versions are recorded, not enforced. A callable fingerprint covers static
  source/bytecode/closure/static state, not mutable global state or external
  services.
- **SQLite only.** Single writer, WAL with `synchronous=NORMAL` (not
  ledger-grade durability by default), no encryption, authentication, or
  access control. Copy the file after `close()` so the WAL is checkpointed.
- **Runs are mutable on successful rerun.** A same-config rerun still replaces
  the complete manifest (after the rerun succeeds); use a distinct `run_id` per
  execution for immutable evidence. There is no append-only run log yet.
- **No governance surface.** No pre-registration export, HTML report, or
  stable schema contract yet.

## Evidence and project-state limits

- **No Stage 3 context rebuild for any paper.** The five-paper audit measures
  rebuildability from published material (1/5 rebuildable-partial, 3/5
  partial, 1/5 unauditable, 0/5 clean), not a leak rate, and found 0/5
  leak findings. P1's 4.80/4.92 is a Stage 4 statistic replication from 42
  public derived series (40 used).
- **No human review and no author replies.** All reviews are agent passes;
  P2's missing facts need a supplement or later version. The self-audit of the
  author's own paper materials is 10/14, boundary partial.
- **No external users or deployment.** The demo, examples, and research
  protocol are the only consumers. The student's own paper is not wired in.
- **Audit reports are revision-stale.** Some pinned snapshots predate later
  code changes; cite hashes and re-pin before citing them as current-state
  evidence.
- **Name and release.** "Divmeter" was adopted as the working name on
  2026-12-16 after a preliminary web/package/GitHub screen (PyPI, npm, crates.io,
  RubyGems and GitHub returned no exact match; no exact company or trademark hit
  surfaced). It is **not** legal clearance, and the `.com` was not reserved at
  check time. The cloud/certification roadmap is frozen until external
  validation, human review, signing/timestamping, and demand evidence exist.
