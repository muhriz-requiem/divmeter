# Architecture

Chronofence is a small library with one strong invariant: **a strict snapshot cannot contain a fact that was not public at the decision time.** Everything else is in service of making that invariant useful.

## Module map

| Module | Responsibility |
|---|---|
| `schema.py` | Immutable records: `SourceRecord`, `Snapshot`, `DecisionRecord`, `ForecastRecord`, `RunRecord`. |
| `timeutil.py` | Timezone-aware parsing and canonical ISO output. Naive datetimes are rejected. |
| `store.py` | SQLite persistence, point-in-time snapshots, decisions, forecasts, cache, audit log. |
| `prompt.py` | Named prompt templates, context bundles, deterministic hashes, entity-scoped bundles. |
| `scope.py` | Shared entity/decision-date scoping rule for runner and `ContextBundle`. |
| `leakage.py` | Temporal audit, text scan, prompt perturbation, cutoff contrast, recall probe. |
| `models.py` | Model protocol, echo/callable adapters, OpenAI-compatible client, JSON parsing. |
| `runner.py` | Deterministic experiment loop, caching, decision and forecast persistence, manifest. |
| `evaluate.py` | Rank IC, permutation null, t/CI, MDES, power simulation, Brier/log loss. |
| `audit.py` | Replay verification: prompt hashes, context hashes, snapshot drift. |
| `demo.py` | Synthetic end-to-end demonstration with an honest model and a cheater. |
| `cli.py` | `init`, `ingest`, `edgar`, `gdelt`, `fred`, `demo`, `runs`, `score`, `verify`, `audit`, `manifest`. |

## Temporal semantics

Each `SourceRecord` has five timestamps:

```
event_time     when the fact happened
published_at   when the world could first know it
valid_from     when the fact starts to apply
valid_to       when it stops applying (optional)
ingested_at    when this store learned it
```

Only `published_at` decides inclusion. `event_time` and `valid_from`/`valid_to` are interpretation, never the knowledge filter. A policy announced in March and effective in June is visible to an April decision, with a `future_valid_from` warning; an expired fact is stale, not unknowable, and is flagged `expired_record` rather than dropped.

For a given `as_of`:

1. Filter records with `published_at <= as_of`.
2. Group by `logical_id`.
3. Select the version with the greatest `(published_at, version)`.
4. Flag `valid_from > as_of` as `future_valid_from`; flag `valid_to <= as_of` as `expired_record`.

Step 3 is the revision rule. A restatement published in 2026 is invisible to a 2025 decision, even if its `valid_from` is 2025. An expired revision is still the latest known fact; it does not fall back to the superseded original.

Date-only strings are **midnight UTC**. If a filing is published during the day and the decision is made after the close, use a timestamp for both. A decision stamped at `2025-05-02T00:00:00Z` will not see a filing published at `2025-05-02T14:30:00Z`.

## Data flow

```
CSV / connector
      │
      ▼
SourceRecord ──► sources table
      │
      ▼  snapshot(as_of)
ContextBundle ──► prompt template ──► prompt hash
      │
      ▼
model.complete() ──► response cache (model + prompt + params)
      │
      ▼
DecisionRecord ──► decisions table
      │
      ▼
parser ──► ForecastRecord ──► forecasts table
      │
      ▼
evaluate_run() ──► IC, permutation, power
      │
      ▼
verify_run() ──► prompt/context hashes, snapshot drift
```

## Invariants

