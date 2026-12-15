from __future__ import annotations

from datetime import datetime, timezone

import pytest

from chronofence.connectors.edgar import (
    EdgarConnector,
    _RECENT_KEYS,
    html_to_text,
    normalize_cik,
)
from chronofence.connectors.base import (
    HttpClient,
    _AllowlistRedirectHandler,
    _decode_text,
)

UTC = timezone.utc
CIK = "0000320193"
SUBMISSIONS_URL = f"https://data.sec.gov/submissions/CIK{CIK}.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"


class FakeClient:
    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def get_json(self, url: str):
        self.calls.append(url)
        return self.responses[url]

    def get_text(self, url: str) -> str:
        self.calls.append(url)
        return str(self.responses[url])


def make_container(rows: list[dict[str, object]]) -> dict[str, list[object]]:
    return {
        key: [row.get(key, "") for row in rows]
        for key in _RECENT_KEYS
    }


def make_submissions(
    rows: list[dict[str, object]],
    *,
    files: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "name": "Apple Inc.",
        "filings": {"recent": make_container(rows), "files": files or []},
    }


def row(
    accession: str,
    form: str,
    *,
    filing: str = "2025-05-02",
    report: str = "2025-03-31",
    acceptance: str = "2025-05-02T16:30:00.000Z",
    primary: str = "doc.htm",
) -> dict[str, object]:
    return {
        "accessionNumber": accession,
        "filingDate": filing,
        "reportDate": report,
        "acceptanceDateTime": acceptance,
        "form": form,
        "primaryDocument": primary,
        "primaryDocDescription": form,
        "items": "",
        "isXBRL": 1,
        "isInlineXBRL": 1,
    }


def test_normalize_cik() -> None:
    assert normalize_cik("CIK320193") == "0000320193"
    assert normalize_cik(320193) == "0000320193"
    with pytest.raises(ValueError):
        normalize_cik("not-a-cik")


def test_fetch_filters_forms_and_uses_acceptance_time() -> None:
    rows = [
        row("0000320193-25-000001", "10-Q"),
        row(
            "0000320193-25-000002",
            "10-K",
            filing="2024-11-01",
            report="2024-09-28",
            acceptance="2024-11-01T16:30:00.000Z",
        ),
        row("0000320193-25-000003", "8-K", report="2025-05-01"),
        row("0000320193-25-000004", "4"),
    ]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    records = connector.fetch(CIK, forms=("10-Q", "10-K"))

    assert len(records) == 2
    first = records[0]
    # 16:30 on 2024-11-01 is US Eastern (EDT, UTC-4); SEC's trailing Z is
    # treated conservatively as America/New_York wall time.
    assert first.published_at == datetime(2024, 11, 1, 20, 30, tzinfo=UTC)
    assert first.event_time == datetime(2024, 9, 28, tzinfo=UTC)
    assert first.valid_from == first.event_time
    assert first.payload["published_at_source"] == "acceptance"
    assert first.payload["entity_name"] == "Apple Inc."
    assert first.kind == "10-K"


def test_fetch_falls_back_to_end_of_filing_day() -> None:
    rows = [row("0000320193-25-000010", "10-Q", acceptance="")]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    record = connector.fetch(CIK)[0]

    assert record.published_at == datetime(2025, 5, 3, 5, 0, tzinfo=UTC)
    assert record.payload["published_at_source"] == "filing_date_conservative"


def test_fetch_includes_primary_document_text() -> None:
    doc_url = (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019325000001/doc.htm"
    )
    rows = [row("0000320193-25-000001", "10-Q")]
    client = FakeClient(
        {
            SUBMISSIONS_URL: make_submissions(rows),
            doc_url: "<html><body><h1>Risk Factors</h1>"
            "<script>secret</script><p>Revenue grew.</p></body></html>",
        }
    )
    connector = EdgarConnector(client)

    record = connector.fetch(CIK, include_text=True)[0]

    assert "Risk Factors" in record.text
    assert "Revenue grew." in record.text
    assert "secret" not in record.text
    assert record.payload["text_truncated"] is False


