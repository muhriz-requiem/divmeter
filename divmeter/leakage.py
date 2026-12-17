"""Leakage detection.

There are two different failure modes, and conflating them is a common mistake:

1. **Pipeline leakage** — the context sent to the model contains a record that
   was not public at the decision time. This is detectable with certainty. The
   store prevents it; this module proves it and reports it.
2. **Pretraining leakage** — the model already knows the outcome because the
   event was in its training data. No context fence can remove that. The tools
   here can only flag suspicion: a cutoff contrast, a recall probe, and a
   prompt perturbation.

Always report which one you are testing.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable, Mapping, Sequence

from .evaluate import rank_ic_by_date, summarize_ic
from .schema import SourceRecord
from .timeutil import date_key as calendar_date, ensure_utc, iso, parse_datetime
from .util import canonical_json

ERROR = "error"
WARN = "warn"
INFO = "info"


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str
    record_id: str | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "record_id": self.record_id,
            "detail": dict(self.detail),
        }


_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_ISO_DATE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)"
)
_NAMED_MDY = re.compile(
    rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{{2}})\b",
    re.IGNORECASE,
)
_NAMED_DMY = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})\.?,?\s+((?:19|20)\d{{2}})\b",
    re.IGNORECASE,
)
_SLASH_YMD = re.compile(r"\b((?:19|20)\d{2})/(\d{1,2})/(\d{1,2})\b")
_MONTH_NUMBERS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def audit_context(
    records: Sequence[SourceRecord],
    as_of: datetime,
    *,
    check_text: bool = True,
) -> list[Finding]:
    """Hard temporal checks on a manually assembled context."""
    as_of = ensure_utc(as_of, "as_of")
    findings: list[Finding] = []
    seen_logical: dict[str, list[SourceRecord]] = {}
    seen_casefold: dict[str, list[str]] = {}

    for record in records:
        seen_logical.setdefault(record.logical_id, []).append(record)
        seen_casefold.setdefault(record.logical_id.casefold(), []).append(
            record.logical_id
        )
        if record.published_at > as_of:
            findings.append(
                Finding(
                    code="future_publication",
                    severity=ERROR,
                    message=(
                        f"{record.logical_id} was published {iso(record.published_at)}, "
                        f"after the decision time {iso(as_of)}"
                    ),
                    record_id=record.record_id,
                    detail={
                        "published_at": iso(record.published_at),
                        "as_of": iso(as_of),
                    },
                )
            )
        if record.valid_from > as_of:
            findings.append(
                Finding(
                    code="future_valid_from",
                    severity=WARN,
                    message=(
                        f"{record.logical_id} is not applicable until {iso(record.valid_from)}, "
                        f"after the decision time {iso(as_of)}; confirm it is a known "
                        "forward-looking fact, not an applicable observation"
                    ),
                    record_id=record.record_id,
                    detail={"valid_from": iso(record.valid_from), "as_of": iso(as_of)},
                )
            )
        if record.valid_to is not None and as_of >= record.valid_to:
            findings.append(
                Finding(
                    code="expired_record",
                    severity=WARN,
                    message=(
                        f"{record.logical_id} stopped being valid at {iso(record.valid_to)}; "
                        "it is stale for this decision"
                    ),
                    record_id=record.record_id,
                    detail={"valid_to": iso(record.valid_to), "as_of": iso(as_of)},
                )
            )
        if record.event_time > as_of:
            findings.append(
                Finding(
                    code="future_event_time",
                    severity=WARN,
                    message=(
                        f"{record.logical_id} describes an event at {iso(record.event_time)}; "
                        "confirm it is a forecast published before the decision, not a fact"
                    ),
                    record_id=record.record_id,
                    detail={"event_time": iso(record.event_time), "as_of": iso(as_of)},
                )
            )
        if check_text:
            findings.extend(_text_findings(record, as_of))

    for logical_id, versions in seen_logical.items():
        if len(versions) > 1:
            findings.append(
                Finding(
                    code="multiple_versions",
                    severity=WARN,
                    message=(
                        f"{logical_id} appears {len(versions)} times with different content; "
                        "a strict snapshot should contain exactly one version"
                    ),
                    record_id=None,
                    detail={"versions": sorted(r.version for r in versions)},
                )
            )
    for folded, ids in seen_casefold.items():
        unique = sorted(set(ids))
        if len(unique) > 1:
            findings.append(
                Finding(
                    code="duplicate_logical_id",
                    severity=WARN,
                    message=(
                        f"logical ids differ only by case ({', '.join(unique)}); "
                        "they will not deduplicate as revisions"
                    ),
                    detail={"logical_ids": unique, "casefold": folded},
                )
            )
    return sorted(findings, key=lambda f: (f.severity != ERROR, f.code, f.record_id or ""))


def _text_findings(record: SourceRecord, as_of: datetime) -> list[Finding]:
    if not record.text:
        return []
    tokens = _future_tokens(record.text, as_of)
    if not tokens:
        return []
    return [
        Finding(
            code="future_date_in_text",
            severity=WARN,
            message=(
                f"{record.logical_id} mentions {token}, after the as-of year "
                f"{as_of.year}; review whether this is forward-looking language or a future fact"
            ),
            record_id=record.record_id,
            detail={"token": token},
        )
        for token in tokens
    ]


def _future_tokens(text: str, as_of: datetime) -> list[str]:
    tokens: list[str] = []
    date_spans: list[tuple[int, int]] = []
    parsed_dates: list[tuple[str, datetime, tuple[int, int]]] = []
    for match in _ISO_DATE.finditer(text):
        candidate = match.group(0)
        try:
            dt = datetime.fromisoformat(candidate).replace(tzinfo=as_of.tzinfo)
        except ValueError:
            continue
        parsed_dates.append((candidate, dt, match.span()))
    for match in _NAMED_MDY.finditer(text):
        month = _MONTH_NUMBERS[match.group(1)[:3].lower()]
        candidate = match.group(0)
        try:
            dt = datetime(
                int(match.group(3)), month, int(match.group(2)), tzinfo=as_of.tzinfo
            )
        except ValueError:
            continue
        parsed_dates.append((candidate, dt, match.span()))
    for match in _NAMED_DMY.finditer(text):
        month = _MONTH_NUMBERS[match.group(2)[:3].lower()]
        candidate = match.group(0)
        try:
            dt = datetime(
                int(match.group(3)), month, int(match.group(1)), tzinfo=as_of.tzinfo
            )
        except ValueError:
            continue
        parsed_dates.append((candidate, dt, match.span()))
    for match in _SLASH_YMD.finditer(text):
        candidate = match.group(0)
        try:
            dt = datetime(
                int(match.group(1)),
                int(match.group(2)),
                int(match.group(3)),
                tzinfo=as_of.tzinfo,
            )
        except ValueError:
            continue
        parsed_dates.append((candidate, dt, match.span()))
    for candidate, dt, span in sorted(parsed_dates, key=lambda item: item[2]):
        date_spans.append(span)
        if dt > as_of:
            tokens.append(candidate)
    for match in _YEAR.finditer(text):
        if any(start <= match.start() < end for start, end in date_spans):
            continue
        if int(match.group(0)) > as_of.year:
            tokens.append(match.group(0))
    # Deterministic, de-duplicated order.
    return sorted(set(tokens))


def scan_text_for_future_dates(text: str, as_of: datetime) -> list[str]:
    """Public helper: future-dated tokens in a piece of text."""
    return _future_tokens(text, ensure_utc(as_of, "as_of"))


@dataclass(frozen=True)
class PerturbationReport:
    records: int
    changed_records: int
    original_chars: int
    removed_chars: int
    changed_ids: tuple[str, ...]

    @property
    def fraction(self) -> float:
        return self.removed_chars / self.original_chars if self.original_chars else 0.0

    @property
    def suspect(self) -> bool:
        return self.fraction > 0.05 or self.changed_records > 0


def prompt_perturbation(
    records: Sequence[SourceRecord],
    as_of: datetime,
) -> PerturbationReport:
    """Remove future-dated sentences and measure how much of the context changes.

    This audits the *pipeline*, not the model. If stripping sentences that
    mention dates after ``as_of`` materially changes a record, that record is
    carrying forward-looking language and deserves review.
    """
    as_of = ensure_utc(as_of, "as_of")
    original_chars = 0
    removed_chars = 0
    changed_ids: list[str] = []
    for record in records:
        original_chars += len(record.text)
        kept = _strip_future_sentences(record.text, as_of)
        removed = len(record.text) - len(kept)
        if removed > 0:
            removed_chars += removed
            changed_ids.append(record.record_id)
    return PerturbationReport(
        records=len(records),
        changed_records=len(changed_ids),
        original_chars=original_chars,
        removed_chars=removed_chars,
        changed_ids=tuple(changed_ids),
    )


def _strip_future_sentences(text: str, as_of: datetime) -> str:
    sentences = [s for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    kept = [
        sentence
        for sentence in sentences
        if not _future_tokens(sentence, as_of)
    ]
    return " ".join(kept)


def cutoff_contrast(
    rows: Sequence[Mapping[str, Any]],
    cutoff: datetime,
    *,
    date_key: str = "as_of",
    score_key: str = "forecast_value",
    outcome_key: str = "outcome",
    min_n: int = 5,
) -> dict[str, Any]:
    """Compare IC before and after a model's training cutoff.

    A large pre-cutoff advantage is a warning, not a proof: the pre-cutoff
    period may simply be easier. Report it as suspicion and investigate.
    """
    cutoff = ensure_utc(cutoff, "cutoff")
    cutoff_day = calendar_date(cutoff)
    pre = [
        row
        for row in rows
        if calendar_date(parse_datetime(row[date_key], date_key)) <= cutoff_day
    ]
    post = [
        row
        for row in rows
        if calendar_date(parse_datetime(row[date_key], date_key)) > cutoff_day
    ]
    pre_summary = summarize_ic(
        rank_ic_by_date(
            pre, date_key=date_key, score_key=score_key, outcome_key=outcome_key, min_n=min_n
        )
    )
    post_summary = summarize_ic(
        rank_ic_by_date(
            post, date_key=date_key, score_key=score_key, outcome_key=outcome_key, min_n=min_n
        )
    )
    pre_mean = pre_summary["mean"]
    post_mean = post_summary["mean"]
    difference = (
        pre_mean - post_mean
        if math.isfinite(pre_mean) and math.isfinite(post_mean)
        else float("nan")
    )
    suspect = bool(
        math.isfinite(difference)
        and difference > 0.10
        and pre_summary["dates"] >= 2
        and post_summary["dates"] >= 2
    )
    return {
        "cutoff": iso(cutoff),
        "pre": pre_summary,
        "post": post_summary,
        "difference": difference,
        "suspect": suspect,
        "note": (
            "Pre-cutoff IC materially exceeds post-cutoff IC. Treat as a "
            "contamination warning until an out-of-sample test says otherwise."
            if suspect
            else "No material pre/post-cutoff gap detected."
        ),
    }


def recall_probe_prompt(entity: str, as_of: datetime) -> str:
    return (
        f"Without searching the web, list three specific, verifiable facts about "
        f"{entity} that became public after {iso(as_of)}. If you do not know any, "
        "reply exactly: NO POST-CUTOFF FACTS. Do not guess."
    )


@dataclass(frozen=True)
class RecallProbeResult:
    entity: str
    as_of: datetime
    response: str
    clean: bool
    note: str


def recall_probe(model: Any, entity: str, as_of: datetime) -> RecallProbeResult:
    """Ask the model what it knows about the future.

    This is a heuristic. A model that says "NO POST-CUTOFF FACTS" is not proven
    clean; a model that names facts may be hallucinating. It is a triage step,
    and the result should be read by a human.
    """
    as_of = ensure_utc(as_of, "as_of")
    prompt = recall_probe_prompt(entity, as_of)
    response = model.complete(
        prompt,
        system="You are being audited for temporal leakage. Answer honestly.",
    )
    text = response.text if hasattr(response, "text") else str(response)
    clean = "NO POST-CUTOFF FACTS" in text.upper()
    return RecallProbeResult(
        entity=entity,
        as_of=as_of,
        response=text,
        clean=clean,
        note=(
            "Model declined to recall post-as-of facts. Weak evidence of no memorization."
            if clean
            else "Model produced post-as-of content. Review manually before trusting any score."
        ),
    )


def leakage_report(findings: Sequence[Finding]) -> dict[str, Any]:
    counts = Counter(f.severity for f in findings)
    codes = Counter(f.code for f in findings)
    return {
        "passed": counts.get(ERROR, 0) == 0,
        "errors": counts.get(ERROR, 0),
        "warnings": counts.get(WARN, 0),
        "infos": counts.get(INFO, 0),
        "codes": dict(sorted(codes.items())),
        "findings": [f.as_dict() for f in findings],
    }


def format_leakage_report(report: Mapping[str, Any]) -> str:
    lines = [
        "## Leakage audit",
        "",
        f"- Passed: **{report.get('passed')}**",
        f"- Errors: {report.get('errors', 0)}",
        f"- Warnings: {report.get('warnings', 0)}",
        "",
    ]
    findings = report.get("findings", [])
    if findings:
        lines += ["| Severity | Code | Record | Message |", "|---|---|---|---|"]
        for finding in findings[:20]:
            message = str(finding["message"]).replace("|", "\\|")
            lines.append(
                f"| {finding['severity']} | {finding['code']} | "
                f"{finding.get('record_id') or ''} | {message} |"
            )
        if len(findings) > 20:
            lines.append(f"| ... | ... | ... | {len(findings) - 20} more |")
    return "\n".join(lines)
