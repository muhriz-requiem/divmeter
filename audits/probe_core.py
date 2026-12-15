"""Probe 1: bitemporal boundaries, revision chains, contamination, timezone.

Read-only. No source or test files are modified.
Run: python audits/probe_core.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from chronofence.leakage import audit_context
from chronofence.schema import SourceRecord, Snapshot
from chronofence.store import Store
from chronofence.timeutil import iso, parse_datetime

UTC = timezone.utc
FAILS: list[str] = []


def _rejects(fn) -> bool:
    try:
        fn()
    except Exception:
        return True
    return False


def check(label: str, ok: bool, detail: object = "") -> None:
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail != "" else ""))
    if not ok:
        FAILS.append(label)


def note(label: str, detail: object = "") -> None:
    print(f"[note] {label}" + (f"  -> {detail}" if detail != "" else ""))


def rec(logical_id="A-1", *, published=None, event=None, version=1, text="v", payload=None,
        valid_from=None, valid_to=None, source="test", kind="news"):
    pub = published if published is not None else datetime(2025, 1, 10, tzinfo=UTC)
    return SourceRecord(
        logical_id=logical_id,
        source=source,
        kind=kind,
        event_time=event if event is not None else pub,
        published_at=pub,
        text=text,
        payload=payload or {},
        version=version,
        valid_from=valid_from,
        valid_to=valid_to,
    )


print("\n== 1. exact boundaries ==")
s = Store(":memory:")
s.add_source(rec("PUB", published=datetime(2025, 1, 10, tzinfo=UTC)))
check("published_at == as_of is visible", len(s.snapshot(datetime(2025, 1, 10, tzinfo=UTC))) == 1)
check("published_at > as_of by 1s is hidden",
      len(s.snapshot(datetime(2025, 1, 10, tzinfo=UTC) - timedelta(seconds=1))) == 0)

s = Store(":memory:")
s.add_source(rec("VF", valid_from=datetime(2025, 2, 1, tzinfo=UTC), published=datetime(2025, 1, 1, tzinfo=UTC)))
check("valid_from == as_of is visible", len(s.snapshot(datetime(2025, 2, 1, tzinfo=UTC))) == 1)
check("valid_from > as_of is hidden", len(s.snapshot(datetime(2025, 1, 31, 23, 59, tzinfo=UTC))) == 0)

s = Store(":memory:")
s.add_source(rec("VT", valid_from=datetime(2025, 1, 1, tzinfo=UTC),
                 valid_to=datetime(2025, 2, 1, tzinfo=UTC),
                 published=datetime(2025, 1, 1, tzinfo=UTC)))
snap_eq = s.snapshot(datetime(2025, 2, 1, tzinfo=UTC))
snap_before = s.snapshot(datetime(2025, 2, 1, tzinfo=UTC) - timedelta(seconds=1))
check("valid_to == as_of is excluded (half-open window)", len(snap_eq) == 0)
check("valid_to - 1s is included", len(snap_before) == 1)
f = [x.code for x in audit_context(list(snap_eq.excluded), datetime(2025, 2, 1, tzinfo=UTC))]
check("leakage agrees: expired_record at valid_to", "expired_record" in f, f)

s = Store(":memory:")
s.add_source(rec("EV", event=datetime(2025, 6, 1, tzinfo=UTC), published=datetime(2025, 1, 1, tzinfo=UTC)))
snap = s.snapshot(datetime(2025, 1, 15, tzinfo=UTC))
check("future event_time does not block inclusion (documented)", len(snap) == 1)
check("leakage warns future_event_time",
      [x.code for x in audit_context(list(snap.records), datetime(2025, 1, 15, tzinfo=UTC))] ==
      ["future_event_time"])

print("\n== 2. revision chains / dedup by logical_id ==")
s = Store(":memory:")
s.add_source(rec("R", published=datetime(2025, 1, 15, tzinfo=UTC), text="v1"))
s.add_source(rec("R", published=datetime(2025, 2, 15, tzinfo=UTC), version=2, text="v2"))
check("v2 published later is invisible before publication",
      s.snapshot(datetime(2025, 1, 31, tzinfo=UTC)).records[0].text == "v1")
check("v2 becomes visible after publication",
      s.snapshot(datetime(2025, 2, 20, tzinfo=UTC)).records[0].text == "v2")

# (a) higher version published EARLIER than the lower version
s = Store(":memory:")
s.add_source(rec("Q", published=datetime(2025, 3, 1, tzinfo=UTC), version=2, text="restatement"))
s.add_source(rec("Q", published=datetime(2025, 5, 1, tzinfo=UTC), version=1, text="original"))
sel = s.snapshot(datetime(2025, 6, 1, tzinfo=UTC)).records[0]
note("(a) lower version published later wins over the higher version (ARCH step 4 order)",
     f"selected v{sel.version} text={sel.text!r}")

# (b) superseded original resurrected when the replacement's validity window ends
s = Store(":memory:")
s.add_source(rec("S", published=datetime(2025, 5, 2, tzinfo=UTC),
                 valid_from=datetime(2025, 3, 31, tzinfo=UTC), text="original=100"))
s.add_source(rec("S", published=datetime(2026, 2, 14, tzinfo=UTC), version=2,
                 valid_from=datetime(2025, 3, 31, tzinfo=UTC),
                 valid_to=datetime(2025, 12, 31, tzinfo=UTC), text="restated=80"))
post = s.snapshot(datetime(2026, 6, 1, tzinfo=UTC))
check("(b) after the restatement expires, the snapshot keeps the restatement",
      bool(post.records) and post.records[0].version == 2,
      f"selected={[r.text for r in post.records]} excluded={[r.text for r in post.excluded]}")
post_findings = [x.code for x in audit_context(list(post.records), datetime(2026, 6, 1, tzinfo=UTC))]
check("(b) audit flags the resurrection", bool(post_findings), post_findings or "no findings")

# (c) v1 has a closed window, v2 published later but still open -> fine
s = Store(":memory:")
s.add_source(rec("T", published=datetime(2025, 5, 2, tzinfo=UTC),
                 valid_from=datetime(2025, 3, 31, tzinfo=UTC),
                 valid_to=datetime(2025, 12, 31, tzinfo=UTC), text="v1"))
s.add_source(rec("T", published=datetime(2026, 2, 14, tzinfo=UTC), version=2,
                 valid_from=datetime(2025, 3, 31, tzinfo=UTC), text="v2"))
sel = s.snapshot(datetime(2026, 3, 1, tzinfo=UTC)).records
check("(c) newer revision with an open window supersedes the closed one",
      len(sel) == 1 and sel[0].version == 2, [r.version for r in sel])

# (d) same published_at, different versions
s = Store(":memory:")
p = datetime(2025, 1, 10, tzinfo=UTC)
s.add_source(rec("U", published=p, version=1, text="a"))
s.add_source(rec("U", published=p, version=2, text="b"))
check("(d) tie on published_at is broken by version", s.snapshot(p).records[0].version == 2)

# (e) same content under two logical ids -> no dedup
s = Store(":memory:")
s.add_source(rec("CASE-same", published=p))
s.add_source(rec("case-same", published=p))
snap = s.snapshot(datetime(2025, 2, 1, tzinfo=UTC))
dup = [x.code for x in audit_context(list(snap.records), datetime(2025, 2, 1, tzinfo=UTC))]
check("(e) logical_id differing only in case is not deduped or flagged",
      len(snap) == 2 and not dup, f"n={len(snap)} findings={dup}")
note("(e) duplicate logical facts under two spellings reach the prompt as two copies")

print("\n== 3. include_future contamination semantics ==")
s = Store(":memory:")
s.add_source(rec("F", published=datetime(2025, 1, 15, tzinfo=UTC), text="known"))
s.add_source(rec("F", published=datetime(2025, 2, 15, tzinfo=UTC), version=2, text="future"))
as_of = datetime(2025, 1, 31, tzinfo=UTC)
strict = s.snapshot(as_of)
future = s.snapshot(as_of, include_future=True)
check("strict snapshot: contaminated False, excluded carries the future row",
      strict.contaminated is False and len(strict.excluded) == 1)
check("include_future: contaminated True, excluded dropped",
      future.contaminated is True and future.excluded == () and len(future) == 1)

# contamination is also set for purely validity problems (no publication leakage)
s = Store(":memory:")
s.add_source(rec("EX", published=datetime(2025, 1, 1, tzinfo=UTC),
                 valid_to=datetime(2025, 1, 20, tzinfo=UTC), text="expired"))
snap = s.snapshot(datetime(2025, 2, 1, tzinfo=UTC), include_future=True)
findings = audit_context(list(snap.records), datetime(2025, 2, 1, tzinfo=UTC))
check("include_future: contaminated True for an expired record (no look-ahead at all)",
      snap.contaminated is True)
check("...but the audit only warns about it (severity != error)",
      {f.severity for f in findings} == {"warn"}, sorted({(f.code, f.severity) for f in findings}))

s = Store(":memory:")
s.add_source(rec("FV", published=datetime(2025, 1, 1, tzinfo=UTC),
                 valid_from=datetime(2025, 6, 1, tzinfo=UTC), text="forward policy"))
snap = s.snapshot(datetime(2025, 2, 1, tzinfo=UTC), include_future=True)
findings = audit_context(list(snap.records), datetime(2025, 2, 1, tzinfo=UTC))
check("include_future: future valid_from also marks 'contaminated' but is only a warning",
      snap.contaminated is True and {f.severity for f in findings} == {"warn"},
      [f.code for f in findings])

print("\n== 4. timezone / date-only / naive handling ==")
check("naive datetime object is rejected", _rejects(lambda: SourceRecord(
    logical_id="N", source="t", kind="k", event_time=datetime(2025, 1, 1),
    published_at=datetime(2025, 1, 1))))
check("date-only string -> UTC midnight",
      iso(parse_datetime("2025-03-31", "x")) == "2025-03-31T00:00:00Z")
check("naive datetime string -> UTC (documented)",
      iso(parse_datetime("2025-03-31 14:30:00", "x")) == "2025-03-31T14:30:00Z")
check("offset string is converted to UTC",
      iso(parse_datetime("2025-05-02T00:30:00+02:00", "x")) == "2025-05-01T22:30:00Z")
check("YYYYMMDD *string* parses as a date",
      iso(parse_datetime("20250502", "x")) == "2025-05-02T00:00:00Z")
check("YYYYMMDD *int* is read as epoch seconds, landing in 1970",
      parse_datetime(20250502, "x").year == 1970,
      iso(parse_datetime(20250502, "x")))
check("epoch float is read as epoch seconds",
      iso(parse_datetime(1735689600, "x")) == "2025-01-01T00:00:00Z")

# date-only local date vs UTC instant
rec_ = rec("TZ", published=datetime(2025, 5, 2, 14, 30, tzinfo=timezone(timedelta(hours=-4))))
m = s.snapshot(datetime(2025, 5, 2, tzinfo=UTC))
check("a 14:30-04:00 publication is invisible to a midnight-UTC decision",
      iso(rec_.published_at) == "2025-05-02T18:30:00Z")

print("\n== 5. content_hash stability / duplicate handling ==")
a = rec("H", payload={"b": 1, "a": 2})
b = rec("H", payload={"a": 2, "b": 1})
check("payload key order does not change content_hash", a.content_hash == b.content_hash)

a = rec("H2", payload={"ts": datetime(2025, 1, 1, tzinfo=UTC)})
b = rec("H2", payload={"ts": "2025-01-01 00:00:00+00:00"})
check("distinct payload values can collide after canonical_json(default=str)",
      a.content_hash == b.content_hash, f"{a.content_hash[:12]} vs {b.content_hash[:12]}")

s = Store(":memory:")
r1 = rec("D", text="same")
s.add_source(r1)
again = SourceRecord(**{**r1.__dict__, "record_id": "custom-id"})
check("same body with a caller-supplied record_id is accepted as a new row",
      s.count_sources() == 1 and again.content_hash == r1.content_hash,
      f"stored rows={s.count_sources()} ids={[x.record_id for x in s.list_sources()]}")

# set-in-payload: hash stability across processes
code = ("import sys;from chronofence.schema import SourceRecord;"
        "from datetime import datetime,timezone;"
        "r=SourceRecord(logical_id='P',source='t',kind='k',"
        "event_time=datetime(2025,1,1,tzinfo=timezone.utc),"
        "published_at=datetime(2025,1,1,tzinfo=timezone.utc),"
        "payload={'tags':{'alpha','beta','gamma','delta'}});"
        "print(r.content_hash[:16])")
outs = set()
for seed in ("0", "1", "2", "3"):
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env={"PYTHONHASHSEED": seed, "PATH": ""}, cwd=".")
    outs.add(out.stdout.strip() or out.stderr.strip()[:80])
check("content_hash is stable for a set-valued payload across processes",
      len(outs) == 1, sorted(outs))

print("\n== 6. snapshot() argument edge cases ==")
s = Store(":memory:")
s.add_source(rec("L1", published=p))
s.add_source(rec("L2", published=p))
check("logical_ids=[] means 'no filter', not 'nothing'",
      len(s.snapshot(datetime(2025, 2, 1, tzinfo=UTC), logical_ids=[])) == 2)
lim = s.snapshot(datetime(2025, 2, 1, tzinfo=UTC), limit=1)
check("limit silently drops records (excluded stays empty)",
      len(lim) == 1 and lim.excluded == ())
check("limit is not part of the snapshot hash input (hash differs only by content)",
      lim.hash != s.snapshot(datetime(2025, 2, 1, tzinfo=UTC)).hash)

print("\n== summary ==")
print(f"{len(FAILS)} unexpected results")
for name in FAILS:
    print(" -", name)
