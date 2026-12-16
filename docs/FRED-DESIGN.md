# FRED / ALFRED connector design

Status: matches the shipped `chronofence/connectors/fred.py` and
`tests/test_fred.py` (15 FRED tests; the suite currently collects 172). The
live check on 2026-12-14 used a real key. `[U]` marks a claim still not
live-verified; it is supported by the official docs or a fixture only.

## Conflicts and gaps (status after hardening)

The first draft proposed a `05:00 UTC` lag, full-history ingestion,
`YYYYMMDDNN` versions, pagination, and key-free fixtures. The table records
what landed and what remains open.

| # | Issue | Status |
|---|---|---|
| 1 | Default lag was days-only | **Fixed for the latest query; removed for explicit `as_of`.** An explicit vintage is current on its own date; the latest query keeps `+1` day `+5` hours. |
| 2 | `version = YYYYMMDD` could collide on one vintage date | **Partially fixed.** Transformed series get a `logical_id` suffix; the same raw series/vintage is one API row. |
| 3 | `units`/`frequency` overrides shared a `logical_id` with raw levels | **Fixed.** Non-default transforms add `:{units}:{frequency}:{aggregation}`. |
| 4 | No pagination loop | **By design.** `--limit` is a cap; `offset` is exposed for the next page. The CLI does not auto-paginate. |
| 5 | Constructor required a key even with a fake client | **Fixed.** Fixture clients pass `require_key=False`; a live connector still raises at construction without `FRED_API_KEY`. |
| 6 | `release_dates()` had no `release_id`; sent unsupported `order_by` | **Fixed.** `release_id` switches to `/fred/release/dates`; `order_by` is sent only to `/fred/releases/dates`. Single-release limit is 10,000. |
| 7 | CLI returned 0 on partial errors | **Fixed.** Partial errors return 1; uncaught errors return 2. |
| 8 | `[U]` Row-level `realtime_start` assumed to be the actual vintage date | **Verified, and the old mapping was wrong.** Live `GDP` at `2019-01-31` returned 291 rows, every one with `realtime_start = 2019-01-31` (the query date). The old `+1 day +5h` made all 291 records published `2019-02-01`, so a snapshot at `2019-01-31` excluded them (0 usable). The connector now uses the vintage date for an explicit `as_of`; the same check gives 291 usable at `2019-01-31` and 0 at `2019-01-30`. |

---

## 1. Time mapping

| Field | Implementation | Caveat |
|---|---|---|
| `event_time` | Observation `date` at 00:00 UTC | FRED dates are period labels; monthly/quarterly use the first day. |
| `published_at` | Explicit `as_of`: `parse_datetime(realtime_start)` (the vintage date). Latest: `parse_datetime(realtime_start) + timedelta(days=vintage_lag_days, hours=vintage_lag_hours)` | Explicit is date-level and includes a same-day release; latest keeps the conservative lag. |
| `valid_from` | Same as `event_time` | |
| `valid_to` | `None` | Period ends are not inferred. |
| `logical_id` | `fred:{series_id}:{date}` plus a transform suffix when non-default | See §4. |
| `version` | `int(digits from vintage)` | `2019-01-30` → `20190130`. |
| `kind` / `source` | `observation` / `fred` | |
| `text` | `"{series_id} {date}: {value}"` or `"...: missing"` | No title, units, or retrieval time. |
| `url` | `https://fred.stlouisfed.org/series/{series_id}` | |

`fetch()` sorts records by `(published_at, logical_id)`; it does not
deduplicate.

## 2. Query shape

```text
GET https://api.stlouisfed.org/fred/series/observations
  ?series_id=GDP&api_key=...&file_type=json
  &realtime_start=2019-01-31&realtime_end=2019-01-31
  &limit=100000&offset=0&sort_order=asc&output_type=1
```

- `realtime_start` and `realtime_end` are **both set to `as_of`**. The
  real-time period is closed, closed, so this selects the vintage current on
  that date.
- If `as_of` is omitted, neither parameter is sent; FRED defaults both to
  **today**. The CLI labels this `latest`. The live check confirms the response's
  `realtime_start` is the query date, so the whole history is stamped with the
  query date; the latest query keeps the `+1 day +5h` lag as a conservative
  bound. Do not omit `--as-of` for historical research.
