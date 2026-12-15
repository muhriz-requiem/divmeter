from __future__ import annotations

from datetime import datetime, timezone

import pytest

from chronofence.connectors.base import HttpClient
from chronofence.connectors.gdelt import GdeltConnector

UTC = timezone.utc


class FakeClient:
    def __init__(self, payload: object) -> None:
        self.payload = payload
        self.calls: list[str] = []

    def get_json(self, url: str):
        self.calls.append(url)
        return self.payload


def test_build_url_encodes_query_and_date_window() -> None:
    connector = GdeltConnector(FakeClient({}))
    url = connector.build_url(
        "Apple Inc",
        start="2025-01-01",
        end="2025-01-31",
        language="english",
        source_country="US",
    )

    assert "query=Apple+Inc+sourcelang%3Aenglish+sourcecountry%3AUS" in url
    assert "startdatetime=20250101000000" in url
    assert "enddatetime=20250131235959" in url
    assert "maxrecords=250" in url


def test_fetch_maps_seendate_to_published_at() -> None:
    payload = {
        "articles": [
            {
                "url": "https://example.com/a",
                "title": "Apple &amp; Co",
                "seendate": "20250131T120000Z",
                "domain": "example.com",
                "language": "English",
                "sourcecountry": "United States",
            }
        ]
    }
    client = FakeClient(payload)
    connector = GdeltConnector(client)

    records = connector.fetch("Apple", start="2025-01-01", end="2025-01-31")

    assert len(records) == 1
    record = records[0]
    assert record.source == "gdelt"
    assert record.kind == "news"
    assert record.published_at == datetime(2025, 1, 31, 12, 0, tzinfo=UTC)
    assert record.event_time == record.published_at
    assert record.text == "Apple & Co"
    assert record.payload["domain"] == "example.com"
    assert record.logical_id.startswith("gdelt:")


def test_fetch_deduplicates_by_url() -> None:
    article = {
        "url": "https://example.com/a",
        "title": "One",
        "seendate": "20250131T120000Z",
    }
    connector = GdeltConnector(FakeClient({"articles": [article, article]}))

    records = connector.fetch("Apple")

    assert len(records) == 1


def test_fetch_handles_empty_articles() -> None:
    connector = GdeltConnector(FakeClient({"articles": None}))
    assert connector.fetch("Apple") == []


def test_max_records_is_capped() -> None:
    connector = GdeltConnector(FakeClient({}))
    with pytest.raises(ValueError):
        connector.build_url("Apple", max_records=251)
    with pytest.raises(ValueError):
        connector.build_url("Apple", max_records=0)


def test_http_client_can_drop_contact_requirement_for_non_sec_hosts() -> None:
    HttpClient(
        "Chronofence/0.1",
        allowed_hosts=frozenset({"api.gdeltproject.org"}),
        require_contact=False,
    )
    with pytest.raises(ValueError):
        HttpClient("Chronofence/0.1")
