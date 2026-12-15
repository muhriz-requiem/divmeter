"""Probe 4: summarize_ic (sd/se/t/CI) and t_critical (table + fallback)."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from _probe_util import check, close, mask_scipy, note, summary_line
from chronofence.evaluate import ICPoint, summarize_ic, t_critical

rng = np.random.default_rng(99)


def pts(vals, n=10):
    return [ICPoint(f"2025-{i+1:02d}-28", n, float(v)) for i, v in enumerate(vals)]


# ------------------------------------------------------------ exact formulas
vals = [0.2, 0.45, 0.1, 0.3, 0.25, 0.5]
s = summarize_ic(pts(vals))
arr = np.array(vals)
mean = arr.mean()
sd = arr.std(ddof=1)
se = sd / math.sqrt(len(vals))
t = mean / se
crit = stats.t.ppf(0.975, len(vals) - 1)
check("mean", close(s["mean"], mean, 1e-14), f"{s['mean']:.15f} vs {mean:.15f}")
check("sd (n-1)", close(s["sd"], sd, 1e-14), f"{s['sd']:.15f} vs {sd:.15f}")
check("se", close(s["se"], se, 1e-14), f"{s['se']:.15f} vs {se:.15f}")
check("t", close(s["t"], t, 1e-13), f"{s['t']:.12f} vs {t:.12f}")
check("CI low", close(s["ci_low"], mean - crit * se, 1e-13))
check("CI high", close(s["ci_high"], mean + crit * se, 1e-13))
check("decisions", s["decisions"] == 60)
check("negative_dates", s["negative_dates"] == 0)
check("per_date serialized", len(s["per_date"]) == 6 and s["per_date"][0]["ic"] == 0.2)

# --------------------------------------------------------------- n = 0 / 1
z = summarize_ic([])
check("empty -> zeros and nan", z["dates"] == 0 and z["decisions"] == 0 and math.isnan(z["mean"])
      and math.isnan(z["ci_low"]))
one = summarize_ic(pts([0.4]))
check("one date -> mean only", one["dates"] == 1 and one["mean"] == 0.4
      and math.isnan(one["sd"]) and math.isnan(one["se"]) and math.isnan(one["t"])
      and math.isnan(one["ci_low"]))

# --------------------------------------------------------------- alpha paths
for alpha in (0.01, 0.05, 0.10, 0.20):
    s = summarize_ic(pts(vals), alpha=alpha)
    c = stats.t.ppf(1 - alpha / 2, len(vals) - 1)
    check(f"alpha={alpha} CI width", close(s["ci_high"] - s["ci_low"], 2 * c * se, 1e-13),
          f"width={s['ci_high'] - s['ci_low']:.6f} expected={2 * c * se:.6f}")

# --------------------------------------------------------------- zero variance
for v in (1.0, -0.7, 0.0):
    s = summarize_ic(pts([v] * 6))
    print(f"  zero-variance IC={v:+.2f}: mean={s['mean']:+.2f} sd={s['sd']!r} se={s['se']!r} "
          f"t={s['t']!r} CI=[{s['ci_low']!r}, {s['ci_high']!r}] degenerate={s['degenerate']}")
check("zero variance -> t is nan and degenerate", math.isnan(summarize_ic(pts([1.0] * 6))["t"])
      and summarize_ic(pts([1.0] * 6))["degenerate"])
check("zero variance zero mean -> nan t", math.isnan(summarize_ic(pts([0.0] * 6))["t"]))
sneg = summarize_ic(pts([-0.7] * 6))
note("crossing a zero-variance check by float noise",
     f"identical IC=-0.7 gives sd={sneg['sd']:.1e}, t={sneg['t']:.3e}, degenerate={sneg['degenerate']}")
note("zero-variance CI is a point", "CI=[mean, mean] claims zero uncertainty; should be undefined or [-1, 1]")

# --------------------------------------------------------------- nan poisoning
s = summarize_ic(pts([0.5, 0.5, float("nan")]))
note("one nan IC is dropped", f"dates={s['dates']} mean={s['mean']!r} sd={s['sd']!r} t={s['t']!r}")
check("nan IC is dropped", s["dates"] == 2 and close(s["mean"], 0.5, 1e-15))

# --------------------------------------------------------------- out of range
s = summarize_ic(pts([0.5, 1.5, -2.0]))
note("ICs outside [-1,1] are dropped", f"dates={s['dates']} mean={s['mean']:.3f}")

# --------------------------------------------------------------- t critical
print()
exact_err = max(abs(t_critical(df) - float(stats.t.ppf(0.975, df))) for df in range(1, 101))
check("t_critical with scipy == scipy.ppf", exact_err < 1e-12, f"max err={exact_err:.2e}")

with mask_scipy():
    print("  scipy blocked; fallback path:")
    fb = {df: t_critical(df) for df in (1, 2, 3, 5, 10, 20, 30, 31, 40, 60, 100, 500)}
    print("  ", {k: round(v, 4) for k, v in fb.items()})
    refs = {df: float(stats.t.ppf(0.975, df)) for df in fb}
    errs = {df: abs(fb[df] - refs[df]) for df in fb}
    note("scipy-free fallback error",
         f"max abs err={max(errs.values()):.4f} at df={max(errs, key=errs.get)}; "
         f"df=1: {fb[1]:.3f} vs {refs[1]:.3f}")
    check("table df<=30 is the published t table", all(abs(fb[df] - round(refs[df], 3)) < 1e-9
          for df in fb if df <= 30))
    check("fallback is never anti-conservative for df>30",
          all(fb[df] >= refs[df] - 1e-9 for df in fb if df > 30),
          str({df: round(fb[df] - refs[df], 5) for df in fb if df > 30}))
    check("fallback within 1% for df>30", all(errs[df] < 0.01 * refs[df]
          for df in fb if df > 30))

# ------------------------------------------------ CI width vs possible range
print()
for ndates in (2, 3, 4, 6):
    weird = 0
    for _ in range(2000):
        vals = np.clip(rng.normal(0.3, 0.15, ndates), -0.99, 0.99)
        s = summarize_ic(pts(list(vals)))
        if s["ci_low"] < -1.0 or s["ci_high"] > 1.0:
            weird += 1
    note(f"t-CI outside [-1,1] with {ndates} dates",
         f"{weird}/2000 panels (true mean 0.3, sd 0.15)")

summary_line([], [])
