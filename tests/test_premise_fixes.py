"""Regression tests for the premise-challenge 0.1.2 fixes."""

from __future__ import annotations

import copy
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import divmeter.cli as cli
from divmeter import SourceRecord, Store
from divmeter.audit import verify_run
from divmeter.connectors.gdelt import GdeltConnector
from divmeter.errors import RecordConflict
from divmeter.evaluate import evaluate_run, permutation_test
from divmeter.models import CallableModel
from divmeter.prompt import ContextBundle
from divmeter.runner import Runner
from divmeter.util import canonical_json

UTC = timezone.utc
AS_OF = datetime(2025, 1, 31, tzinfo=UTC)


def _record(
    logical_id: str,
    *,
    payload: dict | None = None,
    published: datetime | None = None,
    text: str = "signal=1",
    source: str = "test",
    kind: str = "news",
) -> SourceRecord:
    published = published or AS_OF - timedelta(days=2)
    return SourceRecord(
        logical_id=logical_id,
        source=source,
        kind=kind,
        event_time=published,
        published_at=published,
        text=text,
        payload=payload or {},
    )


def _score_parser(text: str) -> dict:
    return {"value": float(json.loads(text)["score"]), "kind": "score"}


def _model(value: str = '{"score": 1}', **kwargs):
    return CallableModel(lambda prompt, **kw: value, id="fixed")


def _run(store: Store, *, run_id: str | None = None, model=None, parser=_score_parser, **kwargs):
    runner = Runner(
        store,
        model or _model(),
        question="rank",
        parser=parser,
        **kwargs,
    )
    return runner, runner.run([AS_OF], ["A"], run_id=run_id)


# --------------------------------------------------------------- verification


def test_outcome_wipe_is_detected() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=1))
    assert verify_run(store, result.run_id)["passed"] is True

    store._conn.execute("DELETE FROM outcome_events WHERE decision_id = ?", (decision_id,))
    store._conn.execute(
        "UPDATE forecasts SET outcome = NULL, resolved_at = NULL WHERE decision_id = ?",
        (decision_id,),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert any("outcome anchor" in item.get("reason", "") for item in report["outcome_mismatches"])


def test_manifest_leakage_edit_is_detected_and_score_unverified() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    store.add_source(
        _record(
            "A-future",
            payload={"entity": "A"},
            published=AS_OF + timedelta(days=2),
            text="future fact",
        )
    )
    _, result = _run(store, strict=False)
    assert verify_run(store, result.run_id)["passed"] is True
    run = store.get_run(result.run_id)
    manifest = copy.deepcopy(dict(run.manifest))
    manifest["leakage"] = {"passed": True, "errors": 0, "warnings": 0, "infos": 0, "codes": {}, "findings": []}
    store._conn.execute(
        "UPDATE runs SET manifest_json = ? WHERE run_id = ?",
        (canonical_json(manifest), result.run_id),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert report["manifest_mismatches"]
    scored = evaluate_run(store, result.run_id, n_permutations=10, power_draws=10)
    assert scored["verification_passed"] is False
    assert scored["verdict"].startswith("unverified run:")


def test_manifest_evidence_removal_is_detected() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store)
    run = store.get_run(result.run_id)
    manifest = copy.deepcopy(dict(run.manifest))
    manifest.pop("ledger", None)
    manifest["snapshot_hashes"] = {}
    store._conn.execute(
        "UPDATE runs SET manifest_json = ? WHERE run_id = ?",
        (canonical_json(manifest), result.run_id),
    )
    store._conn.commit()

    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert report["ledger_checked"] is False
    assert report["ledger_mismatches"]
    assert report["manifest_mismatches"]


def test_legacy_outcome_backfill_still_verifies(tmp_path) -> None:
    path = tmp_path / "cf-legacy-test.sqlite3"
    store = Store(path)
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store, run_id="legacy")
    decision_id = store.decisions_for_run("legacy")[0].decision_id
    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=1))
    store.close()
    raw = sqlite3.connect(path)
    raw.execute("DROP TABLE outcome_events")
    # Simulate a pre-0.1.2 manifest: no outcomes anchor and no manifest hash.
    row = raw.execute("SELECT manifest_json FROM runs WHERE run_id='legacy'").fetchone()
    manifest = json.loads(row[0])
    manifest.pop("outcomes", None)
    raw.execute(
        "UPDATE runs SET manifest_json = ?, manifest_hash = '' WHERE run_id='legacy'",
        (canonical_json(manifest),),
    )
    raw.commit()
    raw.close()

    reopened = Store(path)
    try:
        assert len(reopened.outcome_history(decision_id)) == 1
        assert verify_run(reopened, "legacy")["passed"] is True
    finally:
        reopened.close()


