"""Fence regression probe: does a strict snapshot honor valid_from / valid_to?

Run: python audits/probes/temporal_regression.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from chronofence.leakage import audit_context, leakage_report  # noqa: E402
from chronofence.schema import SourceRecord  # noqa: E402
from chronofence.store import Store  # noqa: E402

UTC = timezone.utc
AS_OF = datetime(2025, 7, 1, tzinfo=UTC)


def rec(logical_id: str, *, valid_from=None, valid_to=None, version=1, text="x"):
    return SourceRecord(
        logical_id=logical_id,
        source="probe",
        kind="news",
        event_time=datetime(2025, 1, 1, tzinfo=UTC),
        published_at=datetime(2025, 1, 1, tzinfo=UTC),
        text=text,
        payload={"entity": "A"},
        version=version,
        valid_from=valid_from,
        valid_to=valid_to,
    )


def main() -> None:
    store = Store(":memory:")
    store.add_source(rec("EXPIRED", valid_to=datetime(2025, 6, 1, tzinfo=UTC)))
    store.add_source(rec("ANNOUNCED", valid_from=datetime(2025, 12, 1, tzinfo=UTC)))

    snap = store.snapshot(AS_OF)
    print("as_of:", AS_OF.isoformat())
    print("records in strict snapshot:", [r.logical_id for r in snap.records])
    print("available_at(as_of):", {r.logical_id: r.available_at(AS_OF) for r in snap.records})
    print("excluded:", [r.logical_id for r in snap.excluded])

    findings = audit_context(snap.records, AS_OF)
    report = leakage_report(findings)
    print("findings:", [(f.code, f.severity) for f in findings])
    print("leakage passed:", report["passed"], "errors:", report["errors"], "warnings:", report["warnings"])
    print("=> strict mode should not include a record whose valid window excludes as_of")


if __name__ == "__main__":
    main()
