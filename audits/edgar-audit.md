# SEC EDGAR connector — independent audit

**Auditor:** independent adversarial review (subagent), read-only.
**Date:** 2026-12-13.
**No source or test file was modified.** Probes live in `audits/` only.

Files audited (SHA-256 prefix of the exact revision):

| File | sha256[:16] | bytes |
|---|---|---|
| `chronofence/connectors/edgar.py` | `eb77ac0acfaa8000` | 12950 |
| `chronofence/connectors/base.py` | `471676def68cb1f9` | 4493 |
| `chronofence/cli.py` | `ce4e0178d98e6313` | 13028 |
| `tests/test_edgar.py` | `5c9f60c15bceba51` | 7597 |
| `docs/CONNECTORS.md` | `368894ded96fd003` | 6484 |

These files were being written while this audit started (mtimes 22:58–23:15;
`cli.py` changed mid-audit without altering `_cmd_edgar`). All line numbers below
were re-derived from the hashes above. If a file changes again, re-check before
acting.

---

## 1. Method and live requests

Probes:

| Probe | Network | What it does |
|---|---|---|
| `audits/probe_edgar_live.py` | 2 GETs, first run only | Fetches Apple's submissions JSON and one 10-K primary document, then analyses them through the connector. Results are cached. |
| `audits/probe_edgar_offline.py` | none (cache only) | 70+ checks across CIK/form/time/limit/URL/text/HTTP/CLI/store behaviour. |
| `audits/probe_edgar_redirect.py` | none | Shows urllib's redirect handler will follow a cross-host 302 and keep the `User-Agent`. |

Raw evidence cached in `audits/_cache/` so every claim is reproducible offline.

HTTP requests actually issued to SEC (5 total, ~3.7 MB):

1. `GET https://data.sec.gov/submissions/CIK0000320193.json` (1.4 MB, 1 002 rows)
2. `GET https://data.sec.gov/submissions/CIK0000320193-submissions-001.json` (208 KB, 1 287 rows, 1994–2015)
3. `GET https://www.sec.gov/Archives/edgar/data/320193/000119312515356351/d17062d10k.htm` (1.3 MB)
4. `GET https://www.sec.gov/files/company_tickers.json` (791 KB, 10 338 tickers)
5. `HEAD` on the 32 MB DEF 14A primary document (headers only; `Content-Length` absent, `Content-Type: text/html` with **no charset**)

All were spaced at least 0.5 s apart with a real `User-Agent` containing a
contact address.
The suite `pytest tests/test_edgar.py` passes: **10 passed**.

---

## 2. What is correct (verified against the live API)

Confirmed good, so the report does not waste your attention on them:

- **CIK normalisation.** `CIK320193`, `320193`, `" 320193"` → `0000320193`.
- **Archive URL / accession handling.** Archive files are *flat* (no `recent`
  wrapper) and `_rows` handles both shapes (`edgar.py:108-134`). Verified on the
  1 287-row archive file.
- **Primary-document URL shape.** `.../data/{int(cik)}/{accession without dashes}/{primaryDocument}`
  is exactly right, including `primaryDocument` values that contain a
  subdirectory (`xslF345X06/form4.xml`, `xsl144X01/primary_doc.xml`).
- **Acceptance timestamps.** All 2 289 rows carry `acceptanceDateTime`, always
  `...Z`. Parsed as UTC, no naive-datetime leak.
- **`logical_id`.** `sec-edgar:{cik}:{accession}` is stable and unique; the
  recent/archive de-duplication is correct.
- **Ticker map.** 10 338 entries, all-uppercase, no duplicates, integer
  `cik_str`, dash-suffixed share classes (`BRK-B`, `MOG-A`). Exact-uppercase match
  works for every ticker in the file; `aapl`/`BRK-B` resolve.
- **Host allowlist, direct requests.** Rejected: `http://`, `file://`,
  `https://data.sec.gov.evil.example`, `https://data.sec.gov:443` (port),
  `https://user:pw@data.sec.gov` (userinfo). `netloc` matching is strict, which
  is the safe direction.
