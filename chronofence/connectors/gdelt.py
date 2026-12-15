"""GDELT DOC 2.0 news connector.

GDELT is a useful coverage proxy: it returns a timestamped article list for a
query, with a `seendate` in UTC. That timestamp is the knowledge time, so it
maps directly to `published_at`.

Two honest limits:

* the API returns at most 250 articles per request;
* the connector stores the headline, not the article body. Fetching the body is
  a separate, domain-specific problem (paywalls, robots, duplicates).
"""

from __future__ import annotations

import html
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from ..schema import SourceRecord
from ..timeutil import parse_datetime
from ..util import sha256_text

UTC = timezone.utc
MAX_RECORDS = 250


@dataclass
class GdeltConnector:
    client: Any
    base_url: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    last_truncated: bool = field(default=False, init=False, repr=False)

    def build_url(
        self,
        query: str,
        *,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        max_records: int = 250,
        language: str | None = None,
        source_country: str | None = None,
    ) -> str:
        query = query.strip()
        if not query:
            raise ValueError("query must be non-empty")
        if not 1 <= max_records <= MAX_RECORDS:
            raise ValueError(f"max_records must be between 1 and {MAX_RECORDS}")
        modifiers = [query]
        if language:
            modifiers.append(f"sourcelang:{language}")
        if source_country:
            modifiers.append(f"sourcecountry:{source_country}")
        params: dict[str, str] = {
            "query": " ".join(modifiers),
            "mode": "artlist",
            "maxrecords": str(max_records),
            "format": "json",
            "sort": "datedesc",
        }
        if start:
            params["startdatetime"] = _gdelt_time(start, end_of_day=False)
        if end:
            params["enddatetime"] = _gdelt_time(end, end_of_day=True)
        return f"{self.base_url}?{urllib.parse.urlencode(params)}"

    def fetch(
        self,
        query: str,
        *,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        max_records: int = 250,
        language: str | None = None,
        source_country: str | None = None,
    ) -> list[SourceRecord]:
        url = self.build_url(
            query,
            start=start,
            end=end,
            max_records=max_records,
            language=language,
            source_country=source_country,
        )
        data = self.client.get_json(url) or {}
        articles = data.get("articles") or []
        # GDELT caps at 250 records per request. Hitting the requested cap is
        # the only signal available that more matching articles may exist.
        self.last_truncated = len(articles) >= max_records
        records: list[SourceRecord] = []
        seen: set[str] = set()
        for article in articles:
            article_url = str(article.get("url") or "").strip()
            if not article_url or article_url in seen:
                continue
            seen.add(article_url)
            seen_date = str(article.get("seendate") or "").strip()
            if not seen_date:
                continue
            published_at = _parse_seendate(seen_date)
            title = html.unescape(str(article.get("title") or "")).strip()
            # ``query`` is intentionally not part of the record payload:
            # logical_id is the URL hash, and two queries returning the same
            # URL must resolve to the same immutable record, not a conflict.
            payload = {
                "url": article_url,
                "domain": article.get("domain"),
                "language": article.get("language"),
                "sourcecountry": article.get("sourcecountry"),
                "seendate": seen_date,
            }
            records.append(
                SourceRecord(
                    logical_id=f"gdelt:{sha256_text(article_url)[:16]}",
                    source="gdelt",
                    kind="news",
                    event_time=published_at,
                    published_at=published_at,
                    text=title,
                    payload={k: v for k, v in payload.items() if v is not None},
                    url=article_url,
                    valid_from=published_at,
                )
            )
        records.sort(key=lambda record: record.published_at)
        return records


def _gdelt_time(value: datetime | str, *, end_of_day: bool = False) -> str:
    parsed = parse_datetime(value, "gdelt_time")
    # A date-only end means "through the end of that day", not midnight.
    if end_of_day and isinstance(value, str) and len(value.strip()) == 10:
        parsed = parsed + timedelta(hours=23, minutes=59, seconds=59)
    return parsed.strftime("%Y%m%d%H%M%S")


def _parse_seendate(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        # GDELT occasionally emits a date without the trailing Z.
        return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
