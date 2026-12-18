# Divmeter

**A temporal fence for AI research.** Point-in-time data, leakage audits, and reproducible evaluation for models that forecast markets, firms, or events.

> Alpha. MIT licensed. Formerly Chronofence (v0.1.x); renamed Divmeter in 0.2.0.

An LLM score is only evidence if the model could not see the future. In practice, the future leaks in through the plumbing:

- a filing is joined on its **fiscal date**, not the date it was published;
- a restatement overwrites the original in the warehouse;
- a news article is scraped today and stamped with its **event date**;
- a backtest uses today's index membership;
- the model's **training data** already contains the outcome.

The first four are pipeline bugs. Divmeter makes the knowledge boundary **explicit and auditable**: a publication time is required, revisions are preserved, and every snapshot can be rebuilt. That prevents the subset visible in the metadata — a future record, an overwritten restatement, a backfilled series. It cannot verify that a vendor's publication time is true, and index membership needs a separate history. The fifth cannot be fenced; it has to be measured, and Divmeter gives you the tests to argue about it.

## What it does

| Layer | Guarantee |
|---|---|
| **Point-in-time store** | Every fact carries `event_time`, `published_at`, `valid_from`, `valid_to`, `ingested_at`, and a content hash. Revisions are new rows, never overwrites. |
| **Strict snapshots** | `snapshot(as_of)` cannot contain a record published after `as_of`. Records that were excluded are returned as evidence, not silently dropped. |
| **Leakage audit** | Errors if a context ever contains a future record; warnings for future-effective facts, stale records, future-dated text, and multiple versions. In strict mode the store prevents the error. |
| **Reproducible runner** | Every decision stores the exact prompt, prompt hash, context hash, model fingerprint, parser fingerprint, response, usage, and cache key. |
| **Deterministic cache** | Cache key covers declared model/callable fingerprint, prompt/context hashes, as-of, entity, params, and library version. Adapters that declare identity rely on the caller-supplied `id`/`version`; set a unique id/version. |
| **Model cutoff policy** | Flag — or block — outcome windows that end inside the model's training data, and record the cutoff in every manifest. |
| **Manifest verifier** | Rebuilds prompts from stored template/context, checks prompt/context/response/forecast-body hashes against the ledger, checks outcome hash chains and the outcome anchor, checks the stored manifest hash and snapshot coverage, and detects backfill drift. A failing run makes `score` prefix the verdict with `unverified run:`. |
| **Immutable records** | Forecast bodies cannot be overwritten; outcome corrections are append-only hash-chained events; unparseable model output is warned and counted, never silently dropped. |
| **Power-aware scorer** | Rank IC by date, within-date permutation null, between-date t and 95% CI, minimum detectable effect, and a power table. |

The design rule is simple: **time is a type, not a column**. A decision has one `as_of`. Everything else is either knowable at that instant or it is not.

## Quickstart

```powershell
# from a clone of this repository
pip install -e .
python -m divmeter demo
```

The demo uses an in-memory store by default. To inspect the runs afterward with `score` and `verify`, persist it:

```powershell
python -m divmeter demo --db demo.sqlite3 --force
python -m divmeter verify --db demo.sqlite3 --run-id demo-honest
```

A wheel and source distribution are built in `dist/`. A clean-venv install was verified on 2026-12-18: `divmeter --version` returns `0.2.1`, and the installed demo writes 7 user tables (including `outcome_events` and `audit_log`; SQLite adds its internal `sqlite_sequence`), 480 sources, 4 runs, 960 decisions, and 960 outcomes with exit 0.

```powershell
pip install dist/divmeter-0.2.1-py3-none-any.whl
```

The demo is deliberately a tautology: each date's outcomes are a permutation of its signals, so the honest IC is zero by construction and the cheater's is one. It proves the fence, not the data. A fiscal-date join, where `published_at` is asserted as the event date, can still pass. The demo builds 480 synthetic records and runs four arms:

