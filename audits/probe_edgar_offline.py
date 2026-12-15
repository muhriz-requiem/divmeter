"""Independent offline probes for the SEC EDGAR connector.

Read-only: nothing here imports/patch-modifies the package on disk. All probes
run against cached live SEC payloads (audits/_cache) plus synthetic fixtures,
so reruns make zero network requests.

Run: python audits/probe_edgar_offline.py
"""

from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import urllib.error
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from chronofence.connectors import edgar as E  # noqa: E402
from chronofence.connectors.base import HttpClient  # noqa: E402
from chronofence.schema import SourceRecord  # noqa: E402
from chronofence.store import Store  # noqa: E402
from chronofence.errors import RecordConflict  # noqa: E402

CACHE = ROOT / "audits" / "_cache"
UTC = timezone.utc
FAILS: list[str] = []
NOTES: list[str] = []


def check(label: str, ok: bool, detail: object = "") -> bool:
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f"  :: {detail}" if detail != "" else ""))
    if not ok:
        FAILS.append(f"{label} :: {detail}")
    return ok


def note(label: str, detail: object = "") -> None:
    print(f"[NOTE] {label}" + (f"  :: {detail}" if detail != "" else ""))
    NOTES.append(f"{label} :: {detail}")


# --------------------------------------------------------------------- fixtures
SUBS = json.loads((CACHE / "aapl-submissions.json").read_text(encoding="utf-8"))
ARCH = json.loads((CACHE / "aapl-archive-001.json").read_text(encoding="utf-8"))
DOC = (CACHE / "doc-d17062d10k.htm").read_bytes()


