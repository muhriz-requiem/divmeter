"""Probe 9: Newey-West HAC standard error used by the verdict."""

from __future__ import annotations

import math

import numpy as np
import statsmodels.api as sm
from statsmodels.stats.sandwich_covariance import cov_hac

from _probe_util import check, close, note, summary_line
from chronofence.evaluate import ICPoint, newey_west_se, summarize_ic, t_critical


def sm_se(values, lag):
    x = np.asarray(values, float)
    res = sm.OLS(x, np.ones((len(x), 1))).fit()
    return float(math.sqrt(cov_hac(res, nlags=lag, use_correction=False)[0, 0]))


# ------------------------------------------------------- equivalence with statsmodels
rng = np.random.default_rng(11)
for n, lag in ((6, 1), (12, 2), (40, 3), (120, 4)):
    vals = rng.normal(size=n)
    got, ref = newey_west_se(vals, lag), sm_se(vals, lag)
    check(f"newey_west_se matches statsmodels n={n}, lag={lag}", close(got, ref, 1e-10),
          f"{got:.12f} vs {ref:.12f}")

# ------------------------------------------------------- iid small-sample bias
print()
print("iid: se_hac / se_ols (biased gamma0 uses 1/n)")
for n in (3, 6, 12, 24, 60):
    ratios, rejections = [], 0
    trials = 4000
    lag = max(1, int(n ** (1.0 / 3.0)))
    for _ in range(trials):
        x = rng.normal(size=n)
        se_ols = x.std(ddof=1) / math.sqrt(n)
        se_hac = newey_west_se(list(x), lag)
        ratios.append(se_hac / se_ols)
        t_hac = x.mean() / se_hac if se_hac > 0 else 0.0
        rejections += abs(t_hac) >= t_critical(n - 1)
    rate = rejections / trials
    se_mc = math.sqrt(0.05 * 0.95 / trials)
    print(f"  n={n:3d} lag={lag}: mean ratio={np.mean(ratios):.3f}, "
          f"type-I of HAC t={rate:.3f}")
    if n == 6:
        check("HAC t type-I at n=6 is near 5%", abs(rate - 0.05) <= 3 * se_mc,
              f"{rate:.3f} (MC sd {se_mc:.3f})")

# ------------------------------------------------------- AR(1) under-correction
print()
print("AR(1) date ICs: se_hac vs the true long-run SE, 95% HAC CI coverage")
for rho in (0.0, 0.5, 0.9):
    for n in (6, 12, 24, 48):
        trials = 3000
        ses, covers = [], 0
        lag = max(1, int(n ** (1.0 / 3.0)))
        crit = t_critical(n - 1)
        for _ in range(trials):
            eps = rng.normal(size=n)
            x = np.empty(n)
            x[0] = eps[0]
            for t in range(1, n):
                x[t] = rho * x[t - 1] + math.sqrt(1 - rho ** 2) * eps[t]
            se_hac = newey_west_se(list(x), lag)
            ses.append(se_hac)
            m = x.mean()
            if m - crit * se_hac <= 0 <= m + crit * se_hac:
                covers += 1
        true_se = math.sqrt((1 + rho) / (1 - rho) / n)
        print(f"  rho={rho:.1f} n={n:3d} lag={lag}: se_hac/true={np.mean(ses)/true_se:.3f}, "
              f"coverage={covers/trials:.3f}")
        if rho == 0.9 and n == 6:
            check("HAC CI covers under rho=0.9, n=6", covers / trials >= 0.85,
                  f"coverage={covers/trials:.3f}; lag-1 HAC captures only part of the dependence")

# ------------------------------------------------------- lag rule
print()
lags = {n: max(1, int(n ** (1.0 / 3.0))) for n in (3, 6, 7, 8, 12, 27, 64, 125)}
print("  lag rule:", lags)
check("lag grows with n", lags[6] < lags[64])

# ------------------------------------------------------- summarize_ic wiring
pts = [ICPoint(f"2025-{i+1:02d}-28", 10, v) for i, v in enumerate([0.5, 0.5, 0.5, 0.5, 0.5, 0.0])]
s = summarize_ic(pts)
print()
print(f"  wiring: se={s['se']:.4f} se_hac={s['newey_west_se'] if 'newey_west_se' in s else 'n/a'} "
      f"t={s['t']:.3f} t_hac={s['t_hac']:.3f} lag={s['hac_lag']}")
check("summarize_ic exposes the HAC interval", "ci_hac_low" in s and "t_hac" in s)

summary_line([], [])
