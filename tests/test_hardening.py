"""Regression tests for the reliability hardening pass."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import chronofence.cli as cli
from chronofence.audit import verify_run
from chronofence.errors import RecordConflict
from chronofence.evaluate import evaluate_run
from chronofence.leakage import scan_text_for_future_dates
from chronofence.models import CallableModel
from chronofence.prompt import ContextBundle
from chronofence.runner import Runner
from chronofence.schema import SourceRecord, forecast_hash_for
from chronofence.store import Store
from chronofence.timeutil import iso

UTC = timezone.utc
AS_OF = datetime(2025, 1, 31, tzinfo=UTC)


def _record(
    logical_id: str,
    *,
    entity: str | None = None,
    published: datetime | None = None,
    text: str = "signal=1",
    as_of_tag: str | None = None,
) -> SourceRecord:
    published = published or AS_OF - timedelta(days=2)
    payload: dict[str, object] = {}
    if entity is not None:
        payload["entity"] = entity
    if as_of_tag is not None:
        payload["as_of"] = as_of_tag
    return SourceRecord(
        logical_id=logical_id,
        source="test",
        kind="news",
        event_time=published,
        published_at=published,
        text=text,
        payload=payload,
    )


def _score_parser(text: str) -> dict:
    return {"value": float(json.loads(text)["score"]), "kind": "score"}


def _run(store: Store, model_value: str = '{"score": 1}', **kwargs):
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kw: model_value, id="fixed"),
        question="rank",
        parser=kwargs.pop("parser", _score_parser),
        **kwargs,
    )
    return runner, runner.run([AS_OF], ["A"])


# ------------------------------------------------------------------- scoping


def test_context_bundle_from_snapshot_filters_other_entities() -> None:
    store = Store(":memory:")
    store.add_sources(
        [
            _record("A-news", entity="A", text="A FACT"),
            _record("B-news", entity="B", text="B FACT"),
        ]
    )
    snapshot = store.snapshot(AS_OF)

    bundle = ContextBundle.from_snapshot(snapshot, "A")

    assert [r.logical_id for r in bundle.records] == ["A-news"]
    assert "A FACT" in bundle.render()
    assert "B FACT" not in bundle.render()


def test_context_bundle_from_snapshot_filters_other_dates() -> None:
    store = Store(":memory:")
    store.add_sources(
        [
            _record("A-jan", entity="A", text="JAN", as_of_tag="2025-01-31"),
            _record("A-feb", entity="A", text="FEB", as_of_tag="2025-02-28"),
        ]
    )
    february = datetime(2025, 2, 28, tzinfo=UTC)
    bundle = ContextBundle.from_snapshot(store.snapshot(february), "A")

    assert [r.logical_id for r in bundle.records] == ["A-feb"]
    assert "FEB" in bundle.render()
    assert "JAN" not in bundle.render()


# ----------------------------------------------------------------- integrity


def test_forecast_body_is_immutable() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    from chronofence.schema import ForecastRecord

    with pytest.raises(RecordConflict):
        store.save_forecast(
            ForecastRecord(decision_id=decision_id, kind="score", value=99.0)
        )
    row = store.joined(result.run_id)[0]
    assert row["forecast_value"] == 1.0
    assert verify_run(store, result.run_id)["passed"] is True


def test_rerun_preserves_outcomes_and_verifies() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    runner, first = _run(store)
    decision_id = store.decisions_for_run(first.run_id)[0].decision_id
    resolved = AS_OF + timedelta(days=1)
    store.set_outcome(decision_id, 0.5, resolved_at=resolved)

    _, second = _run(store)

    row = store.joined(first.run_id)[0]
    assert second.cached == 1
    assert row["outcome"] == 0.5
    assert row["resolved_at"] == iso(resolved)
    assert verify_run(store, first.run_id)["passed"] is True


def test_outcome_revisions_are_appended_and_verifiable() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id

    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=1))
    store.set_outcome(decision_id, 0.75, resolved_at=AS_OF + timedelta(days=2))

    history = store.outcome_history(decision_id)
    assert [event["outcome"] for event in history] == [0.5, 0.75]
    assert history[0]["previous_hash"] == ""
    assert history[1]["previous_hash"] == history[0]["event_hash"]
    report = verify_run(store, result.run_id)
    assert report["passed"] is True
    assert len(report["outcome_revisions"]) == 1


def test_outcome_tamper_is_detected() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=1))
    store._conn.execute(
        "UPDATE forecasts SET outcome = 0.9 WHERE decision_id = ?", (decision_id,)
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert report["outcome_mismatches"]


def test_non_finite_outcome_is_rejected() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    with pytest.raises(ValueError):
        store.set_outcome(decision_id, float("nan"))


def test_ledger_detects_coordinated_forecast_and_hash_tamper() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    forged_hash = forecast_hash_for(decision_id, "score", 99.0, None)
    store._conn.execute(
        "UPDATE forecasts SET value = 99.0, forecast_hash = ? WHERE decision_id = ?",
        (forged_hash, decision_id),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert report["ledger_checked"] is True
    assert report["ledger_mismatches"]
    assert not report["forecast_mismatches"]


# ----------------------------------------------------------------- parsing


def test_unparsed_response_is_flagged_and_counted() -> None:
    store = Store(":memory:")
    store.add_source(_record("A-jan", entity="A"))
    _, result = _run(store, model_value="this is not json")

    assert result.decisions == 1
    assert result.manifest["counts"]["unparsed"] == 1
    assert any(f.code == "unparsed_forecast" for f in result.findings)
    row = store.joined(result.run_id)[0]
    assert row["forecast_value"] is None
    assert row["response_text"] == "this is not json"
    report = evaluate_run(store, result.run_id, n_permutations=10, power_draws=10)
    assert report["unparsed_forecasts"] == 1
    assert report["verdict"].startswith("unparsed-output caveat")
    assert verify_run(store, result.run_id)["passed"] is True


# ------------------------------------------------------- text scan / CLI


def test_named_and_slash_future_dates_are_found() -> None:
    as_of = datetime(2026, 12, 14, tzinfo=UTC)
    tokens = scan_text_for_future_dates(
        "The deal closes December 25, 2026, and the review is due 2027/03/01.",
        as_of,
    )
    assert "December 25, 2026" in tokens
    assert "2027/03/01" in tokens
    past = scan_text_for_future_dates("Filed March 3, 2025.", as_of)
    assert past == []


class _FakeGdeltClient:
    def get_json(self, url: str):
        return {
            "articles": [
                {
                    "url": "https://example.com/a",
                    "title": "A",
                    "seendate": "20250101T000000Z",
                },
                {
                    "url": "https://example.com/b",
                    "title": "B",
                    "seendate": "20250102T000000Z",
                },
            ]
        }


def test_gdelt_cli_warns_and_exits_1_when_cap_is_hit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "HttpClient", lambda *a, **k: _FakeGdeltClient())
    db = tmp_path / "gdelt.sqlite3"
    code = cli.main(
        [
            "gdelt",
            "--db",
            str(db),
            "--query",
            "test",
            "--max",
            "2",
        ]
    )
    assert code == 1
    assert "may be truncated" in capsys.readouterr().err


class _FakeEdgarConnector:
    last_errors = []

    def __init__(self, *args, **kwargs) -> None:
        pass

    def fetch(self, value, **kwargs):
        return [
            SourceRecord(
                logical_id="AAPL-10-K-2024",
                source="edgar",
                kind="filing",
                event_time=datetime(2024, 9, 30, tzinfo=UTC),
                published_at=datetime(2024, 11, 1, tzinfo=UTC),
                text="",
                payload={"text_error": "fetch failed"},
            )
        ]


def test_edgar_cli_exits_1_on_partial_text_errors(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "HttpClient", lambda *a, **k: object())
    monkeypatch.setattr(cli, "EdgarConnector", _FakeEdgarConnector)
    db = tmp_path / "edgar.sqlite3"
    code = cli.main(
        [
            "edgar",
            "--db",
            str(db),
            "--cik",
            "0000320193",
            "--user-agent",
            "test test@example.com",
        ]
    )
    assert code == 1
    assert "could not fetch text" in capsys.readouterr().err