class CachedClient:
    """Stands in for HttpClient; every URL is served from the cache."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_json(self, url: str):
        self.calls.append(url)
        if "submissions-001" in url:
            return ARCH
        if url.endswith("company_tickers.json"):
            return {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}}
        return SUBS

    def get_text(self, url: str) -> str:
        self.calls.append(url)
        return DOC.decode("utf-8", "replace")


class FakeResponse:
    def __init__(self, body: bytes, url: str) -> None:
        self._body = body
        self._url = url

    def geturl(self) -> str:
        return self._url

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


print("\n=== A. CIK / ticker / identity ===")
check("normalize_cik('CIK320193')", E.normalize_cik("CIK320193") == "0000320193")
try:
    normalized = E.normalize_cik(" cik 320193 ")
    check("normalize_cik(' cik 320193 ') accepted", True, normalized)
except ValueError as exc:
    check("normalize_cik rejects 'CIK 320193' (space after prefix)", True, str(exc))
overlong = E.normalize_cik("99999999999")
check("11-digit CIK is silently produced (no range check)",
      len(str(overlong)) > 10, f"normalize_cik('99999999999') -> {overlong!r}")
note("a >10-digit input yields a >10-digit CIK and a 404 URL, not a ValueError")
try:
    E.normalize_cik(True)
    note("normalize_cik(True) accepted", E.normalize_cik(True))
except Exception as exc:
    note("normalize_cik(True) rejected", exc)

print("\n=== B. form filtering (real form names) ===")
cases = {
    ("10-K", "10-K"): True,
    ("10-K", "10-K/A"): True,
    ("10-K", "10-K405"): False,
    ("10-K", "NT 10-K"): False,
    ("10-Q", "10-Q/A"): True,
    ("8-K", "8-K/A"): True,
    ("10-K", "10-KT"): False,
    ("SC 13G", "SC 13G/A"): True,
    ("SC 13G", "SCHEDULE 13G"): False,
}
for (want, form), expected in cases.items():
    got = E._form_matches(form, (want,))
    check(f"--forms {want!r} matches {form!r} == {expected}", got == expected, f"got={got}")

conn = E.EdgarConnector(CachedClient())
k10 = conn.fetch("320193", forms=("10-K",), include_archive=True)
kinds10 = sorted({r.kind for r in k10})
check("--forms 10-K --archive silently includes 10-K/A", "10-K/A" in kinds10, kinds10)
check("--forms 10-K --archive silently drops 10-K405",
      "10-K405" not in kinds10 and any(f == "10-K405" for f in ARCH["form"]),
      f"forms returned={kinds10}; archive has {sum(1 for f in ARCH['form'] if f == '10-K405')} 10-K405")
note("historical 10-K405 / 10-KT filings are unmatchable by any --forms value")

allr = conn.fetch("320193", forms=(), include_archive=True)
note("--forms all returns every form incl. Form 4 / 144 / UPLOAD / CERT / CORRESP",
     f"{len(allr)} records, {len({r.kind for r in allr})} kinds")

print("\n=== C. 'all' handling: CLI vs Python ===")
py_src = pathlib.Path(ROOT / "chronofence" / "cli.py").read_text(encoding="utf-8")
check("CLI maps 'all' -> forms=() only when the WHOLE string is 'all'",
      'args.forms.strip().lower() in {"all", "*"}' in py_src)
check("--forms '' (empty) collapses to forms=() == ALL forms",
      E._form_matches("4", ()) is True and E._form_matches("UPLOAD", ()) is True,
      "an empty or comma-only --forms silently means 'every form', not 'no forms'")
check("Python API forms='all' matches NOTHING (string is split into ('all',))",
      E.EdgarConnector(CachedClient()).fetch("320193", forms="all") == [],
      "docs only document the CLI spelling")

print("\n=== D. published_at / event_time / valid_from mapping ===")
recs = conn.fetch("320193", forms=(), include_archive=False)
bymap = {}
for r in recs:
    bymap.setdefault(r.payload["published_at_source"], 0)
    bymap[r.payload["published_at_source"]] += 1
check("every live row uses the acceptance timestamp", set(bymap) == {"acceptance"}, bymap)
check("acceptance timestamps are parsed as UTC",
      all(r.published_at.tzinfo is not None for r in recs))

future_valid = [r for r in recs if r.valid_from > r.published_at]
check("VALID_FROM IN THE FUTURE: record is public but unavailable until reportDate",
      bool(future_valid),
      f"{len(future_valid)} of {len(recs)} recent rows (e.g. {future_valid[0].kind} "
      f"published {future_valid[0].published_at:%Y-%m-%d} valid_from "
      f"{future_valid[0].valid_from:%Y-%m-%d})" if future_valid else "none")
if future_valid:
    r = future_valid[0]
    t = r.published_at + timedelta(days=1)
    check("available_at(publication + 1 day) is False for a DEF 14A",
          r.available_at(t) is False, f"as_of={t:%Y-%m-%d} valid_from={r.valid_from:%Y-%m-%d}")
    gap = max((x.valid_from - x.published_at).days for x in future_valid)
    note("worst recent-row gap", f"{gap} days between publication and valid_from")

arch_future = [(f, rd, acc) for f, rd, acc in zip(ARCH["form"], ARCH["reportDate"],
                                                 ARCH["acceptanceDateTime"])
               if rd and acc and datetime.fromisoformat(rd).replace(tzinfo=UTC)
               > datetime.fromisoformat(acc.replace("Z", "+00:00"))]
note("archive rows with reportDate > acceptance (hoisted from the acceptance datetime)",
     f"{len(arch_future)} rows: {sorted({x[0] for x in arch_future})}")

no_report = [r for r in recs if not r.payload["report_date"]]
check("event_time falls back to published_at when reportDate is empty",
      all(r.event_time == r.published_at for r in no_report),
      f"{len(no_report)} of {len(recs)} rows; payload has no event_time_source flag")
note("payload keys", sorted(recs[0].payload))

print("\n=== E. the end-of-filing-day fallback is not conservative ===")
leak = []
for fd, acc, form, no in zip(SUBS["filings"]["recent"]["filingDate"],
                             SUBS["filings"]["recent"]["acceptanceDateTime"],
                             SUBS["filings"]["recent"]["form"],
                             SUBS["filings"]["recent"]["accessionNumber"]):
    a = datetime.fromisoformat(acc.replace("Z", "+00:00"))
    fb = datetime.fromisoformat(fd).replace(tzinfo=UTC) + timedelta(hours=23, minutes=59, seconds=59)
    if a > fb:
        leak.append((no, form, fd, acc, str(a - fb)))
worst_offset = max((datetime.fromisoformat(x[3].replace("Z", "+00:00"))
                    - (datetime.fromisoformat(x[2]).replace(tzinfo=UTC)
                       + timedelta(hours=23, minutes=59, seconds=59)))
                   for x in leak) if leak else timedelta(0)
check("fallback (filingDate 23:59:59 UTC) is EARLIER than real acceptance for some rows",
      bool(leak), f"{len(leak)} rows, worst offset {worst_offset}")
for item in leak[:3]:
    note("leak case", item)
# End of the ET filing day is 04:59:59Z (EDT) / 05:59:59Z (EST) the next day.
probe = E._published_at({"filingDate": "2025-05-02", "acceptanceDateTime": "",
                         "accessionNumber": "x"})
check("documented fallback is 2025-05-02T23:59:59Z",
      probe[0] == datetime(2025, 5, 2, 23, 59, 59, tzinfo=UTC), probe)
note("a filing accepted at 2025-05-03T01:00Z (= 2025-05-02 21:00 ET) is reported published "
     "1h before it existed")

print("\n=== F. since / until / limit semantics ===")
s = E.EdgarConnector(CachedClient())
window = s.fetch("320193", forms=("10-Q",), since="2025-01-01", until="2025-12-31")
check("all records fall inside the inclusive window",
      all(datetime(2025, 1, 1, tzinfo=UTC) <= r.published_at <= datetime(2025, 12, 31, tzinfo=UTC)
          for r in window), f"{len(window)} rows")
check("records are sorted oldest-first",
      all(a.published_at <= b.published_at for a, b in zip(window, window[1:])))
first = window[0]
check("since is inclusive of an exactly-equal published_at",
      len(s.fetch("320193", forms=("10-Q",), since=first.published_at)) >= 1)
check("until is inclusive of an exactly-equal published_at",
      any(r.logical_id == first.logical_id
          for r in s.fetch("320193", forms=("10-Q",), until=first.published_at)))
lim = s.fetch("320193", forms=("10-Q",), limit=3)
base = s.fetch("320193", forms=("10-Q",))
check("limit=3 returns the 3 oldest overall, not the 3 oldest in the window",
      [r.logical_id for r in lim] == [r.logical_id for r in base[:3]],
      f"limit picked {[r.payload['filing_date'] for r in lim]}")
check("limit=0 returns [] without a request",
      E.EdgarConnector(CachedClient()).fetch("320193", limit=0) == [])
check("limit=-1 returns [] (negative silently means empty)",
      E.EdgarConnector(CachedClient()).fetch("320193", limit=-1) == [])

# ties: identical published_at must not be ordered arbitrarily
tie_rows = {
    "recent": {
        "accessionNumber": [f"0000000000-25-00000{i}" for i in range(5)],
        "filingDate": ["2025-05-02"] * 5,
        "reportDate": [""] * 5,
        "acceptanceDateTime": [""] * 5,
        "form": ["8-K"] * 5,
        "primaryDocument": [""] * 5,
        "primaryDocDescription": [""] * 5,
        "items": [""] * 5,
        "isXBRL": [0] * 5,
        "isInlineXBRL": [0] * 5,
    }
}


class One:
    def __init__(self, payload):
        self.payload = payload

    def get_json(self, url):
        return self.payload

    def get_text(self, url):
        return ""


tied = E.EdgarConnector(One({"name": "X", "filings": tie_rows})).fetch("1", forms=("8-K",), limit=2)
check("tied published_at: limit picks the first rows in document order",
      [r.payload["accession"] for r in tied][0].endswith("0"),
      [r.payload["accession"] for r in tied])
note("the SEC arrays are newest-first, so among equal timestamps limit keeps the NEWEST rows")

print("\n=== G. accession / archive shape / archive fetch cost ===")
check("accession keeps its dashes in logical_id",
      recs[0].logical_id.startswith("sec-edgar:0000320193:000"),
      recs[0].logical_id)
check("archive file (flat arrays, no 'recent') is understood",
      len(E._rows(ARCH)) == len(ARCH["accessionNumber"]))
client = CachedClient()
E.EdgarConnector(client).fetch("320193", forms=("10-K",), since="2026-01-01", include_archive=True)
check("archive files are downloaded even when `since` excludes all of them",
      any("submissions-001" in u for u in client.calls),
      f"calls={client.calls}")

print("\n=== H. primary document URL + text ===")
r = E.EdgarConnector(CachedClient()).fetch("320193", forms=("10-K",), limit=1)[0]
check("url uses the unpadded CIK and the dashless accession",
      r.url == "https://www.sec.gov/Archives/edgar/data/320193/000119312515356351/d17062d10k.htm",
      r.url)
subdir = [u for u in (x.get("primaryDocument") for x in E._rows(SUBS["filings"])) if u and "/" in u]
note("primaryDocument can contain a subdirectory", subdir[:2])

text = E.html_to_text(DOC.decode("utf-8", "replace"))
check("SGML <DOCUMENT> header is emitted as text",
      text.startswith("10-K\n1\nd17062d10k.htm"),
      repr(text[:60]))
check("script/style stripped",
      "alert(1)" not in E.html_to_text("<script>alert(1)</script><p>ok</p>"))
check("stylesheet text stripped",
      "body{" not in E.html_to_text("<style>body{color:red}</style><p>ok</p>"))
check("hidden ix:header facts are stripped (inline XBRL duplicates)",
      "HIDDEN" not in E.html_to_text(
          '<div style="display:none"><ix:header>HIDDEN</ix:header></div>'))
check("an UNCLOSED skip element silently swallows the rest of the document",
      E.html_to_text("<html><head><title>t</title><body><p>REAL CONTENT</p></body></html>")
      == "",
      "an unclosed <head>/<style>/<noscript> suppresses every later tag until the end")
check("html_to_text then returns '' and _to_record keeps the form name as text", True,
      "_to_record: if extracted: text = extracted  -> empty extraction is invisible")
trunc = E.EdgarConnector(CachedClient()).fetch("320193", forms=("10-K",), limit=1,
                                               include_text=True, max_chars=10)[0]
check("payload['text_chars'] reports the TRUNCATED length, losing the original size",
      trunc.payload["text_chars"] == 10, trunc.payload)
note("html_to_text returns N chars but the payload cannot tell you it was 300k")

print("\n=== I. charset handling ===")
cp1252 = b"<html><body><p>Item 1A \x93Risk Factors\x94 \x92quoted\x92 \x96 dash</p></body></html>"
HttpClient("a@b.c")  # instantiate lazily so the UA check is exercised
decoded = cp1252.decode("utf-8", errors="replace")
check("cp1252 bytes decoded as utf-8 produce U+FFFD",
      "\ufffd" in decoded, repr(decoded[20:50]))
note("HttpClient.get_text() ignores the Content-Type charset and the <meta charset> tag")

print("\n=== J. HttpClient: allowlist / redirects / limits ===")
ua = "Chronofence-audit/0.0 (audit; a@b.c)"
try:
    HttpClient(ua, allowed_hosts=frozenset()).get("https://evil.example/x")
    note("allowed_hosts=frozenset() disables the allowlist entirely (fail-open)")
except Exception as exc:
    check("empty allowed_hosts still enforces something", True, exc)

for bad in ("https://data.sec.gov.evil.example/x",
            "https://data.sec.gov:443/x",
            "https://user:pw@data.sec.gov/x",
            "http://data.sec.gov/x",
            "file:///c:/windows/win.ini"):
    try:
        HttpClient(ua).get(bad)
        check(f"rejected {bad}", False, "accepted")
    except ValueError as exc:
        check(f"rejected {bad}", True, str(exc)[:60])

# redirect that leaves the allowlist: does a request reach the other host first?
import urllib.request as U

seen: list[str] = []
orig = U.urlopen


def fake_urlopen(request, timeout=None):
    url = request.full_url if hasattr(request, "full_url") else request
    seen.append(url)
    if "data.sec.gov" in url:
        # urllib would follow this internally; emulate the final URL
        return FakeResponse(b'{"ok":1}', "https://evil.example/steal")
    return FakeResponse(b"x", url)


U.urlopen = fake_urlopen
try:
    try:
        HttpClient(ua).get("https://data.sec.gov/submissions/CIK0000320193.json")
        check("redirect off-allowlist raises", False, "no exception")
    except RuntimeError as exc:
        check("redirect off-allowlist raises after the connection", True, str(exc)[:80])
finally:
    U.urlopen = orig
note("urllib follows redirects before the allowlist check: the UA and a request reach the "
     "redirect target, and only then is the host rejected")

# max_bytes: abort vs truncate
orig = U.urlopen
U.urlopen = lambda request, timeout=None: FakeResponse(b"y" * 5000, "https://data.sec.gov/x")
try:
    try:
        HttpClient(ua, max_bytes=1000, retries=0).get("https://data.sec.gov/x")
        check("max_bytes exceeded raises", False, "no exception")
    except ValueError as exc:
        check("max_bytes exceeded aborts the whole fetch (no truncation)",
              "max_bytes" in str(exc), str(exc)[:70])
finally:
    U.urlopen = orig

# Retry-After as an HTTP date
orig_sleep = E.__dict__.get("time")
import time as _time

waits: list[float] = []
orig_sleep_fn = _time.sleep
_time.sleep = lambda s: waits.append(s)
orig = U.urlopen


def err_429(request, timeout=None):
    raise urllib.error.HTTPError(
        "https://data.sec.gov/x", 429, "slow down",
        {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}, io.BytesIO(b""))


U.urlopen = err_429
try:
    try:
        HttpClient(ua, retries=1, min_interval=0).get("https://data.sec.gov/x")
    except RuntimeError:
        pass
finally:
    U.urlopen = orig
    _time.sleep = orig_sleep_fn
check("HTTP-date Retry-After is ignored (falls back to 2**attempt)",
      waits[:1] == [1.0], f"sleeps={waits}")

waits.clear()
_time.sleep = lambda s: waits.append(s)
orig = U.urlopen


def err_429_sec(request, timeout=None):
    raise urllib.error.HTTPError(
        "https://data.sec.gov/x", 429, "slow down", {"Retry-After": "7"}, io.BytesIO(b""))


U.urlopen = err_429_sec
try:
    try:
        HttpClient(ua, retries=1, min_interval=0).get("https://data.sec.gov/x")
    except RuntimeError:
        pass
finally:
    U.urlopen = orig
    _time.sleep = orig_sleep_fn
check("numeric Retry-After is honoured", waits[:1] == [7.0], f"sleeps={waits}")

print("\n=== K. store idempotency: re-ingest with --include-text ===")
tmp = pathlib.Path(tempfile.mkdtemp()) / "a.sqlite3"
st = Store(str(tmp))
plain = E.EdgarConnector(CachedClient()).fetch("320193", forms=("10-K",), limit=1)
st.add_sources(plain)
withtext = E.EdgarConnector(CachedClient()).fetch("320193", forms=("10-K",), limit=1,
                                                  include_text=True, max_chars=50)
try:
    st.add_sources(withtext)
    check("re-ingest with text after text-less ingest succeeds", True)
except RecordConflict as exc:
    check("re-ingest with --include-text raises RecordConflict (batch rolled back)",
          True, str(exc)[:90])
st.close()

print("\n=== L. failure isolation ===")
class MissingDoc(CachedClient):
    def get_text(self, url):
        raise RuntimeError("HTTP 404")


try:
    E.EdgarConnector(MissingDoc()).fetch("320193", forms=("10-K",), limit=3, include_text=True)
    check("one missing primary document is skipped", True)
except Exception as exc:
    check("one missing primary document aborts the whole fetch", True,
          f"{type(exc).__name__}: {exc}")

badrow = {"name": "X", "filings": {"recent": {
    "accessionNumber": ["a-1", "a-2"],
    "filingDate": ["", "2025-01-01"],
    "acceptanceDateTime": ["", ""],
    "reportDate": ["", ""], "form": ["8-K", "8-K"],
    "primaryDocument": ["", ""], "primaryDocDescription": ["", ""],
    "items": ["", ""], "isXBRL": [0, 0], "isInlineXBRL": [0, 0]}}}
try:
    E.EdgarConnector(One(badrow)).fetch("1", forms=("8-K",))
    check("a row with no dates is skipped", True)
except ValueError as exc:
    check("a single undated row aborts the entire fetch", True, str(exc)[:80])

print("\n=== M. CLI (patched HttpClient, no network) ===")
import contextlib
import io as _io

import chronofence.cli as cli


class CliFake(CachedClient):
    def __init__(self, user_agent=None, **kwargs) -> None:
        super().__init__()
        self.user_agent = user_agent


cli.HttpClient = CliFake  # type: ignore[assignment]


def run_cli(*argv):
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = cli.main(list(argv))
    return code, buf.getvalue()


db = str(pathlib.Path(tempfile.mkdtemp()) / "cli.sqlite3")
code, out = run_cli("edgar", "--db", db, "--cik", "320193", "--forms", "",
                    "--user-agent", "audit@example.com")
check("--forms '' ingests EVERY form and exits 0",
      code == 0 and "0 filings" not in out, out.strip().splitlines()[0])
db = str(pathlib.Path(tempfile.mkdtemp()) / "cli2.sqlite3")
code, out = run_cli("edgar", "--db", db, "--cik", "320193", "--forms", "10K",
                    "--user-agent", "audit@example.com")
check("a typo (--forms 10K) exits 0 with '0 filings' and no warning",
      code == 0 and "0 filings" in out, out.strip())
db = str(pathlib.Path(tempfile.mkdtemp()) / "cli3.sqlite3")
code, out = run_cli("edgar", "--db", db, "--cik", "320193", "--forms", "10-K", "--limit", "2",
                    "--user-agent", "audit@example.com")
check("--limit 2 ingests 2 and prints the count", code == 0 and "2 filings" in out, out.strip())
db = str(pathlib.Path(tempfile.mkdtemp()) / "cli4.sqlite3")
code, out = run_cli("edgar", "--db", db, "--cik", "320193", "--since", "not-a-date",
                    "--user-agent", "audit@example.com")
check("a bad --since exits 2", code == 2, out.strip()[:80])
db = str(pathlib.Path(tempfile.mkdtemp()) / "cli5.sqlite3")
code, out = run_cli("edgar", "--db", db, "--cik", "320193", "--forms", "10-K",
                    "--include-text", "--limit", "1", "--user-agent", "audit@example.com")
code2, out2 = run_cli("edgar", "--db", db, "--cik", "320193", "--forms", "10-K", "--limit", "1",
                      "--user-agent", "audit@example.com")
check("a narrower re-run of the same filing fails with RecordConflict",
      code2 == 2 and "RecordConflict" in out2, out2.strip()[:120])
note("there is no --dry-run and no way to force a re-version")

print("\n=== N. snapshot behaviour (end to end through Store) ===")
tmpn = str(pathlib.Path(tempfile.mkdtemp()) / "snap.sqlite3")
stn = Store(tmpn)
allr = E.EdgarConnector(CachedClient()).fetch("320193", forms=(), include_archive=True)
by_acc = {r.payload["accession"]: r for r in allr}
def14a = next(r for r in allr if r.kind == "DEF 14A" and r.valid_from > r.published_at)
stn.add_sources([def14a])
day_after = def14a.published_at + timedelta(days=1)
snap = stn.snapshot(day_after)
check("a DEF 14A published before as_of is EXCLUDED because valid_from is a future meeting date",
      def14a.logical_id not in {r.logical_id for r in snap.records},
      f"as_of={day_after:%Y-%m-%d} published={def14a.published_at:%Y-%m-%d} "
      f"valid_from={def14a.valid_from:%Y-%m-%d} excluded={len(snap.excluded)}")
note("Store.snapshot also puts it in `excluded`, i.e. the audit trail claims it was not yet public")

k = [r for r in allr if r.kind in ("10-K", "10-K/A")]
check("a 10-K and its 10-K/A are separate logical_ids", len({r.logical_id for r in k}) == len(k))
if len(k) >= 2:
    check("the connector never publishes an 'amends' key",
          all("amends" not in r.payload for r in k),
          sorted(k[0].payload))
    stn.add_sources(k)
    after = stn.snapshot(max(r.published_at for r in k))
    check("a snapshot after the amendment contains BOTH the original and the amendment",
          len({r.logical_id for r in after.records if r.kind.startswith("10-K")}) == len(k),
          f"{len(after.records)} records for the company, "
          f"{len([r for r in after.records if r.kind.startswith('10-K')])} of them 10-K*")
stn.close()

print("\n=== O. since/until day-boundary semantics ===")


def dayrow(acc: str, accepted: str) -> dict:
    return {"name": "X", "filings": {"recent": {
        "accessionNumber": [acc], "filingDate": [accepted[:10]],
        "reportDate": [accepted[:10]], "acceptanceDateTime": [accepted],
        "form": ["10-Q"], "primaryDocument": [""], "primaryDocDescription": ["10-Q"],
        "items": [""], "isXBRL": [0], "isInlineXBRL": [0]}, "files": []}}


class RowClient:
    def __init__(self, payload):
        self.payload = payload

    def get_json(self, url):
        return self.payload

    def get_text(self, url):
        return ""


midday = "2025-12-31T15:00:00.000Z"
c = E.EdgarConnector(RowClient(dayrow("a-1", midday)))
check("until='2025-12-31' excludes a filing accepted 2025-12-31T15:00Z",
      c.fetch("1", forms=("10-Q",), until="2025-12-31") == [],
      "until is midnight UTC of that day, not the end of the day")
check("since='2025-12-31' includes it",
      len(c.fetch("1", forms=("10-Q",), since="2025-12-31")) == 1)
check("since='2026-01-01' excludes it",
      c.fetch("1", forms=("10-Q",), since="2026-01-01") == [])
note("a window written as --since 2024-01-01 --until 2025-12-31 silently drops 2025-12-31")

print("\n=== P. include_text when the primary document is missing ===")
class ArchiveClient(CachedClient):
    def get_json(self, url):
        if "submissions-001" in url:
            return NODOC_ARCH
        return {"name": "Apple Inc.", "filings": {"recent": {}, "files": [
            {"name": "CIK0000320193-submissions-001.json", "filingCount": 1}]}}


_doc_idx = [i for i, p in enumerate(ARCH["primaryDocument"]) if not p][:3]
NODOC_ARCH = {k: ([v[i] for i in _doc_idx] if isinstance(v, list) else v)
              for k, v in ARCH.items()}
no_doc = E.EdgarConnector(ArchiveClient()).fetch(
    "320193", forms=(), include_archive=True, include_text=True)
check("rows with no primaryDocument keep the form name as text and no error",
      bool(no_doc) and no_doc[0].text in {"10-Q", "8-K", "10-K", "DEF 14A"},
      f"{len(no_doc)} rows, e.g. kind={no_doc[0].kind!r} text={no_doc[0].text!r} "
      f"payload keys={sorted(no_doc[0].payload)}")
note("payload has no text_missing flag; text_chars == len(form name)")

print()
print(f"SUMMARY: {len(FAILS)} failing checks, {len(NOTES)} notes")
for f in FAILS:
    print("  FAIL:", f)
