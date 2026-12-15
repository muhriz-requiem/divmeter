"""Probe 3: permutation_test validity, determinism, grouping, edge cases."""

from __future__ import annotations

import math
import random

import numpy as np

from _probe_util import check, close, note, rows_for, summary_line
from chronofence.evaluate import permutation_test, rank_ic_by_date, spearman, summarize_ic

DATES6 = [f"2025-{m:02d}-28" for m in range(1, 7)]


def panel(ic_targets, n=10, seed=0):
    rng = np.random.default_rng(seed)
    base = np.arange(n, dtype=float)
    rows = []
    for d, target in zip(DATES6, ic_targets):
        best = None
        for _ in range(2000):
            perm = rng.permutation(base)
            rho = spearman(list(base), list(perm))
            if best is None or abs(rho - target) < abs(best[0] - target):
                best = (rho, perm)
            if abs(rho - target) < 0.01:
                break
        rows += rows_for(d, base, best[1])
    return rows


# ------------------------------------------------------------- determinism
rows = panel([0.5] * 6, seed=3)
a = permutation_test(rows, n_permutations=300, seed=11)
b = permutation_test(rows, n_permutations=300, seed=11)
check("same seed -> identical p", a["p_value"] == b["p_value"], f"p={a['p_value']}")
check("observed matches mean of per-date ICs", close(
    a["observed"], summarize_ic(rank_ic_by_date(rows))["mean"], 1e-12),
    f"perm={a['observed']:.12f} summary={summarize_ic(rank_ic_by_date(rows))['mean']:.12f}")

# --------------------------------------------------- row-order (in)variance
p_values = []
for offset in range(6):
    shuffled = rows[offset:] + rows[:offset]
    p_values.append(permutation_test(shuffled, n_permutations=300, seed=11)["p_value"])
note("p depends on input row order at fixed seed", f"p values={['%.4f' % p for p in p_values]}")
check("row order invariance", len(set(p_values)) == 1, f"distinct p={sorted(set(p_values))}")

# ------------------------------------------- within-date shuffle (discriminator)
# Strong between-date level relation, no within-date relation. A global shuffle
# would report a huge IC; a within-date shuffle must report ~0.
rows = []
rng = np.random.default_rng(7)
for d, level in zip(DATES6, (10.0, -10.0, 10.0, -10.0, 10.0, -10.0)):
    s = level + rng.normal(0, 0.01, 12)
    o = np.sign(level) + rng.normal(0, 0.01, 12)
    rows += rows_for(d, s, o)
res = permutation_test(rows, n_permutations=500, seed=1)
check("between-date level confounding is not mistaken for IC", abs(res["observed"]) < 0.3,
      f"observed={res['observed']:.3f}")
check("no false positive on between-date confounding", res["p_value"] > 0.05,
      f"p={res['p_value']:.3f}")

# ------------------------------------------------------------- two-sided
pos = panel([0.8] * 4, seed=5)
neg = []
for r in pos:
    neg.append({**r, "outcome": -r["outcome"]})
rp = permutation_test(pos, n_permutations=400, seed=2)
rn = permutation_test(neg, n_permutations=400, seed=2)
check("two-sided symmetry (+/- observed)", close(rp["p_value"], rn["p_value"], 1e-12),
      f"p+={rp['p_value']:.4f} p-={rn['p_value']:.4f}")
check("strong positive signal detected", rp["p_value"] < 0.01, f"p={rp['p_value']}")
check("strong negative signal detected", rn["p_value"] < 0.01, f"p={rn['p_value']}")

# ------------------------------------------------------------- p floor
perfect = panel([1.0] * 6, n=8, seed=1)
for nperm in (19, 99, 499):
    r = permutation_test(perfect, n_permutations=nperm, seed=1)
    check(f"p floor at n_perm={nperm}", close(r["p_value"], 1.0 / (nperm + 1), 1e-12),
          f"p={r['p_value']:.6f} floor={1.0/(nperm+1):.6f}")
note("permutation budget bounds the verdict",
     "with n_permutations<=19 the p-value floor 1/(n+1) >= 0.05, so 'detected' is unreachable")

# ------------------------------------------------------------- edge cases
constant = rows_for("2025-01-31", [1, 1, 1, 1, 1, 1], [1, 2, 3, 4, 5, 6])
r = permutation_test(constant, n_permutations=100, seed=0)
check("constant scores -> nan p, 0 draws", math.isnan(r["p_value"]) and r["n_permutations"] == 0, f"{r}")

r = permutation_test([], n_permutations=100, seed=0)
check("empty rows -> nan p", math.isnan(r["p_value"]) and r["n_permutations"] == 0)

small = rows_for("2025-01-31", range(4), range(4))
r = permutation_test(small, n_permutations=100, seed=0, min_n=4)
check("min_n=4 admits a 4-row date", r["n_permutations"] == 100, f"{r}")
r = permutation_test(small, n_permutations=100, seed=0, min_n=5)
check("min_n=5 drops a 4-row date", math.isnan(r["p_value"]))

r = permutation_test(perfect, n_permutations=0, seed=0)
note("n_permutations=0 -> p=nan", f"{r}")

# ------------------------------------- one non-finite date poisons the whole test
mixed = panel([0.6, 0.6, 0.6], seed=9)
bad_date = "2025-04-28"
mixed += rows_for(bad_date, [2.0] * 8, range(8))  # constant score -> nan IC
perm = permutation_test(mixed, n_permutations=300, seed=4)
summary = summarize_ic(rank_ic_by_date(mixed))
check("constant-score date is dropped by rank_ic_by_date", summary["dates"] == 3, f"dates={summary['dates']}")
check("permutation.observed equals summary mean when a date is degenerate",
      close(perm["observed"], summary["mean"], 1e-12),
      f"perm.observed={perm['observed']!r} vs summary.mean={summary['mean']!r}")
note("degenerate date handling is inconsistent",
     "rank_ic_by_date drops the date; permutation_test returns nan observed instead of dropping it")

# ------------------------------------------- unequal group sizes / weight
rows = rows_for("2025-01-31", range(20), range(20)) + rows_for("2025-02-28", range(5), list(reversed(range(5))))
r = permutation_test(rows, n_permutations=200, seed=0)
pts = rank_ic_by_date(rows)
check("dates are equally weighted regardless of n", close(r["observed"], sum(p.ic for p in pts) / 2, 1e-12),
      f"observed={r['observed']:.6f} (n=20 IC=1.0 and n=5 IC=-1.0)")

# ------------------------------------------------------------- type-I error
rng = np.random.default_rng(2026)
reps, nperm = 120, 199
rejections = 0
for rep in range(reps):
    rows = []
    for d in DATES6:
        s = rng.normal(size=12)
        o = rng.normal(size=12)
        rows += rows_for(d, s, o)
    if permutation_test(rows, n_permutations=nperm, seed=rep)["p_value"] < 0.05:
        rejections += 1
rate = rejections / reps
se = math.sqrt(0.05 * 0.95 / reps)
check("type-I rate of permutation test ~ 5%", abs(rate - 0.05) <= 3 * se,
      f"rate={rate:.3f} +-{se:.3f} over {reps} null panels")

print()
print(f"Null calibration: {rejections}/{reps} = {rate:.3f}; nominal 0.050, MC sd {se:.4f}")
summary_line([], [])
