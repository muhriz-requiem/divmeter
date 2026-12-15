from __future__ import annotations

from datetime import datetime, timezone

import pytest

from chronofence.models import OpenAICompatibleModel, parse_json_object, parse_score
from chronofence.runner import cache_key_for

UTC = timezone.utc


def test_parse_plain_json() -> None:
    assert parse_json_object('{"score": 0.3}') == {"score": 0.3}


def test_parse_fenced_json() -> None:
    text = 'Here is the answer:\n```json\n{"score": -0.2}\n```\nDone.'
    assert parse_json_object(text) == {"score": -0.2}


def test_parse_embedded_json() -> None:
    assert parse_json_object('prefix {"score": 0.1, "why": "x"} suffix') == {
        "score": 0.1,
        "why": "x",
    }


def test_parse_score() -> None:
    assert parse_score('{"score": 0.42}') == 0.42


def test_parse_json_rejects_empty() -> None:
    with pytest.raises(ValueError):
        parse_json_object("")


def test_model_fingerprint_covers_constructor_settings() -> None:
    one = OpenAICompatibleModel("m", api_key="x", temperature=0.0)
    two = OpenAICompatibleModel("m", api_key="x", temperature=0.7)

    assert one.fingerprint() != two.fingerprint()
    assert cache_key_for(
        one.fingerprint(), "p", "c", datetime(2025, 1, 1, tzinfo=UTC), "A", {}
    ) != cache_key_for(
        two.fingerprint(), "p", "c", datetime(2025, 1, 1, tzinfo=UTC), "A", {}
    )
