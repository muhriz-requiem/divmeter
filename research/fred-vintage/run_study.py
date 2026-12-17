"""FRED / ALFRED vintage-discipline pilot using Divmeter 0.2.0.

The committed results were generated with the working-name predecessor
Chronofence 0.1.2; the code path is unchanged.

This is a research probe, not a package feature. It uses the shipped
``FredConnector``, ``HttpClient``, ``Store``, and ``audit_context`` against
live FRED/ALFRED data. It requires a free FRED API key in ``FRED_API_KEY``
(or passed to the process environment by the caller). The key is never
written to disk, printed, or stored in the result files.

Run from the repository root:

    $env:FRED_API_KEY = "..."
    python research/fred-vintage/run_study.py
    python research/fred-vintage/run_study.py --out some/other/dir

The pilot has three parts:

1. Calendar match: do ALFRED vintage dates equal FRED release-calendar dates
   for the same series and window?
2. Mapping boundary: does a strict snapshot exclude a new observation on the
   day before its release and include it on the release date, with zero
   leakage errors?
3. Revision materiality and a mis-stamped "latest join": how much do values
   change between first archived release and latest vintage, and what happens
   when a pipeline joins latest-vintage values by observation date (the
   monotone period label) instead of querying the vintage?
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from divmeter import SourceRecord, Store, parse_datetime
from divmeter.connectors.base import HttpClient
from divmeter.connectors.fred import FredConnector
from divmeter.leakage import audit_context

HERE = Path(__file__).resolve().parent
WINDOW_START = "2019-01-01"
WINDOW_END = "2023-12-31"
LATEST_AS_OF = "2026-12-16"
OBS_START = "2018-01-01"
OBS_END = "2023-12-31"

SERIES = (
    {
        "series_id": "GDPC1",
        "release_id": 53,
        "release_name": "Gross Domestic Product",
        "description": "Real Gross Domestic Product (quarterly, SAAR, chained dollars)",
        "period_months": 3,
        "change_measure": "pct_change",
    },
    {
        "series_id": "UNRATE",
        "release_id": 50,
        "release_name": "Employment Situation",
        "description": "Unemployment Rate (monthly, percent, seasonally adjusted)",
        "period_months": 1,
        "change_measure": "pp_change",
    },
    {
        "series_id": "CPIAUCSL",
        "release_id": 10,
        "release_name": "Consumer Price Index",
        "description": "CPI for All Urban Consumers: All Items (monthly, SA, index 1982-84=100)",
        "period_months": 1,
        "change_measure": "pct_change",
    },
)


def _jsonable(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def _iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _percentile(values: Sequence[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _previous_period(observation_date: str, months_back: int) -> str:
    parsed = date.fromisoformat(observation_date)
    total_months = parsed.year * 12 + (parsed.month - 1) - months_back
    year, month_zero = divmod(total_months, 12)
    return f"{year:04d}-{month_zero + 1:02d}-01"


def _value_from_row(row: Mapping[str, Any]) -> float | None:
    raw = row.get("value")
    if raw in (None, "", "."):
        return None
    return float(raw)


def _records_by_date(records: Iterable[SourceRecord]) -> dict[str, float | None]:
    values: dict[str, float | None] = {}
    for record in records:
        key = str(record.payload.get("date") or "").strip()
        if key:
            values[key] = record.payload.get("value")
    return values


def _latest_observation(records: Sequence[SourceRecord]) -> SourceRecord | None:
    usable = [r for r in records if r.payload.get("value") is not None]
    if not usable:
        return None
    return max(usable, key=lambda r: (r.event_time, r.logical_id))


def _audit_codes(records: Sequence[SourceRecord], as_of: datetime) -> tuple[int, int, dict[str, int]]:
    findings = audit_context(records, as_of)
    codes = Counter(f.code for f in findings)
    errors = sum(1 for f in findings if f.severity == "error")
    warnings = sum(1 for f in findings if f.severity == "warn")
    return errors, warnings, dict(sorted(codes.items()))


def _fetch_vintage_records(
    connector: FredConnector,
    series_id: str,
    vintage: str,
) -> list[SourceRecord]:
    records = connector.fetch(
        series_id,
        as_of=vintage,
        observation_start=OBS_START,
        observation_end=OBS_END,
    )
    if connector.last_errors:
        raise RuntimeError(
            f"FRED partial errors while fetching {series_id} at {vintage}: "
            f"{connector.last_errors[:2]}"
        )
    for record in records:
        if record.payload.get("vintage_date") != vintage:
            raise AssertionError(
                f"expected vintage_date={vintage}, got {record.payload.get('vintage_date')!r}"
            )
        if record.payload.get("published_at_basis") != "vintage_date":
            raise AssertionError("explicit as_of must use published_at_basis=vintage_date")
        if record.published_at != parse_datetime(vintage):
            raise AssertionError("explicit as_of must map published_at to the vintage date")
    return records


def _latest_join_records(records: Sequence[SourceRecord]) -> list[SourceRecord]:
    """Simulate a naive latest-vintage join keyed by observation period date.

    The values are the pinned latest-vintage values, but ``published_at`` is
    asserted to be the observation's own period-start date. This is the macro
    version of an asserted-timestamp / event-date join, not connector output.
    """

    joined: list[SourceRecord] = []
    for record in records:
        if record.payload.get("value") is None:
            continue
        payload = dict(record.payload)
        payload["published_at_basis"] = "event_time_asserted_research_leak"
        payload["original_vintage_date"] = record.payload.get("vintage_date")
        joined.append(
            SourceRecord(
                logical_id=record.logical_id,
                source=record.source,
                kind=record.kind,
                event_time=record.event_time,
                published_at=record.event_time,
                text=record.text,
                payload=payload,
                url=record.url,
                version=1,
                valid_from=record.event_time,
            )
        )
    return joined


def calendar_match(
    connector: FredConnector,
    spec: Mapping[str, Any],
    window_vintages: Sequence[str],
) -> dict[str, Any]:
    series_id = spec["series_id"]
    release_rows = connector.release_dates(
        release_id=int(spec["release_id"]),
        realtime_start=WINDOW_START,
        realtime_end=WINDOW_END,
        limit=10000,
    )
    release_dates = sorted(
        {
            str(row.get("date"))
            for row in release_rows
            if row.get("date")
        }
    )
    vintages = set(window_vintages)
    release_set = set(release_dates)
    matched = sorted(vintages & release_set)
    vintages_without_release = sorted(vintages - release_set)
    release_without_vintage = sorted(release_set - vintages)
    return {
        "series_id": series_id,
        "release_id": spec["release_id"],
        "release_name": spec["release_name"],
        "window_start": WINDOW_START,
        "window_end": WINDOW_END,
        "n_vintages": len(vintages),
        "n_release_dates": len(release_dates),
        "n_matched": len(matched),
        "n_vintages_without_release_date": len(vintages_without_release),
        "n_release_dates_without_vintage": len(release_without_vintage),
        "vintages_without_release_date": vintages_without_release,
        "release_dates_without_vintage": release_without_vintage,
    }


def mapping_probe(
    connector: FredConnector,
    spec: Mapping[str, Any],
    release_day: str,
) -> dict[str, Any]:
    """Strict snapshot before/at the first release in the window."""

    series_id = spec["series_id"]
    day_before = (date.fromisoformat(release_day) - timedelta(days=1)).isoformat()
    before_records = _fetch_vintage_records(connector, series_id, day_before)
    release_records = _fetch_vintage_records(connector, series_id, release_day)

    store = Store(":memory:")
    store.add_sources(before_records)
    store.add_sources(release_records)
    before_as_of = parse_datetime(release_day) - timedelta(seconds=1)
    release_as_of = parse_datetime(release_day)
    snapshot_before = store.snapshot(before_as_of)
    snapshot_release = store.snapshot(release_as_of)
    latest_before = _latest_observation(snapshot_before.records)
    latest_release = _latest_observation(snapshot_release.records)
    errors_before, warnings_before, codes_before = _audit_codes(
        snapshot_before.records, before_as_of
    )
    errors_release, warnings_release, codes_release = _audit_codes(
        snapshot_release.records, release_as_of
    )
    record_store = {
        "series_id": series_id,
        "release_day": release_day,
        "day_before": day_before,
        "latest_observation_before_release": (
            latest_before.payload.get("date") if latest_before else None
        ),
        "latest_observation_on_release_day": (
            latest_release.payload.get("date") if latest_release else None
        ),
        "new_observation_visible_on_release_day": bool(
            latest_before is not None
            and latest_release is not None
            and latest_release.payload.get("date") != latest_before.payload.get("date")
        ),
        "visible_records_before_release": len(snapshot_before.records),
        "visible_records_on_release_day": len(snapshot_release.records),
        "published_at_basis_values": sorted(
            {str(r.payload.get("published_at_basis")) for r in release_records}
        ),
        "audit_errors_before_release": errors_before,
        "audit_warnings_before_release": warnings_before,
        "audit_codes_before_release": json.dumps(codes_before, sort_keys=True),
        "audit_errors_on_release_day": errors_release,
        "audit_warnings_on_release_day": warnings_release,
        "audit_codes_on_release_day": json.dumps(codes_release, sort_keys=True),
    }
    store.close()
    return record_store


def collect_vintages(
    connector: FredConnector,
    spec: Mapping[str, Any],
    window_vintages: Sequence[str],
    latest_vintage: str,
) -> tuple[
    list[SourceRecord],
    dict[str, dict[str, float | None]],
    list[SourceRecord],
    dict[str, float | None],
]:
    series_id = spec["series_id"]
    all_records: list[SourceRecord] = []
    vintage_values: dict[str, dict[str, float | None]] = {}
    for vintage in window_vintages:
        records = _fetch_vintage_records(connector, series_id, vintage)
        all_records.extend(records)
        vintage_values[vintage] = _records_by_date(records)
    latest_records = _fetch_vintage_records(connector, series_id, latest_vintage)
    latest_values = _records_by_date(latest_records)
    return all_records, vintage_values, latest_records, latest_values


def revision_rows(
    spec: Mapping[str, Any],
    window_vintages: Sequence[str],
    latest_vintage: str,
    vintage_values: Mapping[str, Mapping[str, float | None]],
    latest_values: Mapping[str, float | None],
) -> list[dict[str, Any]]:
    series_id = spec["series_id"]
    period_months = int(spec["period_months"])
    change_measure = str(spec["change_measure"])
    first_window_vintage = window_vintages[0]
    rows: list[dict[str, Any]] = []
    observation_dates = sorted(
        {
            observation_date
            for values in vintage_values.values()
            for observation_date in values
        }
    )
    for observation_date in observation_dates:
        first_vintage = next(
            (
                vintage
                for vintage in window_vintages
                if vintage_values.get(vintage, {}).get(observation_date) is not None
            ),
            None,
        )
        if first_vintage is None or first_vintage == first_window_vintage:
            # Already present at the start of the window: not a first release
            # observed inside this pilot window.
            continue
        first_value = vintage_values[first_vintage].get(observation_date)
        latest_value = latest_values.get(observation_date)
        if first_value is None or latest_value is None:
            continue
        revision = float(latest_value) - float(first_value)
        pct_revision = (
            revision / abs(float(first_value)) * 100.0
            if float(first_value) != 0.0
            else None
        )
        previous_date = _previous_period(observation_date, period_months)
        first_previous = vintage_values[first_vintage].get(previous_date)
        latest_previous = latest_values.get(previous_date)
        first_change: float | None = None
        latest_change: float | None = None
        if first_previous not in (None, 0.0) and latest_previous not in (None, 0.0):
            if change_measure == "pct_change":
                first_change = (float(first_value) / float(first_previous) - 1.0) * 100.0
                latest_change = (float(latest_value) / float(latest_previous) - 1.0) * 100.0
            else:
                first_change = float(first_value) - float(first_previous)
                latest_change = float(latest_value) - float(latest_previous)
        sign_flip = (
            first_change is not None
            and latest_change is not None
            and first_change * latest_change < 0.0
        )
        rows.append(
            {
                "series_id": series_id,
                "series_description": spec["description"],
                "change_measure": change_measure,
                "observation_date": observation_date,
                "first_vintage": first_vintage,
                "first_value": float(first_value),
                "latest_vintage": latest_vintage,
                "latest_value": float(latest_value),
                "revision": revision,
                "abs_revision": abs(revision),
                "pct_revision": pct_revision,
                "previous_observation_date": previous_date,
                "first_change": first_change,
                "latest_change": latest_change,
                "sign_flip": sign_flip,
            }
        )
    return rows


def summarize_revisions(
    spec: Mapping[str, Any],
    window_vintages: Sequence[str],
    latest_vintage: str,
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    abs_revisions = [float(r["abs_revision"]) for r in rows]
    abs_pct_revisions = [
        abs(float(r["pct_revision"]))
        for r in rows
        if r["pct_revision"] is not None
    ]
    change_rows = [
        r for r in rows if r["first_change"] is not None and r["latest_change"] is not None
    ]
    revised = [r for r in rows if float(r["abs_revision"]) > 1e-12]
    sign_flips = [r for r in change_rows if r["sign_flip"]]
    return {
        "series_id": spec["series_id"],
        "series_description": spec["description"],
        "change_measure": spec["change_measure"],
        "window_start": WINDOW_START,
        "window_end": WINDOW_END,
        "first_vintage_in_window": window_vintages[0],
        "last_vintage_in_window": window_vintages[-1],
        "latest_vintage": latest_vintage,
        "n_observations": len(rows),
        "observation_date_min": rows[0]["observation_date"] if rows else None,
        "observation_date_max": rows[-1]["observation_date"] if rows else None,
        "n_revised": len(revised),
        "share_revised": len(revised) / len(rows) if rows else None,
        "median_abs_revision": _percentile(abs_revisions, 0.5),
        "p90_abs_revision": _percentile(abs_revisions, 0.9),
        "max_abs_revision": max(abs_revisions) if abs_revisions else None,
        "median_abs_pct_revision": _percentile(abs_pct_revisions, 0.5),
        "p90_abs_pct_revision": _percentile(abs_pct_revisions, 0.9),
        "max_abs_pct_revision": max(abs_pct_revisions) if abs_pct_revisions else None,
        "n_change_observations": len(change_rows),
        "n_sign_flips": len(sign_flips),
        "share_sign_flips": len(sign_flips) / len(change_rows) if change_rows else None,
    }


def snapshot_probe(
    spec: Mapping[str, Any],
    window_vintages: Sequence[str],
    all_records: Sequence[SourceRecord],
    latest_records: Sequence[SourceRecord],
) -> list[dict[str, Any]]:
    """Compare a true vintage store with a mis-stamped latest-join store."""

    series_id = spec["series_id"]
    vintage_store = Store(":memory:")
    vintage_store.add_sources(all_records)
    latest_store = Store(":memory:")
    latest_store.add_sources(_latest_join_records(latest_records))
    rows: list[dict[str, Any]] = []
    for decision_date in window_vintages:
        as_of = parse_datetime(decision_date)
        snapshot_vintage = vintage_store.snapshot(as_of)
        snapshot_latest = latest_store.snapshot(as_of)
        vintage_latest = _latest_observation(snapshot_vintage.records)
        latest_latest = _latest_observation(snapshot_latest.records)
        if vintage_latest is None or latest_latest is None:
            continue
        latest_for_vintage_obs = next(
            (
                record
                for record in snapshot_latest.records
                if record.logical_id == vintage_latest.logical_id
            ),
            None,
        )
        vintage_value = vintage_latest.payload.get("value")
        latest_join_value = (
            latest_for_vintage_obs.payload.get("value")
            if latest_for_vintage_obs is not None
            else None
        )
        value_changed = (
            vintage_value is not None
            and latest_join_value is not None
            and float(latest_join_value) != float(vintage_value)
        )
        abs_pct_diff = None
        if (
            vintage_value is not None
            and latest_join_value is not None
            and float(vintage_value) != 0.0
        ):
            abs_pct_diff = (
                abs(float(latest_join_value) - float(vintage_value))
                / abs(float(vintage_value))
                * 100.0
            )
        errors, warnings, codes = _audit_codes(snapshot_latest.records, as_of)
        rows.append(
            {
                "series_id": series_id,
                "decision_date": decision_date,
                "pit_latest_observation": vintage_latest.payload.get("date"),
                "pit_latest_value": vintage_value,
                "latest_join_latest_observation": latest_latest.payload.get("date"),
                "latest_join_value_for_pit_latest": latest_join_value,
                "latest_join_shows_unreleased_period": (
                    latest_latest.event_time > vintage_latest.event_time
                ),
                "latest_join_value_changed_for_pit_latest": value_changed,
                "latest_join_abs_pct_diff_for_pit_latest": abs_pct_diff,
                "visible_records_pit": len(snapshot_vintage.records),
                "visible_records_latest_join": len(snapshot_latest.records),
                "extra_visible_records_latest_join": (
                    len(snapshot_latest.records) - len(snapshot_vintage.records)
                ),
                "latest_join_audit_errors": errors,
                "latest_join_audit_warnings": warnings,
                "latest_join_audit_codes": json.dumps(codes, sort_keys=True),
            }
        )
    vintage_store.close()
    latest_store.close()
    return rows


def summarize_snapshots(
    spec: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    diffs = [
        float(r["latest_join_abs_pct_diff_for_pit_latest"])
        for r in rows
        if r["latest_join_abs_pct_diff_for_pit_latest"] is not None
    ]
    unreleased = sum(1 for r in rows if r["latest_join_shows_unreleased_period"])
    changed = sum(1 for r in rows if r["latest_join_value_changed_for_pit_latest"])
    return {
        "series_id": spec["series_id"],
        "series_description": spec["description"],
        "n_decision_dates": len(rows),
        "n_latest_join_shows_unreleased_period": unreleased,
        "share_latest_join_shows_unreleased_period": (
            unreleased / len(rows) if rows else None
        ),
        "n_latest_join_value_changed_for_pit_latest": changed,
        "share_latest_join_value_changed_for_pit_latest": (
            changed / len(rows) if rows else None
        ),
        "median_abs_pct_diff_for_pit_latest": _percentile(diffs, 0.5),
        "p90_abs_pct_diff_for_pit_latest": _percentile(diffs, 0.9),
        "max_abs_pct_diff_for_pit_latest": max(diffs) if diffs else None,
        "total_latest_join_audit_errors": sum(
            int(r["latest_join_audit_errors"]) for r in rows
        ),
        "max_extra_visible_records_latest_join": (
            max(int(r["extra_visible_records_latest_join"]) for r in rows)
            if rows
            else None
        ),
    }


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--latest-as-of", default=LATEST_AS_OF)
    args = parser.parse_args(argv)

    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        raise SystemExit(
            "FRED_API_KEY is not set. Export a free FRED API key in the "
            "environment; do not pass it on the command line."
        )
    client = HttpClient(
        user_agent="Divmeter/0.2 research (fred-vintage pilot)",
        allowed_hosts={"api.stlouisfed.org"},
        require_contact=False,
        min_interval=0.7,
    )
    connector = FredConnector(client, api_key=api_key)
    started = time.perf_counter()
    retrieved_at = _iso_now()

    calendar_rows: list[dict[str, Any]] = []
    mapping_rows: list[dict[str, Any]] = []
    revision_all: list[dict[str, Any]] = []
    revision_summary: list[dict[str, Any]] = []
    snapshot_rows: list[dict[str, Any]] = []
    snapshot_summary: list[dict[str, Any]] = []
    series_config: list[dict[str, Any]] = []

    for spec in SERIES:
        series_id = spec["series_id"]
        all_vintages = connector.vintages(
            series_id,
            realtime_start=WINDOW_START,
            realtime_end=args.latest_as_of,
            limit=10000,
        )
        window_vintages = [
            vintage
            for vintage in all_vintages
            if WINDOW_START <= vintage <= WINDOW_END
        ]
        latest_candidates = [
            vintage for vintage in all_vintages if vintage <= args.latest_as_of
        ]
        if not window_vintages or not latest_candidates:
            raise RuntimeError(f"no vintages returned for {series_id}")
        latest_vintage = max(latest_candidates)
        series_config.append(
            {
                **spec,
                "window_vintages": len(window_vintages),
                "latest_vintage": latest_vintage,
            }
        )

        calendar_rows.append(
            calendar_match(connector, spec, window_vintages)
        )
        mapping_rows.append(
            mapping_probe(connector, spec, window_vintages[0])
        )

        all_records, vintage_values, latest_records, latest_values = collect_vintages(
            connector, spec, window_vintages, latest_vintage
        )
        rows = revision_rows(
            spec,
            window_vintages,
            latest_vintage,
            vintage_values,
            latest_values,
        )
        revision_all.extend(rows)
        revision_summary.append(
            summarize_revisions(spec, window_vintages, latest_vintage, rows)
        )

        snap_rows = snapshot_probe(
            spec,
            window_vintages,
            all_records,
            latest_records,
        )
        snapshot_rows.extend(snap_rows)
        snapshot_summary.append(summarize_snapshots(spec, snap_rows))
        print(
            f"{series_id}: {len(window_vintages)} vintages, "
            f"{len(rows)} revisions, {len(snap_rows)} snapshot dates",
            flush=True,
        )

    calendar_fields = (
        "series_id",
        "release_id",
        "release_name",
        "window_start",
        "window_end",
        "n_vintages",
        "n_release_dates",
        "n_matched",
        "n_vintages_without_release_date",
        "n_release_dates_without_vintage",
    )
    calendar_flat = [
        {key: row.get(key) for key in calendar_fields}
        for row in calendar_rows
    ]

    payload = {
        "pilot": "fred-vintage",
        "divmeter_version": "0.2.0",
        "retrieved_at_utc": retrieved_at,
        "config": {
            "window_start": WINDOW_START,
            "window_end": WINDOW_END,
            "latest_as_of": args.latest_as_of,
            "observation_start": OBS_START,
            "observation_end": OBS_END,
            "series": series_config,
        },
        "calendar_match": calendar_rows,
        "mapping_probe": mapping_rows,
        "revisions": revision_all,
        "revision_summary": revision_summary,
        "snapshot_probe": snapshot_rows,
        "snapshot_summary": snapshot_summary,
        "elapsed_seconds": time.perf_counter() - started,
    }

    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "calendar_match.csv", calendar_flat)
    write_csv(out / "mapping_probe.csv", mapping_rows)
    write_csv(out / "revisions.csv", revision_all)
    write_csv(out / "revision_summary.csv", revision_summary)
    write_csv(out / "snapshot_probe.csv", snapshot_rows)
    write_csv(out / "snapshot_summary.csv", snapshot_summary)
    (out / "study.json").write_text(
        json.dumps(_jsonable(payload), indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            _jsonable(
                {
                    "calendar_match": calendar_flat,
                    "revision_summary": revision_summary,
                    "snapshot_summary": snapshot_summary,
                    "mapping_probe": mapping_rows,
                    "elapsed_seconds": payload["elapsed_seconds"],
                }
            ),
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
