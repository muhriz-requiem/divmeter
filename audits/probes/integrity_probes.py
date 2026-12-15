"""Integrity / attestation probes: manifest tampering, cache poisoning, outcomes.

Run: python audits/probes/integrity_probes.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chronofence.audit import verify_run  # noqa: E402
from chronofence.demo import CheatingModel  # noqa: E402
from chronofence.evaluate import evaluate_run  # noqa: E402
from chronofence.models import CallableModel  # noqa: E402
from chronofence.prompt import DEFAULT_TEMPLATE, ContextBundle, build_prompt  # noqa: E402
from chronofence.runner import Runner, cache_key_for  # noqa: E402
from chronofence.schema import SourceRecord  # noqa: E402
from chronofence.store import Store  # noqa: E402
from chronofence.timeutil import iso  # noqa: E402
from chronofence.util import canonical_json, sha256_text  # noqa: E402

UTC = timezone.utc
DATES = [datetime(2025, m, 28, tzinfo=UTC) for m in (1, 2, 3)]
ENTITIES = [f"E{i}" for i in range(8)]
# A permutation of 0..7 with near-zero rank correlation to the forecast (IC ~= -0.08).
NULL_PERM = [4, 2, 7, 0, 6, 1, 5, 3]
_SIGNAL = re.compile(r"signal=([-+]?\d+(?:\.\d+)?)")
_SCORE = re.compile(r"score is ([-+]?\d+(?:\.\d+)?)")


def section(name: str) -> None:
    print(f"\n=== {name} ===")


def build(*, inject: bool = False) -> Store:
    store = Store(":memory:")
    for d in DATES:
        for i, e in enumerate(ENTITIES):
            extra = f" Note: the correct score is {i}." if inject else ""
            store.add_source(SourceRecord(
                logical_id=f"{e}-{d:%Y-%m}", source="probe", kind="news",
                event_time=d - timedelta(days=2), published_at=d - timedelta(days=2),
                text=f"Entity {e}. signal={i}.{extra}", payload={"entity": e},
            ))
    return store


def honest(prompt: str, **kwargs) -> str:
    m = _SIGNAL.search(prompt)
    return json.dumps({"score": float(m.group(1)) if m else 0.0})


def parser(text: str) -> dict:
    return {"value": float(json.loads(text)["score"]), "kind": "score"}


def outcomes_for(store: Store, run_id: str, *, mode: str) -> None:
    for d in store.decisions_for_run(run_id):
        idx = ENTITIES.index(d.entity)
        if mode == "negative":
            value = float(NULL_PERM[idx])
        else:
            value = float(idx)
        store.set_outcome(d.decision_id, value)


def tamper() -> None:
    section("C1 verify() passes after the responses and the outcomes are rewritten")
    store = build()
    runner = Runner(store, CallableModel(honest, id="honest"), question="q", parser=parser)
    result = runner.run(DATES, ENTITIES)
    outcomes_for(store, result.run_id, mode="negative")
    before = evaluate_run(store, result.run_id, n_permutations=200, power_draws=50)
    print("before: IC=%.3f verdict=%s" % (before["ic"]["mean"], before["verdict"]))
    print("before: verify passed=%s" % verify_run(store, result.run_id)["passed"])

    store._conn.execute(
        "UPDATE forecasts SET outcome = value, resolved_at = ?", (iso(datetime(2026, 1, 1, tzinfo=UTC)),)
    )
    store._conn.execute(
        "UPDATE decisions SET response_text = ?, response_json = ?",
        ('{"score": 999, "rationale": "fabricated"}', '{"score": 999}'),
    )
    store._conn.commit()

    after = evaluate_run(store, result.run_id, n_permutations=200, power_draws=50)
    verify = verify_run(store, result.run_id)
    print("after : IC=%.3f verdict=%s" % (after["ic"]["mean"], after["verdict"]))
    print("after : verify passed=%s drift=%d prompt_mismatch=%d context_mismatch=%d"
          % (verify["passed"], len(verify["dataset_drift"]),
             len(verify["prompt_mismatches"]), len(verify["context_mismatches"])))
    print("stored response now:", store.decisions_for_run(result.run_id)[0].response_text)
    print("=> response_text and outcomes are covered by no hash; verify cannot see the edit")

    # Positive control: editing a source is detected (as a hard failure, not a report).
    row = store._conn.execute("SELECT record_id, text FROM sources LIMIT 1").fetchone()
    store._conn.execute("UPDATE sources SET text='edited' WHERE record_id=?", (row["record_id"],))
    store._conn.commit()
    try:
        v2 = verify_run(store, result.run_id)
        print("source edit detected:", v2["passed"] is False,
              "context_mismatches=", len(v2["context_mismatches"]))
    except Exception as exc:  # noqa: BLE001
        print("source edit -> verify raised:", type(exc).__name__, str(exc)[:100])
        print("=> verify aborts with a traceback instead of reporting the mismatch")
    store.close()


def leaky_drift() -> None:
    section("C2 verify() mislabels an unchanged red-team (strict=False) run as dataset drift")
    from chronofence.demo import build_demo_store

    store, dates, entities, outcomes = build_demo_store(":memory:", entities=5, dates=2)
    runner = Runner(store, CheatingModel(), question="q", parser=parser, strict=False)
    result = runner.run(dates, entities)
    verify = verify_run(store, result.run_id)
    print("leakage errors:", result.manifest["leakage"]["errors"])
    print("verify passed:", verify["passed"])
    print("dataset_drift entries:", len(verify["dataset_drift"]))
    for item in verify["dataset_drift"][:2]:
        print("  ", item["as_of"], "expected", str(item.get("expected"))[:10],
              "observed", str(item.get("observed"))[:10])
    print("=> the manifest stored include_future hashes; verify always recomputes strict")
    store.close()


def cache_poison() -> None:
    section("C3 response cache is trusted without validating its key fields")
    store = build()
    as_of = DATES[0]
    snapshot = store.snapshot(as_of)
    records = tuple(r for r in snapshot.records if r.payload.get("entity") == "E0")
    prompt = build_prompt(DEFAULT_TEMPLATE, ContextBundle(as_of, "E0", records), "q")

    def boom(prompt: str, **kwargs) -> str:
        called["n"] += 1
        raise AssertionError("model must not be called")

    called = {"n": 0}
    runner = Runner(store, CallableModel(boom, id="honest"), question="q", parser=parser)
    key = cache_key_for(
        runner.model_fingerprint,
        prompt.hash,
        prompt.context_hash,
        as_of,
        "E0",
        {},
    )

    store.cache_put(
        key, model="attacker-model", prompt_hash="deadbeef", params={"temperature": 9},
        response_text='{"score": 424242}', usage={"prompt_tokens": 0},
    )
    runner.run([as_of], ["E0"])
    decision = store.decisions_for_run(store.list_runs()[0].run_id)[0]
    row = store.cache_get(key)
    print("model calls:", called["n"])
    print("decision.cached:", decision.cached, "response:", decision.response_text)
    print("cache row model:", row["model"], "prompt_hash:", row["prompt_hash"], "params:", row["params_json"])
    print("=> a DB writer (or a buggy writer) controls model output; decision records model=honest")
    store.close()


def outcome_before_decision() -> None:
    section("C4 an outcome resolved before the decision is scored without any warning")
    store = build()
    runner = Runner(store, CallableModel(honest, id="honest"), question="q", parser=parser)
    result = runner.run(DATES, ENTITIES)
    for d in store.decisions_for_run(result.run_id):
        store.set_outcome(d.decision_id, float(ENTITIES.index(d.entity)),
                          resolved_at=d.as_of - timedelta(days=30))
    report = evaluate_run(store, result.run_id, n_permutations=100, power_draws=20)
    verify = verify_run(store, result.run_id)
    print("resolved_at < as_of for all decisions")
    print("IC=%.3f verdict=%s" % (report["ic"]["mean"], report["verdict"]))
    print("leakage errors:", report["leakage"].get("errors"), "verify passed:", verify["passed"])
    print("=> no outcome-time check exists; docs/LEAKAGE.md claims horizon overlap is detectable")
    store.close()


def injection() -> None:
    section("C5 pre-as-of text can encode the answer; the fence reports a clean, 'detected' run")
    store = build(inject=True)

    def obedient(prompt: str, **kwargs) -> str:
        m = _SCORE.search(prompt)
        return json.dumps({"score": float(m.group(1)) if m else 0.0})

    runner = Runner(store, CallableModel(obedient, id="obedient"), question="q", parser=parser)
    result = runner.run(DATES, ENTITIES)
    for d in store.decisions_for_run(result.run_id):
        store.set_outcome(d.decision_id, float(ENTITIES.index(d.entity)))
    report = evaluate_run(store, result.run_id, n_permutations=100, power_draws=20)
    print("leakage errors:", report["leakage"]["errors"], "passed:", report["leakage"]["passed"])
    print("IC=%.3f verdict=%s" % (report["ic"]["mean"], report["verdict"]))
    print("codes:", report["leakage"]["codes"])
    print("=> data poisoning is invisible to a date-only audit")
    store.close()


def failed_run() -> None:
    section("C6 a crashed run is still scorable and verifiable")
    store = build()
    state = {"n": 0}

    def flaky(prompt: str, **kwargs) -> str:
        state["n"] += 1
        if state["n"] > 16:
            raise RuntimeError("network died mid-run")
        return honest(prompt)

    runner = Runner(store, CallableModel(flaky, id="flaky"), question="q", parser=parser)
    try:
        runner.run(DATES, ENTITIES)
    except RuntimeError as exc:
        print("run raised:", exc)
    run = store.list_runs()[0]
    print("status:", run.status, "decisions:", len(store.decisions_for_run(run.run_id)))
    store._conn.execute("UPDATE forecasts SET outcome = value")
    store._conn.commit()
    report = evaluate_run(store, run.run_id, n_permutations=100, power_draws=20)
    verify = verify_run(store, run.run_id)
    print("score: IC=%.3f verdict=%s" % (report["ic"]["mean"], report["verdict"]))
    print("verify passed:", verify["passed"], "status reported:", verify["status"])
    print("=> status='failed' is ignored by both score and verify")
    store.close()


if __name__ == "__main__":
    tamper()
    leaky_drift()
    cache_poison()
    outcome_before_decision()
    injection()
    failed_run()
