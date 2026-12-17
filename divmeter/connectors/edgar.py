"""SEC EDGAR connector.

What it does
------------
* Resolves tickers to CIKs through the SEC's public mapping.
* Reads the submissions JSON for a company, including optional archive files.
* Turns each filing into a :class:`SourceRecord` with:

  - ``event_time`` = the period of report (the fiscal period the filing covers),
  - ``published_at`` = the SEC acceptance timestamp parsed from the
    submissions JSON. SEC acceptance wall times are US Eastern; trailing ``Z``
    values in this JSON are treated as America/New_York wall time (a
    conservative late bias if the provider truly meant UTC). This is not yet
    validated against the SGML header/index ``Accepted`` time. If acceptance is
    missing, fallback is 05:00 UTC on the following day,
  - ``valid_from`` = the period of report, or the publication time if the form
    has no period.

Why acceptance time
-------------------
A 10-Q for the quarter ending 2025-03-31 is often filed in May. Joining it on
the report date is the classic look-ahead bug. The acceptance timestamp is the
knowledge boundary; the report date is the event date.

Limitations
-----------
* The primary document is fetched only when ``include_text=True``. Exhibits and
  XBRL fact files are not fetched in this version.
* The archive files are optional because each one is another request. Use
  ``include_archive=True`` for history older than the recent-filings window.
* EDGAR is a public system with a 10 requests/second ceiling. The client
  throttles to roughly 7 requests/second by default.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Iterable, Mapping, Sequence

from ..schema import SourceRecord
from ..timeutil import end_of_day, is_date_only, parse_datetime

_RECENT_KEYS = (
    "accessionNumber",
    "filingDate",
    "reportDate",
    "acceptanceDateTime",
    "form",
    "primaryDocument",
    "primaryDocDescription",
    "items",
    "isXBRL",
    "isInlineXBRL",
    "size",
    "fileNumber",
    "filmNumber",
    "act",
    "core_type",
)

_SKIP_TAGS = {"script", "style", "noscript", "head", "ix:header", "ix:hidden"}

_BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "li",
    "tr",
    "td",
    "th",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "section",
    "article",
    "header",
    "footer",
    "blockquote",
    "pre",
}


def normalize_cik(cik: str | int) -> str:
    """Return a zero-padded 10-digit CIK."""
    text = str(cik).strip()
    if text.upper().startswith("CIK"):
        text = text[3:]
    if not text.isdigit():
        raise ValueError(f"not a CIK: {cik!r}")
    return f"{int(text):010d}"


def _form_matches(form: str, requested: Sequence[str] | None) -> bool:
    if not requested:
        return True
    base = (form or "").upper().split("/")[0]
    return any(
        base == item.upper() or base.startswith(item.upper())
        for item in requested
        if item
    )


def _rows(container: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Turn a submissions container into row dictionaries.

    Handles both shapes:
    * the main submissions file: ``{"recent": {...arrays...}, "files": [...]}``
    * an archive file: ``{...arrays...}``
    """
    if not container:
        return []
    recent = container.get("recent") if isinstance(container, Mapping) else None
    if isinstance(recent, Mapping):
        container = recent
    accessions = container.get("accessionNumber")
    if not isinstance(accessions, list):
        return []
    rows: list[dict[str, Any]] = []
    for index in range(len(accessions)):
        row: dict[str, Any] = {}
        for key in _RECENT_KEYS:
            values = container.get(key)
            row[key] = (
                values[index]
                if isinstance(values, list) and index < len(values)
                else None
            )
        rows.append(row)
    return rows


def _parse_acceptance(value: str) -> datetime:
    """Parse an SEC acceptance timestamp conservatively.

    The submissions JSON commonly ends these values in ``Z`` even though SEC
    acceptance wall times are US Eastern. Treat Z/naive values as
    America/New_York and convert to UTC; explicit numeric offsets are honoured.
    If the zone database is unavailable, add a fixed +5h (EST) bound so the
    mapping can be late but not early.
    """
    text = value.strip()
    naive_text = text[:-1] if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(naive_text)
    except ValueError:
        return parse_datetime(value, "acceptanceDateTime")
    if parsed.tzinfo is not None:
        return parsed.astimezone(timezone.utc)
    try:
        from zoneinfo import ZoneInfo

        eastern = parsed.replace(tzinfo=ZoneInfo("America/New_York"))
        return eastern.astimezone(timezone.utc)
    except Exception:
        return (parsed + timedelta(hours=5)).replace(tzinfo=timezone.utc)


