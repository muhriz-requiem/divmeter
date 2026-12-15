"""Regression tests for the five-paper score ledger.

The audit's headline rate is only credible if the scores are checkable. These
tests recompute every total from D1-D7, re-derive the band, require a locator
that exists, and pin the headline counts. A score change must therefore update
both `audits/literature/scores.csv` and this file deliberately.

No network. No dependency on the MCP namespaces.
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / "audits" / "literature" / "scores.csv"
PAPER_IDS = {"P1", "P2", "P3", "P4", "P5"}
EXPECTED_PROFILE = {
    "P1": (2, 2, 0, 1, 2, 2, 1),
    "P2": (1, 1, 1, 1, 0, 0, 1),
    "P3": (1, 1, 0, 0, 0, 1, 1),
    "P4": (1, 1, 0, 0, 0, 1, 1),
    "P5": (0, 0, 0, 1, 0, 1, 0),
}


def band_for(total: int) -> str:
    if total >= 12:
        return "rebuildable-clean"
    if total >= 8:
        return "rebuildable-partial"
    if total >= 4:
        return "partially-auditable"
    return "unauditable"


def load_scores() -> list[dict[str, str]]:
    with SCORES.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_five_papers_exactly_once() -> None:
    rows = load_scores()
    ids = [row["paper_id"] for row in rows]
    assert len(ids) == 5
    assert set(ids) == PAPER_IDS


def test_every_dimension_is_zero_one_or_two() -> None:
    for row in load_scores():
        for i in range(1, 8):
            assert row[f"d{i}"] in {"0", "1", "2"}, row["paper_id"]


def test_dimension_profile_is_pinned() -> None:
    """A compensating pair of edits must not pass unnoticed."""
    for row in load_scores():
        got = tuple(int(row[f"d{i}"]) for i in range(1, 8))
        assert got == EXPECTED_PROFILE[row["paper_id"]], row["paper_id"]


def test_total_is_sum_and_band_matches() -> None:
    for row in load_scores():
        total = sum(int(row[f"d{i}"]) for i in range(1, 8))
        assert int(row["total"]) == total, row["paper_id"]
        assert row["band"] == band_for(total), row["paper_id"]


def test_every_score_cites_an_existing_locator() -> None:
    for row in load_scores():
        assert (ROOT / row["locator"]).is_file(), row["paper_id"]


def test_headline_rebuildability_counts() -> None:
    counts: dict[str, int] = {}
    for row in load_scores():
        counts[row["band"]] = counts.get(row["band"], 0) + 1
    assert counts.get("rebuildable-clean", 0) == 0
    assert counts.get("rebuildable-partial", 0) == 1
    assert counts.get("partially-auditable", 0) == 3
    assert counts.get("unauditable", 0) == 1


def test_p1_total_is_ten_after_d6_correction() -> None:
    """D6=2 after the Mendeley replication package; D7 stays 1 without an MDES."""
    p1 = next(row for row in load_scores() if row["paper_id"] == "P1")
    assert int(p1["total"]) == 10
    assert p1["band"] == "rebuildable-partial"


def test_no_paper_states_a_complete_cost_model() -> None:
    """Synthesis §4.1: P2 states an all-in 10 bps/trade; none states the full stack."""
    rows = load_scores()
    assert all(int(row["d3"]) <= 1 for row in rows)
    p2 = next(row for row in rows if row["paper_id"] == "P2")
    assert p2["d3"] == "1"


def test_p2_and_p5_totals_after_adversarial_review() -> None:
    """P2 D3 2→1 and P5 D6 2→1; neither band moved."""
    rows = {row["paper_id"]: row for row in load_scores()}
    assert int(rows["P2"]["total"]) == 5
    assert rows["P2"]["band"] == "partially-auditable"
    assert int(rows["P5"]["total"]) == 2
    assert rows["P5"]["band"] == "unauditable"