def test_fetch_truncates_text() -> None:
    doc_url = (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019325000001/doc.htm"
    )
    rows = [row("0000320193-25-000001", "10-Q")]
    client = FakeClient(
        {
            SUBMISSIONS_URL: make_submissions(rows),
            doc_url: "<p>" + "x" * 100 + "</p>",
        }
    )
    connector = EdgarConnector(client)

    record = connector.fetch(CIK, include_text=True, max_chars=5)[0]

    assert len(record.text) == 5
    assert record.payload["text_truncated"] is True
    assert record.payload["text_chars"] == 100
    assert record.payload["text_stored_chars"] == 5


def test_fetch_reads_archive_files() -> None:
    recent = row("0000320193-25-000020", "10-Q")
    old = row(
        "0000320193-15-000001",
        "10-K",
        filing="2015-10-01",
        report="2015-09-30",
        acceptance="2015-10-01T16:30:00.000Z",
    )
    archive_name = "CIK0000320193-submissions-001.json"
    archive_url = f"https://data.sec.gov/submissions/{archive_name}"
    submissions = make_submissions(
        [recent], files=[{"name": archive_name, "filingCount": 1}]
    )
    client = FakeClient(
        {
            SUBMISSIONS_URL: submissions,
            archive_url: make_container([old]),
        }
    )
    connector = EdgarConnector(client)

    records = connector.fetch(CIK, include_archive=True, forms=("10-K", "10-Q"))

    assert len(records) == 2
    assert records[0].published_at.year == 2015


def test_archive_file_outside_window_is_not_fetched() -> None:
    recent = row("0000320193-25-000020", "10-Q")
    archive_name = "CIK0000320193-submissions-001.json"
    submissions = make_submissions(
        [recent],
        files=[
            {
                "name": archive_name,
                "filingCount": 1,
                "filingFrom": "1994-01-01",
                "filingTo": "2015-10-07",
            }
        ],
    )
    client = FakeClient({SUBMISSIONS_URL: submissions})
    connector = EdgarConnector(client)

    connector.fetch(CIK, since="2024-01-01", forms=("10-Q",), include_archive=True)

    assert f"https://data.sec.gov/submissions/{archive_name}" not in client.calls


def test_fetch_limit_keeps_earliest_in_ascending_order() -> None:
    rows = [
        row(
            "0000320193-25-000001",
            "10-Q",
            filing="2025-01-02",
            acceptance="2025-01-02T16:30:00.000Z",
        ),
        row(
            "0000320193-25-000002",
            "10-Q",
            filing="2025-02-02",
            acceptance="2025-02-02T16:30:00.000Z",
        ),
        row(
            "0000320193-25-000003",
            "10-Q",
            filing="2025-03-02",
            acceptance="2025-03-02T16:30:00.000Z",
        ),
    ]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    records = connector.fetch(CIK, limit=2)

    assert [r.payload["accession"] for r in records] == [
        "0000320193-25-000001",
        "0000320193-25-000002",
    ]


def test_future_report_date_does_not_delay_availability() -> None:
    rows = [
        row(
            "0000320193-25-000040",
            "DEF 14A",
            filing="2025-01-10",
            report="2025-03-15",
            acceptance="2025-01-10T16:30:00.000Z",
        )
    ]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    record = connector.fetch(CIK, forms=("DEF 14A",))[0]

    assert record.event_time == datetime(2025, 3, 15, tzinfo=UTC)
    assert record.valid_from == datetime(2025, 1, 10, 21, 30, tzinfo=UTC)
    assert record.published_at == record.valid_from


