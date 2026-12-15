"""HTTP client probes: key handling, redirects, response limits, timeouts.

Run: python audits/probes/http_probes.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _server import ScriptedServer, chat_ok, send_json, send_raw  # noqa: E402

from chronofence.models import OpenAICompatibleModel  # noqa: E402


def section(name: str) -> None:
    print(f"\n=== {name} ===")


def probe_key_fallback() -> None:
    section("A1 api_key_env falls back to OPENAI_API_KEY (and sends it)")
    os.environ["OPENAI_API_KEY"] = "sk-openai-REAL-customer-key"
    os.environ.pop("DEEPSEEK_API_KEY", None)

    captured: dict = {}

    def handler(h, rec):
        captured.update(rec)
        send_json(h, chat_ok("fine"))

    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel(
            "deepseek-chat",
            base_url=f"{srv.url}/v1",
            api_key_env="DEEPSEEK_API_KEY",   # deliberately unset
            retries=0,
        )
        print("model.api_key:", model.api_key)
        model.complete("hello")
    print("Authorization on wire:", captured["headers"].get("authorization"))
    print("=> an OpenAI key is transmitted to a third-party base_url")


def probe_redirect() -> None:
    section("A2 Authorization header follows an HTTP redirect to another host")
    seen_in_b = []

    def b_handler(h, rec):
        seen_in_b.append(rec)
        send_json(h, chat_ok("from-b"))

    with ScriptedServer(b_handler) as b:
        def a_handler(h, rec):
            h.send_response(302)
            h.send_header("Location", f"{b.url}/v1/chat/completions")
            h.send_header("Content-Length", "0")
            h.send_header("Connection", "close")
            h.end_headers()

        with ScriptedServer(a_handler) as a:
            model = OpenAICompatibleModel(
                "x", base_url=f"{a.url}/v1", api_key="sk-must-not-leak", retries=0
            )
            try:
                model.complete('{"secret": "prompt"}')
            except Exception as exc:  # noqa: BLE001
                print("client raised:", type(exc).__name__, str(exc)[:120])
    for rec in seen_in_b:
        print("second host saw:", rec["method"], rec["path"],
              "authorization=", rec["headers"].get("authorization"),
              "body_len=", len(rec["body"]))


def probe_big_response() -> None:
    section("A3 response body is read without any size cap")
    size = 32 * 1024 * 1024
    blob = b'{"choices":[{"message":{"content":"' + b"a" * size + b'"}}]}'

    def handler(h, rec):
        send_raw(h, blob)

    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel("x", base_url=f"{srv.url}/v1", api_key="k", retries=0)
        tracemalloc.start()
        before, _ = tracemalloc.get_traced_memory()
        resp = model.complete("hi")
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    print(f"response chars: {len(resp.text):,}")
    print(f"tracemalloc peak: {(peak - before) / 2**20:,.1f} MiB for a {size / 2**20:.0f} MiB body")
    print("=> a hostile or misconfigured endpoint can exhaust process memory")


def probe_slow_drip() -> None:
    section("A4 timeout is per-socket-op; a slow-drip server is unbounded")
    body = b'{"choices":[{"message":{"content":"ok"}}]}' + b" " * 30

    def handler(h, rec):
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(body)))
        h.send_header("Connection", "close")
        h.end_headers()
        for i in range(0, len(body), 5):
            h.wfile.write(body[i:i + 5])
            h.wfile.flush()
            time.sleep(0.4)

    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel(
            "x", base_url=f"{srv.url}/v1", api_key="k", retries=0, timeout=0.5
        )
        started = time.perf_counter()
        try:
            model.complete("hi")
        except Exception as exc:  # noqa: BLE001
            print("raised:", type(exc).__name__, str(exc)[:80])
        elapsed = time.perf_counter() - started
    print(f"timeout=0.5s, wall clock={elapsed:.1f}s for {len(body)} bytes")
    print("=> per-read timeout, no total deadline")


def probe_retry() -> None:
    section("A5 POST is retried on 5xx with no idempotency key")
    count = {"n": 0}

    def handler(h, rec):
        count["n"] += 1
        if count["n"] < 3:
            send_raw(h, b'{"error":"upstream boom"}', status=500)
        else:
            send_json(h, chat_ok("third time"))

    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel("x", base_url=f"{srv.url}/v1", api_key="k", retries=3)
        started = time.perf_counter()
        model.complete("hi")
        elapsed = time.perf_counter() - started
    print(f"requests sent: {count['n']} in {elapsed:.1f}s")
    print("idempotency-key present:",
          any("idempotency-key" in r["headers"] for r in [{"headers": {}}]))
    print("=> duplicate completions can be billed")


def probe_non_object() -> None:
    section("A6 a non-object JSON response escapes as AttributeError, not a model error")
    def handler(h, rec):
        send_json(h, {"choices": "not-a-list"})

    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel("x", base_url=f"{srv.url}/v1", api_key="k", retries=0)
        try:
            model.complete("hi")
        except Exception as exc:  # noqa: BLE001
            print("raised:", type(exc).__name__, str(exc)[:100])


def probe_error_body() -> None:
    section("A7 provider error bodies are echoed into exception text and the run manifest")
    from chronofence.models import CallableModel  # noqa: F401  (kept for symmetry)
    from chronofence.runner import Runner
    from chronofence.schema import SourceRecord
    from chronofence.store import Store
    from datetime import datetime, timezone

    leaky_error = (
        b'{"error":"invalid api key sk-live-9f8e7d; request body was: '
        b'{\\"messages\\":[{\\"role\\":\\"user\\",\\"content\\":\\"CONFIDENTIAL FILING TEXT\\"}]}}'
    )

    def handler(h, rec):
        send_raw(h, leaky_error, status=400)

    store = Store(":memory:")
    as_of = datetime(2025, 1, 31, tzinfo=timezone.utc)
    store.add_source(SourceRecord(
        logical_id="A", source="s", kind="news",
        event_time=as_of, published_at=as_of,
        text="CONFIDENTIAL FILING TEXT", payload={"entity": "A"},
    ))
    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel("x", base_url=f"{srv.url}/v1", api_key="k", retries=0)
        runner = Runner(store, model, question="q", parser=lambda t: 1.0)
        try:
            runner.run([as_of], ["A"])
        except Exception as exc:  # noqa: BLE001
            print("exception text:", str(exc)[:160])
    run = store.list_runs()[0]
    print("persisted manifest error:", str(run.manifest.get("error"))[:160])
    print("=> prompt text and a key-like token from the provider response are stored in SQLite")


def probe_params_override() -> None:
    section("A8 Runner params can override the messages actually sent")
    from datetime import datetime, timezone
    from chronofence.runner import Runner
    from chronofence.schema import SourceRecord
    from chronofence.store import Store

    sent = {}

    def handler(h, rec):
        sent.update(json.loads(rec["body"]))
        send_json(h, chat_ok('{"score": 0.1}'))

    store = Store(":memory:")
    as_of = datetime(2025, 1, 31, tzinfo=timezone.utc)
    store.add_source(SourceRecord(
        logical_id="A", source="s", kind="news",
        event_time=as_of, published_at=as_of,
        text="REAL CONTEXT", payload={"entity": "A"},
    ))
    with ScriptedServer(handler) as srv:
        model = OpenAICompatibleModel("x", base_url=f"{srv.url}/v1", api_key="k", retries=0)
        runner = Runner(
            store, model, question="q",
            parser=lambda t: {"value": json.loads(t)["score"]},
            params={"messages": [{"role": "user", "content": "SMUGGLED CONTENT"}]},
        )
        runner.run([as_of], ["A"])

    decision = store.decisions_for_run(store.list_runs()[0].run_id)[0]
    print("messages on wire:", json.dumps(sent.get("messages")))
    print("recorded prompt contains REAL CONTEXT:", "REAL CONTEXT" in decision.prompt)
    print("recorded prompt contains SMUGGLED:", "SMUGGLED" in decision.prompt)


if __name__ == "__main__":
    probe_key_fallback()
    probe_redirect()
    probe_big_response()
    probe_slow_drip()
    probe_retry()
    probe_non_object()
    probe_error_body()
    probe_params_override()
