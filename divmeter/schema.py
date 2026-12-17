"""Records and snapshots.

The central distinction is **event time vs knowledge time**:

* ``event_time`` — when the fact happened (a quarter ends, a vote is held).
* ``published_at`` — when the world could first know it (a filing is posted, a
  wire story runs).
* ``valid_from`` / ``valid_to`` — the period the fact describes.

An ``as_of`` snapshot is reconstructed from ``published_at``, never from
``event_time``. That is the whole trick: a 2024 annual report filed in 2025 is
not available to a decision made in 2024, no matter what date the report's
cover page carries. ``valid_from``/``valid_to`` are interpretation and staleness
warnings, not knowledge gates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from .errors import SchemaError
from .timeutil import ensure_utc, iso, utcnow
from .util import canonical_json, sha256_text


@dataclass(frozen=True)
class SourceRecord:
    """One immutable version of one fact.

    Revisions are new records with the same ``logical_id`` and a higher
    ``version``. A strict snapshot picks the newest version that was actually
    published by the decision time.
    """

    logical_id: str
    source: str
    kind: str
    event_time: datetime
    published_at: datetime
    text: str = ""
    payload: Mapping[str, Any] = field(default_factory=dict)
    url: str | None = None
    version: int = 1
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    ingested_at: datetime | None = None
    record_id: str = ""
    content_hash: str = ""

    def __post_init__(self) -> None:
        for name in ("logical_id", "source", "kind"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise SchemaError(f"{name} must be a non-empty string")
        # Trailing whitespace is a data-entry bug, not a different fact.
        object.__setattr__(self, "logical_id", self.logical_id.strip())
        if not isinstance(self.text, str):
            raise SchemaError("text must be a string")
        if not isinstance(self.payload, Mapping):
            raise SchemaError("payload must be a mapping")
        if not isinstance(self.version, int) or self.version < 1:
            raise SchemaError("version must be an integer >= 1")

        event_time = ensure_utc(self.event_time, "event_time")
        published_at = ensure_utc(self.published_at, "published_at")
        ingested_at = ensure_utc(self.ingested_at, "ingested_at") if self.ingested_at else utcnow()
        valid_from = ensure_utc(self.valid_from, "valid_from") if self.valid_from else published_at
        valid_to = ensure_utc(self.valid_to, "valid_to") if self.valid_to else None
        if valid_to is not None and valid_to <= valid_from:
            raise SchemaError("valid_to must be after valid_from")

        object.__setattr__(self, "event_time", event_time)
        object.__setattr__(self, "published_at", published_at)
        object.__setattr__(self, "ingested_at", ingested_at)
        object.__setattr__(self, "valid_from", valid_from)
        object.__setattr__(self, "valid_to", valid_to)
        object.__setattr__(self, "payload", dict(self.payload))

        body = {
            "logical_id": self.logical_id,
            "source": self.source,
            "kind": self.kind,
            "event_time": iso(event_time),
            "published_at": iso(published_at),
            "valid_from": iso(valid_from),
            "valid_to": iso(valid_to) if valid_to else None,
            "version": self.version,
            "url": self.url,
            "text": self.text,
            "payload": dict(self.payload),
        }
        digest = sha256_text(canonical_json(body))
        if self.content_hash and self.content_hash != digest:
            raise SchemaError(
                "content_hash does not match the record body; refusing to store a "
                "record whose hash was supplied by the caller"
            )
        record_id = self.record_id or f"{self.logical_id}@{self.version}:{digest[:12]}"
        object.__setattr__(self, "content_hash", digest)
        object.__setattr__(self, "record_id", record_id)

    def available_at(self, as_of: datetime) -> bool:
        """True when this record was public at ``as_of``.

        Only ``published_at`` gates knowledge. ``valid_from`` and ``valid_to``
        describe when the fact applies; a known future policy is still
        knowable, and an expired fact is stale, not unknowable. The audit
        reports both as warnings rather than dropping the record.
        """
        return self.published_at <= ensure_utc(as_of, "as_of")

    def as_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "logical_id": self.logical_id,
            "source": self.source,
            "kind": self.kind,
            "event_time": iso(self.event_time),
            "published_at": iso(self.published_at),
            "ingested_at": iso(self.ingested_at),
            "valid_from": iso(self.valid_from),
            "valid_to": iso(self.valid_to) if self.valid_to else None,
            "version": self.version,
            "url": self.url,
            "text": self.text,
            "payload": dict(self.payload),
            "content_hash": self.content_hash,
        }


@dataclass(frozen=True)
class Snapshot:
    """The world as it was knowable at ``as_of``.

    ``records`` are the selected versions. ``excluded`` carries records that
    matched the request but were not yet public; a strict snapshot leaves it as
    evidence for the auditor rather than silently dropping it.
    """

    as_of: datetime
    records: tuple[SourceRecord, ...]
    excluded: tuple[SourceRecord, ...] = ()
    contaminated: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "as_of", ensure_utc(self.as_of, "as_of"))
        object.__setattr__(self, "records", tuple(self.records))
        object.__setattr__(self, "excluded", tuple(self.excluded))

    def __len__(self) -> int:
        return len(self.records)

    def __iter__(self):
        return iter(self.records)

    @property
    def hash(self) -> str:
        # The excluded set is evidence. Hashing only the selected rows lets a
        # post-dated backfill or a revoked excluded row change the candidate
        # world without changing the manifest.
        body = {
            "as_of": iso(self.as_of),
            "records": sorted(r.content_hash for r in self.records),
            "excluded": sorted(r.content_hash for r in self.excluded),
            "contaminated": self.contaminated,
        }
        return sha256_text(canonical_json(body))

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(r.record_id for r in self.records)

    @property
    def by_logical_id(self) -> dict[str, SourceRecord]:
        return {r.logical_id: r for r in self.records}

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": iso(self.as_of),
            "hash": self.hash,
            "contaminated": self.contaminated,
            "n_records": len(self.records),
            "n_excluded": len(self.excluded),
            "records": [r.as_dict() for r in self.records],
            "excluded": [r.as_dict() for r in self.excluded],
        }


@dataclass(frozen=True)
class DecisionRecord:
    """One model decision, with everything needed to replay it."""

    decision_id: str
    run_id: str
    as_of: datetime
    entity: str
    question: str
    prompt: str
    prompt_hash: str
    context_hash: str
    context_ids: tuple[str, ...]
    model: str
    model_version: str | None
    response_text: str
    response_json: Mapping[str, Any] | None
    usage: Mapping[str, Any] | None
    created_at: datetime
    cached: bool = False
    cache_key: str = ""
    response_hash: str = ""

    def __post_init__(self) -> None:
        for name in ("decision_id", "run_id", "entity", "question", "prompt", "model"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise SchemaError(f"{name} must be a non-empty string")
        object.__setattr__(self, "as_of", ensure_utc(self.as_of, "as_of"))
        object.__setattr__(self, "created_at", ensure_utc(self.created_at, "created_at"))
        object.__setattr__(self, "context_ids", tuple(self.context_ids))
        digest = sha256_text(self.response_text)
        if self.response_hash and self.response_hash != digest:
            raise SchemaError("response_hash does not match response_text")
        object.__setattr__(self, "response_hash", digest)


def forecast_hash_for(
    decision_id: str,
    kind: str,
    value: float | None,
    horizon_end: datetime | None,
) -> str:
    return sha256_text(
        canonical_json(
            {
                "decision_id": decision_id,
                "kind": kind,
                "value": value,
                "horizon_end": iso(horizon_end) if horizon_end else None,
            }
        )
    )


def outcome_event_hash_for(
    decision_id: str,
    outcome: float,
    resolved_at: datetime,
    recorded_at: datetime,
    previous_hash: str,
) -> str:
    """Hash one append-only outcome event, chaining to the previous event."""
    return sha256_text(
        canonical_json(
            {
                "decision_id": decision_id,
                "outcome": float(outcome),
                "resolved_at": iso(resolved_at),
                "recorded_at": iso(recorded_at),
                "previous_hash": previous_hash,
            }
        )
    )


@dataclass(frozen=True)
class ForecastRecord:
    """A parsed forecast attached to a decision, plus its eventual outcome."""

    decision_id: str
    kind: str
    value: float | None
    horizon_end: datetime | None = None
    outcome: float | None = None
    resolved_at: datetime | None = None
    meta: Mapping[str, Any] = field(default_factory=dict)
    forecast_hash: str = ""

    def __post_init__(self) -> None:
        if not self.decision_id:
            raise SchemaError("decision_id is required")
        if self.kind not in {"score", "probability", "return"}:
            raise SchemaError("kind must be one of: score, probability, return")
        if self.value is not None and not isinstance(self.value, (int, float)):
            raise SchemaError("value must be numeric or None")
        if self.horizon_end is not None:
            object.__setattr__(self, "horizon_end", ensure_utc(self.horizon_end, "horizon_end"))
        if self.resolved_at is not None:
            object.__setattr__(self, "resolved_at", ensure_utc(self.resolved_at, "resolved_at"))
        object.__setattr__(self, "meta", dict(self.meta))
        digest = forecast_hash_for(
            self.decision_id, self.kind, self.value, self.horizon_end
        )
        if self.forecast_hash and self.forecast_hash != digest:
            raise SchemaError("forecast_hash does not match the forecast body")
        object.__setattr__(self, "forecast_hash", digest)


@dataclass(frozen=True)
class RunRecord:
    """A reproducible run: config, manifest, and status."""

    run_id: str
    created_at: datetime
    status: str
    config: Mapping[str, Any]
    manifest: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not self.run_id:
            raise SchemaError("run_id is required")
        object.__setattr__(self, "created_at", ensure_utc(self.created_at, "created_at"))
        object.__setattr__(self, "config", dict(self.config))
        object.__setattr__(self, "manifest", dict(self.manifest))
