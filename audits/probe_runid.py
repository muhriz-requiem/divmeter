"""Probe 4: run_id collisions from omitted signature fields. Read-only."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from chronofence.models import CallableModel
from chronofence.runner import Runner
from chronofence.schema import SourceRecord
from chronofence.store import Store

UTC = timezone.utc
D1 = datetime(2025, 2, 1, tzinfo=UTC)


def rec(logical_id, published, text, entity):
    return SourceRecord(logical_id=logical_id, source="test", kind="news",
                        event_time=published, published_at=published, text=text,
                        payload={"entity": entity})


store = Store(":memory:")
store.add_source(rec("A-1", D1 - timedelta(days=5), "A signal", "A"))
store.add_source(rec("B-1", D1 - timedelta(days=5), "B signal", "B"))
model = CallableModel(lambda p, **k: '{"score": 1}', id="m")

only_a = Runner(store, model, question="q", parser=lambda t: {"value": 1.0},
                record_filter=lambda r, e, d: r.payload.get("entity") == "A")
all_entities = Runner(store, model, question="q", parser=lambda t: {"value": 1.0},
                      record_filter=lambda r, e, d: True)

first = only_a.run([D1], ["A"])
second = all_entities.run([D1], ["A"])

print("run ids equal:", first.run_id == second.run_id, first.run_id)
print("decisions in the shared run:", len(store.decisions_for_run(second.run_id)))
print("distinct prompts:", len({d.prompt for d in store.decisions_for_run(second.run_id)}))
print("manifest decisions count:", store.get_run(second.run_id).manifest["counts"]["decisions"])
print("first run's manifest still recoverable:", store.get_run(first.run_id).manifest["config"] ==
      second.manifest["config"])
