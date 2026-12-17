"""FRED / ALFRED macro connector.

FRED exposes a series "as of" a real-time period. ALFRED is the same API with
vintages. The point-in-time question is therefore:

    what did this series look like on the vintage date that was current at the
    decision time?

The connector asks for one vintage (``realtime_start = realtime_end = as_of``),
maps each observation to a ``SourceRecord``, and sets ``published_at`` from the
returned ``realtime_start``. A live check on 2026-12-14 showed that FRED returns
the **query date** in every row's ``realtime_start``, not the row's actual first
publication date. The mapping is therefore date-level:

- an explicit ``as_of`` uses the vintage date as ``published_at`` (the series as
  it existed on that date);
- ``as_of=None`` (the latest query) adds the conservative one-day-five-hour lag,
  because a same-day release may not have happened yet.

The exact first-publication date of an old observation is earlier than the
vintage it appears in; this connector records the vintage, not the first release.

No API key is used in tests. Fixture clients pass ``require_key=False``; a live
connector raises a clear error at construction if ``FRED_API_KEY`` is unset.
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Mapping, Sequence

from ..schema import SourceRecord
from ..timeutil import iso, parse_datetime

DEFAULT_BASE_URL = "https://api.stlouisfed.org/fred"
MAX_OBSERVATIONS = 100_000
MAX_VINTAGE_DATES = 10_000
MAX_RELEASE_DATES = 1_000
MAX_SINGLE_RELEASE_DATES = 10_000


def _date_string(value: datetime | str, field_name: str) -> str:
    return parse_datetime(value, field_name).date().isoformat()


def _version_from_vintage(vintage: str) -> int:
    """A deterministic, increasing version number from a vintage date."""
    digits = "".join(ch for ch in vintage if ch.isdigit())
    if not digits:
        raise ValueError(f"vintage date has no digits: {vintage!r}")
    return int(digits)


@dataclass
class FredConnector:
    client: Any
    api_key: str | None = None
    base_url: str = DEFAULT_BASE_URL
    vintage_lag_days: int = 1
    vintage_lag_hours: int = 5
    require_key: bool = True
    last_errors: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.vintage_lag_days < 0:
            raise ValueError("vintage_lag_days must be non-negative")
        if not 0 <= self.vintage_lag_hours < 24:
            raise ValueError("vintage_lag_hours must be between 0 and 23")
        if self.api_key is None:
            import os

            self.api_key = os.environ.get("FRED_API_KEY")
        if self.require_key and not self.api_key:
            raise ValueError(
                "FRED_API_KEY is not set. Pass api_key=... or export FRED_API_KEY. "
                "Fixture clients may pass require_key=False."
            )

    def _get_json(self, url: str) -> Any:
        try:
            return self.client.get_json(url)
        except Exception as exc:
            message = str(exc)
            if self.api_key:
                message = message.replace(self.api_key, "***")
            raise RuntimeError(f"FRED request failed: {message}") from None

    def observations(
        self,
        series_id: str,
        *,
        as_of: datetime | str | None = None,
        observation_start: datetime | str | None = None,
        observation_end: datetime | str | None = None,
        limit: int = MAX_OBSERVATIONS,
        offset: int = 0,
        units: str | None = None,
        frequency: str | None = None,
        aggregation_method: str | None = None,
        output_type: int = 1,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= MAX_OBSERVATIONS:
            raise ValueError(f"limit must be between 1 and {MAX_OBSERVATIONS}")
        if offset < 0:
            raise ValueError("offset must be non-negative")
        if output_type not in {1, 2, 3, 4}:
            raise ValueError("output_type must be 1, 2, 3, or 4")
        params: dict[str, str] = {
            "series_id": series_id,
            "api_key": self.api_key or "",
            "file_type": "json",
            "limit": str(limit),
            "offset": str(offset),
            "sort_order": "asc",
            "output_type": str(output_type),
        }
        if as_of is not None:
            vintage = _date_string(as_of, "as_of")
            params["realtime_start"] = vintage
            params["realtime_end"] = vintage
        if observation_start is not None:
            params["observation_start"] = _date_string(
                observation_start, "observation_start"
            )
        if observation_end is not None:
            params["observation_end"] = _date_string(
                observation_end, "observation_end"
            )
        if units is not None:
            params["units"] = units
        if frequency is not None:
            params["frequency"] = frequency
        if aggregation_method is not None:
            params["aggregation_method"] = aggregation_method

        url = f"{self.base_url.rstrip('/')}/series/observations?{urllib.parse.urlencode(params)}"
        data = self._get_json(url)
        observations = data.get("observations") if isinstance(data, Mapping) else None
        if not isinstance(observations, list):
            raise ValueError(f"FRED response for {series_id} has no observations list")
        return observations

    def fetch(
        self,
        series_ids: str | Sequence[str],
        *,
        as_of: datetime | str | None = None,
        observation_start: datetime | str | None = None,
        observation_end: datetime | str | None = None,
        limit: int = MAX_OBSERVATIONS,
        offset: int = 0,
        units: str | None = None,
        frequency: str | None = None,
        aggregation_method: str | None = None,
        output_type: int = 1,
        vintage_lag_days: int | None = None,
        vintage_lag_hours: int | None = None,
    ) -> list[SourceRecord]:
        if isinstance(series_ids, str):
            series_ids = (series_ids,)
        explicit_as_of = as_of is not None
        lag = self.vintage_lag_days if vintage_lag_days is None else vintage_lag_days
        lag_hours = (
            self.vintage_lag_hours
            if vintage_lag_hours is None
            else vintage_lag_hours
        )
        if lag < 0:
            raise ValueError("vintage_lag_days must be non-negative")
        if not 0 <= lag_hours < 24:
            raise ValueError("vintage_lag_hours must be between 0 and 23")
        # A historical vintage is current on its own date; the lag is only for
        # the latest query, where a same-day release may not have happened yet.
        applied_lag_days = 0 if explicit_as_of else lag
        applied_lag_hours = 0 if explicit_as_of else lag_hours
        basis = "vintage_date" if explicit_as_of else "vintage_date_plus_lag"
        self.last_errors = []
        records: list[SourceRecord] = []
        for series_id in series_ids:
            try:
                rows = self.observations(
                    series_id,
                    as_of=as_of,
                    observation_start=observation_start,
                    observation_end=observation_end,
                    limit=limit,
                    offset=offset,
                    units=units,
                    frequency=frequency,
                    aggregation_method=aggregation_method,
                    output_type=output_type,
                )
            except Exception as exc:
                self.last_errors.append(
                    {"series_id": series_id, "error": f"{type(exc).__name__}: {exc}"}
                )
                continue
            for row in rows:
                try:
                    records.append(
                        self._to_record(
                            series_id,
                            row,
                            lag_days=applied_lag_days,
                            lag_hours=applied_lag_hours,
                            basis=basis,
                            units=units,
                            frequency=frequency,
                            aggregation_method=aggregation_method,
                        )
                    )
                except Exception as exc:
                    self.last_errors.append(
                        {
                            "series_id": series_id,
                            "date": row.get("date"),
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
        records.sort(key=lambda record: (record.published_at, record.logical_id))
        return records

    def _to_record(
        self,
        series_id: str,
        row: Mapping[str, Any],
        *,
        lag_days: int,
        lag_hours: int,
        basis: str,
        units: str | None,
        frequency: str | None,
        aggregation_method: str | None,
    ) -> SourceRecord:
        date = str(row.get("date") or "").strip()
        vintage = str(row.get("realtime_start") or "").strip()
        if not date:
            raise ValueError("observation has no date")
        if not vintage:
            raise ValueError("observation has no realtime_start")
        event_time = parse_datetime(date, "date")
        published_at = parse_datetime(vintage, "realtime_start") + timedelta(
            days=lag_days, hours=lag_hours
        )
        raw_value = row.get("value")
        value: float | None
        if raw_value in (None, "", "."):
            value = None
        else:
            value = float(raw_value)
        text = (
            f"{series_id} {date}: missing"
            if value is None
            else f"{series_id} {date}: {value}"
        )
        transform = ""
        if (units and units != "lin") or frequency or aggregation_method:
            transform = (
                f":{units or 'lin'}:{frequency or 'native'}:"
                f"{aggregation_method or 'default'}"
            )
        payload = {
            "series_id": series_id,
            "date": date,
            "value": value,
            "vintage_date": vintage,
            "realtime_start": row.get("realtime_start"),
            "realtime_end": row.get("realtime_end"),
            "units": units or "lin",
            "frequency": frequency,
            "aggregation_method": aggregation_method,
            "transform": transform or None,
            "published_at_basis": basis,
            "vintage_lag_days": lag_days,
            "vintage_lag_hours": lag_hours,
            "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
        }
        return SourceRecord(
            logical_id=f"fred:{series_id}:{date}{transform}",
            source="fred",
            kind="observation",
            event_time=event_time,
            published_at=published_at,
            text=text,
            payload={
                key: value
                for key, value in payload.items()
                if key == "value" or value is not None
            },
            url=f"https://fred.stlouisfed.org/series/{series_id}",
            version=_version_from_vintage(vintage),
            valid_from=event_time,
        )

    def vintages(
        self,
        series_id: str,
        *,
        realtime_start: datetime | str | None = None,
        realtime_end: datetime | str | None = None,
        limit: int = MAX_VINTAGE_DATES,
        offset: int = 0,
        sort_order: str = "asc",
    ) -> list[str]:
        if not 1 <= limit <= MAX_VINTAGE_DATES:
            raise ValueError(f"limit must be between 1 and {MAX_VINTAGE_DATES}")
        if offset < 0:
            raise ValueError("offset must be non-negative")
        if sort_order not in {"asc", "desc"}:
            raise ValueError("sort_order must be 'asc' or 'desc'")
        params: dict[str, str] = {
            "series_id": series_id,
            "api_key": self.api_key or "",
            "file_type": "json",
            "limit": str(limit),
            "offset": str(offset),
            "sort_order": sort_order,
        }
        if realtime_start is not None:
            params["realtime_start"] = _date_string(realtime_start, "realtime_start")
        if realtime_end is not None:
            params["realtime_end"] = _date_string(realtime_end, "realtime_end")
        url = f"{self.base_url.rstrip('/')}/series/vintagedates?{urllib.parse.urlencode(params)}"
        data = self._get_json(url)
        dates = data.get("vintage_dates") if isinstance(data, Mapping) else None
        if not isinstance(dates, list):
            raise ValueError(f"FRED response for {series_id} has no vintage_dates list")
        return [str(date) for date in dates]

    def release_dates(
        self,
        *,
        release_id: int | None = None,
        realtime_start: datetime | str | None = None,
        realtime_end: datetime | str | None = None,
        limit: int = MAX_RELEASE_DATES,
        offset: int = 0,
        order_by: str = "release_date",
        sort_order: str = "asc",
        include_release_dates_with_no_data: bool = False,
    ) -> list[dict[str, Any]]:
        """Release calendar, or one release's dates when ``release_id`` is set."""
        max_limit = (
            MAX_SINGLE_RELEASE_DATES if release_id is not None else MAX_RELEASE_DATES
        )
        if not 1 <= limit <= max_limit:
            raise ValueError(f"limit must be between 1 and {max_limit}")
        if offset < 0:
            raise ValueError("offset must be non-negative")
        if order_by not in {"release_date", "release_id", "release_name"}:
            raise ValueError("invalid order_by")
        if sort_order not in {"asc", "desc"}:
            raise ValueError("sort_order must be 'asc' or 'desc'")
        params: dict[str, str] = {
            "api_key": self.api_key or "",
            "file_type": "json",
            "limit": str(limit),
            "offset": str(offset),
            "sort_order": sort_order,
            "include_release_dates_with_no_data": (
                "true" if include_release_dates_with_no_data else "false"
            ),
        }
        if release_id is not None:
            params["release_id"] = str(release_id)
        else:
            # /release/dates does not accept order_by; /releases/dates does.
            params["order_by"] = order_by
        if realtime_start is not None:
            params["realtime_start"] = _date_string(realtime_start, "realtime_start")
        if realtime_end is not None:
            params["realtime_end"] = _date_string(realtime_end, "realtime_end")
        endpoint = "release/dates" if release_id is not None else "releases/dates"
        url = f"{self.base_url.rstrip('/')}/{endpoint}?{urllib.parse.urlencode(params)}"
        data = self._get_json(url)
        dates = data.get("release_dates") if isinstance(data, Mapping) else None
        if not isinstance(dates, list):
            raise ValueError("FRED response has no release_dates list")
        return [dict(item) for item in dates]