- `limit` 1–100000, `offset` ≥ 0, `output_type` 1–4. Optional:
  `observation_start`, `observation_end`, `units`, `frequency`,
  `aggregation_method`.
- The response must contain `observations`; otherwise `ValueError`. `count` is
  not read and there is no page loop.
- This is a **snapshot** query, not a revision-history query. Accumulate
  revisions by calling `fetch()` once per `as_of`; the store keeps the
  versions that coexist.

Docs: [series/observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html),
[real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html).

## 3. `published_at`

```python
if as_of is not None:                 # explicit vintage
    published_at = parse_datetime(row["realtime_start"])
else:                                 # latest
    published_at = parse_datetime(row["realtime_start"]) \
                 + timedelta(days=vintage_lag_days, hours=vintage_lag_hours)
```

- An explicit `as_of` uses the vintage date. Live `GDP` at `2019-01-31` returned
  `realtime_start = 2019-01-31` for all 291 rows, so `published_at =
  2019-01-31` and a snapshot at `2019-01-31` includes them.
- The latest query (`as_of=None`) keeps `vintage_lag_days=1`,
  `vintage_lag_hours=5` → **05:00 UTC the day after the query date**, because a
  same-day release may not have happened yet.
- Negative days and hours outside 0–23 are rejected in `__post_init__` and
  `fetch()`.
- `payload["published_at_basis"]` is `"vintage_date"` for an explicit `as_of`
  and `"vintage_date_plus_lag"` for the latest query; the lag fields are
  recorded in both cases.
- `realtime_end` is never used for `published_at`; `9999-12-31` means current.

**Bias.** An explicit `as_of` is **date-level**: a value released at 08:30 ET on
the vintage date is treated as known at 00:00 UTC that day, so an intraday
decision before the release is a false positive. The latest query has the
opposite bias: an 08:30 ET release is treated as known at 05:00 UTC the next
day, so an after-release, same-day decision is a false negative. Neither is a
timestamp. For intraday work, pass an explicit timestamp and apply a known
release-time rule, or use the latest query with a lag.

`[U]` Whether ALFRED's vintage date is the source release date or its own load
date is not documented as a timestamp; both are possible. The 2026-12-16 live
vintage pilot ([`research/fred-vintage/`](../research/fred-vintage/README.md))
found date-level agreement between vintage dates and release-calendar dates
for `GDPC1`, `UNRATE`, and `CPIAUCSL` in 2019–2023, but that does not resolve
the source-release-vs-load-date question.

## 4. `logical_id` and `version`

Raw series:

```text
logical_id = "fred:{series_id}:{date}"
version    = int(vintage with non-digits removed)   # YYYYMMDD
```

Transformed series (`units != "lin"`, or `frequency`/`aggregation_method` set):

```text
logical_id = "fred:{series_id}:{date}:{units or 'lin'}:{frequency or 'native'}:{aggregation_method or 'default'}"
```

Examples:

```text
fred:GDP:2018-10-01                              raw, units="lin"
fred:GDP:2018-10-01:pch:native:default           units="pch"
fred:GDP:2018-10-01:lin:m:default                frequency="m"
```

- Different observation dates are different logical facts, even with the same
  vintage.
- The same observation date with different vintages coexists and sorts
  chronologically by `version`.
- The same observation date with the **same** vintage collapses to one
  `(logical_id, version)`; a differing value raises `RecordConflict`.
- `units="lin"` with no frequency/aggregation keeps the short raw ID; any
  non-default transformation gets the three-part suffix. A transformed series
  is therefore isolated from the raw series; a query filtered to one
  `logical_id` does not include the other.
- A backfill that changes an old vintage reorders versions; re-ingest into a
  fresh store if the scheme changes.
- `event_time`/`valid_from` are UTC midnight of the observation date;
  `valid_to` is unset.

## 5. Payload, text, and source URL

`_to_record()` builds the payload then drops `None` values, except `value`
(kept even when `None`):

