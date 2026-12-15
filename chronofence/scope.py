"""Entity and decision-date scoping for source records.

One place defines what "this record belongs to this entity's context" means,
so the runner and the ``ContextBundle.from_snapshot`` shortcut cannot drift.

Entity matching normalises case, a leading ``CIK`` prefix, and zero-padded
numeric identifiers (``0000320193`` matches ``320193``). Records with no
entity tag are excluded unless ``allow_untagged=True`` or
``payload["shared"] is True``.
"""

from __future__ import annotations

from datetime import datetime

from .schema import SourceRecord
from .timeutil import date_key, parse_datetime

ENTITY_KEYS = ("entity", "ticker", "symbol", "cik")


def tagged_entity_values(record: SourceRecord) -> list[str]:
    """Return every non-empty entity identifier in ``record.payload``."""
    values: list[str] = []
    for key in ENTITY_KEYS:
        value = record.payload.get(key)
        if value is not None and str(value).strip():
            text = str(value).strip()
            if text not in values:
                values.append(text)
    return values


def tagged_entity(record: SourceRecord) -> str | None:
    """Return the first entity tag in ``record.payload``, if any."""
    values = tagged_entity_values(record)
    return values[0] if values else None


def normalize_entity(value: str) -> str:
    """Canonical comparison form for an entity identifier."""
    text = str(value).strip()
    if text[:3].casefold() == "cik" and text[3:].isdigit():
        text = text[3:]
    if text.isdigit():
        return str(int(text))
    return text.casefold()


def record_matches_entity(
    record: SourceRecord,
    entity: str,
    as_of: datetime,
    *,
    allow_untagged: bool = False,
) -> bool:
    """Whether ``record`` belongs in ``entity``'s context at ``as_of``.

    A record tagged with one or more entity identifiers belongs only to a
    matching entity (case-insensitive; CIK/numeric forms normalised). A record
    with no entity tag is included only when it is explicitly shared
    (``payload["shared"] is True``) or ``allow_untagged=True``. A record may
    also be tagged with an ``as_of`` value; when it is, only the calendar date
    it belongs to sees it. An unparseable date tag is kept rather than silently
    dropped; it is a data error the audit can surface.
    """
    tags = tagged_entity_values(record)
    if tags:
        target = normalize_entity(entity)
        if not any(normalize_entity(tag) == target for tag in tags):
            return False
    elif not (allow_untagged or record.payload.get("shared") is True):
        return False

    date_tag = record.payload.get("as_of")
    if date_tag is not None:
        try:
            if date_key(parse_datetime(date_tag, "as_of")) != date_key(as_of):
                return False
        except Exception:
            return True
    return True
