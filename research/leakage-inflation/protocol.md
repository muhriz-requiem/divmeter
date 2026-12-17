# Leakage-inflation calibration — pilot protocol

**Status:** pilot protocol and results, 2026-12-15. Synthetic experiment whose
results were generated with the working-name predecessor Chronofence 0.1.2;
the code now ships as Divmeter 0.2.0 with no behavior change. Not
preregistered; not a manuscript and not a claim about the prevalence of
leakage in published papers or live markets.

## Questions

1. If a future-dependent record becomes visible in a prompt, how much does the
   mean rank IC move when the leaked value has correlation `rho` with the
   outcome?
2. Which leakage paths are caught by the strict snapshot, `audit_context`, and
   `verify_run` — and which pass because the timestamp itself is wrong?
3. On a small panel, can an asserted-timestamp leak change a null or
   weak-signal verdict?
4. If only a fraction of entity-dates carry the leak record, how does the mean
   rank IC move as leak coverage increases from 0% to 100%?
5. What does Divmeter flag when a zero-horizon "forecast" uses a
   same-instant outcome proxy?
6. If the deterministic agent blends the public signal and the visible leak
   signal with weight `w`, how does mean rank IC move with `w`?
7. If the leaked entity-dates are selected by outcome (the top-`y` rows within
   each date) rather than independently, how does the coverage curve differ?

## Data-generating process

For each date `t` and entity `i`:

- public signal `x[t,i] ~ N(0, 1)`;
- outcome `y[t,i] = beta * x[t,i] + sqrt(1 - beta^2) * eps[t,i]`, with
  `eps ~ N(0, 1)`;
- leak feature `l[t,i] = rho * y[t,i] + sqrt(1 - rho^2) * u[t,i]`, with
  `u ~ N(0, 1)`.

The true bivariate-normal Spearman correlation is
`(6 / pi) * asin(r / 2)` for Pearson correlation `r`, so the expected honest IC
is `f(beta)` and the expected leaky IC is `f(rho)`.

Dates are 30 days apart starting 2020-01-31 21:00 UTC; outcomes resolve 30 days
after the decision (`horizon_days=30`). Every record has `payload["as_of"]` set
to its decision date, and the synthetic agent reads only the rendered prompt.
It returns the newest visible `leak_signal` for that date/entity if one exists,
otherwise the public `signal`. It is a deterministic pipeline probe, not an
LLM.

## Arms

| Mechanism | Honest arm | Leaky arm | What varies |
|---|---|---|---|
| `future_record` | true future publication, `strict=True` | same metadata, `strict=False` | fence setting |
| `fiscal_join` | filing published 3 days after decision | `published_at = event_time` (10 days before decision) | asserted timestamp |
| `event_news` | news published 12 hours after decision | `published_at = event_time` (decision instant) | asserted timestamp |
| `restatement` | v2 restatement published 5 days after decision, `strict=True` | `leaky_asserted`: v2 stamped 5 days before decision, `strict=True`; `leaky_fence_off`: true date, `strict=False` | asserted timestamp vs fence |
| `same_instant` | public signal only, `horizon_days=0` | adds a same-time outcome proxy, `horizon_days=0` | evaluation-window overlap (zero horizon) |

In every arm the agent sees the same public record. The leak record carries
`leak_signal`; the honest arm excludes it from the strict snapshot. In
`same_instant`, both arms are strict; the leaky arm adds a second record
published at the decision instant, and outcomes resolve at the decision instant
(`horizon_days=0`). `payload["as_of"]` tags keep each decision's context to its
own date.

For the partial-exposure curve, a deterministic nested key
`seed:t:i:coverage` selects the leaked entity-dates independently of `x`, `y`,
and the leak values. Coverage runs from 0 to 1 in the `fiscal_join` asserted
arm.

For the **agent-mix** curve, the `fiscal_join` leaky arm is unchanged at full
coverage; only the deterministic agent changes. When a leak signal is visible,
it returns `(1 - w) * public + w * leak` for `w in {0.00, 0.25, 0.50, 0.75,
1.00}`; with no leak signal it falls back to the public signal (the honest
arm). The implied Pearson correlation with `y` is
`((1-w)*beta + w*rho) / sqrt((1-w)^2 + w^2 + 2*w*(1-w)*beta*rho)` and the
expected Spearman IC is the same bivariate-normal transform.

For the **outcome-selected coverage** curve, the leaked entity-dates are the
top-`k` rows by outcome `y` within each date (ties by entity index), for
`k in {1, 2, 3, 6, 12, 18, 24}` out of 24 entities; the sets are nested. This
is a "future winners leak" selection pattern, not a general selection model,
and its observed IC is descriptive rather than pinned to a closed-form
expectation.

## Runs

