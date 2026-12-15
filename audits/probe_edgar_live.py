"""Independent live probe for the SEC EDGAR connector.

Read-only. Makes at most two SEC requests (one submissions JSON, one primary
document) and caches the raw bytes under ``audits/_cache`` so reruns are free.

Run: python audits/probe_edgar_live.py
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from chronofence.connectors.base import HttpClient  # noqa: E402
from chronofence.connectors.edgar import EdgarConnector  # noqa: E402

CACHE = pathlib.Path(__file__).resolve().parent / "_cache"
CACHE.mkdir(exist_ok=True)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

UA = "Chronofence-audit/0.0 (independent audit; muhri@example.com)"
CIK = "0000320193"  # Apple Inc.


def cached_get(client: HttpClient, url: str, name: str) -> bytes:
    path = CACHE / name
    if path.exists():
        return path.read_bytes()
    data = client.get(url)
    path.write_bytes(data)
    return data


def main() -> int:
    client = HttpClient(UA, min_interval=0.5)
    connector = EdgarConnector(client)

    raw = cached_get(
        client, f"https://data.sec.gov/submissions/CIK{CIK}.json", "aapl-submissions.json"
    )
    subs = json.loads(raw.decode("utf-8"))

    print("== top-level keys ==")
    print(sorted(subs))
    recent = subs["filings"]["recent"]
    print("recent keys:", sorted(recent))
    print("recent row count:", len(recent["accessionNumber"]))
    print("files:", json.dumps(subs["filings"].get("files"), indent=2)[:600])

    rows = connector.fetch(CIK, forms=())
    print(f"\n== fetch(forms=()) -> {len(rows)} records ==")

    forms = {}
    for r in rows:
        forms[r.kind] = forms.get(r.kind, 0) + 1
    print("distinct forms:", len(forms))
    print("amendments:", {k: v for k, v in forms.items() if k.endswith("/A")})

    # --- shape probes on the raw arrays
    print("\n== raw-array shape probes ==")
    keys = sorted(recent)
    lens = {k: len(v) for k, v in recent.items() if isinstance(v, list)}
    print("array lengths:", sorted(set(lens.values())))
    if len(set(lens.values())) != 1:
        print("MISMATCHED ARRAY LENGTHS:", {k: v for k, v in lens.items()})

    for field in ("acceptanceDateTime", "reportDate", "primaryDocument", "form"):
        empty = sum(1 for v in recent[field] if not v)
        print(f"empty {field}: {empty}/{len(recent[field])}")

    # --- ordering guarantee: is `recent` newest-first?
    acc = recent["accessionNumber"]
    dates = recent["filingDate"]
    print("first accession/date:", acc[0], dates[0])
    print("last  accession/date:", acc[-1], dates[-1])
    asc = dates == sorted(dates)
    print("filingDate ascending in recent[]:", asc)

    # --- event_time > published_at cases (the valid_from trap)
    bad = [
        (r.logical_id, r.kind, r.event_time, r.published_at, r.payload["report_date"])
        for r in rows
        if r.event_time > r.published_at
    ]
    print(f"\n== event_time (reportDate) > published_at: {len(bad)} ==")
    for item in bad[:8]:
        print("  ", item)

    # --- 8-K with no reportDate
    no_report = [(r.kind, r.payload["report_date"], str(r.published_at)) for r in rows
                 if r.kind.startswith("8-K") and not r.payload["report_date"]]
    print(f"\n== 8-K rows with empty reportDate: {len(no_report)} ==")
    for item in no_report[:5]:
        print("  ", item)

    # --- primary document URLs actually constructed
    print("\n== url samples ==")
    for r in rows[:3]:
        print("  ", r.url)

    # --- fetch one primary document through the real client
    target = next((r for r in rows if r.kind == "10-K" and r.url), None)
    if target is None:
        target = next((r for r in rows if r.url), None)
    print("\nsingle-document probe:", target.kind, target.url)
    doc = cached_get(
        client,
        target.url,
        "doc-" + target.url.rsplit("/", 1)[-1].replace("/", "_"),
    )
    print("doc bytes:", len(doc))
    print("doc first 120 bytes:", doc[:120])

    from chronofence.connectors.edgar import html_to_text

    text = html_to_text(doc.decode("utf-8", "replace"))
    print("extracted chars:", len(text))
    print("has replacement char U+FFFD:", "\ufffd" in text)
    print("first 300 chars of text:", text[:300].replace("\n", " | "))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
