from __future__ import annotations

import typing

import pytest

import httpx


def test_retry_is_disabled_by_default() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        response = client.get("https://example.org/")

    assert response.status_code == 503
    assert attempts == 1


def test_retry_is_configurable_via_property() -> None:
    with httpx.Client() as client:
        assert client.retry.max_attempts == 0

        client.retry = httpx.Retry(max_attempts=4)
        assert client.retry.max_attempts == 4


def test_retry_eventually_succeeds() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0, jitter=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.get("https://example.org/")

    assert response.status_code == 200
    assert attempts == 3
    assert response.json() == {"ok": True}


def test_retry_returns_last_response_when_budget_exhausted() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    retry = httpx.Retry(max_attempts=2, backoff_factor=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.get("https://example.org/")

    assert response.status_code == 503
    # One initial attempt plus two retries.
    assert attempts == 3


def test_retry_only_retries_configured_status_codes() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(500)

    # 500 is not part of the default retryable status codes.
    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.get("https://example.org/")

    assert response.status_code == 500
    assert attempts == 1


def test_retry_does_not_apply_to_write_requests() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.post("https://example.org/", content=b"order")

    assert response.status_code == 503
    assert attempts == 1


def test_retry_drains_and_closes_previous_response() -> None:
    closed: list[bool] = []

    class TrackedStream(httpx.SyncByteStream):
        def __iter__(self) -> typing.Iterator[bytes]:
            yield b"transient error body"

        def close(self) -> None:
            closed.append(True)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, stream=TrackedStream())
        return httpx.Response(200)

    retry = httpx.Retry(max_attempts=2, backoff_factor=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.get("https://example.org/")

    assert response.status_code == 200
    assert attempts == 2
    assert closed == [True]


def test_retry_does_not_replay_streaming_request_body() -> None:
    class NonReplayableStream(httpx.SyncByteStream):
        def __iter__(self) -> typing.Iterator[bytes]:
            yield b"chunked-upload"

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    request = httpx.Request(
        "GET",
        "https://example.org/",
        stream=NonReplayableStream(),
        headers={"Content-Length": "14"},
    )
    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.send(request)

    assert response.status_code == 503
    assert attempts == 1


def test_retry_uses_same_timeout_for_every_attempt() -> None:
    timeouts: list[dict[str, float | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(dict(request.extensions["timeout"]))
        if len(timeouts) < 2:
            return httpx.Response(503)
        return httpx.Response(200)

    retry = httpx.Retry(max_attempts=2, backoff_factor=0.0)
    with httpx.Client(
        transport=httpx.MockTransport(handler),
        timeout=httpx.Timeout(7.0),
        retry=retry,
    ) as client:
        client.get("https://example.org/")

    assert len(timeouts) == 2
    assert timeouts[0] == timeouts[1]
    assert timeouts[0] == {
        "connect": 7.0,
        "read": 7.0,
        "write": 7.0,
        "pool": 7.0,
    }


def test_retry_respects_retry_after_header(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(httpx._client.time, "sleep", sleeps.append)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, headers={"Retry-After": "3"})
        return httpx.Response(200)

    retry = httpx.Retry(max_attempts=2, backoff_factor=0.1, jitter=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        response = client.get("https://example.org/")

    assert response.status_code == 200
    assert sleeps == [3.0]


def test_retry_sleeps_with_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(httpx._client.time, "sleep", sleeps.append)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    retry = httpx.Retry(max_attempts=3, backoff_factor=0.1, jitter=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler), retry=retry) as client:
        client.get("https://example.org/")

    assert sleeps == [pytest.approx(0.1), pytest.approx(0.2), pytest.approx(0.4)]


@pytest.mark.anyio
async def test_async_retry_eventually_succeeds() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503)
        return httpx.Response(200)

    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), retry=retry
    ) as client:
        response = await client.get("https://example.org/")

    assert response.status_code == 200
    assert attempts == 3


@pytest.mark.anyio
async def test_async_retry_does_not_apply_to_write_requests() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), retry=retry
    ) as client:
        response = await client.post("https://example.org/", content=b"order")

    assert response.status_code == 503
    assert attempts == 1


@pytest.mark.anyio
async def test_async_retry_closes_previous_response() -> None:
    closed: list[bool] = []

    class TrackedStream(httpx.AsyncByteStream):
        async def __aiter__(self) -> typing.AsyncIterator[bytes]:
            yield b"transient error body"

        async def aclose(self) -> None:
            closed.append(True)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, stream=TrackedStream())
        return httpx.Response(200)

    retry = httpx.Retry(max_attempts=2, backoff_factor=0.0)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), retry=retry
    ) as client:
        response = await client.get("https://example.org/")

    assert response.status_code == 200
    assert closed == [True]


@pytest.mark.anyio
async def test_async_retry_does_not_replay_streaming_request_body() -> None:
    class NonReplayableStream(httpx.AsyncByteStream):
        async def __aiter__(self) -> typing.AsyncIterator[bytes]:
            yield b"chunked-upload"

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    request = httpx.Request(
        "GET",
        "https://example.org/",
        stream=NonReplayableStream(),
        headers={"Content-Length": "14"},
    )
    retry = httpx.Retry(max_attempts=3, backoff_factor=0.0)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), retry=retry
    ) as client:
        response = await client.send(request)

    assert response.status_code == 503
    assert attempts == 1


@pytest.mark.anyio
async def test_async_retry_respects_retry_after_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(httpx._client.anyio, "sleep", fake_sleep)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, headers={"Retry-After": "3"})
        return httpx.Response(200)

    retry = httpx.Retry(max_attempts=2, backoff_factor=0.1, jitter=0.0)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), retry=retry
    ) as client:
        response = await client.get("https://example.org/")

    assert response.status_code == 200
    assert sleeps == [3.0]
