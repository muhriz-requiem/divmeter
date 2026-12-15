# Leakage-inflation calibration — pilot protocol

**Status:** pilot protocol and results, 2026-12-15. Synthetic experiment using
Chronofence 0.1.2. Not preregistered; not a manuscript and not a claim about
the prevalence of leakage in published papers or live markets.

## Questions

1. If a future-dependent record becomes visible in a prompt, how much does the
   mean rank IC move when the leaked value has correlation `rho` with the
   outcome?
2. Which leakage paths are caught by the strict snapshot, `audit_context`, and
   `verify_run` — and which pass because the timestamp itself is wrong?
3. On a small panel, can an asserted-timestamp leak change a null or
   weak-signal verdict?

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

In every arm the agent sees the same public record. The leak record carries
`leak_signal`; the honest arm excludes it from the strict snapshot.

## Runs

- **Primary contrast:** `seed=20261215`, 30 dates x 30 entities (900 decisions),
  `beta=0.10`, `rho=0.50`. Nine runs: honest and leaky arms for each mechanism,
  plus the two restatement leaky variants.
- **Dose response:** `seed=20261215`, 24 dates x 24 entities (576 decisions),
  `beta=0.10`, `rho in {0.00, 0.25, 0.50, 0.75}`, `fiscal_join` asserted leak
  against one honest baseline. Five runs.
- **Replication check:** seeds 0–9, 20 dates x 20 entities (400 decisions),
  `rho=0.50`, `fiscal_join` asserted leak vs honest, `beta in {0.00, 0.10}`.
  Forty runs. `n_permutations=199`, `power_draws=50`; primary and dose use
  `n_permutations=499`, `power_draws=100`.

## Metrics and reporting

For every run, `evaluate_run` reports mean rank IC, between-date t and 95% CI,
date-level permutation p, entity-block permutation p and randomization interval,
MDES at 80% power, the leakage manifest, verification status, and the verdict.
Verdict categories are read from Chronofence's own verdict string: `invalid`,
`detected`, `borderline`, `null`, `degenerate`, or `insufficient`.

The primary comparison is leaky minus honest mean IC for the same panel. The
replication summary reports detection counts over seeds. No confidence interval
is attached to a 10-seed detection rate; this is a pilot, not a final estimate.

## Falsifiers

The pilot would contradict the fence's documented threat model if any asserted
metadata arm produced a leakage error, failed verification, or failed to follow
the leak feature; or if the honest arm produced a spurious leakage error. It
would contradict the scoring model if the leaky IC did not increase with `rho`.

## Limits

- Synthetic Gaussian panel; not market, filing, or news data.
- Deterministic agent that directly consumes the leak feature; no LLM behavior,
  prompt sensitivity, or model contamination is studied.
- One mis-stamped record per entity-date. Real pipelines can have correlated
  errors across entities and dates.
- No survivorship or outcome-window-overlap injection; those need separate
  designs (survivorship also needs membership history).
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
`results/replication.csv`, and `results/study.json`.
