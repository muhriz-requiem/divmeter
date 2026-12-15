"""Probe 8: coverage of the between-date t CI for real Spearman panels."""

from __future__ import annotations

import math

import numpy as np

from _probe_util import check, note, rows_for, summary_line
from chronofence.evaluate import rank_ic_by_date, summarize_ic

DATES = [f"2025-{m:02d}-28" for m in range(1, 13)]
rng = np.random.default_rng(4242)


def panel(n_dates: int, n_entities: int, rho: float) -> list[dict]:
    rows = []
    cov = np.array([[1.0, rho], [rho, 1.0]])
    for d in DATES[:n_dates]:
        z = rng.multivariate_normal([0, 0], cov, size=n_entities)
        rows += rows_for(d, z[:, 0], z[:, 1])
    return rows


print("Coverage of the nominal 95% between-date t CI (2000 panels each)")
print(f"{'dates':>5} {'names':>6} {'rhoP':>5} {'rhoS':>5} {'coverage':>9} {'mean width':>11} {'implausible':>11}")
for n_dates in (3, 6, 12, 30):
    for n_entities in (8, 20, 60):
        for rho in (0.0, 0.3):
            # population Spearman for a bivariate normal with Pearson rho
            rho_s = (6.0 / math.pi) * math.asin(rho / 2.0)
            cover = 0
            widths = []
            implausible = 0
            reps = 2000
            for _ in range(reps):
                s = summarize_ic(rank_ic_by_date(panel(n_dates, n_entities, rho)))
                widths.append(s["ci_high"] - s["ci_low"])
                if s["ci_low"] < -1.0 or s["ci_high"] > 1.0:
                    implausible += 1
                if s["ci_low"] <= rho_s <= s["ci_high"]:
                    cover += 1
            rate = cover / reps
            se = math.sqrt(0.95 * 0.05 / reps)
            flag = "OK" if abs(rate - 0.95) <= 3 * se else "LOW"
            print(f"{n_dates:5d} {n_entities:6d} {rho:5.1f} {rho_s:5.3f} {rate:8.3f}  {np.mean(widths):10.3f} "
                  f"{implausible / reps:10.1%}  {flag}")
            if n_dates == 6 and n_entities == 20:
                check(f"coverage >= 90% (dates=6, names=20, rho={rho})", rate >= 0.90,
                      f"coverage={rate:.3f} of the true Spearman {rho_s:.3f}, MC sd={se:.4f}")

note("coverage is the estimand question",
     "the CI is for the mean of the realized date ICs; coverage above is for the "
     "population IC that generated the panel")

# --------------------------------------------------- iid vs autocorrelated dates
print()
print("Effect of cross-date dependence on the same 95% CI (6 dates, 40 names, rho=0)")
reps = 2000
for phi in (0.0, 0.5, 0.9):
    cover = 0
    for _ in range(reps):
        # one latent pair, recycled across dates with AR(1) mixing weight
        u = rng.normal(size=40)
        v = rng.normal(size=40)
        rows = []
        for t, d in enumerate(DATES[:6]):
            a = phi ** t
            s = a * u + math.sqrt(max(0.0, 1 - a * a)) * rng.normal(size=40)
            o = a * v + math.sqrt(max(0.0, 1 - a * a)) * rng.normal(size=40)
            rows += rows_for(d, s, o)
        s = summarize_ic(rank_ic_by_date(rows))
        if s["ci_low"] <= 0.0 <= s["ci_high"]:
            cover += 1
    print(f"  latent persistence phi={phi:.1f}: coverage={cover/reps:.3f}")
    if phi >= 0.9:
        check("coverage survives persistent latent effects", cover / reps >= 0.85,
              f"coverage={cover/reps:.2f} at phi=0.9")

summary_line([], [])
