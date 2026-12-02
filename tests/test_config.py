import datetime
import ssl
import typing
from pathlib import Path

import certifi
import pytest

import httpx


def test_load_ssl_config():
    context = httpx.create_ssl_context()
    assert context.verify_mode == ssl.VerifyMode.CERT_REQUIRED
    assert context.check_hostname is True


def test_load_ssl_config_verify_non_existing_file():
    with pytest.raises(IOError):
        context = httpx.create_ssl_context()
        context.load_verify_locations(cafile="/path/to/nowhere")


def test_load_ssl_with_keylog(monkeypatch: typing.Any) -> None:
    monkeypatch.setenv("SSLKEYLOGFILE", "test")
    context = httpx.create_ssl_context()
    assert context.keylog_filename == "test"


def test_load_ssl_config_verify_existing_file():
    context = httpx.create_ssl_context()
    context.load_verify_locations(capath=certifi.where())
    assert context.verify_mode == ssl.VerifyMode.CERT_REQUIRED
    assert context.check_hostname is True


def test_load_ssl_config_verify_directory():
    context = httpx.create_ssl_context()
    context.load_verify_locations(capath=Path(certifi.where()).parent)
    assert context.verify_mode == ssl.VerifyMode.CERT_REQUIRED
    assert context.check_hostname is True


def test_load_ssl_config_cert_and_key(cert_pem_file, cert_private_key_file):
    context = httpx.create_ssl_context()
    context.load_cert_chain(cert_pem_file, cert_private_key_file)
    assert context.verify_mode == ssl.VerifyMode.CERT_REQUIRED
    assert context.check_hostname is True


@pytest.mark.parametrize("password", [b"password", "password"])
def test_load_ssl_config_cert_and_encrypted_key(
    cert_pem_file, cert_encrypted_private_key_file, password
):
    context = httpx.create_ssl_context()
    context.load_cert_chain(cert_pem_file, cert_encrypted_private_key_file, password)
    assert context.verify_mode == ssl.VerifyMode.CERT_REQUIRED
    assert context.check_hostname is True


def test_load_ssl_config_cert_and_key_invalid_password(
    cert_pem_file, cert_encrypted_private_key_file
):
    with pytest.raises(ssl.SSLError):
        context = httpx.create_ssl_context()
        context.load_cert_chain(
            cert_pem_file, cert_encrypted_private_key_file, "password1"
        )


def test_load_ssl_config_cert_without_key_raises(cert_pem_file):
    with pytest.raises(ssl.SSLError):
        context = httpx.create_ssl_context()
        context.load_cert_chain(cert_pem_file)


def test_load_ssl_config_no_verify():
    context = httpx.create_ssl_context(verify=False)
    assert context.verify_mode == ssl.VerifyMode.CERT_NONE
    assert context.check_hostname is False


def test_SSLContext_with_get_request(server, cert_pem_file):
    context = httpx.create_ssl_context()
    context.load_verify_locations(cert_pem_file)
    response = httpx.get(server.url, verify=context)
    assert response.status_code == 200


def test_limits_repr():
    limits = httpx.Limits(max_connections=100)
    expected = (
        "Limits(max_connections=100, max_keepalive_connections=None,"
        " keepalive_expiry=5.0)"
    )
    assert repr(limits) == expected


def test_limits_eq():
    limits = httpx.Limits(max_connections=100)
    assert limits == httpx.Limits(max_connections=100)


def test_timeout_eq():
    timeout = httpx.Timeout(timeout=5.0)
    assert timeout == httpx.Timeout(timeout=5.0)


def test_timeout_all_parameters_set():
    timeout = httpx.Timeout(connect=5.0, read=5.0, write=5.0, pool=5.0)
    assert timeout == httpx.Timeout(timeout=5.0)


def test_timeout_from_nothing():
    timeout = httpx.Timeout(None)
    assert timeout.connect is None
    assert timeout.read is None
    assert timeout.write is None
    assert timeout.pool is None


def test_timeout_from_none():
    timeout = httpx.Timeout(timeout=None)
    assert timeout == httpx.Timeout(None)


def test_timeout_from_one_none_value():
    timeout = httpx.Timeout(None, read=None)
    assert timeout == httpx.Timeout(None)


def test_timeout_from_one_value():
    timeout = httpx.Timeout(None, read=5.0)
    assert timeout == httpx.Timeout(timeout=(None, 5.0, None, None))


def test_timeout_from_one_value_and_default():
    timeout = httpx.Timeout(5.0, pool=60.0)
    assert timeout == httpx.Timeout(timeout=(5.0, 5.0, 5.0, 60.0))


def test_timeout_missing_default():
    with pytest.raises(ValueError):
        httpx.Timeout(pool=60.0)


def test_timeout_from_tuple():
    timeout = httpx.Timeout(timeout=(5.0, 5.0, 5.0, 5.0))
    assert timeout == httpx.Timeout(timeout=5.0)


def test_timeout_from_config_instance():
    timeout = httpx.Timeout(timeout=5.0)
    assert httpx.Timeout(timeout) == httpx.Timeout(timeout=5.0)


def test_timeout_repr():
    timeout = httpx.Timeout(timeout=5.0)
    assert repr(timeout) == "Timeout(timeout=5.0)"

    timeout = httpx.Timeout(None, read=5.0)
    assert repr(timeout) == "Timeout(connect=None, read=5.0, write=None, pool=None)"


def test_proxy_from_url():
    proxy = httpx.Proxy("https://example.com")

    assert str(proxy.url) == "https://example.com"
    assert proxy.auth is None
    assert proxy.headers == {}
    assert repr(proxy) == "Proxy('https://example.com')"


