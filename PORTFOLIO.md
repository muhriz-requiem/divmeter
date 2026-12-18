# Divmeter — a temporal fence for AI research

**A ten-minute case study.** Divmeter is an alpha Python library that makes an LLM experiment's knowledge boundary explicit, enforced, and auditable.

## The problem

An LLM score is evidence only if the model could not see the future. The leak is usually plumbing. A 10-Q is joined on its fiscal date though EDGAR accepted it in May. Restatements overwrite originals. An article scraped today is stamped with its event date. A backtest uses today's index members. Each is a pipeline bug with a mechanical fix: store publication time, keep revisions, make the decision time explicit.

The harder failure is pretraining contamination: the context can be immaculate and the model still knows the answer. That is not decidable from a prompt. The honest response is to measure suspicion, not claim cleanliness.

Divmeter separates the two. Pipeline leakage is decidable **given honest metadata**: the store can prove no record with `published_at > as_of` entered a prompt. It cannot prove a vendor's `published_at` is true or remove what a model has memorized. Both limits are in [`docs/LEAKAGE.md`](docs/LEAKAGE.md).

## The design

**Point-in-time store.** Every fact carries `event_time`, `published_at` (when the world could know), `valid_from`/`valid_to`, `ingested_at`, and a content hash. Only `published_at` decides inclusion. Revisions are new rows with a higher version: a 2025 snapshot sees the original filing, a 2026 snapshot sees the restatement.

**Strict snapshots.** `snapshot(as_of)` cannot return a record published after `as_of`. Excluded records are returned as evidence, not silently dropped; `include_future=True` marks the snapshot contaminated.

**Leakage audit.** `audit_context` runs on every prompt. Future publication is an error; future-effective facts, expired records, multiple versions, and future-dated text are warnings. An expired fact is stale, not unknowable, so it is flagged. Prompt perturbation and cutoff contrast are tests, not automatic verdicts.

**Reproducible runner.** A decision stores the rendered prompt, hashes, model version, response, usage, and cache key. `verify` rebuilds every prompt and snapshot hash and reports backfill drift: same inputs, same prompts and scores — not true inputs.

**Power-aware scorer.** The scorer reports mean rank IC by date, within-date permutation and entity-block nulls, iid and Newey-West intervals, MDES at 80% power, and a power table. The verdict uses the entity-block test when usable (balanced panel; else iid t/CI). A null carries its MDES when estimable, so "not detected at this N" differs from "no effect".

The design rule: **time is a type, not a column.** A decision has one `as_of`.

## The evidence

The demo is a deliberate tautology: 480 synthetic records, six dates, four arms of 240 decisions, outcomes a permutation of signals inside each date.

| Run | Fence | Mean IC | Perm p | Leakage errors | Verdict |
|---|---|---:|---:|---:|---|
| honest | on | −0.043 | 0.499 | 0 | null |
| cheater | on | −0.043 | 0.499 | 0 | null |
| cheater | **off** | **+1.000** | 0.002 | **247** | **invalid: temporal leakage** |
| random | on | −0.069 | 0.323 | 0 | null |

The cheater reads a `realized=` value published only after the decision. Fenced, it scores like the honest model; unfenced, it scores a perfect IC and the auditor blocks it with 247 errors: 240 future-publication findings plus contamination flags.

`pytest` reports 176 passing tests at this revision; CI runs the same suite on Python 3.10-3.12, including temporal, EDGAR, FRED, security, statistics, integrity, external-panel, tooling-independence, literature-score, docs-link, and replication-manifest regressions. The core has no dependencies.

Five core audits live in [`audits/README.md`](audits/README.md): temporal, product, EDGAR, estimator, and security. Separate agents ran them against pinned source copies; they are evidence about the source, not source. They found defects - a revision rule that resurrected superseded records, a redirect allowlist checked after the request - with fixes beside the probes. The EDGAR audit made five live SEC requests (~3.7 MB) and ran 70+ offline checks.

Three connectors ship. EDGAR maps `acceptanceDateTime` to `published_at` and `reportDate` to `event_time`, with a host allowlist and `published_at_source` on fallback. GDELT maps `seendate` to knowledge time, deduplicates URLs within one response, caps at 250 articles, and stores headlines, not bodies. FRED/ALFRED selects a vintage with `realtime_start = realtime_end`; an explicit `--as-of` uses the vintage date, and only the latest query adds one day and five hours. Live use needs `FRED_API_KEY`.

## What is limited or unproven

- **Asserted metadata.** A fiscal-date join with a dishonest `published_at` passes the fence. The tool makes the claim explicit and hashable; it cannot audit the vendor.
- **Pretraining contamination.** No context fence removes memorized knowledge. Cutoff policy, cutoff contrast, and recall probes produce evidence, not proof.
- **The demo is synthetic.** It validates enforcement, not data. The premise that many published results leak is an open question, not a measured fact.
- **Statistics.** Dates are independent in the fallback, so overlapping horizons and serial correlation inflate t. The HAC interval is not the verdict gate at small n: the probe file still prints `[FAIL]`, with anti-conservative HAC t at six dates and 0.72 iid coverage at φ=0.9. MDES is approximate and depends on a between-date sd.
- **Verification is reproducibility, not truth.** The manifest is hash-linked but unsigned, untimestamped, and overwritten by a same-config rerun.
- **Scale and scope.** Snapshots are a full-table scan: fine for thousands of rows, not millions. There is no causal identification, price adapter, or index history; the name is uncleared.

## Research agenda

The credibility asset is a **five-paper literature audit**: the [protocol](audits/literature-audit-plan.md) extracts claims, dates, outcome windows, and cutoffs, with a rebuildability rate as the headline, not a leak rate. All five have intake and boundary files: one rebuildable-partial (Chronologically Consistent LLMs, 10/14; the headline table re-ran at 4.80/4.92), three partially auditable (MarketSenseAI 2.0, 5/14; FinAgent and FinCon, 4/14 each), and one unauditable at run level (FinBen, 2/14). The [synthesis](audits/literature/SYNTHESIS.md) reports **1/5 rebuildable-partial, 3/5 partial, 1/5 unauditable, 0/5 clean**; none states a complete cost model (one gives an all-in rate), and none reports an MDES. No paper is called a leak; none rebuilt.

The estimator comes from the LLM analyst overlay materials (self-audit 10/14, boundary partial, manuscript unwritten): a power-bounded null with mean absolute rank IC 0.292, permutation 95th percentile 0.165, signed IC −0.037 (t = −0.33) over ten dates, 80%-power MDES 0.35.

## Read next

- [README.md](README.md) — guarantees, CLI, refused claims.
- [audits/README.md](audits/README.md) — audits, fixes, open items.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/CONNECTORS.md](docs/CONNECTORS.md) — invariants and mappings.

## Five claims a reviewer should check

1. **The fence is enforced by the store.** A record published after `as_of` is absent from the snapshot and present in the excluded evidence.
2. **The leaky arm is blocked.** `python -m divmeter demo` prints +1.000 IC, 247 errors, and a temporal-leakage verdict on the third data row.
3. **Revisions do not overwrite.** A snapshot before the second publication returns version 1, and an expired revision does not resurrect it.
4. **`verify` is reproducibility, not truth.** It rebuilds prompts and hashes and detects drift; it does not certify the data, and the manifest is unsigned.
5. **The limits are visible.** The README and leakage doc say the tool cannot validate vendor timestamps or remove pretraining knowledge, and caveats sit beside the score.