- **Redirect rejection (after the fact).** A response whose final URL is off
  allowlist raises `RuntimeError`.
- **429 handling.** Numeric `Retry-After` is honoured (7 → 7 s sleep); the
  TCP-level retry loop covers 408/409/429/5xx.
- **Throttle.** `min_interval=0.15` → 6.7 req/s, under SEC's 10/s.
- **TLS.** No `ssl` import, no custom context, no `_create_unverified_context`:
  urllib's default verifying context applies. `Accept-Encoding: identity`
  avoids the gzip-decode trap.
- **Hidden-text extraction.** `_SKIP_TAGS` includes `ix:header`/`ix:hidden`, and
  `style="display:none"`/`visibility:hidden` subtrees are dropped — inline-XBRL
  duplicate facts do not leak into the text.

---

## 3. Findings

Severity is about impact on the product's core claim ("a decision at time *t*
sees exactly the records it should"), not code style.

| # | Sev | One line |
|---|---|---|
| F1 | **High** | `valid_from = reportDate` puts DEF 14A / PRE 14A in the *future*: a public proxy statement is invisible until the annual meeting, up to 64 days. |
| F2 | **High** | Re-ingesting a filing with `--include-text` (or a different `--max-chars`) raises `RecordConflict` and rolls back the whole batch. |
| F3 | **Medium** | The "conservative" end-of-filing-day fallback is computed in UTC over an Eastern calendar date: 37/1 002 live rows would be published hours early. |
| F4 | **Medium** | One missing/oversized/undated filing aborts the entire ingest; the 30 MB cap *raises* instead of truncating. |
| F5 | **Medium** | `--forms` is a minefield: `""` means *all*, a typo means *zero*, `10-K` silently includes `10-K/A` and silently drops `10-K405`. |
| F6 | **Medium** | SSRF: the allowlist is checked *after* urllib has followed the redirect (incl. http downgrade and 169.254.169.254); empty `allowed_hosts` disables it entirely. |
| F7 | **Medium** | Docs promise `payload["amends"]`; it is never emitted, so an amendment and its original are equal-weight peers in every snapshot. |
| F8 | Medium-Low | `--until YYYY-MM-DD` is midnight UTC: the last day of every window is silently dropped. |
| F9 | Low | Every document is decoded as UTF-8; SEC serves `text/html` with no charset, so cp1252 filings become U+FFFD. |
| F10 | Low | `text_chars` records the *truncated* length; the original size is unrecoverable. |
| F11 | Low | Missing primary document, or an unclosed `<head>`/`<style>`, silently degrades `text` to the form name with no flag. |
| F12 | Low | `--limit` tie-break contradicts "oldest first" for same-timestamp rows. |
| F13 | Low | `normalize_cik` accepts >10 digits and produces a 404 URL instead of `ValueError`. |
| F14 | Low | `--archive` downloads every archive file even when `since` excludes all of them. |
| F15 | Low | CLI leaks the `Store` connection on exception; partial commits; no `--dry-run`. |
| F16 | Info | SGML `<DOCUMENT>` header lands in `text`. |
| F17 | Info | `valid_to` is never set: a 2026 snapshot contains a 2015 10-K. |

---

### F1 — `valid_from = reportDate` can be in the future (High)

`chronofence/connectors/edgar.py:329-335` (and `:381`)

```python
if report_date:
    event_time = parse_datetime(report_date, "reportDate")
    valid_from = event_time          # <-- reportDate, unconditionally
```

`SourceRecord.available_at` (`schema.py:101-108`) requires `valid_from <= as_of`.
For a proxy statement, EDGAR's `reportDate` is **the date of the annual meeting**,
which is scheduled *after* publication.

Live evidence (Apple, cached payloads):

