from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest

from chronofence.models import OpenAICompatibleModel, _SameHostRedirectHandler


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, fn) -> None:
        self.fn = fn

    def open(self, request, timeout=None):
        return self.fn(request, timeout)


def test_openai_compatible_model_parses_response(monkeypatch) -> None:
    calls = []

    def fake_urlopen(request, timeout=None):
        calls.append(request)
        return FakeResponse(
            {
                "id": "abc",
                "model": "m-2026-01",
                "choices": [{"message": {"content": '{"score": 0.4}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3},
            }
        )

    model = OpenAICompatibleModel(
        "m", api_key="x", base_url="https://example.com/v1"
    )
    model._opener = FakeOpener(fake_urlopen)

    response = model.complete("hello", system="be careful")

    assert response.text == '{"score": 0.4}'
    assert response.model == "m-2026-01"
    assert response.usage["prompt_tokens"] == 10
    assert len(calls) == 1
    body = json.loads(calls[0].data.decode("utf-8"))
    assert body["messages"][0] == {"role": "system", "content": "be careful"}


def test_openai_compatible_model_retries_500(monkeypatch) -> None:
    attempts = {"n": 0}

    def fake_urlopen(request, timeout=None):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise urllib.error.HTTPError(
                request.full_url,
                500,
                "server error",
                {"Retry-After": "0"},
                io.BytesIO(b"temporary"),
            )
        return FakeResponse(
            {
                "model": "m",
                "choices": [{"message": {"content": "ok"}}],
                "usage": {},
            }
        )

    monkeypatch.setattr("chronofence.models.time.sleep", lambda _: None)
    model = OpenAICompatibleModel(
        "m", api_key="x", base_url="https://example.com/v1", retries=1
    )
    model._opener = FakeOpener(fake_urlopen)

    response = model.complete("hello")

    assert response.text == "ok"
    assert attempts["n"] == 2


def test_unset_provider_key_does_not_fall_back_to_openai(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with pytest.raises(ValueError):
        OpenAICompatibleModel(
            "m",
            base_url="https://api.deepseek.com/v1",
            api_key_env="DEEPSEEK_API_KEY",
        )


def test_http_base_url_requires_explicit_opt_in() -> None:
    with pytest.raises(ValueError):
        OpenAICompatibleModel(
            "m", base_url="http://localhost:8000/v1", api_key="x"
        )
    OpenAICompatibleModel(
        "m",
        base_url="http://localhost:8000/v1",
        api_key="x",
        allow_http=True,
    )


def test_cross_host_redirect_is_refused() -> None:
    handler = _SameHostRedirectHandler()
    request = urllib.request.Request("https://api.example.com/v1/chat")
    with pytest.raises(urllib.error.HTTPError):
        handler.redirect_request(
            request, None, 302, "Found", {}, "https://evil.example/x"
        )
