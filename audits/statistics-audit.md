# Chronofence statistics audit

**Scope:** `chronofence/evaluate.py` (scorer, intervals, power/MDES, verdict),
its tests, and the statistical claims in `README.md` and `docs/LEAKAGE.md`.
No source or test files were modified by this audit.

**Method:** nine independent probes under `audits/probe_0*.py`, run against
SciPy 1.18.1 / NumPy 2.5.2 / statsmodels 0.15.0 on Python 3.12. They compare the
package to exact formulas, analytic noncentral-t power, statsmodels' HAC
estimator, and Monte Carlo nulls. Transcript:
`audits/statistics-results.txt` (`python audits/run_all.py`). Monte Carlo
standard errors are reported wherever a rate is quoted.

**Revision audited:** `chronofence/evaluate.py` SHA-256 `7df5e1f7…`
(876 lines, frozen 2026-12-13 23:56), copied to `audits/snapshot/pkg/`. The
working tree changed repeatedly during the audit (11:17-23:56) as fixes landed;
the findings below were re-verified against this revision, and everything
repaired before it is listed under **Fixed during the audit**. Line numbers
refer to the snapshot. `run_all.py` pins `PYTHONPATH` to the snapshot; re-run it
against the live tree to check the current state.

**Bottom line:** the arithmetic is sound. Spearman matches SciPy to 2e-16, the
permutation machinery (within-date and entity-block) is correct and calibrated,
the summary formulas are exact, the power simulation matches the noncentral t,
and `newey_west_se` matches statsmodels exactly. Most of the material findings
from the first pass were fixed while the audit ran — including the significance
gate, the zero-variance "certainty" report, row-order dependence, probability
validation, and a genuine entity-block permutation for date clustering. What
remains is narrower: the **HAC interval is anti-conservative at small `n` and
too short-lagged for strong dependence**, the **iid interval undercovers under
cross-date dependence**, and **MDES/power are still computed from the observed
sd**.

---

## Remaining findings

| # | Severity | Location | Finding |
|---|---|---|---|
| R1 | High | `evaluate.py:170-183`, `236-246`, `761-773` | The HAC interval is anti-conservative at the sample sizes this tool targets: iid type-I is **9.5% at n=6** (nominal 5%), HAC-CI coverage 90%; under AR(1) `rho=0.9` coverage is **37%** because `lag=int(n^(1/3))=1`. The HAC CI is one arm of the verdict's `ci_excludes_zero`; `t_hac` is the fallback significance statistic when no permutation null exists. |
| R2 | Medium-High | `evaluate.py:186-246`, `809-822` | The iid 95% CI still undercovers under cross-date dependence: **56%** under persistent entity effects, **72%** under AR(1) `phi=0.9`. The entity-block randomization CI covers **94%** when entity paths exist; when they do not, only the invalid iid/HAC intervals are shown. |
| R3 | Medium | `evaluate.py:559-576`, `632`, `687-690`, `778-784` | MDES uses the **observed** sd and `z_power` (not a noncentral-t quantile): a near-constant six-date panel reports `MDES_80 = 0.082` where the design value is 0.488; power at the reported MDES is 0.74-0.78 for n=3-6. |
| R4 | Low-Med | `evaluate.py:358-464` | The entity-block test silently returns `nan` when dates do not share at least `min_n` entities, and duplicate `(date, entity)` rows overwrite in `by_date`. The report gives no reason or common-entity count, so the fallback to HAC is invisible. |
| R5 | Low-Med | `evaluate.py:761-786` | Two decision rules and two alphas are combined: a permutation z at **1.96** AND (`iid` CI **or** HAC CI excludes 0). The exact permutation p is available; the report should state the rule and show the interval that drove the verdict (it now shows all three, which helps). |
| R6 | Low | `evaluate.py:466-477`, `486-495`, `380-383` | `brier`/`log_loss` still reject NumPy arrays (truthiness of `probabilities`); `power_simulation(draws=0)` raises `ZeroDivisionError`; the SciPy-free `t` fallback is `1.96 + 2.5/df` (slightly conservative for df>30, table exact). |
| R7 | Low | `README.md:48-55` | The demo table is stale: honest permutation p is 0.4990 (README 0.513), the leaky `t` prints `degenerate` (README `+inf`), and "240 decisions plus a run-level error" does not add to the 247 errors shown. |

Severity: **High** = a reported number can be materially wrong under a realistic
DGP; **Medium** = misleading under common conditions; **Low** = edge case, API,
or documentation.

---

