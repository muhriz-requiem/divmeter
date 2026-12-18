"""Scoring that matches the research question.

Accuracy is not the only target. For a cross-sectional forecast the useful
statistics are rank IC, its between-date distribution, a permutation null, and
the minimum detectable effect. Those are the numbers that tell you whether a
result is evidence or a small sample talking.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime
from statistics import NormalDist
from typing import Any, Iterable, Mapping, Sequence

from .timeutil import parse_datetime

_ND = NormalDist()
_T975 = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    11: 2.201,
    12: 2.179,
    13: 2.160,
    14: 2.145,
    15: 2.131,
    16: 2.120,
    17: 2.110,
    18: 2.101,
    19: 2.093,
    20: 2.086,
    21: 2.080,
    22: 2.074,
    23: 2.069,
    24: 2.064,
    25: 2.060,
    26: 2.056,
    27: 2.052,
    28: 2.048,
    29: 2.045,
    30: 2.042,
}


def average_ranks(values: Sequence[float]) -> list[float]:
    """Ranks with ties averaged. ``values`` must be finite."""
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def pearson(x: Sequence[float], y: Sequence[float]) -> float:
    n = len(x)
    if n < 2 or n != len(y):
        return float("nan")
    mx = sum(x) / n
    my = sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0 or syy <= 0:
        return float("nan")
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return sxy / math.sqrt(sxx * syy)


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    """Spearman rank correlation with tie correction."""
    x = [float(v) for v in x]
    y = [float(v) for v in y]
    if len(x) < 2 or len(x) != len(y):
        return float("nan")
    if not all(math.isfinite(v) for v in x + y):
        return float("nan")
    return pearson(average_ranks(x), average_ranks(y))


@dataclass(frozen=True)
class ICPoint:
    date: str
    n: int
    ic: float


def rank_ic_by_date(
    rows: Sequence[Mapping[str, Any]],
    *,
    date_key: str = "as_of",
    score_key: str = "forecast_value",
    outcome_key: str = "outcome",
    min_n: int = 5,
) -> list[ICPoint]:
    """Compute one Spearman IC per decision date, dropping incomplete rows."""
    groups: dict[str, list[tuple[float, float]]] = {}
    for row in rows:
        score = row.get(score_key)
        outcome = row.get(outcome_key)
        if score is None or outcome is None:
            continue
        try:
            s = float(score)
            o = float(outcome)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(s) and math.isfinite(o)):
            continue
        date = parse_datetime(row[date_key], date_key).date().isoformat()
        groups.setdefault(date, []).append((s, o))

    points: list[ICPoint] = []
    for date in sorted(groups):
        pairs = groups[date]
        if len(pairs) < min_n:
            continue
        xs = [p[0] for p in pairs]
        ys = [p[1] for p in pairs]
        ic = spearman(xs, ys)
        if math.isfinite(ic):
            points.append(ICPoint(date=date, n=len(pairs), ic=ic))
    return points


def t_critical(df: int, alpha: float = 0.05) -> float:
    """Two-sided critical value; SciPy if present, a table otherwise."""
    if df < 1:
        return float("nan")
    try:
        from scipy.stats import t as _t  # type: ignore

        return float(_t.ppf(1.0 - alpha / 2.0, df))
    except Exception:
        if df in _T975:
            return _T975[df]
        # Slightly conservative for 31 <= df <= 100; the exact table is prime.
        return 1.96 + 2.5 / df


def _quantile(values: Sequence[float], q: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def newey_west_se(values: Sequence[float], lag: int) -> float:
    """Newey-West standard error of the mean for a short time series."""
    n = len(values)
    if n < 2 or lag < 0:
        return float("nan")
    mean = sum(values) / n
    gamma0 = sum((x - mean) ** 2 for x in values) / n
    variance = gamma0
    for k in range(1, min(lag, n - 1) + 1):
        gamma = sum(
            (values[i] - mean) * (values[i - k] - mean) for i in range(k, n)
        ) / n
        variance += 2.0 * (1.0 - k / (lag + 1.0)) * gamma
    return math.sqrt(max(variance, 0.0) / n)


def summarize_ic(points: Sequence[ICPoint], alpha: float = 0.05) -> dict[str, Any]:
    valid_points = [
        point
        for point in points
        if math.isfinite(point.ic) and -1.0 <= point.ic <= 1.0
    ]
    points = valid_points
    xs = [p.ic for p in points]
    n = len(xs)
    if n == 0:
        return {
            "dates": 0,
            "decisions": 0,
            "mean": float("nan"),
            "sd": float("nan"),
            "se": float("nan"),
            "t": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "t_hac": float("nan"),
            "ci_hac_low": float("nan"),
            "ci_hac_high": float("nan"),
            "hac_lag": 0,
            "negative_dates": 0,
            "degenerate": True,
        }
    mean = sum(xs) / n
    degenerate = False
    if n == 1:
        sd = float("nan")
        se = float("nan")
        t = float("nan")
        lo = hi = float("nan")
        degenerate = True
    else:
        sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1))
        se = sd / math.sqrt(n)
        if se > 0:
            t = mean / se
            crit = t_critical(n - 1, alpha)
            # A correlation interval cannot leave [-1, 1].
            lo = max(-1.0, mean - crit * se)
            hi = min(1.0, mean + crit * se)
        else:
            # A zero-variance IC is a degenerate panel (a perfect leak or a
            # constant score), not certainty. Do not report a t or a zero CI.
            t = float("nan")
            lo = hi = float("nan")
            degenerate = True
    hac_lag = max(1, int(n ** (1.0 / 3.0))) if n >= 3 else max(0, n - 1)
    se_hac = newey_west_se(xs, hac_lag) if n >= 2 else float("nan")
    if math.isfinite(se_hac) and se_hac > 0:
        t_hac = mean / se_hac
        crit = t_critical(max(1, n - 1), alpha)
        lo_hac = max(-1.0, mean - crit * se_hac)
        hi_hac = min(1.0, mean + crit * se_hac)
    else:
        t_hac = float("nan")
        lo_hac = hi_hac = float("nan")
    return {
        "dates": n,
        "decisions": sum(p.n for p in points),
        "mean": mean,
        "sd": sd,
        "se": se,
        "t": t,
        "ci_low": lo,
        "ci_high": hi,
        "t_hac": t_hac,
        "ci_hac_low": lo_hac,
        "ci_hac_high": hi_hac,
        "hac_lag": hac_lag,
        "negative_dates": sum(1 for x in xs if x < 0),
        "degenerate": degenerate,
        "per_date": [p.__dict__ for p in points],
    }


def permutation_test(
    rows: Sequence[Mapping[str, Any]],
    *,
    date_key: str = "as_of",
    score_key: str = "forecast_value",
    outcome_key: str = "outcome",
    entity_key: str = "entity",
    block: str = "date",
    min_n: int = 5,
    n_permutations: int = 2000,
    seed: int = 0,
) -> dict[str, Any]:
    """Within-date permutation null for the mean rank IC.

    Shuffling outcomes inside each date destroys any real cross-sectional
    relation while preserving the date structure and the score distribution.
    ``block="entity"`` instead permutes whole entity outcome paths, which
    preserves persistent entity effects across dates.
    """
    if block == "entity":
        return _entity_block_permutation(
            rows,
            date_key=date_key,
            score_key=score_key,
            outcome_key=outcome_key,
            entity_key=entity_key,
            min_n=min_n,
            n_permutations=n_permutations,
            seed=seed,
        )
    if block != "date":
        raise ValueError("block must be 'date' or 'entity'")
    groups: dict[str, list[tuple[float, float]]] = {}
    for row in rows:
        score, outcome = row.get(score_key), row.get(outcome_key)
        if score is None or outcome is None:
            continue
        try:
            s, o = float(score), float(outcome)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(s) and math.isfinite(o)):
            continue
        date = parse_datetime(row[date_key], date_key).date().isoformat()
        groups.setdefault(date, []).append((s, o))
    groups = {d: p for d, p in groups.items() if len(p) >= min_n}
    # Deterministic order makes the p-value independent of the input row order.
    groups = {key: sorted(groups[key]) for key in sorted(groups)}

    valid_groups: list[list[tuple[float, float]]] = []
    observed_ics: list[float] = []
    for pairs in groups.values():
        ic = spearman([p[0] for p in pairs], [p[1] for p in pairs])
        if math.isfinite(ic):
            valid_groups.append(pairs)
            observed_ics.append(ic)
    if not valid_groups:
        return {
            "observed": float("nan"),
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": "all date ICs degenerate",
            "block": "date",
        }

    observed = sum(observed_ics) / len(observed_ics)
    rng = random.Random(seed)
    null: list[float] = []
    for _ in range(n_permutations):
        ics = []
        for pairs in valid_groups:
            xs = [p[0] for p in pairs]
            ys = [p[1] for p in pairs]
            rng.shuffle(ys)
            ic = spearman(xs, ys)
            if math.isfinite(ic):
                ics.append(ic)
        if len(ics) == len(valid_groups):
            null.append(sum(ics) / len(ics))
    if not null:
        return {
            "observed": observed,
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": "no finite permutation draw",
            "block": "date",
        }
    extreme = sum(1 for value in null if abs(value) >= abs(observed))
    p_value = (1 + extreme) / (1 + len(null))
    mean_null = sum(null) / len(null)
    sd_null = math.sqrt(sum((v - mean_null) ** 2 for v in null) / max(1, len(null) - 1))
    q_low = _quantile(null, 0.025)
    q_high = _quantile(null, 0.975)
    return {
        "observed": observed,
        "p_value": p_value,
        "n_permutations": len(null),
        "null_mean": mean_null,
        "null_sd": sd_null,
        "t_null": (observed - mean_null) / sd_null if sd_null > 0 else float("nan"),
        "randomization_ci_low": max(-1.0, observed - (q_high - mean_null)),
        "randomization_ci_high": min(1.0, observed - (q_low - mean_null)),
        "usable": True,
        "block": "date",
    }


def _entity_block_permutation(
    rows: Sequence[Mapping[str, Any]],
    *,
    date_key: str,
    score_key: str,
    outcome_key: str,
    entity_key: str,
    min_n: int,
    n_permutations: int,
    seed: int,
) -> dict[str, Any]:
    by_date: dict[str, dict[str, tuple[float, float]]] = {}
    duplicates: set[tuple[str, str]] = set()
    for row in rows:
        score, outcome, entity = (
            row.get(score_key),
            row.get(outcome_key),
            row.get(entity_key),
        )
        if score is None or outcome is None or entity is None:
            continue
        try:
            s, o = float(score), float(outcome)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(s) and math.isfinite(o)):
            continue
        date = parse_datetime(row[date_key], date_key).date().isoformat()
        key = (date, str(entity))
        if str(entity) in by_date.setdefault(date, {}):
            duplicates.add(key)
        else:
            by_date[date][str(entity)] = (s, o)

    dates = [date for date in sorted(by_date) if len(by_date[date]) >= min_n]
    if duplicates:
        return {
            "observed": float("nan"),
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": f"duplicate (date, entity) rows: {len(duplicates)}",
            "n_common": 0,
            "n_dates": len(dates),
            "block": "entity",
        }
    if len(dates) < 2:
        return {
            "observed": float("nan"),
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": "fewer than two usable dates",
            "n_common": 0,
            "n_dates": len(dates),
            "block": "entity",
        }
    entity_sets = [set(by_date[date]) for date in dates]
    common = sorted(set.intersection(*entity_sets))
    if len(common) < min_n:
        return {
            "observed": float("nan"),
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": f"only {len(common)} common entities",
            "n_common": len(common),
            "n_dates": len(dates),
            "block": "entity",
        }

    scores = [
        [by_date[date][entity][0] for entity in common] for date in dates
    ]
    outcomes = {
        entity: [by_date[date][entity][1] for date in dates]
        for entity in common
    }

    observed_ics = [
        spearman(scores[i], [outcomes[entity][i] for entity in common])
        for i in range(len(dates))
    ]
    observed = sum(observed_ics) / len(observed_ics)
    if not math.isfinite(observed):
        return {
            "observed": float("nan"),
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": "observed IC is not finite",
            "n_common": len(common),
            "n_dates": len(dates),
            "block": "entity",
        }

    rng = random.Random(seed)
    null: list[float] = []
    for _ in range(n_permutations):
        order = list(common)
        rng.shuffle(order)
        ics = []
        for i in range(len(dates)):
            ys = [outcomes[entity][i] for entity in order]
            ic = spearman(scores[i], ys)
            if math.isfinite(ic):
                ics.append(ic)
        if len(ics) == len(dates):
            null.append(sum(ics) / len(ics))
    if not null:
        return {
            "observed": observed,
            "p_value": float("nan"),
            "n_permutations": 0,
            "usable": False,
            "reason": "no finite permutation draw",
            "n_common": len(common),
            "n_dates": len(dates),
            "block": "entity",
        }
    extreme = sum(1 for value in null if abs(value) >= abs(observed))
    mean_null = sum(null) / len(null)
    sd_null = math.sqrt(
        sum((value - mean_null) ** 2 for value in null) / max(1, len(null) - 1)
    )
    q_low = _quantile(null, 0.025)
    q_high = _quantile(null, 0.975)
    distinct_bound = (
        math.factorial(len(common)) if len(common) <= 12 else None
    )
    small_panel_warning = (
        f"{len(common)} common entities allow at most {distinct_bound} distinct "
        "outcome paths; entity-block p resolution is bounded by that count."
        if distinct_bound is not None and len(common) <= 7
        else None
    )
    return {
        "observed": observed,
        "p_value": (1 + extreme) / (1 + len(null)),
        "n_permutations": len(null),
        "null_mean": mean_null,
        "null_sd": sd_null,
        "t_null": (observed - mean_null) / sd_null if sd_null > 0 else float("nan"),
        "randomization_ci_low": max(-1.0, observed - (q_high - mean_null)),
        "randomization_ci_high": min(1.0, observed - (q_low - mean_null)),
        "usable": True,
        "n_common": len(common),
        "n_dates": len(dates),
        "distinct_permutation_bound": distinct_bound,
        "small_panel_warning": small_panel_warning,
        "block": "entity",
    }


def _validate_probabilities(
    probabilities: Sequence[float], outcomes: Sequence[int]
) -> None:
    if len(probabilities) != len(outcomes):
        raise ValueError("probabilities and outcomes must have the same length")
    for p in probabilities:
        if not (0.0 <= float(p) <= 1.0):
            raise ValueError(f"probability outside [0, 1]: {p!r}")
    for y in outcomes:
        if y not in (0, 1):
            raise ValueError(f"outcome must be 0 or 1: {y!r}")


def brier(probabilities: Sequence[float], outcomes: Sequence[int]) -> float:
    _validate_probabilities(probabilities, outcomes)
    if not probabilities:
        return float("nan")
    return sum((p - y) ** 2 for p, y in zip(probabilities, outcomes)) / len(probabilities)


def log_loss(probabilities: Sequence[float], outcomes: Sequence[int], eps: float = 1e-12) -> float:
    _validate_probabilities(probabilities, outcomes)
    if not probabilities:
        return float("nan")
    total = 0.0
    for p, y in zip(probabilities, outcomes):
        p = min(max(float(p), eps), 1.0 - eps)
        total -= y * math.log(p) + (1 - y) * math.log(1.0 - p)
    return total / len(probabilities)


def calibration_table(
    probabilities: Sequence[float], outcomes: Sequence[int], bins: int = 10
) -> list[dict[str, float]]:
    _validate_probabilities(probabilities, outcomes)
    if bins < 1:
        raise ValueError("bins must be positive")
    table: list[dict[str, float]] = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        members = [
            (p, y)
            for p, y in zip(probabilities, outcomes)
            if (lo <= p < hi) or (b == bins - 1 and p == 1.0)
        ]
        if members:
            table.append(
                {
                    "bin_low": lo,
                    "bin_high": hi,
                    "n": float(len(members)),
                    "mean_probability": sum(p for p, _ in members) / len(members),
                    "observed_rate": sum(y for _, y in members) / len(members),
                }
            )
        else:
            table.append(
                {
                    "bin_low": lo,
                    "bin_high": hi,
                    "n": 0.0,
                    "mean_probability": float("nan"),
                    "observed_rate": float("nan"),
                }
            )
    return table


def power_simulation(
    n_dates: int,
    sd_between_dates: float,
    effect: float,
    *,
    draws: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> float:
    """Share of simulated runs whose mean IC is significant at ``alpha``."""
    if n_dates < 2 or sd_between_dates <= 0:
        return float("nan")
    rng = random.Random(seed)
    crit = t_critical(n_dates - 1, alpha)
    rejections = 0
    for _ in range(draws):
        ics = [rng.gauss(effect, sd_between_dates) for _ in range(n_dates)]
        mean = sum(ics) / n_dates
        sd = math.sqrt(sum((x - mean) ** 2 for x in ics) / (n_dates - 1))
        se = sd / math.sqrt(n_dates)
        t = mean / se if se > 0 else 0.0
        rejections += abs(t) >= crit
    return rejections / draws


def mdes(
    n_dates: int,
    sd_between_dates: float,
    *,
    power: float = 0.8,
    alpha: float = 0.05,
) -> float:
    """Approximate minimum detectable effect for a mean IC.

    Uses the normal approximation ``(t_crit + z_power) * sd / sqrt(n)``. It is
    deliberately labelled approximate; :func:`power_simulation` is the check.
    """
    if n_dates < 3 or sd_between_dates <= 0:
        # With two dates the observed sd is not a usable estimate; an MDES
        # from it can be an order of magnitude too small.
        return float("nan")
    z = _ND.inv_cdf(power)
    return (t_critical(n_dates - 1, alpha) + z) * sd_between_dates / math.sqrt(n_dates)


def power_table(
    n_dates: int,
    sd_between_dates: float,
    effects: Sequence[float] = (0.0, 0.1, 0.2, 0.3, 0.35, 0.4),
    *,
    draws: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> list[dict[str, float]]:
    return [
        {
            "effect": effect,
            "power": power_simulation(
                n_dates,
                sd_between_dates,
                effect,
                draws=draws,
                alpha=alpha,
                seed=seed + index * 1009,
            ),
        }
        for index, effect in enumerate(effects)
    ]


def _finite_number(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _power_block(
    summary: Mapping[str, Any],
    *,
    design_sd: float | None,
    power_draws: int,
    seed: int,
) -> dict[str, Any]:
    """MDES and power table shared by stored-run and external-panel scoring."""
    n_dates = summary["dates"]
    sd = summary["sd"]
    if design_sd is not None and design_sd <= 0:
        raise ValueError("design_sd must be positive")
    sd_used = design_sd if design_sd is not None else sd
    mdes_note = None
    if n_dates < 3:
        mdes_note = "at least three dates are required"
        sd_used = float("nan")
    elif not math.isfinite(sd_used) or sd_used <= 0:
        mdes_note = "between-date sd is not estimable"
        sd_used = float("nan")
    elif design_sd is None and sd_used < 0.05:
        mdes_note = (
            "observed between-date sd is implausibly small; pass design_sd "
            "for a defensible MDES"
        )
        sd_used = float("nan")
    table = (
        power_table(n_dates, sd_used, draws=power_draws, seed=seed)
        if math.isfinite(sd_used) and sd_used > 0
        else []
    )
    return {
        "n_dates": n_dates,
        "sd_between_dates": sd,
        "sd_used": sd_used,
        "design_sd": design_sd,
        "mdes_note": mdes_note,
        "mdes_80": (
            mdes(n_dates, sd_used)
            if n_dates >= 3 and math.isfinite(sd_used) and sd_used > 0
            else float("nan")
        ),
        "table": table,
    }


def evaluate_panel(
    rows: Sequence[Mapping[str, Any]],
    *,
    date_key: str = "as_of",
    score_key: str = "forecast_value",
    outcome_key: str = "outcome",
    entity_key: str = "entity",
    min_n: int = 5,
    n_permutations: int = 2000,
    seed: int = 0,
    power_draws: int = 500,
    cutoff: datetime | str | None = None,
    design_sd: float | None = None,
    leakage: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Score an externally produced forecast panel without a stored run.

    Use this for a released decision panel or benchmark replication whose
    rows were not executed through :class:`divmeter.runner.Runner`: for
    example a paper's decision audit CSV with ``date``, ``ticker``, ``score``
    and ``outcome`` columns. The estimation is identical to
    :func:`evaluate_run` (per-date rank IC, within-date and entity-block
    permutation nulls, deterministic power table, entity-block verdict with
    iid fallback).

    This is a statistical audit only. No prompts, contexts, snapshots, or
    stored responses are verified, so ``verification_passed`` is ``None``;
    timestamps in the rows are assertions, exactly as CSV ingest is. For the
    full provenance path, run the model through ``Runner`` and use
    :func:`evaluate_run`.
    """
    points = rank_ic_by_date(
        rows,
        date_key=date_key,
        score_key=score_key,
        outcome_key=outcome_key,
        min_n=min_n,
    )
    summary = summarize_ic(points)
    perm = permutation_test(
        rows,
        date_key=date_key,
        score_key=score_key,
        outcome_key=outcome_key,
        entity_key=entity_key,
        block="date",
        min_n=min_n,
        n_permutations=n_permutations,
        seed=seed,
    )
    perm_entity = permutation_test(
        rows,
        date_key=date_key,
        score_key=score_key,
        outcome_key=outcome_key,
        entity_key=entity_key,
        block="entity",
        min_n=min_n,
        n_permutations=n_permutations,
        seed=seed,
    )
    power = _power_block(
        summary,
        design_sd=design_sd,
        power_draws=power_draws,
        seed=seed,
    )
    leakage_report = dict(leakage or {})
    entity_block_usable = bool(perm_entity.get("usable"))
    verdict_perm = perm_entity if entity_block_usable else perm
    verdict = _verdict(summary, verdict_perm, leakage_report)
    pretraining: dict[str, Any] | None = None
    if cutoff is not None:
        from .leakage import cutoff_contrast

        pretraining = cutoff_contrast(
            rows,
            parse_datetime(cutoff, "cutoff"),
            date_key=date_key,
            score_key=score_key,
            outcome_key=outcome_key,
            min_n=min_n,
        )
    return {
        "panel": True,
        "rows": len(rows),
        "ic_rows": summary["decisions"],
        "finite_rows": sum(
            1
            for row in rows
            if _finite_number(row.get(score_key))
            and _finite_number(row.get(outcome_key))
        ),
        "ic": summary,
        "permutation": perm,
        "permutation_entity": perm_entity,
        "entity_block_usable": entity_block_usable,
        "entity_block_reason": perm_entity.get("reason"),
        "power": power,
        "leakage": leakage_report,
        "pretraining": pretraining,
        "verification_passed": None,
        "verdict": verdict,
        "keys": {
            "date": date_key,
            "score": score_key,
            "outcome": outcome_key,
            "entity": entity_key,
        },
    }


