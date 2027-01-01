"""Thread-safe HTTP requests with pacing and bounded retry semantics."""

from __future__ import annotations

import threading
import time
import urllib.parse
from typing import BinaryIO
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

import urllib3
from urllib3.exceptions import HTTPError, MaxRetryError
from urllib3.util import Retry, Timeout

from document_helper.sources.config import HttpRequestConfig

_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicyFactory:
    """Create fresh urllib3 retry state from one configured retry policy."""

    max_attempts: int
    backoff_factor: float
    backoff_max_seconds: float
    backoff_jitter_seconds: float

    def create(self) -> Retry:
        """Create independent retry state for one HTTP request."""
        retries = self.max_attempts - 1
        return Retry(
            total=retries,
            connect=retries,
            read=retries,
            status=retries,
            other=0,
            allowed_methods=frozenset({"GET"}),
            status_forcelist=_RETRY_STATUSES,
            backoff_factor=self.backoff_factor,
            backoff_max=self.backoff_max_seconds,
            backoff_jitter=self.backoff_jitter_seconds,
            respect_retry_after_header=True,
            raise_on_status=False,
        )


class HttpStatusError(RuntimeError):
    """Raised when an HTTP request returns a non-success status."""

    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"GET {url} returned HTTP {status}")
        self.url = url
        self.status = status


class TransientHttpError(RuntimeError):
    """Raised when a request exhausts its configured retry budget."""

    def __init__(self, url: str, attempts: int, cause: Exception) -> None:
        super().__init__(f"GET {url} failed after {attempts} attempts: {cause}")
        self.url = url
        self.attempts = attempts
        self.cause = cause


class RequestStartScheduler(Protocol):
    """Schedule request starts according to a configured pacing policy."""

    def wait_for_start(self) -> None:
        """Wait until the next request may start."""
        ...


