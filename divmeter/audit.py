"""Replay verification.

A manifest is only useful if it can fail. ``verify_run`` checks three things:

1. the stored prompt still hashes to the stored prompt hash;
2. the stored context, rebuilt from its record IDs, still hashes to the stored
   context hash;
3. the snapshot at each decision date still hashes to the manifest value.

The third check is the backfill detector. If someone adds a filing with a
``published_at`` before an old decision date, the old snapshot changes. That is
not necessarily wrong, but it must be visible.
"""

from __future__ import annotations

from typing import Any, Mapping

from .errors import SchemaError
from .prompt import ContextBundle, PromptTemplate, build_prompt
from .runner import cache_key_for
from .schema import forecast_hash_for, outcome_event_hash_for
from .store import Store
from .timeutil import parse_datetime
from .util import canonical_json, sha256_text


def verify_run(store: Store, run_id: str) -> dict[str, Any]:
    run = store.get_run(run_id)
    decisions = store.decisions_for_run(run_id)
    prompt_mismatches: list[dict[str, Any]] = []
    context_mismatches: list[dict[str, Any]] = []
    missing_records: list[dict[str, Any]] = []
    corrupt_records: list[dict[str, Any]] = []
    cache_key_mismatches: list[dict[str, Any]] = []
    response_mismatches: list[dict[str, Any]] = []
    forecast_mismatches: list[dict[str, Any]] = []
    outcome_timing: list[dict[str, Any]] = []
    joined_by_decision = {
        row["decision_id"]: row for row in store.joined(run_id)
    }

    for decision in decisions:
        decision_corrupt = False
        hash_mismatch = sha256_text(decision.prompt) != decision.prompt_hash
        joined_row = joined_by_decision.get(decision.decision_id) or {}
        stored_response_hash = joined_row.get("response_hash")
        if (
            stored_response_hash
            and sha256_text(decision.response_text) != stored_response_hash
        ):
            response_mismatches.append(
                {
                    "decision_id": decision.decision_id,
                    "stored": stored_response_hash,
                    "actual": sha256_text(decision.response_text),
                }
            )
        forecast_row = joined_by_decision.get(decision.decision_id)
        if forecast_row is not None:
            horizon_end = (
                parse_datetime(forecast_row["horizon_end"], "horizon_end")
                if forecast_row.get("horizon_end")
                else None
            )
            expected_forecast_hash = forecast_hash_for(
                decision.decision_id,
                forecast_row["forecast_kind"],
                forecast_row["forecast_value"],
                horizon_end,
            )
            if (
                forecast_row.get("forecast_hash")
                and expected_forecast_hash != forecast_row.get("forecast_hash")
            ):
                forecast_mismatches.append(
                    {
                        "decision_id": decision.decision_id,
                        "stored": forecast_row.get("forecast_hash"),
                        "expected": expected_forecast_hash,
                    }
                )
            resolved_at = (
                parse_datetime(forecast_row["resolved_at"], "resolved_at")
                if forecast_row.get("resolved_at")
                else None
            )
            if resolved_at is not None and resolved_at < decision.as_of:
                outcome_timing.append(
                    {
                        "decision_id": decision.decision_id,
                        "as_of": decision.as_of.isoformat(),
                        "resolved_at": resolved_at.isoformat(),
                        "problem": "resolved before the decision",
                    }
                )
            elif (
                resolved_at is not None
                and horizon_end is not None
                and resolved_at < horizon_end
            ):
                outcome_timing.append(
                    {
                        "decision_id": decision.decision_id,
                        "resolved_at": resolved_at.isoformat(),
                        "horizon_end": horizon_end.isoformat(),
                        "problem": "resolved before the outcome horizon",
                    }
                )

        records = []
        for record_id in decision.context_ids:
            row = store._conn.execute(
                "SELECT * FROM sources WHERE record_id = ?", (record_id,)
            ).fetchone()
            if row is None:
                missing_records.append(
                    {"decision_id": decision.decision_id, "record_id": record_id}
                )
                continue
            try:
                records.append(store._row_to_source(row))
            except SchemaError as exc:
                decision_corrupt = True
                corrupt_records.append(
                    {
                        "decision_id": decision.decision_id,
                        "record_id": record_id,
                        "error": str(exc),
                    }
                )
        if decision.cache_key:
            fingerprint = (run.config or {}).get("model_fingerprint")
            if fingerprint:
                expected_cache_key = cache_key_for(
                    fingerprint,
                    decision.prompt_hash,
                    decision.context_hash,
                    decision.as_of,
                    decision.entity,
                    (run.config or {}).get("params", {}),
                )
                if expected_cache_key != decision.cache_key:
                    cache_key_mismatches.append(
                        {
                            "decision_id": decision.decision_id,
                            "stored": decision.cache_key,
                            "expected": expected_cache_key,
                        }
                    )

        if len(records) == len(decision.context_ids) and not decision_corrupt:
            bundle = ContextBundle(
                as_of=decision.as_of,
                entity=decision.entity,
                records=tuple(records),
            )
            actual_context_hash = sha256_text(bundle.render())
            if actual_context_hash != decision.context_hash:
                context_mismatches.append(
                    {
                        "decision_id": decision.decision_id,
                        "stored": decision.context_hash,
                        "actual": actual_context_hash,
                    }
                )
            template_config = (run.config or {}).get("template", {}) or {}
            system = template_config.get("system")
            user = template_config.get("user")
            if isinstance(system, str) and isinstance(user, str):
                template = PromptTemplate(
                    name=str(template_config.get("name", "stored")),
                    version=str(template_config.get("version", "")),
                    system=system,
                    user=user,
                )
                rebuilt = build_prompt(template, bundle, decision.question)
                if (
                    rebuilt.text != decision.prompt
                    or rebuilt.hash != decision.prompt_hash
                ):
                    prompt_mismatches.append(
                        {
                            "decision_id": decision.decision_id,
                            "reason": "rebuild",
                            "stored": decision.prompt_hash,
                            "rebuilt": rebuilt.hash,
                        }
                    )
            elif hash_mismatch:
                prompt_mismatches.append(
                    {
                        "decision_id": decision.decision_id,
                        "reason": "hash",
                        "stored": decision.prompt_hash,
                        "actual": sha256_text(decision.prompt),
                    }
                )
        elif hash_mismatch:
            prompt_mismatches.append(
                {
                    "decision_id": decision.decision_id,
                    "reason": "hash",
                    "stored": decision.prompt_hash,
                    "actual": sha256_text(decision.prompt),
                }
            )

    outcome_mismatches: list[dict[str, Any]] = []
    outcome_revisions: list[dict[str, Any]] = []
    for decision in decisions:
        row = joined_by_decision.get(decision.decision_id)
        if row is None or row.get("forecast_kind") is None:
            continue
        events = store.outcome_history(decision.decision_id)
        if len(events) > 1:
            outcome_revisions.append(
                {
                    "decision_id": decision.decision_id,
                    "events": len(events),
                    "latest_outcome": events[-1]["outcome"],
                }
            )
        previous_hash = ""
        chain_ok = True
        for event in events:
            try:
                expected_event_hash = outcome_event_hash_for(
                    event["decision_id"],
                    float(event["outcome"]),
                    parse_datetime(event["resolved_at"], "resolved_at"),
                    parse_datetime(event["recorded_at"], "recorded_at"),
                    previous_hash,
                )
            except Exception:
                expected_event_hash = None
            if event.get("previous_hash") != previous_hash or event.get(
                "event_hash"
            ) != expected_event_hash:
                chain_ok = False
                outcome_mismatches.append(
                    {
                        "decision_id": decision.decision_id,
                        "event_id": event.get("id"),
                        "reason": "outcome history hash chain mismatch",
                    }
                )
                break
            previous_hash = event["event_hash"]
        forecast_outcome = row.get("outcome")
        if forecast_outcome is not None:
            if not events:
                outcome_mismatches.append(
                    {
                        "decision_id": decision.decision_id,
                        "reason": "outcome has no history event",
                    }
                )
            elif chain_ok:
                latest = events[-1]
                outcome_matches = float(latest["outcome"]) == float(forecast_outcome)
                resolved_matches = True
                if row.get("resolved_at") is not None:
                    resolved_matches = latest["resolved_at"] == row["resolved_at"]
                if not (outcome_matches and resolved_matches):
                    outcome_mismatches.append(
                        {
                            "decision_id": decision.decision_id,
                            "reason": "forecast outcome does not match latest outcome event",
                            "forecast_outcome": forecast_outcome,
                            "latest_event_outcome": latest["outcome"],
                        }
                    )
        elif events:
            outcome_mismatches.append(
                {
                    "decision_id": decision.decision_id,
                    "reason": "outcome cleared outside the outcome history",
                }
            )

    manifest: Mapping[str, Any] = run.manifest or {}
    manifest_mismatches: list[dict[str, Any]] = []
    stored_manifest_hash = store.stored_manifest_hash(run_id)
    actual_manifest_hash = sha256_text(canonical_json(dict(manifest)))
    if not stored_manifest_hash or stored_manifest_hash != actual_manifest_hash:
        manifest_mismatches.append(
            {
                "reason": "manifest hash does not match stored runs.manifest_hash",
                "stored": stored_manifest_hash,
                "actual": actual_manifest_hash,
            }
        )
    manifest_config = manifest.get("config")
    if manifest_config is not None and canonical_json(
        dict(manifest_config)
    ) != canonical_json(dict(run.config or {})):
        manifest_mismatches.append(
            {"reason": "runs.config does not match the manifest config"}
        )

    manifest_outcomes = manifest.get("outcomes")
    actual_outcomes = store.outcome_anchor(run_id)
    if manifest_outcomes is None:
        outcome_mismatches.append(
            {"reason": "manifest outcome anchor missing", "actual": actual_outcomes}
        )
    elif manifest_outcomes != actual_outcomes:
        outcome_mismatches.append(
            {
                "reason": "outcome anchor mismatch",
                "expected": manifest_outcomes,
                "actual": actual_outcomes,
            }
        )

    ledger_mismatches: list[dict[str, Any]] = []
    expected_ledger = manifest.get("ledger")
    ledger_checked = bool(expected_ledger)
    if ledger_checked:
        actual_ledger = store.run_ledger_hash(run_id)
        if actual_ledger != expected_ledger:
            ledger_mismatches.append(
                {"expected": expected_ledger, "actual": actual_ledger}
            )
    else:
        ledger_mismatches.append({"reason": "ledger missing from manifest"})

    config = run.config or {}
    filters = config.get("filters", {}) or {}
    include_future = config.get("strict", True) is False
    manifest_snapshots: Mapping[str, Any] = manifest.get("snapshot_hashes") or {}
    for date_string in config.get("dates", []) or []:
        if date_string not in manifest_snapshots:
            manifest_mismatches.append(
                {
                    "reason": "missing snapshot hash for configured date",
                    "as_of": date_string,
                }
            )
    leakage_manifest = manifest.get("leakage") or {}
    codes = leakage_manifest.get("codes") or {}
    errors = leakage_manifest.get("errors", 0)
    findings = leakage_manifest.get("findings") or []
    if bool(leakage_manifest.get("passed")) != (errors == 0):
        manifest_mismatches.append(
            {"reason": "leakage manifest passed/errors inconsistency"}
        )
    finding_errors = sum(
        1
        for finding in findings
        if isinstance(finding, Mapping) and finding.get("severity") == "error"
    )
    if errors != finding_errors:
        manifest_mismatches.append(
            {
                "reason": "leakage manifest error count does not match findings",
                "errors": errors,
                "finding_errors": finding_errors,
            }
        )
    if include_future and codes.get("non_strict_run", 0) < 1:
        manifest_mismatches.append(
            {"reason": "non-strict run manifest lacks non_strict_run finding"}
        )

    dataset_drift: list[dict[str, Any]] = []
    for date_string, expected_hash in manifest_snapshots.items():
        try:
            as_of = parse_datetime(date_string, "as_of")
        except Exception:
            dataset_drift.append(
                {"as_of": date_string, "error": "unparseable date in manifest"}
            )
            continue
        try:
            snapshot = store.snapshot(
                as_of, include_future=include_future, **filters
            )
        except Exception as exc:
            dataset_drift.append(
                {"as_of": date_string, "error": f"{type(exc).__name__}: {exc}"}
            )
            continue
        if snapshot.hash != expected_hash:
            dataset_drift.append(
                {
                    "as_of": date_string,
                    "expected": expected_hash,
                    "observed": snapshot.hash,
                }
            )

    passed = not (
        prompt_mismatches
        or context_mismatches
        or missing_records
        or corrupt_records
        or cache_key_mismatches
        or response_mismatches
        or forecast_mismatches
        or outcome_timing
        or outcome_mismatches
        or ledger_mismatches
        or manifest_mismatches
        or dataset_drift
    )
    return {
        "run_id": run_id,
        "status": run.status,
        "decisions": len(decisions),
        "strict": not include_future,
        "passed": passed,
        "prompt_mismatches": prompt_mismatches,
        "context_mismatches": context_mismatches,
        "missing_records": missing_records,
        "corrupt_records": corrupt_records,
        "cache_key_mismatches": cache_key_mismatches,
        "response_mismatches": response_mismatches,
        "forecast_mismatches": forecast_mismatches,
        "outcome_timing": outcome_timing,
        "outcome_mismatches": outcome_mismatches,
        "outcome_revisions": outcome_revisions,
        "ledger_checked": ledger_checked,
        "ledger_mismatches": ledger_mismatches,
        "manifest_mismatches": manifest_mismatches,
        "dataset_drift": dataset_drift,
    }


