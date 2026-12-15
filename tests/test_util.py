from __future__ import annotations

import json
from datetime import datetime, timezone

from chronofence.util import canonical_json

UTC = timezone.utc


def test_sets_are_serialized_deterministically() -> None:
    first = canonical_json({"tags": {"alpha", "beta", "gamma"}})
    second = canonical_json({"tags": {"gamma", "alpha", "beta"}})
    assert first == second
    assert json.loads(first)["tags"] == ["alpha", "beta", "gamma"]


def test_datetimes_are_iso_strings() -> None:
    payload = canonical_json({"ts": datetime(2025, 1, 1, tzinfo=UTC)})
    assert json.loads(payload)["ts"] == "2025-01-01T00:00:00+00:00"
