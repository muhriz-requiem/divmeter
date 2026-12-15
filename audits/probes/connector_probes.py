"""Connector probes: allowlist, redirects, size caps, URL building.

Run: python audits/probes/connector_probes.py
"""

from __future__ import annotations

import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _server import ScriptedServer, send_raw, trust_local_cert  # noqa: E402

from chronofence.connectors.base import HttpClient  # noqa: E402
from chronofence.connectors.edgar import EdgarConnector  # noqa: E402
from chronofence.connectors.gdelt import GdeltConnector  # noqa: E402


def section(name: str) -> None:
    print(f"\n=== {name} ===")


def redirect_after_the_fact() -> None:
    section("G1 redirects are validated before they are followed (fixed during the audit)")
    from chronofence.connectors.base import _AllowlistRedirectHandler, _validate_url

    handler = _AllowlistRedirectHandler(frozenset({"data.sec.gov"}))
    try:
        handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/x")
        print("redirect target was NOT validated")
    except Exception as exc:  # noqa: BLE001
        # The None arguments prove the allowlist check runs before any request.
        print("redirect target refused:", type(exc).__name__, str(exc)[:90])
    for url in (
        "https://data.sec.gov/x",
        "https://data.sec.gov:8443/x",
        "https://user:pass@data.sec.gov/x",
        "http://data.sec.gov/x",
    ):
        try:
            _validate_url(url, frozenset({"data.sec.gov"}))
            print("allowed :", url)
        except Exception as exc:  # noqa: BLE001
            print("refused :", url, "->", type(exc).__name__)
    print("=> each redirect hop is checked in redirect_request before super() connects")


def allowlist_positive() -> None:
    section("G2 direct request to a non-allowlisted host is refused before connecting")
    hits = []

    def target(h, rec):
        hits.append(rec)
        send_raw(h, b"x")

    with ScriptedServer(target, tls=True) as b:
        client = HttpClient(
            "audit (a@example.com)", allowed_hosts=frozenset({"data.sec.gov"}), retries=0
        )
        try:
            client.get(f"{b.url}/x")
        except Exception as exc:  # noqa: BLE001
            print("client:", type(exc).__name__, str(exc)[:80])
        print("target host received:", len(hits))
        try:
            client.get("http://data.sec.gov/x")
        except Exception as exc:  # noqa: BLE001
            print("http scheme:", type(exc).__name__, str(exc)[:70])


def size_cap() -> None:
    section("G3 max_bytes is enforced (positive control)")
    trust_local_cert()

    def handler(h, rec):
        send_raw(h, b"x" * 1000)

    try:
        srv = ScriptedServer(handler, tls=True, port=443)
    except OSError as exc:
        print("skipped: cannot bind :443 ->", exc)
        return
    with srv:
        client = HttpClient(
            "audit (a@example.com)", allowed_hosts=frozenset({"127.0.0.1"}),
            retries=0, max_bytes=50,
        )
        try:
            client.get(f"{srv.url}/big")
        except Exception as exc:  # noqa: BLE001
            print("client:", type(exc).__name__, str(exc)[:80])


def edgar_remote_paths() -> None:
    section("G4 remote submissions JSON controls the archive path, host stays fixed")

    class Fake:
        def __init__(self):
            self.urls = []

        def get_json(self, url):
            self.urls.append(url)
            if "submissions/CIK" in url:
                return {
                    "name": "X",
                    "filings": {
                        "recent": {
                            "accessionNumber": ["0001-25-000001"],
                            "filingDate": ["2025-02-01"],
                            "reportDate": ["2024-12-31"],
                            "acceptanceDateTime": ["2025-02-01T16:00:00Z"],
                            "form": ["10-K"],
                            "primaryDocument": ["../../../../etc/passwd"],
                        },
                        "files": [{"name": "../../../company_tickers.json"}],
                    },
                }
            return {"accessionNumber": []}

        def get_text(self, url):
            self.urls.append(url)
            return "<p>body</p>"

    fake = Fake()
    conn = EdgarConnector(fake, include_archive=True)
    recs = conn.fetch("123", include_text=True)
    for url in fake.urls:
        parsed = urllib.parse.urlparse(url)
        print("fetched:", parsed.scheme, parsed.netloc, parsed.path[:90])
    print("records:", len(recs), "| url field:", recs[0].url[:100])


def gdelt_query_encoding() -> None:
    section("G5 GDELT query parameters are encoded, not concatenated")
    conn = GdeltConnector(client=None)
    url = conn.build_url("oil & gas?format=html", language="en", source_country="US")
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    print("host:", parsed.netloc)
    print("query:", params["query"])
    print("format:", params["format"], "maxrecords:", params["maxrecords"])


def header_injection() -> None:
    section("G6 header values are validated by urllib")
    try:
        client = HttpClient("evil\r\nX-Injected: 1 a@example.com", retries=0)
        client.get("https://data.sec.gov/x")
    except Exception as exc:  # noqa: BLE001
        print("raised:", type(exc).__name__, str(exc)[:100])


def reingest_conflict() -> None:
    section("G7 a changed article/document re-ingests as a conflict, failing the whole batch")
    from chronofence.schema import SourceRecord
    from chronofence.store import Store
    from chronofence.timeutil import parse_datetime

    class FakeClient:
        def __init__(self, seen: str, title: str):
            self.seen, self.title = seen, title

        def get_json(self, url):
            return {"articles": [{
                "url": "https://example.com/story",
                "seendate": self.seen,
                "title": self.title,
                "domain": "example.com",
            }]}

    store = Store(":memory:")
    first = GdeltConnector(FakeClient("20250101T120000Z", "Oil rises")).fetch("oil")
    store.add_sources(first)
    second = GdeltConnector(FakeClient("20250102T120000Z", "Oil rises sharply")).fetch("oil")
    try:
        store.add_sources(second)
        print("re-ingest accepted")
    except Exception as exc:  # noqa: BLE001
        print("re-ingest:", type(exc).__name__, str(exc)[:100])
    print("records stored:", store.count_sources())
    store.close()


if __name__ == "__main__":
    redirect_after_the_fact()
    allowlist_positive()
    size_cap()
    edgar_remote_paths()
    gdelt_query_encoding()
    header_injection()
    reingest_conflict()