- recent file: **11 of 1 002** rows have `reportDate > acceptanceDateTime`
- archive file: **27 of 1 287** rows (`DEF 14A` 21, `PRE 14A` 6)
- worst gap: **56 days** in the recent file, **64 days** in the archive. A recent
  example is `DEF 14A` `0001193125-16-422528`, published
  `2016-01-06T21:30:09Z`, `reportDate` `2016-02-26`.

Reproduction:

```powershell
cd chronofence
python audits\probe_edgar_offline.py    # sections D and N
```

```
[PASS] VALID_FROM IN THE FUTURE :: 11 of 1002 recent rows (e.g. DEF 14A published 2016-01-06 valid_from 2016-02-26)
[PASS] available_at(publication + 1 day) is False for a DEF 14A :: as_of=2016-01-07 valid_from=2016-02-26
[PASS] a DEF 14A published before as_of is EXCLUDED because valid_from is a future meeting date :: ... excluded=1
```

End-to-end through `Store.snapshot`: the record is dropped from `records` **and**
placed in `Snapshot.excluded`, i.e. the audit trail asserts it "was not yet
public" when in fact it was public. That is the exact class of error the product
exists to prevent, pointing the other way.

Reachable by `chronofence edgar --forms all` (documented at
`docs/CONNECTORS.md:62`) and by `--forms DEF 14A`.

**Fix.** `valid_from` must never post-date publication. Minimum change:

```python
valid_from = min(event_time, published_at)
payload["event_time_source"] = "reportDate" if report_date else "published_at"
```

Keep `event_time` as the meeting date (that is genuinely when the fact applies),
but make availability follow publication. A test should assert
`r.valid_from <= r.published_at` for every record of every form.

---

### F2 — Re-ingest with text raises `RecordConflict` (High)

`edgar.py:372-382` + `store.py:167-209`

`record_id` is derived from `logical_id@version:hash(text, payload)` while the
table has `UNIQUE (logical_id, version)`. So the same filing with *any* content
difference — text present vs absent, a different `--max-chars`, a changed
extractor — is a new `record_id` with the same `(logical_id, 1)`, which the
insert rejects.

Reproduction (both CLI and Python form in the probe):

```powershell
$env:CHRONOFENCE_USER_AGENT="Chronofence/0.1 (you@example.com)"
chronofence edgar --db r.sqlite3 --cik 320193 --forms 10-K --limit 1
chronofence edgar --db r.sqlite3 --cik 320193 --forms 10-K --limit 1 --include-text
# RecordConflict: logical_id='sec-edgar:0000320193:0001193125-15-356351' version=1 already exists
```

The failure is inside `Store.add_sources`, whose transaction covers the **whole
batch**, so the entire run is rolled back. The natural workflow "ingest the
index, then add text later" always fails.

**Fix.** Treat a content change for `(logical_id, version)` as a new version
(`SELECT MAX(version) … + 1`), or upsert when the published_at is unchanged, or
exclude `text`/`max_chars` from the identity. At minimum, catch
`RecordConflict` per record and report it without dropping the batch.

---

### F3 — The fallback `published_at` is optimistic, not conservative (Medium)

`edgar.py:137-150`

```python
end_of_day = parse_datetime(filing, "filingDate") + timedelta(hours=23, minutes=59, seconds=59)
```

`filingDate` is an **Eastern** calendar date; `+23:59:59` is applied in **UTC**.
EDGAR's own pre-2002 placeholders confirm the convention: 1994 rows carry
`acceptanceDateTime = filingDate + 05:00:00Z`.

Live evidence: for **37 of 1 002** rows the fallback would be *earlier* than the
real acceptance time — by 1–2 hours for ordinary forms, and by 5–7 days for a
handful of administrative `NO ACT` rows. Example: `0000320193-23-000093` (Form
4), `filingDate 2023-10-03`, real acceptance `2023-10-04T01:09:17Z` — 1 h 09 m
before the fabricated timestamp. Pathological rows are worse: accession
`9999999997-17-000809` has `filingDate 2016-10-27` and acceptance
`2017-02-16` (112 days later).

