"""Probe 6: evaluate_run verdict, false positives/negatives, clustering, MDES use."""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import numpy as np

from _probe_util import check, close, note, rows_for, summary_line
from chronofence.evaluate import (
    evaluate_run,
    format_report,
    mdes,
    permutation_test,
    rank_ic_by_date,
    summarize_ic,
    t_critical,
)


class FakeStore:
    def __init__(self, rows, manifest=None, status="completed"):
        self.rows = rows
        self.manifest = manifest or {"leakage": {"errors": 0, "warnings": 0, "passed": True}}
        self.status = status

    def get_run(self, run_id):
        return SimpleNamespace(run_id=run_id, status=self.status, manifest=self.manifest)

    def joined(self, run_id):
        return self.rows


def panel(ic_targets, n=12, seed=0):
    from _probe_util import make_panel
    return make_panel(ic_targets, n_entities=n, seed=seed)


D6 = [f"2025-{m:02d}-28" for m in range(1, 7)]


def verdict(rows, **kw):
    return evaluate_run(FakeStore(rows), "r", **kw)


# ------------------------------------------------ 1. CI vs verdict contradiction
print("Scenario 1: two dates, mean IC 0.45, t ~ 3, CI crosses zero")
rows = panel([0.3, 0.6], n=12, seed=42)
rep = verdict(rows, n_permutations=2000, power_draws=200)
ic = rep["ic"]
crit = t_critical(ic["dates"] - 1)
print(f"  dates={ic['dates']} mean={ic['mean']:.3f} t={ic['t']:.2f} crit(df=1)={crit:.3f}")
print(f"  95% CI=[{ic['ci_low']:+.3f}, {ic['ci_high']:+.3f}]  perm p={rep['permutation']['p_value']:.4f}")
print(f"  verdict={rep['verdict']!r}")
check("CI and verdict agree (no 'detected' with a CI containing 0)",
      not (ic["ci_low"] < 0 < ic["ci_high"] and rep["verdict"].startswith("detected")),
      "the audited revision gates on t_critical, so this contradiction is fixed")

# ------------------------------------------------ 2. permutation budget
print()
print("Scenario 2: identical perfect panel, different --permutations budget")
perfect = panel([0.9] * 6, n=12, seed=7)
for budget in (10, 19, 2000):
    rep = verdict(perfect, n_permutations=budget, power_draws=200)
    p = rep["permutation"]["p_value"]
    print(f"  n_perm={budget:5d}: p={p:.4f} verdict={rep['verdict']!r} mdes={rep['power']['mdes_80']}")
    if budget == 10:
        v10, p10 = rep["verdict"], p
    elif budget == 19:
        v19 = rep["verdict"]
    else:
        v2000 = rep["verdict"]
check("verdict is invariant to the permutation budget", v10 == v2000 == v19,
      f"n_perm=10 -> {v10!r}; 19 -> {v19!r}; 2000 -> {v2000!r}")

# ------------------------------------------------ 3. strong result mislabeled
print()
print("Scenario 3: mean IC .85, t ~ 26, CI excludes 0, permutation budget 19")
rows = panel([0.75, 0.80, 0.85, 0.90, 0.90, 0.95], n=14, seed=11)
rep19 = verdict(rows, n_permutations=19, power_draws=200)
rep2000 = verdict(rows, n_permutations=2000, power_draws=200)
print(f"  mean={rep19['ic']['mean']:.3f} t={rep19['ic']['t']:.1f} "
      f"CI=[{rep19['ic']['ci_low']:.3f},{rep19['ic']['ci_high']:.3f}]")
print(f"  verdict p_floor=0.05: {rep19['verdict']!r}")
print(f"  verdict p_2000:      {rep2000['verdict']!r}")
check("strong CI-significant result is detected", rep19["verdict"].startswith("detected"),
      f"t=46, CI excludes 0, but verdict={rep19['verdict']!r}")
note("two labels for one dataset", f"same rows: {rep19['verdict']!r} vs {rep2000['verdict']!r}")

# ------------------------------------------------ 3b. CI-significant but "null"
print()
print("Scenario 3b: CI excludes zero, permutation budget 19, label check")
rows = panel([-0.2, 0.1, 0.5, 0.9, 1.0, 0.7], n=12, seed=13)
rep = verdict(rows, n_permutations=19, power_draws=200)
ic = rep["ic"]
print(f"  mean={ic['mean']:.3f} sd={ic['sd']:.3f} t={ic['t']:.2f} "
      f"CI=[{ic['ci_low']:.3f},{ic['ci_high']:.3f}] p={rep['permutation']['p_value']:.4f}")
