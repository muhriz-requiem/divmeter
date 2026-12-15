# Using Chronofence on a published paper

**Purpose:** the audit protocol is [`audits/literature-audit-plan.md`](../audits/literature-audit-plan.md); this note maps its stages to the tool. It is a workflow, not a result. The five worked examples are in [`audits/literature/`](../audits/literature/).

## 1. What the tool can and cannot do

| Can | Cannot |
|---|---|
| Store a paper's records with `event_time` and `published_at` | Read the paper for you |
| Snapshot at each decision date and list excluded records | Supply licensed prices, index membership, or vendor news |
| Audit a prompt context for future publication and stale records | Verify that a vendor's `published_at` is true |
| Score a rebuilt run with a permutation null and an MDES | Decide whether a model memorized the outcome |
| Hash the inputs and replay the prompts | Prove that the paper's own result is wrong |

The consequence is a rule: **Stage 2 (boundary) is the default deliverable; Stage 3 (rebuild) is attempted only when every input is lawfully available.** A proxy dataset substituted for a licensed one is prohibited by the protocol, because the resulting score belongs to the proxy, not the paper.

## 2. Stage 0–2 — intake and boundary

These stages are manual and produce two files per paper:

- `intake.md` — claims, verbatim quotes, locators, and what the read text does not state.
- `boundary.md` — B1–B6, the D1–D7 rubric, permitted and forbidden sentences.

Map the protocol's boundary questions to the tool:

| Protocol question | Tool feature | If absent |
|---|---|---|
| B1: is there a stated instant when the information set closes? | the `as_of` argument to `snapshot()` | `not-stated`; the paper is unauditable at run level |
| B2: publication time per source class? | `SourceRecord.published_at` vs `event_time` | record the assertion; expect a fiscal-date join |
| B3: universe reconstructable as of the decision? | payload membership history | **no adapter yet**; record `warn`, never `pass` |
| B4: restatements separated? | `logical_id` + `version` + `multiple_versions` | restated fundamentals cannot be excluded |
| B5: outcome window disjoint? | `horizon_end`, `resolved_at`, `score` verdict | D2 = 0 bars the performance statistic |
| B6: gross or net, fills, spread, slippage, borrow? | the `cost_basis` cell | `not-stated`; do not impute a cost model |

## 3. Stage 3 — rebuild, only when the inputs exist

```powershell
python -m chronofence init --db paper.sqlite3

# Filings: acceptance time -> published_at, period -> event_time
python -m chronofence edgar --db paper.sqlite3 --ticker AAPL --ticker MSFT `
  --forms 10-K,10-Q --since 2022-01-01 --until 2024-01-01 --include-text `
  --user-agent "Your Name your@email"

# Macro: one vintage per decision date; the lag is documented, not hidden
python -m chronofence fred --db paper.sqlite3 --series GDP,CPIAUCSL `
  --as-of 2023-01-31 --api-key $env:FRED_API_KEY