# ------------------------------------------------------------------- scoping


def test_connector_like_scoping_is_consistent() -> None:
    store = Store(":memory:")
    store.add_sources(
        [
            _record(
                "AAPL-10-Q",
                payload={"cik": "0000320193", "ticker": "AAPL", "form": "10-Q"},
                text="AAPL FILING",
                source="sec-edgar",
                kind="filing",
            ),
            _record(
                "gdelt:abc",
                payload={"url": "https://example.com/a", "seendate": "20250130T000000Z"},
                text="NEWS HEADLINE",
                source="gdelt",
            ),
            _record(
                "macro-shared",
                payload={"shared": True},
                text="SHARED MACRO",
                source="fred",
                kind="observation",
            ),
        ]
    )
    snapshot = store.snapshot(AS_OF)
    bundle = ContextBundle.from_snapshot(snapshot, "AAPL")
    assert "AAPL FILING" in bundle.render()
    assert "SHARED MACRO" in bundle.render()
    assert "NEWS HEADLINE" not in bundle.render()

    loose = ContextBundle.from_snapshot(snapshot, "AAPL", allow_untagged=True)
    assert "NEWS HEADLINE" in loose.render()

    cik_bundle = ContextBundle.from_snapshot(snapshot, "320193")
    assert "AAPL FILING" in cik_bundle.render()

    result = Runner(
        store,
        _model(),
        question="rank",
        parser=_score_parser,
    ).run([AS_OF], ["AAPL"])
    decision = store.decisions_for_run(result.run_id)[0]
    assert "AAPL FILING" in decision.prompt
    assert "SHARED MACRO" in decision.prompt
    assert "NEWS HEADLINE" not in decision.prompt
    assert any(f.code == "untagged_record" for f in result.findings)


def test_single_entity_untagged_record_warns_and_drops_by_default() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}, text="A FACT"))
    store.add_source(_record("macro", payload={}, text="UNTAGGED FACT"))
    result = Runner(
        store,
        _model(),
        question="rank",
        parser=_score_parser,
    ).run([AS_OF], ["A"])
    prompt = store.decisions_for_run(result.run_id)[0].prompt
    assert "A FACT" in prompt
    assert "UNTAGGED FACT" not in prompt
    assert any(f.code == "untagged_record" for f in result.findings)

    allowed = Runner(
        store,
        _model(),
        question="rank",
        parser=_score_parser,
        allow_untagged=True,
    ).run([AS_OF], ["B"], run_id="allow")
    prompt_b = store.decisions_for_run("allow")[0].prompt
    assert "UNTAGGED FACT" in prompt_b


# ------------------------------------------------------------- runner/cache


def test_parser_identity_changes_run_id_and_cannot_downgrade_complete() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))

    def parser_one(text: str) -> dict:
        return {"value": 1.0, "kind": "score"}

    def parser_two(text: str) -> dict:
        return {"value": 2.0, "kind": "score"}

    first = Runner(store, _model(), question="rank", parser=parser_one).run([AS_OF], ["A"])
    second = Runner(store, _model(), question="rank", parser=parser_two).run([AS_OF], ["A"])
    assert first.run_id != second.run_id
    assert store.joined(second.run_id)[0]["forecast_value"] == 2.0

    with pytest.raises(RecordConflict):
        Runner(store, _model(), question="rank", parser=parser_two).run(
            [AS_OF], ["A"], run_id=first.run_id
        )
    assert store.get_run(first.run_id).status == "complete"


def test_failed_rerun_does_not_overwrite_complete_manifest(monkeypatch) -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    runner = Runner(store, _model(), question="rank", parser=_score_parser, cache=False)
    first = runner.run([AS_OF], ["A"])
    assert store.get_run(first.run_id).status == "complete"

    def boom(forecast):
        raise RuntimeError("simulated mid-rerun failure")

    monkeypatch.setattr(store, "save_forecast", boom)
    with pytest.raises(RuntimeError):
        runner.run([AS_OF], ["A"])
    run = store.get_run(first.run_id)
    assert run.status == "complete"
    monkeypatch.undo()
    assert verify_run(store, first.run_id)["passed"] is True


def test_default_callable_models_do_not_collide_in_cache() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    one = CallableModel(lambda prompt, **kw: '{"score": 1}')
    two = CallableModel(lambda prompt, **kw: '{"score": -1}')
    assert one.fingerprint() != two.fingerprint()
    Runner(store, one, question="rank", parser=_score_parser).run(
        [AS_OF], ["A"], run_id="r1"
    )
    Runner(store, two, question="rank", parser=_score_parser).run(
        [AS_OF], ["A"], run_id="r2"
    )
    row = store.joined("r2")[0]
    assert row["response_text"] == '{"score": -1}'
    assert row["cached"] == 0