class ThreadSafeRequestStartScheduler:
    """Reserve evenly spaced request starts across concurrent workers."""

    def __init__(
        self,
        min_interval_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if min_interval_seconds < 0:
            raise ValueError("min_interval_seconds must be non-negative")
        self._min_interval_seconds = min_interval_seconds
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next_start = 0.0

    def wait_for_start(self) -> None:
        if not self._min_interval_seconds:
            return
        with self._lock:
            now = self._clock()
            start = max(now, self._next_start)
            self._next_start = start + self._min_interval_seconds
        if delay := start - now:
            self._sleep(delay)


class HttpTransport(Protocol):
    """Minimal transport capability required by :class:`HttpClient`."""

    def request(
        self,
        method: str,
        url: str,
        *,
        fields: Mapping[str, str] | None,
        retries: bool,
        preload_content: bool,
    ) -> urllib3.BaseHTTPResponse:
        """Execute one HTTP request."""
        ...

    def clear(self) -> None:
        """Release pooled transport resources."""
        ...


class HttpClient:
    """Shared GET client: rate-gated attempts plus urllib3 retry semantics."""

    def __init__(
        self,
        retry_policy_factory: RetryPolicyFactory,
        transport: HttpTransport,
        scheduler: RequestStartScheduler,
    ) -> None:
        self._retry_policy_factory = retry_policy_factory
        self._transport = transport
        self._scheduler = scheduler

    def fetch_bytes(
        self, url: str, *, query_params: Mapping[str, str] | None = None
    ) -> bytes:
        encoded_url = _encode_url(url)
        retry = self._retry_policy_factory.create()
        while True:
            try:
                response = self._request_once(encoded_url, query_params=query_params)
            except HTTPError as error:
                retry = _retry_after_error(retry, encoded_url, error)
                continue
            if retry.is_retry(
                "GET", response.status, "retry-after" in response.headers
            ):
                retry = _retry_after_response(retry, encoded_url, response)
                continue
            return _response_data(url, response)

    def fetch_to(
        self,
        url: str,
        output: BinaryIO,
        *,
        query_params: Mapping[str, str] | None = None,
    ) -> int:
        """Stream one response into a seekable binary output and return its size.

        A failed streaming attempt is removed from ``output`` before retrying,
        so only a complete response remains when this method succeeds.
        """
        encoded_url = _encode_url(url)
        output_start = output.tell()
        retry = self._retry_policy_factory.create()
        while True:
            try:
                response = self._request_once(
                    encoded_url,
                    query_params=query_params,
                    preload_content=False,
                )
            except HTTPError as error:
                retry = _retry_after_error(retry, encoded_url, error)
                continue

            if retry.is_retry(
                "GET", response.status, "retry-after" in response.headers
            ):
                retry = _retry_after_response(retry, encoded_url, response)
                continue
            if response.status >= 400:
                response.release_conn()
                raise HttpStatusError(url, response.status)

            size_bytes = 0
            try:
                for chunk in response.stream(amt=64 * 1024, decode_content=True):
                    written = output.write(chunk)
                    if written != len(chunk):
                        raise OSError("binary output accepted only part of a response chunk")
                    size_bytes += written
            except HTTPError as error:
                output.seek(output_start)
                output.truncate()
                retry = _retry_after_error(retry, encoded_url, error)
                continue
            finally:
                response.release_conn()
            return size_bytes

    def _request_once(
        self,
        url: str,
        *,
        query_params: Mapping[str, str] | None = None,
        preload_content: bool = True,
    ) -> urllib3.BaseHTTPResponse:
        """Make one rate-gated GET attempt; retry policy remains explicit above."""
        self._scheduler.wait_for_start()
        return self._transport.request(
            "GET",
            url,
            fields=query_params,
            retries=False,
            preload_content=preload_content,
        )

    def fetch_text(
        self,
        url: str,
        *,
        encoding: str,
        query_params: Mapping[str, str] | None = None,
    ) -> str:
        """Fetch and decode a response using the caller's content encoding."""
        data = self.fetch_bytes(url, query_params=query_params)
        return data.decode(encoding, errors="replace")

    def close(self) -> None:
        self._transport.clear()


class HttpClientFactory:
    """Lazily create and own one HTTP client for a command run."""

    def __init__(self, policy: HttpRequestConfig) -> None:
        self._policy = policy
        self._client: HttpClient | None = None
        self._closed = False
        self._lock = threading.Lock()

    def get_client(self) -> HttpClient:
        """Return the run's shared client, creating it on first use."""
        with self._lock:
            if self._closed:
                raise RuntimeError("HttpClientFactory is already closed")
            if self._client is None:
                self._client = HttpClient(
                    retry_policy_factory=RetryPolicyFactory(
                        max_attempts=self._policy.max_attempts,
                        backoff_factor=self._policy.backoff_factor,
                        backoff_max_seconds=self._policy.backoff_max_seconds,
                        backoff_jitter_seconds=self._policy.backoff_jitter_seconds,
                    ),
                    transport=_create_transport(self._policy.max_concurrent_requests),
                    scheduler=ThreadSafeRequestStartScheduler(
                        self._policy.min_interval_seconds
                    ),
                )
            return self._client

    def close(self) -> None:
        """Close the client created by this factory, if any."""
        with self._lock:
            if self._client is not None:
                self._client.close()
            self._closed = True

    def __enter__(self) -> "HttpClientFactory":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.close()


def _retry_after_error(retry: Retry, url: str, error: HTTPError) -> Retry:
    """Advance retry state and pause after a transport failure."""
    next_retry = _advance_retry(retry, url, error=error)
    next_retry.sleep()
    return next_retry


def _retry_after_response(
    retry: Retry, url: str, response: urllib3.BaseHTTPResponse
) -> Retry:
    """Advance retry state, release the response, and honour its retry delay."""
    try:
        next_retry = _advance_retry(retry, url, response=response)
    finally:
        response.release_conn()
    next_retry.sleep(response)
    return next_retry


def _advance_retry(
    retry: Retry,
    url: str,
    *,
    response: urllib3.BaseHTTPResponse | None = None,
    error: Exception | None = None,
) -> Retry:
    try:
        return retry.increment(method="GET", url=url, response=response, error=error)
    except MaxRetryError as exhausted:
        raise TransientHttpError(url, len(retry.history) + 1, exhausted.reason) from exhausted


def _create_transport(max_concurrent_requests: int) -> HttpTransport:
    return urllib3.PoolManager(
        maxsize=max_concurrent_requests,
        num_pools=max_concurrent_requests,
        timeout=Timeout(connect=10, read=60),
        headers={"User-Agent": "document-helper/1.0 (research ingestion)"},
    )


def _response_data(url: str, response: urllib3.BaseHTTPResponse) -> bytes:
    """Return a successful response body while always releasing its connection."""
    try:
        if response.status >= 400:
            raise HttpStatusError(url, response.status)
        return response.data
    finally:
        response.release_conn()


def _encode_url(url: str) -> str:
    """Percent-encode Unicode path/query text while preserving existing escapes."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path, safe="/:@!$&'()*+,;=%-")
    query = urllib.parse.quote(parts.query, safe="/:@!$&'()*+,;=%-?&=")
    return urllib.parse.urlunsplit(parts._replace(path=path, query=query))