print(f"  mdes={rep['power']['mdes_80']:.3f} verdict={rep['verdict']!r}")
print(f"  HAC t={rep['ic']['t_hac']:+.2f} CI=[{rep['ic']['ci_hac_low']:+.3f},{rep['ic']['ci_hac_high']:+.3f}]"
      f" entity-block p={rep['permutation_entity']['p_value']:.3f}")
check("report exposes the interval behind the verdict",
      "HAC t:" in format_report(rep) and "entity-block" in format_report(rep),
      "the OLS interval can exclude zero while the HAC interval includes it")

# ------------------------------------------------ 4. degenerate CI
print()
print("Scenario 4: zero between-date variance, default budget")
rows = panel([1.0] * 6, n=10, seed=3)
rep = verdict(rows, n_permutations=2000, power_draws=200)
print(f"  t={rep['ic']['t']} CI=[{rep['ic']['ci_low']}, {rep['ic']['ci_high']}] "
      f"mdes={rep['power']['mdes_80']} verdict={rep['verdict']!r}")
line = [l for l in format_report(rep).splitlines() if "95% CI" in l][0]
print("  report line:", line.strip())
check("zero-variance CI is undefined", math.isnan(rep["ic"]["ci_low"]) and math.isnan(rep["ic"]["ci_high"]),
      "a zero-variance panel no longer reports a finite zero-width interval")

# ------------------------------------------------ 5. resolved_rows inflation
print()
print("Scenario 5: resolved_rows counts rows that never enter an IC")
rows = panel([0.5] * 6, n=8, seed=5)
rows[0]["outcome"] = "n/a"
rows[3]["outcome"] = float("nan")
rep = verdict(rows, n_permutations=200, power_draws=100)
print(f"  rows={rep['rows']} resolved_rows={rep['resolved_rows']} "
      f"ic_rows={rep.get('ic_rows')} ic.decisions={rep['ic']['decisions']}")
check("report distinguishes resolved rows from IC rows",
      rep.get("ic_rows") == rep["ic"]["decisions"],
      "the verdict now exposes ic_rows alongside resolved_rows")

# ------------------------------------------------ 6. dead 'detected'
check("dead 'detected' field is gone", "detected" not in rep,
      "was computed at 399-403 and never returned; removed in the 0b3d02e0 revision")

# ------------------------------------------------ 7. MDES with a tiny observed sd
print()
print("Scenario 7: reported MDES_80 from a near-constant six-date panel")
rows = panel([0.850, 0.852, 0.851, 0.853, 0.852, 0.851], n=20, seed=9)
rep = verdict(rows, n_permutations=500, power_draws=200)
sd_hat = rep["ic"]["sd"]
print(f"  observed sd={sd_hat:.5f}, reported MDES_80={rep['power']['mdes_80']:.4f}")
print(f"  80%-power MDES if sd were 0.35 (n=6): {mdes(6, 0.35):.3f}")
note("MDES_80 is computed from the observed sd",
     "a near-constant panel reports an MDES an order of magnitude below the design's real one")

# ------------------------------------------------ 8. type-I rate of the verdict
print()
print("Scenario 8: type-I rate of the full verdict on null panels (6 dates x 12 names)")
rng = np.random.default_rng(123)
reps, detected = 120, 0
for rep_i in range(reps):
    rows = []
    for d in D6:
        rows += rows_for(d, rng.normal(size=12), rng.normal(size=12))
    if verdict(rows, n_permutations=199, power_draws=100)["verdict"].startswith("detected"):
        detected += 1
fpr = detected / reps
se = math.sqrt(0.05 * 0.95 / reps)
check("verdict false-positive rate is near 5%", fpr <= 0.05 + 3 * se, f"FPR={fpr:.3f} +-{se:.3f}")
fwer20 = 1 - (1 - fpr) ** 20
note("no multiplicity control across runs", f"with {reps} null runs the gate fired {detected} times; "
     f"P(>=1 'detected' in 20 independent null runs) ~ {fwer20:.0%}")

# --------------------------------- 9. date clustering: effective sample size = 1
print()
print("Scenario 9: persistent entity effects (6 dates, 40 names, zero population IC)")
rng = np.random.default_rng(77)
reps = 100
within_rej, block_rej, coverage, rand_cov = 0, 0, 0, 0
from chronofence.evaluate import spearman