# The paper's own records (signals, forecasts, membership) as CSV
python -m chronofence ingest --db paper.sqlite3 --csv paper_records.csv
```

The CSV needs `logical_id`, `source`, `kind`, `event_time`, `published_at`, and `text`; `ticker` becomes `payload.entity`. Every row's `published_at` is an **assertion** by whoever built the CSV, not a proof.

**Stop before Stage 3** if any of these is true: the decision cadence is not stated and cannot be inferred; the prompts or model versions are unavailable and the claim is model-specific; the inputs are licensed and cannot be lawfully obtained. The protocol's stop rules are in §5.

## 4. Stage 4–5 — score, audit, verify

```powershell
python -m chronofence runs --db paper.sqlite3
python -m chronofence audit --db paper.sqlite3 --run-id <id>
python -m chronofence score --db paper.sqlite3 --run-id <id> --design-sd 0.35 --cutoff 2023-01-01
python -m chronofence verify --db paper.sqlite3 --run-id <id>
python -m chronofence manifest --db paper.sqlite3 --run-id <id>
```

Report the mean rank IC **with** `n_dates`, the permutation p, and the MDES. A mean IC alone is not a result. `verify` means the same inputs produce the same prompts and scores; it does not mean the inputs are true, and the manifest is unsigned.

## 5. Stage 4 — replicate a statistic from a package

A paper may ship a replication package with **derived series** but not the raw licensed inputs. That permits a **Stage 4 statistic replication**, which is not a Stage 3 context rebuild. The distinction is the whole point: a Table 8 (Table 7 in arXiv v3) reproduction validates the code and the table, not the point-in-time property of the inputs.

Procedure:

1. Record the package DOI, version, licence, and the hashes of the files you download (`SOURCES.md`).
2. Read the package README for whether the derived series are computed from the real inputs or from synthetic stand-ins. If they are pseudo data, say so; do not compare them to the paper's reported statistic.
3. Download only the files the exhibit needs; keep them out of the repository.
4. Recreate the package layout the code expects (usually `code/` plus `data/derived/`), pin the Python and library versions, and run the authors' script unmodified.
5. Compare to the paper's reported value. Save the output CSV and its SHA-256. Re-run from a clean copy to check determinism.
6. State what it proves: the statistic is reproducible from the package. State what it does not: the raw context is still unavailable, the timestamps are still asserted, and no leakage test has run.

A cost sensitivity may be added **as an audit calculation**, not as the paper's number: subtract `c` bps per day from the derived daily long-short series, recompute the Sharpe, and label the turnover assumption. Do not call the result "net" for the paper.

### Worked example - P1, Table 8 (Table 7 in arXiv v3)

P1 ships the full derived series (CC BY 4.0); this check downloaded 42 files (40 read) and `table08_decile_portfolios.py`. Running it reproduced the paper's H-L Sharpe ratios **4.80** (ChronoBERT) and **4.92** (ChronoGPT) to two decimals, with lookahead counterparts 4.64/4.72. A clean-copy rerun produced the same output hash. A labeled 10 bps/day sensitivity gives 2.81/2.95; 16 bps/day gives 1.63/1.77; breakeven is about 24 bps/day. See [`audits/literature/p1-chrono-llm/replication.md`](../audits/literature/p1-chrono-llm/replication.md).

This is the strongest evidence in the audit, and it is still **not** a Stage 3 result: the derived series are the authors' inputs, and the raw newswire/CRSP context remains unavailable.

## 6. A worked boundary-only example

P2 (MarketSenseAI 2.0) states a universe, a two-year window, a monthly cadence, and a 10 bps/trade cost, but not the decision day, the filing-publication rule, the index-membership history, the GPT-4o snapshot, or the full cost stack. It is classified **partially auditable (5/14)** and no Stage 3 rebuild is attempted. The deliverable is the boundary: what could be reconstructed, what could not, and the exact sentence that may be written. See [`audits/literature/p2-marketsenseai/`](../audits/literature/p2-marketsenseai/).

The right-of-reply request in [`audits/literature/REPLY-REQUEST-TEMPLATE.md`](../audits/literature/REPLY-REQUEST-TEMPLATE.md) asks for exactly those three facts; a reply would move the score without any new data.

## 7. Before publishing a paper audit

- [ ] Every score cites a file and a section; a score without a locator is void.
- [ ] A Stage 4 reproduction is labeled as such, not called a rebuild or net-of-cost.
- [ ] The word "leak" appears only after a Stage 3 artifact and a Chronofence finding code.
- [ ] The permitted sentence is used verbatim; the forbidden sentences are absent.
- [ ] The paper's version, retrieval date, and hash are recorded (`SOURCES.md`).
- [ ] The author has had 14 days to reply; the reply is recorded whether favourable or not.
- [ ] The conflict is disclosed: Chronofence is the instrument and would benefit from a leak finding.
- [ ] `not-stated` is reported as a category, not as a defect.
