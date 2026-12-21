"""Tests for api.validate_api_url and api.fetch_json."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from api import APIRequestError, APIResponseError, fetch_json, validate_api_url
from config import get_settings

TRUSTED = "https://data.example.com"


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    for name in ("ENVIRONMENT", "FINANCIAL_DATA_API_KEY", "FINANCIAL_DATA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FINANCIAL_DATA_API_KEY", "secret-key")
    monkeypatch.setenv("FINANCIAL_DATA_BASE_URL", TRUSTED)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    "url",
    [
        "http://data.example.com/x",       # not https
        "https://localhost/x",
        "https://localhost./x",            # trailing dot
        "https://foo.localhost/x",
        "https://127.0.0.1/x",
        "https://127.1/x",                 # legacy IPv4 short form
        "https://0x7f000001/x",            # legacy IPv4 hex form
        "https://10.0.0.5/x",
        "https://[::1]/x",
        "https://user:pw@data.example.com/x",
        "",
    ],
)
def test_validate_api_url_rejects_unsafe_urls(url):
    with pytest.raises(ValueError):
        validate_api_url(url)


def test_validate_api_url_enforces_allowlist():
    validate_api_url("https://data.example.com/x", frozenset({"data.example.com"}))
    with pytest.raises(ValueError, match="trusted"):
        validate_api_url("https://evil.example.net/x", frozenset({"data.example.com"}))


def test_key_is_sent_to_trusted_host():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with _client(handler) as client:
            return await fetch_json(f"{TRUSTED}/prices", client=client)

    assert asyncio.run(run()) == {"ok": True}
    assert seen["auth"] == "Bearer secret-key"


def test_untrusted_host_is_refused_before_any_request():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={})

    async def run():
        async with _client(handler) as client:
            await fetch_json("https://evil.example.net/steal", client=client)

    with pytest.raises(ValueError, match="trusted"):
        asyncio.run(run())
    assert calls == []


def test_key_not_sent_when_no_trusted_host_configured(monkeypatch):
    monkeypatch.delenv("FINANCIAL_DATA_BASE_URL")
    get_settings.cache_clear()
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={})

    async def run():
        async with _client(handler) as client:
            await fetch_json("https://any.example.org/x", client=client)

    asyncio.run(run())
    assert seen["auth"] is None


@pytest.mark.parametrize(
    "response, error",
    [
        (httpx.Response(500), APIRequestError),
        (httpx.Response(302, headers={"Location": "https://evil.example.net"}), APIRequestError),
        (httpx.Response(200, content=b"not json"), APIResponseError),
        (httpx.Response(200, content=json.dumps([1, 2]).encode()), APIResponseError),
    ],
)
def test_bad_responses_raise(response, error):
    async def run():
        async with _client(lambda request: response) as client:
            await fetch_json(f"{TRUSTED}/x", client=client)

    with pytest.raises(error):
        asyncio.run(run())


def test_oversized_response_is_rejected(monkeypatch):
    import api

    monkeypatch.setattr(api, "MAX_RESPONSE_BYTES", 10)

    async def run():
        async with _client(lambda r: httpx.Response(200, content=b'{"a": "0123456789"}')) as client:
            await fetch_json(f"{TRUSTED}/x", client=client)

    with pytest.raises(APIResponseError, match="size limit"):
        asyncio.run(run())


def test_production_requires_trusted_host(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "Production")  # value case-insensitive
    monkeypatch.delenv("FINANCIAL_DATA_BASE_URL")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="FINANCIAL_DATA_BASE_URL"):
        get_settings()