Also note the direction is form-dependent: for 10-K/10-Q accepted after 17:30 ET,
`filingDate` rolls to the next business day, so the fallback is then genuinely
conservative. That inconsistency makes the bug hard to reason about.

**Fix.** Use an upper bound that cannot precede acceptance:

```python
end_of_day = parse_datetime(filing, "filingDate") + timedelta(days=1)  # 00:00Z next day
```

or `+05:00:00Z` to cover the Eastern day, and rename the source label to
`filing_date_upper_bound`. Better still: treat a missing acceptance timestamp as
"unknown" and exclude the row (or refuse it) rather than invent a timestamp.
`tests/test_edgar.py:111-119` currently asserts the unsafe `23:59:59Z` value, so
the bug is pinned by the suite.

---

### F4 — One bad filing kills the whole run (Medium)

Three independent single-points-of-failure inside `fetch`:

1. `edgar.py:348` — `raw = self.client.get_text(url)` has no error handling. One
   404 aborts all N records.
2. `edgar.py:141-145` — `_published_at` raises if `filingDate` is empty. One
   undated row aborts everything.
3. `base.py:71-75` — a body over `max_bytes` raises `ValueError` instead of
   truncating.

Live case for (3): `0001308179-25-000008` (DEF 14A, 2025-01-10) reports
`size = 32 132 682`, above the 30 000 000 cap. `HEAD` confirms the primary
document is served as `text/html`; a proxy statement of that total size is
dominated by its primary document, so `--include-text` on
`--forms all --since 2025-01-01` for Apple will very likely abort.

Reproduction: probe section L prints
`one missing primary document aborts the whole fetch :: RuntimeError: HTTP 404`
and `a single undated row aborts the entire fetch`.

**Fix.** Per-filing isolation:

```python
for ...:
    try:
        records.append(self._to_record(...))
    except Exception as exc:
        skipped.append({"accession": ..., "error": f"{type(exc).__name__}: {exc}"})
```

Return `(records, skipped)` or put `payload["fetch_error"]` on the record, and
truncate rather than raise on `max_bytes` (a truncated 10-K is still evidence).

---

### F5 — `--forms` filtering is a footgun (Medium)

`edgar.py:97-105`, `edgar.py:246-247`, `cli.py:164-168`

Measured behaviour against real form names:

| input | result |
|---|---|
| `--forms ""` | **every form** (1 002 records, incl. Form 4, 144, UPLOAD, CERT, CORRESP) |
| `--forms ,` | every form |
| `--forms 10K` (typo) | **0 records, exit 0, no warning** |
| `--forms 10-K` | 10-K **and 10-K/A** (silently) |
| `--forms 10-K` + `--archive` | **drops** 10-K405 (2 real Apple filings) and `NT 10-K` |
| `--forms all` (CLI) | all forms |
| `forms="all"` (Python) | **0 records** — the string is split into `("all",)` |
| `--forms 10-K,all` | only 10-K (the "all" token is ignored) |

The `10-K/A` inclusion is defensible (an amendment is a later 10-K fact) but it
is undocumented and it changes `kind`, so a downstream `kinds=["10-K"]` filter
silently drops amendments. The `10-K405` exclusion loses the *original* annual
reports of many 1990s issuers — unrecoverable through any `--forms` value, since
`10-K405` matches neither `10-K` nor `10-K/A`.

**Fix.** Validate the requested set against the forms actually present, print the
distinct forms seen and the matched count, return a non-zero exit when a
requested form matches nothing, and support family prefixes (`10-K*`, `8-K*`).
Normalise `"all"`/`"*"` in `EdgarConnector.fetch` too, not only in the CLI.

---

### F6 — Network safety: allowlist does not survive a redirect (Medium)

`base.py:44-50`, `base.py:62-70`, `base.py:27-28`

Three gaps, all demonstrated:

