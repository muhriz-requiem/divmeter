from __future__ import annotations

from datetime import datetime, timedelta, timezone

from chronofence.leakage import (
    ERROR,
    audit_context,
    cutoff_contrast,
    leakage_report,
    prompt_perturbation,
    scan_text_for_future_dates,
)
from chronofence.schema import SourceRecord

UTC = timezone.utc


def record(
    *,
    published: datetime,
    text: str = "",
    version: int = 1,
    logical_id: str = "A",
    ingested_at: datetime | None = None,
) -> SourceRecord:
    return SourceRecord(
        logical_id=logical_id,
        source="test",
        kind="news",
        event_time=published,
        published_at=published,
        text=text,
        version=version,
        ingested_at=ingested_at,
    )


def test_future_publication_is_an_error() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    future = record(published=datetime(2025, 2, 2, tzinfo=UTC))
    findings = audit_context([future], as_of)
    assert any(f.code == "future_publication" and f.severity == ERROR for f in findings)


def test_available_record_is_clean() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    past = record(published=datetime(2025, 1, 10, tzinfo=UTC), text="signal=0.1")
    findings = audit_context([past], as_of)
    assert not any(f.severity == ERROR for f in findings)


def test_future_year_in_text_is_flagged() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    tokens = scan_text_for_future_dates("Guidance for 2027 remains unchanged.", as_of)
    assert "2027" in tokens


def test_prompt_perturbation_removes_future_sentences() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    item = record(
        published=datetime(2025, 1, 10, tzinfo=UTC),
        text="Revenue rose. In 2027 the company expects a merger.",
    )
    report = prompt_perturbation([item], as_of)
    assert report.changed_records == 1
    assert report.removed_chars > 0


def test_cutoff_contrast_flags_pre_cutoff_advantage() -> None:
    rows = []
    for date in ("2025-01-31", "2025-02-28"):
        for i in range(5):
            rows.append(
                {
                    "as_of": date,
                    "forecast_value": float(i),
                    "outcome": float(i),
                }
            )
    for date in ("2025-04-30", "2025-05-31"):
        for i in range(5):
            rows.append(
                {
                    "as_of": date,
                    "forecast_value": float(i),
                    "outcome": float(4 - i),
                }
            )
    result = cutoff_contrast(rows, datetime(2025, 3, 15, tzinfo=UTC))
    assert result["suspect"] is True
    assert result["pre"]["mean"] > 0.9
    assert result["post"]["mean"] < -0.9


def test_cutoff_boundary_is_in_pre_bucket() -> None:
    rows = []
    for date in ("2025-01-01", "2025-01-05"):
        for i in range(6):
            rows.append(
                {
                    "as_of": date,
                    "forecast_value": float(i),
                    "outcome": float(i),
                }
            )
    result = cutoff_contrast(
        rows, datetime(2025, 1, 1, tzinfo=UTC), min_n=5
    )
    assert result["pre"]["dates"] == 1
    assert result["post"]["dates"] == 1


def test_future_year_has_no_window_cap() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    assert "2035" in scan_text_for_future_dates("The plan runs to 2035.", as_of)


def test_future_year_inside_iso_date_is_not_duplicated() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    tokens = scan_text_for_future_dates("The deal closes 2027-05-01.", as_of)
    assert tokens == ["2027-05-01"]


def test_multiple_versions_are_flagged_even_with_same_text() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    one = record(published=datetime(2025, 1, 10, tzinfo=UTC), text="same", version=1)
    two = record(published=datetime(2025, 1, 20, tzinfo=UTC), text="same", version=2)
    findings = audit_context([one, two], as_of)
    assert any(f.code == "multiple_versions" for f in findings)


def test_case_only_logical_id_variants_are_flagged() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    one = record(
        published=datetime(2025, 1, 10, tzinfo=UTC),
        text="one",
        logical_id="CASE",
    )
    two = record(
        published=datetime(2025, 1, 10, tzinfo=UTC),
        text="two",
        logical_id="case",
    )
    findings = audit_context([one, two], as_of)
    assert any(f.code == "duplicate_logical_id" for f in findings)


def test_leakage_report_counts() -> None:
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    findings = audit_context(
        [record(published=datetime(2025, 2, 2, tzinfo=UTC))], as_of
    )
    report = leakage_report(findings)
    assert report["passed"] is False
    assert report["errors"] >= 1  # future publication is the hard boundary
    assert report["warnings"] >= 1  # future validity is a warning
