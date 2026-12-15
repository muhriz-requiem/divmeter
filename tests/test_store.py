from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from chronofence import RecordConflict, SchemaError, SourceRecord, Store
from chronofence.leakage import audit_context

UTC = timezone.utc


def record(
    logical_id: str = "A-2025-01",
    *,
    published: str = "2025-01-15",
    version: int = 1,
    text: str = "signal=0.1",
    valid_from: str | None = None,
    valid_to: str | None = None,
) -> SourceRecord:
    published_at = datetime.fromisoformat(published).replace(tzinfo=UTC)
    return SourceRecord(
        logical_id=logical_id,
        source="test",
        kind="news",
        event_time=published_at,
        published_at=published_at,
        text=text,
        payload={"entity": "A"},
        version=version,
        valid_from=datetime.fromisoformat(valid_from).replace(tzinfo=UTC)
        if valid_from
        else None,
        valid_to=datetime.fromisoformat(valid_to).replace(tzinfo=UTC)
        if valid_to
        else None,
    )


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(SchemaError):
        SourceRecord(
            logical_id="A",
            source="test",
            kind="news",
            event_time=datetime(2025, 1, 1),
            published_at=datetime(2025, 1, 1),
        )


def test_snapshot_excludes_future_publication() -> None:
    store = Store(":memory:")
    store.add_source(record(published="2025-01-15"))
    store.add_source(record(published="2025-02-15", version=2, text="future"))
    as_of = datetime(2025, 1, 31, tzinfo=UTC)

    snapshot = store.snapshot(as_of)

    assert len(snapshot) == 1
    assert snapshot.records[0].text == "signal=0.1"
    assert len(snapshot.excluded) == 1
    assert snapshot.excluded[0].version == 2


def test_revision_becomes_visible_after_publication() -> None:
    store = Store(":memory:")
    store.add_source(record(published="2025-01-15", text="original"))
    store.add_source(record(published="2025-02-15", version=2, text="restated"))

    january = store.snapshot(datetime(2025, 1, 31, tzinfo=UTC))
    march = store.snapshot(datetime(2025, 3, 31, tzinfo=UTC))

    assert january.records[0].text == "original"
    assert march.records[0].text == "restated"


def test_expired_record_is_included_and_flagged() -> None:
    store = Store(":memory:")
    store.add_source(record(published="2025-01-01", valid_to="2025-01-20"))

    inside = store.snapshot(datetime(2025, 1, 10, tzinfo=UTC))
    after = store.snapshot(datetime(2025, 1, 25, tzinfo=UTC))

    assert len(inside) == 1
    assert len(after) == 1  # the latest known fact is stale, not unknowable
    findings = audit_context(
        list(after.records), datetime(2025, 1, 25, tzinfo=UTC)
    )
    assert any(f.code == "expired_record" for f in findings)


def test_duplicate_version_with_different_content_is_a_conflict() -> None:
    store = Store(":memory:")
    store.add_source(record(text="first"))
    with pytest.raises(RecordConflict):
        store.add_source(record(text="second"))


def test_snapshot_hash_is_order_independent() -> None:
    a = record("A", text="a")
    b = record("B", text="b")
    store_one = Store(":memory:")
    store_one.add_sources([a, b])
    store_two = Store(":memory:")
    store_two.add_sources([b, a])
    as_of = datetime(2025, 2, 1, tzinfo=UTC)

    assert store_one.snapshot(as_of).hash == store_two.snapshot(as_of).hash


def test_expired_revision_does_not_resurrect_original() -> None:
    store = Store(":memory:")
    store.add_source(
        record(
            published="2025-05-02",
            text="original=100",
            valid_from="2025-03-31",
        )
    )
    store.add_source(
        record(
            published="2026-02-14",
            version=2,
            text="restated=80",
            valid_from="2025-03-31",
            valid_to="2025-12-31",
        )
    )

    snapshot = store.snapshot(datetime(2026, 6, 1, tzinfo=UTC))

    assert len(snapshot) == 1
    assert snapshot.records[0].version == 2
    assert snapshot.records[0].text == "restated=80"
    findings = audit_context(
        list(snapshot.records), datetime(2026, 6, 1, tzinfo=UTC)
    )
    assert any(f.code == "expired_record" for f in findings)


def test_future_effective_revision_is_visible_when_announced() -> None:
    store = Store(":memory:")
    store.add_source(
        record(
            published="2025-01-02",
            text="current",
            valid_from="2025-01-01",
        )
    )
    store.add_source(
        record(
            published="2025-06-01",
            version=2,
            text="effective-july",
            valid_from="2025-07-01",
        )
    )

    snapshot = store.snapshot(datetime(2025, 6, 15, tzinfo=UTC))

    assert len(snapshot) == 1
    assert snapshot.records[0].text == "effective-july"
    findings = audit_context(
        list(snapshot.records), datetime(2025, 6, 15, tzinfo=UTC)
    )
    assert any(f.code == "future_valid_from" for f in findings)


def test_empty_filter_returns_empty_snapshot() -> None:
    store = Store(":memory:")
    store.add_source(record())
    snapshot = store.snapshot(
        datetime(2025, 2, 1, tzinfo=UTC), logical_ids=[]
    )
    assert len(snapshot) == 0


def test_snapshot_hash_includes_excluded_records() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    one = Store(":memory:")
    one.add_source(record(published="2025-01-15", text="known"))
    two = Store(":memory:")
    two.add_source(record(published="2025-01-15", text="known"))
    two.add_source(record(published="2025-02-15", version=2, text="future"))

    assert one.snapshot(as_of).hash != two.snapshot(as_of).hash


def test_include_future_marks_snapshot_contaminated() -> None:
    store = Store(":memory:")
    store.add_source(record(published="2025-01-15", text="known"))
    store.add_source(record(published="2025-02-15", version=2, text="future"))
    as_of = datetime(2025, 1, 31, tzinfo=UTC)

    snapshot = store.snapshot(as_of, include_future=True)

    assert snapshot.contaminated is True
    assert snapshot.records[0].text == "future"
