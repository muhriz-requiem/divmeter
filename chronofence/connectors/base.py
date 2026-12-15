"""Small, dependency-free HTTP client for data connectors.

Two properties matter more than speed:

* a real ``User-Agent`` with a contact address, because SEC EDGAR requires one;
* an allowlist, because a connector should not become an SSRF primitive.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: frozenset[str]) -> None:
        super().__init__()
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_url(newurl, self.allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _decode_text(data: bytes, charset: str | None = None) -> str:
    """Decode bytes using the header charset, a meta charset, or UTF-8."""
    if not charset:
        match = re.search(
            rb"charset=[\"']?([A-Za-z0-9._-]+)", data[:4096], re.IGNORECASE
        )
        charset = match.group(1).decode("ascii", "replace") if match else "utf-8"
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _validate_url(url: str, allowed_hosts: frozenset[str]) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"only https URLs are allowed, got {url!r}")
    # An empty allowlist means "nothing", not "everything".
    if parsed.netloc not in allowed_hosts:
        raise ValueError(
            f"host {parsed.netloc!r} is not in the connector allowlist "
            f"{sorted(allowed_hosts)}"
        )
    if parsed.username or parsed.password:
        raise ValueError(f"URLs with userinfo are not allowed: {url!r}")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"invalid port in URL: {url!r}") from exc
    if port not in (None, 443):
        raise ValueError(f"only the default https port is allowed: {url!r}")


@dataclass
class HttpClient:
    user_agent: str
    min_interval: float = 0.15
    timeout: float = 30.0
    retries: int = 3
    max_bytes: int = 64_000_000
    allowed_hosts: frozenset[str] = frozenset({"data.sec.gov", "www.sec.gov"})
    require_contact: bool = True
    _last_request: float = field(default=0.0, init=False, repr=False)
    _opener: Any = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.user_agent:
            raise ValueError("user_agent must be non-empty")
        if "\r" in self.user_agent or "\n" in self.user_agent:
            raise ValueError("user_agent must not contain CR/LF")
        if self.require_contact and "@" not in self.user_agent:
            raise ValueError(
                "SEC requires a User-Agent with a contact email, for example "
                "'Chronofence/0.1 (research; you@example.com)'."
            )
        if self.min_interval < 0:
            raise ValueError("min_interval must be non-negative")
        if self.retries < 0:
            raise ValueError("retries must be non-negative")
        if self.max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.allowed_hosts = frozenset(self.allowed_hosts)
        self._opener = urllib.request.build_opener(
            _AllowlistRedirectHandler(self.allowed_hosts)
        )

    def get(self, url: str) -> bytes:
        return self.get_response(url)[0]

    def get_response(self, url: str) -> tuple[bytes, Any]:
        _validate_url(url, self.allowed_hosts)
        self._throttle()
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept-Encoding": "identity",
                "Accept": "application/json, text/html, application/xml;q=0.9, */*;q=0.8",
            },
        )
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    _validate_url(response.geturl(), self.allowed_hosts)
                    headers = response.headers
                    data = response.read(self.max_bytes + 1)
                    if len(data) > self.max_bytes:
                        raise ValueError(
                            f"response from {url} exceeds max_bytes={self.max_bytes}"
                        )
                    return data, headers
            except urllib.error.HTTPError as exc:
                detail = exc.read(500).decode("utf-8", "replace")
                last_error = RuntimeError(
                    f"HTTP {exc.code} from {url}: {detail[:300]}"
                )
                if exc.code in (408, 409, 429, 500, 502, 503, 504) and attempt < self.retries:
                    retry_after = exc.headers.get("Retry-After")
                    wait = (
                        float(retry_after)
                        if retry_after and retry_after.strip().isdigit()
                        else float(2**attempt)
                    )
                    time.sleep(min(wait, 30.0))
                    continue
                raise last_error from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = RuntimeError(f"request failed for {url}: {exc}")
                if attempt < self.retries:
                    time.sleep(min(2**attempt, 10.0))
                    continue
                raise last_error from exc
        raise last_error or RuntimeError(f"request failed for {url}")

    def get_json(self, url: str) -> Any:
        return json.loads(self.get(url).decode("utf-8"))

    def get_text(self, url: str, *, encoding: str | None = None) -> str:
        data, headers = self.get_response(url)
        charset = encoding or (
            headers.get_content_charset() if headers is not None else None
        )
        return _decode_text(data, charset)

    def _throttle(self) -> None:
        now = time.monotonic()
        wait = self.min_interval - (now - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
