"""Probe 5: mdes formula, power_simulation calibration, rejection/CI consistency."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats
from scipy.integrate import quad
from scipy.optimize import brentq

from _probe_util import check, close, note, summary_line
from chronofence.evaluate import mdes, power_simulation, t_critical


def exact_power(effect: float, n: int, sd: float, alpha: float = 0.05) -> float:
    crit = float(stats.t.ppf(1 - alpha / 2, n - 1))
    ncp = effect * math.sqrt(n) / sd
    try:
        val = float(stats.nct.sf(crit, n - 1, ncp) + stats.nct.cdf(-crit, n - 1, ncp))
        if math.isfinite(val):
            return val
    except Exception:
        pass
    df = n - 1

    def integrand(u: float) -> float:
        root = math.sqrt(max(u, 0.0) / df)
        return (stats.norm.sf(crit * root - ncp) + stats.norm.cdf(-crit * root - ncp)) \
            * stats.chi2.pdf(u, df)

    val, _ = quad(integrand, 0, np.inf, limit=400)
    return float(val)


def exact_mdes(n: int, sd: float, power: float = 0.8, alpha: float = 0.05) -> float:
    return brentq(lambda e: exact_power(e, n, sd, alpha) - power, 1e-6, 10.0)


# -------------------------------------------------------------- type-I error
print("Type-I rate of power_simulation at effect=0 (draws=20000)")
for n in (2, 3, 4, 6, 12, 24, 60):
    rate = power_simulation(n, 0.35, 0.0, draws=20000, seed=1)
    se = math.sqrt(0.05 * 0.95 / 20000)
    check(f"type-I n={n} ~ 5%", abs(rate - 0.05) <= 3 * se, f"{rate:.4f} (MC sd {se:.4f})")

# --------------------------------------------------------------- alpha
for alpha in (0.01, 0.10):
    rate = power_simulation(8, 0.35, 0.0, draws=20000, alpha=alpha, seed=2)
    se = math.sqrt(alpha * (1 - alpha) / 20000)
    check(f"type-I n=8 alpha={alpha}", abs(rate - alpha) <= 3 * se, f"{rate:.4f}")

# ------------------------------------------------- power vs exact noncentral t
print()
print("Power at effect=0.2/0.35, n=6, sd=0.35 (draws=20000)")
for effect in (0.2, 0.35):
    got = power_simulation(6, 0.35, effect, draws=20000, seed=3)
    ref = exact_power(effect, 6, 0.35)
    se = math.sqrt(ref * (1 - ref) / 20000)
    check(f"power(effect={effect}) matches noncentral t", abs(got - ref) <= 3 * se,
          f"sim={got:.4f} exact={ref:.4f}")

# ------------------------------------------------ mdes calibration (the check)
print()
print("MDES calibration: power_simulation at effect=mdes vs nominal 0.80")
rows = []
for n in (3, 4, 6, 8, 12, 24, 48, 96):
    m = mdes(n, 0.35)
    sim = power_simulation(n, 0.35, m, draws=20000, seed=4)
    exact = exact_power(m, n, 0.35)
    rows.append((n, m, sim, exact, exact_mdes(n, 0.35)))
    print(f"  n={n:3d}  mdes={m:.4f}  sim={sim:.3f}  exact={exact:.3f}  exact_mdes={exact_mdes(n, 0.35):.4f}")
check("mdes delivers 80% power for n>=6", all(0.75 <= r[3] <= 0.85 for r in rows if r[0] >= 6),
      str([(r[0], round(r[3], 3)) for r in rows]))
note("mdes is anti-conservative for small n",
     "; ".join(f"n={r[0]}: power@mdes={r[3]:.2f}, exact ratio={r[1]/r[4]:.3f}" for r in rows if r[0] <= 4))
check("mdes refuses n=2 (observed sd is unusable)", math.isnan(mdes(2, 0.35)))

# ------------------------------------------- rejection rule vs reported CI
rng = np.random.default_rng(5)
mismatch = 0
trials = 20000
for _ in range(trials):
    n = int(rng.integers(2, 12))
    ics = rng.normal(0.25, 0.35, n)
    mean = ics.mean()
    sd = ics.std(ddof=1)
    se = sd / math.sqrt(n)
    crit = t_critical(n - 1)
    reject = abs(mean) / se >= crit if se > 0 else False
    ci_excludes_zero = (mean - crit * se > 0) or (mean + crit * se < 0)
    if reject != ci_excludes_zero:
        mismatch += 1
check("power_simulation rejection == 95% CI excluding zero", mismatch == 0,
      f"{mismatch}/{trials} mismatches (>= vs > at the boundary only)")

# --------------------------------- reported power uses the *observed* sd
print()
print("evaluate_run passes the observed sd into the power table / MDES")
true_sd, n, effect = 0.35, 6, 0.35
truth = exact_power(effect, n, true_sd)
rng = np.random.default_rng(6)
reported = []
for _ in range(2000):
    ics = rng.normal(effect, true_sd, n)
    sd_hat = ics.std(ddof=1)
    if sd_hat <= 0:
        continue
    reported.append(exact_power(effect, n, sd_hat))
reported = np.array(reported)
print(f"  true power at effect=0.35: {truth:.3f}")
print(f"  reported power conditional on observed sd: median {np.median(reported):.3f}, "
      f"p10 {np.percentile(reported,10):.3f}, p90 {np.percentile(reported,90):.3f}")
note("power is conditional on a noisy sd estimate",
     f"{np.mean(reported > truth + 0.10):.1%} of 6-date studies overstate power by >10 points; "
     f"{np.mean(reported < truth - 0.20):.1%} understate by >20 points")

# same for mdes
mdes_truth = exact_mdes(n, true_sd)
rep_mdes = []
for _ in range(2000):
    ics = rng.normal(0, true_sd, n)
    sd_hat = ics.std(ddof=1)
    if sd_hat > 0:
        rep_mdes.append(mdes(n, sd_hat))
rep_mdes = np.array(rep_mdes)
print(f"  true 80%-power MDES (sd=0.35, n=6): {mdes_truth:.3f}")
print(f"  reported MDES from observed sd: median {np.median(rep_mdes):.3f}, "
      f"p10 {np.percentile(rep_mdes,10):.3f}, p90 {np.percentile(rep_mdes,90):.3f}")
note("reported MDES can be far below the true one",
     f"{np.mean(rep_mdes < 0.5 * mdes_truth):.1%} of 6-date studies report MDES < half the true value")

# ---------------------------------------------- algebraic threshold check
print()
z80 = stats.norm.ppf(0.8)
for n in (3, 6, 12):
    crit = t_critical(n - 1)
    # |mean| > mdes  <=>  |t| > crit + z80
    hit = []
    for _ in range(2000):
        ics = rng.normal(0.3, 0.35, n)
        mean, sd = ics.mean(), ics.std(ddof=1)
        t = mean / (sd / math.sqrt(n))
        hit.append((abs(mean) > mdes(n, sd)) == (abs(t) > crit + z80))
    check(f"'detected' threshold == |t|>{crit + z80:.3f} (n={n})", all(hit))

note("the 'underpowered' branch is a stricter test than the CI",
     "'suggestive but underpowered' fires when |t| > t_crit + 0.84, i.e. above the 95% CI threshold")

# --------------------------------------------------------------- guards
check("mdes n<2 -> nan", math.isnan(mdes(1, 0.35)))
check("mdes sd<=0 -> nan", math.isnan(mdes(6, 0.0)))
check("power_simulation sd<=0 -> nan", math.isnan(power_simulation(6, 0.0, 0.3)))
check("power_simulation n<2 -> nan", math.isnan(power_simulation(1, 0.35, 0.3)))

summary_line([], [])
