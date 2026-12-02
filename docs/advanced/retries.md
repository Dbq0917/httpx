# Retries

HTTPX can automatically retry requests that fail with a transient response
status code. Retrying is configured on the client through an `httpx.Retry`
instance and is **disabled by default** (`max_attempts=0`).

## Enabling retries

```python
retry = httpx.Retry(max_attempts=3)
with httpx.Client(retry=retry) as client:
    response = client.get("https://example.org")
```

The same configuration works for the asynchronous client:

```python
retry = httpx.Retry(max_attempts=3)
async with httpx.AsyncClient(retry=retry) as client:
    response = await client.get("https://example.org")
```

`max_attempts` is the number of times a request is resent *after* the initial
attempt. A value of `3` therefore allows up to four requests in total.

## Backoff and jitter

The delay before each retry grows exponentially. With the defaults, the wait
before retry *n* is `backoff_factor * 2 ** (n - 1)`, capped at `backoff_max`.

Set `jitter` to add random spread to the delay, which keeps a fleet of clients
from retrying in lock-step after a shared outage:

```python
retry = httpx.Retry(
    max_attempts=5,
    backoff_factor=0.2,
    backoff_max=10.0,
    jitter=0.5,
)
```

Both the retry budget and the computed delay are clamped to hard safety
limits, no matter how the instance is configured.

## Retryable responses

By default the status codes `429`, `502`, `503` and `504` trigger a retry.
Customize the set with `status_codes`:

```python
retry = httpx.Retry(max_attempts=3, status_codes={500, 503})
```

When a retryable response carries a `Retry-After` header, HTTPX waits for the
requested interval (delta-seconds or HTTP-date) before retrying, while still
respecting the backoff cap. Set `respect_retry_after=False` to ignore it.

## Which requests are retried

Retries only apply to the safe, read-only methods `GET`, `HEAD`, `OPTIONS`
and `TRACE`. Write requests such as `POST`, `PUT`, `PATCH` and `DELETE` are
never retried by default, because replaying them can create duplicate
orders or other side effects. You can opt specific methods in with
`retry_on_methods`:

```python
retry = httpx.Retry(max_attempts=3, retry_on_methods={"GET", "POST"})
```

A request is only retried when its body can be replayed. In-memory bodies
(bytes, form data, JSON, multipart content) are replayable, while streaming
bodies supplied as iterators, generators or file-like objects are consumed on
the first attempt and are therefore sent exactly once.

Before every retry HTTPX reads and closes the previous response body so the
underlying connection is released back to the pool. Each attempt uses the
request's original timeout configuration; the timeout is not a cumulative
budget across attempts.
