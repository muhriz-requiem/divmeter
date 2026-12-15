"""Ingest / CSV / SQL probes.

Run: python audits/probes/input_probes.py
"""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chronofence.store import Store  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="cf-input-"))
UTC = timezone.utc


def sh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "chronofence", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )


def report(label: str, proc: subprocess.CompletedProcess) -> None:
    tail = [ln for ln in (proc.stderr or "").strip().splitlines() if ln.strip()]
    print(f"\n--- {label}")
    print(f"exit: {proc.returncode}")
    print("stdout:", (proc.stdout or "").strip()[:200])
    print("stderr tail:", " | ".join(tail[-3:])[:400])


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def cli_cases() -> None:
    db = WORK / "cli.sqlite3"
    good = WORK / "good.csv"
    write_csv(good, ["logical_id", "event_time", "published_at", "text"], [
        {"logical_id": "A", "event_time": "2025-01-01", "published_at": "2025-01-01", "text": "x"},
    ])
    report("B0 happy path", sh("ingest", "--db", str(db), "--csv", str(good)))

    missing = WORK / "missing.csv"
    report("B1 missing file (db still created?)",
           sh("ingest", "--db", str(WORK / "made-on-error.sqlite3"), "--csv", str(missing)))
    print("db created on failure:", (WORK / "made-on-error.sqlite3").exists())

    bad_cols = WORK / "badcols.csv"
    write_csv(bad_cols, ["logical_id", "event_time"], [
        {"logical_id": "A", "event_time": "2025-01-01"},
    ])
    report("B2 missing required columns", sh("ingest", "--db", str(db), "--csv", str(bad_cols)))

    payload_str = WORK / "payload-str.csv"
    write_csv(payload_str, ["logical_id", "event_time", "published_at", "payload", "extra"], [
        {"logical_id": "B", "event_time": "2025-01-01", "published_at": "2025-01-01",
         "payload": '"a string"', "extra": "x"},
    ])
    report("B3 payload is a JSON string + extra column",
           sh("ingest", "--db", str(WORK / "payload.sqlite3"), "--csv", str(payload_str)))

    dup = WORK / "dupes.csv"
    write_csv(dup, ["logical_id", "event_time", "published_at", "text"], [
        {"logical_id": "C", "event_time": "2025-01-01", "published_at": "2025-01-01", "text": "one"},
        {"logical_id": "C", "event_time": "2025-01-01", "published_at": "2025-01-01", "text": "two"},
    ])
    dupdb = WORK / "dupes.sqlite3"
    report("B4 duplicate (logical_id, version) in one batch", sh("ingest", "--db", str(dupdb), "--csv", str(dup)))
    st = Store(dupdb)
    print("rows after failed batch:", st.count_sources(), "(atomic rollback)")
    st.close()

    bom = WORK / "bom.csv"
    bom.write_bytes(("\ufeff" + good.read_text(encoding="utf-8")).encode("utf-8"))
    report("B5 UTF-8 BOM input", sh("ingest", "--db", str(WORK / "bom.sqlite3"), "--csv", str(bom)))

    badver = WORK / "badver.csv"
    write_csv(badver, ["logical_id", "event_time", "published_at", "version"], [
        {"logical_id": "D", "event_time": "2025-01-01", "published_at": "2025-01-01", "version": "1.5"},
    ])
    report("B6 non-integer version", sh("ingest", "--db", str(db), "--csv", str(badver)))

    report("B7 score a run that does not exist",
           sh("score", "--db", str(db), "--run-id", "nope"))
    report("B8 verify a run that does not exist",
           sh("verify", "--db", str(db), "--run-id", "nope"))
    report("B9 init over a non-SQLite file", sh("init", "--db", str(good)))


def sqli() -> None:
    print("\n--- B10 SQL injection attempts are parameterized")
    store = Store(":memory:")
    as_of = datetime(2025, 1, 31, tzinfo=UTC)
    from chronofence.schema import SourceRecord
    store.add_source(SourceRecord(
        logical_id="A", source="s", kind="news",
        event_time=as_of, published_at=as_of, text="x", payload={"entity": "A"},
    ))
    payloads = [
        "x' OR 1=1 --",
        "'; DROP TABLE sources; --",
        "A' UNION SELECT * FROM sources --",
        "%' OR logical_id LIKE '%",
    ]
    for p in payloads:
        snap = store.snapshot(as_of, logical_ids=[p])
        listed = store.list_sources(p)
        print(f"{p!r}: snapshot={len(snap)} list={len(listed)}")
    print("table intact:", store.count_sources() == 1)
    print("normal filter works:", len(store.snapshot(as_of, logical_ids=["A"])) == 1)
    store.close()


def huge() -> None:
    print("\n--- B11 large CSV: whole-file buffering and full-table snapshot scan")
    path = WORK / "big.csv"
    n = 100_000
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["logical_id", "event_time", "published_at", "text", "entity"])
        for i in range(n):
            w.writerow([f"L{i}", "2025-01-01", "2025-01-01", f"signal={i}", f"E{i%40}"])
    print(f"csv size: {path.stat().st_size / 2**20:.1f} MiB, rows: {n:,}")

    db = WORK / "big.sqlite3"
    tracemalloc.start()
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "chronofence", "ingest", "--db", str(db), "--csv", str(path)],
        cwd=ROOT, capture_output=True, text=True, timeout=900,
    )
    elapsed = time.perf_counter() - started
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"ingest exit={proc.returncode} wall={elapsed:.1f}s (child process; tracemalloc only sees parent)")

    store = Store(db)
    print("rows:", store.count_sources())
    tracemalloc.start()
    started = time.perf_counter()
    snap = store.snapshot(datetime(2025, 2, 1, tzinfo=UTC), limit=5)
    elapsed = time.perf_counter() - started
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"snapshot(limit=5): {len(snap)} records, {elapsed:.2f}s, peak {peak / 2**20:.1f} MiB")
    print("=> limit is applied after every row is materialized; cost scales with table size")
    store.close()


if __name__ == "__main__":
    print("work dir:", WORK)
    cli_cases()
    sqli()
    huge()