def evaluate_run(
    store: Any,
    run_id: str,
    *,
    n_permutations: int = 2000,
    seed: int = 0,
    power_draws: int = 500,
    cutoff: datetime | str | None = None,
    design_sd: float | None = None,
) -> dict[str, Any]:
    """Summarize one run: IC, permutation null, power, and leakage findings."""
    run = store.get_run(run_id)
    rows = store.joined(run_id)
    points = rank_ic_by_date(rows)
    summary = summarize_ic(points)
    perm = permutation_test(
        rows, block="date", n_permutations=n_permutations, seed=seed
    )
    perm_entity = permutation_test(
        rows, block="entity", n_permutations=n_permutations, seed=seed
    )
    power = _power_block(
        summary,
        design_sd=design_sd,
        power_draws=power_draws,
        seed=seed,
    )
    outcome_timing: list[str] = []
    horizon_overlaps: list[str] = []
    for row in rows:
        resolved = row.get("resolved_at")
        horizon = row.get("horizon_end")
        if resolved and row.get("outcome") is not None:
            try:
                resolved_at = parse_datetime(resolved, "resolved_at")
                if resolved_at < parse_datetime(row["as_of"], "as_of"):
                    outcome_timing.append(str(row["decision_id"]))
                elif horizon and resolved_at < parse_datetime(horizon, "horizon_end"):
                    outcome_timing.append(str(row["decision_id"]))
            except Exception:
                pass
        if not horizon:
            continue
        try:
            if parse_datetime(horizon, "horizon_end") <= parse_datetime(
                row["as_of"], "as_of"
            ):
                horizon_overlaps.append(str(row["decision_id"]))
        except Exception:
            continue
    leakage = run.manifest.get("leakage", {}) if run.manifest else {}
    unparsed = int(
        (((run.manifest or {}).get("counts") or {}).get("unparsed", 0) or 0)
    )
    entity_block_usable = bool(perm_entity.get("usable"))
    verdict_perm = perm_entity if entity_block_usable else perm
    verdict = _verdict(summary, verdict_perm, leakage)
    if outcome_timing:
        verdict = "outcome-timing caveat: " + verdict
    elif horizon_overlaps:
        verdict = "outcome-window caveat: " + verdict
    if unparsed:
        verdict = "unparsed-output caveat: " + verdict
    verification_passed = False
    try:
        from .audit import verify_run

        verification_passed = bool(verify_run(store, run_id).get("passed"))
    except Exception:
        verification_passed = False
    if not verification_passed:
        verdict = "unverified run: " + verdict
    pretraining: dict[str, Any] | None = None
    if cutoff is not None:
        from .leakage import cutoff_contrast

        pretraining = cutoff_contrast(rows, parse_datetime(cutoff, "cutoff"))
    return {
        "run_id": run_id,
        "status": run.status,
        "rows": len(rows),
        "ic_rows": summary["decisions"],
        # Rows that actually enter an IC; finite-but-dropped rows are reported
        # separately rather than inflating "resolved".
        "resolved_rows": summary["decisions"],
        "finite_rows": sum(
            1
            for r in rows
            if _finite_number(r.get("forecast_value"))
            and _finite_number(r.get("outcome"))
        ),
        "ic": summary,
        "permutation": perm,
        "permutation_entity": perm_entity,
        "entity_block_usable": entity_block_usable,
        "entity_block_reason": perm_entity.get("reason"),
        "power": power,
        "leakage": leakage,
        "pretraining": pretraining,
        "horizon_overlaps": horizon_overlaps,
        "outcome_timing": outcome_timing,
        "unparsed_forecasts": unparsed,
        "verification_passed": verification_passed,
        "verdict": verdict,
    }


