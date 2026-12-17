# FRED / ALFRED vintage-discipline pilot

**Pilot result, 2026-12-16.** Live public-data audit whose results were
generated with the working-name predecessor Chronofence 0.1.2; the code now
ships as Divmeter 0.2.0 with no behavior change. It uses the shipped
`FredConnector`. Three U.S. macro series, realtime window
`2019-01-01` through `2023-12-31`, observation window `2018-01-01` through
`2023-12-31`, pinned latest vintage on or before `2026-12-16`. It is not a
leak-rate estimate, not an LLM study, and not a peer-reviewed finding.
Protocol: [`protocol.md`](protocol.md); raw rows: [`results/study.json`](results/study.json).

## Headline

- **Calendar agreement:** every ALFRED vintage date in the window is a FRED
  release-calendar date for the same series: `GDPC1` 59/59, `UNRATE` 60/60,
  `CPIAUCSL` 65/65. Release calendars also contain dates with no vintage date
  (7 for `GDPC1`, 1 for `UNRATE`, 0 for `CPIAUCSL`).
- **Strict boundary works:** for each series, the new observation is absent
  from the strict snapshot at the end of the day before release and present at
  release-day 00:00 UTC, with 0 audit errors and 0 warnings.
- **Revisions are real and uneven:** 19/19 `GDPC1` observations, 25/59
  `UNRATE` observations (by 0.1 pp), and 59/59 `CPIAUCSL` observations differ
  between their first window vintage and the latest vintage.
- **Mis-stamped latest join is invisible to the audit:** re-stamping latest
  values by observation period date makes the strict snapshot show an
  unreleased period on **every** decision date (59/59, 60/60, 65/65), with
  **0 audit errors and 0 warnings** at every date.

`audit_context` checks metadata consistency; it cannot detect a pipeline that
asserts the period label as `published_at`.

## Calendar match

| Series | Release id | Window vintages | Release-calendar dates | Matched | Release dates with no vintage |
|---|---:|---:|---:|---:|---|
| `GDPC1` | 53 | 59 | 66 | 59 | 7 |
| `UNRATE` | 50 | 60 | 61 | 60 | 1 |
| `CPIAUCSL` | 10 | 65 | 65 | 65 | 0 |

This is date-level agreement only. It does not prove that a vintage date is
the source release timestamp or an intraday availability time; whether ALFRED's
vintage date is the source release date or its load date remains unverified
from the API alone.

## Release-boundary probe

First window vintage per series. Snapshot at `release_day - 1 second` vs
`release_day 00:00 UTC`; both passes come from `FredConnector.fetch(as_of=...)`
with `published_at_basis = "vintage_date"`.

| Series | Release day | Latest observation before | Latest observation on release day | Visible records | Audit errors/warnings |
|---|---|---|---|---|---:|---|
| `GDPC1` | 2019-02-28 | 2018-07-01 | 2018-10-01 | 3 → 4 | 0 / 0 |
| `UNRATE` | 2019-01-04 | 2018-11-01 | 2018-12-01 | 11 → 12 | 0 / 0 |
| `CPIAUCSL` | 2019-01-11 | 2018-11-01 | 2018-12-01 | 11 → 12 | 0 / 0 |

## Revision materiality

Each observation's "first" value is its first non-missing vintage **observed
inside the window**; observations already present in the first window vintage
are excluded because their first release predates the window. The latest value
is from the pinned latest vintage (`GDPC1` 2026-11-25, `UNRATE` 2026-12-04,
`CPIAUCSL` 2026-12-10). Percentiles are linear-interpolated.