| Run | Fence | Mean IC | t | Perm p | Leakage errors | Verdict |
|---|---|---:|---:|---:|---:|---|
| honest | on | −0.043 | −1.64 | 0.499 | 0 | null |
| cheater | on | −0.043 | −1.64 | 0.499 | 0 | null |
| cheater | **off** | **+1.000** | degenerate | 0.002 | **247** | **invalid: temporal leakage** |
| random | on | −0.069 | −1.24 | 0.323 | 0 | null |

The demo table omits MDES because the synthetic panel's between-date sd is not a realistic power estimate; `divmeter score` prints the MDES for a real run.

The cheater reads a `realized=` value that only exists in a record published *after* the decision date. With the fence on, it cannot see that record and scores exactly like the honest model. With the fence off, it scores a perfect IC — and the auditor reports hard errors on all 240 decisions, six contaminated-snapshot errors, and one run-level non-strict error (247 total), before the number can be believed.

That is the product in one table: **a high score is not a finding until the knowledge boundary is checked.**

## Python API

```python
from datetime import datetime, timezone
from divmeter import Store, SourceRecord
from divmeter.models import OpenAICompatibleModel, parse_json_object
from divmeter.runner import Runner

store = Store("research.sqlite3")
store.add_source(
    SourceRecord(
        logical_id="AAPL-2025-Q1",
        source="sec-edgar",
        kind="10-Q",
        event_time=datetime(2025, 3, 31, tzinfo=timezone.utc),
        published_at=datetime(2025, 5, 2, tzinfo=timezone.utc),
        text="...",
        payload={"entity": "AAPL"},
    )
)

model = OpenAICompatibleModel(
    "deepseek-chat",
    base_url="https://api.deepseek.com/v1",
    api_key_env="DEEPSEEK_API_KEY",
)

runner = Runner(
    store,
    model,
    question="Rank this firm for its next-month market-relative return.",
    parser=lambda text: {"value": parse_json_object(text)["score"]},
    model_cutoff="2025-01-01",   # optional; flags decisions inside training data
    cutoff_policy="warn",        # "warn" | "error" | "allow"
)
result = runner.run(
    [datetime(2025, 6, 30, tzinfo=timezone.utc)],
    ["AAPL"],
)
print(result.run_id, result.decisions, result.passed_leakage)
```

To score an already-produced decision panel that was not run through `Runner` — a paper's released CSV, a benchmark replication — call `divmeter.evaluate.evaluate_panel(rows, date_key=..., score_key=..., outcome_key=..., entity_key=...)`. It returns the same per-date rank IC, permutation nulls, power block, and verdict as `evaluate_run`, but `verification_passed` is `None`: it is a statistical audit with no stored-prompt or snapshot provenance. Worked recipes are in [`docs/USE-CASES.md`](docs/USE-CASES.md).

`Runner` defaults to `strict=True`. There is no accidental path from a future record into a prompt. `strict=False` exists for red-team tests, and it marks the run as contaminated.

## CLI

```text
divmeter init    --db research.sqlite3
divmeter ingest  --db research.sqlite3 --csv records.csv
divmeter edgar   --db research.sqlite3 --ticker AAPL --forms 10-K,10-Q --since 2024-01-01
divmeter gdelt   --db research.sqlite3 --query '"Apple Inc"' --start 2025-01-01 --end 2025-03-31
divmeter fred    --db research.sqlite3 --series GDP,CPIAUCSL --as-of 2025-01-31
divmeter demo    --db :memory:
divmeter runs    --db research.sqlite3
divmeter score   --db research.sqlite3 --run-id run_... --design-sd 0.35
divmeter verify  --db research.sqlite3 --run-id run_...
divmeter audit   --db research.sqlite3 --run-id run_...
divmeter manifest --db research.sqlite3 --run-id run_...
```

