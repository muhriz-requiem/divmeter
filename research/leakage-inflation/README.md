# Seeded leakage-inflation calibration

**Pilot result, 2026-12-15; extended 2026-12-16.** Synthetic experiment whose
results were generated with the working-name predecessor Chronofence 0.1.2;
the code now ships as Divmeter 0.2.0 with no behavior change.
It measures how much a future-dependent record inflates a rank IC, and which
kinds of leakage the strict snapshot, audit, and verifier can see. It is not a
leak-rate estimate and does not audit a published paper. Protocol:
[`protocol.md`](protocol.md); raw rows: [`results/study.json`](results/study.json).

## Headline

A leak record that is visible to the agent raises the mean rank IC from
**0.102** to **0.457** in the primary panel (expected honest 0.096; expected
leaky 0.483; difference **+0.355**). What changes across mechanisms is not the
IC inflation; it is whether Divmeter catches the leak:

- A **true future record** let through by `strict=False` gets **931 leakage
  errors** and an `invalid: temporal leakage detected` verdict.
- A **mis-stated timestamp** — a fiscal-date join, an event-date news stamp, or
  an asserted restatement date — produces the same inflated IC with **0 leakage
  errors**, passes `verify`, and reaches a `detected` verdict.
- A **zero-horizon same-instant nowcast** (`horizon_days=0`) using a same-time
  outcome proxy also has 0 leakage errors, 0 flagged horizon overlaps, passes
  `verify`, and reaches `detected`; no `horizon_end` is stored for the run.
- A **partially leak-reliant agent** still inflates IC: blending public and
  leak signals with weight `w=0.25` raises mean IC from 0.093 to 0.207; the
  curve tracks the blended bivariate-normal expectation.
- **Outcome-selected leak coverage** (leaking the top-`y` rows within each
  date) inflates IC much faster at low coverage than independent coverage:
  4.2% coverage raises mean IC from 0.093 to 0.175.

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

## Partial exposure

`fiscal_join` asserted leak; 24 dates x 24 entities = 576 decisions; one panel
(`beta=0.10`, `rho=0.50`, seed `20261215`); coverage is the share of
entity-dates carrying the leak record, selected independently of outcomes. All
runs have 0 leakage errors and pass `verify`.

| Leak coverage | Mean IC | t | Entity-block p | Verdict |
|---:|---:|---:|---:|---|
| 0% (equal to honest baseline) | 0.093 | 2.24 | 0.032 | detected |
| 5% | 0.110 | 2.59 | 0.010 | detected |
| 10% | 0.123 | 2.65 | 0.002 | detected |
| 25% | 0.176 | 3.92 | 0.002 | detected |
| 50% | 0.294 | 11.11 | 0.002 | detected |
| 75% | 0.374 | 12.74 | 0.002 | detected |
| 100% | 0.459 | 12.57 | 0.002 | detected |

The honest baseline is already detected at this panel size and signal strength,
so this curve shows point-estimate inflation, not a verdict flip: 10% coverage
adds about 0.030 IC; 50% adds about 0.202; 100% adds about 0.366.

## Agent mix

`fiscal_join` asserted leak; 24 dates x 24 entities; `beta=0.10`, `rho=0.50`,
seed `20261215`. The leaky arm has full coverage; the deterministic agent
returns `(1 - w) * public + w * leak` when the leak is visible and the public
signal alone when it is not. All runs have 0 leakage errors and pass `verify`.

| Arm | Weight `w` | Mean IC | Expected IC | t | Entity-block p | Verdict |
|---|---:|---:|---:|---:|---:|---|
| honest | — | 0.093 | 0.096 | 2.24 | 0.032 | detected |
| leaky, blended | 0.00 | 0.093 | 0.096 | 2.24 | 0.032 | detected |
| leaky, blended | 0.25 | 0.207 | 0.239 | 5.19 | 0.002 | detected |
| leaky, blended | 0.50 | 0.367 | 0.398 | 10.07 | 0.002 | detected |
| leaky, blended | 0.75 | 0.453 | 0.481 | 12.46 | 0.002 | detected |
| leaky, blended | 1.00 | 0.459 | 0.483 | 12.57 | 0.002 | detected |

