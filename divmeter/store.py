"""SQLite-backed point-in-time store.

Design notes
------------
* SQLite is deliberate. A research artifact should be one file that can be
  copied, diffed, hashed, and opened six months later without a server.
* The store never mutates a source record. Revisions are new rows.
* ``snapshot(as_of)`` selects, for each ``logical_id``, the newest version
  published on or before ``as_of``; ``valid_from``/``valid_to`` are warnings,
  never knowledge gates.
* ``snapshot(..., include_future=True)`` is the red-team mode used by the
  leakage demo. It is never the default.
"""

from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .errors import RecordConflict, SchemaError
from .schema import (
    DecisionRecord,
    ForecastRecord,
    RunRecord,
    Snapshot,
    SourceRecord,
    forecast_hash_for,
    outcome_event_hash_for,
)
from .timeutil import ensure_utc, iso, parse_datetime, utcnow
from .util import canonical_json, sha256_text, stable_id

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    record_id      TEXT PRIMARY KEY,
    logical_id     TEXT NOT NULL,
    source         TEXT NOT NULL,
    kind           TEXT NOT NULL,
    event_time     TEXT NOT NULL,
    published_at   TEXT NOT NULL,
    ingested_at    TEXT NOT NULL,
    valid_from     TEXT NOT NULL,
    valid_to       TEXT,
    version        INTEGER NOT NULL,
    url            TEXT,
    text           TEXT NOT NULL,
    payload_json   TEXT NOT NULL,
    content_hash   TEXT NOT NULL,
    UNIQUE (logical_id, version)
);

CREATE INDEX IF NOT EXISTS idx_sources_temporal
    ON sources (published_at, valid_from, valid_to);
CREATE INDEX IF NOT EXISTS idx_sources_logical
    ON sources (logical_id, published_at DESC);

