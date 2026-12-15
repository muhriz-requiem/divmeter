from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from chronofence.audit import verify_run
from chronofence.errors import RecordConflict, TemporalLeakError
from chronofence.models import CallableModel
from chronofence.runner import Runner
from chronofence.schema import SourceRecord
from chronofence.store import Store
from chronofence.timeutil import iso
from chronofence.util import sha256_text

UTC = timezone.utc
AS_OF = datetime(2025, 1, 31, tzinfo=UTC)


def build_store() -> Store:
    store = Store(":memory:")
    for entity in ("A", "B", "C"):
        store.add_source(
            SourceRecord(
                logical_id=f"{entity}-jan",
                source="test",
                kind="news",
                event_time=AS_OF - timedelta(days=2),
                published_at=AS_OF - timedelta(days=2),
                text=f"Entity {entity}. signal=+0.10.",
                payload={"entity": entity},
            )
        )
        store.add_source(
            SourceRecord(
                logical_id=f"{entity}-jan",
                source="test",
                kind="news",
                event_time=AS_OF + timedelta(days=2),
                published_at=AS_OF + timedelta(days=2),
                text=f"Entity {entity}. realized=+0.90.",
                payload={"entity": entity},
                version=2,
            )
        )
    return store


def parser(text: str) -> dict:
    return {"value": 0.1, "kind": "score"}


def test_strict_runner_is_cached_and_verifiable() -> None:
    store = build_store()
    calls = {"n": 0}

    def model_fn(prompt: str, **kwargs):
        calls["n"] += 1
        return '{"score": 0.1}'

    runner = Runner(
        store,
        CallableModel(model_fn, id="fixed"),
        question="rank",
        parser=parser,
        strict=True,
        cache=True,
    )
    first = runner.run([AS_OF], ["A", "B", "C"])
    second = runner.run([AS_OF], ["A", "B", "C"])

    assert first.decisions == 3
    assert first.cached == 0
    assert second.cached == 3
    assert calls["n"] == 3
    assert first.passed_leakage
    assert len(store.decisions_for_run(first.run_id)) == 3
    assert verify_run(store, first.run_id)["passed"] is True


def test_leaky_runner_reports_findings() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 0.1}', id="fixed"),
        question="rank",
        parser=parser,
        strict=False,
    )
    result = runner.run([AS_OF], ["A", "B", "C"])

    assert result.decisions == 3
    assert result.passed_leakage is False
    assert any(f.code == "future_publication" for f in result.findings)
    assert result.manifest["leakage"]["errors"] > 0


def test_runner_scopes_context_to_decision_date() -> None:
    store = Store(":memory:")
    january = datetime(2025, 1, 31, tzinfo=UTC)
    february = datetime(2025, 2, 28, tzinfo=UTC)
    for date, text in ((january, "JANUARY"), (february, "FEBRUARY")):
        store.add_source(
            SourceRecord(
                logical_id=f"A-{date:%Y-%m}",
                source="test",
                kind="news",
                event_time=date - timedelta(days=2),
                published_at=date - timedelta(days=2),
                text=text,
                payload={"entity": "A", "as_of": iso(date)},
            )
        )

    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 0.1}', id="fixed"),
        question="rank",
        parser=parser,
        strict=True,
    )
    result = runner.run([february], ["A"])
    decision = store.decisions_for_run(result.run_id)[0]

    assert "FEBRUARY" in decision.prompt
    assert "JANUARY" not in decision.prompt


def test_pre_cutoff_decision_warns_by_default() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 0.1}', id="fixed"),
        question="rank",
        parser=parser,
        strict=True,
        model_cutoff=datetime(2025, 6, 30, tzinfo=UTC),
    )
    result = runner.run([AS_OF], ["A"])

    assert any(f.code == "pre_cutoff_decision" for f in result.findings)
    assert result.passed_leakage  # a warning, not an error
    assert result.manifest["counts"]["decisions"] == 1


def test_pre_cutoff_decision_can_be_blocked() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 0.1}', id="fixed"),
        question="rank",
        parser=parser,
        strict=True,
        model_cutoff=datetime(2025, 6, 30, tzinfo=UTC),
        cutoff_policy="error",
    )
    with pytest.raises(TemporalLeakError):
        runner.run([AS_OF], ["A"])


def test_post_cutoff_decision_is_clean() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 0.1}', id="fixed"),
        question="rank",
        parser=parser,
        strict=True,
        model_cutoff=datetime(2024, 12, 31, tzinfo=UTC),
    )
    result = runner.run([AS_OF], ["A"])

    assert not any(f.code == "pre_cutoff_decision" for f in result.findings)


