"""The P1 replication input manifest must stay consistent with the run."""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "audits" / "literature" / "p1-chrono-llm" / "replication-inputs.csv"


def load() -> list[dict[str, str]]:
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_manifest_has_42_files_and_40_are_read() -> None:
    rows = load()
    assert len(rows) == 42
    assert sum(row["used_by_table8"] == "true" for row in rows) == 40


def test_the_two_unused_files_are_the_2024_vintages() -> None:
    unused = [row["filename"] for row in load() if row["used_by_table8"] != "true"]
    assert len(unused) == 2
    assert all("_2024_" in name for name in unused)


def test_every_row_has_a_full_sha256_and_a_positive_size() -> None:
    for row in load():
        assert len(row["sha256"]) == 64, row["filename"]
        assert int(row["bytes"]) > 0, row["filename"]