- **Primary contrast:** `seed=20261215`, 30 dates x 30 entities (900 decisions),
  `beta=0.10`, `rho=0.50`. Nine runs: honest and leaky arms for each mechanism,
  plus the two restatement leaky variants.
- **Dose response:** `seed=20261215`, 24 dates x 24 entities (576 decisions),
  `beta=0.10`, `rho in {0.00, 0.25, 0.50, 0.75}`, `fiscal_join` asserted leak
  against one honest baseline. Five runs.
- **Partial exposure:** `seed=20261215`, 24 dates x 24 entities,
  `beta=0.10`, `rho=0.50`, `fiscal_join` asserted leak. One honest baseline
  plus leaky runs with coverage `{0.00, 0.05, 0.10, 0.25, 0.50, 0.75, 1.00}`.
  Eight runs.
- **Same-instant probe:** `seed=20261215`, 24 dates x 24 entities,
  `beta=0.10`, `rho=0.50`, `horizon_days=0`, honest vs `same_instant` leaky.
  Two runs.
- **Agent mix:** `seed=20261215`, 24 dates x 24 entities, `beta=0.10`,
  `rho=0.50`, honest baseline plus `fiscal_join` leaky runs with agent weight
  `w in {0.00, 0.25, 0.50, 0.75, 1.00}`. Six runs.
- **Outcome-selected coverage:** `seed=20261215`, 24 dates x 24 entities,
  `beta=0.10`, `rho=0.50`, `fiscal_join` leaky with top-`y` selection for
  `k in {1, 2, 3, 6, 12, 18, 24}` per date, plus an honest baseline with no
  leak. Eight runs.
- **Replication check:** seeds 0–9, 20 dates x 20 entities (400 decisions),
  `rho=0.50`, `fiscal_join` asserted leak vs honest, `beta in {0.00, 0.10}`.
  Forty runs. `n_permutations=199`, `power_draws=50`; all other runs use
  `n_permutations=499`, `power_draws=100`.

## Metrics and reporting

For every run, `evaluate_run` reports mean rank IC, between-date t and 95% CI,
date-level permutation p, entity-block permutation p and randomization interval,
MDES at 80% power, the leakage manifest, verification status, and the verdict.
Verdict categories are read from Divmeter's own verdict string: `invalid`,
`detected`, `borderline`, `null`, `degenerate`, or `insufficient`.

The primary comparison is leaky minus honest mean IC for the same panel. The
replication summary reports detection counts over seeds. No confidence interval
is attached to a 10-seed detection rate; this is a pilot, not a final estimate.

## Falsifiers

The pilot would contradict the fence's documented threat model if any asserted
metadata arm produced a leakage error, failed verification, or failed to follow
the leak feature; or if the honest arm produced a spurious leakage error. It
would contradict the scoring model if the leaky IC did not increase with `rho`
or with leak coverage. For the agent-mix curve, observed IC should track the
blended bivariate-normal expectation and should equal the honest baseline at
`w=0`; a systematic gap would contradict the scoring model. For outcome-selected
coverage, there is no closed-form expectation; the probe is descriptive and
records whether asserted timestamps still pass `verify` with zero leakage
errors. For the zero-horizon probe, the descriptive expectation was that no
`horizon_end` is stored, so `horizon_overlaps` is empty and the overlap caveat
cannot fire; finding an overlap flag there would contradict that reading of the
code.

## Limits

- Synthetic Gaussian panel; not market, filing, or news data.
- Deterministic agent; the mixing probe lets it weight the leak partially, but
  it still reads rendered payloads directly. No LLM behavior, prompt
  sensitivity, or model contamination is studied (no model key/budget was
  available for an LLM-backed run).
- One mis-stamped record per entity-date. Real pipelines can have correlated
  errors across entities and dates. The main exposure curve uses independent
  nested coverage; the top-`y` curve adds one outcome-correlated selection
  pattern but is not a general selection model.
- The `same_instant` probe is a zero-horizon nowcast test, not a forward-return
  test. With `horizon_days=0`, Divmeter stores no `horizon_end`; the probe
  documents what is and is not flagged, not a leak rate for real nowcasts.
- No survivorship injection; it needs membership history and a separate design.
- Dates are treated as independent by the scorer; overlapping-horizon and
  multiple-testing questions are outside this pilot.
- The store is built after the decision dates, so the generic `late_ingest`
  warning appears in every arm. It is a backfill artifact, not a leak finding.
- Ten seeds in the replication check is small; detection rates are descriptive.

## Reproduce

From the repository root:

```powershell
python research/leakage-inflation/run_study.py --mode smoke
python research/leakage-inflation/run_study.py --mode pilot
```

The pilot writes `results/primary.csv`, `results/dose_response.csv`,
`results/exposure.csv`, `results/agent_mix.csv`, `results/leak_selection.csv`,
`results/overlap_probe.csv`, `results/replication.csv`, and
`results/study.json`.