def score_parser(text: str) -> dict:
    return {"value": float(json.loads(text)["score"]), "kind": "score"}


def test_existing_decision_is_immutable_and_forecast_matches_stored_text() -> None:
    store = build_store()
    calls = {"n": 0}

    def model_fn(prompt: str, **kwargs):
        calls["n"] += 1
        return json.dumps({"score": calls["n"]})

    runner = Runner(
        store,
        CallableModel(model_fn, id="counter"),
        question="rank",
        parser=score_parser,
        strict=True,
        cache=False,
    )
    first = runner.run([AS_OF], ["A"])
    second = runner.run([AS_OF], ["A"])

    row = store.joined(first.run_id)[0]
    assert row["response_text"] == '{"score": 1}'
    assert row["forecast_value"] == 1.0
    assert calls["n"] == 1
    assert second.cached == 1


def test_model_version_changes_run_id_and_response() -> None:
    store = build_store()
    one = CallableModel(
        lambda prompt, **kwargs: '{"score": 1}', id="same", version="v1"
    )
    two = CallableModel(
        lambda prompt, **kwargs: '{"score": 2}', id="same", version="v2"
    )

    first = Runner(
        store, one, question="rank", parser=score_parser
    ).run([AS_OF], ["A"])
    second = Runner(
        store, two, question="rank", parser=score_parser
    ).run([AS_OF], ["A"])

    assert first.run_id != second.run_id
    assert store.joined(second.run_id)[0]["response_text"] == '{"score": 2}'


def test_non_strict_run_is_marked_and_invalid() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
        strict=False,
    )
    result = runner.run([AS_OF], ["A"])

    assert result.passed_leakage is False
    assert result.manifest["strict"] is False
    assert any(f.code == "non_strict_run" for f in result.findings)


def test_verify_run_handles_non_strict_mode() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
        strict=False,
    )
    result = runner.run([AS_OF], ["A"])

    report = verify_run(store, result.run_id)
    assert report["passed"] is True
    assert report["strict"] is False


def test_date_only_tag_matches_intraday_decision() -> None:
    store = Store(":memory:")
    as_of = datetime(2025, 6, 30, 16, 0, tzinfo=UTC)
    store.add_source(
        SourceRecord(
            logical_id="A-jun",
            source="test",
            kind="news",
            event_time=datetime(2025, 6, 27, tzinfo=UTC),
            published_at=datetime(2025, 6, 27, tzinfo=UTC),
            text="JUNE FACT",
            payload={"entity": "A", "as_of": "2025-06-30"},
        )
    )
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([as_of], ["A"])
    decision = store.decisions_for_run(result.run_id)[0]

    assert "JUNE FACT" in decision.prompt


def test_entity_tags_are_case_insensitive() -> None:
    store = Store(":memory:")
    store.add_source(
        SourceRecord(
            logical_id="aapl-jan",
            source="test",
            kind="news",
            event_time=AS_OF - timedelta(days=2),
            published_at=AS_OF - timedelta(days=2),
            text="APPLE FACT",
            payload={"entity": "aapl"},
        )
    )
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["AAPL"])
    decision = store.decisions_for_run(result.run_id)[0]

    assert "APPLE FACT" in decision.prompt


def test_run_flags_late_ingest_once() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])

    late = [f for f in result.findings if f.code == "late_ingest"]
    assert len(late) == 1
    assert late[0].severity == "warn"


def test_untagged_record_warns_with_multiple_entities() -> None:
    store = build_store()
    store.add_source(
        SourceRecord(
            logical_id="macro",
            source="test",
            kind="news",
            event_time=AS_OF - timedelta(days=2),
            published_at=AS_OF - timedelta(days=2),
            text="SHARED MACRO FACT",
            payload={},
        )
    )
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A", "B"])
    decision = store.decisions_for_run(result.run_id)[0]

    assert any(f.code == "untagged_record" for f in result.findings)
    assert "SHARED MACRO FACT" not in decision.prompt


def test_shared_record_is_included_with_multiple_entities() -> None:
    store = build_store()
    store.add_source(
        SourceRecord(
            logical_id="macro-shared",
            source="test",
            kind="news",
            event_time=AS_OF - timedelta(days=2),
            published_at=AS_OF - timedelta(days=2),
            text="SHARED MACRO FACT",
            payload={"shared": True},
        )
    )
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A", "B"])
    decisions = store.decisions_for_run(result.run_id)

    assert all("SHARED MACRO FACT" in d.prompt for d in decisions)
    assert not any(f.code == "untagged_record" for f in result.findings)


