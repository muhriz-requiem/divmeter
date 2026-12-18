# Use cases — worked recipes

Four recipes for the four README use cases. Each separates what Divmeter
**checks** from what it **cannot prove**: timestamps are assertions, manifests
are self-attested, and a clean audit is not a truth certificate. Full limits are
in [`LIMITATIONS.md`](LIMITATIONS.md).

## 1. LLM analyst overlays

### Live path: run the model through the fence

1. Store every input as a `SourceRecord` with `published_at` set to when the
   world could first know it (filing acceptance, wire timestamp, vintage date).
   Tag the entity in `payload["entity"]` (or `ticker`/`symbol`/`cik`); mark a
   macro record `payload["shared"] = True` only when it applies to every entity.
2. Run `Runner(store, model, question=..., parser=..., horizon_days=...)`.
   With `strict=True` (the default) the prompt cannot contain a future record.
3. Record outcomes with `store.set_outcome(decision_id, value, resolved_at=...)`
   only after the horizon has passed (`set_outcome` enforces
   `resolved_at >= horizon_end`).
4. Score with `evaluate_run(store, run_id)` and check `verification_passed`.
   `divmeter verify` rebuilds prompts, contexts, and snapshot hashes; a failing
   run gets an `unverified run:` verdict prefix.
5. Set `model_cutoff` + `cutoff_policy` (`warn`/`error`/`allow`) on the
   `Runner` when the model's training window is known, and use `--cutoff` on
   `divmeter score` for the pre/post contrast. Neither proves contamination;
   both expose suspicion.

### Archived path: score a decision panel you already have

A paper's released decision CSV (date, ticker, score, forward outcome) was not
produced through `Runner`, so there are no prompts or snapshots to verify. Use
`evaluate_panel` for the statistical audit:

```python
import csv
from divmeter.evaluate import evaluate_panel

rows = list(csv.DictReader(open("decision_panel.csv", encoding="utf-8-sig")))
report = evaluate_panel(
    rows,
    date_key="date",
    score_key="analyst_score",
    outcome_key="rel_open",
    entity_key="ticker",
    n_permutations=2000,
    seed=0,
)
ic = report["ic"]
print(ic["mean"], ic["t"], ic["ci_low"], ic["ci_high"])
print(report["entity_block_usable"], report["permutation_entity"].get("p_value"))
print(report["power"]["mdes_80"], report["verdict"])
```

It returns the same per-date rank IC, within-date and entity-block permutation
nulls, MDES, power table, and verdict (entity-block when usable, otherwise iid
t/CI) as `evaluate_run`. Read the caveats before quoting it:

- `verification_passed` is `None`: this is a statistical audit only. No
  prompt, context, snapshot, or response hash is checked.
- Dates need at least five finite `(score, outcome)` pairs (`min_n=5`).
- The entity-block test uses only entities present on every usable date. Its
  `n_common` and `n_dates` are reported; an unbalanced panel can have a small
  common set even when many tickers appear once. When unusable, the verdict
  falls back to iid t/CI. Even when usable, the balanced-subset verdict can
  disagree with the full-panel between-date t/CI — the randomization interval
  is narrower and the subset's observed IC can differ — so report
  `permutation_entity["observed"]`, `n_common`, the iid CI, and the
  date-permutation p beside the verdict word.
- `as_of`/`date` values in a CSV are assertions, exactly like CSV ingest.
- A null verdict should be read with `power.mdes_80` and `power.table`, not as
  proof of no effect.

## 2. Frontier and thin-coverage markets

Build a point-in-time store from the local sources (FX fixings, bulletins,
event ledgers) with a conservative `published_at` convention, then audit every
decision snapshot:

```python
from datetime import datetime, timezone
from divmeter import Store
from divmeter.leakage import audit_context, leakage_report

store = Store("frontier.sqlite3")
for as_of in decision_dates:                 # tz-aware UTC datetimes
    snapshot = store.snapshot(as_of)         # strict: future rows become excluded evidence
    report = leakage_report(audit_context(snapshot.records, as_of))
    assert report["errors"] == 0, report
    # report["warnings"] keeps expired/forward-valid/future-text flags visible
```

Boundary checks worth running explicitly:

- **Pre-event exclusion:** a snapshot at `event_day − 1 second` must exclude
  the event record (returned in `snapshot.excluded`); the event-day end-of-day
  snapshot must include it. Check every event, not a sample.
- **Determinism:** call `store.snapshot(as_of)` twice and compare `.hash`.
- **Coverage tags:** put `payload["coverage"]` (and `payload["entity"]`) on
  records, then group scored rows by tag yourself before calling
  `evaluate_panel`. Divmeter ships no stratification helper; coverage is
  caller-defined metadata.
- **Shared macro facts:** tag with `payload["shared"] = True` or pass
  `allow_untagged=True` to `Runner`; otherwise untagged records are warned and
  dropped from entity contexts.

The snapshot scan loads all matching rows into Python; it is fine for
thousands of records, not millions.

## 3. Prediction markets

No market-price adapter ships yet (see [`ROADMAP.md`](ROADMAP.md)). The recipe
with the shipped pieces:

1. Add a `SourceRecord` per market quote snapshot: `logical_id` = market id +
   quote timestamp, `published_at` = quote time, `payload` = market id, implied
   probability, resolution time.
2. Run the LLM forecast through `Runner` as usual; the context now contains the
   market snapshot visible at the decision time, not the later settlement.
3. Compare the model forecast with the market-implied probability. For binary
   markets, `divmeter.evaluate.brier`, `log_loss`, and `calibration_table` are
   available but are **not** part of the verdict; the verdict is rank IC across
   markets per date.
4. With few independent dates the MDES will be large. Report it.

What is missing: a connector that keeps quote history (not just the latest
price), resolution outcomes, and market membership; index/membership history is
a separate problem.

## 4. Benchmark auditing

### Rebuild inside Divmeter

Put the published design's inputs into a store with real `published_at` values,
run the same rules through `Runner` (`strict=True`, `model_cutoff` set), and
report which numbers survive alongside the leakage findings. `verify` proves
internal consistency of what you built; it does not prove the vendor timestamps
or the paper's original data.

### Audit a released panel statistically

When a paper releases a decision-level CSV but not the prompts, contexts, or
licensed inputs, `evaluate_panel` on the released rows checks the estimator and
power claims without pretending to rebuild the context: compare the reported
mean IC, t, CI, MDES, and power table with what the released numbers support,
and state plainly that no Stage 3 context rebuild occurred. Use `cutoff` on
`evaluate_panel` (or `divmeter score --cutoff`) for a pre/post-cutoff contrast;
it is a screen, not proof of memorization.

The repository's five-paper audit is the boundary-audit example
([`audits/literature/SYNTHESIS.md`](../audits/literature/SYNTHESIS.md)); the
P1 statistic replication is a Stage 4 check, not a context rebuild.

## Before trusting any score

1. Were `published_at` values verified against a primary source, or asserted?
2. Did the run use `strict=True`, and did `verify` pass?
3. What are the number of independent dates and the MDES at 80% power?
4. Were outcomes resolved after the horizon (`set_outcome` / `verify` timing)?
5. Is the entity-block test usable, and how many common entities did it use?
6. Was the model's training cutoff before the outcome window?
7. Does any caveat prefix the verdict (`invalid`, `unverified run`,
   `pre-cutoff`, `unparsed-output`, `outcome-timing`, `outcome-window`)?
