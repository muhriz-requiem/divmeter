from __future__ import annotations

import pytest

from chronofence.demo import build_demo_store, run_demo


def test_demo_refuses_to_overwrite_a_real_file(tmp_path) -> None:
    path = tmp_path / "research.sqlite3"
    path.write_text("important", encoding="utf-8")

    with pytest.raises(FileExistsError):
        build_demo_store(path)

    assert path.read_text(encoding="utf-8") == "important"


def test_demo_force_replaces_only_a_demo_store(tmp_path) -> None:
    path = tmp_path / "demo.sqlite3"
    first, _, _, _ = build_demo_store(path, entities=5, dates=2)
    first.close()

    store, dates, entities, outcomes = build_demo_store(
        path, entities=5, dates=2, force=True
    )

    assert store.count_sources() == 5 * 2 * 2
    assert len(dates) == 2
    assert len(entities) == 5
    assert outcomes
    store.close()


def test_demo_refuses_non_sqlite_even_with_force(tmp_path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("important", encoding="utf-8")

    with pytest.raises(ValueError):
        build_demo_store(path, force=True)

    assert path.read_text(encoding="utf-8") == "important"


def test_demo_refuses_research_store_even_with_force(tmp_path) -> None:
    from chronofence import SourceRecord, Store
    from chronofence.timeutil import parse_datetime

    path = tmp_path / "research.sqlite3"
    store = Store(path)
    store.add_source(
        SourceRecord(
            logical_id="A",
            source="test",
            kind="news",
            event_time=parse_datetime("2025-01-01"),
            published_at=parse_datetime("2025-01-01"),
            text="real",
        )
    )
    store.close()

    with pytest.raises(ValueError):
        build_demo_store(path, force=True)

    reopened = Store(path)
    assert reopened.count_sources() == 1
    reopened.close()


def test_demo_headline_numbers_are_stable() -> None:
    """README/PORTFOLIO cite 480 sources, +1.000 IC, and 247 errors."""
    result = run_demo(":memory:", verbose=False)
    runs = result["runs"]
    assert result["store"].count_sources() == 480
    assert runs["honest"]["ic"]["mean"] == pytest.approx(-0.043, abs=1e-3)
    assert runs["cheater_fenced"]["ic"]["mean"] == pytest.approx(
        runs["honest"]["ic"]["mean"]
    )
    assert runs["cheater_leaky"]["ic"]["mean"] == pytest.approx(1.0)
    assert runs["cheater_leaky"]["leakage"]["errors"] == 247
    assert runs["cheater_leaky"]["verdict"].startswith("invalid")
    result["store"].close()
