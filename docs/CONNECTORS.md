# Connectors

A connector has one hard job: **set `published_at` to the moment the world could know the fact**, not the moment the fact happened. Everything else is parsing.

## The connector contract

Every connector returns `list[SourceRecord]` with:

| Field | Requirement |
|---|---|
| `logical_id` | Stable across reruns; one per independent fact or filing |
| `source` | The connector name, e.g. `sec-edgar` |
| `kind` | Document type, e.g. `10-Q`, `8-K`, `news` |
| `event_time` | When the fact applies (fiscal period end, event date) |
| `published_at` | When it became public (acceptance, release, wire timestamp) |
| `valid_from` | The period the fact describes; usually `event_time` |
| `text` | The content, or a short description plus a URL |
| `payload` | Everything needed to audit the mapping |

The test for a connector is not "does it parse?" It is "does a decision at time *t* see exactly the records it should?"

## SEC EDGAR

### Identity

SEC requires a `User-Agent` with a contact address. The CLI reads `CHRONOFENCE_USER_AGENT` or `SEC_USER_AGENT`:

```powershell
$env:CHRONOFENCE_USER_AGENT = "Chronofence/0.1 (research; you@example.com)"
```

The HTTP client also enforces the SEC host allowlist and a ~7 requests/second throttle.

### What it reads

- `https://data.sec.gov/submissions/CIK##########.json` — the recent filing index.
- `https://data.sec.gov/submissions/CIK##########-submissions-###.json` — archive files, when `--archive` is used.
- `https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{primaryDocument}` — the primary document, when `--include-text` is used.
- `https://www.sec.gov/files/company_tickers.json` — ticker-to-CIK mapping.

### The time mapping

| Chronofence field | EDGAR source | Why |
|---|---|---|
| `event_time` | `reportDate` | The fiscal period or event the filing covers |
| `published_at` | `acceptanceDateTime` | Parsed as America/New_York wall time when it ends in `Z` or has no offset, then converted to UTC (`acceptance_time_basis = eastern_assumed`); explicit offsets are honoured. Not yet validated against the SGML header/index `Accepted` time. |
| fallback `published_at` | `filingDate` + 1 day at 05:00 UTC | Conservative upper bound when acceptance is missing; label `filing_date_conservative` |
| `valid_from` | `reportDate` | The period the filing describes |
| `logical_id` | `sec-edgar:{cik}:{accession}` | Accessions are unique |
| `kind` | `form` | e.g. `10-Q`, `10-K`, `8-K`, `10-K/A` |

`payload["published_at_source"]` records whether the time came from `acceptance` or `filing_date_conservative`; `payload["acceptance_time_basis"]` is `eastern_assumed` for acceptance parses. EDGAR records also carry a `ticker` tag when fetched through `fetch_ticker`, alongside zero-padded `cik`; scope matching normalises both (for example `AAPL`, `0000320193`, or `320193`). Do not hide those distinctions.

### Usage

```powershell
# Two years of 10-Ks and 10-Qs for Apple, with full primary-document text
chronofence edgar --db research.sqlite3 --ticker AAPL `
  --forms 10-K,10-Q --since 2024-01-01 --include-text

# Every form for a CIK, including archive files
chronofence edgar --db research.sqlite3 --cik 0000320193 --forms all --archive
```

Python:

```python
from chronofence import Store
from chronofence.connectors import EdgarConnector, HttpClient

client = HttpClient("Chronofence/0.1 (research; you@example.com)")
connector = EdgarConnector(client)
records = connector.fetch_ticker(
    "AAPL",
    forms=("10-K", "10-Q"),
    since="2024-01-01",
    include_text=True,
)
store = Store("research.sqlite3")
store.add_sources(records)
```

### Re-ingest and text versions

Metadata-only records are version 1; `--include-text` records are version 2 of the same accession. They coexist, and a snapshot selects version 2. Changing text extraction parameters (for example `--max-chars`) changes the content of version 2, so re-ingest into a fresh store or bump the connector version; the store will otherwise report a `RecordConflict`.

### `--limit` semantics

`--limit N` returns the **first N filings after `--since`**, oldest first. It is a deterministic cap on a window, not "the latest N." For the latest N, move `--since` forward.

The CLI exits 1 when any filing is skipped or its text could not be fetched (partial success), and exits 2 on an uncaught error. Check stderr for the first error.

### What this connector does not fetch

- **Exhibits.** An 8-K's press release is often in an exhibit (99.1), not the primary document. The primary document is fetched; exhibits are a later connector.
- **XBRL fact tables.** The filing text is fetched; structured `companyfacts` are not.
- **Ownership forms.** Form 3/4/5 are available but not the default; pass `--forms all` if you want them.
- **Amendments as revisions.** A `10-K/A` is a separate accession and therefore a separate `logical_id`. That is deliberate: it became public at a different time. If you want amendment chains, model them as a new `logical_id` with a shared `payload["amends"]`.

## GDELT

### What it reads

The GDELT DOC 2.0 `artlist` endpoint:

```text
https://api.gdeltproject.org/api/v2/doc/doc?query=...&mode=artlist&format=json
```

No API key. The connector stores the headline, URL, domain, language, and source country. It does **not** fetch the article body; that is a separate problem with paywalls, robots rules, and duplicates.

### The time mapping

| Chronofence field | GDELT source | Why |
|---|---|---|
| `event_time` | `seendate` | The article's seen time in UTC |
| `published_at` | `seendate` | The knowledge boundary |
| `valid_from` | `seendate` | The article applies from when it was seen |
| `logical_id` | `gdelt:{sha256(url)[:16]}` | Stable and URL-deduplicated |

### Query syntax

The connector passes your query through and appends `sourcelang:` and `sourcecountry:` modifiers when requested. GDELT's own syntax matters:

- quote exact phrases: `"Apple Inc"`
- restrict a domain: `domain:reuters.com`
- restrict a theme: `theme:ECON_STOCKMARKET`
- combine: `"Apple Inc" domain:reuters.com`

GDELT relevance is noisy. A query for a company name will return unrelated articles that happen to contain the words. Use quotes and domain filters, and validate the entity mapping before using the count as a coverage proxy.

### Limits

- 250 articles per request, enforced by the connector.
- No pagination in this version. Narrow the window or the query. A response that fills the requested page sets `connector.last_truncated`; the CLI warns on stderr and exits 1 because older items in the range may be missing.
- Duplicate URLs are collapsed within a response; the CLI skips URLs already stored across repeated `--query` values and reports how many were skipped. `query` is not stored in the record payload so one URL maps to one immutable record.
- Date-only `--end` is treated as the end of that day, not midnight.
- GDELT records carry no entity tag; tag them (or mark `payload["shared"]=True`) before a single-entity run, or pass `allow_untagged=True` explicitly.

### Usage

```powershell
chronofence gdelt --db research.sqlite3 `
  --query '"Apple Inc" domain:reuters.com' `
  --start 2025-01-01 --end 2025-03-31 --max 250