`ingest` expects `logical_id`, `event_time`, and `published_at`; everything else is optional. Extra columns become `payload`.

## The model of time

```
event_time     when the fact happened       2025-03-31  (quarter end)
published_at   when the world could know it 2025-05-02  (10-Q filed)
valid_from     when the fact starts to apply 2025-03-31
valid_to       when it stops applying        None
ingested_at    when this store learned it    2026-12-13
```

A snapshot at `as_of = 2025-06-30` includes the 10-Q (published May 2). A snapshot at `as_of = 2025-04-30` excludes it, even though its `event_time` is in March. That is the entire mechanism.

`valid_to` is a staleness marker, not a knowledge boundary. An expired fact is still the latest thing the world knew: it is included and flagged `expired_record`, not silently dropped.

Revisions are explicit:

```
logical_id = "AAPL-2025-Q1", version = 1, published_at = 2025-05-02
logical_id = "AAPL-2025-Q1", version = 2, published_at = 2026-02-14  (restatement)
```

A 2025 snapshot sees version 1. A 2026 snapshot sees version 2. Neither overwrites the other.

## What the auditor catches

| Test | Catches | Does **not** catch |
|---|---|---|
| Future `published_at` | Pipeline look-ahead | Pretraining |
| Future `valid_from` | Facts used before they apply | Pretraining |
| Future date in text | Forward-dated content | Legitimate forward guidance |
| Multiple versions | Restatement confusion | Correct revision handling |
| Expired record | Stale facts | Wrong validity windows |
| Cutoff contrast | Suspicious pre-cutoff skill | Proof of contamination |
| Recall probe | Suspicious post-cutoff recall | Proof of contamination |

The runner executes `audit_context` on every prompt. **Cutoff contrast** is a scoring step (`divmeter score --cutoff ...`), and the **recall probe** is a library helper for manual review; neither runs automatically. The table mixes run-time enforcement with available tests, and the distinction matters.

Pipeline leakage is decidable **given honest metadata**. The store can prove that no record with `published_at > as_of` entered a prompt. It cannot prove that a vendor's `published_at` is true; EDGAR records `published_at_source` (acceptance or conservative filing-date fallback), FRED records `published_at_basis`, GDELT preserves raw `seendate` (indexing time), and a CSV `published_at` is an assertion.

Pretraining contamination is not decidable. If you know the model's cutoff, pass `model_cutoff` and choose a policy: `warn` records the risk, `error` refuses to run, `allow` is for a deliberate retrospective test. The cutoff is compared to the **outcome window**, not just the decision date, so a decision before the cutoff with an outcome after it is allowed. The library is explicit about which failure mode you are testing; see [`docs/LEAKAGE.md`](docs/LEAKAGE.md).

## Connectors

### SEC EDGAR

```powershell
$env:DIVMETER_USER_AGENT = "Divmeter/0.2 (research; you@example.com)"
divmeter edgar --db research.sqlite3 --ticker AAPL `
  --forms 10-K,10-Q --since 2024-01-01 --include-text
```

The connector maps `acceptanceDateTime` to `published_at` and the **period of report** to `event_time`, recording `published_at_source`. SEC acceptance wall times are US Eastern; trailing `Z` or offset-less values are parsed as America/New_York wall time (`acceptance_time_basis = eastern_assumed`) and converted to UTC, a conservative late bias if the provider meant true UTC. The value is not yet validated against the filing header/index `Accepted` time, so treat it as an asserted timestamp. If acceptance time is missing, it falls back to 05:00 UTC on the following day and records `published_at_source = filing_date_conservative`.

It also resolves tickers to CIKs, throttles to the SEC's rate limit, enforces a host allowlist, and optionally fetches primary-document text. See [`docs/CONNECTORS.md`](docs/CONNECTORS.md) for the field mapping and limitations.

### GDELT

```powershell
divmeter gdelt --db research.sqlite3 `
  --query '"Apple Inc" domain:reuters.com' `
  --start 2025-01-01 --end 2025-03-31 --max 250