def format_verify_report(report: Mapping[str, Any]) -> str:
    lines = [
        f"## Verify `{report['run_id']}`",
        "",
        f"- Status: **{report['status']}**",
        f"- Decisions checked: {report['decisions']}",
        f"- Passed: **{report['passed']}**",
        f"- Prompt mismatches: {len(report['prompt_mismatches'])}",
        f"- Context mismatches: {len(report['context_mismatches'])}",
        f"- Missing records: {len(report['missing_records'])}",
        f"- Corrupt records: {len(report.get('corrupt_records', []))}",
        f"- Cache-key mismatches: {len(report.get('cache_key_mismatches', []))}",
        f"- Response mismatches: {len(report.get('response_mismatches', []))}",
        f"- Forecast mismatches: {len(report.get('forecast_mismatches', []))}",
        f"- Outcome timing: {len(report.get('outcome_timing', []))}",
        f"- Outcome history mismatches: {len(report.get('outcome_mismatches', []))}",
        f"- Ledger checked: {report.get('ledger_checked', False)}",
        f"- Ledger mismatches: {len(report.get('ledger_mismatches', []))}",
        f"- Manifest mismatches: {len(report.get('manifest_mismatches', []))}",
        f"- Dataset drift: {len(report['dataset_drift'])}",
    ]
    revisions = report.get("outcome_revisions") or []
    if revisions:
        lines += [
            "",
            f"- Outcome revisions recorded: {len(revisions)} decision(s)",
        ]
    if report["dataset_drift"]:
        lines += ["", "### Dataset drift", ""]
        for item in report["dataset_drift"][:10]:
            lines.append(
                f"- {item.get('as_of')}: expected {str(item.get('expected'))[:12]}, "
                f"observed {str(item.get('observed'))[:12]}"
            )
    return "\n".join(lines)