def _verdict(summary: Mapping[str, Any], perm: Mapping[str, Any], leakage: Mapping[str, Any]) -> str:
    base = _base_verdict(summary, perm, leakage)
    if (leakage.get("codes") or {}).get("pre_cutoff_decision"):
        return "pre-cutoff caveat: " + base
    return base


def _base_verdict(
    summary: Mapping[str, Any], perm: Mapping[str, Any], leakage: Mapping[str, Any]
) -> str:
    if leakage.get("errors", 0) > 0:
        return "invalid: temporal leakage detected"
    if not math.isfinite(summary.get("mean", float("nan"))):
        return "insufficient data"
    if summary["dates"] < 2:
        return "insufficient dates"
    if summary.get("degenerate"):
        return "degenerate: zero between-date variance; not evidence"

    # Primary gate: the entity-block randomization test when it is usable.
    if perm.get("block") == "entity" and perm.get("usable"):
        p_value = perm.get("p_value", float("nan"))
        ci_low = perm.get("randomization_ci_low", float("nan"))
        ci_high = perm.get("randomization_ci_high", float("nan"))
        if math.isfinite(ci_low) and math.isfinite(ci_high):
            excludes = ci_low > 0 or ci_high < 0
            n_perm = perm.get("n_permutations", 0) or 0
            threshold = max(0.05, 1.0 / (n_perm + 1.0)) if n_perm else 0.05
            if excludes and math.isfinite(p_value) and p_value <= threshold:
                return "detected: entity-block randomization test rejects zero"
            if excludes:
                return (
                    "borderline: randomization CI excludes zero but p exceeds "
                    f"the {threshold:.3f} permutation-budget threshold"
                )
            return "null: no stable directional signal at this sample size"

    # Fallback: iid t and iid CI. HAC is reported but not used as a gate at
    # small n, where it is anti-conservative.
    critical = t_critical(max(1, summary["dates"] - 1))
    t_stat = summary.get("t", float("nan"))
    ci_low = summary.get("ci_low", float("nan"))
    ci_high = summary.get("ci_high", float("nan"))
    excludes = (
        (math.isfinite(ci_low) and ci_low > 0)
        or (math.isfinite(ci_high) and ci_high < 0)
    )
    if math.isfinite(t_stat) and abs(t_stat) >= critical and excludes:
        return "detected: iid t and CI exclude zero at this N"
    if excludes:
        return "borderline: iid CI excludes zero but the t gate does not"
    return "null: no stable directional signal at this sample size"