for _ in range(reps):
    u = rng.normal(size=40)
    v = rng.normal(size=40)  # independent of u: population IC = 0
    s_all = {d: u + rng.normal(0, 0.5, 40) for d in D6}
    o_all = {d: v + rng.normal(0, 0.5, 40) for d in D6}
    rows = []
    for d in D6:
        for i in range(40):
            rows.append({"as_of": d, "entity": f"E{i}",
                         "forecast_value": float(s_all[d][i]),
                         "outcome": float(o_all[d][i])})

    summ = summarize_ic(rank_ic_by_date(rows))
    if summ["ci_low"] < 0 < summ["ci_high"]:
        coverage += 1
    rep = evaluate_run(FakeStore(rows), "r", n_permutations=199, power_draws=50)
    if rep["verdict"].startswith("detected"):
        within_rej += 1
    ent = rep.get("permutation_entity") or {}
    if ent.get("randomization_ci_low", 1) < 0 < ent.get("randomization_ci_high", -1):
        rand_cov += 1

    # Entity-block permutation: one permutation of names applied to every date.
    obs_mean = float(np.mean([spearman(list(s_all[d]), list(o_all[d])) for d in D6]))
    extreme = 0
    for _p in range(199):
        perm = rng.permutation(40)
        null_mean = float(np.mean([spearman(list(s_all[d]), list(o_all[d][perm])) for d in D6]))
        if abs(null_mean) >= abs(obs_mean):
            extreme += 1
    if (1 + extreme) / 200 < 0.05:
        block_rej += 1

print(f"  verdict 'detected': {within_rej}/{reps}")
print(f"  iid 95% CI covers the true population IC (0): {coverage}/{reps}")
print(f"  entity-block randomization CI covers 0: {rand_cov}/{reps}")
print(f"  entity-block permutation rejects at 5%: {block_rej}/{reps}")
check("verdict false-positive rate under clustering <= 10%", within_rej / reps <= 0.10,
      f"detected={within_rej/reps:.0%}")
check("entity-block randomization CI covers ~95%", rand_cov / reps >= 0.85,
      f"coverage={rand_cov/reps:.0%}")
note("iid interval is not the clustered interval",
     f"the iid 95% CI covers 0 in only {coverage/reps:.0%} of the same panels")

# ------------------------------- 11. the verdict no longer consults the null
print()
print("Scenario 11: binary outcomes, t significant but permutation p > 0.05")
rng2 = random.Random(7)
found = None
for trial in range(400):
    rows = []
    for d in D6:
        scores = list(range(8))
        outs = [1] * 3 + [0] * 5
        rng2.shuffle(scores)
        rng2.shuffle(outs)
        for sc, oc in zip(scores, outs):
            rows.append({"as_of": d, "entity": f"E{sc}", "forecast_value": float(sc),
                         "outcome": float(oc)})
    pts = rank_ic_by_date(rows)
    if len(pts) < 6:
        continue
    summ = summarize_ic(pts)
    if not (abs(summ["t"]) >= t_critical(5) and (summ["ci_low"] > 0 or summ["ci_high"] < 0)):
        continue
    perm = permutation_test(rows, n_permutations=500, seed=1)
    if perm["p_value"] > 0.05:
        found = (rows, perm, trial)
        break
if found:
    rows, perm, trial = found
    rep = verdict(rows, n_permutations=500, power_draws=50)
    print(f"  found at trial {trial}: mean={rep['ic']['mean']:+.3f} t={rep['ic']['t']:+.2f} "
          f"CI=[{rep['ic']['ci_low']:+.3f},{rep['ic']['ci_high']:+.3f}] "
          f"perm p={perm['p_value']:.3f}")
    print(f"  verdict={rep['verdict']!r}")
    check("verdict agrees with the reported permutation p",
          not (perm["p_value"] > 0.05 and rep["verdict"].startswith("detected")),
          "the report shows p > 0.05 next to 'detected'")
else:
    note("no disagreement found", "scenario 11 skipped")

# --------------------------------- 10. fabricated sd for <2 dates
print()
print("Scenario 10: one date / no dates")
one_date = rows_for("2025-01-31", range(8), range(8))
rep = verdict(one_date, n_permutations=200, power_draws=100)
print(f"  dates={rep['ic']['dates']} verdict={rep['verdict']!r} "
      f"power.sd_between_dates={rep['power']['sd_between_dates']} mdes_80={rep['power']['mdes_80']}")
check("sd_between_dates is not invented for a single date",
      rep["power"]["sd_between_dates"] != 0.35 or math.isnan(rep["power"]["sd_between_dates"]),
      "the undefined sd is passed through as nan")

summary_line([], [])