CREATE TABLE IF NOT EXISTS runs (
    run_id         TEXT PRIMARY KEY,
    created_at     TEXT NOT NULL,
    status         TEXT NOT NULL,
    config_json    TEXT NOT NULL,
    manifest_json  TEXT NOT NULL,
    manifest_hash  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_id     TEXT PRIMARY KEY,
    run_id          TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    as_of           TEXT NOT NULL,
    entity          TEXT NOT NULL,
    question        TEXT NOT NULL,
    prompt          TEXT NOT NULL,
    prompt_hash     TEXT NOT NULL,
    context_hash    TEXT NOT NULL,
    context_ids_json TEXT NOT NULL,
    model           TEXT NOT NULL,
    model_version   TEXT,
    response_text   TEXT NOT NULL,
    response_json   TEXT,
    usage_json      TEXT,
    created_at      TEXT NOT NULL,
    cached          INTEGER NOT NULL DEFAULT 0,
    cache_key       TEXT NOT NULL DEFAULT '',
    response_hash   TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_decisions_run
    ON decisions (run_id, as_of, entity);

CREATE TABLE IF NOT EXISTS forecasts (
    forecast_id    TEXT PRIMARY KEY,
    decision_id    TEXT NOT NULL UNIQUE REFERENCES decisions(decision_id) ON DELETE CASCADE,
    kind           TEXT NOT NULL,
    value          REAL,
    horizon_end    TEXT,
    outcome        REAL,
    resolved_at    TEXT,
    meta_json      TEXT NOT NULL,
    forecast_hash  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_forecasts_decision
    ON forecasts (decision_id);

CREATE TABLE IF NOT EXISTS outcome_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id    TEXT NOT NULL REFERENCES decisions(decision_id) ON DELETE CASCADE,
    outcome        REAL NOT NULL,
    resolved_at    TEXT NOT NULL,
    recorded_at    TEXT NOT NULL,
    previous_hash  TEXT NOT NULL DEFAULT '',
    event_hash     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_outcome_events_decision
    ON outcome_events (decision_id, id);

CREATE TABLE IF NOT EXISTS response_cache (
    cache_key      TEXT PRIMARY KEY,
    model          TEXT NOT NULL,
    prompt_hash    TEXT NOT NULL,
    params_json    TEXT NOT NULL,
    response_text  TEXT NOT NULL,
    usage_json     TEXT,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,
    run_id      TEXT,
    event       TEXT NOT NULL,
    detail_json TEXT NOT NULL
);
"""


class Store:
    """A single-file point-in-time database."""

    def __init__(self, path: str | Path = "divmeter.sqlite3") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        # NORMAL is the right trade-off for a research store: durable across
        # process crashes, without an fsync on every one of thousands of rows.
        self._conn.execute("PRAGMA synchronous = NORMAL")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.executescript(_SCHEMA)
        self._migrate()
        self._conn.commit()

    def _migrate(self) -> None:
        decision_columns = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(decisions)")
        }
        if "cache_key" not in decision_columns:
            self._conn.execute(
                "ALTER TABLE decisions ADD COLUMN cache_key TEXT NOT NULL DEFAULT ''"
            )
        if "response_hash" not in decision_columns:
            self._conn.execute(
                "ALTER TABLE decisions ADD COLUMN response_hash TEXT NOT NULL DEFAULT ''"
            )
        forecast_columns = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(forecasts)")
        }
        if "forecast_hash" not in forecast_columns:
            self._conn.execute(
                "ALTER TABLE forecasts ADD COLUMN forecast_hash TEXT NOT NULL DEFAULT ''"
            )
        run_columns = {
            row["name"] for row in self._conn.execute("PRAGMA table_info(runs)")
        }
        if "manifest_hash" not in run_columns:
            self._conn.execute(
                "ALTER TABLE runs ADD COLUMN manifest_hash TEXT NOT NULL DEFAULT ''"
            )
        # Backfill outcome history for stores written before outcome_events
        # existed. Each legacy outcome becomes the first event in its chain.
        legacy = self._conn.execute(
            """
            SELECT f.decision_id, f.outcome, f.resolved_at, d.as_of
            FROM forecasts f
            JOIN decisions d ON d.decision_id = f.decision_id
            WHERE f.outcome IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM outcome_events e
                  WHERE e.decision_id = f.decision_id
              )
            ORDER BY f.decision_id
            """
        ).fetchall()
        for row in legacy:
            recorded_at = utcnow()
            resolved_at = (
                parse_datetime(row["resolved_at"], "resolved_at")
                if row["resolved_at"]
                else parse_datetime(row["as_of"], "as_of")
            )
            event_hash = outcome_event_hash_for(
                row["decision_id"],
                float(row["outcome"]),
                resolved_at,
                recorded_at,
                "",
            )
            self._conn.execute(
                """
                INSERT INTO outcome_events (
                    decision_id, outcome, resolved_at, recorded_at,
                    previous_hash, event_hash
                ) VALUES (?, ?, ?, ?, '', ?)
                """,
                (
                    row["decision_id"],
                    float(row["outcome"]),
                    iso(resolved_at),
                    iso(recorded_at),
                    event_hash,
                ),
            )
        # Backfill manifest integrity fields for runs written before 0.1.2.
        run_rows = self._conn.execute(
            "SELECT run_id, manifest_json, manifest_hash FROM runs"
        ).fetchall()
        for run_row in run_rows:
            try:
                manifest = json.loads(run_row["manifest_json"] or "{}")
            except Exception:
                continue
            if not isinstance(manifest, dict):
                continue
            changed = False
            if "outcomes" not in manifest:
                manifest["outcomes"] = self.outcome_anchor(run_row["run_id"])
                changed = True
            manifest_json = canonical_json(manifest)
            manifest_hash = sha256_text(manifest_json)
            if changed or run_row["manifest_hash"] != manifest_hash:
                self._conn.execute(
                    "UPDATE runs SET manifest_json = ?, manifest_hash = ? WHERE run_id = ?",
                    (manifest_json, manifest_hash, run_row["run_id"]),
                )

    # ------------------------------------------------------------------ life
    def close(self) -> None:
        # Make the .sqlite3 file self-contained for copying/archiving.
        try:
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        self._conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def _transaction(self):
        try:
            yield
        except Exception:
            self._conn.rollback()
            raise
        else:
            self._conn.commit()

    # --------------------------------------------------------------- sources
    def add_source(self, record: SourceRecord) -> SourceRecord:
        with self._transaction():
            return self._insert_source(record)

    def add_sources(self, records: Iterable[SourceRecord]) -> list[SourceRecord]:
        added: list[SourceRecord] = []
        with self._transaction():
            for record in records:
                added.append(self._insert_source(record))
        return added

    def _insert_source(self, record: SourceRecord) -> SourceRecord:
        if not isinstance(record, SourceRecord):
            raise TypeError("add_source expects a SourceRecord")
        existing = self._conn.execute(
            "SELECT * FROM sources WHERE record_id = ?", (record.record_id,)
        ).fetchone()
        if existing is not None:
            stored = self._row_to_source(existing)
            if stored.content_hash != record.content_hash:
                raise RecordConflict(
                    f"record_id {record.record_id!r} already exists with different content"
                )
            return stored
        try:
            self._conn.execute(
                """
                INSERT INTO sources (
                    record_id, logical_id, source, kind, event_time, published_at,
                    ingested_at, valid_from, valid_to, version, url, text,
                    payload_json, content_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.record_id,
                    record.logical_id,
                    record.source,
                    record.kind,
                    iso(record.event_time),
                    iso(record.published_at),
                    iso(record.ingested_at),
                    iso(record.valid_from),
                    iso(record.valid_to) if record.valid_to else None,
                    record.version,
                    record.url,
                    record.text,
                    canonical_json(dict(record.payload)),
                    record.content_hash,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise RecordConflict(
                f"logical_id={record.logical_id!r} version={record.version} already exists"
            ) from exc
        return record

    def snapshot(
        self,
        as_of: datetime,
        *,
        logical_ids: Sequence[str] | None = None,
        kinds: Sequence[str] | None = None,
        sources: Sequence[str] | None = None,
        include_future: bool = False,
        limit: int | None = None,
    ) -> Snapshot:
        """Reconstruct the knowable world at ``as_of``.

        ``include_future`` exists so a leakage test can prove what would have
        happened if the fence were removed. It marks the snapshot contaminated.
        """
        as_of = ensure_utc(as_of, "as_of")
        # An explicitly empty filter means "nothing", not "everything".
        for values in (logical_ids, kinds, sources):
            if values is not None and len(values) == 0:
                return Snapshot(as_of=as_of, records=(), excluded=())

        sql = "SELECT * FROM sources WHERE 1 = 1"
        params: list[Any] = []
        for column, values in (
            ("logical_id", logical_ids),
            ("kind", kinds),
            ("source", sources),
        ):
            if values is not None:
                placeholders = ",".join("?" for _ in values)
                sql += f" AND {column} IN ({placeholders})"
                params.extend(values)
        sql += " ORDER BY published_at, version, logical_id"
        rows = self._conn.execute(sql, params).fetchall()
        records = [self._row_to_source(row) for row in rows]

        if include_future:
            selected = self._latest_by_logical(records)
            excluded = tuple(r for r in records if not r.available_at(as_of))
            contaminated = any(not r.available_at(as_of) for r in selected)
            if limit is not None:
                excluded += tuple(selected[limit:])
                selected = selected[:limit]
            return Snapshot(
                as_of=as_of,
                records=tuple(selected),
                excluded=excluded,
                contaminated=contaminated,
            )

        known = [r for r in records if r.published_at <= as_of]
        future = [r for r in records if r.published_at > as_of]
        selected = self._latest_by_logical(known)
        excluded = tuple(future)
        if limit is not None and len(selected) > limit:
            excluded += tuple(selected[limit:])
            selected = selected[:limit]
        return Snapshot(
            as_of=as_of, records=tuple(selected), excluded=excluded
        )

    @staticmethod
    def _latest_by_logical(records: Iterable[SourceRecord]) -> list[SourceRecord]:
        best: dict[str, SourceRecord] = {}
        for record in records:
            current = best.get(record.logical_id)
            if current is None or (record.published_at, record.version) > (
                current.published_at,
                current.version,
            ):
                best[record.logical_id] = record
        return sorted(best.values(), key=lambda r: (r.published_at, r.logical_id))

    def list_sources(self, logical_id: str | None = None) -> list[SourceRecord]:
        if logical_id is None:
            rows = self._conn.execute(
                "SELECT * FROM sources ORDER BY logical_id, version"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM sources WHERE logical_id = ? ORDER BY version",
                (logical_id,),
            ).fetchall()
        return [self._row_to_source(row) for row in rows]

    def timeline(self, logical_id: str) -> list[SourceRecord]:
        return self.list_sources(logical_id)

    def count_sources(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM sources").fetchone()
        return int(row["n"])

    # ------------------------------------------------------------------ runs
    def save_run(self, run: RunRecord) -> None:
        manifest_json = canonical_json(dict(run.manifest))
        with self._transaction():
            self._conn.execute(
                """
                INSERT INTO runs (
                    run_id, created_at, status, config_json, manifest_json,
                    manifest_hash
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status = excluded.status,
                    config_json = excluded.config_json,
                    manifest_json = excluded.manifest_json,
                    manifest_hash = excluded.manifest_hash
                """,
                (
                    run.run_id,
                    iso(run.created_at),
                    run.status,
                    canonical_json(dict(run.config)),
                    manifest_json,
                    sha256_text(manifest_json),
                ),
            )

    def stored_manifest_hash(self, run_id: str) -> str:
        row = self._conn.execute(
            "SELECT manifest_hash FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        return str(row["manifest_hash"]) if row is not None else ""

    def get_run(self, run_id: str) -> RunRecord:
        row = self._conn.execute(
            "SELECT * FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"run not found: {run_id}")
        return RunRecord(
            run_id=row["run_id"],
            created_at=parse_datetime(row["created_at"], "created_at"),
            status=row["status"],
            config=json.loads(row["config_json"]),
            manifest=json.loads(row["manifest_json"]),
        )

    def list_runs(self) -> list[RunRecord]:
        rows = self._conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC"
        ).fetchall()
        return [
            RunRecord(
                run_id=row["run_id"],
                created_at=parse_datetime(row["created_at"], "created_at"),
                status=row["status"],
                config=json.loads(row["config_json"]),
                manifest=json.loads(row["manifest_json"]),
            )
            for row in rows
        ]

    # -------------------------------------------------------------- decisions
    def save_decision(self, decision: DecisionRecord) -> DecisionRecord:
        with self._transaction():
            existing = self._conn.execute(
                "SELECT * FROM decisions WHERE decision_id = ?",
                (decision.decision_id,),
            ).fetchone()
            if existing is not None:
                if existing["prompt_hash"] != decision.prompt_hash:
                    raise RecordConflict(
                        f"decision {decision.decision_id!r} exists with a different prompt"
                    )
                return self._row_to_decision(existing)
            self._conn.execute(
                """
                INSERT INTO decisions (
                    decision_id, run_id, as_of, entity, question, prompt,
                    prompt_hash, context_hash, context_ids_json, model,
                    model_version, response_text, response_json, usage_json,
                    created_at, cached, cache_key, response_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.decision_id,
                    decision.run_id,
                    iso(decision.as_of),
                    decision.entity,
                    decision.question,
                    decision.prompt,
                    decision.prompt_hash,
                    decision.context_hash,
                    canonical_json(list(decision.context_ids)),
                    decision.model,
                    decision.model_version,
                    decision.response_text,
                    canonical_json(dict(decision.response_json))
                    if decision.response_json is not None
                    else None,
                    canonical_json(dict(decision.usage))
                    if decision.usage is not None
                    else None,
                    iso(decision.created_at),
                    int(decision.cached),
                    decision.cache_key,
                    decision.response_hash,
                ),
            )
        return decision

    def get_decision(self, decision_id: str) -> DecisionRecord | None:
        row = self._conn.execute(
            "SELECT * FROM decisions WHERE decision_id = ?", (decision_id,)
        ).fetchone()
        return self._row_to_decision(row) if row is not None else None

    def save_forecast(self, forecast: ForecastRecord) -> ForecastRecord:
        """Store the parsed forecast for a decision.

        The forecast body (``kind``, ``value``, ``horizon_end``) is immutable:
        saving a different body for an existing decision raises
        :class:`RecordConflict`. Re-saving the same body preserves any outcome
        and resolution time already recorded; only metadata may be refreshed,
        and the owning run's manifest ledger is updated in the same
        transaction so verification remains true.
        """
        forecast_id = stable_id(forecast.decision_id, forecast.kind)
        with self._transaction():
            existing = self._conn.execute(
                "SELECT * FROM forecasts WHERE decision_id = ?",
                (forecast.decision_id,),
            ).fetchone()
            if existing is not None:
                existing_horizon = (
                    parse_datetime(existing["horizon_end"], "horizon_end")
                    if existing["horizon_end"]
                    else None
                )
                existing_hash = existing["forecast_hash"] or forecast_hash_for(
                    existing["decision_id"],
                    existing["kind"],
                    existing["value"],
                    existing_horizon,
                )
                expected_hash = forecast_hash_for(
                    forecast.decision_id,
                    forecast.kind,
                    forecast.value,
                    forecast.horizon_end,
                )
                if existing_hash != expected_hash:
                    raise RecordConflict(
                        f"forecast for decision {forecast.decision_id!r} already exists "
                        "with a different value, kind, or horizon; forecasts are immutable"
                    )
                self._conn.execute(
                    "UPDATE forecasts SET meta_json = ?, forecast_hash = ? "
                    "WHERE decision_id = ?",
                    (
                        canonical_json(dict(forecast.meta)),
                        existing_hash,
                        forecast.decision_id,
                    ),
                )
                self._refresh_run_ledger(forecast.decision_id)
                resolved_at = (
                    parse_datetime(existing["resolved_at"], "resolved_at")
                    if existing["resolved_at"]
                    else None
                )
                return ForecastRecord(
                    decision_id=existing["decision_id"],
                    kind=existing["kind"],
                    value=existing["value"],
                    horizon_end=existing_horizon,
                    outcome=existing["outcome"],
                    resolved_at=resolved_at,
                    meta=dict(forecast.meta),
                    forecast_hash=existing_hash,
                )
            self._conn.execute(
                """
                INSERT INTO forecasts (
                    forecast_id, decision_id, kind, value, horizon_end,
                    outcome, resolved_at, meta_json, forecast_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    forecast_id,
                    forecast.decision_id,
                    forecast.kind,
                    forecast.value,
                    iso(forecast.horizon_end) if forecast.horizon_end else None,
                    forecast.outcome,
                    iso(forecast.resolved_at) if forecast.resolved_at else None,
                    canonical_json(dict(forecast.meta)),
                    forecast.forecast_hash,
                ),
            )
            if forecast.outcome is not None:
                resolved = forecast.resolved_at or utcnow()
                self._insert_outcome_event(
                    forecast.decision_id, float(forecast.outcome), resolved
                )
                self._refresh_run_outcome_anchor(forecast.decision_id)
        return forecast

    def _insert_outcome_event(
        self, decision_id: str, outcome: float, resolved_at: datetime
    ) -> None:
        row = self._conn.execute(
            "SELECT event_hash FROM outcome_events WHERE decision_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (decision_id,),
        ).fetchone()
        previous_hash = row["event_hash"] if row is not None else ""
        recorded_at = utcnow()
        event_hash = outcome_event_hash_for(
            decision_id, outcome, resolved_at, recorded_at, previous_hash
        )
        self._conn.execute(
            """
            INSERT INTO outcome_events (
                decision_id, outcome, resolved_at, recorded_at,
                previous_hash, event_hash
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                float(outcome),
                iso(resolved_at),
                iso(recorded_at),
                previous_hash,
                event_hash,
            ),
        )

    def set_outcome(
        self,
        decision_id: str,
        outcome: float,
        resolved_at: datetime | None = None,
    ) -> None:
        """Record an outcome and append it to the decision's outcome history.

        A correction is allowed only as a new append-only event; the previous
        value stays in the hash chain, so verification can report revisions.
        """
        outcome_value = float(outcome)
        if not math.isfinite(outcome_value):
            raise ValueError("outcome must be a finite number")
        resolved = ensure_utc(resolved_at, "resolved_at") if resolved_at else utcnow()
        decision = self.get_decision(decision_id)
        if decision is not None and resolved < decision.as_of:
            raise ValueError(
                f"resolved_at {iso(resolved)} is before decision as_of {iso(decision.as_of)}"
            )
        with self._transaction():
            row = self._conn.execute(
                "SELECT decision_id, horizon_end FROM forecasts WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"no forecast for decision {decision_id!r}")
            if row["horizon_end"]:
                horizon_end = parse_datetime(row["horizon_end"], "horizon_end")
                if resolved < horizon_end:
                    raise ValueError(
                        f"resolved_at {iso(resolved)} is before outcome horizon "
                        f"{iso(horizon_end)}"
                    )
            self._insert_outcome_event(decision_id, outcome_value, resolved)
            self._conn.execute(
                "UPDATE forecasts SET outcome = ?, resolved_at = ? WHERE decision_id = ?",
                (outcome_value, iso(resolved), decision_id),
            )
            self._refresh_run_outcome_anchor(decision_id)

    def outcome_history(self, decision_id: str) -> list[dict[str, Any]]:
        """Append-only outcome events for a decision, oldest first."""
        rows = self._conn.execute(
            "SELECT * FROM outcome_events WHERE decision_id = ? ORDER BY id",
            (decision_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def outcome_anchor(self, run_id: str) -> dict[str, Any]:
        """Commitment over all outcome-event hashes in a run."""
        rows = self._conn.execute(
            """
            SELECT e.decision_id, e.event_hash
            FROM outcome_events e
            JOIN decisions d ON d.decision_id = e.decision_id
            WHERE d.run_id = ?
            ORDER BY e.decision_id, e.id
            """,
            (run_id,),
        ).fetchall()
        entries = [[row["decision_id"], row["event_hash"]] for row in rows]
        return {
            "events": len(entries),
            "root": sha256_text(canonical_json(entries)),
        }

    def _refresh_run_outcome_anchor(self, decision_id: str) -> None:
        decision = self._conn.execute(
            "SELECT run_id FROM decisions WHERE decision_id = ?", (decision_id,)
        ).fetchone()
        if decision is None:
            return
        run_id = decision["run_id"]
        run_row = self._conn.execute(
            "SELECT manifest_json FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if run_row is None:
            return
        try:
            manifest = json.loads(run_row["manifest_json"] or "{}")
        except Exception:
            manifest = {}
        if not isinstance(manifest, dict):
            manifest = {}
        manifest["outcomes"] = self.outcome_anchor(run_id)
        manifest_json = canonical_json(manifest)
        self._conn.execute(
            "UPDATE runs SET manifest_json = ?, manifest_hash = ? WHERE run_id = ?",
            (manifest_json, sha256_text(manifest_json), run_id),
        )

    def _refresh_run_ledger(self, decision_id: str) -> None:
        """Recompute a run's ledger hash after a metadata-only change.

        ``run_ledger_entries`` includes forecast metadata. Refreshing metadata
        on an existing forecast therefore changes the ledger; update the owning
        run's manifest in the same transaction so ``verify`` still passes.
        """
        decision = self._conn.execute(
            "SELECT run_id FROM decisions WHERE decision_id = ?", (decision_id,)
        ).fetchone()
        if decision is None:
            return
        run_id = decision["run_id"]
        run_row = self._conn.execute(
            "SELECT manifest_json FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if run_row is None:
            return
        try:
            manifest = json.loads(run_row["manifest_json"] or "{}")
        except Exception:
            manifest = {}
        if not isinstance(manifest, dict) or not manifest:
            return
        manifest["ledger"] = self.run_ledger_hash(run_id)
        manifest_json = canonical_json(manifest)
        self._conn.execute(
            "UPDATE runs SET manifest_json = ?, manifest_hash = ? WHERE run_id = ?",
            (manifest_json, sha256_text(manifest_json), run_id),
        )

    def decisions_for_run(self, run_id: str) -> list[DecisionRecord]:
        rows = self._conn.execute(
            "SELECT * FROM decisions WHERE run_id = ? ORDER BY as_of, entity",
            (run_id,),
        ).fetchall()
        return [self._row_to_decision(row) for row in rows]

    def run_ledger_entries(self, run_id: str) -> list[dict[str, Any]]:
        """Canonical, sorted decision/forecast rows covered by a run manifest."""
        entries: list[dict[str, Any]] = []
        for row in self.joined(run_id):
            meta_json = row.get("forecast_meta_json")
            entries.append(
                {
                    "decision_id": row["decision_id"],
                    "prompt_hash": row["prompt_hash"],
                    "context_hash": row["context_hash"],
                    "response_hash": row["response_hash"],
                    "model": row["model"],
                    "model_version": row["model_version"],
                    "forecast_kind": row["forecast_kind"],
                    "forecast_value": row["forecast_value"],
                    "horizon_end": row["horizon_end"],
                    "forecast_hash": row["forecast_hash"],
                    "forecast_meta": json.loads(meta_json) if meta_json else None,
                }
            )
        entries.sort(key=lambda item: item["decision_id"])
        return entries

    def run_ledger_hash(self, run_id: str) -> str:
        """Hash the run's decisions and forecast bodies for manifest checking."""
        return sha256_text(canonical_json(self.run_ledger_entries(run_id)))

    def joined(self, run_id: str) -> list[dict[str, Any]]:
        """Decisions left-joined to their forecasts, as plain dictionaries."""
        rows = self._conn.execute(
            """
            SELECT d.decision_id, d.run_id, d.as_of, d.entity, d.question,
                   d.prompt, d.prompt_hash, d.context_hash, d.context_ids_json,
                   d.model, d.model_version, d.response_text, d.response_json,
                   d.usage_json, d.created_at, d.cached, d.cache_key,
                   d.response_hash,
                   f.kind AS forecast_kind,
                   f.value AS forecast_value,
                   f.outcome AS outcome,
                   f.horizon_end AS horizon_end,
                   f.resolved_at AS resolved_at,
                   f.meta_json AS forecast_meta_json,
                   f.forecast_hash AS forecast_hash
            FROM decisions d
            LEFT JOIN forecasts f ON f.decision_id = d.decision_id
            WHERE d.run_id = ?
            ORDER BY d.as_of, d.entity
            """,
            (run_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    # ---------------------------------------------------------------- caching
    def cache_get(self, cache_key: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM response_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        if row is None:
            return None
        return {
            "cache_key": row["cache_key"],
            "model": row["model"],
            "prompt_hash": row["prompt_hash"],
            "params_json": row["params_json"],
            "response_text": row["response_text"],
            "usage": json.loads(row["usage_json"]) if row["usage_json"] else None,
            "created_at": parse_datetime(row["created_at"], "created_at"),
        }

    def cache_put(
        self,
        cache_key: str,
        *,
        model: str,
        prompt_hash: str,
        params: Mapping[str, Any],
        response_text: str,
        usage: Mapping[str, Any] | None = None,
    ) -> None:
        with self._transaction():
            self._conn.execute(
                """
                INSERT OR REPLACE INTO response_cache (
                    cache_key, model, prompt_hash, params_json,
                    response_text, usage_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_key,
                    model,
                    prompt_hash,
                    canonical_json(dict(params)),
                    response_text,
                    canonical_json(dict(usage)) if usage is not None else None,
                    iso(utcnow()),
                ),
            )

    # ------------------------------------------------------------------- logs
    def log(self, event: str, detail: Mapping[str, Any], run_id: str | None = None) -> None:
        with self._transaction():
            self._conn.execute(
                "INSERT INTO audit_log (at, run_id, event, detail_json) VALUES (?, ?, ?, ?)",
                (iso(utcnow()), run_id, event, canonical_json(dict(detail))),
            )

    def audit_entries(self, run_id: str | None = None) -> list[dict[str, Any]]:
        if run_id is None:
            rows = self._conn.execute(
                "SELECT * FROM audit_log ORDER BY id"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM audit_log WHERE run_id = ? ORDER BY id", (run_id,)
            ).fetchall()
        return [
            {
                "id": row["id"],
                "at": row["at"],
                "run_id": row["run_id"],
                "event": row["event"],
                "detail": json.loads(row["detail_json"]),
            }
            for row in rows
        ]

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _row_to_source(row: sqlite3.Row) -> SourceRecord:
        return SourceRecord(
            logical_id=row["logical_id"],
            source=row["source"],
            kind=row["kind"],
            event_time=parse_datetime(row["event_time"], "event_time"),
            published_at=parse_datetime(row["published_at"], "published_at"),
            text=row["text"],
            payload=json.loads(row["payload_json"]),
            url=row["url"],
            version=int(row["version"]),
            valid_from=parse_datetime(row["valid_from"], "valid_from"),
            valid_to=parse_datetime(row["valid_to"], "valid_to") if row["valid_to"] else None,
            ingested_at=parse_datetime(row["ingested_at"], "ingested_at"),
            record_id=row["record_id"],
            content_hash=row["content_hash"],
        )

    @staticmethod
    def _row_to_decision(row: sqlite3.Row) -> DecisionRecord:
        return DecisionRecord(
            decision_id=row["decision_id"],
            run_id=row["run_id"],
            as_of=parse_datetime(row["as_of"], "as_of"),
            entity=row["entity"],
            question=row["question"],
            prompt=row["prompt"],
            prompt_hash=row["prompt_hash"],
            context_hash=row["context_hash"],
            context_ids=tuple(json.loads(row["context_ids_json"])),
            model=row["model"],
            model_version=row["model_version"],
            response_text=row["response_text"],
            response_json=json.loads(row["response_json"]) if row["response_json"] else None,
            usage=json.loads(row["usage_json"]) if row["usage_json"] else None,
            created_at=parse_datetime(row["created_at"], "created_at"),
            cached=bool(row["cached"]),
            cache_key=row["cache_key"] or "",
            # Recompute on read; verify compares against the stored column.
            response_hash="",
        )