| Key | Notes |
|---|---|
| `series_id` | Caller's ID. |
| `date` | `YYYY-MM-DD`. |
| `value` | Float or `null`; always present. |
| `vintage_date` | Row's `realtime_start`. |
| `realtime_start` | Same as `vintage_date`. |
| `realtime_end` | `9999-12-31` for current; omitted if absent. |
| `units` | `units or "lin"`; always present. |
| `frequency` | Only when passed. |
| `aggregation_method` | Only when passed. |
| `transform` | `":units:frequency:aggregation"` when non-default; omitted for raw. |
| `published_at_basis` | `"vintage_date"` for explicit `as_of`; `"vintage_date_plus_lag"` for latest. |
| `vintage_lag_days` | The configured day component (applied only to latest). |
| `vintage_lag_hours` | The configured hour component (applied only to latest). |
| `source_url` | Same as `url`. |

```text
GDP 2018-10-01: 100.0
GDP 2019-01-01: missing
```

`url` is `https://fred.stlouisfed.org/series/{series_id}`. `source_url` repeats
it. No ALFRED deep link or API URL is stored. `_get_json()` catches client
errors, replaces the exact key with `***`, and raises
`RuntimeError("FRED request failed: ...")`;
`test_api_key_is_redacted_from_errors` covers it.

## 6. `vintages()` and `release_dates()`

```text
GET /fred/series/vintagedates?series_id=...&api_key=...&file_type=json
    &limit=10000&offset=0&sort_order=asc
```

- `vintages(series_id, realtime_start=None, realtime_end=None, limit=10000,
  offset=0, sort_order="asc")` returns `list[str]` from `vintage_dates`.
- Optional real-time params; omitted → API defaults `1776-07-04` to
  `9999-12-31`.
- `limit` 1–10000, `offset` ≥ 0, `sort_order` `asc`/`desc`. Missing key →
  `ValueError`.
- These are dates when the series was revised or newly released; release dates
  with no data change are excluded
  ([docs](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html)).

```text
GET /fred/releases/dates?api_key=...&file_type=json
    &limit=1000&offset=0&order_by=release_date&sort_order=asc
    &include_release_dates_with_no_data=false

GET /fred/release/dates?release_id=53&api_key=...&file_type=json
    &limit=1000&offset=0&sort_order=asc
    &include_release_dates_with_no_data=false
```

- `release_dates(release_id=None, realtime_start=None, realtime_end=None,
  limit=1000, offset=0, order_by="release_date", sort_order="asc",
  include_release_dates_with_no_data=False)`.
- `release_id=None` → `/fred/releases/dates` (all releases); `order_by` is
  sent. `release_id` set → `/fred/release/dates` (one release); `order_by` is
  **not** sent, because that endpoint's docs do not list it. The test
  `test_release_dates_can_target_one_release` asserts this.
- `limit` 1–1000 for all-releases, 1–10000 for one release. Missing key →
  `ValueError`.
- `order_by` in `release_date`, `release_id`, `release_name`; `sort_order`
  `asc`/`desc`.
- All-releases mode with omitted real-time params uses the documented default
  **first day of the current year**, not full history; one-release mode
  defaults to full history. `[U]` live defaults.
- All-releases rows include `release_id`, `release_name`, `date`; one-release
  rows typically include `release_id`, `date` (no name). The method returns
  the dicts as received.
- `release_dates()` is Python-only; the CLI has no `--release-id`.

## 7. Offline fixtures and tests

There are no JSON fixture files; tests use an inline `FakeClient` returning a
dict or a `url -> dict` callable, and record calls.

```json
{
  "realtime_start": "2019-01-30",
  "realtime_end": "2019-01-30",
  "observations": [
    {"realtime_start": "2019-01-30", "realtime_end": "2019-01-30",
     "date": "2018-10-01", "value": "100.0"},
    {"realtime_start": "2019-01-30", "realtime_end": "2019-01-30",
     "date": "2019-01-01", "value": "."}
  ]
}
```

Vintages: `{"vintage_dates": ["2019-01-30", "2019-02-28"]}`.
Release dates:
`{"release_dates": [{"release_id": 53, "date": "2019-01-30"}]}`.