```

## FRED / ALFRED

### What it reads

The FRED API with ALFRED vintages:

```text
https://api.stlouisfed.org/fred/series/observations?series_id=GDP&api_key=...&file_type=json
```

An API key is required. Set `FRED_API_KEY`; do not commit it.

### The time mapping

| Chronofence field | FRED source | Why |
|---|---|---|
| `event_time` | observation `date` | The period the value describes |
| `published_at` | Explicit `as_of`: observation `realtime_start` (the vintage date). Latest: `realtime_start` + `vintage_lag_days`/`hours` | The vintage date is when the snapshot was current |
| `valid_from` | observation `date` | The period applies from its observation date |
| `logical_id` | `fred:{series_id}:{date}` plus `:{units}:{frequency}:{aggregation}` when transformed | One logical fact per series-period; raw and transformed values do not collide |
| `version` | `YYYYMMDD` from the vintage date | Revisions coexist and sort deterministically |

`published_at` is date-level, and the mapping depends on the query. For an explicit `--as-of`, FRED returns the query date in every row's `realtime_start` (verified live on `GDP` at `2019-01-31`), so the connector uses that vintage date. A snapshot at `2019-01-31` then includes the vintage; the old `+1 day +5h` rule made all 291 records published `2019-02-01` and excluded them from their own snapshot. For the latest query (`--as-of` omitted), the connector keeps the conservative `+1 day +5h` lag because a same-day release may not have happened yet.

The explicit-vintage mode is date-level: it includes a same-day release even if the decision timestamp is before the release. It is not a timestamp. For intraday work, pass a timestamp and apply a known release-time rule, or use the latest query with a lag.

### Vintage query

For a decision at `as_of`, the connector sends:

```text
realtime_start=as_of
realtime_end=as_of
```

That selects the vintage current on that date. To enumerate the vintages themselves, use `vintages(series_id)`:

```text
/series/vintagedates?series_id=GDP
```

### Usage

```powershell
$env:FRED_API_KEY = "..."
chronofence fred --db research.sqlite3 --series GDP,CPIAUCSL `
  --as-of 2025-01-31 --observation-start 2024-01-01
```

Python:

```python
from chronofence.connectors import FredConnector, HttpClient

connector = FredConnector(
    HttpClient("Chronofence/0.1", allowed_hosts=frozenset({"api.stlouisfed.org"}), require_contact=False),
    api_key="...",
)
records = connector.fetch("GDP", as_of="2025-01-31", observation_start="2024-01-01")
```

### Limitations

- Date-only releases. The one-day lag is a bias, not a measurement; record it.
- FRED's release dates are published by data sources and do not guarantee the data were on FRED at that minute.
- The connector stores observations, not the full release calendar. Use `release_dates()` for the calendar, or `release_dates(release_id=...)` for one release.
- Missing values (`.`) are stored with `value: null` and `text: "... missing"`; they are not silently dropped.
- No API key is used in tests; all tests use fixtures.
- Changing a lag changes `published_at` but not the vintage-based `version`. Re-ingest into a fresh store or bump the connector version; the store correctly refuses a same-version record with different content.
- `--limit` is a hard cap, not auto-pagination. Use `offset` for the next page; the CLI does not loop.
- Partial series/row errors make the CLI exit 1; an uncaught error exits 2.
- FRED records carry no entity tag; tag them (or mark `payload["shared"]=True`) before a single-entity run, or pass `allow_untagged=True` explicitly.

## Adding a connector

1. Write the time mapping first. If you cannot identify `published_at`, do not ship the connector.
2. Inject the HTTP client so tests never touch the network.
3. Test the boundary: a decision one second before publication must not see the record.
4. Record the source timestamp and any fallback in `payload`.
5. Add a fixture with a revision or an amendment. The temporal model is the product.

## Planned

| Connector | Time field | Notes |
|---|---|---|
| Polymarket / Kalshi | market creation and price snapshot time | Outcome resolution time is separate |
| Prices | exchange close timestamp | Close-to-open windows must be explicit |
| Central banks | statement release time | PDF/HTML extraction |