def format_report(report: Mapping[str, Any]) -> str:
    ic = report["ic"]
    perm = report["permutation"]
    power = report["power"]
    t_text = f"{ic['t']:+.2f}" if math.isfinite(ic["t"]) else "degenerate"
    mdes_value = power.get("mdes_80", float("nan"))
    mdes_text = (
        f"{mdes_value:.3f}"
        if isinstance(mdes_value, (int, float)) and math.isfinite(mdes_value)
        else "not estimable"
    )
    if power.get("mdes_note"):
        mdes_text += f" ({power['mdes_note']})"
    entity = report.get("permutation_entity", {})
    if entity.get("usable"):
        entity_lines = [
            f"- Permutation p (entity-block): {entity['p_value']:.4f} "
            f"({entity['n_permutations']} draws)",
            f"- Entity-block randomization CI: "
            f"[{entity['randomization_ci_low']:+.3f}, "
            f"{entity['randomization_ci_high']:+.3f}]",
        ]
    else:
        entity_lines = [
            f"- Entity-block null: not available "
            f"({entity.get('reason') or 'insufficient panel'})"
        ]
    lines = [
        f"## Run `{report['run_id']}`",
        "",
        f"- Status: **{report['status']}**",
        f"- Verdict: **{report['verdict']}**",
        f"- Rows: {report['rows']} ({report.get('finite_rows', 0)} finite, "
        f"{report.get('ic_rows', 0)} in IC)",
        *(
            [f"- Unparsed forecasts: {report['unparsed_forecasts']} (excluded from IC)"]
            if report.get("unparsed_forecasts")
            else []
        ),
        f"- Dates: {ic['dates']}",
        f"- Mean rank IC: {ic['mean']:+.3f} "
        f"(iid t {t_text}; 95% CI [{ic['ci_low']:+.3f}, {ic['ci_high']:+.3f}])",
        f"- HAC t: {ic.get('t_hac', float('nan')):+.2f} "
        f"(95% CI [{ic.get('ci_hac_low', float('nan')):+.3f}, "
        f"{ic.get('ci_hac_high', float('nan')):+.3f}]; "
        f"lag {ic.get('hac_lag', 0)})",
        f"- Between-date sd: {ic['sd']:.3f}",
        f"- Permutation p (within-date): {perm['p_value']:.4f} "
        f"({perm['n_permutations']} draws)",
        *entity_lines,
        f"- MDES at 80% power: {mdes_text}",
        "",
    ]
    if power["table"]:
        lines += ["| Injected IC | Power |", "|---:|---:|"]
        for row in power["table"]:
            lines.append(f"| {row['effect']:.2f} | {row['power']:.1%} |")
        lines += [
            "",
            "Power uses the observed between-date sd and is illustrative; it is "
            "not a guarantee for a future design.",
            "",
        ]
    leakage = report.get("leakage") or {}
    if leakage:
        lines += [
            "### Leakage audit",
            "",
            f"- Errors: {leakage.get('errors', 0)}",
            f"- Warnings: {leakage.get('warnings', 0)}",
            f"- Passed: {leakage.get('passed', False)}",
            "",
        ]
    timing = report.get("outcome_timing") or []
    if timing:
        lines += [
            "### Outcome timing",
            "",
            f"- {len(timing)} outcome(s) were stamped before the decision.",
            "",
        ]
    overlaps = report.get("horizon_overlaps") or []
    if overlaps:
        lines += [
            "### Outcome-window overlap",
            "",
            f"- {len(overlaps)} decision(s) have `horizon_end <= as_of`.",
            "",
        ]
    pretraining = report.get("pretraining")
    if pretraining:
        lines += [
            "### Pretraining cutoff contrast",
            "",
            f"- Pre-cutoff mean IC: {pretraining['pre']['mean']:+.3f} "
            f"({pretraining['pre']['dates']} dates)",
            f"- Post-cutoff mean IC: {pretraining['post']['mean']:+.3f} "
            f"({pretraining['post']['dates']} dates)",
            f"- Difference: {pretraining['difference']:+.3f}",
            f"- Suspect: **{pretraining['suspect']}**",
            f"- {pretraining['note']}",
            "",
        ]
    return "\n".join(lines)
