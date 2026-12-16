"""Throttled Wikimedia HTTP. Tests pass a transport; nothing is called at import."""
from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, dict[str, str], bytes]]
Clock = Callable[[], float]
Sleeper = Callable[[float], None]


class WikiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def user_agent(contact: str) -> str:
    return f"HuddleRarity/1.0 ({contact.strip()})"


def require_contact(value: str | None) -> str:
    contact = (value or "").strip()
    lowered = contact.lower()
    placeholder = (
        not contact
        or "example.com" in lowered
        or "example.org" in lowered
        or lowered.startswith("your_")
        or "changeme" in lowered
    )
    if placeholder:
        raise SystemExit(
            "HUDDLE_WIKIMEDIA_CONTACT is not set to a real contact method.\n"
            "  Put an email or URL you control in .env. It is sent only as the\n"
            "  Wikimedia User-Agent, and only while fetching identities or pageviews.\n"
            "  Cache-only scoring does not need it."
        )
    return contact


def _ssl_context() -> ssl.SSLContext:
    # The macOS Python install often has no CA bundle. certifi supplies one.
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30, context=_ssl_context()) as response:
            raw_headers = {k.lower(): v for k, v in response.headers.items()}
            return response.status, raw_headers, response.read()
    except urllib.error.HTTPError as exc:
        raw_headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        return exc.code, raw_headers, exc.read()


class WikimediaSession:
    def __init__(
        self,
        contact: str,
        requests_per_second: float,
        max_retries: int,
        transport: Transport | None = None,
        clock: Clock = time.monotonic,
        sleep: Sleeper = time.sleep,
        backoff: Callable[[int], float] | None = None,
    ):
        self.headers = {
            "User-Agent": user_agent(contact),
            "Api-User-Agent": user_agent(contact),
            "Accept": "application/json",
        }
        self.min_interval = 1.0 / requests_per_second
        self.max_retries = max_retries
        self.transport = transport or urllib_transport
        self.clock = clock
        self.sleep = sleep
        self.backoff = backoff or (lambda attempt: min(2 ** attempt, 30))
        self._last = 0.0

    def _wait(self) -> None:
        now = self.clock()
        delay = self.min_interval - (now - self._last)
        if self._last and delay > 0:
            self.sleep(delay)
        self._last = self.clock()

    def _retry_after(self, headers: dict[str, str], attempt: int) -> float:
        raw = headers.get("retry-after", "")
        if raw.isdigit():
            return float(raw)
        if raw:
            try:
                when = parsedate_to_datetime(raw)
                if when.tzinfo is None:
                    when = when.replace(tzinfo=UTC)
                return max(0.0, (when - datetime.now(UTC)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
        return self.backoff(attempt)

    def request_json(self, method: str, url: str, body: bytes | None = None, accept: str | None = None) -> dict:
        headers = dict(self.headers)
        if accept:
            headers["Accept"] = accept
        if body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        attempt = 0
        while True:
            self._wait()
            try:
                status, response_headers, payload = self.transport(method, url, headers, body)
            except (TimeoutError, OSError) as exc:
                if attempt >= self.max_retries:
                    raise WikiError(f"network error for {url}: {exc}") from exc
                self.sleep(self.backoff(attempt))
                attempt += 1
                continue
            if status == 429 or 500 <= status <= 599:
                if attempt >= self.max_retries:
                    raise WikiError(f"HTTP {status} for {url}", status=status)
                self.sleep(self._retry_after(response_headers, attempt))
                attempt += 1
                continue
            if status == 404:
                raise WikiError(f"HTTP 404 for {url}", status=404)
            if status >= 400:
                raise WikiError(f"HTTP {status} for {url}", status=status)
            try:
                parsed = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise WikiError(f"could not parse JSON from {url}") from exc
            if not isinstance(parsed, dict):
                raise WikiError(f"expected a JSON object from {url}")
            return parsed
