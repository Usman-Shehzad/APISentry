"""Outbound URL guard: notification URLs come from users, so they must not reach internal services (SSRF)."""

import ipaddress
import socket
from urllib.parse import urlsplit

from app.core.config import settings

SLACK_HOST = "hooks.slack.com"


class UnsafeUrlError(ValueError):
    pass


def _resolve(host: str, port: int) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)]


def check_url(url: str, *, kind: str) -> str:
    """Validate a destination and return the IP address to connect to (so DNS cannot change under us)."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise UnsafeUrlError("Not a valid URL") from None
    private_ok = settings.notify_allow_private_urls
    if parts.scheme != "https" and not (private_ok and parts.scheme == "http"):
        raise UnsafeUrlError("The URL must use https://")
    if not parts.hostname or parts.username or parts.password:
        raise UnsafeUrlError("The URL needs a host and must not contain credentials")
    if kind == "slack" and (parts.hostname != SLACK_HOST or port not in (None, 443)):
        raise UnsafeUrlError(f"A Slack webhook URL must be on {SLACK_HOST}")
    try:
        addresses = _resolve(parts.hostname, port or (443 if parts.scheme == "https" else 80))
    except (OSError, UnicodeError):
        raise UnsafeUrlError("The host name could not be resolved") from None
    if not private_ok and any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        raise UnsafeUrlError("The URL points at a private or reserved address")
    return addresses[0]
