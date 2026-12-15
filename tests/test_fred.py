from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone

import pytest

from chronofence.connectors.fred import FredConnector
from chronofence.store import Store
from chronofence.timeutil import parse_datetime

UTC = timezone.utc


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls: list[str] = []

    def get_json(self, url: str):
        self.calls.append(url)
        if callable(self.payload):
            return self.payload(url)
        return self.payload


def observations_payload() -> dict:
    return {
        "realtime_start": "2019-01-30",
        "realtime_end": "2019-01-30",
        "observations": [
            {
                "realtime_start": "2019-01-30",
                "realtime_end": "2019-01-30",
                "date": "2018-10-01",
                "value": "100.0",
            },
            {
                "realtime_start": "2019-01-30",
                "realtime_end": "2019-01-30",
                "date": "2019-01-01",
                "value": ".",
            },
        ],
    }


def test_fixture_client_needs_no_key(monkeypatch) -> None:
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    connector = FredConnector(FakeClient(observations_payload()), require_key=False)
    assert connector.fetch("GDP", as_of="2019-01-31")


def test_missing_key_is_rejected(monkeypatch) -> None:
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    with pytest.raises(ValueError):
        FredConnector(FakeClient({}))


def test_vintage_params_and_mapping() -> None:
    client = FakeClient(observations_payload())
    connector = FredConnector(client, api_key="test-key")

    records = connector.fetch(
        "GDP",
        as_of="2019-01-31",
        observation_start="2018-01-01",
        observation_end="2019-01-01",
    )

    assert len(records) == 2
    first = records[0]
    assert first.event_time == datetime(2018, 10, 1, tzinfo=UTC)
    assert first.published_at == datetime(2019, 1, 30, tzinfo=UTC)
    assert first.version == 20190130
    assert first.logical_id == "fred:GDP:2018-10-01"
    assert first.payload["vintage_date"] == "2019-01-30"
    assert first.payload["published_at_basis"] == "vintage_date"
    assert first.payload["value"] == 100.0

    query = urllib.parse.parse_qs(urllib.parse.urlparse(client.calls[0]).query)
    assert query["realtime_start"] == ["2019-01-31"]
    assert query["realtime_end"] == ["2019-01-31"]
    assert query["observation_start"] == ["2018-01-01"]
    assert query["observation_end"] == ["2019-01-01"]
    assert query["file_type"] == ["json"]


def test_explicit_as_of_uses_vintage_date_without_lag() -> None:
    connector = FredConnector(FakeClient(observations_payload()), require_key=False)
    first = connector.fetch(
        "GDP", as_of="2019-01-31", vintage_lag_days=1, vintage_lag_hours=5
    )[0]
    assert first.published_at == datetime(2019, 1, 30, tzinfo=UTC)
    assert first.payload["published_at_basis"] == "vintage_date"


def test_latest_as_of_uses_the_conservative_lag() -> None:
    connector = FredConnector(FakeClient(observations_payload()), require_key=False)
    first = connector.fetch("GDP", as_of=None)[0]
    assert first.published_at == datetime(2019, 1, 31, 5, tzinfo=UTC)
    assert first.payload["published_at_basis"] == "vintage_date_plus_lag"


def test_same_day_realtime_start_is_included_at_its_as_of(tmp_path) -> None:
    payload = observations_payload()
    for observation in payload["observations"]:
        observation["realtime_start"] = "2019-01-31"
    connector = FredConnector(FakeClient(payload), require_key=False)
    records = connector.fetch("GDP", as_of="2019-01-31")
    assert all(
        record.published_at == datetime(2019, 1, 31, tzinfo=UTC)
        for record in records
    )

    store = Store(tmp_path / "fred.sqlite3")
    store.add_sources(records)
    snap = store.snapshot(parse_datetime("2019-01-31"))
    assert len(snap.records) == 2
    store.close()


def test_missing_value_is_stored_as_missing() -> None:
    connector = FredConnector(FakeClient(observations_payload()), require_key=False)
    records = connector.fetch("GDP", as_of="2019-01-31")
    missing = records[1]
    assert missing.payload["value"] is None
    assert "missing" in missing.text


def test_transformed_series_has_distinct_logical_id() -> None:
    connector = FredConnector(FakeClient(observations_payload()), require_key=False)
    raw = connector.fetch("GDP", as_of="2019-01-31")[0]
    pct = connector.fetch("GDP", as_of="2019-01-31", units="pch")[0]
    assert raw.logical_id == "fred:GDP:2018-10-01"
    assert pct.logical_id.startswith("fred:GDP:2018-10-01:pch:")
    assert raw.logical_id != pct.logical_id


def test_release_dates_can_target_one_release() -> None:
    client = FakeClient({"release_dates": [{"release_id": 53}]})
    connector = FredConnector(client, require_key=False)
    connector.release_dates(release_id=53)
    assert "/release/dates?" in client.calls[0]
    assert "release_id=53" in client.calls[0]
    assert "order_by" not in client.calls[0]


def test_multiple_series_and_partial_failure() -> None:
    def payload(url: str):
        if "series_id=BAD" in url:
            raise RuntimeError("boom")
        return observations_payload()

    connector = FredConnector(FakeClient(payload), require_key=False)
    records = connector.fetch(["BAD", "GDP"], as_of="2019-01-31")

    assert records
    assert all(record.payload["series_id"] == "GDP" for record in records)
    assert len(connector.last_errors) == 1
    assert "boom" in connector.last_errors[0]["error"]


def test_limit_and_type_validation() -> None:
    connector = FredConnector(FakeClient({}), require_key=False)
    with pytest.raises(ValueError):
        connector.observations("GDP", limit=0)
    with pytest.raises(ValueError):
        connector.observations("GDP", output_type=5)


def test_api_key_is_redacted_from_errors() -> None:
    class FailingClient:
        def get_json(self, url: str):
            raise RuntimeError(f"failed at {url}")

    connector = FredConnector(FailingClient(), api_key="super-secret-key")
    with pytest.raises(RuntimeError) as exc:
        connector.observations("GDP", as_of="2019-01-31")
    assert "super-secret-key" not in str(exc.value)
    assert "***" in str(exc.value)


def test_vintages() -> None:
    client = FakeClient({"vintage_dates": ["2019-01-30", "2019-02-28"]})
    connector = FredConnector(client, require_key=False)
    assert connector.vintages("GDP") == ["2019-01-30", "2019-02-28"]


def test_release_dates_limit_depends_on_mode() -> None:
    connector = FredConnector(
        FakeClient({"release_dates": []}), require_key=False
    )
    with pytest.raises(ValueError):
        connector.release_dates(limit=1001)
    assert connector.release_dates(release_id=53, limit=1001) == []


def test_release_dates() -> None:
    client = FakeClient(
        {"release_dates": [{"release_id": 53, "date": "2019-01-30"}]}
    )
    connector = FredConnector(client, require_key=False)
    assert connector.release_dates()[0]["release_id"] == 53
