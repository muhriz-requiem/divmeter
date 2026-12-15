"""A self-contained demonstration.

The story is deliberately simple:

* 40 entities, 6 month-end decisions.
* Each entity has a pre-as-of record containing a noisy ``signal``.
* A later version of the same record also contains the realized outcome.
* The honest model uses the signal. The cheating model uses the realized value
  *if it can see it*.
* With the fence on, the cheater is forced back to the signal and scores like
  the honest model.
* With the fence off, the cheater scores an IC near 1.0, and the auditor flags
  every future record. The high score is not a discovery; it is a leak.

Run ``python -m chronofence demo``.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Sequence

from .evaluate import evaluate_run, format_report
from .models import ModelResponse, parse_json_object
from .runner import Runner
from .schema import SourceRecord
from .store import Store
from .timeutil import UTC, iso, utcnow

QUESTION = (
    "Rank this entity for its forward market-relative return over the next "
    "month. Return a score; higher is more favorable."
)

_SIGNAL = re.compile(r"signal=([-+]?\d*\.?\d+)")
_REALIZED = re.compile(r"realized=([-+]?\d*\.?\d+)")


class SignalModel:
    """Uses the point-in-time signal in the context."""

    id = "demo-signal"
    version = "1"

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> ModelResponse:
        match = _SIGNAL.search(prompt)
        score = float(match.group(1)) if match else 0.0
        return ModelResponse(
            text=json.dumps({"score": score, "rationale": "used the as-of signal"}),
            model=self.id,
        )


class CheatingModel(SignalModel):
    """Uses the realized outcome when the context accidentally contains it."""

    id = "demo-cheater"
    version = "1"

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> ModelResponse:
        match = _REALIZED.search(prompt)
        if match:
            score = float(match.group(1))
            rationale = "used the realized outcome from the future"
        else:
            signal = _SIGNAL.search(prompt)
            score = float(signal.group(1)) if signal else 0.0
            rationale = "future outcome absent; fell back to the signal"
        return ModelResponse(
            text=json.dumps({"score": score, "rationale": rationale}),
            model=self.id,
        )


class RandomModel:
    """A null model with no information."""

    id = "demo-random"
    version = "1"

    def __init__(self, seed: int = 7) -> None:
        self.seed = seed

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> ModelResponse:
        # Seed from the prompt, not from a global sequence, so the null model
        # cannot accidentally correlate with the order the data was generated.
        digest = hashlib.sha256(f"{self.seed}|{prompt}".encode("utf-8")).digest()
        rng = random.Random(int.from_bytes(digest[:8], "big"))
        return ModelResponse(
            text=json.dumps({"score": rng.gauss(0, 1), "rationale": "coin flip"}),
            model=self.id,
        )


def _parse_score(text: str) -> dict[str, Any]:
    obj = parse_json_object(text)
    return {"value": float(obj["score"]), "kind": "score"}


def _month_ends(start: datetime, count: int) -> list[datetime]:
    dates: list[datetime] = []
    year, month = start.year, start.month
    for _ in range(count):
        # First day of the next month minus one day.
        if month == 12:
            nxt = datetime(year + 1, 1, 1, tzinfo=UTC)
        else:
            nxt = datetime(year, month + 1, 1, tzinfo=UTC)
        dates.append(nxt - timedelta(days=1))
        year, month = nxt.year, nxt.month
    return dates


def _store_provenance(path: Path) -> str:
    """Classify an existing file before a demo is allowed to replace it."""
    if not path.exists():
        return "missing"
    with path.open("rb") as handle:
        if handle.read(16) != b"SQLite format 3\x00":
            return "not-sqlite"
    try:
        connection = sqlite3.connect(path)
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        if "sources" not in tables:
            connection.close()
            return "sqlite-no-sources"
        non_demo = connection.execute(
            "SELECT COUNT(*) FROM sources WHERE source != 'synthetic'"
        ).fetchone()[0]
        connection.close()
        return "research" if non_demo else "demo"
    except sqlite3.Error:
        return "sqlite-unreadable"


def build_demo_store(
    path: str | Path = ":memory:",
    *,
    entities: int = 40,
    dates: int = 6,
    seed: int = 20261213,
    force: bool = False,
) -> tuple[Store, list[datetime], list[str], dict[tuple[str, str], float]]:
    target = Path(path)
    if str(path) != ":memory:":
        if target.exists():
            if not force:
                raise FileExistsError(
                    f"{path} already exists; pass force=True (CLI: --force) to replace it, "
                    "or use --db :memory:"
                )
            provenance = _store_provenance(target)
            if provenance != "demo":
                raise ValueError(
                    f"refusing to replace {path!r}: it looks like {provenance}, not a "
                    "Chronofence demo store. Use a new path."
                )
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(target) + suffix)
            if candidate.exists():
                candidate.unlink()
    store = Store(path)
    rng = random.Random(seed)
    date_list = _month_ends(datetime(2025, 1, 1, tzinfo=UTC), dates)
    names = [f"E{i:02d}" for i in range(1, entities + 1)]
    outcomes: dict[tuple[str, str], float] = {}

    qualities = {entity: rng.gauss(0.0, 1.0) for entity in names}
    records: list[SourceRecord] = []
    for as_of in date_list:
        # Build the signals first, then assign the realized outcomes as a
        # permutation of those signals. That makes the honest arm an exact
        # cross-sectional null by construction: no accidental sample
        # correlation can make the demo look like a discovery.
        signals = {
            entity: 0.6 * qualities[entity] + rng.gauss(0.0, 1.0)
            for entity in names
        }
        realized_values = [signals[entity] for entity in names]
        rng.shuffle(realized_values)
        for entity, realized in zip(names, realized_values):
            signal = signals[entity]
            logical_id = f"{entity}-{as_of:%Y-%m}"
            outcomes[(iso(as_of), entity)] = realized
            records.append(
                SourceRecord(
                    logical_id=logical_id,
                    source="synthetic",
                    kind="news",
                    event_time=as_of - timedelta(days=3),
                    published_at=as_of - timedelta(days=3),
                    text=f"Entity {entity}. signal={signal:+.4f}.",
                    payload={"entity": entity, "as_of": iso(as_of), "stage": "pre"},
                )
            )
            records.append(
                SourceRecord(
                    logical_id=logical_id,
                    source="synthetic",
                    kind="news",
                    event_time=as_of + timedelta(days=3),
                    published_at=as_of + timedelta(days=3),
                    text=(
                        f"Entity {entity}. signal={signal:+.4f}. "
                        f"realized={realized:+.4f}."
                    ),
                    payload={"entity": entity, "as_of": iso(as_of), "stage": "future"},
                    version=2,
                )
            )
    store.add_sources(records)
    return store, date_list, names, outcomes


def _run_one(
    store: Store,
    model: Any,
    dates: Sequence[datetime],
    entities: Sequence[str],
    outcomes: dict[tuple[str, str], float],
    *,
    strict: bool,
    run_id: str,
) -> tuple[Any, dict[str, Any]]:
    runner = Runner(
        store,
        model,
        question=QUESTION,
        parser=_parse_score,
        strict=strict,
        cache=True,
    )
    result = runner.run(dates, entities, run_id=run_id)
    for decision in store.decisions_for_run(result.run_id):
        key = (iso(decision.as_of), decision.entity)
        if key in outcomes:
            store.set_outcome(decision.decision_id, outcomes[key])
    report = evaluate_run(
        store, result.run_id, n_permutations=500, power_draws=200
    )
    return result, report


def run_demo(
    path: str | Path = ":memory:",
    *,
    verbose: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    store, dates, entities, outcomes = build_demo_store(path, force=force)
    if verbose:
        print("Chronofence demo")
        print("================")
        print(f"Store: {path}")
        print(
            f"Sources: {store.count_sources()} records "
            f"({len(entities)} entities x {len(dates)} dates x 2 versions)"
        )
        probe_ids = [f"{entity}-{dates[2]:%Y-%m}" for entity in entities]
        probe = store.snapshot(dates[2], logical_ids=probe_ids)
        print(
            f"Snapshot {iso(dates[2])[:10]}: "
            f"{len(probe)} usable records, {len(probe.excluded)} future records excluded"
        )
        print()

    honest, honest_report = _run_one(
        store, SignalModel(), dates, entities, outcomes,
        strict=True, run_id="demo-honest",
    )
    fenced_cheat, fenced_report = _run_one(
        store, CheatingModel(), dates, entities, outcomes,
        strict=True, run_id="demo-cheater-fenced",
    )
    leaky_cheat, leaky_report = _run_one(
        store, CheatingModel(), dates, entities, outcomes,
        strict=False, run_id="demo-cheater-leaky",
    )
    random_model, random_report = _run_one(
        store, RandomModel(), dates, entities, outcomes,
        strict=True, run_id="demo-random",
    )

    if verbose:
        print("| Run | Fence | Mean IC | t | Perm p | Leakage errors | Verdict |")
        print("|---|---|---:|---:|---:|---:|---|")
        for name, fence, report in (
            ("honest", "on", honest_report),
            ("cheater", "on", fenced_report),
            ("cheater", "OFF", leaky_report),
            ("random", "on", random_report),
        ):
            ic = report["ic"]
            perm = report["permutation"]
            errors = (report.get("leakage") or {}).get("errors", 0)
            t_text = f"{ic['t']:+.2f}" if math.isfinite(ic["t"]) else "degenerate"
            print(
                f"| {name} | {fence} | {ic['mean']:+.3f} | {t_text} | "
                f"{perm['p_value']:.4f} | {errors} | {report['verdict']} |"
            )
        print()
        print("What the leaky run saw (first three findings):")
        for finding in (leaky_report.get("leakage") or {}).get("findings", [])[:3]:
            print(f"  - [{finding['severity']}] {finding['code']}: {finding['message']}")
        print()
        print("Reading:")
        print("- The fence forces the cheater back to the signal; its IC matches the honest model.")
        print("- With the fence off, the cheater's IC jumps toward 1.0 because it reads the")
        print("  realized outcome. That is a leak, not a discovery.")
        print("- The auditor reports the future records before the score can be believed.")
        print()
        print(format_report(leaky_report))

    return {
        "store": store,
        "dates": dates,
        "entities": entities,
        "runs": {
            "honest": honest_report,
            "cheater_fenced": fenced_report,
            "cheater_leaky": leaky_report,
            "random": random_report,
        },
        "results": {
            "honest": honest,
            "cheater_fenced": fenced_cheat,
            "cheater_leaky": leaky_cheat,
            "random": random_model,
        },
    }
