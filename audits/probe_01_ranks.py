"""Probe 1: average_ranks / spearman tie handling vs scipy.stats.spearmanr."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from _probe_util import check, close, note, spearman_exact, summary_line
from chronofence.evaluate import average_ranks, pearson, spearman

rng = np.random.default_rng(20261213)


def compare(name: str, x, y) -> None:
    got = spearman(list(map(float, x)), list(map(float, y)))
    ref = spearman_exact(x, y)
    ok = close(got, ref, 1e-12)
    check(f"spearman {name}", ok, f"got={got!r} scipy={ref!r}")


# ---------------------------------------------------------------- rank parity
for n in (1, 2, 3, 5, 8, 50, 500):
    x = rng.normal(size=n)
    got = np.array(average_ranks(list(x)))
    ref = stats.rankdata(x, method="average")
    check(f"average_ranks matches rankdata n={n}", np.allclose(got, ref, atol=0, rtol=0),
          f"max|diff|={np.max(np.abs(got - ref)) if n else 0}")

# ------------------------------------------------------------ random, no ties
for n in (2, 3, 7, 40, 300):
    x = rng.normal(size=n)
    y = rng.normal(size=n)
    compare(f"random n={n}", x, y)

# ------------------------------------------------------------ tied / discrete
tie_cases = {
    "all x equal": (np.ones(10), rng.normal(size=10)),
    "all y equal": (rng.normal(size=10), np.ones(10)),
    "both constant": (np.ones(8), np.full(8, 3.0)),
    "x tie one pair": ([1, 1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 6]),
    "heavy ints 0-3": (rng.integers(0, 4, 60), rng.integers(0, 4, 60)),
    "heavy ints 0-1": (rng.integers(0, 2, 40), rng.integers(0, 2, 40)),
    "all but one tied": ([1, 2, 2, 2, 2, 2, 2, 2], list(rng.permutation(8))),
    "negative zero": ([-0.0, 0.0, 1.0, -1.0, 2.0], [1, 2, 3, 4, 5]),
    "huge magnitudes": ([1e300, -1e300, 0.0, 5e299], [1, 2, 3, 4]),
    "bool-like": ([False, True, True, False], [1, 2, 3, 4]),
}
for name, (x, y) in tie_cases.items():
    compare(name, np.asarray(x, float), np.asarray(y, float))

# 100 random tie configurations, mixed tie mass
worst = (0.0, None)
for trial in range(100):
    n = int(rng.integers(3, 40))
    levels = int(rng.integers(2, 6))
    x = rng.integers(0, levels, n).astype(float)
    y = rng.integers(0, levels, n).astype(float)
    got = spearman(list(x), list(y))
    ref = spearman_exact(x, y)
    if not close(got, ref, 1e-12):
        note("random tie mismatch", f"trial={trial} n={n} levels={levels} got={got} ref={ref}")
        break
    d = 0.0 if math.isnan(got) else abs(got - ref)
    if d > worst[0]:
        worst = (d, (trial, n, levels))
check("100 random tied configurations match scipy", worst[1] is not None or worst[0] == 0.0,
      f"max|diff|={worst[0]:.3g} at {worst[1]}")

# ------------------------------------------------------------ pearson parity
for n in (2, 5, 40):
    x, y = rng.normal(size=n), rng.normal(size=n)
    got, ref = pearson(list(x), list(y)), float(stats.pearsonr(x, y).statistic)
    check(f"pearson matches scipy n={n}", close(got, ref, 1e-12), f"got={got:.15f} ref={ref:.15f}")

# ------------------------------------------------- degeneracies and guards
check("spearman n=1 -> nan", math.isnan(spearman([1.0], [2.0])))
check("spearman length mismatch -> nan", math.isnan(spearman([1, 2], [1, 2, 3])))
check("spearman constant x -> nan", math.isnan(spearman([1, 1, 1], [1, 2, 3])))

# Non-finite inputs are documented as forbidden for average_ranks but the public
# spearman() neither rejects nor documents them.
for bad in ([math.nan, 1.0, 2.0], [math.inf, 1.0, 2.0]):
    got = spearman(bad, [1.0, 2.0, 3.0])
    note("spearman with non-finite input", f"input={bad} -> {got!r} (no exception, no documentation)")

# Sorting stability: values that differ only by signed zero must tie.
r = average_ranks([-0.0, 0.0])
check("signed zero ties average", r == [1.5, 1.5], f"ranks={r}")

print()
print("Reference values (n=8, one tie group) for the report:")
x8 = [1, 2, 2, 3, 4, 5, 6, 7]
y8 = [1, 2, 3, 4, 5, 6, 7, 8]
print(f"  ranks x={average_ranks([float(v) for v in x8])}")
print(f"  spearman={spearman([float(v) for v in x8], [float(v) for v in y8])!r} "
      f"scipy={spearman_exact(x8, y8)!r}")
summary_line([], [])
