"""Fetch a specification from a URL, restricted to the registered API's own origin (SSRF guard)."""

from collections.abc import Iterator
from urllib.parse import urljoin, urlsplit

import httpx

MAX_SPEC_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT = httpx.Timeout(10.0)
_DEFAULT_PORTS = {"http": 80, "https": 443}


class SpecFetchError(Exception):
    """Fetching failed. `kind` maps to an HTTP status in the router."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind  # "forbidden" | "upstream" | "too_large"


def origin(url: str) -> tuple[str, str, int]:
    """(scheme, host, port) of a URL; raises ValueError if it is not a plain http(s) URL."""
    parts = urlsplit(url)
    if parts.scheme not in _DEFAULT_PORTS or not parts.hostname:
        raise ValueError("URL must start with http:// or https:// and include a host")
    if parts.username or parts.password:
        raise ValueError("URL must not contain credentials")
    return parts.scheme, parts.hostname.lower(), parts.port or _DEFAULT_PORTS[parts.scheme]


def get_http_client() -> Iterator[httpx.Client]:
    """FastAPI dependency; tests override it with a MockTransport client."""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
        yield client


def fetch_spec(client: httpx.Client, url: str, allowed_base_url: str) -> bytes:
    allowed = origin(allowed_base_url)
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        try:
            target = origin(current)
        except ValueError as exc:
            raise SpecFetchError(str(exc), "forbidden") from exc
        if target != allowed:
            raise SpecFetchError(
                "URL must be on the same scheme, host and port as the registered base URL",
                "forbidden",
            )
        try:
            with client.stream("GET", current, headers={"Accept": "application/json, application/yaml, */*"}) as r:
                if r.is_redirect and (location := r.headers.get("location")):
                    current = urljoin(current, location)  # re-validated on the next loop
                    continue
                if r.status_code != 200:
                    raise SpecFetchError(f"Server responded with HTTP {r.status_code}", "upstream")
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_SPEC_BYTES:
                        raise SpecFetchError("Specification exceeds 5 MB", "too_large")
                return bytes(body)
        except httpx.HTTPError as exc:
            raise SpecFetchError(f"Could not fetch specification: {type(exc).__name__}", "upstream") from exc
    raise SpecFetchError("Too many redirects", "upstream")
