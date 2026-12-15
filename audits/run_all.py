"""Run the statistics audit probes and write a single transcript.

Only the statistics probes (probe_01..probe_08) are run; other auditors share
this folder.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "statistics-results.txt"
PKG = HERE / "snapshot" / "pkg"
PROBES = sorted(HERE.glob("probe_0[1-9]_*.py"))

snapshot = PKG / "chronofence" / "evaluate.py"
digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
chunks: list[str] = [
    "Statistics audit probes, pinned to the snapshot package at\n"
    f"  {PKG}\n"
    f"  evaluate.py sha256 {digest}\n"
]
env = os.environ.copy()
env["PYTHONPATH"] = str(PKG)

for path in PROBES:
    chunks.append(f"\n{'=' * 78}\n{path.name}\n{'=' * 78}\n")
    proc = subprocess.run(
        [sys.executable, str(path)],
        cwd=str(HERE),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    chunks.append(proc.stdout)
    if proc.stderr.strip():
        chunks.append("\n[stderr]\n" + proc.stderr)
    chunks.append(f"\n[exit {proc.returncode}]\n")

OUT.write_text("".join(chunks), encoding="utf-8")
text = "".join(chunks)
print(f"wrote {OUT} ({OUT.stat().st_size} bytes); "
      f"{len(PROBES)} probes; [FAIL] lines: {text.count('[FAIL]')}; nonzero exits: "
      f"{text.count('[exit 1]')}")
