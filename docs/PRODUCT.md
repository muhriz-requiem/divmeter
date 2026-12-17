# Product thesis

**Name:** Divmeter (formerly Chronofence in 0.1.x)
**One line:** The point-in-time layer for AI research.
**Category:** Research infrastructure / data integrity for AI forecasting.

**Naming note.** A preliminary screen on 2026-12-16 found no exact package, repository, company, or trademark match for Divmeter and no DNS on common domains, and the name was adopted for 0.2.0. This is not legal clearance; a formal trademark search and domain reservation are still required before commercial launch, and PyPI publication remains deferred.

## The problem

AI models are now cheap enough to run on thousands of firms, events, and documents. The bottleneck has moved from *inference* to *evidence*. A 2026 LLM-finance paper can generate a thousand plausible forecasts in an afternoon; it cannot as easily prove that none of them saw the future.

The load-bearing market premise — that many published results leak — is the product's own open research question, not a measured fact. The first credibility asset is the reported-boundary audit: it estimates a rebuildability rate, not a leak rate; a leak rate requires Stage 3 context rebuilds, which none of the five pilots allows today.

The failure is structural:

- Financial data warehouses are organized by **fiscal period**, not publication date.
- News and filings are scraped and re-stamped, losing the difference between "happened" and "known."
- Restatements overwrite originals.
- LLM benchmarks rely on events inside the model's training window.
- Reviewers ask "how did you handle look-ahead?" and the answer is a paragraph, not an artifact.

The five-paper pilot found reporting gaps (no complete cost model 5/5; one exact instant 1/5) and made no leakage finding; prevalence in the literature is unmeasured.

## Users

The willingness-to-pay column is a **hypothesis**, not a measured result. Validate it before pricing.

| Segment | Job to be done | Willingness to pay (hypothesis) |
|---|---|---|
| **Independent / academic researchers** | Make a result defensible without a data team | Low, but high adoption |
| **Student researchers** (JSHS, Regeneron, Concord Review) | Avoid a fatal flaw; produce an auditable artifact | Very low, but a strong funnel |
| **Quant teams prototyping LLM signals** | Audit a signal before risking capital | High |
| **AI eval labs / benchmark authors** | Build contamination-resistant tasks | Medium-high |
| **Data teams at funds** | Lineage and reproducibility for research | High |

The wedge is the first two: they are underserved, vocal, and produce the papers that create credibility. The revenue is the last three.

## The wedge

An open-source Python library that makes the safe path the easy path:

```python
snapshot = store.snapshot(as_of)
context = ContextBundle.from_snapshot(snapshot, entity)
```

If a record was published after `as_of`, it cannot enter. The audit reports what was excluded. The run manifest lets a reviewer verify the boundary.

The demo is the marketing: a cheating model scores IC 1.0, and the tool invalidates it with 240 record-level future-publication errors, six contaminated-snapshot errors, and one run-level non-strict error (247 total). That is a ten-second explanation of why the product exists.

Shipped connectors are SEC EDGAR, GDELT, and FRED/ALFRED; planned are Polymarket/Kalshi, exchange prices, and central bank releases. EDGAR's acceptance timestamp is the usual mapping; until it is validated against the filing header/index it remains an asserted Eastern-assumed parse of the submissions field. Owning those mappings — and recording provenance — is a concrete, defensible wedge.

## Product layers

1. **Core (open source, MIT).** Store, audit, runner, scorer, CLI, manifest.
2. **Connectors (open source + hosted).** Shipped: SEC EDGAR, FRED/ALFRED, GDELT. Planned/frozen: Polymarket/Kalshi, exchange prices, central bank releases. Each connector carries publication-time semantics.
3. **Cloud (frozen).** Managed connectors, scheduled runs, audit dashboard, team workspaces, cost tracking, shareable reports.
4. **Certification (frozen until signed/timestamped manifests and external review exist).** "Divmeter Verified" manifests for papers, benchmarks, and datasets.
5. **Enterprise (frozen).** On-prem deployment, custom connectors, SSO, compliance.

## Competition

| Category | Examples | Gap |
|---|---|---|
| Point-in-time data | Compustat PIT, Refinitiv, FactSet, Bloomberg | Expensive, enterprise, not LLM-prompt-aware |
| Experiment tracking | MLflow, Weights & Biases, LangSmith | Logs runs; does not enforce temporal integrity |
| Eval frameworks | Inspect, Promptfoo, OpenAI Evals | Scores outputs; no point-in-time store or leakage audit |
| Backtesting | QuantConnect, Zipline, Backtrader | Strategy P&L; weak prompt/context audit |
| Feature stores | Feast, Tecton | Point-in-time joins for ML features, not LLM prompts, filings, or news; no leakage audit |
| Table formats / temporal DBs | Delta Lake, Iceberg, lakeFS, XTDB, Datomic | Time travel and bitemporal storage for tables; no prompt/context audit or finance estimator |
| Ad hoc research code | CSVs, notebooks, joins | No invariant, no manifest, no audit |

