from __future__ import annotations

import csv

import chronofence.cli as cli
from chronofence.cli import main
from chronofence.store import Store


class FakeFredClient:
    """Stand-in for HttpClient; no network, deterministic payload."""

    def __init__(self, fail_series: set[str] | None = None) -> None:
        self.fail_series = fail_series or set()
        self.calls: list[str] = []

    def get_json(self, url: str):
        self.calls.append(url)
        if any(f"series_id={series}" in url for series in self.fail_series):
            raise RuntimeError("boom")
        return {
            "observations": [
                {
                    "realtime_start": "2019-01-30",
                    "realtime_end": "2019-01-31",
                    "date": "2018-10-01",
                    "value": "100.0",
                }
            ]
        }


def test_init_and_runs(tmp_path) -> None:
    db = tmp_path / "test.sqlite3"
    assert main(["init", "--db", str(db)]) == 0
    assert main(["runs", "--db", str(db)]) == 0
    assert db.exists()


def test_ingest_csv(tmp_path) -> None:
    db = tmp_path / "test.sqlite3"
    csv_path = tmp_path / "records.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "logical_id",
                "source",
                "kind",
                "event_time",
                "published_at",
                "text",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "logical_id": "A-2025-01",
                "source": "test",
                "kind": "news",
                "event_time": "2025-01-20",
                "published_at": "2025-01-20",
                "text": "signal=0.1",
            }
        )

    assert main(["ingest", "--db", str(db), "--csv", str(csv_path)]) == 0
    store = Store(db)
    assert store.count_sources() == 1
    store.close()


def test_ingest_maps_ticker_to_entity(tmp_path) -> None:
    db = tmp_path / "test.sqlite3"
    csv_path = tmp_path / "records.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "logical_id",
                "source",
                "kind",
                "event_time",
                "published_at",
                "text",
                "ticker",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "logical_id": "AAPL-2025-01",
                "source": "test",
                "kind": "news",
                "event_time": "2025-01-20",
                "published_at": "2025-01-20",
                "text": "signal=0.1",
                "ticker": "AAPL",
            }
        )

    assert main(["ingest", "--db", str(db), "--csv", str(csv_path)]) == 0
    store = Store(db)
    record = store.list_sources()[0]
    assert record.payload["entity"] == "AAPL"
    store.close()


def test_fred_cli_success_exits_0(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "HttpClient", lambda *a, **k: FakeFredClient())
    db = tmp_path / "fred.sqlite3"
    code = main(
        [
            "fred",
            "--db",
            str(db),
            "--series",
            "GDP",
            "--as-of",
            "2019-01-31",
            "--api-key",
            "x",
        ]
    )
    assert code == 0
    store = Store(db)
    assert store.count_sources() == 1
    store.close()


def test_fred_cli_partial_error_exits_1(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        cli, "HttpClient", lambda *a, **k: FakeFredClient({"BAD"})
    )
    db = tmp_path / "fred.sqlite3"
    code = main(
        [
            "fred",
            "--db",
            str(db),
            "--series",
            "BAD,GDP",
            "--as-of",
            "2019-01-31",
            "--api-key",
            "x",
        ]
    )
    assert code == 1
    assert "1 series/observation error" in capsys.readouterr().err


def test_fred_cli_without_key_exits_2(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    db = tmp_path / "fred.sqlite3"
    code = main(["fred", "--db", str(db), "--series", "GDP"])
    assert code == 2
    assert "FRED_API_KEY is not set" in capsys.readouterr().err


def test_fred_cli_empty_series_exits_2(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "HttpClient", lambda *a, **k: FakeFredClient())
    db = tmp_path / "fred.sqlite3"
    code = main(
        ["fred", "--db", str(db), "--series", " , ", "--api-key", "x"]
    )
    assert code == 2
    assert "at least one series" in capsys.readouterr().err
