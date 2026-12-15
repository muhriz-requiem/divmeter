"""Probe 7: brier, log_loss, calibration_table correctness and guards."""

from __future__ import annotations

import math

import numpy as np

from _probe_util import check, close, note, summary_line
from chronofence.evaluate import brier, calibration_table, log_loss


def attempt(fn, *args, **kw):
    try:
        return "ok", fn(*args, **kw)
    except Exception as exc:  # noqa: BLE001
        return "err", type(exc).__name__


p = [0.1, 0.4, 0.35, 0.8]
y = [0, 0, 1, 1]

# --------------------------------------------------------------- happy path
ref_brier = float(np.mean([(a - b) ** 2 for a, b in zip(p, y)]))
ref_ll = float(np.mean([-(b * math.log(a) + (1 - b) * math.log(1 - a)) for a, b in zip(p, y)]))
check("brier matches numpy", close(brier(p, y), ref_brier, 1e-15), f"{brier(p, y)} vs {ref_brier}")
check("log_loss matches numpy", close(log_loss(p, y), ref_ll, 1e-15), f"{log_loss(p, y)} vs {ref_ll}")
check("brier perfect forecasts -> 0", brier([1.0, 0.0], [1, 0]) == 0.0)
check("log_loss perfect forecasts ~ 0", log_loss([1.0, 0.0], [1, 0], eps=1e-12) < 1e-10)
note("log_loss perfect with default eps", f"p=1,y=1 -> {log_loss([1.0], [1]):.3e}; "
     "a confident miss costs 27.6")

# --------------------------------------------------------------- validations
print()
print("Misaligned / invalid inputs:")
cases = [
    ("probs longer", [0.9, 0.9], [1]),
    ("outcomes longer", [0.9], [1, 0]),
    ("empty outcomes", [0.9], []),
    ("empty probs", [], [1]),
    ("p > 1", [1.5], [1]),
    ("p < 0", [-0.2], [1]),
    ("y = 2", [0.5], [2]),
    ("y = 0.5", [0.5], [0.5]),
]
for name, probs, outs in cases:
    b = attempt(brier, probs, outs)
    l = attempt(log_loss, probs, outs)
    print(f"  {name:16s} brier={b} log_loss={l}")

check("brier raises on length mismatch", attempt(brier, [0.9, 0.9], [1])[0] == "err")
check("brier raises when outcomes are empty", attempt(brier, [0.9], [])[0] == "err")
check("log_loss raises when outcomes are empty", attempt(log_loss, [0.9], [])[0] == "err")
check("brier raises on p outside [0,1]", attempt(brier, [1.5], [1])[0] == "err")
check("brier raises on non-binary outcomes", attempt(brier, [0.5], [2])[0] == "err")
check("log_loss raises on non-binary outcomes", attempt(log_loss, [0.5], [2])[0] == "err")
check("both empty -> nan", math.isnan(brier([], [])) and math.isnan(log_loss([], [])))

# --------------------------------------------------------------- numpy input
print()
for name, fn in (("brier", brier), ("log_loss", log_loss)):
    outcome = attempt(fn, np.array([0.2, 0.8]), np.array([0, 1]))
    note(f"{name} numpy input", str(outcome))

# --------------------------------------------------------------- calibration
print()
probs = [0.01, 0.04, 0.11, 0.29, 0.30, 0.55, 0.79, 0.99, 1.0]
outs = [0, 0, 0, 1, 0, 1, 1, 1, 1]
table = calibration_table(probs, outs, bins=10)
print(f"  rows={len(table)} (requested 10); total n={sum(r['n'] for r in table)} of {len(probs)}")
for r in table:
    print(f"   [{r['bin_low']:.1f},{r['bin_high']:.1f}) n={r['n']:.0f} "
          f"pbar={r['mean_probability']:.4f} rate={r['observed_rate']:.3f}")
check("calibration sums to the inputs", sum(r["n"] for r in table) == len(probs))
check("calibration reports every bin (including empty)", len(table) == 10,
      "returns 10 rows, including empty bins")
check("calibration boundary p=0.30 lands in [0.3,0.4)", any(
    r["bin_low"] == 0.3 and r["n"] == 1 for r in table))
check("calibration raises on out-of-range p",
      attempt(calibration_table, [0.5, 1.2], [0, 1])[0] == "err")
check("calibration raises on bins < 1",
      attempt(calibration_table, [0.5], [1], bins=0)[0] == "err")

members = [(a, b) for a, b in zip(probs, outs) if 0.2 <= a < 0.3]
row = table[2]
check("bin mean probability correct", close(row["mean_probability"], np.mean([m[0] for m in members])),
      f"{row['mean_probability']} vs {np.mean([m[0] for m in members])}")
check("bin observed rate correct", close(row["observed_rate"], np.mean([m[1] for m in members])))

note("no ECE / reliability summary", "calibration_table returns raw bins only; no scalar calibration error")

# --------------------------------------------------------------- NaN input
print()
for name, fn in (("brier", brier), ("log_loss", log_loss)):
    print(f"  {name} with nan -> {attempt(fn, [0.5, math.nan], [0, 1])}")

summary_line([], [])
