"""Model adapters.

The core is provider-agnostic. An adapter only has to return a
:class:`ModelResponse`; caching, hashing, and auditing live in the runner.

``OpenAICompatibleModel`` uses only the standard library, so the base install
has no dependencies. It works with any endpoint that speaks the OpenAI chat
completions shape: OpenAI, DeepSeek, Qwen/DashScope, Moonshot, Zhipu, local
vLLM, and most gateways.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol

from .util import callable_fingerprint


class Model(Protocol):
    id: str

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> "ModelResponse": ...


@dataclass
class ModelResponse:
    text: str
    model: str
    usage: Mapping[str, Any] = field(default_factory=dict)
    raw: Mapping[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    cached: bool = False


class EchoModel:
    """Returns the prompt. Useful for testing the plumbing, never for research."""

    def __init__(self, id: str = "echo", cutoff: Any | None = None) -> None:
        self.id = id
        self.cutoff = cutoff

    def fingerprint(self) -> dict[str, Any]:
        return {
            "adapter": "echo",
            "id": self.id,
            "cutoff": None if self.cutoff is None else str(self.cutoff),
        }

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> ModelResponse:
        return ModelResponse(text=prompt, model=self.id)


class CallableModel:
    """Wrap a function as a model. The function receives the prompt text."""

    def __init__(
        self,
        fn: Callable[..., str | ModelResponse],
        id: str = "callable",
        *,
        version: str | None = None,
        cutoff: Any | None = None,
    ) -> None:
        self.fn = fn
        self.id = id
        self.version = version
        self.cutoff = cutoff

    def fingerprint(self) -> dict[str, Any]:
        return {
            "adapter": "callable",
            "id": self.id,
            "version": self.version,
            "callable": callable_fingerprint(self.fn),
        }

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> ModelResponse:
        try:
            out = self.fn(prompt, system=system, **params)
        except TypeError:
            out = self.fn(prompt)
        if isinstance(out, ModelResponse):
            return out
        return ModelResponse(text=str(out), model=self.id)


class _SameHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_http: bool = False) -> None:
        super().__init__()
        self.allow_http = allow_http

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urllib.parse.urlparse(req.full_url)
        new = urllib.parse.urlparse(newurl)
        allowed_scheme = "https" if not self.allow_http else "http"
        if new.scheme != "https" and new.scheme != allowed_scheme:
            raise urllib.error.HTTPError(
                newurl, code, "redirect scheme refused", headers, fp
            )
        if new.netloc != old.netloc:
            raise urllib.error.HTTPError(
                newurl, code, "cross-host redirect refused", headers, fp
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class OpenAICompatibleModel:
    """Minimal chat-completions client with retries and usage capture."""

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        api_key_env: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
        timeout: float = 60.0,
        retries: int = 3,
        json_mode: bool = False,
        extra_headers: Mapping[str, str] | None = None,
        id: str | None = None,
        version: str | None = None,
        cutoff: Any | None = None,
        allow_http: bool = False,
    ) -> None:
        if not base_url.startswith("https://") and not (
            allow_http and base_url.startswith("http://")
        ):
            raise ValueError("base_url must be https (set allow_http=True for local vLLM)")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.retries = retries
        self.json_mode = json_mode
        self.extra_headers = dict(extra_headers or {})
        for key, value in self.extra_headers.items():
            if any(char in f"{key}{value}" for char in "\r\n"):
                raise ValueError("extra_headers must not contain CR/LF")
        self.id = id or f"openai-compatible:{model}"
        self.version = version or model
        self.cutoff = cutoff
        self._opener = urllib.request.build_opener(
            _SameHostRedirectHandler(allow_http=allow_http)
        )

        key = api_key
        if key is None and api_key_env:
            key = os.environ.get(api_key_env)
            if not key:
                raise ValueError(
                    f"{api_key_env} is not set; refusing to fall back to "
                    "OPENAI_API_KEY for a different provider"
                )
        if key is None:
            key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ValueError(
                "No API key. Pass api_key=..., set api_key_env=..., or export "
                "OPENAI_API_KEY."
            )
        self.api_key = key

    def fingerprint(self) -> dict[str, Any]:
        return {
            "adapter": "openai-compatible",
            "id": self.id,
            "model": self.model,
            "version": self.version,
            "base_url": self.base_url,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "json_mode": self.json_mode,
        }

    def complete(
        self, prompt: str, *, system: str | None = None, **params: Any
    ) -> ModelResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": (
                [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
                if system
                else [{"role": "user", "content": prompt}]
            ),
            "temperature": params.pop("temperature", self.temperature),
            "max_tokens": params.pop("max_tokens", self.max_tokens),
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        payload.update(params)

        url = f"{self.base_url}/chat/completions"
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            **self.extra_headers,
        }
        started = time.perf_counter()
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                text = exc.read().decode("utf-8", "replace")
                last_error = RuntimeError(
                    f"model call failed: HTTP {exc.code} from {url}: {text[:500]}"
                )
                if exc.code in (408, 409, 429, 500, 502, 503, 504) and attempt < self.retries:
                    time.sleep(min(2**attempt, 10))
                    continue
                raise last_error from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = RuntimeError(f"model call failed: {exc}")
                if attempt < self.retries:
                    time.sleep(min(2**attempt, 10))
                    continue
                raise last_error from exc
        else:  # pragma: no cover - loop always breaks or raises
            raise last_error or RuntimeError("model call failed")

        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        return ModelResponse(
            text=text,
            model=data.get("model", self.model),
            usage=data.get("usage", {}) or {},
            raw={"id": data.get("id"), "model": data.get("model")},
            latency_ms=(time.perf_counter() - started) * 1000.0,
        )


def parse_json_object(text: str) -> dict[str, Any]:
    """Extract one JSON object from a model response, including fenced output."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty model response")
    candidate = text.strip()
    try:
        value = json.loads(candidate)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", candidate, re.DOTALL)
    if fence:
        try:
            value = json.loads(fence.group(1))
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
    start, end = candidate.find("{"), candidate.rfind("}")
    if start >= 0 and end > start:
        try:
            value = json.loads(candidate[start : end + 1])
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
    raise ValueError(f"no JSON object found in response: {candidate[:200]!r}")


def parse_score(text: str, *, key: str = "score") -> float:
    obj = parse_json_object(text)
    if key not in obj:
        raise ValueError(f"response JSON has no {key!r}: {obj}")
    return float(obj[key])
