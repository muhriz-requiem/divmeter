from __future__ import annotations

from datetime import datetime, timezone

import pytest

from chronofence.errors import SchemaError
from chronofence.timeutil import end_of_day, is_date_only, iso, parse_datetime

UTC = timezone.utc


def test_eight_digit_integer_is_a_date() -> None:
    assert iso(parse_datetime(20250502)) == "2025-05-02T00:00:00Z"


def test_zero_is_epoch_not_a_date() -> None:
    assert iso(parse_datetime(0)) == "1970-01-01T00:00:00Z"


def test_date_only_and_end_of_day() -> None:
    parsed = parse_datetime("2025-05-02")
    assert parsed == datetime(2025, 5, 2, tzinfo=UTC)
    assert iso(end_of_day(parsed)) == "2025-05-02T23:59:59Z"
    assert is_date_only("2025-05-02")
    assert not is_date_only("2025-05-02T16:00:00Z")


def test_naive_datetime_object_is_rejected() -> None:
    with pytest.raises(SchemaError):
        parse_datetime(datetime(2025, 5, 2))
