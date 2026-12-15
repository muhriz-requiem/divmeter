"""Time handling.

Rules
-----
* Every datetime inside Chronofence is timezone-aware and stored in UTC.
* A naive ``datetime`` object is rejected: silently guessing a timezone is how
  look-ahead bugs get into a research pipeline.
* A date-only string (``2025-03-31``) is interpreted as UTC midnight. A datetime
  string without an offset is also interpreted as UTC, because CSVs are full of
  them, but the ambiguity is documented rather than hidden.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from .errors import SchemaError

UTC = timezone.utc


def utcnow() -> datetime:
    """Current time, timezone-aware, in UTC."""
    return datetime.now(tz=UTC)


def ensure_utc(value: datetime, field: str = "timestamp") -> datetime:
    """Return ``value`` in UTC; reject naive datetimes."""
    if not isinstance(value, datetime):
        raise SchemaError(f"{field} must be a datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise SchemaError(
            f"{field} must be timezone-aware; got naive {value!r}. "
            "Attach a timezone (for example datetime(..., tzinfo=timezone.utc))."
        )
    return value.astimezone(UTC)


def parse_datetime(value: Any, field: str = "timestamp") -> datetime:
    """Parse a datetime, date, epoch, or ISO-like string into UTC.

    Date-only strings are accepted because event dates are often dates. Naive
    datetime *objects* are rejected; naive strings are treated as UTC.
    """
    if isinstance(value, datetime):
        return ensure_utc(value, field)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    if isinstance(value, int):
        # An 8-digit integer is almost always YYYYMMDD, not epoch seconds.
        # Guessing epoch here creates a silent 55-year error.
        if 19000101 <= value <= 29991231:
            text = str(value)
            return datetime(
                int(text[:4]), int(text[4:6]), int(text[6:8]), tzinfo=UTC
            )
        return datetime.fromtimestamp(float(value), tz=UTC)
    if isinstance(value, float):
        return datetime.fromtimestamp(value, tz=UTC)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise SchemaError(f"{field} is empty")
        # Date-only first: fromisoformat on "2025-03-31" returns a date, but we
        # want a deterministic UTC midnight.
        try:
            d = date.fromisoformat(text)
            return datetime(d.year, d.month, d.day, tzinfo=UTC)
        except ValueError:
            pass
        candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        try:
            dt = datetime.fromisoformat(candidate)
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d", "%m/%d/%Y", "%Y%m%d"):
                try:
                    dt = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
            else:
                raise SchemaError(f"could not parse {field}={value!r} as a datetime") from None
        if dt.tzinfo is None or dt.utcoffset() is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    raise SchemaError(f"cannot interpret {field}={value!r} as a datetime")


def iso(value: datetime) -> str:
    """Canonical UTC ISO-8601 string, with ``Z`` rather than ``+00:00``."""
    return ensure_utc(value).isoformat().replace("+00:00", "Z")


def date_key(value: datetime) -> str:
    """The UTC calendar date as ``YYYY-MM-DD``."""
    return ensure_utc(value).date().isoformat()


def floor_day(value: datetime) -> datetime:
    """Midnight UTC on the same calendar day."""
    d = ensure_utc(value).date()
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def is_date_only(value: Any) -> bool:
    """True for an ISO date string with no time component."""
    return (
        isinstance(value, str)
        and len(value.strip()) == 10
        and value.strip()[4:5] == "-"
        and value.strip()[7:8] == "-"
    )


def end_of_day(value: datetime) -> datetime:
    """23:59:59 UTC on the same calendar day."""
    return floor_day(value) + timedelta(hours=23, minutes=59, seconds=59)


def days_between(a: datetime, b: datetime) -> float:
    """Fractional days from ``a`` to ``b`` (positive when ``b`` is later)."""
    return (ensure_utc(b) - ensure_utc(a)).total_seconds() / 86400.0
