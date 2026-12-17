"""Seeded leakage-inflation calibration using Divmeter 0.2.0.

The committed results were generated with the working-name predecessor
Chronofence 0.1.2; the code path is unchanged.

This script is a research probe, not a package feature. It uses only the
public Divmeter API (Store, SourceRecord, Runner, CallableModel,
evaluate_run) and standard-library Python. It does not call any external
service or use any API key.

The experiment is synthetic by construction. It asks how much a leaked
future-dependent record can inflate a rank IC, and which leak variants are
visible to Divmeter's audit and verifier.

Run from the repository root:

    python research/leakage-inflation/run_study.py --mode smoke
    python research/leakage-inflation/run_study.py --mode pilot
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from divmeter import SourceRecord, Store
from divmeter.evaluate import evaluate_run
from divmeter.models import CallableModel
from divmeter.runner import Runner

HERE = Path(__file__).resolve().parent
QUESTION = "Rank this entity by its forward outcome. Higher is better."
START = datetime(2020, 1, 31, 21, 0, tzinfo=timezone.utc)
STEP_DAYS = 30
HORIZON_DAYS = 30


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Panel:
    seed: int
    n_dates: int
    n_entities: int
    beta: float
    rho: float
    dates: tuple[datetime, ...]
    entities: tuple[str, ...]
    x: tuple[tuple[float, ...], ...]
    y: tuple[tuple[float, ...], ...]
    leak: tuple[tuple[float, ...], ...]


def spearman_from_pearson(r: float) -> float:
    """Expected Spearman correlation for bivariate normal data."""

    r = max(-1.0, min(1.0, float(r)))
    return (6.0 / math.pi) * math.asin(r / 2.0)


def make_panel(
    seed: int,
    n_dates: int,
    n_entities: int,
    beta: float,
    rho: float,
) -> Panel:
    rng = random.Random(seed)
    dates = tuple(START + timedelta(days=STEP_DAYS * t) for t in range(n_dates))
    entities = tuple(f"E{i:03d}" for i in range(n_entities))
    xs: list[tuple[float, ...]] = []
    ys: list[tuple[float, ...]] = []
    leaks: list[tuple[float, ...]] = []
    beta = float(beta)
    rho = float(rho)
    residual_sd = math.sqrt(max(0.0, 1.0 - beta * beta))
    leak_sd = math.sqrt(max(0.0, 1.0 - rho * rho))
    for _ in dates:
        row_x: list[float] = []
        row_y: list[float] = []
        row_l: list[float] = []
        for _ in entities:
            x = rng.gauss(0.0, 1.0)
            eps = rng.gauss(0.0, 1.0)
            y = beta * x + residual_sd * eps
            u = rng.gauss(0.0, 1.0)
            leak = rho * y + leak_sd * u
            row_x.append(x)
            row_y.append(y)
            row_l.append(leak)
        xs.append(tuple(row_x))
        ys.append(tuple(row_y))
        leaks.append(tuple(row_l))
    return Panel(
        seed=seed,
        n_dates=n_dates,
        n_entities=n_entities,
        beta=beta,
        rho=rho,
        dates=dates,
        entities=entities,
        x=tuple(xs),
        y=tuple(ys),
        leak=tuple(leaks),
    )


_AS_OF = re.compile(r"^AS-OF:\s*(.+)$", re.M)
_ENTITY = re.compile(r"^ENTITY:\s*(.+)$", re.M)
_PAYLOAD = re.compile(r"payload=(\{.*\})")


def _visible_signals(prompt: str) -> tuple[float | None, float | None]:
    """Return (public_signal, leak_signal) visible in the prompt for its decision."""

    as_of_match = _AS_OF.search(prompt)
    entity_match = _ENTITY.search(prompt)
    as_of = as_of_match.group(1).strip() if as_of_match else ""
    entity = entity_match.group(1).strip() if entity_match else ""
    leak: float | None = None
    public: float | None = None
    for line in prompt.splitlines():
        match = _PAYLOAD.search(line)
        if not match:
            continue
        payload = json.loads(match.group(1))
        if str(payload.get("entity")) != entity:
            continue
        if payload.get("as_of") != as_of:
            continue
        if "leak_signal" in payload:
            leak = float(payload["leak_signal"])
        if "signal" in payload:
            public = float(payload["signal"])
    return public, leak


def synthetic_model(prompt: str, system: str | None = None, **params: Any) -> str:
    """A deterministic agent that uses a leak signal if the prompt exposes one.

    The prompt is the only input. The agent does not inspect the store or any
    hidden state. If no leak signal is visible for the decision, it falls back
    to the public signal.
    """

    public, leak = _visible_signals(prompt)
    value = leak if leak is not None else (public if public is not None else 0.0)
    return json.dumps({"score": value, "rationale": "synthetic deterministic signal"})


def make_blended_model(leak_weight: float) -> CallableModel:
    """Blend the public signal and a visible leak signal with weight ``w``.

    If no leak record is visible, the agent falls back to the public signal
    alone (the honest-arm behavior). With a visible leak, score =
    ``(1 - w) * public + w * leak``.
    """

    if not 0.0 <= leak_weight <= 1.0:
        raise ValueError("leak_weight must be in [0, 1]")

    def blended_model(prompt: str, system: str | None = None, **params: Any) -> str:
        public, leak = _visible_signals(prompt)
        if leak is None:
            value = public if public is not None else 0.0
        elif public is None:
            value = leak
        else:
            value = (1.0 - leak_weight) * public + leak_weight * leak
        return json.dumps(
            {"score": value, "rationale": f"synthetic blended signal w={leak_weight:g}"}
        )

    return CallableModel(
        blended_model,
        id=f"synthetic-blended-{leak_weight:g}",
        version="1",
    )


def expected_blended_ic(beta: float, rho: float, leak_weight: float) -> float:
    """Expected Spearman IC of ``(1-w)*x + w*l`` against ``y``.

    ``x`` and ``l`` are unit-variance jointly normal with correlation
    ``beta*rho``. ``y`` is unit variance. Returns the bivariate-normal
    Spearman transform of the implied Pearson correlation.
    """

    w = float(leak_weight)
    covariance_xy = (1.0 - w) * beta + w * rho
    variance_score = (
        (1.0 - w) ** 2 + w**2 + 2.0 * w * (1.0 - w) * beta * rho
    )
    if variance_score <= 0:
        return 0.0
    pearson = covariance_xy / math.sqrt(variance_score)
    return spearman_from_pearson(pearson)


def parse_score(text: str) -> dict[str, float]:
    return {"value": float(json.loads(text)["score"])}


def _assert_arm(mechanism: str, arm: str) -> None:
    valid = {
        "future_record": {"honest", "leaky"},
        "fiscal_join": {"honest", "leaky"},
        "event_news": {"honest", "leaky"},
        "restatement": {"honest", "leaky_asserted", "leaky_fence_off"},
        "same_instant": {"honest", "leaky"},
    }
    if mechanism not in valid or arm not in valid[mechanism]:
        raise ValueError(f"unknown mechanism/arm: {mechanism}/{arm}")


def _leaked_at(seed: int, t: int, i: int, coverage: float) -> bool:
    """Deterministic, nested leak assignment independent of outcome values."""

    if coverage >= 1.0:
        return True
    if coverage <= 0.0:
        return False
    return random.Random(f"{seed}:{t}:{i}:coverage").random() < coverage


def _leak_mask(
    panel: Panel,
    coverage: float,
    selection: str,
) -> tuple[tuple[bool, ...], ...]:
    """Select which entity-dates carry the leak record.

    * ``independent``: deterministic nested random subset independent of x, y,
      and the leak values.
    * ``top_y``: within each date, the ``round(coverage * n_entities)``
      entity-dates with the highest outcome ``y`` (ties by entity index). This
      is nested across coverage levels and deliberately outcome-correlated: a
      "future winners leak" selection pattern, not a general selection model.
    """

    if selection not in {"independent", "top_y"}:
        raise ValueError(f"unknown leak selection: {selection}")
    if not 0.0 <= coverage <= 1.0:
        raise ValueError("coverage must be in [0, 1]")
    mask: list[tuple[bool, ...]] = []
    n_entities = panel.n_entities
    k = int(round(coverage * n_entities))
    for t in range(panel.n_dates):
        if selection == "independent":
            row = tuple(
                _leaked_at(panel.seed, t, i, coverage)
                for i in range(n_entities)
            )
        else:
            order = sorted(
                range(n_entities), key=lambda j: (-panel.y[t][j], j)
            )
            top = set(order[:k])
            row = tuple(i in top for i in range(n_entities))
        mask.append(row)
    return tuple(mask)


def build_store(
    panel: Panel,
    mechanism: str,
    arm: str,
    *,
    coverage: float = 1.0,
    selection: str = "independent",
) -> Store:
    """Build one synthetic store for a mechanism and arm.

    The leak record carries a noisy future-dependent value. Only its metadata
    and the runner's strict flag vary across arms:

    * future_record: honest metadata; honest uses strict=True, leaky uses
      strict=False.
    * fiscal_join: the filing's event date is 10 days before the decision and
      its true publication is 3 days after; the leaky arm asserts the event
      date as published_at.
    * event_news: the news event date is the decision date and its true
      publication is 12 hours later; the leaky arm asserts the event date as
      published_at.
    * restatement: v1 is public before the decision; v2 carries the leak.
      Honest leaves v2 published after the decision; leaky_asserted stamps v2
      before the decision; leaky_fence_off keeps the true date and uses
      strict=False.
    * same_instant: both arms store only same-time records; the leaky arm adds
      a same-instant outcome proxy. The runner uses horizon_days=0 for this
      mechanism.

    ``coverage`` is the fraction of entity-dates with a leak record. Assignment
    is deterministic and nested across coverage levels; ``selection`` chooses
    independent or outcome-correlated (``top_y``) assignment.
    """

    _assert_arm(mechanism, arm)
    if not 0.0 <= coverage <= 1.0:
        raise ValueError("coverage must be in [0, 1]")
    leak_mask = _leak_mask(panel, coverage, selection)
    store = Store(":memory:")
    records: list[SourceRecord] = []
    for t, date in enumerate(panel.dates):
        for i, entity in enumerate(panel.entities):
            x = panel.x[t][i]
            leak = panel.leak[t][i]
            as_of_tag = iso(date)
            include_leak = leak_mask[t][i]
            if mechanism == "same_instant":
                records.append(
                    SourceRecord(
                        logical_id=f"public-{t:03d}-{entity}",
                        source="synthetic-public",
                        kind="signal",
                        event_time=date,
                        published_at=date,
                        text="Public signal available at the decision time.",
                        payload={"entity": entity, "as_of": as_of_tag, "signal": x},
                    )
                )
                if arm == "leaky" and include_leak:
                    records.append(
                        SourceRecord(
                            logical_id=f"nowcast-{t:03d}-{entity}",
                            source="synthetic-nowcast",
                            kind="nowcast",
                            event_time=date,
                            published_at=date,
                            text="Same-instant outcome proxy.",
                            payload={
                                "entity": entity,
                                "as_of": as_of_tag,
                                "leak_signal": leak,
                            },
                        )
                    )
                continue
            if mechanism == "restatement":
                logical_id = f"fundamental-{t:03d}-{entity}"
                records.append(
                    SourceRecord(
                        logical_id=logical_id,
                        source="synthetic-fundamentals",
                        kind="10-Q",
                        event_time=date - timedelta(days=10),
                        published_at=date - timedelta(days=10),
                        version=1,
                        text="Original filing value.",
                        payload={
                            "entity": entity,
                            "as_of": as_of_tag,
                            "signal": x,
                        },
                    )
                )
                if arm == "honest":
                    v2_published = date + timedelta(days=5)
                elif arm == "leaky_asserted":
                    v2_published = date - timedelta(days=5)
                elif arm == "leaky_fence_off":
                    v2_published = date + timedelta(days=5)
                else:  # pragma: no cover - guarded by _assert_arm
                    raise AssertionError(arm)
                if include_leak:
                    records.append(
                        SourceRecord(
                            logical_id=logical_id,
                            source="synthetic-fundamentals",
                            kind="10-Q",
                            event_time=date - timedelta(days=10),
                            published_at=v2_published,
                            version=2,
                            text="Restated filing value.",
                            payload={
                                "entity": entity,
                                "as_of": as_of_tag,
                                "leak_signal": leak,
                            },
                        )
                    )
                continue

            records.append(
                SourceRecord(
                    logical_id=f"public-{t:03d}-{entity}",
                    source="synthetic-public",
                    kind="signal",
                    event_time=date,
                    published_at=date,
                    text="Public signal available at the decision time.",
                    payload={"entity": entity, "as_of": as_of_tag, "signal": x},
                )
            )
            if mechanism == "future_record":
                event_time = date
                true_published = date + timedelta(days=2)
                source, kind = "synthetic-future", "outcome-leak"
                logical_id = f"future-{t:03d}-{entity}"
            elif mechanism == "fiscal_join":
                event_time = date - timedelta(days=10)
                true_published = date + timedelta(days=3)
                source, kind = "sec-edgar", "10-Q"
                logical_id = f"filing-{t:03d}-{entity}"
            elif mechanism == "event_news":
                event_time = date
                true_published = date + timedelta(hours=12)
                source, kind = "gdelt", "news"
                logical_id = f"news-{t:03d}-{entity}"
            else:  # pragma: no cover - guarded by _assert_arm
                raise AssertionError(mechanism)

            if mechanism == "future_record":
                published_at = true_published
            elif arm == "honest":
                published_at = true_published
            elif arm == "leaky":
                # The pipeline asserts the event date as the publication date.
                published_at = event_time
            else:  # pragma: no cover - guarded by _assert_arm
                raise AssertionError(arm)
            if include_leak:
                records.append(
                    SourceRecord(
                        logical_id=logical_id,
                        source=source,
                        kind=kind,
                        event_time=event_time,
                        published_at=published_at,
                        text="Future-dependent record.",
                        payload={
                            "entity": entity,
                            "as_of": as_of_tag,
                            "leak_signal": leak,
                        },
                    )
                )
    store.add_sources(records)
    return store


def _jsonable(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def verdict_category(verdict: str) -> str:
    if verdict.startswith("invalid"):
        return "invalid"
    if verdict.startswith("detected"):
        return "detected"
    if verdict.startswith("borderline"):
        return "borderline"
    if verdict.startswith("null"):
        return "null"
    if verdict.startswith("degenerate"):
        return "degenerate"
    if verdict.startswith("insufficient"):
        return "insufficient"
    return verdict.split(":", 1)[0].strip() or "other"


def run_arm(
    panel: Panel,
    mechanism: str,
    arm: str,
    *,
    coverage: float = 1.0,
    selection: str = "independent",
    agent: str = "leak_if_present",
    leak_weight: float = 0.0,
    n_permutations: int = 199,
    power_draws: int = 50,
) -> dict[str, Any]:
    _assert_arm(mechanism, arm)
    if agent not in {"leak_if_present", "blended"}:
        raise ValueError(f"unknown agent: {agent}")
    strict = not (
        (mechanism == "future_record" and arm == "leaky")
        or (mechanism == "restatement" and arm == "leaky_fence_off")
    )
    horizon_days = 0 if mechanism == "same_instant" else HORIZON_DAYS
    store = build_store(
        panel,
        mechanism,
        arm,
        coverage=coverage,
        selection=selection,
    )
    mask = _leak_mask(panel, coverage, selection)
    realized_coverage = (
        sum(sum(1 for flag in row if flag) for row in mask)
        / (panel.n_dates * panel.n_entities)
        if arm != "honest"
        else 0.0
    )
    if agent == "blended":
        model: CallableModel = make_blended_model(leak_weight)
    else:
        model = CallableModel(synthetic_model, id="synthetic-agent", version="1")
    run_id = (
        f"{mechanism}-{arm}-cov{coverage:g}-sel{selection}-"
        f"agent{agent}-w{leak_weight:g}-seed{panel.seed}"
    )
    runner = Runner(
        store,
        model,
        question=QUESTION,
        parser=parse_score,
        strict=strict,
        cache=False,
        horizon_days=horizon_days,
    )
    started = time.perf_counter()
    result = runner.run(panel.dates, panel.entities, run_id=run_id)
    decisions = store.decisions_for_run(run_id)
    date_index = {date: t for t, date in enumerate(panel.dates)}
    entity_index = {entity: i for i, entity in enumerate(panel.entities)}
    for decision in decisions:
        t = date_index[decision.as_of]
        i = entity_index[decision.entity]
        resolved_at = panel.dates[t] + timedelta(days=horizon_days)
        store.set_outcome(decision.decision_id, panel.y[t][i], resolved_at)
    report = evaluate_run(
        store,
        run_id,
        n_permutations=n_permutations,
        power_draws=power_draws,
        seed=0,
    )
    run = store.get_run(run_id)
    manifest = run.manifest or {}
    leakage = manifest.get("leakage", {}) or {}
    ic = report["ic"]
    perm = report["permutation"]
    perm_entity = report["permutation_entity"]
    power = report["power"]
    row = {
        "mechanism": mechanism,
        "arm": arm,
        "strict": strict,
        "leaky": arm != "honest",
        "seed": panel.seed,
        "n_dates": panel.n_dates,
        "n_entities": panel.n_entities,
        "beta": panel.beta,
        "rho": panel.rho,
        "leak_strength": panel.rho,
        "leak_coverage": coverage,
        "leak_coverage_realized": realized_coverage,
        "selection": selection,
        "agent": agent,
        "leak_weight": leak_weight if agent == "blended" else None,
        "horizon_days": horizon_days,
        "expected_ic_honest": spearman_from_pearson(panel.beta),
        "expected_ic_leak": spearman_from_pearson(panel.rho),
        "expected_ic_model": (
            spearman_from_pearson(panel.beta)
            if arm == "honest"
            else expected_blended_ic(panel.beta, panel.rho, leak_weight)
            if agent == "blended"
            else spearman_from_pearson(panel.rho)
        ),
        "run_id": run_id,
        "decisions": result.decisions,
        "outcomes": len(decisions),
        "ic_mean": ic.get("mean"),
        "ic_sd": ic.get("sd"),
        "ic_t": ic.get("t"),
        "ic_ci_low": ic.get("ci_low"),
        "ic_ci_high": ic.get("ci_high"),
        "ic_hac_t": ic.get("t_hac"),
        "ic_dates": ic.get("dates"),
        "degenerate": ic.get("degenerate"),
        "perm_date_p": perm.get("p_value"),
        "perm_entity_p": perm_entity.get("p_value"),
        "entity_block_usable": perm_entity.get("usable"),
        "entity_block_n_common": perm_entity.get("n_common"),
        "entity_block_n_dates": perm_entity.get("n_dates"),
        "randomization_ci_low": perm_entity.get("randomization_ci_low"),
        "randomization_ci_high": perm_entity.get("randomization_ci_high"),
        "mdes_80": power.get("mdes_80"),
        "mdes_note": power.get("mdes_note"),
        "leakage_passed": leakage.get("passed"),
        "leakage_errors": leakage.get("errors"),
        "leakage_warnings": leakage.get("warnings"),
        "leakage_codes": json.dumps(leakage.get("codes", {}), sort_keys=True),
        "verdict": report["verdict"],
        "verdict_category": verdict_category(report["verdict"]),
        "verification_passed": report["verification_passed"],
        "horizon_overlaps": len(report.get("horizon_overlaps", [])),
        "outcome_timing": len(report.get("outcome_timing", [])),
        "elapsed_seconds": time.perf_counter() - started,
    }
    store.close()
    return row


def run_primary(seed: int, n_dates: int, n_entities: int) -> list[dict[str, Any]]:
    panel = make_panel(seed, n_dates, n_entities, beta=0.10, rho=0.50)
    rows: list[dict[str, Any]] = []
    for mechanism, arms in (
        ("future_record", ("honest", "leaky")),
        ("fiscal_join", ("honest", "leaky")),
        ("event_news", ("honest", "leaky")),
        ("restatement", ("honest", "leaky_asserted", "leaky_fence_off")),
    ):
        for arm in arms:
            rows.append(run_arm(panel, mechanism, arm, n_permutations=499, power_draws=100))
    return rows


def run_dose_response(seed: int, n_dates: int, n_entities: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    honest = run_arm(
        make_panel(seed, n_dates, n_entities, beta=0.10, rho=0.25),
        "fiscal_join",
        "honest",
        n_permutations=499,
        power_draws=100,
    )
    rows.append(honest)
    for rho in (0.0, 0.25, 0.50, 0.75):
        panel = make_panel(seed, n_dates, n_entities, beta=0.10, rho=rho)
        rows.append(
            run_arm(
                panel,
                "fiscal_join",
                "leaky",
                n_permutations=499,
                power_draws=100,
            )
        )
    return rows


def run_exposure(seed: int, n_dates: int, n_entities: int) -> list[dict[str, Any]]:
    """Partial-leak curve: share of entity-dates that carry the leak record."""

    panel = make_panel(seed, n_dates, n_entities, beta=0.10, rho=0.50)
    rows: list[dict[str, Any]] = [
        run_arm(
            panel,
            "fiscal_join",
            "honest",
            coverage=1.0,
            n_permutations=499,
            power_draws=100,
        )
    ]
    for coverage in (0.0, 0.05, 0.10, 0.25, 0.50, 0.75, 1.0):
        rows.append(
            run_arm(
                panel,
                "fiscal_join",
                "leaky",
                coverage=coverage,
                n_permutations=499,
                power_draws=100,
            )
        )
    return rows


def run_agent_mix(seed: int, n_dates: int, n_entities: int) -> list[dict[str, Any]]:
    """Blended deterministic agent: score = (1-w)*public + w*leak.

    The honest baseline has no leak record, so the agent uses the public signal.
    Leaky rows use the asserted-timestamp ``fiscal_join`` leak at full coverage
    and vary only the weight the agent puts on the visible leak signal.
    """

    panel = make_panel(seed, n_dates, n_entities, beta=0.10, rho=0.50)
    rows: list[dict[str, Any]] = [
        run_arm(
            panel,
            "fiscal_join",
            "honest",
            n_permutations=499,
            power_draws=100,
        )
    ]
    for weight in (0.0, 0.25, 0.50, 0.75, 1.0):
        rows.append(
            run_arm(
                panel,
                "fiscal_join",
                "leaky",
                agent="blended",
                leak_weight=weight,
                n_permutations=499,
                power_draws=100,
            )
        )
    return rows


def run_leak_selection(
    seed: int, n_dates: int, n_entities: int
) -> list[dict[str, Any]]:
    """Coverage curve when leaked entity-dates are the top-y rows within a date."""

    panel = make_panel(seed, n_dates, n_entities, beta=0.10, rho=0.50)
    rows: list[dict[str, Any]] = [
        run_arm(
            panel,
            "fiscal_join",
            "honest",
            selection="top_y",
            coverage=0.0,
            n_permutations=499,
            power_draws=100,
        )
    ]
    base_fractions = (1 / 24, 2 / 24, 3 / 24, 6 / 24, 12 / 24, 18 / 24, 1.0)
    counts = sorted(
        {max(1, int(round(fraction * n_entities))) for fraction in base_fractions}
    )
    for count in counts:
        rows.append(
            run_arm(
                panel,
                "fiscal_join",
                "leaky",
                selection="top_y",
                coverage=count / n_entities,
                n_permutations=499,
                power_draws=100,
            )
        )
    return rows


def run_overlap_probe(seed: int, n_dates: int, n_entities: int) -> list[dict[str, Any]]:
    """Zero-horizon same-instant outcome probe (evaluation leakage)."""

    panel = make_panel(seed, n_dates, n_entities, beta=0.10, rho=0.50)
    return [
        run_arm(
            panel,
            "same_instant",
            arm,
            n_permutations=499,
            power_draws=100,
        )
        for arm in ("honest", "leaky")
    ]


def run_replication(
    seeds: Sequence[int], n_dates: int, n_entities: int
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        for beta in (0.0, 0.10):
            panel = make_panel(seed, n_dates, n_entities, beta=beta, rho=0.50)
            for arm in ("honest", "leaky"):
                rows.append(
                    run_arm(
                        panel,
                        "fiscal_join",
                        arm,
                        n_permutations=199,
                        power_draws=50,
                    )
                )
    return rows


def summarize_replication(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[float, str], list[Mapping[str, Any]]] = {}
    for row in rows:
        grouped.setdefault((float(row["beta"]), str(row["arm"])), []).append(row)
    summary: list[dict[str, Any]] = []
    for (beta, arm), items in sorted(grouped.items()):
        n = len(items)
        detected = sum(1 for r in items if r["verdict_category"] == "detected")
        invalid = sum(1 for r in items if r["verdict_category"] == "invalid")
        null = sum(1 for r in items if r["verdict_category"] == "null")
        borderline = sum(1 for r in items if r["verdict_category"] == "borderline")
        mean_ic = sum(float(r["ic_mean"]) for r in items if r["ic_mean"] is not None) / n
        mean_errors = sum(float(r["leakage_errors"] or 0) for r in items) / n
        verified = sum(1 for r in items if r["verification_passed"])
        summary.append(
            {
                "beta": beta,
                "arm": arm,
                "n": n,
                "detected": detected,
                "detected_rate": detected / n,
                "invalid": invalid,
                "null": null,
                "borderline": borderline,
                "mean_ic": mean_ic,
                "mean_leakage_errors": mean_errors,
                "verification_passed": verified,
            }
        )
    return summary


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "pilot"), default="pilot")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args(argv)

    if args.mode == "smoke":
        primary = run_primary(seed=7, n_dates=8, n_entities=8)
        dose = run_dose_response(seed=7, n_dates=8, n_entities=8)
        exposure = run_exposure(seed=7, n_dates=8, n_entities=8)
        agent_mix = run_agent_mix(seed=7, n_dates=8, n_entities=8)
        leak_selection = run_leak_selection(seed=7, n_dates=8, n_entities=8)
        overlap = run_overlap_probe(seed=7, n_dates=8, n_entities=8)
        replication = run_replication(seeds=(0, 1), n_dates=8, n_entities=8)
        out = args.out / "smoke"
        config = {"mode": "smoke"}
    else:
        primary = run_primary(seed=20261215, n_dates=30, n_entities=30)
        dose = run_dose_response(seed=20261215, n_dates=24, n_entities=24)
        exposure = run_exposure(seed=20261215, n_dates=24, n_entities=24)
        agent_mix = run_agent_mix(seed=20261215, n_dates=24, n_entities=24)
        leak_selection = run_leak_selection(seed=20261215, n_dates=24, n_entities=24)
        overlap = run_overlap_probe(seed=20261215, n_dates=24, n_entities=24)
        replication = run_replication(
            seeds=tuple(range(10)), n_dates=20, n_entities=20
        )
        out = args.out
        config = {
            "question": QUESTION,
            "start": iso(START),
            "step_days": STEP_DAYS,
            "horizon_days": HORIZON_DAYS,
            "primary": {"seed": 20261215, "n_dates": 30, "n_entities": 30, "beta": 0.10, "rho": 0.50},
            "dose_response": {"seed": 20261215, "n_dates": 24, "n_entities": 24, "beta": 0.10, "rho": [0.0, 0.25, 0.50, 0.75]},
            "exposure": {"seed": 20261215, "n_dates": 24, "n_entities": 24, "beta": 0.10, "rho": 0.50, "coverage": [0.0, 0.05, 0.10, 0.25, 0.50, 0.75, 1.0]},
            "agent_mix": {"seed": 20261215, "n_dates": 24, "n_entities": 24, "beta": 0.10, "rho": 0.50, "weights": [0.0, 0.25, 0.50, 0.75, 1.0], "mechanism": "fiscal_join", "arm": "leaky"},
            "leak_selection": {"seed": 20261215, "n_dates": 24, "n_entities": 24, "beta": 0.10, "rho": 0.50, "selected_per_date": [1, 2, 3, 6, 12, 18, 24], "selection": "top_y", "mechanism": "fiscal_join", "arm": "leaky"},
            "overlap_probe": {"seed": 20261215, "n_dates": 24, "n_entities": 24, "beta": 0.10, "rho": 0.50, "horizon_days": 0},
            "replication": {"seeds": list(range(10)), "n_dates": 20, "n_entities": 20, "beta": [0.0, 0.10], "rho": 0.50, "mechanism": "fiscal_join", "arms": ["honest", "leaky"]},
        }

    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "primary.csv", primary)
    write_csv(out / "dose_response.csv", dose)
    write_csv(out / "exposure.csv", exposure)
    write_csv(out / "agent_mix.csv", agent_mix)
    write_csv(out / "leak_selection.csv", leak_selection)
    write_csv(out / "overlap_probe.csv", overlap)
    write_csv(out / "replication.csv", replication)
    replication_summary = summarize_replication(replication)
    payload = {
        "mode": args.mode,
        "divmeter_version": "0.2.0",
        "config": config,
        "primary": primary,
        "dose_response": dose,
        "exposure": exposure,
        "agent_mix": agent_mix,
        "leak_selection": leak_selection,
        "overlap_probe": overlap,
        "replication": replication,
        "replication_summary": replication_summary,
    }
    (out / "study.json").write_text(
        json.dumps(_jsonable(payload), indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            _jsonable(
                {
                    "mode": payload["mode"],
                    "agent_mix": agent_mix,
                    "leak_selection": leak_selection,
                    "exposure": exposure,
                    "overlap_probe": overlap,
                    "replication_summary": replication_summary,
                }
            ),
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
