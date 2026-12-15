# Seeded leakage-inflation calibration

**Pilot result, 2026-12-15.** Synthetic experiment with Chronofence 0.1.2.
It measures how much a future-dependent record inflates a rank IC, and which
kinds of leakage the strict snapshot, audit, and verifier can see. It is not a
leak-rate estimate and does not audit a published paper. Protocol:
[`protocol.md`](protocol.md); raw rows: [`results/study.json`](results/study.json).

## Headline

A leak record that is visible to the agent raises the mean rank IC from
**0.102** to **0.457** in the primary panel (expected honest 0.096; expected
leaky 0.483; difference **+0.355**). What changes across mechanisms is not the
IC inflation; it is whether Chronofence catches the leak:

- A **true future record** let through by `strict=False` gets **931 leakage
  errors** and an `invalid: temporal leakage detected` verdict.
- A **mis-stated timestamp** — a fiscal-date join, an event-date news stamp, or
  an asserted restatement date — produces the same inflated IC with **0 leakage
  errors**, passes `verify`, and reaches a `detected` verdict.

`verify` passing means the stored run is internally consistent; it is not a
claim that the timestamps are true.

## Primary panel

30 dates x 30 entities = 900 decisions; `beta=0.10`, `rho=0.50`, seed
`20261215`. `n_permutations=499`. Entity-block randomization is usable in every
run.

| Mechanism | Arm | Strict | Mean IC | t | Entity-block p | Leakage errors | `verify` | Verdict |
|---|---|---:|---:|---:|---:|---:|---|---|
| `future_record` | honest | on | 0.102 | 3.73 | 0.004 | 0 | pass | detected |
| `future_record` | leaky | **off** | 0.457 | 17.16 | 0.002 | **931** | pass | **invalid: temporal leakage** |
| `fiscal_join` | honest | on | 0.102 | 3.73 | 0.004 | 0 | pass | detected |
| `fiscal_join` | leaky (asserted event date) | on | 0.457 | 17.16 | 0.002 | **0** | pass | **detected** |
| `event_news` | honest | on | 0.102 | 3.73 | 0.004 | 0 | pass | detected |
| `event_news` | leaky (asserted event date) | on | 0.457 | 17.16 | 0.002 | **0** | pass | **detected** |
| `restatement` | honest | on | 0.102 | 3.73 | 0.004 | 0 | pass | detected |
| `restatement` | leaky_asserted | on | 0.457 | 17.16 | 0.002 | **0** | pass | **detected** |
| `restatement` | leaky_fence_off | **off** | 0.457 | 17.16 | 0.002 | **931** | pass | **invalid: temporal leakage** |

MDES at 80% power is 0.079 for the honest runs and 0.077 for the leaky runs.
The `931` errors decompose into 900 `future_publication` errors, 30
`contaminated_snapshot` errors, and one `non_strict_run` error. Honest and
asserted-timestamp arms carry one generic `late_ingest` warning because the
synthetic store is built after the simulated decision dates; the strict-off
arms additionally carry 900 `future_valid_from` warnings.

## Dose response

`fiscal_join` asserted leak; 24 dates x 24 entities = 576 decisions per run;
`beta=0.10`, seed `20261215`. One honest baseline (IC 0.093) is shared across
the leak-strength rows. Every run has 0 leakage errors and passes `verify`.

| Leak correlation `rho` | Expected leaky IC | Observed leaky IC | Verdict |
|---:|---:|---:|---|
| 0.00 (uninformative leak) | 0.000 | -0.002 | null |
| 0.25 | 0.239 | 0.221 | detected |
| 0.50 | 0.483 | 0.459 | detected |
| 0.75 | 0.734 | 0.705 | detected |

The observed IC tracks the bivariate-normal expectation
`(6/pi) * asin(rho/2)`. All observed values are slightly below expectation at
these sample sizes.

## Replication check

`fiscal_join` asserted leak vs honest; seeds 0–9; 20 dates x 20 entities = 400
decisions per run; `rho=0.50`; `n_permutations=199`. All 40 runs have 0 leakage
errors and pass `verify`.

| True signal `beta` | Arm | Detected | Null | Borderline | Mean IC |
|---:|---|---:|---:|---:|---:|
| 0.00 | honest | 0/10 | 10/10 | 0/10 | 0.014 |
| 0.00 | leaky | **10/10** | 0/10 | 0/10 | 0.465 |
| 0.10 | honest | 5/10 | 4/10 | 1/10 | 0.105 |
| 0.10 | leaky | **10/10** | 0/10 | 0/10 | 0.463 |

In this small panel, a single asserted-timestamp leak per entity-date moves
every null or weak-signal replicate to a `detected` verdict without producing a
leakage error. With ten seeds this is a descriptive pilot, not a precise
false-positive or power estimate.

## What this does and does not show

**Shows:** in a controlled panel, a future-dependent record can substantially
inflate mean rank IC; strict mode catches a true future record and invalidates
the score; and a timestamp-assertion leak can pass the store's temporal gate,
the leakage audit, and `verify` while producing the same inflated score.

**Does not show:** that any published paper leaks, that real pipelines have this
leak rate, or that an LLM would use a leaked feature the way this deterministic
agent does. It also does not cover survivorship, outcome-window overlap, or
model pretraining contamination. The full caveats are in
[`protocol.md`](protocol.md).

## Files

- [`protocol.md`](protocol.md) — questions, design, arms, metrics, limits.
- [`run_study.py`](run_study.py) — reproducible pilot runner (standard library +
  Chronofence only; no API keys or network calls).
- [`results/study.json`](results/study.json) — full machine-readable results.
- [`results/primary.csv`](results/primary.csv),
  [`results/dose_response.csv`](results/dose_response.csv),
  [`results/replication.csv`](results/replication.csv) — flat tables.
