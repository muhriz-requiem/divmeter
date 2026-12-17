# FRED / ALFRED vintage-discipline pilot — protocol

**Status:** pilot protocol, 2026-12-16. Live public-data audit whose results
were generated with the working-name predecessor Chronofence 0.1.2; the code
now ships as Divmeter 0.2.0 with no behavior change. It uses the shipped
`FredConnector`. Not preregistered, not peer reviewed, and not a leak-rate
estimate. No API key is stored in this repository.

## Questions

1. Do ALFRED vintage dates match the FRED release-calendar dates for the same
   series and window at date level?
2. Does a strict Divmeter snapshot exclude a newly released observation on
   the day before its release date and include it on the release date, with
   zero leakage errors?
3. How large are revisions between the first vintage observed in the window and
   the latest vintage?
4. If a pipeline joins latest-vintage values by observation period date (the
   "latest join") instead of using the vintage snapshot, what does a strict
   snapshot expose, and does the leakage audit flag it?

## Data

Live FRED/ALFRED API through `divmeter.connectors.fred.FredConnector` with a
free `FRED_API_KEY` supplied through the process environment. The key is not
written to disk or printed; connector errors redact it.

| Series | Description | Frequency | Release id | Release name |
|---|---|---|---|---:|---|
| `GDPC1` | Real Gross Domestic Product | quarterly | 53 | Gross Domestic Product |
| `UNRATE` | Unemployment Rate | monthly | 50 | Employment Situation |
| `CPIAUCSL` | CPI for All Urban Consumers: All Items | monthly | 10 | Consumer Price Index |

- **Realtime window:** `2019-01-01` through `2023-12-31`.
- **Observation window:** `2018-01-01` through `2023-12-31`.
- **Latest vintage:** the last vintage on or before the pinned real-time date
  `2026-12-16` (a real revision date, not today's unversioned query).
- Each window vintage is fetched once with `realtime_start = realtime_end =
  vintage`. The latest vintage is fetched once for the latest values and the
  latest-join store.

## Design

### 1. Calendar match

For each series, compare the sorted set of ALFRED `vintagedates` in the window
with the sorted set of FRED release dates for that series's release id in the
same window. Report matched dates and both set differences.

This is a date-level comparison. Matching dates do not prove that the vintage
date is the source release timestamp or that the data was available intraday;
they only test calendar agreement.

### 2. Mapping boundary

For each series, take the first vintage in the window as the release day `R`.
Fetch `as_of = R - 1 day` and `as_of = R`, add both passes to one in-memory
`Store`, and compare strict snapshots at `R - 1 second` (end of the prior day)
and at `R 00:00 UTC`.

The expectation is that the new observation is absent from the first snapshot
and present in the second, both snapshots pass `audit_context` with zero
errors, and every record carries `published_at_basis = "vintage_date"` and
`published_at = R` for the release-day pass.

### 3. Revisions

For each observation date whose **first appearance** is inside the fetched
window (observations already present in the first window vintage are excluded
because their first release is earlier than the window):

- `first_value`: value in the first vintage in which the observation is
  non-missing.
- `latest_value`: value in the pinned latest vintage.
- `revision = latest_value - first_value`, plus absolute and percentage
  revision.
- Period-over-period change from the same vintage: percent change for `GDPC1`
  and `CPIAUCSL`; percentage-point difference for `UNRATE`. `sign_flip` is true
  when first-vintage change and latest change have opposite nonzero signs.

### 4. Snapshot probe: true vintage store vs mis-stamped latest join

Build two in-memory stores for each series over the observation window:

- **Vintage store:** all records returned by `fetch(as_of=v)` for every window
  vintage `v`. Published at the vintage date by the connector.
- **Latest-join store:** pinned latest-vintage values re-stamped with
  `published_at = event_time` (the observation period-start date), simulating a
  naive "join the latest revised series on the period date" pipeline. This is a
  research transformation of connector output, not connector behavior; payload
  provenance marks `published_at_basis = "event_time_asserted_research_leak"`.

At every window vintage date `d`, compare strict snapshots at `d`:

- latest observation and value visible in the vintage store;
- latest observation and value visible in the latest-join store;
- whether the latest-join store shows a later (unreleased) observation period;
- whether the latest-join value for the vintage store's latest observation
  differs from the vintage-store value, and by how much;
- how many extra records the latest-join store exposes;
- `audit_context` error and warning counts and codes for the latest-join
  snapshot.

## Metrics and reporting

Counts, shares, medians, and linear-interpolated 90th percentiles are reported
per series in `results/revision_summary.csv` and `results/snapshot_summary.csv`.
Flat row tables are in `results/revisions.csv` and
`results/snapshot_probe.csv`; the full machine-readable payload is
`results/study.json`.

## Falsifiers

- **Calendar match:** if a vintage date is not a release-calendar date for its
  series, the set difference is reported. If the vintage dates are systematically
  shifted relative to release dates, the date-level mapping would be contradicted.
- **Mapping boundary:** finding the new observation in the day-before snapshot,
  or finding an audit error, would contradict the connector's documented
  strict-boundary behavior.
- **Revisions:** if no observations were revised, the revision-materiality
  premise would not hold for these series in this window.
- **Latest join:** if the mis-stamped latest-join snapshot produced
  `future_publication` errors, Divmeter's strict snapshot would be catching
  the asserted period date rather than excluding it. Finding zero errors while
  the latest join shows unreleased periods or revised values is the expected
  gap: `verify`/audit check metadata consistency, not timestamp truth.

## Limits

- Date-level only. A vintage date covers the whole UTC day; the connector does
  not claim intraday availability, and this pilot does not test intraday
  timing or source release clock times.
- Calendar agreement does not prove whether ALFRED's vintage date is the source
  release date or an ALFRED load date; it only shows date-level agreement with
  the release calendar for these series and this window.
- "First vintage observed in the window" is the first archived vintage in this
  window, not necessarily the true original first release; observations already
  present in the first window vintage are excluded.
- Revisions are series-specific and change with the chosen window; this is a
  descriptive pilot, not a model of revision distributions.
- The latest join is one deliberately simple mis-stamping (period-start date).
  It is not a leak-rate measurement for real macro pipelines.
- Only three U.S. series and one real-time window are studied. No asset prices,
  forecasts, or LLM behavior are involved.
- ONE live pull on 2026-12-16; the pinned latest vintage date makes the
  comparison point explicit, but FRED/ALFRED revision history can itself be
  restated.

## Reproduce

From the repository root, with a free FRED API key in the environment:

```powershell
$env:FRED_API_KEY = "your-free-fred-key"
python research/fred-vintage/run_study.py
```

The script makes live requests (roughly one per window vintage per series plus
a few metadata calls; throttled at 0.7 s) and writes the `results/` files. It
never writes the key to those files.