## R1. HAC inference is anti-conservative at small `n` and too short-lagged

`newey_west_se` (`evaluate.py:170-183`):

```python
gamma0 = sum((x - mean) ** 2 for x in values) / n
variance = gamma0 + 2 * sum((1 - k/(lag+1)) * gamma_k)
return sqrt(max(variance, 0) / n)
```

The estimator is the textbook Bartlett HAC and **matches statsmodels exactly**
(`cov_hac(..., use_correction=False)`; max diff < 1e-11 for n=6..120, four lags;
`probe_09_hac.py`). Two small-sample properties matter here:

1. **Biased `gamma0`.** Dividing by `n` instead of `n-1` makes the HAC variance
   smaller than the OLS variance even under iid. At n=6 the mean `se_hac/se_ols`
   is **0.82**, and the type-I rate of `t_hac` at a nominal 5% is **9.5%**
   (n=3: 11.7%, n=12: 10.7%). The estimator is "robust" but not calibrated at
   these `n`.
2. **Short lag.** `lag = max(1, int(n**(1/3)))` gives lag 1 for n <= 7. A
   lag-1 Bartlett HAC captures only `gamma0 + gamma1`, which is `1-rho` of the
   AR(1) long-run variance — 10% at `rho=0.9` — and the finite-sample estimate
   is worse still (mean SE ratio 0.097 in the table below).

`probe_09_hac.py`, 3000 replications per cell:

| rho | n | lag | mean se_hac / true SE | 95% HAC CI coverage |
|---:|---:|---:|---:|---:|
| 0.0 | 6 | 1 | 0.782 | 0.900 |
| 0.0 | 12 | 2 | 0.837 | 0.899 |
| 0.0 | 24 | 2 | 0.913 | 0.915 |
| 0.0 | 48 | 3 | 0.943 | 0.935 |
| 0.5 | 6 | 1 | 0.439 | 0.747 |
| 0.5 | 24 | 2 | 0.675 | 0.820 |
| 0.9 | 6 | 1 | 0.097 | **0.367** |
| 0.9 | 24 | 2 | 0.229 | 0.431 |
| 0.9 | 48 | 3 | 0.325 | 0.520 |

The HAC interval is used in the verdict's `ci_excludes_zero`
(`evaluate.py:768-773`), and `t_hac` is the fallback significance statistic when
the permutation `t_null` is unavailable (`761-767`). The entity-block
permutation keeps the clustered FPR at 6/100, but the printed HAC interval and
the no-permutation fallback are not calibrated.

