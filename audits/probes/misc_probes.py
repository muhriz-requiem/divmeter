"""Misc probes: model adapter call semantics, run-id reuse, parsing, terminal output.

Run: python audits/probes/misc_probes.py
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chronofence.audit import verify_run  # noqa: E402
from chronofence.evaluate import evaluate_run  # noqa: E402
from chronofence.leakage import audit_context, format_leakage_report, leakage_report  # noqa: E402
from chronofence.models import CallableModel, parse_score  # noqa: E402
from chronofence.runner import Runner  # noqa: E402
from chronofence.schema import SourceRecord  # noqa: E402
from chronofence.store import Store  # noqa: E402
from chronofence.timeutil import parse_datetime  # noqa: E402

UTC = timezone.utc
D = datetime(2025, 1, 31, tzinfo=UTC)


def section(name: str) -> None:
    print(f"\n=== {name} ===")


def callable_double_call() -> None:
    section("F1 CallableModel retries the function on any TypeError")
    calls = {"n": 0}

    def fn(prompt: str, **kwargs) -> str:
        calls["n"] += 1
        raise TypeError("bug inside the user's function")

    try:
        CallableModel(fn).complete("hi", system="s")
    except TypeError as exc:
        print("raised:", exc)
    print("function invocations:", calls["n"])
    print("=> a real TypeError is misread as 'function does not accept system'")


def run_id_reuse() -> None:
    section("F2 an explicit run_id silently overwrites a previous run's manifest and mixes rows")
    store = Store(":memory:")
    for e in ("A", "B", "C"):
        store.add_source(SourceRecord(
            logical_id=e, source="s", kind="news", event_time=D, published_at=D,
            text=f"signal=1", payload={"entity": e},
        ))
    model = CallableModel(lambda p, **k: '{"score": 1}', id="m")
    parser = lambda t: {"value": 1.0}  # noqa: E731
    first = Runner(store, model, question="first", parser=parser).run([D], ["A", "B"], run_id="shared")
    second = Runner(store, model, question="different", parser=parser).run([D], ["C"], run_id="shared")
    run = store.get_run("shared")
    rows = store.joined("shared")
    verify = verify_run(store, "shared")
    print("decisions in table:", len(rows), "manifest counts:", run.manifest["counts"])
    print("manifest question:", run.config["question"], "entities:", run.config["entities"])
    print("score rows:", evaluate_run(store, "shared", n_permutations=10, power_draws=5)["rows"])
    print("verify passed:", verify["passed"])
    print("=> the second run's manifest attests to 1 decision while 3 exist under the id")
    store.close()


def epoch_parse() -> None:
    section("F3 parse_datetime escapes SchemaError for large/odd epochs")
    for value in (True, 10**30, -10**18):
        try:
            print(repr(value), "->", parse_datetime(value, "event_time").isoformat())
        except Exception as exc:  # noqa: BLE001
            print(repr(value), "->", type(exc).__name__, str(exc)[:70])


def terminal_injection() -> None:
    section("F4 ingested logical_id reaches the audit report verbatim (ANSI/markdown injection)")
    tricky = SourceRecord(
        logical_id="EVIL\x1b[2J\x1b]0;pwned\x07| injected |",
        source="s", kind="news",
        event_time=D, published_at=datetime(2025, 2, 2, tzinfo=UTC),
        text="x",
    )
    report = leakage_report(audit_context([tricky], D))
    out = format_leakage_report(report)
    print("raw escape present in output:", "\x1b" in out)
    line = [ln for ln in out.splitlines() if "EVIL" in ln][0]
    print("rendered repr:", repr(line[:110]))
    print("=> format_leakage_report escapes '|' in the message but not control characters")


def unvalidated_filters() -> None:
    section("F5 a bad filters mapping leaves a 'running' run behind")
    store = Store(":memory:")
    store.add_source(SourceRecord(
        logical_id="A", source="s", kind="news", event_time=D, published_at=D,
        text="x", payload={"entity": "A"},
    ))
    runner = Runner(store, CallableModel(lambda p, **k: "{}", id="m"),
                    question="q", parser=lambda t: 1.0)
    try:
        runner.run([D], ["A"], filters={"bogus": ["x"]})
    except TypeError as exc:
        print("raised:", str(exc)[:90])
    run = store.list_runs()[0]
    print("status:", run.status, "manifest keys:", sorted(run.manifest))
    print("=> the failed run remains in `runs` with an empty manifest")
    store.close()


def parse_score_types() -> None:
    section("F6 parse_score raises TypeError (not ValueError) on a non-numeric value")
    try:
        parse_score('{"score": [1, 2]}')
    except Exception as exc:  # noqa: BLE001
        print("raised:", type(exc).__name__, str(exc)[:70])


def sdist_contents() -> None:
    section("F7 sdist file list omits docs/, examples/, CHANGELOG and CITATION")
    sources = (ROOT / "chronofence.egg-info" / "SOURCES.txt").read_text(encoding="utf-8")
    for name in ("docs/", "examples/", "CHANGELOG", "CITATION", "tests/"):
        print(f"{name:12} in sdist:", name in sources)


if __name__ == "__main__":
    callable_double_call()
    run_id_reuse()
    epoch_parse()
    terminal_injection()
    unvalidated_filters()
    parse_score_types()
    sdist_contents()
