"""Probe 2: rank_ic_by_date grouping, filtering, min_n, date parsing."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from _probe_util import check, close, note, rows_for, spearman_exact, summary_line, utc
from chronofence.errors import SchemaError
from chronofence.evaluate import rank_ic_by_date

D1, D2, D3 = "2025-01-31", "2025-02-28", "2025-03-31"


def panel(date_iso: str, n: int, *, rho: float = 1.0, base: int = 0) -> list[dict]:
    x = [float(i) for i in range(n)]
    y = list(x) if rho > 0 else list(reversed(x))
    return [
        {"as_of": date_iso, "forecast_value": a, "outcome": b, "entity": f"E{base + i}"}
        for i, (a, b) in enumerate(zip(x, y))
    ]


# --------------------------------------------------------------- min_n boundary
rows = panel(D1, 5)
check("min_n=5 includes exactly 5", len(rank_ic_by_date(rows)) == 1)
check("min_n=6 excludes 5", len(rank_ic_by_date(rows, min_n=6)) == 0)
check("min_n=1 still drops n=1 (nan IC)", len(rank_ic_by_date(panel(D1, 1), min_n=1)) == 0)

# --------------------------------------------------------------- value hygiene
mixed = panel(D1, 6) + panel(D2, 6)
mixed += [
    {"as_of": D1, "forecast_value": None, "outcome": 1.0},
    {"as_of": D1, "forecast_value": 1.0, "outcome": None},
    {"as_of": D1, "forecast_value": "n/a", "outcome": 1.0},
    {"as_of": D1, "forecast_value": 1.0, "outcome": {"x": 1}},
    {"as_of": D1, "forecast_value": math.nan, "outcome": 1.0},
    {"as_of": D1, "forecast_value": math.inf, "outcome": 1.0},
    {"as_of": D1, "forecast_value": 1.0, "outcome": -math.inf},
]
pts = rank_ic_by_date(mixed)
check("None/non-numeric/non-finite dropped by count", [p.n for p in pts] == [6, 6], f"n={[p.n for p in pts]}")
check("missing score/outcome rows never contribute", all(p.n == 6 for p in pts))

strings = [{"as_of": D1, "forecast_value": str(i), "outcome": str(i)} for i in range(6)]
pts = rank_ic_by_date(strings)
check("numeric strings coerced", len(pts) == 1 and pts[0].ic == 1.0, f"ic={pts}")

bools = [{"as_of": D1, "forecast_value": bool(i % 2), "outcome": float(i)} for i in range(6)]
pts = rank_ic_by_date(bools)
note("bool scores accepted silently", f"float(True)=1.0; n={pts[0].n if pts else 0}")

# ------------------------------------------------------- silent IC drops
const_score = panel(D1, 8) + panel(D2, 8)
for r in const_score:
    if r["as_of"] == D2:
        r["forecast_value"] = 7.0
pts = rank_ic_by_date(const_score)
note("constant-score date silently dropped", f"2 dates in, {len(pts)} out; no warning/count returned")

const_out = panel(D1, 8) + panel(D2, 8)
for r in const_out:
    if r["as_of"] == D2:
        r["outcome"] = 1.0
pts = rank_ic_by_date(const_out)
note("constant-outcome date silently dropped", f"2 dates in, {len(pts)} out")

# --------------------------------------------------------------- date parsing
epoch = int(utc(2025, 1, 31).timestamp())
fmt_cases = {
    "date-only str": D1,
    "Z str": "2025-01-31T00:00:00Z",
    "offset str": "2025-01-31T00:00:00+00:00",
    "datetime obj": utc(2025, 1, 31),
    "date obj": date(2025, 1, 31),
    "epoch int": epoch,
    "slash fmt": "01/31/2025",
    "compact fmt": "20250131",
}
for name, raw in fmt_cases.items():
    r = [{"as_of": raw, "forecast_value": float(i), "outcome": float(i)} for i in range(5)]
    got = rank_ic_by_date(r)
    check(f"date parse {name}", len(got) == 1 and got[0].date == D1,
          f"date={got[0].date if got else None}")

# Timezone offsets are collapsed to the UTC calendar date.
r = [{"as_of": "2025-01-31T23:30:00-05:00", "forecast_value": float(i), "outcome": float(i)} for i in range(5)]
got = rank_ic_by_date(r)
check("offset string collapses to UTC date (documented?)", got and got[0].date == "2025-02-01",
      f"2025-01-31T23:30-05:00 -> {got[0].date if got else None}")

mixed_fmt = []
for i in range(5):
    mixed_fmt.append({"as_of": D1, "forecast_value": float(i), "outcome": float(i)})
    mixed_fmt.append({"as_of": "2025-01-31T18:00:00Z", "forecast_value": float(i), "outcome": float(i)})
pts = rank_ic_by_date(mixed_fmt)
check("same instant, two string forms merge into one date", len(pts) == 1 and pts[0].n == 10,
      f"dates={[p.date for p in pts]} n={[p.n for p in pts]}")

# --------------------------------------------------------------- hard failures
def raises(fn, exc) -> bool:
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


check("missing as_of -> KeyError", raises(lambda: rank_ic_by_date([{"forecast_value": 1.0, "outcome": 1.0}]), KeyError))
check("naive datetime -> SchemaError", raises(
    lambda: rank_ic_by_date([{"as_of": datetime(2025, 1, 31), "forecast_value": 1.0, "outcome": 1.0}]),
    SchemaError))
check("garbage date -> SchemaError", raises(
    lambda: rank_ic_by_date([{"as_of": "not-a-date", "forecast_value": 1.0, "outcome": 1.0}]),
    SchemaError))
check("one bad date aborts the whole panel", raises(
    lambda: rank_ic_by_date(panel(D1, 5) + panel(D2, 5) + [{"as_of": "bad", "forecast_value": 1.0, "outcome": 1.0}]),
    SchemaError))

# --------------------------------------------------------------- ordering / n
rows = []
for d, n in ((D3, 7), (D1, 6), (D2, 5)):
    rows += panel(d, n)
pts = rank_ic_by_date(rows)
check("dates sorted ascending", [p.date for p in pts] == [D1, D2, D3])
check("n equals group size", [p.n for p in pts] == [6, 5, 7])
check("dates independent of row order", rank_ic_by_date(list(reversed(rows))) == pts)

# --------------------------------------------------------------- unequal n warning
note("equal-weighting of unequal dates",
     "mean IC weights a 5-name date like a 40-name date; documented only by omission")

print()
print("Reference: 6-name perfect IC =", spearman_exact(list(range(6)), list(range(6))))
summary_line([], [])