**Fix:** use the `n/(n-k)` small-sample correction (or
`se = max(se_ols, se_hac)`), raise the lag (e.g. `4*(n/100)**(2/9)`, or
Andrews' automatic bandwidth), and do not use a lag-1 HAC interval as the
primary interval for n=6. The entity-block randomization CI is the better
primary when entity paths exist.

---

## R2. The iid interval undercovers under cross-date dependence

`summarize_ic` (`evaluate.py:186-246`) reports `mean ± t_crit * sd/sqrt(n)`
(clamped to `[-1,1]`) and the verdict uses it as one arm of
`ci_excludes_zero`. Under independent dates it is well calibrated: across
3-30 dates and 8-60 names, coverage of the true population Spearman is
**94.0-95.6%** (`probe_08_coverage.py`, table D). Under dependence it is not:

| DGP | 95% iid CI coverage of the true IC |
|---|---:|
| persistent entity effects, 6 dates x 40 names (true 0) | **56%** |
| AR(1) latent persistence `phi=0.9`, 6 dates x 40 names | **72%** |
| entity-block randomization CI, same persistent panels | **94%** |

`probe_06_verdict.py` Scenario 9 (100 panels): the entity-block randomization
CI covers zero 94/100, while the iid interval covers it 56/100. The verdict
itself is now calibrated (6/100 "detected"; block null 6/100), so the fix to
the *decision* worked. The problem is that the report's first interval —
labelled "iid" at `evaluate.py:809` — is still the one a reader sees, and when
entity paths do not exist (a changing universe, or a pure time-series
dependence with no stable names), no calibrated interval is shown at all.

**Fix:** make the randomization CI the headline when the block test is
available; when it is not, say explicitly that the iid/HAC intervals assume
independent dates and report the effective sample size. A block bootstrap over
dates is the fallback for pure time dependence.

---

## R3. MDES is still computed from the observed sd

`mdes` (`evaluate.py:559-576`) returns
`(t_crit + z_power) * sd / sqrt(n)`, and `evaluate_run` passes
`sd = summary["sd"]` (`evaluate.py:632`, `687-690`). The n<3 guard and the
"not estimable" text are good; the circularity remains for n >= 3.

**Reproduction** (`probe_06_verdict.py` Scenario 7): six dates with ICs in
[0.850, 0.853] gives `sd = 0.0589` and `MDES_80 = 0.082`, while the same design
with a plausible `sd = 0.35` has `MDES_80 = 0.488`. The report prints the 0.082
with no caveat (the power table now carries an "illustrative, uses observed sd"
note, but the MDES line does not).

`probe_05_power.py` also shows the `z_power` approximation: at the reported
MDES, simulated power is **0.739 (n=3), 0.759 (n=4), 0.777 (n=6)** — not 0.80.
The n>=6 rows are 0.78-0.80, so the error is concentrated where the MDES is
most often quoted.

**Fix:** take the sd as a design parameter (or inflate for its uncertainty),
use a noncentral-t quantile, and label the field
`post_hoc_mdes_at_observed_sd` unless a design sd is supplied.

---

## R4. Entity-block fallback is silent

`_entity_block_permutation` (`evaluate.py:358-464`) intersects the entity sets
of the qualifying dates. If fewer than `min_n` entities are common, it returns
`p_value = nan` with no explanation; `evaluate_run` then falls back to the
within-date null (and the HAC interval). A changing universe is common in
finance, so this path is not exotic. Duplicate `(date, entity)` rows also
overwrite in `by_date[date][entity]`, so the entity-block observed IC can differ
from `rank_ic_by_date`, which counts every pair.

**Fix:** return `n_common`, `dates_used`, and a `reason`; report the fallback
in `format_report`; either reject duplicate entity rows or weight them
consistently with the summary.

---

## R5. The decision rule is a composite of two tests and two alphas

`_base_verdict` (`evaluate.py:761-786`):

```python
null_t = perm.get("t_null", nan)
significant_t = abs(null_t) >= 1.96 if finite else abs(t_hac) >= t_crit
ci_excludes_zero = iid_low > 0 or iid_high < 0 or hac_low > 0 or hac_high < 0
if significant_t and ci_excludes_zero: "detected"
if ci_excludes_zero: "borderline: CI excludes zero but the permutation null does not"
```

- The permutation z is compared with **1.96**, while the fallback uses
  `t_critical(n-1)`. The exact Monte Carlo p-value is already computed and
  would be the natural gate.
- `ci_excludes_zero` ORs the iid and HAC intervals, so the *narrower* of the two
  (often the anti-conservative HAC one) can satisfy the gate. The permutation
  z protects the FPR in the clustered case (`probe_06` 6/100), and the iid null
  FPR is 2.5% (3/120), but the rule is hard to explain and hard to audit from
  the report.
- The "borderline" branch can be reached with a CI that excludes zero; the
  label is accurate ("the permutation null does not"), but the two tests are
  not independent, so this is not a multiplicity correction.

**Fix:** choose one primary test (the permutation, with `B >= 1/alpha - 1`),
state it in `README`/`LEAKAGE`, and use the interval only as a description.
If both are kept, report a single combined rule.

---

## R6. Low-severity items

- **NumPy input** (`evaluate.py:466-477`): `_validate_probabilities` iterates
  fine, but `if not probabilities` then raises
  `ValueError: truth value of an array is ambiguous` for any array of length
  > 1. Use `len(...) == 0`.
- **`draws=0`** (`evaluate.py:380-383`): `power_simulation(6, 0.35, 0.2,
  draws=0)` raises `ZeroDivisionError`; the CLI exposes `--power-draws`.
- **SciPy-free fallback** (`evaluate.py:150-154`): `1.96 + 2.5/df` is now
  conservative for `df=31` (2.0406 vs 2.0395) and close for larger `df`; the
  `df <= 30` table is exact. No action needed beyond a comment.

---

## R7. The README demo table is stale

Running `python -m chronofence demo --db :memory:` against the audited revision
prints honest `p = 0.4990` (README 0.513), leaky `t = degenerate` (README
`+inf`), and 247 leakage errors. The prose says "a hard error on every one of
the 240 decisions, plus a run-level contamination error", which does not add to
247. The numbers moved when the permutation test was made order-independent and
the zero-variance panel was made degenerate; the README should be regenerated
from the current demo. No code bug here.

---

## Fixed during the audit (verified)

These were present in the revision the audit began with and are repaired in
`7df5e1f7`. Each is re-tested by the probe named.

| Was | Fix | Evidence |
|---|---|---|
| Verdict gated on `abs(t) >= 2.0`, not the CI's critical value | uses `t_critical(dates-1)`, then the permutation/HAC gate | `probe_06` Scenario 1: CI `[-1.000, 1.000]`, verdict `null` |
| Zero-variance panel: `t=inf`, CI `[mean, mean]`, `MDES=0.0`, "detected" | `t=nan`, CI `[nan, nan]`, `MDES` not estimable, verdict `degenerate: ... not evidence` | `probe_06` Scenario 4 |
| Verdict label depended on `--permutations` (p floor `1/(B+1)`) | decision no longer requires `p < 0.05`; B=10/19/2000 give the same label | `probe_06` Scenario 2 |
| CI could leave `[-1, 1]` | clamped to the parameter space | `probe_04`: 0/2000 endpoints outside (was 61% at 2 dates) |
| Date clustering: 31-53% false "detected" | entity-block permutation + randomization CI | `probe_06` Scenario 9: 6/100 detected, 94% CI coverage (was 32-53%, 56%) |
| Permutation p depended on row order | groups sorted by date | `probe_03`: identical p across rotations |
| Degenerate date made the whole permutation `nan` | non-finite dates filtered consistently | `probe_03`: observed = summary mean |
| `spearman` ranked NaN as a low value | returns `nan` for non-finite input | `probe_01` |
| `brier`/`log_loss` truncated lengths and scored `0.0` with no outcomes | validate lengths, `[0,1]`, `{0,1}` | `probe_07`: all invalid inputs raise |
| `calibration_table` dropped out-of-range p and empty bins | validates p, returns every bin (`n=0`) | `probe_07`: 10 rows, sums to inputs |
| `power_table` seeds collided (`int(effect*1000)`) | `seed + index*1009` | `probe_05` |
| `resolved_rows` overcounted; `detected` dead; `sd=0.35` fabricated | `ic_rows`/`finite_rows`; sd passed through as `nan` | `probe_06` Scenarios 5, 10 |
| MDES reported for 2 dates | `mdes` returns `nan` for `n < 3` | `probe_05` |

---

## Independent numerical checks

### A. Rank / correlation parity (`probe_01_ranks.py`)

| Check | Result |
|---|---|
| `average_ranks` vs `scipy.stats.rankdata(method="average")`, n = 1..500 | exact (max diff 0.0) |
| `spearman` vs `scipy.stats.spearmanr`, random continuous, n = 2..300 | max diff 2.2e-16 |
| 100 random tied configurations (2-5 levels, n = 3..40) | max diff 2.2e-16 |
| constant input | `nan` (matches SciPy) |

### B. Permutation behavior (`probe_03_permutation.py`)

| Check | Result |
|---|---|
| same seed, same rows | identical p |
| rows rotated, same seed | identical p (fixed) |
| between-date level confounding, no within-date relation | observed −0.068, p 0.591 |
| +0.8 vs −0.8 mirrored panels | identical p (two-sided) |
| p floor, B = 19 / 99 / 499 | 0.0500 / 0.0100 / 0.0020 |
| type-I, 120 null panels, B = 199 | 4/120 = 0.033 (MC sd 0.020) |
| constant scores | `nan`, 0 draws |
| 3 good dates + 1 constant-score date | summary and permutation agree |

### C. Power and MDES (`probe_05_power.py`, 20,000 draws)

| n | `mdes(n,0.35)` | power at that MDES | exact 80% MDES |
|---:|---:|---:|---:|
| 3 | 1.040 | 0.739 | 1.142 |
| 4 | 0.704 | 0.759 | 0.745 |
| 6 | 0.488 | 0.777 | 0.502 |
| 8 | 0.397 | 0.785 | 0.405 |
| 12 | 0.307 | 0.791 | 0.311 |
| 24 | 0.208 | 0.796 | 0.209 |
| 48 | 0.144 | 0.798 | 0.145 |
| 96 | 0.101 | 0.799 | 0.101 |

| Check | Result |
|---|---|
| type-I at effect 0, n = 2..60 | 0.0485-0.0522 |
| type-I at alpha 0.01 / 0.10 | 0.0101 / 0.1001 |
| power at 0.2 / 0.35 (n=6) | 0.2084 / 0.5039 vs exact 0.2081 / 0.5068 |
| rejection rule == CI excludes 0 | 0/20,000 mismatches |
| `abs(mean) > mdes` == `abs(t) > t_crit + 0.8416` | exact for n=3, 6, 12 |
| conditional power on observed sd (true 0.507) | p10 0.304, median 0.555, p90 0.934 |

### D. Interval coverage (`probe_06`, `probe_08`, 100-2000 panels)

| Design | iid CI | entity-block randomization CI |
|---|---:|---:|
| iid, 3-30 dates, 8-60 names | 0.940-0.956 | — |
| persistent entity effects, true IC 0 | **0.560** | **0.940** |
| AR(1) `phi=0.9`, 6 dates, 40 names | **0.723** | — |

### E. HAC calibration (`probe_09_hac.py`, 3000 reps)

| rho | n | lag | se_hac / true | 95% coverage |
|---:|---:|---:|---:|---:|
| 0.0 | 6 | 1 | 0.782 | 0.900 |
| 0.0 | 12 | 2 | 0.837 | 0.899 |
| 0.5 | 6 | 1 | 0.439 | 0.747 |
| 0.9 | 6 | 1 | 0.097 | 0.367 |
| 0.9 | 48 | 3 | 0.325 | 0.520 |

`newey_west_se` matches statsmodels to < 1e-11 at n=6, 12, 40, 120.

### F. Verdict behavior (`probe_06_verdict.py`)

| Scenario | Result |
|---|---|
| 2 dates, t=3.00 | CI `[-1.000, 1.000]`, verdict `null` |
| IC = 1.0 on 6 dates | CI `[nan, nan]`, verdict `degenerate: ...` |
| mean 0.503, t=2.63, OLS CI `[0.011, 0.996]` | HAC CI `[-0.052, 1.000]`, verdict `null` |
| 120 null panels, B=199 | 3 false `detected` (2.5%, MC sd 2.0%) |
| persistent names, 100 panels | 6 `detected`; randomization CI 94%; block null 6% |
| one date | `sd_between_dates = nan`, `MDES = nan` |

### G. Probability metrics (`probe_07_probability.py`)

| Input | Behaviour |
|---|---|
| `p=[.1,.4,.35,.8], y=[0,0,1,1]` | Brier 0.158125, log loss 0.472288 (exact) |
| length mismatch, `p` outside `[0,1]`, `y` not in `{0,1}` | `ValueError` (fixed) |
| empty inputs | `nan` |
| 10-bin table, 9 inputs | 10 rows, sum of `n` equals 9 (fixed) |
| NumPy arrays | still `ValueError` from `if not probabilities` |

---

## Verified correct

- Tie-corrected ranks and Spearman (parity with SciPy; constant input → `nan`).
- `rank_ic_by_date`: `min_n`, `None`/non-numeric/`NaN`/`inf` filtering,
  numeric-string coercion, all documented date formats, drop of out-of-range
  ICs in the summary, sorted output, row-order invariance.
- Permutation test: within-date shuffle and entity-block shuffle, two-sided,
  `(1+extreme)/(1+B)` correction, deterministic/order-invariant p, correct
  behavior on constant scores, small and unequal groups.
- `summarize_ic`: `sd` (n−1), `se`, `t`, CI exact; alpha handling; degenerate
  flag; `[-1,1]` clamp; HAC fields wired.
- `newey_west_se`: identical to statsmodels' Bartlett HAC.
- `power_simulation`: type-I 5%, analytic power, alpha scaling, rejection rule
  exactly equals the CI excluding zero.
- Probability validation and the entity-block randomization interval.
- The demo runs end-to-end; the honest arm is −0.043 / t −1.64, the leaky arm
  +1.000 with a degenerate `t` and 247 errors. The README table is stale (R7).

## Audit limitations

- The tree moved during the audit; this report is pinned to `7df5e1f7`. The
  `--cutoff` pretraining contrast and the outcome-timing/horizon-overlap
  caveats added at 23:27-23:56 are not statistically reviewed here.
- The clustering simulations use a specific DGP (persistent entity effects);
  they show that the iid/HAC intervals fail under dependence, not that every
  real panel has this structure. The iid grid confirms the estimator is correct
  when the assumption holds.
- "False positive" in the clustered scenario means a claim about a population
  IC; if the estimand is the realized-panel IC, the interval is descriptive and
  the inference claim is different.
- Monte Carlo error is reported; differences within ~3 MC sd are not findings.
- `brier`/`log_loss`/`calibration_table` are public API but unused by
  `evaluate_run`.

## Reproduction

```powershell
cd chronofence\audits
python run_all.py          # probe_01..probe_09 -> statistics-results.txt
```

Each probe is self-contained and prints `[PASS]`/`[FAIL]`/`[NOTE]` lines with
the numbers quoted above.