```

GDELT's `seendate` is the knowledge time. The connector stores the headline, URL, domain, language, and source country; it does not fetch article bodies. URLs are deduplicated within a response, and the CLI skips URLs already stored across repeated `--query` values. The 250-article request cap and GDELT's noisy relevance are documented limits, not hidden ones.

### FRED / ALFRED

```powershell
$env:FRED_API_KEY = "..."
divmeter fred --db research.sqlite3 --series GDP,CPIAUCSL `
  --as-of 2025-01-31 --observation-start 2024-01-01
```

The connector requests the vintage current at `--as-of` (`realtime_start = realtime_end`), maps the observation period to `event_time`, and uses the vintage date for `published_at` on an explicit `--as-of`. The latest query (`--as-of` omitted) adds a conservative one-day-five-hour lag, because a same-day release may not have happened yet. FRED returns the query date in every row's `realtime_start` — verified live — so this is a date-level mapping, not a release timestamp.

## Use cases

- **LLM analyst overlays.** Rebuild the decision record as of each close, audit the filings and news, and score by rank IC.
- **Prediction markets.** Snapshot the market price at the forecast time, compare an LLM forecast to it, and test incremental information. *Needs a market-price adapter.*
- **Frontier and thin-coverage markets.** Tag records by coverage and test whether incremental IC rises where human coverage is scarce. *Needs a coverage tag and a stratification helper.*
- **Benchmark auditing.** Rebuild a published result with the fence on and report which numbers survive. *Boundary audits and one Stage 4 statistic replication are shipped ([synthesis](audits/literature/SYNTHESIS.md); [workflow](docs/LITERATURE-WORKFLOW.md)); end-to-end context rebuilds remain a roadmap item.*

Worked recipes, code snippets, and honest limits for each case are in [`docs/USE-CASES.md`](docs/USE-CASES.md).

## Why rank IC, not accuracy

For a cross-sectional forecast, accuracy hides the question. A model can be right on average and useless in the cross-section, or wrong on average and useful. Divmeter reports:

- **mean rank IC** and its between-date distribution;
- a **within-date permutation null** (shuffle outcomes, keep the date structure);
- an **entity-block permutation null** and randomization interval when an entity column exists, which is robust to persistent entity effects;
- an **iid t and a Newey-West HAC t** with 95% CIs on the date-level ICs;
- the **minimum detectable effect** at 80% power;
- a **power table** so a null can be read as "not detected at this N" rather than "no effect".

The verdict uses the entity-block randomization test when it is usable (a balanced panel with at least five common entities over at least two dates and no duplicate `(date, entity)` rows); otherwise it falls back to the iid t/CI. Small balanced panels have a bounded permutation distribution (for example 5 entities have at most 5! assignments), not a 0.0005 p-floor. The iid t/CI and HAC t/CI are reported for transparency; the HAC interval is not used as the verdict gate at small n, where it is anti-conservative.

Caveats: dates are treated as independent in the fallback, so overlapping horizons and serial correlation inflate the t. The MDES is approximate and depends on a between-date sd; pass `--design-sd` when the observed sd is implausibly small or when you have a design prior. The tool reports these numbers; it does not make the design causal.

This estimator is adapted from an independent research project on LLM analyst overlays; the paper is not yet published.

## Design principles

1. **The fence is default-on.** Leaky mode must be named.
2. **Every prompt is an artifact.** If it cannot be rebuilt and hashed, it is not evidence.
3. **No silent drops.** Excluded records are returned, logged, or reported.
4. **A null is a result.** Report the MDES beside the null.
5. **One file after close.** A SQLite store checkpoints its WAL on `close()`, then is copyable, hashable, and openable in five years. While it is open, the `-wal` file is part of the store.
6. **No runtime dependencies or tool lock-in.** The core uses Python, SQLite, files, and hashes; tests guard against external runtime imports. A tooling change cannot break the build.

