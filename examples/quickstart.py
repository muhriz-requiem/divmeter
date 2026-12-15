"""A ten-line tour of Chronofence.

Run from the repository root:

    python examples/quickstart.py
"""

from __future__ import annotations

import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow the example to run from a fresh checkout without `pip install -e .`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chronofence import SourceRecord, Store
from chronofence.evaluate import evaluate_run, format_report
from chronofence.models import CallableModel, parse_json_object
from chronofence.runner import Runner
from chronofence.timeutil import iso

UTC = timezone.utc
DATES = [datetime(2025, 1, 31, tzinfo=UTC), datetime(2025, 2, 28, tzinfo=UTC)]
ENTITIES = {"AAA": 0.2, "BBB": -0.1, "CCC": 0.05, "DDD": 0.3, "EEE": -0.2, "FFF": 0.0}


def score_from_prompt(prompt: str) -> str:
    match = re.search(r"signal=([-+]?\d*\.?\d+)", prompt)
    value = float(match.group(1)) if match else 0.0
    return f'{{"score": {value}}}'


def main() -> None:
    store = Store(":memory:")
    for as_of in DATES:
        for entity, signal in ENTITIES.items():
            store.add_source(
                SourceRecord(
                    logical_id=f"{entity}-{as_of:%Y-%m}",
                    source="demo",
                    kind="news",
                    event_time=as_of - timedelta(days=2),
                    published_at=as_of - timedelta(days=2),
                    text=f"Entity {entity}. signal={signal:+.4f}.",
                    payload={"entity": entity, "as_of": iso(as_of)},
                )
            )

    runner = Runner(
        store,
        CallableModel(score_from_prompt, id="toy-model"),
        question="Rank the entity for its next-month market-relative return.",
        parser=lambda text: {"value": parse_json_object(text)["score"]},
    )
    result = runner.run(DATES, list(ENTITIES))

    # Outcomes are usually resolved later. For the tour, attach independent
    # random outcomes so the report shows a null, not a rigged detection.
    rng = random.Random(7)
    outcomes = {
        (iso(date), entity): rng.gauss(0.0, 1.0)
        for date in DATES
        for entity in ENTITIES
    }
    for decision in store.decisions_for_run(result.run_id):
        store.set_outcome(
            decision.decision_id,
            outcomes[(iso(decision.as_of), decision.entity)],
        )

    print(f"run: {result.run_id}")
    print(f"decisions: {result.decisions}")
    print(f"leakage passed: {result.passed_leakage}")
    print()
    print(format_report(evaluate_run(store, result.run_id, n_permutations=100)))


if __name__ == "__main__":
    main()