# ------------------------------------------------------- outcomes and stats


def test_outcome_before_horizon_is_rejected() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store, horizon_days=30)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    with pytest.raises(ValueError):
        store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=1))
    assert store.outcome_history(decision_id) == []
    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=30))
    assert verify_run(store, result.run_id)["passed"] is True


def test_score_applies_horizon_timing_caveat() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store, horizon_days=30)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    store.set_outcome(decision_id, 0.5, resolved_at=AS_OF + timedelta(days=30))
    store._conn.execute(
        "UPDATE forecasts SET resolved_at = ? WHERE decision_id = ?",
        ((AS_OF + timedelta(days=1)).isoformat().replace("+00:00", "Z"), decision_id),
    )
    store._conn.commit()

    report = evaluate_run(store, result.run_id, n_permutations=10, power_draws=10)
    assert report["outcome_timing"]
    assert "outcome-timing caveat" in report["verdict"]
    assert report["verification_passed"] is False


def test_small_entity_block_panel_reports_permutation_bound() -> None:
    rows = []
    for date in ("2025-01-31", "2025-02-28"):
        for i in range(5):
            rows.append(
                {
                    "as_of": date,
                    "entity": f"E{i}",
                    "forecast_value": float(i),
                    "outcome": float(i),
                }
            )
    result = permutation_test(
        rows, block="entity", n_permutations=50, seed=1
    )
    assert result["usable"] is True
    assert result["distinct_permutation_bound"] == 120
    assert result["small_panel_warning"]


# -------------------------------------------------------------------- GDELT


class _SameUrlClient:
    def get_json(self, url: str):
        return {
            "articles": [
                {
                    "url": "https://example.com/same",
                    "title": "Same",
                    "seendate": "20250130T120000Z",
                }
            ]
        }


def test_forecast_metadata_refresh_keeps_verification() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store)
    decision_id = store.decisions_for_run(result.run_id)[0].decision_id
    joined = store.joined(result.run_id)[0]
    before_hash = store.stored_manifest_hash(result.run_id)
    assert verify_run(store, result.run_id)["passed"] is True

    from divmeter.schema import ForecastRecord

    refreshed = store.save_forecast(
        ForecastRecord(
            decision_id=decision_id,
            kind=joined["forecast_kind"],
            value=joined["forecast_value"],
            horizon_end=(
                parse_datetime(joined["horizon_end"], "horizon_end")
                if joined["horizon_end"]
                else None
            ),
            meta={"refreshed": True},
        )
    )
    assert refreshed.meta == {"refreshed": True}
    assert store.joined(result.run_id)[0]["forecast_meta_json"] == '{"refreshed":true}'
    report = verify_run(store, result.run_id)
    assert report["passed"] is True, report
    assert store.stored_manifest_hash(result.run_id) != before_hash


def test_run_config_tamper_is_detected() -> None:
    store = Store(":memory:")
    store.add_source(_record("A", payload={"entity": "A"}))
    _, result = _run(store)
    assert verify_run(store, result.run_id)["passed"] is True
    row = store._conn.execute(
        "SELECT config_json FROM runs WHERE run_id = ?", (result.run_id,)
    ).fetchone()
    config = json.loads(row["config_json"])
    config["question"] = "tampered"
    config["entities"] = ["OTHER"]
    store._conn.execute(
        "UPDATE runs SET config_json = ? WHERE run_id = ?",
        (json.dumps(config), result.run_id),
    )
    store._conn.commit()
    report = verify_run(store, result.run_id)
    assert report["passed"] is False
    assert any(
        "runs.config" in item.get("reason", "")
        for item in report["manifest_mismatches"]
    )


def test_gdelt_same_url_across_queries_is_one_record() -> None:
    store = Store(":memory:")
    connector = GdeltConnector(_SameUrlClient())
    first = connector.fetch("apple")
    second = connector.fetch("iphone")
    assert first[0].logical_id == second[0].logical_id
    assert first[0].content_hash == second[0].content_hash
    store.add_sources(first)
    store.add_sources(second)
    assert store.count_sources() == 1


def test_gdelt_cli_two_queries_same_url(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "HttpClient", lambda *a, **k: _SameUrlClient())
    db = tmp_path / "gdelt.sqlite3"
    code = cli.main(
        ["gdelt", "--db", str(db), "--query", "apple", "--query", "iphone"]
    )
    assert code == 0
    store = Store(db)
    assert store.count_sources() == 1
    store.close()
    assert "already stored" in capsys.readouterr().err
