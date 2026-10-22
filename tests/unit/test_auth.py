"""Unit tests for backend.auth.verify_api_key, called directly as a plain
async function rather than through the full app — faster and pinpoints
failures to the dependency itself rather than routing.
"""
from __future__ import annotations

import logging

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.auth import verify_api_key


def _fake_request() -> Request:
    """A minimal, real starlette.Request (not a duck-typed stub) built
    from a bare ASGI scope — verify_api_key only reads .method,
    .url.path, and .client.host (for log lines), but using the real
    class keeps this test honest about the actual interface."""
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/salary/predict",
        "headers": [],
        "client": ("testclient", 12345),
        "query_string": b"",
    }
    return Request(scope)


class TestFailOpenWhenUnset:
    async def test_no_api_key_configured_allows_request_without_header(self) -> None:
        # API_KEY unset (default state) -> auth disabled entirely.
        await verify_api_key(_fake_request(), x_api_key=None)  # must not raise

    async def test_no_api_key_configured_allows_request_with_any_header(self) -> None:
        await verify_api_key(_fake_request(), x_api_key="anything-at-all")  # must not raise


class TestFailClosedWhenConfigured:
    async def test_missing_header_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        with pytest.raises(HTTPException) as exc_info:
            await verify_api_key(_fake_request(), x_api_key=None)
        assert exc_info.value.status_code == 401

    async def test_wrong_key_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        with pytest.raises(HTTPException) as exc_info:
            await verify_api_key(_fake_request(), x_api_key="wrong-key")
        assert exc_info.value.status_code == 401

    async def test_missing_and_wrong_key_produce_identical_message(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No oracle: a caller cannot distinguish 'you forgot the header'
        from 'your key is wrong' by reading the response."""
        monkeypatch.setenv("API_KEY", "correct-key")
        with pytest.raises(HTTPException) as missing:
            await verify_api_key(_fake_request(), x_api_key=None)
        with pytest.raises(HTTPException) as wrong:
            await verify_api_key(_fake_request(), x_api_key="wrong-key")
        assert missing.value.detail == wrong.value.detail

    async def test_correct_key_allows_request(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        await verify_api_key(_fake_request(), x_api_key="correct-key")  # must not raise


class TestKeyNeverLogged:
    async def test_failed_auth_does_not_log_the_submitted_key(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        monkeypatch.setenv("API_KEY", "super-secret-value")
        caplog.set_level(logging.WARNING, logger="backend.auth")
        with pytest.raises(HTTPException):
            await verify_api_key(_fake_request(), x_api_key="attempted-guess-value")
        log_text = caplog.text
        assert "super-secret-value" not in log_text
        assert "attempted-guess-value" not in log_text