def test_proxy_with_auth_from_url():
    proxy = httpx.Proxy("https://username:password@example.com")

    assert str(proxy.url) == "https://example.com"
    assert proxy.auth == ("username", "password")
    assert proxy.headers == {}
    assert repr(proxy) == "Proxy('https://example.com', auth=('username', '********'))"


def test_invalid_proxy_scheme():
    with pytest.raises(ValueError):
        httpx.Proxy("invalid://example.com")


def test_retry_defaults():
    retry = httpx.Retry()

    assert retry.max_attempts == 0
    assert retry.backoff_factor == 0.1
    assert retry.backoff_max == httpx._config._MAX_BACKOFF_WAIT
    assert retry.jitter == 0.0
    assert retry.status_codes == frozenset((429, 502, 503, 504))
    assert retry.retry_on_methods == frozenset(("GET", "HEAD", "OPTIONS", "TRACE"))
    assert retry.respect_retry_after is True


def test_retry_eq():
    assert httpx.Retry(max_attempts=3) == httpx.Retry(max_attempts=3)
    assert httpx.Retry(max_attempts=3) != httpx.Retry(max_attempts=2)


def test_retry_repr():
    retry = httpx.Retry(max_attempts=2, backoff_factor=0.5, jitter=0.1)
    assert repr(retry) == (
        "Retry(max_attempts=2, backoff_factor=0.5, backoff_max=60.0, "
        "jitter=0.1, status_codes=[429, 502, 503, 504], "
        "retry_on_methods=['GET', 'HEAD', 'OPTIONS', 'TRACE'], "
        "respect_retry_after=True)"
    )


def test_retry_invalid_arguments():
    with pytest.raises(ValueError):
        httpx.Retry(max_attempts=-1)
    with pytest.raises(ValueError):
        httpx.Retry(backoff_factor=-1.0)
    with pytest.raises(ValueError):
        httpx.Retry(backoff_max=-1.0)
    with pytest.raises(ValueError):
        httpx.Retry(jitter=-1.0)


def test_retry_attempts_and_backoff_are_capped():
    retry = httpx.Retry(max_attempts=10_000, backoff_max=10_000.0)

    assert retry.max_attempts == httpx._config._MAX_RETRY_ATTEMPTS
    assert retry.backoff_max == httpx._config._MAX_BACKOFF_WAIT


def test_retry_exponential_backoff_without_jitter():
    retry = httpx.Retry(backoff_factor=0.1, jitter=0.0, backoff_max=1.0)

    assert retry.backoff_wait(1, None) == pytest.approx(0.1)
    assert retry.backoff_wait(2, None) == pytest.approx(0.2)
    assert retry.backoff_wait(3, None) == pytest.approx(0.4)
    # Exponential growth is capped by backoff_max.
    assert retry.backoff_wait(10, None) == pytest.approx(1.0)


def test_retry_jitter_stays_within_bounds_and_is_capped():
    retry = httpx.Retry(backoff_factor=0.1, jitter=0.5, backoff_max=1.0)

    for _ in range(20):
        wait = retry.backoff_wait(1, None)
        assert 0.1 <= wait <= 0.6

    # Even with jitter the hard backoff cap cannot be exceeded.
    capped = httpx.Retry(backoff_factor=0.1, jitter=100.0, backoff_max=1.0)
    for _ in range(20):
        assert capped.backoff_wait(1, None) <= 1.0


def test_retry_retry_after_seconds_takes_precedence():
    retry = httpx.Retry(backoff_factor=0.1, jitter=0.0, backoff_max=60.0)

    # Retry-After of 5 seconds is longer than the 0.1s computed backoff.
    assert retry.backoff_wait(1, "5") == pytest.approx(5.0)
    # A short Retry-After does not shorten the exponential backoff.
    assert retry.backoff_wait(1, "0") == pytest.approx(0.1)
    # Retry-After is itself capped by backoff_max.
    capped = httpx.Retry(backoff_max=1.0)
    assert capped.backoff_wait(1, "60") == pytest.approx(1.0)


def test_retry_retry_after_http_date():
    retry = httpx.Retry(backoff_factor=0.1, jitter=0.0)
    future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(
        seconds=5
    )
    header = future.strftime("%a, %d %b %Y %H:%M:%S GMT")

    # HTTP-dates only carry second-level precision, so allow a one second skew.
    assert 3.5 < retry.backoff_wait(1, header) <= 5.0


def test_retry_retry_after_invalid_header_falls_back_to_backoff():
    retry = httpx.Retry(backoff_factor=0.1, jitter=0.0)

    assert retry.backoff_wait(1, "not-a-date") == pytest.approx(0.1)


def test_retry_ignores_retry_after_when_disabled():
    retry = httpx.Retry(backoff_factor=0.1, jitter=0.0, respect_retry_after=False)

    assert retry.backoff_wait(1, "5") == pytest.approx(0.1)


def test_retry_method_and_status_matching():
    retry = httpx.Retry()

    assert retry.is_method_retryable("get") is True
    assert retry.is_method_retryable("POST") is False
    assert retry.is_retryable_response(503) is True
    assert retry.is_retryable_response(500) is False

    custom = httpx.Retry(retry_on_methods=["POST"], status_codes=[500])
    assert custom.is_method_retryable("POST") is True
    assert custom.is_method_retryable("GET") is False
    assert custom.is_retryable_response(500) is True
    assert custom.is_retryable_response(503) is False
