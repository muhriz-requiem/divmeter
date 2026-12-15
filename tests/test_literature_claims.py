"""The consolidated claims sheet must not drift from the five intakes."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIT = ROOT / "audits" / "literature"
FOLDERS = {
    "P1": "p1-chrono-llm",
    "P2": "p2-marketsenseai",
    "P3": "p3-finagent",
    "P4": "p4-fincon",
    "P5": "p5-finben",
}


def test_each_paper_has_five_claims_in_the_sheet_and_its_intake() -> None:
    sheet = (LIT / "claims.md").read_text(encoding="utf-8")
    for paper, folder in FOLDERS.items():
        intake = (LIT / folder / "intake.md").read_text(encoding="utf-8")
        for i in range(1, 6):
            claim_id = f"{paper}-C{i}"
            assert claim_id in sheet, f"{claim_id} missing from claims.md"
            assert claim_id in intake, f"{claim_id} missing from {folder}/intake.md"


def test_sheet_has_no_extra_paper_ids() -> None:
    sheet = (LIT / "claims.md").read_text(encoding="utf-8")
    for paper in FOLDERS:
        assert f"| {paper}-C6 |" not in sheet