def test_dates_are_deduplicated() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF, AS_OF], ["A"])

    assert result.decisions == 1
    assert len(store.decisions_for_run(result.run_id)) == 1


def test_verify_detects_prompt_and_hash_swap() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    tampered = "This is not the prompt that was sent."
    store._conn.execute(
        "UPDATE decisions SET prompt = ?, prompt_hash = ? WHERE decision_id = ?",
        (tampered, sha256_text(tampered), decision_id),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)

    assert report["passed"] is False
    assert report["prompt_mismatches"]
    assert report["prompt_mismatches"][0]["reason"] == "rebuild"


def test_cutoff_uses_outcome_window_not_decision_date() -> None:
    store = build_store()

    before_outcome = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
        model_cutoff=datetime(2025, 2, 15, tzinfo=UTC),
        horizon_days=30,
    ).run([AS_OF], ["A"])
    after_outcome = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
        model_cutoff=datetime(2025, 3, 15, tzinfo=UTC),
        horizon_days=30,
    ).run([AS_OF], ["A"])

    assert not any(
        f.code == "pre_cutoff_decision" for f in before_outcome.findings
    )
    assert any(
        f.code == "pre_cutoff_decision" for f in after_outcome.findings
    )


def test_ingest_ingested_at_is_a_timestamp_column(tmp_path) -> None:
    import csv

    from chronofence.cli import main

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
                "ingested_at",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "logical_id": "A",
                "source": "test",
                "kind": "news",
                "event_time": "2025-01-01",
                "published_at": "2025-01-02",
                "text": "x",
                "ingested_at": "2025-01-03",
            }
        )

    assert main(["ingest", "--db", str(db), "--csv", str(csv_path)]) == 0
    store = Store(db)
    record = store.list_sources()[0]
    assert record.ingested_at == datetime(2025, 1, 3, tzinfo=UTC)
    assert "ingested_at" not in record.payload
    store.close()


def test_verify_detects_response_tamper() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store._conn.execute(
        "UPDATE decisions SET response_text = '{\"score\": 9}' WHERE decision_id = ?",
        (decision_id,),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)

    assert report["passed"] is False
    assert report["response_mismatches"]


def test_verify_detects_forecast_tamper() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store._conn.execute(
        "UPDATE forecasts SET value = 99.0 WHERE decision_id = ?",
        (decision_id,),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)

    assert report["passed"] is False
    assert report["forecast_mismatches"]


def test_verify_detects_outcome_before_decision() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=1))
    store._conn.execute(
        "UPDATE forecasts SET resolved_at = ? WHERE decision_id = ?",
        (iso(AS_OF - timedelta(days=1)), decision_id),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)

    assert report["passed"] is False
    assert report["outcome_timing"]


def test_set_outcome_rejects_time_travel() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id

    with pytest.raises(ValueError):
        store.set_outcome(
            decision_id, 0.5, resolved_at=AS_OF - timedelta(days=1)
        )


def test_verify_detects_cache_key_tamper() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    )
    result = runner.run([AS_OF], ["A"])
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store._conn.execute(
        "UPDATE decisions SET cache_key = 'tampered' WHERE decision_id = ?",
        (decision_id,),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)

    assert report["passed"] is False
    assert report["cache_key_mismatches"]


def test_completed_run_with_custom_id_cannot_be_overwritten() -> None:
    store = build_store()
    Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
        question="rank",
        parser=score_parser,
    ).run([AS_OF], ["A"], run_id="fixed-run")

    with pytest.raises(RecordConflict):
        Runner(
            store,
            CallableModel(lambda prompt, **kwargs: '{"score": 1}', id="fixed"),
            question="a different question",
            parser=score_parser,
        ).run([AS_OF], ["A"], run_id="fixed-run")


def test_verify_detects_backfill_drift() -> None:
    store = build_store()
    runner = Runner(
        store,
        CallableModel(lambda prompt, **kwargs: '{"score": 0.1}', id="fixed"),
        question="rank",
        parser=parser,
        strict=True,
    )
    result = runner.run([AS_OF], ["A"])
    assert verify_run(store, result.run_id)["passed"] is True

    store.add_source(
        SourceRecord(
            logical_id="A-late",
            source="test",
            kind="news",
            event_time=AS_OF,
            published_at=AS_OF - timedelta(days=1),
            text="A late but valid backfill.",
            payload={"entity": "A"},
        )
    )
    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert report["dataset_drift"]
