"""CLI and demo-safety probes.

Run: python audits/probes/cli_demo_probes.py
"""

from __future__ import annotations

import gc
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chronofence.schema import SourceRecord  # noqa: E402
from chronofence.store import Store  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="cf-cli-"))
UTC = timezone.utc


def sh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "chronofence", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )


def tail(proc: subprocess.CompletedProcess) -> str:
    lines = [ln for ln in (proc.stderr or "").strip().splitlines() if ln.strip()]
    return " | ".join(lines[-2:])[:300]


def section(name: str) -> None:
    print(f"\n=== {name} ===")


def research_db(path: Path, n: int = 5) -> None:
    store = Store(path)
    for i in range(n):
        store.add_source(SourceRecord(
            logical_id=f"REAL-{i}", source="sec-edgar", kind="10-Q",
            event_time=datetime(2025, 1, 31, tzinfo=UTC),
            published_at=datetime(2025, 2, 2, tzinfo=UTC),
            text=f"confidential research record {i}", payload={"entity": f"E{i}"},
        ))
    store.close()


def demo_force() -> None:
    section("D1 demo --force deletes a real research store without asking or checking")
    path = WORK / "research.sqlite3"
    research_db(path)
    probe = Store(path)
    before = probe.count_sources()
    probe.close()
    proc = sh("demo", "--db", str(path), "--force", "--quiet")
    after = Store(path)
    print(f"before: {before} sources; demo exit={proc.returncode}")
    print(f"after : {after.count_sources()} sources; runs={[r.run_id for r in after.list_runs()]}")
    after.close()
    print("=> the original records are gone; nothing identified the file as a demo store")

    section("D2 demo --force deletes a file that is not a database at all")
    victim = WORK / "notes.txt"
    victim.write_text("thesis draft, 40 pages", encoding="utf-8")
    proc = sh("demo", "--db", str(victim), "--force", "--quiet")
    head = victim.read_bytes()[:16] if victim.exists() else b""
    print("exit:", proc.returncode, "file exists:", victim.exists(),
          "size:", victim.stat().st_size if victim.exists() else 0,
          "now sqlite:", head == b"SQLite format 3\x00")

    section("D3 demo without --force refuses (exit 2, message)")
    proc = sh("demo", "--db", str(path), "--quiet")
    print("exit:", proc.returncode, "|", tail(proc))

    section("D4 demo --force while another process holds the database open")
    locked = WORK / "locked.sqlite3"
    research_db(locked)
    holder = Store(locked)
    proc = sh("demo", "--db", str(locked), "--force", "--quiet")
    print("exit:", proc.returncode, "|", tail(proc))
    holder.close()


def cli_edges() -> None:
    section("D5 demo database for scoring")
    db = WORK / "demo.sqlite3"
    proc = sh("demo", "--db", str(db), "--quiet")
    print("demo exit:", proc.returncode)

    section("D6 score --permutations 0 / negative")
    for args in (["0"], ["-1"]):
        proc = sh("score", "--db", str(db), "--run-id", "demo-honest",
                  "--permutations", args[0], "--power-draws", "10")
        out = proc.stdout
        p = [ln for ln in out.splitlines() if "Permutation p" in ln or "Verdict" in ln]
        print(f"permutations={args[0]} exit={proc.returncode} |", " / ".join(p))

    section("D7 score --power-draws 0")
    proc = sh("score", "--db", str(db), "--run-id", "demo-honest",
              "--permutations", "10", "--power-draws", "0")
    print("exit:", proc.returncode, "|", tail(proc))

    section("D8 verify the red-team run in the demo database")
    proc = sh("verify", "--db", str(db), "--run-id", "demo-cheater-leaky")
    lines = [ln for ln in proc.stdout.splitlines() if "Passed" in ln or "Dataset drift" in ln]
    print("exit:", proc.returncode, "|", " / ".join(lines))

    section("D9 audit a run whose manifest is empty (crashed before manifest write)")
    empty = WORK / "empty.sqlite3"
    st = Store(empty)
    st._conn.execute(
        "INSERT INTO runs (run_id, created_at, status, config_json, manifest_json) "
        "VALUES ('ghost','2026-01-01T00:00:00Z','running','{}','{}')"
    )
    st._conn.commit()
    st.close()
    proc = sh("audit", "--db", str(empty), "--run-id", "ghost")
    print("exit:", proc.returncode, "|", proc.stdout.strip().replace("\n", " / ")[:160])
    proc = sh("score", "--db", str(empty), "--run-id", "ghost")
    print("score exit:", proc.returncode, "|",
          [ln for ln in proc.stdout.splitlines() if "Verdict" in ln])

    section("D10 a failed ingest leaves an unclosed Store (Windows file lock)")
    from chronofence.cli import main as cli_main

    leak_db = WORK / "leak.sqlite3"
    rc = cli_main(["ingest", "--db", str(leak_db), "--csv", str(WORK / "nope.csv")])
    print("ingest exit:", rc)
    try:
        os.unlink(leak_db)
        print("file deleted immediately")
    except PermissionError as exc:
        print("blocked immediately after failed ingest:", exc.winerror, type(exc).__name__)
    gc.collect()
    try:
        os.unlink(leak_db)
        print("deleted after gc.collect():", leak_db.exists() is False)
    except PermissionError as exc:
        print("still blocked after gc:", exc.winerror)


if __name__ == "__main__":
    print("work dir:", WORK)
    demo_force()
    cli_edges()