1. **Redirect.** `urllib.request.urlopen` follows up to 10 redirects itself. The
   allowlist is only consulted on `response.geturl()`, *after* the request to
   the new host has been issued — and urllib copies headers, so the contact
   address in the `User-Agent` goes with it.

   ```
   $ python audits/probe_edgar_redirect.py
   302 -> https://evil.example/steal        | headers kept: {'User-agent': 'ua a@b.c'}
   301 -> http://evil.example/plain         | headers kept: {'User-agent': 'ua a@b.c'}
   307 -> https://169.254.169.254/latest/meta-data/ | headers kept: {'User-agent': 'ua a@b.c'}
   ```

   Note the 301 case is a **downgrade to plaintext**, which the `scheme != https`
   check never sees.

2. **Fail-open allowlist.** `if self.allowed_hosts and parsed.netloc not in ...`
   means `HttpClient(ua, allowed_hosts=frozenset())` permits **any host**.
   `allowed_hosts=frozenset()` reads as "deny everything", not "allow
   everything". The connector is explicitly designed for injection
   (`EdgarConnector(client)`), so this is reachable configuration, not theory.

3. **`require_contact=False`** (`base.py:28,34`) switches off the SEC
   User-Agent requirement that `docs/CONNECTORS.md:26` says is mandatory.

Mitigating: the URLs the connector builds are all constructed from validated
digits plus SEC-provided fields, so there is no attacker-controlled host today.
This is defence-in-depth against an open redirect or a compromised SEC edge, not
an exploitable hole from the CLI.

**Fix.**

```python
class _AllowlistRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urllib.parse.urlparse(newurl)
        if p.scheme != "https" or p.netloc not in ALLOWED:
            raise RuntimeError(f"refusing redirect to {newurl!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)
```

and make an empty `allowed_hosts` deny everything. Drop `require_contact` from
the public dataclass or document it as a test-only escape hatch.

---

### F7 — `payload["amends"]` is documented but never written (Medium)

`docs/CONNECTORS.md:92` says: *"If you want amendment chains, model them as a new
`logical_id` with a shared `payload['amends']`."*

`edgar.py:356-371` writes 14 payload keys, none of which is `amends` (probe
section N prints the key list). Consequence: `Store.snapshot` treats a 10-K and
its 10-K/A as two independent, equally valid facts. Apple's data contains 31
original 10-Ks (12 recent + 19 archive) and 2 10-K/A amendments; a snapshot that
covers both amendments holds the original and the amendment side by side, with no
way for the prompt or the model to know which supersedes which.

**Fix.** Emit `payload["amends"] = null` for originals and the parent accession
for `/A` forms when SEC provides it (the submissions JSON does not, so derive:
same `form` prefix + same `reportDate`, nearest earlier accession), or delete the
sentence from the docs. Do not leave the promise unimplemented.

---

### F8 — `--until YYYY-MM-DD` silently drops the last day (Medium-Low)

`edgar.py:248-249` parses `until` with `parse_datetime`, which maps a date-only
string to **midnight UTC**; `edgar.py:279-280` then rejects anything later.

Probe section O:

```
until='2025-12-31' excludes a filing accepted 2025-12-31T15:00Z   -> PASS
since='2025-12-31' includes it                                    -> PASS
```

So `--since 2024-01-01 --until 2025-12-31` omits **every** filing accepted during
2025-12-31, with no message. Symmetrically, `--since` is UTC midnight, i.e.
19:00/20:00 ET the previous day, so a "from 1 January" window starts 4–5 hours
early and can pull in 31 December filings.

**Fix.** `until` should mean end of day: `until_dt = date + 1 day` for date-only
input (and compare `published_at < until_dt`). Document that `since`/`until` are
UTC instants, or accept `--since 2024-01-01` as ET and convert.

---

### F9 — No charset detection (Low)

`base.py:103-105` decodes with `utf-8, errors="replace"`; `edgar.py:348` uses the
default. `Content-Type` and `<meta charset>` are ignored.

Verified live: the DEF 14A primary document is served
`Content-Type: text/html` **with no charset parameter**, so the client's UTF-8
choice is a guess, not what the server declared. Filings encoded cp1252 (curly
quotes, en dashes, `®`) become U+FFFD, which corrupts the text a model reads.