| Test | Proves |
|---|---|
| `test_missing_key_is_rejected` | No key → `ValueError`. |
| `test_vintage_params_and_mapping` | `realtime_start == realtime_end == as_of`; `published_at == 2019-01-31T05:00Z`; mapping; query params. |
| `test_lag_zero_uses_vintage_date` | `days=0, hours=0` → vintage date at 00:00 UTC. |
| `test_missing_value_is_stored_as_missing` | `"."` → `None`; text has `missing`. |
| `test_transformed_series_has_distinct_logical_id` | `units="pch"` → `fred:GDP:2018-10-01:pch:...`; raw ID differs. |
| `test_release_dates_can_target_one_release` | `release_id=53` → `/release/dates?` + `release_id=53`. |
| `test_multiple_series_and_partial_failure` | One series fails; the other is stored; `last_errors`. |
| `test_limit_and_type_validation` | `limit=0`, `output_type=5` raise. |
| `test_api_key_is_redacted_from_errors` | Key absent; `***` present. |
| `test_vintages` | `vintage_dates` parsed. |
| `test_release_dates` | No-arg all-releases mode parsed; `release_id` survives. |

Offline tests pass `require_key=False`; they use no API key. `[U]`
Pagination, `count`, and real HTTP error bodies are not covered.

## 8. CLI

```text
chronofence fred --db research.sqlite3 --series GDP,CPIAUCSL \
  --as-of 2025-01-31 --observation-start 2024-01-01 \
  --observation-end 2025-12-31 --limit 100000 \
  --units lin --frequency m --aggregation-method avg \
  --lag-days 1 --lag-hours 5 \
  --api-key ... --user-agent "Chronofence/0.1"
```

| Flag | Default | Behavior |
|---|---|---|
| `--db` | `chronofence.sqlite3` | Store path. |
| `--series` | required, repeatable | Comma-split, whitespace stripped. |
| `--as-of` | `[]`, repeatable | Empty → one pass with `as_of=None` (latest/today); else one pass per date. |
| `--observation-start/end` | `None` | Passed through. |
| `--limit` | `100000` | Single-page cap; no offset loop. |
| `--units` | `None` | Passed through; non-default values get a distinct `logical_id`. |
| `--frequency` | `None` | Passed through; non-default values get a distinct `logical_id`. |
| `--aggregation-method` | `None` | Passed through; non-default values get a distinct `logical_id`. |
| `--lag-days` | `1` | `vintage_lag_days`; applied only to the latest query. |
| `--lag-hours` | `5` | `vintage_lag_hours`; applied only to the latest query. |
| `--api-key` | `None` | Falls back to `FRED_API_KEY`; no live call without one. |
| `--user-agent` | `Chronofence/0.1` | HTTP user agent. |

Builds `HttpClient` with host allowlist `{"api.stlouisfed.org"}`,
`require_contact=False`, `min_interval=0.6` (~100 requests/minute, under the
documented 120/minute limit). For each `as_of`/series: `fetch()`,
`store.add_sources()`, print `GDP @ 2025-01-31: 2 observations`. Errors from
each pass are accumulated; if any, the first is printed to stderr and the
command returns `1`. An exception returns `2`. Per-row conversion errors are
recorded but the remaining rows are still stored, so a series can be partial
even when the command returns `1`.

Caveats: omitting `--as-of` fetches FRED's current view and `[U]` stamps the
whole history `today + lag`; `--limit` can silently truncate; `--lag-days 0`
still adds five hours; a same-day second revision can raise `RecordConflict`
and stop the command. There is no `--release-id` (release-date lookup is
Python-only), `--fixture`, `--offline`, `--history`,
`--publication-basis`, `--drop-missing`, `--dry-run`, or `--json`.

## 9. What cannot be guaranteed without a release timestamp

- **Intraday availability.** The vintage date covers the whole day; a 09:00 ET
  decision may or may not have seen the 08:30 or 16:00 release.
- **ALFRED load time.** Data are added "typically within one business day";
  there is no per-vintage load timestamp. `[U]` whether `realtime_start` is the
  source release date or the ALFRED load date.