## What verification means

`divmeter verify` rebuilds each prompt from the stored template and the stored context, recomputes its hash, checks the run ledger hash, the outcome anchor and outcome chains, the stored manifest hash, and snapshots for every configured date. A passing report means the stored prompts, response hashes, forecast bodies, outcome history, manifest, and snapshots are internally consistent; it does not mean the inputs are true or that the model and scores were re-generated. Verification is reproducibility, not truth.

The same distinction applies to a manifest: it is a hash-linked claim about a run, not a certificate that the underlying data is correct. There is no signature, timestamp authority, or transparency log yet. "Divmeter Verified" should be read as "manifest verified," never "data verified."

Runs are not append-only: a same-config rerun updates the manifest. Use a distinct `run_id` per execution for immutable evidence; an append-only run log is on the roadmap.

## What it does not solve

- **Asserted metadata.** `published_at` is a claim supplied by a connector or a researcher. The tool makes the claim explicit, required, and hashable; it cannot audit the vendor. A fiscal-date join with a dishonest `published_at` will pass the fence.
- **Pretraining contamination.** No context fence removes what the model already memorized. Use post-cutoff outcomes, anonymized prompts, cutoff contrasts, and recall probes; report suspicion, not proof.
- **Data licensing.** The store is agnostic; you are responsible for the data you put in it.
- **Model drift.** Pin model versions and record them. A result you cannot re-run is not a result.
- **Causal inference.** A clean snapshot prevents look-ahead; it does not identify a causal effect.
- **Scale and operations.** Snapshots read the full candidate set to return excluded evidence; the runner is sequential and has no cost ledger; there are no price or membership connectors. See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) for the complete list.

## Status

- 176 tests passing, including the temporal-, EDGAR-, FRED-, security-, statistics-, integrity-, hardening-, premise-fix-, external-panel-, tooling-independence, literature-score, docs-link, and replication-manifest regressions.
- Separate agent audits (not human peer review) and their fix status live in [`audits/README.md`](audits/README.md).
- A synthetic leakage-inflation calibration pilot (2026-12-15) is in [`research/leakage-inflation/`](research/leakage-inflation/README.md): asserted-timestamp leaks can inflate IC and pass `verify`, `strict=False` future records are invalidated, and zero-horizon same-instant outcomes are not flagged as overlaps; a 2026-12-16 extension adds a blended-agent curve and an outcome-selected leak-coverage curve.
- A live FRED/ALFRED vintage-discipline pilot (2026-12-16) is in [`research/fred-vintage/`](research/fred-vintage/README.md): explicit vintages give a clean release-day boundary and match release-calendar dates at date level, while a mis-stamped latest join exposes unreleased periods with zero audit errors.
- A ten-minute case study is in [`PORTFOLIO.md`](PORTFOLIO.md).
- No runtime dependencies for the core. SciPy is optional; without it, the scorer uses a t table and, above 30 degrees of freedom, a normal approximation.
- `docs/LIMITATIONS.md` lists fixed issues, residual limits, and the frozen roadmap layers.
- Python 3.10+.
- SQLite 3.

## Roadmap

- **v0.2** — SEC EDGAR, GDELT, and FRED/ALFRED done; Polymarket and prices next (frozen until external validation); async runner; cost ledger.
- **v0.3** — canary tests, recall-probe reports, HTML audit dashboard.
- **v0.4** — hosted audit API and team workspaces (frozen).
- **v1.0** — stable schema, "Divmeter Verified" manifest, integrations with common eval tools (frozen until signed/timestamped manifests and external review).

See [`docs/ROADMAP.md`](docs/ROADMAP.md) and [`docs/PRODUCT.md`](docs/PRODUCT.md).

## License

MIT. See [`LICENSE`](LICENSE).