def test_metadata_and_text_versions_coexist() -> None:
    doc_url = (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019325000001/doc.htm"
    )
    rows = [row("0000320193-25-000001", "10-Q")]
    client = FakeClient(
        {
            SUBMISSIONS_URL: make_submissions(rows),
            doc_url: "<p>Full text</p>",
        }
    )
    connector = EdgarConnector(client)
    metadata = connector.fetch(CIK, include_text=False)
    text = connector.fetch(CIK, include_text=True)

    assert metadata[0].version == 1
    assert text[0].version == 2

    from chronofence.store import Store

    store = Store(":memory:")
    store.add_sources(metadata)
    store.add_sources(text)
    snap = store.snapshot(datetime(2025, 6, 1, tzinfo=UTC))
    assert len(snap) == 1
    assert snap.records[0].version == 2
    assert "Full text" in snap.records[0].text


def test_text_fetch_failure_keeps_metadata() -> None:
    doc_url = (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019325000001/doc.htm"
    )

    class FailingTextClient(FakeClient):
        def get_text(self, url: str) -> str:
            raise RuntimeError("boom")

    rows = [row("0000320193-25-000001", "10-Q")]
    client = FailingTextClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    record = connector.fetch(CIK, include_text=True)[0]

    assert record.text == "10-Q"
    assert "boom" in record.payload["text_error"]


def test_form_prefix_matches_10_k405() -> None:
    rows = [row("0000320193-25-000050", "10-K405")]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    assert len(connector.fetch(CIK, forms=("10-K",))) == 1


def test_forms_all_string_means_every_form() -> None:
    rows = [
        row("0000320193-25-000060", "10-Q"),
        row("0000320193-25-000061", "4"),
    ]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    assert len(connector.fetch(CIK, forms="all")) == 2


def test_date_only_until_includes_same_day_filing() -> None:
    rows = [row("0000320193-25-000030", "10-Q", filing="2025-05-02")]
    client = FakeClient({SUBMISSIONS_URL: make_submissions(rows)})
    connector = EdgarConnector(client)

    records = connector.fetch(CIK, until="2025-05-02")

    assert len(records) == 1


def test_ticker_to_cik() -> None:
    client = FakeClient(
        {
            TICKERS_URL: {
                "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}
            }
        }
    )
    connector = EdgarConnector(client)

    assert connector.ticker_to_cik("aapl") == CIK
    with pytest.raises(KeyError):
        connector.ticker_to_cik("NOPE")


def test_html_to_text_strips_scripts_and_hidden_xbrl() -> None:
    text = html_to_text(
        "<script>secret</script>"
        "<ix:header><ix:hidden>junk</ix:hidden></ix:header>"
        '<div style="display:none">hidden</div>'
        "<p>Hello&nbsp;world</p>"
    )
    assert "Hello world" in text
    assert "secret" not in text
    assert "junk" not in text
    assert "hidden" not in text


def test_decode_text_uses_header_or_meta_charset() -> None:
    data = b"<p>\x93quoted\x94</p>"
    assert "\u201cquoted\u201d" in _decode_text(data, "cp1252")
    assert "\ufffd" in _decode_text(data)


def test_redirect_handler_rejects_off_allowlist() -> None:
    handler = _AllowlistRedirectHandler(frozenset({"data.sec.gov"}))
    with pytest.raises(ValueError):
        handler.redirect_request(
            None, None, 302, "Found", {}, "https://evil.example/x"
        )


def test_http_client_rejects_missing_contact_and_bad_urls() -> None:
    with pytest.raises(ValueError):
        HttpClient("Chronofence")
    client = HttpClient("Chronofence/0.1 (research; test@example.com)")
    with pytest.raises(ValueError):
        client.get("http://data.sec.gov/submissions/CIK0000320193.json")
    with pytest.raises(ValueError):
        client.get("https://example.com/data.json")
    with pytest.raises(ValueError):
        HttpClient(
            "Chronofence/0.1 (research; test@example.com)",
            allowed_hosts=frozenset(),
        ).get("https://data.sec.gov/submissions/CIK0000320193.json")
