"""Probe 3: text-scan boundaries and duplicate-version audit gaps. Read-only."""
from __future__ import annotations

from datetime import datetime, timezone

from chronofence.leakage import audit_context, scan_text_for_future_dates
from chronofence.schema import SourceRecord

UTC = timezone.utc
FAILS: list[str] = []


def check(label, ok, detail=""):
    print(f"[{'ok  ' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail != "" else ""))
    if not ok:
        FAILS.append(label)


def note(label, detail=""):
    print(f"[note] {label}" + (f"  -> {detail}" if detail != "" else ""))


def rec(text, *, published=datetime(2025, 1, 1, tzinfo=UTC), version=1,
        logical_id="T", payload=None):
    return SourceRecord(
        logical_id=logical_id, source="test", kind="news",
        event_time=published, published_at=published, text=text,
        version=version, payload=payload or {},
    )


as_of = datetime(2026, 6, 1, tzinfo=UTC)
print("== text scan ==")
check("ISO date later in the same year is flagged",
      scan_text_for_future_dates("The deal closes on 2026-12-15.", as_of) == ["2026-12-15"])
check("bare year later in the same year is NOT flagged (only strictly later years)",
      scan_text_for_future_dates("The deal closes in December 2026.", as_of) == [],
      scan_text_for_future_dates("The deal closes in December 2026.", as_of))
check("bare year as_of.year+1 is flagged",
      scan_text_for_future_dates("Closing in 2027.", as_of) == ["2027"])
check("bare year as_of.year+3 is NOT flagged (window_years=2)",
      scan_text_for_future_dates("Closing in 2029.", as_of) == [])
check("ISO date as_of.year+3 IS flagged (asymmetry)",
      scan_text_for_future_dates("Closing on 2029-01-01.", as_of) == ["2029-01-01"])
check("year tokens inside an ISO date are double-counted",
      scan_text_for_future_dates("Closing on 2027-05-01.", as_of) == ["2027", "2027-05-01"],
      scan_text_for_future_dates("Closing on 2027-05-01.", as_of))

print("\n== duplicate versions in a hand-built context ==")
a = rec("same text", version=1, logical_id="X")
b = rec("same text", version=2, logical_id="X")
note("content_hash includes version, so identical text under two versions still has 2 hashes",
     f"{a.content_hash[:8]} vs {b.content_hash[:8]}")
findings = [f.code for f in audit_context([a, b], as_of)]
check("two versions with identical text are reported as multiple_versions",
      "multiple_versions" in findings, findings)
note("the `len(hashes) > 1` guard in audit_context can never be False: version is in the hash")
c = rec("different text", version=2, logical_id="X")
findings = [f.code for f in audit_context([a, c], as_of)]
check("two versions with different content are reported", "multiple_versions" in findings)

print("\n== runner path can never emit multiple_versions ==")
note("snapshot() returns exactly one row per logical_id, so audit_context in the runner "
     "only sees multiple versions if a caller builds a ContextBundle by hand")

print("\n== summary ==")
print(f"{len(FAILS)} unexpected results")
for name in FAILS:
    print(" -", name)
