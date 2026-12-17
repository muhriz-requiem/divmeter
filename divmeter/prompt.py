"""Deterministic prompt construction.

A prompt is an artifact. It gets a hash, it gets stored with the decision, and
it can be rebuilt from the snapshot. That is what makes a run auditable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from .schema import Snapshot, SourceRecord
from .timeutil import ensure_utc, iso, parse_datetime
from .util import canonical_json, sha256_text


@dataclass(frozen=True)
class ContextBundle:
    """The records that a single decision is allowed to see."""

    as_of: datetime
    entity: str
    records: tuple[SourceRecord, ...]
    snapshot_hash: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "as_of", ensure_utc(self.as_of, "as_of"))
        object.__setattr__(self, "records", tuple(self.records))

    @classmethod
    def from_snapshot(
        cls, snapshot: Snapshot, entity: str, *, allow_untagged: bool = False
    ) -> "ContextBundle":
        """Build one entity's context from a snapshot.

        Records tagged for another entity or another calendar date are
        filtered out with the same rule the runner uses. Records with no
        entity tag are excluded unless ``allow_untagged=True`` or
        ``payload["shared"] is True``. Tag records with ``payload["entity"]``
        (or ticker/symbol/cik) matching the entity.
        """
        from .scope import record_matches_entity

        records = tuple(
            record
            for record in snapshot.records
            if record_matches_entity(
                record, entity, snapshot.as_of, allow_untagged=allow_untagged
            )
        )
        return cls(
            as_of=snapshot.as_of,
            entity=entity,
            records=records,
            snapshot_hash=snapshot.hash,
        )

    @property
    def hash(self) -> str:
        body = {
            "as_of": iso(self.as_of),
            "entity": self.entity,
            "records": sorted(r.content_hash for r in self.records),
        }
        return sha256_text(canonical_json(body))

    def render(self) -> str:
        if not self.records:
            return "(no records available at the as-of time)"
        lines: list[str] = []
        for record in sorted(self.records, key=lambda r: (r.published_at, r.logical_id)):
            header = (
                f"[{iso(record.published_at)}] {record.source}/{record.kind} "
                f"({record.logical_id})"
            )
            text = record.text.strip()
            if record.payload:
                text += f"\n  payload={canonical_json(dict(record.payload))}"
            lines.append(header + "\n" + text)
        return "\n\n".join(lines)


@dataclass(frozen=True)
class RenderedPrompt:
    system: str
    user: str
    template_name: str
    template_version: str
    context_hash: str
    as_of: datetime
    entity: str

    @property
    def text(self) -> str:
        return f"{self.system}\n\n{self.user}"

    @property
    def hash(self) -> str:
        return sha256_text(self.text)


@dataclass(frozen=True)
class PromptTemplate:
    """A named, versioned template. Bump the version when the wording changes."""

    name: str
    version: str
    system: str
    user: str

    @property
    def hash(self) -> str:
        return sha256_text(
            canonical_json(
                {
                    "name": self.name,
                    "version": self.version,
                    "system": self.system,
                    "user": self.user,
                }
            )
        )

    def render(
        self,
        *,
        as_of: datetime,
        entity: str,
        context: str,
        question: str,
    ) -> RenderedPrompt:
        as_of = ensure_utc(parse_datetime(as_of, "as_of"), "as_of")
        values = {
            "as_of": iso(as_of),
            "entity": entity,
            "context": context,
            "question": question,
        }
        system = self.system.format(**values)
        user = self.user.format(**values)
        return RenderedPrompt(
            system=system,
            user=user,
            template_name=self.name,
            template_version=self.version,
            context_hash=sha256_text(context),
            as_of=as_of,
            entity=entity,
        )


DEFAULT_TEMPLATE = PromptTemplate(
    name="default-score",
    version="1",
    system=(
        "You are a careful research analyst. Use only the supplied context. "
        "The context is a point-in-time snapshot: do not use knowledge from after "
        "the as-of timestamp. If the context is insufficient, say so in the "
        "rationale. Return one JSON object and no text outside it."
    ),
    user=(
        "AS-OF: {as_of}\n"
        "ENTITY: {entity}\n"
        "QUESTION: {question}\n\n"
        "CONTEXT (published on or before the as-of time):\n"
        "{context}\n\n"
        'Return JSON: {{"score": <number>, "rationale": "<short>"}}. '
        "Higher score means a more favorable forward return."
    ),
)


def build_prompt(
    template: PromptTemplate,
    bundle: ContextBundle,
    question: str,
) -> RenderedPrompt:
    return template.render(
        as_of=bundle.as_of,
        entity=bundle.entity,
        context=bundle.render(),
        question=question,
    )