- **Release date truth.** FRED warns release dates do not necessarily
  represent FRED/ALFRED availability, and schedules change.
- **Per-series revision events.** A release date does not prove a series
  changed; vintage dates exclude no-change releases.
- **True first release.** ALFRED's first archived value may be a backfill, not
  the original first release.
- **Same-day revisions.** `YYYYMMDD` collapses them.
- **Completeness.** `count` is ignored and `--limit` can truncate.
- **Non-US timezones.** The 05:00 bound is proven for US Eastern only; other
  sources may need a larger lag. Both the Python API and the CLI expose
  day/hour lag controls.
- **Comparable levels.** Re-basing and seasonal-adjustment changes make levels
  across vintages non-comparable; `units` stores the query string, not a
  vintage-specific metadata snapshot.
- **Authentic vintage.** ALFRED verifies with the source when possible; not all
  history has original-source provenance.

The connector builds a conservative, date-level lower bound on knowledge time.
`payload["published_at_basis"]`, `payload["vintage_lag_days"]`, and
`payload["vintage_lag_hours"]` are the audit trail; report them with any
backtest result.

## References

- FRED API: <https://fred.stlouisfed.org/docs/api/fred/>
- Keys: <https://fred.stlouisfed.org/docs/api/api_key.html>
- Errors/rate limits: <https://fred.stlouisfed.org/docs/api/fred/errors.html>
- Real-time periods: <https://fred.stlouisfed.org/docs/api/fred/realtime_period.html>
- FRED vs ALFRED: <https://fred.stlouisfed.org/docs/api/fred/fred_vs_alfred.html>
- `series`: <https://fred.stlouisfed.org/docs/api/fred/series.html>
- `series/observations`: <https://fred.stlouisfed.org/docs/api/fred/series_observations.html>
- `series/vintagedates`: <https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html>
- `series/release`: <https://fred.stlouisfed.org/docs/api/fred/series_release.html>
- `release/dates` (one release): <https://fred.stlouisfed.org/docs/api/fred/release_dates.html>
- `releases/dates` (all releases): <https://fred.stlouisfed.org/docs/api/fred/releases_dates.html>
- `release/series`: <https://fred.stlouisfed.org/docs/api/fred/release_series.html>
- `series/search`: <https://fred.stlouisfed.org/docs/api/fred/series_search.html>
- `series/updates`: <https://fred.stlouisfed.org/docs/api/fred/series_updates.html>
- ALFRED help: <https://alfred.stlouisfed.org/help>
- ALFRED download formats: <https://alfred.stlouisfed.org/help/downloaddata>

Repo: `chronofence/connectors/fred.py`, `tests/test_fred.py`,
`docs/CONNECTORS.md`, `docs/ARCHITECTURE.md`.

## Five decisions for the implementer

1. **Snapshot-only or full history?** Keep the single-day
   `realtime_start = realtime_end = as_of` query, or add a full-history mode
   (`1776-07-04` to `9999-12-31`) with pagination. Shipped code is
   snapshot-only; versions accumulate by running one `--as-of` per date.
2. **Keep `YYYYMMDD` or add a same-day sequence?** `YYYYMMDD` is simple and
   chronological but collapses two revisions on one date. A `YYYYMMDDNN`
   suffix fixes it at the cost of a fresh store/migration.
3. **Keep the 05:00 default or change it?** `vintage_lag_days=1` plus
   `vintage_lag_hours=5` ships and is a strict US Eastern bound. Both the Python
   API and the CLI expose the day/hour lag; the remaining decision is the default
   for non-US release timezones.
4. **Keep the transform suffix or change the view model?** The code now
   namespaces `units`/`frequency`/`aggregation_method` in `logical_id`, and the
   CLI exposes all three. Decide whether the short raw ID and the three-part
   suffix are the API you want.
5. **Key-free fixtures and release-date scope?** Fixtures now use
   `require_key=False`; a live connector still requires a key. The one-release
   `release_dates` limit is 10,000. Remaining decision: whether the CLI needs a
   `--fixture` mode at all, given that the fixtures are Python-only.