def _published_at(row: Mapping[str, Any]) -> tuple[datetime, str]:
    acceptance = (row.get("acceptanceDateTime") or "").strip()
    if acceptance:
        return _parse_acceptance(acceptance), "acceptance"
    filing = (row.get("filingDate") or "").strip()
    if not filing:
        raise ValueError(
            f"filing {row.get('accessionNumber')!r} has neither acceptance nor filing date"
        )
    # `filingDate` is an Eastern calendar date. 23:59:59 UTC is too early;
    # 05:00 UTC on the next day is conservative for both EST and EDT.
    conservative = parse_datetime(filing, "filingDate") + timedelta(
        days=1, hours=5
    )
    return conservative, "filing_date_conservative"


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        hidden = "display:none" in style or "visibility:hidden" in style
        if self._skip_stack or tag in _SKIP_TAGS or hidden:
            self._skip_stack.append(tag)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._skip_stack:
            if tag in self._skip_stack:
                while self._skip_stack:
                    closing = self._skip_stack.pop()
                    if closing == tag:
                        break
            return
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_stack:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Extract readable text from an SEC HTML/XML document."""
    if not html:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
        text = "".join(parser.parts)
    except Exception:
        text = re.sub(r"<[^>]+>", " ", html)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


@dataclass
class EdgarConnector:
    client: Any
    include_archive: bool = False
    last_errors: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _ticker_map: dict[str, str] | None = field(default=None, init=False, repr=False)

    def company_submissions(self, cik: str | int) -> dict[str, Any]:
        normalized = normalize_cik(cik)
        return self.client.get_json(
            f"https://data.sec.gov/submissions/CIK{normalized}.json"
        )

    def ticker_to_cik(self, ticker: str) -> str:
        if self._ticker_map is None:
            data = self.client.get_json(
                "https://www.sec.gov/files/company_tickers.json"
            )
            mapping: dict[str, str] = {}
            for value in data.values():
                try:
                    mapping[str(value["ticker"]).upper()] = normalize_cik(
                        value["cik_str"]
                    )
                except Exception:
                    continue
            self._ticker_map = mapping
        key = ticker.strip().upper()
        if key not in self._ticker_map:
            raise KeyError(f"ticker {ticker!r} not found in SEC company_tickers.json")
        return self._ticker_map[key]

    def fetch(
        self,
        cik: str | int,
        *,
        forms: Sequence[str] | str | None = ("10-K", "10-Q", "8-K"),
        since: datetime | str | None = None,
        until: datetime | str | None = None,
        limit: int | None = None,
        include_text: bool = False,
        max_chars: int = 200_000,
        include_archive: bool | None = None,
        ticker: str | None = None,
    ) -> list[SourceRecord]:
        """Fetch filings for one CIK, oldest first."""
        normalized = normalize_cik(cik)
        if isinstance(forms, str):
            forms = tuple(part.strip() for part in forms.split(",") if part.strip())
        if forms and any(str(item).strip().lower() in {"all", "*"} for item in forms):
            forms = ()
        self.last_errors = []
        since_dt = parse_datetime(since, "since") if since else None
        until_dt = parse_datetime(until, "until") if until else None
        if until_dt is not None and is_date_only(until):
            until_dt = end_of_day(until_dt)
        if max_chars < 1:
            raise ValueError("max_chars must be at least 1")
        if limit is not None and limit <= 0:
            return []

        submissions = self.company_submissions(normalized)
        entity_name = submissions.get("name") or ""
        filings = submissions.get("filings") or {}
        containers: list[Mapping[str, Any]] = [filings]

        use_archive = self.include_archive if include_archive is None else include_archive
        if use_archive:
            for item in filings.get("files") or []:
                if not isinstance(item, Mapping):
                    continue
                name = item.get("name")
                if not name:
                    continue
                try:
                    if since_dt is not None and item.get("filingTo"):
                        if parse_datetime(item["filingTo"], "filingTo") < since_dt:
                            continue
                    if until_dt is not None and item.get("filingFrom"):
                        if parse_datetime(item["filingFrom"], "filingFrom") > until_dt:
                            continue
                except Exception:
                    pass
                containers.append(
                    self.client.get_json(
                        f"https://data.sec.gov/submissions/{name}"
                    )
                )

        candidates: list[tuple[datetime, dict[str, Any], str]] = []
        for container in containers:
            for row in _rows(container):
                if not _form_matches(str(row.get("form") or ""), forms):
                    continue
                try:
                    published_at, source = _published_at(row)
                except Exception as exc:
                    self.last_errors.append(
                        {
                            "accession": row.get("accessionNumber"),
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    continue
                if since_dt is not None and published_at < since_dt:
                    continue
                if until_dt is not None and published_at > until_dt:
                    continue
                candidates.append((published_at, row, source))

        # Recent and archive files should not overlap, but de-duplicate anyway.
        seen: set[str] = set()
        unique: list[tuple[datetime, dict[str, Any], str]] = []
        for published_at, row, source in candidates:
            accession = str(row.get("accessionNumber") or "")
            if not accession or accession in seen:
                continue
            seen.add(accession)
            unique.append((published_at, row, source))
        unique.sort(key=lambda item: item[0])
        if limit is not None:
            # Deterministic window semantics: the first N filings after
            # `since`, oldest first. Use a later `since` for the latest N.
            unique = unique[:limit]

        records: list[SourceRecord] = []
        for published_at, row, published_source in unique:
            try:
                records.append(
                    self._to_record(
                        normalized,
                        entity_name,
                        row,
                        published_at,
                        published_source,
                        include_text=include_text,
                        max_chars=max_chars,
                        ticker=ticker,
                    )
                )
            except Exception as exc:
                self.last_errors.append(
                    {
                        "accession": row.get("accessionNumber"),
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
        return records

    def fetch_ticker(self, ticker: str, **kwargs: Any) -> list[SourceRecord]:
        kwargs.pop("ticker", None)
        return self.fetch(self.ticker_to_cik(ticker), ticker=ticker, **kwargs)

    def _to_record(
        self,
        cik: str,
        entity_name: str,
        row: Mapping[str, Any],
        published_at: datetime,
        published_source: str,
        *,
        include_text: bool,
        max_chars: int,
        ticker: str | None = None,
    ) -> SourceRecord:
        accession = str(row.get("accessionNumber") or "")
        if not accession:
            raise ValueError("filing row has no accessionNumber")
        form = str(row.get("form") or "").upper() or "UNKNOWN"
        report_date = str(row.get("reportDate") or "")
        if report_date:
            event_time = parse_datetime(report_date, "reportDate")
            # DEF 14A's reportDate can be the future annual-meeting date.
            # Applicability cannot start after the filing is public.
            valid_from = min(event_time, published_at)
        else:
            event_time = published_at
            valid_from = published_at

        primary_document = str(row.get("primaryDocument") or "")
        url = None
        if primary_document:
            url = (
                "https://www.sec.gov/Archives/edgar/data/"
                f"{int(cik)}/{accession.replace('-', '')}/{primary_document}"
            )

        text = str(row.get("primaryDocDescription") or "") or form
        text_error = None
        if include_text and url:
            try:
                raw = self.client.get_text(url)
                extracted = html_to_text(raw)
                if extracted:
                    text = extracted
            except Exception as exc:
                text_error = f"{type(exc).__name__}: {exc}"
        original_chars = len(text)
        truncated = original_chars > max_chars
        if truncated:
            text = text[:max_chars]
        text_missing = bool(include_text and not url)

        payload = {
            "cik": cik,
            "ticker": ticker.strip().upper() if ticker else None,
            "entity_name": entity_name,
            "accession": accession,
            "form": form,
            "report_date": report_date or None,
            "filing_date": row.get("filingDate") or None,
            "acceptance_datetime": row.get("acceptanceDateTime") or None,
            "published_at_source": published_source,
            "acceptance_time_basis": (
                "eastern_assumed" if published_source == "acceptance" else None
            ),
            "primary_document": primary_document or None,
            "items": row.get("items") or None,
            "is_xbrl": bool(row.get("isXBRL")),
            "is_inline_xbrl": bool(row.get("isInlineXBRL")),
            "text_truncated": truncated,
            "text_chars": original_chars,
            "text_stored_chars": len(text),
            "text_error": text_error,
            "text_missing": text_missing,
            "record_version": 2 if include_text else 1,
        }
        return SourceRecord(
            logical_id=f"sec-edgar:{cik}:{accession}",
            source="sec-edgar",
            kind=form,
            event_time=event_time,
            published_at=published_at,
            text=text,
            payload=payload,
            url=url,
            version=2 if include_text else 1,
            valid_from=valid_from,
        )
