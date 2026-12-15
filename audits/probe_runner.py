"""Probe 2: runner context filtering, cache keys, manifests, verify_run, cutoff.

Read-only. Run: python audits/probe_runner.py
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from chronofence.audit import verify_run
from chronofence.leakage import cutoff_contrast
from chronofence.models import CallableModel
from chronofence.prompt import PromptTemplate
from chronofence.runner import Runner
from chronofence.schema import SourceRecord
from chronofence.store import Store
from chronofence.timeutil import iso

UTC = timezone.utc
FAILS: list[str] = []


def check(label: str, ok: bool, detail: object = "") -> None:
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail != "" else ""))
    if not ok:
        FAILS.append(label)


def note(label: str, detail: object = "") -> None:
    print(f"[note] {label}" + (f"  -> {detail}" if detail != "" else ""))


def rec(logical_id, published, *, version=1, text="note", payload=None, valid_to=None):
    return SourceRecord(
        logical_id=logical_id,
        source="test",
        kind="news",
        event_time=published,
        published_at=published,
        text=text,
        payload=payload or {},
        version=version,
        valid_to=valid_to,
    )


def parser(text: str) -> dict:
    return {"value": float(__import__("json").loads(text)["score"]), "kind": "score"}


D1 = datetime(2025, 2, 1, tzinfo=UTC)
D2 = datetime(2025, 3, 1, tzinfo=UTC)


def two_entity_store() -> Store:
    s = Store(":memory:")
    for e in ("A", "B"):
        s.add_source(rec(f"{e}-1", D1 - timedelta(days=10), text=f"{e} signal",
                         payload={"entity": e}))
    return s


print("\n== 1. duplicate dates / idempotency ==")
s = two_entity_store()
r = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
           parser=parser)
res = r.run([D1, D1], ["A"])
check("duplicate date in `dates` is counted twice in counts['decisions']",
      res.decisions == 2 and len(s.decisions_for_run(res.run_id)) == 1,
      f"counts={res.decisions} rows={len(s.decisions_for_run(res.run_id))}")
check("entities are deduped but dates are not", True,
      "entities=list(dict.fromkeys(...)), dates unchanged")

print("\n== 2. rerun with cache disabled: decision text vs forecast drift ==")
s = two_entity_store()
n = {"i": 0}


def fresh(prompt, **kwargs):
    n["i"] += 1
    return '{"score": %d}' % n["i"]


r = Runner(s, CallableModel(fresh, id="m"), question="q", parser=parser, cache=False)
res = r.run([D1], ["A"])
joined = s.joined(res.run_id)
before = (joined[0]["response_text"], joined[0]["forecast_value"])
r.run([D1], ["A"])
joined = s.joined(res.run_id)
after = (joined[0]["response_text"], joined[0]["forecast_value"])
check("second run with cache=False keeps the stored decision response",
      after[0] == before[0], before)
check("...but overwrites the forecast value with the response that was NOT stored",
      after[1] != before[1], f"{before} -> {after}")
note("decision row and forecast row now disagree about the same model call")

print("\n== 3. model version bump with the same model id ==")
s = two_entity_store()
first = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="same-id", version="2025-01"),
               question="q", parser=parser).run([D1], ["A"])
second = Runner(s, CallableModel(lambda p, **k: '{"score": 9}', id="same-id", version="2026-06"),
                question="q", parser=parser).run([D1], ["A"])
run = s.get_run(second.run_id)
dec = s.decisions_for_run(second.run_id)[0]
check("same model id + new version reuses the old run_id",
      first.run_id == second.run_id, second.run_id)
check("manifest reports the NEW model version", run.config["model"]["version"] == "2026-06")
check("decision row still holds the OLD response and version",
      '"score": 1' in dec.response_text and dec.model_version == "2025-01",
      f"response={dec.response_text!r} model_version={dec.model_version}")
note("a version bump cannot be detected: cache_key and run signature use model.id only")

print("\n== 4. strict=False contamination is not surfaced when only warnings fire ==")
s = Store(":memory:")
s.add_source(rec("EXP", datetime(2025, 1, 1, tzinfo=UTC), text="stale fact",
                 valid_to=datetime(2025, 1, 20, tzinfo=UTC), payload={"entity": "A"}))
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser, strict=False).run([D1], ["A"])
dec = s.decisions_for_run(res.run_id)[0]
check("strict=False puts the expired record in the prompt",
      "stale fact" in dec.prompt)
check("...yet passed_leakage is True", res.passed_leakage is True,
      [f.code for f in res.findings])
check("...and the manifest carries no contamination marker",
      "contaminated" not in res.manifest, sorted(res.manifest))
check("...and the decision record carries none either",
      "contaminated" not in dec.__dict__)
note("README: 'strict=False ... marks the run as contaminated'; only config.strict=False does")

print("\n== 5. entity/date filtering silently drops records ==")
s = Store(":memory:")
s.add_source(rec("MONTH", datetime(2025, 6, 1, tzinfo=UTC), text="JUNE PANEL",
                 payload={"entity": "A", "as_of": "2025-06-30"}))
r = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q", parser=parser)
res = r.run([datetime(2025, 6, 30, 16, 0, tzinfo=UTC)], ["A"])
dec = s.decisions_for_run(res.run_id)[0]
check("payload as_of='2025-06-30' matches a decision at 2025-06-30T00:00",
      "JUNE PANEL" in s.decisions_for_run(
          r.run([datetime(2025, 6, 30, tzinfo=UTC)], ["A"]).run_id)[0].prompt)
check("...but is silently dropped for a decision at 2025-06-30T16:00",
      "JUNE PANEL" not in dec.prompt)
check("no finding, no excluded record, no log entry for the drop",
      not res.findings and res.manifest["counts"]["excluded_records"] == 0)

s = Store(":memory:")
s.add_source(rec("CASE", datetime(2025, 1, 1, tzinfo=UTC), text="AAPL news",
                 payload={"entity": "aapl"}))
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["AAPL"])
check("entity tag differing only in case is silently dropped",
      "AAPL news" not in s.decisions_for_run(res.run_id)[0].prompt)

print("\n== 6. cache key completeness ==")
s = Store(":memory:")
s.add_source(rec("SAME", datetime(2025, 1, 1, tzinfo=UTC), text="constant context"))
bare = PromptTemplate(name="bare", version="1", system="s", user="CTX:{context}")
n = {"i": 0}


def dated(prompt, **kwargs):
    n["i"] += 1
    return '{"score": %d}' % n["i"]


res = Runner(s, CallableModel(dated, id="m"), question="q", parser=parser,
             template=bare).run([D1, D2], ["A"])
decs = s.decisions_for_run(res.run_id)
check("template without {as_of}: two dates share a cache key",
      [d.cached for d in decs] == [False, True] and
      decs[0].response_text == decs[1].response_text,
      [(iso(d.as_of), d.cached, d.response_text) for d in decs])
note("cache key = H(model.id, prompt_hash, params); completeness is delegated to the template")

print("\n== 7. model cutoff boundary ==")
s = two_entity_store()
cutoff = "2025-01-01"
late = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
              parser=parser, model_cutoff=cutoff)
mid = late.run([datetime(2025, 1, 1, tzinfo=UTC)], ["A"])
after = late.run([datetime(2025, 1, 1, 0, 0, 1, tzinfo=UTC)], ["A"])
check("decision exactly at cutoff midnight is flagged", 
      any(f.code == "pre_cutoff_decision" for f in mid.findings))
check("decision one second after cutoff midnight is NOT flagged",
      not any(f.code == "pre_cutoff_decision" for f in after.findings))
note("a date-only cutoff only covers decisions stamped at 00:00:00 UTC of that day")

rows = []
for day in (1, 5):
    for k in (1, 2):
        rows.append({"as_of": iso(datetime(2025, 1, day, tzinfo=UTC)),
                     "forecast_value": float(k), "outcome": float(k)})
cc = cutoff_contrast(rows, datetime(2025, 1, 1, tzinfo=UTC), min_n=2)
check("cutoff_contrast puts as_of == cutoff in the POST bucket (runner calls it pre-cutoff)",
      cc["pre"]["dates"] == 0 and cc["post"]["dates"] == 2,
      f"pre_dates={cc['pre']['dates']} post_dates={cc['post']['dates']}")

print("\n== 8. verify_run: false positives ==")
s = two_entity_store()
s.add_source(rec("FUTURE", D1 + timedelta(days=30), text="future outcome",
                 payload={"entity": "A"}))
red = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser, strict=False).run([D1], ["A"])
rep = verify_run(s, red.run_id)
check("a strict=False run always fails verify (snapshot rebuilt with include_future=False)",
      rep["passed"] is False and rep["dataset_drift"],
      f"drift={rep['dataset_drift']}")

s = two_entity_store()
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["A", "B"])
s.add_source(rec("B-BACKFILL", D1 - timedelta(days=3), text="B only",
                 payload={"entity": "B"}))
rep = verify_run(s, res.run_id)
check("backfill for entity B is reported as drift for the whole date, both entities",
      rep["passed"] is False and len(rep["dataset_drift"]) == 1 and
      not rep["prompt_mismatches"] and not rep["context_mismatches"],
      rep["dataset_drift"])

print("\n== 9. verify_run: false negatives ==")
s = two_entity_store()
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["A"])
s.add_source(rec("POST-DATED", D1 + timedelta(days=5), text="backfilled but post-dated",
                 payload={"entity": "A"}))
rep = verify_run(s, res.run_id)
check("backfilling a post-dated record is invisible to verify (excluded set is not hashed)",
      rep["passed"] is True, rep["dataset_drift"])

s = two_entity_store()
s.add_source(rec("REV", D1 - timedelta(days=20), text="original"))
s.add_source(rec("REV", D1 - timedelta(days=10), version=2, text="restated"))
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["A"])
s.add_source(rec("REV", D1 - timedelta(days=30), version=3, text="late lower-truth"))
rep = verify_run(s, res.run_id)
check("backfilling a shadowed revision is invisible to verify",
      rep["passed"] is True, rep["dataset_drift"])
note("snapshot.hash = H(as_of, sorted(content_hashes of selected records)) only")

print("\n== 10. verify_run: tampering raises instead of reporting ==")
s = two_entity_store()
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["A"])
s._conn.execute("UPDATE sources SET text = 'tampered'")
s._conn.commit()
try:
    verify_run(s, res.run_id)
    outcome = "no error"
except Exception as exc:  # noqa: BLE001
    outcome = f"{type(exc).__name__}: {str(exc)[:70]}"
check("an in-place tampered record makes verify_run raise, not report drift",
      outcome != "no error", outcome)

print("\n== 11. manifest counts ==")
s = Store(":memory:")
s.add_source(rec("A-ok", D1 - timedelta(days=2), payload={"entity": "A"}))
s.add_source(rec("A-future", D1 + timedelta(days=2), payload={"entity": "A"}))
s.add_source(rec("B-future", D1 + timedelta(days=2), payload={"entity": "B"}))
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["A", "B"])
note("excluded_records is snapshot-wide, counted once per date, not per entity",
     res.manifest["counts"])
check("2 excluded rows are counted once, though 2 entities each had 1 excluded",
      res.manifest["counts"]["excluded_records"] == 2)
check("excluded record ids are not stored anywhere in the manifest",
      "excluded" not in res.manifest)

print("\n== 12. cross-entity broadcast of untagged records ==")
s = Store(":memory:")
s.add_source(rec("A-news", D1 - timedelta(days=2), text="A ONLY", payload={"ticker": "A"}))
s.add_source(rec("B-news", D1 - timedelta(days=2), text="B ONLY", payload={"ticker": "B"}))
res = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q",
             parser=parser).run([D1], ["A", "B"])
decs = {d.entity: d for d in s.decisions_for_run(res.run_id)}
check("a record without payload['entity'] is broadcast into every entity's prompt",
      "B ONLY" in decs["A"].prompt and "A ONLY" in decs["B"].prompt)
check("the leakage audit has nothing to say about it",
      not [f for f in res.findings if f.code in {"foreign_entity", "cross_entity"}],
      [f.code for f in res.findings])
note("CSV ingest sends non-standard columns (e.g. 'ticker') to payload, not 'entity'")

print("\n== 13. stale `cached` flag after a rerun ==")
s = two_entity_store()
r = Runner(s, CallableModel(lambda p, **k: '{"score": 1}', id="m"), question="q", parser=parser)
first = r.run([D1], ["A"])
second = r.run([D1], ["A"])
row = s.joined(first.run_id)[0]
check("second run reports cached=1 in the manifest",
      second.manifest["counts"]["cached"] == 1)
check("...but the decision row still says cached=0", row["cached"] == 0,
      f"cached={row['cached']}")

print("\n== summary ==")
print(f"{len(FAILS)} unexpected results")
for name in FAILS:
    print(" -", name)
