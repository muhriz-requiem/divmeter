"""Store probes: concurrency, WAL/at-rest, read-only, partial writes.

Run: python audits/probes/store_probes.py
"""

from __future__ import annotations

import multiprocessing as mp
import os
import stat
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chronofence.models import CallableModel  # noqa: E402
from chronofence.runner import Runner  # noqa: E402
from chronofence.schema import SourceRecord  # noqa: E402
from chronofence.store import Store  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="cf-store-"))
UTC = timezone.utc


def section(name: str) -> None:
    print(f"\n=== {name} ===")


def rec(i: int, prefix: str = "R") -> SourceRecord:
    return SourceRecord(
        logical_id=f"{prefix}-{i}", source="s", kind="news",
        event_time=datetime(2025, 1, 1, tzinfo=UTC),
        published_at=datetime(2025, 1, 2, tzinfo=UTC),
        text=f"text {i}", payload={"entity": f"E{i % 3}"},
    )


def paths_and_readonly() -> None:
    section("E1 Store() cannot open a directory or a read-only file")
    try:
        Store(WORK)
    except Exception as exc:  # noqa: BLE001
        print("directory:", type(exc).__name__, str(exc)[:90])

    db = WORK / "ro.sqlite3"
    st = Store(db)
    st.add_source(rec(1))
    st.close()
    os.chmod(db, stat.S_IREAD)
    try:
        st = Store(db)
        print("read-only opened, sources:", st.count_sources())
        st.close()
    except Exception as exc:  # noqa: BLE001
        print("read-only:", type(exc).__name__, str(exc)[:120])
        print("=> a verifier cannot open an evidence copy mounted read-only")
    os.chmod(db, stat.S_IWRITE)


def wal_plaintext() -> None:
    section("E2 prompts, responses and cached text are plaintext at rest (main db and -wal)")
    db = WORK / "secret.sqlite3"
    st = Store(db)
    st.add_source(rec(1))
    st.cache_put("k1", model="m", prompt_hash="h", params={},
                 response_text="TOP-SECRET-RESPONSE-7f3a")
    st.log("event", {"note": "TOP-SECRET-LOG-91bc"})
    wal = Path(str(db) + "-wal")
    print("journal_mode:", st._conn.execute("PRAGMA journal_mode").fetchone()[0])
    print("wal exists while open:", wal.exists(), "bytes:", wal.stat().st_size if wal.exists() else 0)
    blob = db.read_bytes() + (wal.read_bytes() if wal.exists() else b"")
    for token in ("TOP-SECRET-RESPONSE-7f3a", "TOP-SECRET-LOG-91bc"):
        print(token, "found in db+wal:", token.encode() in blob)
    st.close()
    blob = db.read_bytes() + (wal.read_bytes() if wal.exists() else b"")
    print("after close, secret still in main db:", b"TOP-SECRET-RESPONSE-7f3a" in blob)
    print("=> no encryption; -wal is a second plaintext copy while the store is open")


def threads() -> None:
    section("E3 one Store instance is not usable from another thread")
    st = Store(":memory:")
    st.add_source(rec(1))
    errors: list[tuple[str, str]] = []

    def work() -> None:
        try:
            st.count_sources()
        except Exception as exc:  # noqa: BLE001
            errors.append((type(exc).__name__, str(exc)[:120]))

    t = threading.Thread(target=work)
    t.start()
    t.join()
    print("cross-thread access:", errors or "ok")
    print("=> no lock, no check_same_thread=False, no documented thread model")
    st.close()


def _writer(args: tuple[str, int]) -> tuple[int, str | None]:
    path, wid = args
    try:
        st = Store(path)
        st.add_sources([rec(wid * 1000 + i, prefix=f"P{wid}") for i in range(150)])
        st.close()
        return wid, None
    except Exception as exc:  # noqa: BLE001
        return wid, f"{type(exc).__name__}: {exc}"


def concurrency() -> None:
    section("E4 concurrent writers across processes (busy_timeout=5000)")
    db = WORK / "conc.sqlite3"
    Store(db).close()
    started = time.perf_counter()
    with mp.Pool(6) as pool:
        results = pool.map(_writer, [(str(db), w) for w in range(6)])
    elapsed = time.perf_counter() - started
    failures = [(w, e) for w, e in results if e]
    print(f"6 processes x 150 rows in {elapsed:.1f}s; failures: {len(failures)}")
    for item in failures[:3]:
        print("  ", item)
    st = Store(db)
    print("rows:", st.count_sources(), "expected 900")
    st.close()


def partial_write() -> None:
    section("E5 decision and forecast are separate transactions")
    st = Store(":memory:")
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    for i in range(3):
        st.add_source(rec(i))
    original = st.save_forecast
    state = {"n": 0}

    def flaky(forecast):
        state["n"] += 1
        if state["n"] == 2:
            raise RuntimeError("crash between decision and forecast")
        return original(forecast)

    st.save_forecast = flaky  # type: ignore[method-assign]
    runner = Runner(st, CallableModel(lambda p, **k: '{"score": 1}', id="m"),
                    question="q", parser=lambda t: {"value": 1.0})
    try:
        runner.run([as_of], ["E0", "E1", "E2"])
    except RuntimeError as exc:
        print("run raised:", exc)
    joined = st.joined(st.list_runs()[0].run_id)
    print("decision rows:", len(joined),
          "rows without forecast:", sum(1 for r in joined if r["forecast_value"] is None))
    print("=> a crash leaves a decision with no forecast; scoring silently drops the row")
    st.close()


def limit_zero() -> None:
    section("E6 snapshot(limit=0) returns everything")
    st = Store(":memory:")
    st.add_sources([rec(i) for i in range(10)])
    as_of = datetime(2025, 2, 1, tzinfo=UTC)
    print("limit=None:", len(st.snapshot(as_of)),
          "limit=0:", len(st.snapshot(as_of, limit=0)),
          "limit=3:", len(st.snapshot(as_of, limit=3)))
    st.close()


if __name__ == "__main__":
    print("work dir:", WORK)
    paths_and_readonly()
    wal_plaintext()
    threads()
    concurrency()
    partial_write()
    limit_zero()