1. **Strict snapshots are clean.** `snapshot(as_of)` returns only records with `published_at <= as_of`; excluded records are returned separately. `include_future=True` is explicit and marks the snapshot contaminated.
2. **Records are immutable.** A revision is a new row with a higher `version`. The same `(logical_id, version)` with different content raises `RecordConflict`.
3. **Prompts are reproducible.** The prompt hash is SHA-256 over the rendered system and user text. The context hash is SHA-256 over the rendered context.
4. **Decision IDs are deterministic.** `decision_id = H(run_id, as_of, entity, prompt_hash)`. A rerun produces the same IDs.
5. **Cache keys cover declared identity.** `H(model id/version/fingerprint, prompt_hash, context_hash, as_of, entity, params, library_version)`. `CallableModel` includes a static callable fingerprint (source/bytecode/constants/defaults/closure); `EchoModel` includes `cutoff`. Parser fingerprint is in the run signature and config. Mutable global state or external services are outside the snapshot.
6. **Manifests are checkable.** Every run stores the snapshot hash for each date and a ledger hash over its decision and forecast bodies. The snapshot hash covers both the selected records and the excluded set, so a change in the candidate world is visible. `verify_run` rebuilds each prompt from the stored template and context, checks the ledger, and reports drift.
7. **Forecasts are immutable.** Saving a different `kind`, `value`, or `horizon_end` for an existing decision raises `RecordConflict`. Re-saving the same body preserves the recorded outcome.
8. **Outcome changes are append-only and anchored.** `set_outcome` inserts a hash-chained event into `outcome_events`; the latest event must match the forecast row. `manifest["outcomes"]` commits to every event hash in the run and is refreshed by `set_outcome`, so deleting all events plus clearing the forecast outcome fails verification.
9. **Unparsed output is visible.** A parser error or `None` forecast is stored as value `None`, warned as `unparsed_forecast`, and counted in the manifest; it is excluded from IC with a verdict caveat, not silently dropped.
10. **Manifest evidence is bound.** `runs.manifest_hash` stores a hash of the serialized manifest outside the manifest; `verify_run` checks it, requires `ledger` and `outcomes`, requires a snapshot hash for every configured date, and checks leakage-manifest internal consistency. `evaluate_run` calls `verify_run` and prefixes failures with `unverified run:`.
11. **Entity scoping is shared.** `ContextBundle.from_snapshot` and the runner use `scope.record_matches_entity`: exact/normalised entity tags, date tags, `shared=True`, and untagged records only with `allow_untagged=True`. Untagged records warn and are dropped from entity contexts by default.

## Storage

SQLite, one file. Tables:

- `sources` — immutable records, unique on `(logical_id, version)`.
- `runs` — config, manifest, and `manifest_hash` outside the manifest.
- `decisions` — prompt, hashes, response, usage, cache flag.
- `forecasts` — parsed value, outcome, resolution time.
- `outcome_events` — append-only, hash-chained outcome history.
- `response_cache` — model responses keyed by cache key.
- `audit_log` — leakage events and run events.

WAL mode and `synchronous=NORMAL` are enabled for a research workload: durable across process crashes, without an fsync per row. If you need ledger-grade durability, set `synchronous=FULL`.

## Extension points

- **Connectors** produce `SourceRecord`s. The store does not care where they came from.
- **Model adapters** implement `complete(prompt, system=..., **params) -> ModelResponse`.
- **Parsers** turn a response into a float or a mapping with `value`, `kind`, and metadata.
- **Metrics** can be added to `evaluate.py`; the report is a plain dictionary.

## What the fence cannot do

- **Validate `published_at`.** The timestamp is a claim. A connector can set it from an acceptance record; a CSV can assert it. The store enforces the claim, not its truth. `payload["published_at_source"]` is the EDGAR audit trail (with `acceptance_time_basis = eastern_assumed`); FRED records `payload["published_at_basis"]` and GDELT keeps raw `seendate`.
- **Remove pretraining knowledge.** A model may already know the outcome. The cutoff policy, cutoff contrast, and recall probe are evidence, not proof.
- **Certify truth.** `verify_run` proves reproducibility and internal consistency: the same template, context, records, ledger, and outcome history match the stored hashes. It does not prove the data are correct, and all hashes are self-attested (no signature or timestamp authority). See [`LIMITATIONS.md`](LIMITATIONS.md).
- **Replace causal identification.** A clean snapshot removes one confound; it does not build a research design.

## Known failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Timezone ambiguity | A record is one day early or late | Naive datetimes are rejected; strings are UTC by convention. |
| Backfill | An old snapshot changes after the fact | `verify_run` reports dataset drift. |
| Duplicate logical IDs | Two unrelated facts collapse into one revision chain | Use stable, namespaced IDs. |
| Text scan false positives | Forward guidance is flagged | Warnings, not errors; review the sentence. |
| Cache collision | A changed parameter reuses a response | Cache key includes the full parameter dict. |
| Model drift | The same model ID behaves differently | Pin provider model versions and record them in the manifest. `DecisionRecord.model` is the provider's returned snapshot; `model_version` is the requested pinned value. |
| Manifest overwrite | A same-config rerun replaces the manifest | Use a distinct `run_id` per execution; an append-only run log is roadmap. |