Probe section I: `cp1252 bytes decoded as utf-8 produce U+FFFD :: '1A \ufffdRisk Factors\ufffd …'`.

**Fix.** In `get_text`, accept the response headers, honour
`Content-Type; charset=`, then a `<meta charset>` sniff, then `cp1252`, then UTF-8
with `errors="replace"`.

---

### F10 — `text_chars` hides the original length (Low)

`edgar.py:369-370` records `len(text)` **after** truncation and there is no
`text_chars_original`. In the probe, a 302 367-character 10-K truncated to 10
chars reports `{"text_truncated": True, "text_chars": 10}`. An auditor cannot
tell a truncation at 200 000 from a genuinely tiny document.

**Fix.** `payload["text_chars"] = len(text)` and
`payload["text_chars_extracted"] = original_len`.

---

### F11 — Empty extraction is indistinguishable from "no text" (Low)

`edgar.py:345-354`:

```python
text = str(row.get("primaryDocDescription") or "") or form
if include_text and url:
    extracted = html_to_text(raw)
    if extracted: text = extracted      # silently keeps the form name on empty
```

Two triggers observed:

- **No `primaryDocument`**: 109 of 1 287 archive rows (19 are 10-Qs, 16 are 8-Ks,
  5 are 10-Ks). `--include-text` yields `text="10-Q"`, `url=None`, no flag.
- **Unclosed skip tag**: `<html><head><title>t</title><body>…` (no `</head>`)
  leaves `_skip_stack == ["head"]` for the rest of the document, so
  `html_to_text` returns `""`. Probe section H asserts this returns `""`.

**Fix.** Set `payload["text_status"] ∈ {"ok","missing_document","empty_extraction","truncated"}`
and log a warning when a requested text is not produced.

---

### F12 — `--limit` tie-break is newest-first (Low)

`edgar.py:292-296` sorts only by `published_at`, so equal timestamps keep
container order, and the SEC arrays are newest-first. Ties are common precisely
where the fallback applies (every row on the same `filingDate` shares
`23:59:59Z`). Probe section F:

```
tied published_at: limit picks the first rows in document order ->
['0000000000-25-000000', '0000000000-25-000001']
```

The order is document order, and the SEC arrays are newest-first, so among equal
timestamps the **newest** rows survive the `limit` cut. "oldest first" is
therefore not guaranteed within a day.

**Fix.** Sort by `(published_at, filingDate, accession)` ascending.

---

### F13 — `normalize_cik` accepts more than 10 digits (Low)

`edgar.py:87-94` has no range check: `normalize_cik("99999999999")` returns
`"99999999999"` (11 characters) and the connector then requests
`CIK99999999999.json`, which 404s. A `ValueError` at the boundary is cheaper than
a network round trip. Also, `normalize_cik(True)` rejects (good), but
`normalize_cik("CIK 320193")` (space after the prefix) rejects with a message
that does not explain why.

---

### F14 — Archive files are fetched unconditionally (Low)

`edgar.py:260-269` downloads every `filings.files[]` entry as soon as
`include_archive` is true, before any `since`/`limit` filtering. Probe section G
confirms the 1994–2015 archive is fetched for `--since 2026-01-01`. For a large
old filer this is several sequential 1–5 MB requests and, at 0.15 s spacing,
seconds of wall clock for nothing. Filter `files[]` by `filingTo`/`filingFrom`
against `since` before downloading.

---

### F15 — CLI resource handling (Low)

`cli.py:170-199`: `store = Store(...)` then a loop that can raise; `store.close()`
is only on the success path. `add_sources` commits per target, so a failure on
the second `--cik` leaves the first target committed while the process exits 2
(half a run, no summary line). Use `with Store(...)` or `try/finally`.

---

### F16 — SGML header in text (Info)

The real 10-K primary document is an SGML envelope. `text` begins:

