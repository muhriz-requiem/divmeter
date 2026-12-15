"""Command line interface."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

from . import __version__
from .audit import format_verify_report, verify_run
from .connectors.edgar import EdgarConnector
from .connectors.fred import FredConnector
from .connectors.gdelt import GdeltConnector
from .connectors.base import HttpClient
from .demo import run_demo
from .errors import RecordConflict
from .evaluate import evaluate_run, format_report
from .leakage import format_leakage_report
from .schema import SourceRecord
from .store import Store
from .timeutil import parse_datetime

_KNOWN_COLUMNS = {
    "logical_id",
    "source",
    "kind",
    "event_time",
    "published_at",
    "text",
    "payload",
    "url",
    "version",
    "valid_from",
    "valid_to",
    "ingested_at",
}


def _cmd_init(args: argparse.Namespace) -> int:
    store = Store(args.db)
    print(f"initialized {args.db} ({store.count_sources()} sources)")
    store.close()
    return 0


def _cmd_ingest(args: argparse.Namespace) -> int:
    store = Store(args.db)
    path = Path(args.csv)
    if not path.exists():
        print(f"no such file: {path}", file=sys.stderr)
        return 2
    records: list[SourceRecord] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"logical_id", "event_time", "published_at"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            print(f"CSV is missing required columns: {sorted(missing)}", file=sys.stderr)
            return 2
        for line, row in enumerate(reader, start=2):
            payload: dict = {}
            if row.get("payload"):
                try:
                    payload = json.loads(row["payload"])
                except json.JSONDecodeError as exc:
                    print(f"line {line}: payload is not JSON: {exc}", file=sys.stderr)
                    return 2
            for key, value in row.items():
                if key not in _KNOWN_COLUMNS and value not in (None, ""):
                    payload[key] = value
            if "entity" not in payload:
                for key in ("ticker", "symbol", "cik"):
                    if payload.get(key):
                        payload["entity"] = payload[key]
                        break
            try:
                record = SourceRecord(
                    logical_id=row["logical_id"],
                    source=row.get("source") or "csv",
                    kind=row.get("kind") or "document",
                    event_time=parse_datetime(row["event_time"], "event_time"),
                    published_at=parse_datetime(row["published_at"], "published_at"),
                    text=row.get("text") or "",
                    payload=payload,
                    url=row.get("url") or None,
                    version=int(row.get("version") or 1),
                    valid_from=parse_datetime(row["valid_from"], "valid_from")
                    if row.get("valid_from")
                    else None,
                    valid_to=parse_datetime(row["valid_to"], "valid_to")
                    if row.get("valid_to")
                    else None,
                    ingested_at=parse_datetime(row["ingested_at"], "ingested_at")
                    if row.get("ingested_at")
                    else None,
                )
            except Exception as exc:
                print(f"line {line}: {type(exc).__name__}: {exc}", file=sys.stderr)
                return 2
            records.append(record)
    try:
        store.add_sources(records)
    except RecordConflict as exc:
        print(f"ingest conflict: {exc}", file=sys.stderr)
        store.close()
        return 2
    print(f"ingested {len(records)} records into {args.db}")
    store.close()
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    try:
        run_demo(args.db, verbose=not args.quiet, force=args.force)
    except (FileExistsError, ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


def _cmd_score(args: argparse.Namespace) -> int:
    store = Store(args.db)
    report = evaluate_run(
        store,
        args.run_id,
        n_permutations=args.permutations,
        power_draws=args.power_draws,
        cutoff=args.cutoff,
        design_sd=args.design_sd,
    )
    print(
        json.dumps(report, indent=2, default=str)
        if args.json
        else format_report(report)
    )
    store.close()
    return 1 if str(report.get("verdict", "")).startswith("invalid") else 0


def _cmd_verify(args: argparse.Namespace) -> int:
    store = Store(args.db)
    report = verify_run(store, args.run_id)
    print(
        json.dumps(report, indent=2, default=str)
        if args.json
        else format_verify_report(report)
    )
    store.close()
    return 0 if report["passed"] else 1


def _cmd_edgar(args: argparse.Namespace) -> int:
    user_agent = (
        args.user_agent
        or os.environ.get("CHRONOFENCE_USER_AGENT")
        or os.environ.get("SEC_USER_AGENT")
    )
    if not user_agent:
        print(
            "SEC requires a User-Agent with a contact email. Set "
            "CHRONOFENCE_USER_AGENT='Chronofence/0.1 (you@example.com)' "
            "or pass --user-agent.",
            file=sys.stderr,
        )
        return 2
    targets = [("cik", value) for value in args.cik] + [
        ("ticker", value) for value in args.ticker
    ]
    if not targets:
        print("at least one --cik or --ticker is required", file=sys.stderr)
        return 2

    forms: tuple[str, ...] = tuple(
        part.strip() for part in args.forms.split(",") if part.strip()
    )
    if args.forms.strip().lower() in {"all", "*"}:
        forms = ()

    try:
        connector = EdgarConnector(
            HttpClient(user_agent), include_archive=args.archive
        )
        store = Store(args.db)
        total = 0
        partial_errors = False
        for kind, value in targets:
            kwargs = {
                "forms": forms,
                "since": args.since,
                "until": args.until,
                "limit": args.limit,
                "include_text": args.include_text,
                "max_chars": args.max_chars,
                "include_archive": args.archive,
            }
            records = (
                connector.fetch(value, **kwargs)
                if kind == "cik"
                else connector.fetch_ticker(value, **kwargs)
            )
            store.add_sources(records)
            total += len(records)
            print(f"{kind} {value}: {len(records)} filings")
            if connector.last_errors:
                partial_errors = True
                print(
                    f"  warning: {len(connector.last_errors)} filing(s) skipped; "
                    f"first error: {connector.last_errors[0]['error']}",
                    file=sys.stderr,
                )
            text_errors = [
                record for record in records if record.payload.get("text_error")
            ]
            if text_errors:
                partial_errors = True
                print(
                    f"  warning: {len(text_errors)} filing(s) kept metadata but "
                    "could not fetch text",
                    file=sys.stderr,
                )
        print(f"ingested {total} filings into {args.db}")
        store.close()
        return 1 if partial_errors else 0
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


def _cmd_gdelt(args: argparse.Namespace) -> int:
    user_agent = (
        args.user_agent
        or os.environ.get("CHRONOFENCE_USER_AGENT")
        or "Chronofence/0.1"
    )
    try:
        client = HttpClient(
            user_agent,
            allowed_hosts=frozenset({"api.gdeltproject.org"}),
            require_contact=False,
        )
        connector = GdeltConnector(client)
        store = Store(args.db)
        total = 0
        truncated = False
        existing_ids = {record.logical_id for record in store.list_sources()}
        for query in args.query:
            records = connector.fetch(
                query,
                start=args.start,
                end=args.end,
                max_records=args.max,
                language=args.language,
                source_country=args.source_country,
            )
            if connector.last_truncated:
                truncated = True
                print(
                    f"  warning: query {query!r} reached max_records={args.max}; "
                    "results may be truncated. Narrow the date range to see older items.",
                    file=sys.stderr,
                )
            # Skip URLs already stored by an earlier query; the article is one
            # immutable fact even when several queries match it.
            fresh: list = []
            skipped = 0
            for record in records:
                if record.logical_id in existing_ids:
                    skipped += 1
                    continue
                fresh.append(record)
            if skipped:
                print(
                    f"  note: query {query!r}: skipped {skipped} URL(s) already stored",
                    file=sys.stderr,
                )
            store.add_sources(fresh)
            existing_ids.update(record.logical_id for record in fresh)
            total += len(fresh)
            print(f"query {query!r}: {len(fresh)} new articles")
        print(f"ingested {total} articles into {args.db}")
        store.close()
        return 1 if truncated else 0
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


def _cmd_fred(args: argparse.Namespace) -> int:
    user_agent = args.user_agent or "Chronofence/0.1"
    store: Store | None = None
    try:
        client = HttpClient(
            user_agent,
            allowed_hosts=frozenset({"api.stlouisfed.org"}),
            require_contact=False,
            min_interval=0.6,
        )
        connector = FredConnector(
            client,
            api_key=args.api_key,
            vintage_lag_days=args.lag_days,
            vintage_lag_hours=args.lag_hours,
        )
        store = Store(args.db)
        total = 0
        all_errors: list[dict] = []
        series_ids = [
            part.strip()
            for item in args.series
            for part in item.split(",")
            if part.strip()
        ]
        if not series_ids:
            raise ValueError("--series must contain at least one series id")
        as_of_dates = args.as_of or [None]
        for as_of in as_of_dates:
            for series_id in series_ids:
                records = connector.fetch(
                    series_id,
                    as_of=as_of,
                    observation_start=args.observation_start,
                    observation_end=args.observation_end,
                    limit=args.limit,
                    units=args.units,
                    frequency=args.frequency,
                    aggregation_method=args.aggregation_method,
                )
                store.add_sources(records)
                total += len(records)
                label = as_of or "latest"
                print(f"{series_id} @ {label}: {len(records)} observations")
                all_errors.extend(connector.last_errors)
        if all_errors:
            print(
                f"warning: {len(all_errors)} series/observation error(s); "
                f"first: {all_errors[0]['error']}",
                file=sys.stderr,
            )
        print(f"ingested {total} observations into {args.db}")
        return 1 if all_errors else 0
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    finally:
        if store is not None:
            store.close()


def _cmd_manifest(args: argparse.Namespace) -> int:
    store = Store(args.db)
    run = store.get_run(args.run_id)
    print(
        json.dumps(
            {
                "run_id": run.run_id,
                "status": run.status,
                "created_at": run.created_at.isoformat(),
                "config": dict(run.config),
                "manifest": dict(run.manifest),
            },
            indent=2,
            default=str,
        )
    )
    store.close()
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    store = Store(args.db)
    run = store.get_run(args.run_id)
    report = run.manifest.get("leakage", {}) if run.manifest else {}
    print(format_leakage_report(report))
    store.close()
    return 0 if report.get("passed", False) else 1


def _cmd_runs(args: argparse.Namespace) -> int:
    store = Store(args.db)
    runs = store.list_runs()
    if not runs:
        print("no runs")
        return 0
    print("| Run | Status | Created | Decisions |")
    print("|---|---|---|---:|")
    for run in runs:
        counts = run.manifest.get("counts", {}) if run.manifest else {}
        print(
            f"| {run.run_id} | {run.status} | {run.created_at.date()} | "
            f"{counts.get('decisions', '?')} |"
        )
    store.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chronofence",
        description="Point-in-time data, leakage audits, and reproducible evaluation.",
    )
    parser.add_argument("--version", action="version", version=f"chronofence {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create a store")
    init.add_argument("--db", default="chronofence.sqlite3")
    init.set_defaults(func=_cmd_init)

    ingest = sub.add_parser("ingest", help="load records from CSV")
    ingest.add_argument("--db", default="chronofence.sqlite3")
    ingest.add_argument("--csv", required=True)
    ingest.set_defaults(func=_cmd_ingest)

    demo = sub.add_parser("demo", help="run the end-to-end leakage demo")
    demo.add_argument("--db", default=":memory:")
    demo.add_argument("--quiet", action="store_true")
    demo.add_argument(
        "--force",
        action="store_true",
        help="replace an existing demo database (never use this on a research store)",
    )
    demo.set_defaults(func=_cmd_demo)

    score = sub.add_parser("score", help="score a run")
    score.add_argument("--db", default="chronofence.sqlite3")
    score.add_argument("--run-id", required=True)
    score.add_argument("--permutations", type=int, default=2000)
    score.add_argument("--power-draws", type=int, default=500)
    score.add_argument(
        "--cutoff",
        default=None,
        help="optional model training cutoff; adds a pre/post-cutoff IC contrast",
    )
    score.add_argument(
        "--design-sd",
        type=float,
        default=None,
        help="optional design between-date sd for MDES; avoids using a tiny observed sd",
    )
    score.add_argument("--json", action="store_true")
    score.set_defaults(func=_cmd_score)

    verify = sub.add_parser("verify", help="verify a run's manifest")
    verify.add_argument("--db", default="chronofence.sqlite3")
    verify.add_argument("--run-id", required=True)
    verify.add_argument("--json", action="store_true")
    verify.set_defaults(func=_cmd_verify)

    edgar = sub.add_parser("edgar", help="ingest SEC EDGAR filings")
    edgar.add_argument("--db", default="chronofence.sqlite3")
    edgar.add_argument("--cik", action="append", default=[], help="repeatable")
    edgar.add_argument("--ticker", action="append", default=[], help="repeatable")
    edgar.add_argument(
        "--forms",
        default="10-K,10-Q,8-K",
        help="comma-separated form types; use 'all' for every form",
    )
    edgar.add_argument("--since", default=None)
    edgar.add_argument("--until", default=None)
    edgar.add_argument("--limit", type=int, default=None)
    edgar.add_argument("--include-text", action="store_true")
    edgar.add_argument("--max-chars", type=int, default=200_000)
    edgar.add_argument("--archive", action="store_true")
    edgar.add_argument("--user-agent", default=None)
    edgar.set_defaults(func=_cmd_edgar)

    gdelt = sub.add_parser("gdelt", help="ingest GDELT news articles")
    gdelt.add_argument("--db", default="chronofence.sqlite3")
    gdelt.add_argument("--query", action="append", required=True)
    gdelt.add_argument("--start", default=None)
    gdelt.add_argument("--end", default=None)
    gdelt.add_argument("--max", type=int, default=250)
    gdelt.add_argument("--language", default=None)
    gdelt.add_argument("--source-country", default=None)
    gdelt.add_argument("--user-agent", default=None)
    gdelt.set_defaults(func=_cmd_gdelt)

    fred = sub.add_parser("fred", help="ingest FRED/ALFRED observations")
    fred.add_argument("--db", default="chronofence.sqlite3")
    fred.add_argument("--series", action="append", required=True)
    fred.add_argument(
        "--as-of",
        action="append",
        default=[],
        help="vintage date(s), YYYY-MM-DD; omit for the latest vintage",
    )
    fred.add_argument("--observation-start", default=None)
    fred.add_argument("--observation-end", default=None)
    fred.add_argument("--limit", type=int, default=100_000)
    fred.add_argument("--units", default=None)
    fred.add_argument("--frequency", default=None)
    fred.add_argument("--aggregation-method", default=None)
    fred.add_argument("--lag-days", type=int, default=1)
    fred.add_argument("--lag-hours", type=int, default=5)
    fred.add_argument("--api-key", default=None)
    fred.add_argument("--user-agent", default=None)
    fred.set_defaults(func=_cmd_fred)

    manifest = sub.add_parser("manifest", help="print a run manifest as JSON")
    manifest.add_argument("--db", default="chronofence.sqlite3")
    manifest.add_argument("--run-id", required=True)
    manifest.set_defaults(func=_cmd_manifest)

    audit = sub.add_parser("audit", help="print a run's leakage report")
    audit.add_argument("--db", default="chronofence.sqlite3")
    audit.add_argument("--run-id", required=True)
    audit.set_defaults(func=_cmd_audit)

    runs = sub.add_parser("runs", help="list runs")
    runs.add_argument("--db", default="chronofence.sqlite3")
    runs.set_defaults(func=_cmd_runs)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