| Series | Observations | Revised | Median abs revision | 90th pct abs revision | Max abs revision | Median abs % | 90th pct abs % | Max abs % | Period-change sign flips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GDPC1` | 19 | 19 (100%) | 2019.05 | 2212.04 | 2294.61 | 10.63% | 11.18% | 11.66% | 1/19 (5.3%) |
| `UNRATE` | 59 | 25 (42.4%) | 0.0 pp | 0.1 pp | 0.1 pp | 0.0% | 2.72% | 2.94% | 0/59 (0.0%) |
| `CPIAUCSL` | 59 | 59 (100%) | 0.198 index pts | 0.422 | 0.720 | 0.067% | 0.149% | 0.242% | 2/59 (3.4%) |

**Read the `GDPC1` percent revisions with care.** Level differences mix data
revisions with benchmark/base-year and methodology changes across vintages;
the 8–11% level gaps are not a pure measurement-error estimate. The unitless
period-over-period changes are more comparable; still 1 of 19 `GDPC1` growth
rates flips sign (2022Q2: −0.234% first vintage vs +0.139% latest), and 2 of 59
monthly `CPIAUCSL` changes flip sign. `UNRATE` revisions are small in levels
(≤0.1 pp) and no monthly change flips sign in this window.

## Latest-join snapshot probe

Two stores: (a) the true vintage store built from every window vintage via the
connector, and (b) a deliberately mis-stamped "latest join" that takes pinned
latest-vintage values and sets `published_at = event_time` (the period start).
At each window vintage date `d`, compare strict snapshots at `d`.

| Series | Decision dates | Latest join shows unreleased period | PIT-latest value differs from latest revised | Median abs difference for PIT-latest | 90th pct | Max | Audit errors | Audit warnings |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `GDPC1` | 59 | 59 (100%) | 59 (100%) | 10.50% | 11.16% | 11.66% | 0 | 0 |
| `UNRATE` | 60 | 60 (100%) | 25 (41.7%) | 0.0% | 2.71% | 2.94% | 0 | 0 |
| `CPIAUCSL` | 65 | 65 (100%) | 65 (100%) | 0.067% | 0.168% | 0.257% | 0 | 0 |

Examples (the latest-join store shows the *next* period's period-start label,
while the true vintage store stops at the latest released period):

| Series | Decision date | PIT latest observation | Latest join latest observation | Extra visible records |
|---|---|---|---|---:|
| `GDPC1` | 2019-02-28 | 2018-10-01 (18784.632) | 2019-01-01 (20304.874) | 1 |
| `GDPC1` | 2020-04-29 | 2020-01-01 (18987.877) | 2020-04-01 (20709.212) | 1 |
| `UNRATE` | 2020-04-03 | 2020-03-01 (4.4) | 2020-04-01 (4.4) | 1 |
| `CPIAUCSL` | 2019-01-11 | 2018-12-01 (252.733) | 2019-01-01 (252.767) | 1 |

The audit reports **0 errors and 0 warnings** for every latest-join snapshot:
records with `published_at = event_time` are earlier than or equal to the
decision date, so `future_publication` cannot fire. This is the macro analog of
the asserted-timestamp gap in
[`../leakage-inflation/`](../leakage-inflation/README.md). The connector itself
does not produce this join; it is a synthetic pipeline transformation used to
test what the fence can and cannot see.

## What this does and does not show

**Shows:** the shipped `FredConnector`'s explicit-vintage path behaves as
documented live on three series: date-level vintage/release agreement, a clean
strict boundary at release day, withholding of future publication and future
validity errors. It also shows that revisions are large enough to matter and
that a pipeline that stamps latest values with the period date passes the
metadata audit with zero errors while exposing unreleased periods and revised
values on every decision date.

**Does not show:** a leak rate for real macro pipelines, intraday availability,
proof that ALFRED vintage dates are source release timestamps, or that any
published paper uses a latest-vintage join. It does not cover asset prices,
forecasts, LLM behavior, or survivorship. `GDPC1` level revisions include
benchmark/base-year effects and should not be interpreted as pure data error.

## Files

- [`protocol.md`](protocol.md) — questions, data, design, metrics, falsifiers, limits.
- [`run_study.py`](run_study.py) — live reproducible runner (requires
  `FRED_API_KEY` in the environment; the key is never written to results).
- [`results/study.json`](results/study.json) — full machine-readable results.
- [`results/calendar_match.csv`](results/calendar_match.csv),
  [`results/mapping_probe.csv`](results/mapping_probe.csv),
  [`results/revisions.csv`](results/revisions.csv),
  [`results/revision_summary.csv`](results/revision_summary.csv),
  [`results/snapshot_probe.csv`](results/snapshot_probe.csv),
  [`results/snapshot_summary.csv`](results/snapshot_summary.csv) — flat tables.
