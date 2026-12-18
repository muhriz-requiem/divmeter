from __future__ import annotations

import math

import random

import pytest

from divmeter.evaluate import (
    ICPoint,
    brier,
    evaluate_panel,
    log_loss,
    mdes,
    permutation_test,
    rank_ic_by_date,
    spearman,
    summarize_ic,
)


def test_evaluate_panel_scores_external_rows_without_a_run() -> None:
    rows = []
    for date in ("2025-01-31", "2025-02-28", "2025-03-31", "2025-04-30"):
        for i in range(8):
            rows.append(
                {
                    "when": date,
                    "name": f"E{i}",
                    "score": float(i),
                    "ret": float(i),
                }
            )
    report = evaluate_panel(
        rows,
        date_key="when",
        score_key="score",
        outcome_key="ret",
        entity_key="name",
        n_permutations=200,
        power_draws=50,
    )
    assert report["panel"] is True
    assert report["ic"]["dates"] == 4
    assert report["ic"]["mean"] == pytest.approx(1.0)
    assert report["entity_block_usable"] is True
    assert report["verification_passed"] is None
    assert report["keys"] == {
        "date": "when",
        "score": "score",
        "outcome": "ret",
        "entity": "name",
    }
    # A constant per-date IC has zero between-date variance: degenerate, not certainty.
    assert report["verdict"].startswith("degenerate")


def test_evaluate_panel_reports_null_and_power_table() -> None:
    rows = []
    rng = random.Random(5)
    for d in range(1, 5):
        for i in range(10):
            rows.append(
                {
                    "when": f"2025-0{d}-28",
                    "name": f"E{i}",
                    "score": float(i),
                    "ret": rng.gauss(0.0, 1.0),
                }
            )
    report = evaluate_panel(
        rows,
        date_key="when",
        score_key="score",
        outcome_key="ret",
        entity_key="name",
        n_permutations=200,
        power_draws=100,
    )
    assert report["verdict"].startswith("null:")
    assert report["power"]["table"]
    assert report["leakage"] == {}


def test_spearman_perfect_and_reversed() -> None:
    assert spearman([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0


def test_rank_ic_by_date() -> None:
    rows = []
    for date in ("2025-01-31", "2025-02-28"):
        for i in range(6):
            rows.append(
                {
                    "as_of": date,
                    "forecast_value": float(i),
                    "outcome": float(i),
                }
            )
    points = rank_ic_by_date(rows)
    assert len(points) == 2
    assert all(abs(p.ic - 1.0) < 1e-12 for p in points)


def test_permutation_test_detects_signal() -> None:
    rows = []
    for date in ("2025-01-31", "2025-02-28", "2025-03-31"):
        for i in range(8):
            rows.append(
                {
                    "as_of": date,
                    "forecast_value": float(i),
                    "outcome": float(i),
                }
            )
    result = permutation_test(rows, n_permutations=200, seed=3)
    assert result["p_value"] < 0.05


def test_mdes_scales_with_dates() -> None:
    wide = mdes(8, 0.35)
    narrow = mdes(64, 0.35)
    assert wide > narrow
    assert 0.2 < wide < 0.7


def test_zero_variance_summary_is_degenerate_not_certainty() -> None:
    points = [ICPoint("2025-01-31", 10, 1.0), ICPoint("2025-02-28", 10, 1.0)]
    summary = summarize_ic(points)
    assert summary["mean"] == 1.0
    assert summary["degenerate"] is True
    assert math.isnan(summary["t"])


def test_ci_is_clipped_to_correlation_range() -> None:
    points = [ICPoint("2025-01-31", 10, -0.9), ICPoint("2025-02-28", 10, 0.9)]
    summary = summarize_ic(points)
    assert -1.0 <= summary["ci_low"] <= 1.0
    assert -1.0 <= summary["ci_high"] <= 1.0


def test_spearman_rejects_non_finite_values() -> None:
    assert math.isnan(spearman([1.0, float("nan"), 3.0], [1.0, 2.0, 3.0]))


def test_brier_and_log_loss_validate_inputs() -> None:
    assert math.isnan(brier([], []))
    with pytest.raises(ValueError):
        brier([0.5], [0, 1])
    with pytest.raises(ValueError):
        brier([1.5], [1])
    with pytest.raises(ValueError):
        log_loss([0.5], [2])


def test_permutation_p_is_independent_of_row_order() -> None:
    rows = []
    for date in ("2025-01-31", "2025-02-28", "2025-03-31"):
        for i in range(6):
            rows.append(
                {
                    "as_of": date,
                    "forecast_value": float(i),
                    "outcome": float((i * 7) % 6),
                }
            )
    shuffled = list(rows)
    random.Random(11).shuffle(shuffled)

    first = permutation_test(rows, n_permutations=100, seed=5)
    second = permutation_test(shuffled, n_permutations=100, seed=5)

    assert first["p_value"] == second["p_value"]


def test_permutation_skips_a_degenerate_date() -> None:
    rows = []
    for i in range(6):
        rows.append(
            {"as_of": "2025-01-31", "forecast_value": 1.0, "outcome": float(i)}
        )
    for i in range(6):
        rows.append(
            {"as_of": "2025-02-28", "forecast_value": float(i), "outcome": float(i)}
        )
    result = permutation_test(rows, n_permutations=50, seed=3)
    assert math.isfinite(result["observed"])


def test_mdes_requires_at_least_three_dates() -> None:
    assert math.isnan(mdes(2, 0.3))