```
10-K | 1 | d17062d10k.htm | FORM 10-K | Table of Contents | UNITED STATES …
```

Six lines of filing metadata are prepended to the document body. Harmless, but
it wastes context and can mislead a model about the section structure. Strip the
leading `<DOCUMENT>…<TEXT>` block.

### F17 — `valid_to` is never set (Info)

`edgar.py:372-382` never sets `valid_to`, so `available_at` is true forever. A
2026 snapshot contains Apple's 2015 10-K alongside the 2025 one. If "the period
the filing describes" is meant to end when a newer filing for the same period
arrives, this needs a `valid_to` (or a `supersedes` link). At minimum document
that filings are permanent facts.

---

## 4. Do the tests cover the boundary?

`pytest tests/test_edgar.py` → **10 passed**. The suite is clean and readable
but it tests parsing, not the contract. `docs/CONNECTORS.md:98` states the rule:

> 3. Test the boundary: a decision one second before publication must not see the record.

No test does that. Concretely missing:

| Missing test | Consequence |
|---|---|
| decision at `published_at − 1s` vs `published_at` | the product's central claim is untested |
| `since`/`until` inclusivity and day boundaries | F8 ships |
| any `10-K/A` in the fixture | the amendment story (`docs:92`) is untested and F7 ships |
| a form whose `reportDate > acceptanceDateTime` (DEF 14A) | **F1, the worst bug, has zero coverage** |
| `--forms all` / empty / typo | F5 ships |
| `HttpClient` 429 + `Retry-After`, redirect, `max_bytes`, `URLError` retry | the entire safety surface is untested; `test_http_client_rejects_missing_contact_and_bad_urls` covers only two string checks |
| re-ingest of the same filing | F2 ships |
| a row with no `primaryDocument` under `include_text=True` | F11 ships |

Two existing tests actively **lock in** the wrong behaviour:

- `tests/test_edgar.py:111-119` asserts the fallback equals
  `2025-05-02T23:59:59Z`, which is exactly the unsafe value from F3.
- `tests/test_edgar.py:193-222` asserts `limit` ordering only for three distinct
  timestamps, so F12 is invisible.

The `FakeClient` also returns `str(self.responses[url])` for text and a plain
`dict` for JSON, so it cannot fail on a missing key or a bad content type; it
will happily accept any URL the connector invents.

Suggested additions (one test each, all offline):

```python
def test_valid_from_is_never_after_published_at(): ...           # F1
def test_amendment_is_a_separate_record_with_amends_link(): ... # F7
def test_since_until_are_inclusive_and_until_covers_the_whole_day(): ...  # F8
def test_missing_acceptance_uses_an_upper_bound_not_midnight_utc(): ...  # F3
def test_include_text_survives_a_404_document(): ...            # F4
def test_reingest_with_text_creates_version_2(): ...            # F2
def test_redirect_to_non_allowlisted_host_never_connects(): ... # F6
def test_429_honours_numeric_retry_after(monkeypatch): ...      # F6
```

---

## 5. Suggested fix order

1. **F1** — one-line `min()`, blocks a whole class of silently wrong snapshots.
2. **F2** — re-version instead of conflict; unblocks the normal workflow.
3. **F3** — change the fallback bound and fix the test that pins it.
4. **F5** — validate and report form filters; cheap, prevents whole wrong datasets.
5. **F4** — per-filing isolation plus truncation on `max_bytes`.
6. **F6** — redirect handler and deny-by-default allowlist.
7. Everything else opportunistically.

---

## 6. Reproducing this audit

```powershell
cd chronofence
python audits\probe_edgar_offline.py     # 0 network requests, cached evidence
python audits\probe_edgar_redirect.py    # redirect handler behaviour
python audits\probe_edgar_live.py        # 2 SEC requests on a cold cache only
python -m pytest tests/test_edgar.py -q  # 10 passed
```

`audits/_cache/` holds the exact SEC bytes (submissions, archive, one 10-K, the
ticker file) so every number in this report can be re-derived offline.