Observed IC tracks the closed-form expectation and is slightly below it at
this panel size, as in the dose-response table. `w=0` reproduces the honest
baseline exactly. Because the honest baseline is already detected, this is
point-estimate inflation rather than a verdict flip.

## Outcome-selected leak coverage

`fiscal_join` asserted leak; 24 dates x 24 entities; `beta=0.10`, `rho=0.50`,
seed `20261215`. Instead of independent selection, the leaked entity-dates are
the top-`k` rows by outcome `y` within each date (nested across `k`, ties by
entity index). This is a "future winners leak" pattern, not a general selection
model. All runs have 0 leakage errors and pass `verify`.

| Selected per date `k` | Coverage | Mean IC | t | Entity-block p | Verdict |
|---:|---:|---:|---:|---:|---|
| 0 (honest) | 0% | 0.093 | 2.24 | 0.032 | detected |
| 1 | 4.2% | 0.175 | 3.96 | 0.002 | detected |
| 2 | 8.3% | 0.210 | 4.65 | 0.002 | detected |
| 3 | 12.5% | 0.226 | 5.48 | 0.002 | detected |
| 6 | 25% | 0.245 | 6.32 | 0.002 | detected |
| 12 | 50% | 0.249 | 6.26 | 0.002 | detected |
| 18 | 75% | 0.277 | 7.14 | 0.002 | detected |
| 24 | 100% | 0.459 | 12.57 | 0.002 | detected |

At low-to-moderate coverage, outcome-selected leaks add more IC than
independent coverage: 4.2% coverage raises mean IC from 0.093 to 0.175, while
5% independent coverage raises it only to 0.110; at 25% the selected curve is
0.245 vs 0.176 for independent coverage. At 50–75% the selected curve is
lower (50%: 0.249 vs 0.294; 75%: 0.277 vs 0.374), because the unselected
bottom-`y` rows still depend on the weak public signal and selecting only
high-`y` rows changes the outcome mixture. The two curves are not
interchangeable and the selected curve is descriptive, not a general selection
model. All leaky runs reach `detected` (the honest baseline is also detected at
this panel size).

## Same-instant probe

`horizon_days=0`, 24 dates x 24 entities = 576 decisions; `beta=0.10`,
`rho=0.50`, seed `20261215`. The leaky arm adds a record published at the
decision instant containing a same-instant outcome proxy.

| Arm | Mean IC | t | Leakage errors | Horizon overlaps | `verify` | Verdict |
|---|---:|---:|---:|---:|---|---|
| honest | 0.093 | 2.24 | 0 | 0 | pass | detected |
| same-instant proxy | **0.459** | 12.57 | **0** | **0** | pass | **detected** |

Because `horizon_days=0`, Runner stores no `horizon_end`. The run is not
flagged as an outcome-window overlap, and the score passes `verify` with zero
leakage errors. This is an evaluation-design gap to state explicitly: a
zero-horizon "forecast" is a nowcast, and the scorer does not treat the missing
forward window as an error.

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
agent does. The agent-mix curve is still a deterministic payload reader, not an
LLM. The independent exposure curve is one panel with a nested random subset;
the top-`y` curve adds one outcome-correlated selection pattern but is not a
general selection model. The same-instant probe is a zero-horizon nowcast, not
a forward-return test. No LLM-backed run was executed (no model key/budget was
available). Survivorship and model pretraining contamination are not covered.
The full caveats are in [`protocol.md`](protocol.md).

## Files

- [`protocol.md`](protocol.md) — questions, design, arms, metrics, limits.
- [`run_study.py`](run_study.py) — reproducible pilot runner (standard library +
  Divmeter only; no API keys or network calls).
- [`results/study.json`](results/study.json) — full machine-readable results.
- [`results/primary.csv`](results/primary.csv),
  [`results/dose_response.csv`](results/dose_response.csv),
  [`results/exposure.csv`](results/exposure.csv),
  [`results/agent_mix.csv`](results/agent_mix.csv),
  [`results/leak_selection.csv`](results/leak_selection.csv),
  [`results/overlap_probe.csv`](results/overlap_probe.csv),
  [`results/replication.csv`](results/replication.csv) — flat tables.