The gap is the intersection: **point-in-time data + LLM prompt audit + finance-grade scoring**. Whether an open standard will occupy that exact layer is a judgment, not a measured moat; the closest prior art is listed above, and point-in-time vendors supply the timestamps Divmeter consumes rather than replaces.

## Business model

The prices below are internal hypotheses to test, not a validated model or a public price list while the platform layers are frozen.

- **Free:** core library, CLI, local store, community connectors.
- **Pro:** $29/month — hosted store, 10 connectors, scheduled runs, audit dashboard, 5 projects.
- **Team:** $299/month — shared workspaces, review links, role-based access, 50 projects.
- **Enterprise:** from $25k/year — on-prem, custom connectors, SSO, support.
- **Certification (frozen until signed/timestamped manifests and external review exist):** "Verified" means the stored prompts, response hashes, forecast bodies, outcome history, and snapshots match the run manifest; it does not re-run the model, recompute a new score, or certify the data. Manifests are unsigned and a same-config rerun overwrites the manifest unless `run_id` is kept distinct.

Start with adoption, not revenue. The open core is the distribution; the cloud is the convenience.

## Moat

1. **Connector semantics.** Anyone can store timestamps. Getting `published_at` right for EDGAR, FRED, GDELT, and prediction markets is tedious and cumulative.
2. **The test suite.** A shared definition of "clean" becomes a standard.
3. **The manifest.** A verifiable artifact is more useful than a claim.
4. **Community.** Student researchers today become quant researchers tomorrow.
5. **Switching costs.** Once a lab's runs are in the store, the audit history is an asset.

The model is not the moat. The boundary is.

## Go-to-market

1. **Launch with a check.** "Your LLM trading paper may not report enough boundary metadata to check for look-ahead." A reproducible demo, a short paper, and a benchmark audit.
2. **Audit the literature.** Take five published LLM-finance results, rebuild them with the fence on, and publish which survive. This is the credibility asset.
3. **Own the student funnel.** Free workshops for JSHS/Regeneron students; a template repo; a "first audited run in 10 minutes" tutorial.
4. **Partner with eval labs.** Offer a contamination-resistant task format and a manifest standard.
5. **Sell to quant teams.** A paid audit of a prototype signal, with a report they can show an investment committee.

## Risks

| Risk | Mitigation |
|---|---|
| Asserted timestamps | A vendor can supply a wrong `published_at`; the fence enforces the claim, not its truth. Record provenance (`published_at_source` for EDGAR, `published_at_basis` for FRED, `seendate` for GDELT), prefer connectors with validated event times, and let reviewers inspect the mapping. |
| Data licensing | Do not redistribute data; connectors use the user's keys. |
| Model API drift | Pin versions; store them in the manifest. |
| "Good enough" scripts | Make the library faster than the ad hoc path; ship a one-command demo. |
| Vendors add features | Stay open, own the standard, integrate rather than compete. |
| Adoption friction | One-file SQLite, zero core dependencies, CLI + Python API. |
| Legal / compliance | Research infrastructure, not investment advice. |
| Overbuilding | Ship the audit, not a platform, until researchers ask for the platform. |

## Success metrics

- Time from `pip install` to first audited run: **under 10 minutes**.
- Runs with a passing manifest per month.
- Papers/benchmarks that publish a Divmeter manifest.
- Connector coverage: the five sources 80% of projects need.
- Paid conversion among teams that run more than 100 decisions.

## Why now

- LLM forecasting benchmarks exploded in 2025–26; contamination is the central critique.
- Cheap models make large panel experiments feasible; integrity is the bottleneck.
- Reviewers increasingly ask for point-in-time data and pre-registration.
- No open standard owns the temporal boundary.
- The author's own paper materials are the first self-audit: 10/14, boundary partial, with price-slice PIT, non-price publication times, and model cutoff still gaps (see `audits/self-audit-llm-analyst-overlay.md`); they are not a published proof of concept.

## The long version

Every empirical claim about an AI model has an implicit sentence: *"and it could not have known."* Divmeter makes that sentence executable.
