"""Shared helpers for the independent statistics audit probes.

These probes import the package under audit and compare it against SciPy /
NumPy ground truth. They never modify the package.
"""

from __future__ import annotations

import math
import sys
from datetime import date, datetime, timezone

import numpy as np
from scipy import stats

FAILS: list[str] = []
NOTES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {name}" + (f"  :: {detail}" if detail else ""))
    if not ok:
        FAILS.append(f"{name} :: {detail}")
    return ok


def note(name: str, detail: str) -> None:
    print(f"[NOTE] {name}  :: {detail}")
    NOTES.append(f"{name} :: {detail}")


def close(a: float, b: float, tol: float = 1e-12) -> bool:
    if math.isnan(a) and math.isnan(b):
        return True
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def rows_for(date_iso: str, scores, outcomes) -> list[dict]:
    return [
        {"as_of": date_iso, "entity": f"E{i}", "forecast_value": float(s), "outcome": float(o)}
        for i, (s, o) in enumerate(zip(scores, outcomes))
    ]


def spearman_exact(x, y) -> float:
    """scipy reference; NaN when either input is constant."""
    with np.errstate(all="ignore"):
        r = stats.spearmanr(np.asarray(x, float), np.asarray(y, float)).statistic
    return float(r)


def make_panel(
    ic_targets,
    n_entities: int = 8,
    seed: int = 0,
    *,
    dates: list[str] | None = None,
) -> list[dict]:
    """Panels whose per-date Spearman IC is close to ``ic_targets``.

    Ranks are permuted to hit a target rho (no ties, so rho is exact to the
    permutation grid). Used to drive evaluate_run through its verdict paths.
    """
    rng = np.random.default_rng(seed)
    dates = dates or [f"2025-{m:02d}-28" for m in range(1, len(ic_targets) + 1)]
    base = np.arange(n_entities, dtype=float)
    rows: list[dict] = []
    for d, target in zip(dates, ic_targets):
        if target >= 0.999:
            rows += rows_for(d, base, base)
            continue
        if target <= -0.999:
            rows += rows_for(d, base, base[::-1])
            continue
        best = None
        for _ in range(4000):
            perm = rng.permutation(base)
            rho = spearman_exact(base, perm)
            if best is None or abs(rho - target) < abs(best[0] - target):
                best = (rho, perm)
            if abs(rho - target) < 0.005:
                break
        rho, perm = best
        rows.extend(rows_for(d, base, perm))
    return rows


def t_crit(df: int, alpha: float = 0.05) -> float:
    return float(stats.t.ppf(1.0 - alpha / 2.0, df))


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def utc_date(*args) -> date:
    return date(*args)


def mask_scipy():
    """Context manager that makes ``import scipy`` fail inside evaluate.py."""
    import contextlib

    @contextlib.contextmanager
    def _cm():
        saved = {k: v for k, v in sys.modules.items() if k == "scipy" or k.startswith("scipy.")}
        for k in list(saved):
            del sys.modules[k]
        sys.modules["scipy"] = None  # type: ignore[assignment]
        try:
            yield
        finally:
            for k in [k for k in sys.modules if k == "scipy" or k.startswith("scipy.")]:
                del sys.modules[k]
            sys.modules.update(saved)

    return _cm()


def summary_line(fails: list[str], notes: list[str]) -> None:
    print()
    print(f"SUMMARY: {len(fails)} failing checks, {len(notes)} notes")
    for f in fails:
        print(f"  FAIL: {f}")
