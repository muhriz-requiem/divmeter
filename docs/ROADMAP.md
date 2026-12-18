# Roadmap

> Status 2026-12-18: 0.2.1 adds `evaluate_panel` for external decision
> panels, refreshes the run ledger on forecast-metadata updates, binds the
> stored run config to verification, and packages `research/` in the sdist.
> 0.2.0 (2026-12-16) renamed the project from Chronofence to Divmeter
> with no behavior changes. 0.1.2 fixed the premise-challenge defects. v0.4 and
> v1.0 are **frozen** until external users, a human audit pass, signed/timestamped
> manifests, and demand evidence exist; new connectors and literature pilots
> are frozen until the minimal validation loop closes (see `audits/premise-challenge-2026-12-14.md`).

## v0.1 — the fence (done, 2026-12-13)

- [x] Point-in-time SQLite store with revisions, valid-time metadata, and content hashes.
- [x] Strict `snapshot(as_of)` with excluded-record evidence.
- [x] Leakage audit: future publication, future validity, expiry, multiple versions, future-dated text.
- [x] Prompt perturbation and cutoff contrast.
- [x] Deterministic prompt templates and context bundles.
- [x] Model protocol, echo/callable adapters, OpenAI-compatible client.
- [x] Runner with cache, decisions, forecasts, and manifest.
- [x] Rank IC, permutation null, t/CI, MDES, power table.
- [x] `verify` with prompt/context hashes and backfill drift.
- [x] CLI: `init`, `ingest`, `edgar`, `gdelt`, `demo`, `runs`, `score`, `verify`, `audit`, `manifest`.
- [x] End-to-end demo: honest, fenced cheater, leaky cheater, random.
- [x] 172 tests at the 0.2.0 rename; **176 tests** at 0.2.1, including the temporal-, EDGAR-, security-, statistics-, integrity-, hardening-, premise-fix-, external-panel-, tooling-independence, FRED, literature-score, docs-link, and replication-manifest regressions.
- [x] 0.1.2 reliability: verification covers outcome anchors/manifest hash/snapshot coverage, entity scoping is consistent on connector payloads, EDGAR Eastern-assumed acceptance/fallback docs match code, GDELT multi-query dedupe, parser/cache identity, outcome-horizon checks, and frozen roadmap layers.
- [x] README, architecture, leakage taxonomy, product thesis.

## v0.2 — the connectors (new work frozen until external validation)

- [x] SEC EDGAR connector: 10-K, 10-Q, 8-K, amendments, archive files, acceptance timestamps, optional primary-document text.
- [ ] EDGAR exhibits and XBRL fact tables.
- [x] FRED/ALFRED connector: vintage query, observations, conservative date-only `published_at`, offline fixtures, partial-error handling.
- [x] GDELT connector: `seendate` mapping, URL dedup, query modifiers, 250-record cap.
- [ ] Polymarket/Kalshi connector: market creation, resolution, and price snapshots.
- [ ] Price connector: daily bars with exchange timezone and close-to-open windows.
- [ ] CSV/JSONL import with a schema report.
- [ ] Async runner with concurrency limits and retry budgets.
- [ ] Cost ledger: tokens, estimated USD, per run and per model.
- [ ] HTML audit report (single file, no server).
- [ ] More tests: connectors, async, cache invalidation.

## v0.3 — the audit (1–2 months)

- [ ] Canary records: inject a unique, false future fact; detect if a model repeats it.
- [ ] Recall probe integrated into the runner with a manual-review queue.
- [ ] Cutoff dashboard: pre/post-cutoff IC, calibration, and coverage.
- [ ] Survivorship audit: index membership and delisting history.
- [ ] Benchmark replication kit: rebuild a published LLM-finance result with the fence on. *P1's Table 8/7 re-ran (Stage 4); a full kit remains.*
- [ ] "Leakage of the week" dataset: small, reproducible examples.
- [ ] Pre-registration template (OSF/AsPredicted) generated from the config.

## v0.4 — the cloud (frozen until external users + human audit + signing design)

- [ ] Hosted API: create a store, ingest via connectors, run models, fetch reports.
- [ ] Team workspaces and review links.
- [ ] Scheduled runs (daily/weekly) with drift alerts.
- [ ] Audit dashboard: runs, leakage findings, IC, power.
- [ ] Billing and quotas.
- [ ] SSO and role-based access.

## v1.0 — the standard (frozen until signed/timestamped manifests + external review)

- [ ] Stable schema and versioned manifest format.
- [ ] "Divmeter Verified" badge and verification endpoint (frozen; needs signature/TSA/transparency design).
- [ ] Integrations: Inspect, Promptfoo, MLflow, Weights & Biases, QuantConnect.
- [ ] Python and JavaScript clients.
- [ ] Academic citation and a methods paper.

## Research agenda

1. **Audit the literature.** How many published LLM-finance results survive a strict fence? *In progress: five pilots, 1/5 rebuildable-partial, 3/5 partial, 1/5 unauditable; P1's Table 8/7 re-ran (Stage 4); no Stage 3 context rebuild yet. See `audits/literature/SYNTHESIS.md`.*
2. **Measure the leak.** What is the distribution of IC inflation from common pipeline bugs? *In progress: deterministic synthetic calibration in `research/leakage-inflation/` (not a leak-rate estimate) and a live FRED/ALFRED vintage-discipline pilot in `research/fred-vintage/`.*
3. **Power standards.** What sample size should a claim require? Publish a calculator.
4. **Frontier markets.** Does AI close information gaps in thin-coverage markets, or import the biases of its training data?
5. **Prediction markets.** Does an LLM add information beyond the market price on structurally under-covered events?

## Non-goals

- A trading strategy or a fund.
- A general-purpose data warehouse.
- A model provider.
- A replacement for point-in-time vendors at enterprise scale.

Divmeter is the audit layer between the data and the claim.
