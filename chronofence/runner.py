"""Deterministic experiment runner.

One decision = one (date, entity) pair. The runner:

* builds a snapshot for the date (strict by default),
* selects the entity's records,
* renders a hashed prompt,
* returns a cached response when the same model + prompt + parameters were
  already called,
* stores the decision and the parsed forecast,
* writes a manifest with snapshot hashes and leakage findings.

A rerun with the same inputs is idempotent. Decisions are immutable: if a
decision already exists, its stored response is reused and the forecast is
derived from that stored text, never from a newer provider response.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import __version__
from .errors import RecordConflict, TemporalLeakError
from .leakage import ERROR, WARN, Finding, audit_context, leakage_report
from .models import Model, ModelResponse, parse_json_object
from .prompt import (
    DEFAULT_TEMPLATE,
    ContextBundle,
    PromptTemplate,
    build_prompt,
)
from .scope import (
    ENTITY_KEYS as _ENTITY_KEYS,
    record_matches_entity as _entity_filter,
    tagged_entity as _tagged_entity,
)
from .util import callable_fingerprint
from .schema import DecisionRecord, ForecastRecord, RunRecord, SourceRecord
from .store import Store
from .timeutil import (
    date_key,
    end_of_day,
    ensure_utc,
    is_date_only,
    iso,
    parse_datetime,
    utcnow,
)
from .util import canonical_json, sha256_text, stable_id

def cache_key_for(
    model_fingerprint: Mapping[str, Any],
    prompt_hash: str,
    context_hash: str,
    as_of: datetime,
    entity: str,
    params: Mapping[str, Any],
) -> str:
    return sha256_text(
        canonical_json(
            {
                "model": dict(model_fingerprint),
                "prompt_hash": prompt_hash,
                "context_hash": context_hash,
                "as_of": iso(as_of),
                "entity": entity,
                "params": dict(params),
                "chronofence_version": __version__,
            }
        )
    )


@dataclass
class RunResult:
    run_id: str
    decisions: int
    cached: int
    manifest: dict[str, Any]
    findings: list[Finding] = field(default_factory=list)

    @property
    def passed_leakage(self) -> bool:
        return not any(f.severity == ERROR for f in self.findings)


class Runner:
    def __init__(
        self,
        store: Store,
        model: Model,
        *,
        question: str,
        parser: Callable[[str], Any],
        template: PromptTemplate = DEFAULT_TEMPLATE,
        strict: bool = True,
        cache: bool = True,
        params: Mapping[str, Any] | None = None,
        record_filter: Callable[[SourceRecord, str, datetime], bool] | None = None,
        record_filter_id: str | None = None,
        progress: Callable[[int, int, datetime, str], None] | None = None,
        model_cutoff: datetime | str | None = None,
        cutoff_policy: str = "warn",
        horizon_days: int = 0,
        allow_untagged: bool = False,
    ) -> None:
        if cutoff_policy not in {"warn", "error", "allow"}:
            raise ValueError("cutoff_policy must be 'warn', 'error', or 'allow'")
        if horizon_days < 0:
            raise ValueError("horizon_days must be non-negative")
        self.horizon_days = horizon_days
        self.allow_untagged = allow_untagged
        self.store = store
        self.model = model
        self.model_version = getattr(model, "version", None)
        self.model_fingerprint = (
            model.fingerprint()
            if hasattr(model, "fingerprint")
            else {"id": model.id, "version": self.model_version}
        )
        self.question = question
        self.parser = parser
        self.parser_fingerprint = callable_fingerprint(parser)
        self.template = template
        self.strict = strict
        self.cache = cache
        self.params = dict(params or {})
        self.record_filter = record_filter
        self.record_filter_id = record_filter_id or (
            "default" if record_filter is None else getattr(record_filter, "__qualname__", "custom")
        )
        self.progress = progress
        raw_cutoff = model_cutoff if model_cutoff is not None else getattr(model, "cutoff", None)
        if raw_cutoff is None:
            self.model_cutoff = None
        else:
            parsed = parse_datetime(raw_cutoff, "model_cutoff")
            # A date-only cutoff means the whole day, not midnight.
            self.model_cutoff = end_of_day(parsed) if is_date_only(raw_cutoff) else ensure_utc(parsed, "model_cutoff")
        self.cutoff_policy = cutoff_policy

    def run(
        self,
        dates: Sequence[datetime | str],
        entities: Sequence[str],
        *,
        filters: Mapping[str, Sequence[str]] | None = None,
        run_id: str | None = None,
    ) -> RunResult:
        dates = [ensure_utc(parse_datetime(d, "date"), "date") for d in dates]
        dates = list(dict.fromkeys(dates))
        entities = list(dict.fromkeys(entities))
        filters = {
            key: list(value)
            for key, value in (filters or {}).items()
            if value is not None
        }
        if not dates or not entities:
            raise ValueError("run needs at least one date and one entity")

        signature = {
            "question": self.question,
            "parser_fingerprint": self.parser_fingerprint,
            "template": self.template.hash,
            "model": self.model.id,
            "model_version": self.model_version,
            "model_fingerprint": self.model_fingerprint,
            "chronofence_version": __version__,
            "strict": self.strict,
            "cache": self.cache,
            "params": self.params,
            "filters": filters,
            "dates": [iso(d) for d in dates],
            "entities": entities,
            "record_filter": self.record_filter_id,
            "model_cutoff": iso(self.model_cutoff) if self.model_cutoff else None,
            "cutoff_policy": self.cutoff_policy,
            "horizon_days": self.horizon_days,
            "allow_untagged": self.allow_untagged,
        }
        run_id = run_id or "run_" + sha256_text(canonical_json(signature))[:16]
        started = utcnow()
        config = {
            "question": self.question,
            "parser_fingerprint": self.parser_fingerprint,
            "template": {
                "name": self.template.name,
                "version": self.template.version,
                "hash": self.template.hash,
                "system": self.template.system,
                "user": self.template.user,
            },
            "model": {
                "id": self.model.id,
                "version": self.model_version,
            },
            "model_fingerprint": self.model_fingerprint,
            "chronofence_version": __version__,
            "strict": self.strict,
            "cache": self.cache,
            "params": self.params,
            "filters": filters,
            "dates": [iso(d) for d in dates],
            "entities": entities,
            "record_filter": self.record_filter_id,
            "model_cutoff": iso(self.model_cutoff) if self.model_cutoff else None,
            "cutoff_policy": self.cutoff_policy,
            "horizon_days": self.horizon_days,
            "allow_untagged": self.allow_untagged,
        }
        try:
            existing_run = self.store.get_run(run_id)
        except KeyError:
            existing_run = None
        existing_complete = existing_run is not None and existing_run.status == "complete"
        if existing_complete:
            if canonical_json(dict(existing_run.config)) != canonical_json(config):
                raise RecordConflict(
                    f"run_id {run_id!r} already exists with a different config; "
                    "use a new run_id"
                )
        if not existing_complete:
            self.store.save_run(RunRecord(run_id, started, "running", config, {}))

        findings: list[Finding] = []
        if not self.strict:
            findings.append(
                Finding(
                    code="non_strict_run",
                    severity=ERROR,
                    message=(
                        "run was executed with strict=False; future records may have "
                        "entered the context and the scores are red-team evidence, not results"
                    ),
                    detail={"strict": False},
                )
            )

        snapshot_hashes: dict[str, str] = {}
        counts = {
            "decisions": 0,
            "cached": 0,
            "errors": 0,
            "excluded_records": 0,
            "unparsed": 0,
        }
        untagged_seen: set[str] = set()
        late_ingest_seen: set[str] = set()
        contaminated_any = False
        total = len(dates) * len(entities)
        done = 0

        try:
            for date in dates:
                snapshot = self.store.snapshot(
                    date,
                    include_future=not self.strict,
                    **filters,
                )
                snapshot_hashes[iso(date)] = snapshot.hash
                counts["excluded_records"] += len(snapshot.excluded)
                contaminated_any = contaminated_any or snapshot.contaminated
                if snapshot.contaminated:
                    findings.append(
                        Finding(
                            code="contaminated_snapshot",
                            severity=ERROR,
                            message=(
                                f"snapshot {iso(date)} is contaminated: it contains "
                                "records that were not public at the decision time"
                            ),
                            detail={"as_of": iso(date)},
                        )
                    )

                for entity in entities:
                    if self.record_filter is None:
                        records = tuple(
                            record
                            for record in snapshot.records
                            if _entity_filter(
                                record, entity, date, allow_untagged=True
                            )
                        )
                    else:
                        records = tuple(
                            record
                            for record in snapshot.records
                            if self.record_filter(record, entity, date)
                        )
                    if not self.allow_untagged:
                        untagged = [
                            record
                            for record in records
                            if _tagged_entity(record) is None
                            and record.payload.get("shared") is not True
                        ]
                        if untagged:
                            for record in untagged:
                                untagged_seen.add(record.record_id)
                            records = tuple(
                                record for record in records if record not in untagged
                            )
                    for record in records:
                        if record.ingested_at > date:
                            late_ingest_seen.add(record.record_id)

                    observation_end = date + timedelta(days=self.horizon_days)
                    if (
                        self.model_cutoff is not None
                        and date_key(observation_end) <= date_key(self.model_cutoff)
                        and self.cutoff_policy != "allow"
                    ):
                        severity = ERROR if self.cutoff_policy == "error" else WARN
                        finding = Finding(
                            code="pre_cutoff_decision",
                            severity=severity,
                            message=(
                                f"outcome window ending {iso(observation_end)} falls on or "
                                f"before the model cutoff {iso(self.model_cutoff)}; the model "
                                "may already know the outcome"
                            ),
                            detail={
                                "as_of": iso(date),
                                "observation_end": iso(observation_end),
                                "model_cutoff": iso(self.model_cutoff),
                            },
                        )
                        findings.append(finding)
                        if severity == ERROR:
                            self.store.log(
                                "cutoff_violation", finding.as_dict(), run_id
                            )
                            raise TemporalLeakError(
                                "decision falls inside the model's training window",
                                findings=[finding],
                            )
                    # Audit what this prompt can actually see, not the whole
                    # database.
                    context_findings = audit_context(records, date)
                    findings.extend(context_findings)
                    if any(f.severity == ERROR for f in context_findings):
                        self.store.log(
                            "leakage_detected",
                            leakage_report(context_findings),
                            run_id,
                        )
                    bundle = ContextBundle(
                        as_of=date,
                        entity=entity,
                        records=records,
                        snapshot_hash=snapshot.hash,
                    )
                    prompt = build_prompt(self.template, bundle, self.question)
                    cache_key = cache_key_for(
                        self.model_fingerprint,
                        prompt.hash,
                        prompt.context_hash,
                        date,
                        entity,
                        self.params,
                    )
                    decision_id = "dec_" + stable_id(
                        run_id,
                        iso(date),
                        entity,
                        prompt.hash,
                        self.model_version or "",
                    )
                    existing = self.store.get_decision(decision_id)
                    if existing is not None:
                        if existing.prompt_hash != prompt.hash:
                            raise RecordConflict(
                                f"decision {decision_id!r} exists with a different prompt"
                            )
                        response_text = existing.response_text
                        usage = dict(existing.usage or {})
                        model_name = existing.model
                        was_cached = True
                        counts["cached"] += 1
                    else:
                        cached = self.store.cache_get(cache_key) if self.cache else None
                        if cached is not None:
                            response_text = cached["response_text"]
                            usage = cached["usage"] or {}
                            model_name = self.model.id
                            was_cached = True
                            counts["cached"] += 1
                        else:
                            response: ModelResponse = self.model.complete(
                                prompt.user,
                                system=prompt.system,
                                **self.params,
                            )
                            response_text = response.text
                            usage = dict(response.usage)
                            model_name = response.model or self.model.id
                            was_cached = False
                            if self.cache:
                                self.store.cache_put(
                                    cache_key,
                                    model=self.model.id,
                                    prompt_hash=prompt.hash,
                                    params=self.params,
                                    response_text=response_text,
                                    usage=usage,
                                )

                    try:
                        response_json = parse_json_object(response_text)
                    except ValueError:
                        response_json = None

                    decision = DecisionRecord(
                        decision_id=decision_id,
                        run_id=run_id,
                        as_of=date,
                        entity=entity,
                        question=self.question,
                        prompt=prompt.text,
                        prompt_hash=prompt.hash,
                        context_hash=prompt.context_hash,
                        context_ids=tuple(r.record_id for r in records),
                        model=model_name,
                        model_version=self.model_version,
                        response_text=response_text,
                        response_json=response_json,
                        usage=usage,
                        created_at=utcnow(),
                        cached=was_cached,
                        cache_key=cache_key,
                    )
                    stored = self.store.save_decision(decision)

                    # The forecast must be derived from the persisted decision,
                    # not from a response that was not stored. A parse failure
                    # is recorded as an explicit warning and counted; it must
                    # not silently disappear from the effective sample.
                    horizon_end = observation_end if self.horizon_days else None
                    parse_error: str | None = None
                    try:
                        value, kind, meta = self._parse_forecast(stored.response_text)
                        if value is not None and not math.isfinite(float(value)):
                            raise ValueError(f"forecast value is not finite: {value!r}")
                        forecast = ForecastRecord(
                            decision_id=decision_id,
                            kind=kind,
                            value=value,
                            horizon_end=horizon_end,
                            meta=meta,
                        )
                    except Exception as exc:
                        parse_error = f"{type(exc).__name__}: {exc}"
                        value, kind = None, "score"
                        meta = {"parse_error": parse_error}
                        forecast = ForecastRecord(
                            decision_id=decision_id,
                            kind=kind,
                            value=None,
                            horizon_end=horizon_end,
                            meta=meta,
                        )
                    if value is None:
                        counts["unparsed"] += 1
                        message = (
                            f"decision {decision_id} has no usable forecast"
                            + (f": {parse_error}" if parse_error else " (parser returned None)")
                        )
                        findings.append(
                            Finding(
                                code="unparsed_forecast",
                                severity=WARN,
                                message=message,
                                detail={
                                    "decision_id": decision_id,
                                    "as_of": iso(date),
                                    "entity": entity,
                                    "error": parse_error,
                                },
                            )
                        )
                        self.store.log(
                            "unparsed_forecast",
                            {"decision_id": decision_id, "error": parse_error},
                            run_id,
                        )
                    self.store.save_forecast(forecast)
                    counts["decisions"] += 1
                    done += 1
                    if self.progress:
                        self.progress(done, total, date, entity)
        except Exception as exc:
            counts["errors"] = sum(1 for f in findings if f.severity == ERROR)
            failed_manifest = {
                "chronofence_version": __version__,
                "config": config,
                "started_at": iso(started),
                "finished_at": iso(utcnow()),
                "error": f"{type(exc).__name__}: {exc}",
                "counts": counts,
                "snapshot_hashes": snapshot_hashes,
                "strict": self.strict,
                "contaminated": contaminated_any,
                "leakage": leakage_report(findings),
                "outcomes": self.store.outcome_anchor(run_id),
                "ledger": self.store.run_ledger_hash(run_id),
            }
            if not existing_complete:
                self.store.save_run(
                    RunRecord(run_id, started, "failed", config, failed_manifest)
                )
            raise

        if late_ingest_seen:
            findings.append(
                Finding(
                    code="late_ingest",
                    severity=WARN,
                    message=(
                        f"{len(late_ingest_seen)} record(s) were ingested after the "
                        "decision date; if this is a backfill, the run is a historical "
                        "reconstruction, not a real-time replication"
                    ),
                    detail={"record_ids": sorted(late_ingest_seen)[:20]},
                )
            )
        if untagged_seen:
            findings.append(
                Finding(
                    code="untagged_record",
                    severity=WARN,
                    message=(
                        f"{len(untagged_seen)} record(s) had no entity tag and were "
                        "excluded from entity contexts; tag them or set "
                        "payload['shared']=True for a genuinely shared fact, or "
                        "allow_untagged=True"
                    ),
                    detail={"record_ids": sorted(untagged_seen)[:20]},
                )
            )

        counts["errors"] = sum(1 for f in findings if f.severity == ERROR)
        leakage = leakage_report(findings)
        manifest = {
            "chronofence_version": __version__,
            "config": config,
            "started_at": iso(started),
            "finished_at": iso(utcnow()),
            "snapshot_hashes": snapshot_hashes,
            "counts": counts,
            "strict": self.strict,
            "contaminated": contaminated_any,
            "leakage": leakage,
            "outcomes": self.store.outcome_anchor(run_id),
            "ledger": self.store.run_ledger_hash(run_id),
        }
        self.store.save_run(
            RunRecord(run_id, started, "complete", config, manifest)
        )
        return RunResult(
            run_id=run_id,
            decisions=counts["decisions"],
            cached=counts["cached"],
            manifest=manifest,
            findings=findings,
        )

    def _parse_forecast(self, text: str) -> tuple[float | None, str, dict[str, Any]]:
        parsed = self.parser(text)
        if isinstance(parsed, Mapping):
            value = parsed.get("value", parsed.get("score"))
            kind = str(parsed.get("kind", "score"))
            meta = {
                k: v
                for k, v in parsed.items()
                if k not in {"value", "score", "kind"}
            }
            return (float(value) if value is not None else None), kind, meta
        if parsed is None:
            return None, "score", {}
        return float(parsed), "score", {}
