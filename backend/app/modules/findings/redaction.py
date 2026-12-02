"""Redact secrets before evidence is stored. Applied at a single choke point in the service."""

import json
import re
from typing import Any

REDACTED = "[REDACTED]"
MAX_BODY_CHARS = 20_000

SENSITIVE_HEADERS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "api-key",
    "x-auth-token",
    "x-csrf-token",
}
_SENSITIVE_KEY = re.compile(
    r"pass(word|wd)?|secret|token|authorization|api[-_]?key|cookie|credential|private[-_]?key|otp|pin",
    re.IGNORECASE,
)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")


def redact_headers(headers: dict[str, Any] | None) -> dict[str, Any] | None:
    if headers is None:
        return None
    return {k: REDACTED if k.lower() in SENSITIVE_HEADERS else v for k, v in headers.items()}


def _redact_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: REDACTED if _SENSITIVE_KEY.search(str(k)) and not isinstance(v, (dict, list)) else _redact_json(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact_json(v) for v in value]
    if isinstance(value, str):
        return _scrub_text(value)
    return value


def _scrub_text(text: str) -> str:
    return _BEARER.sub(lambda m: f"{m.group(1)} {REDACTED}", _JWT.sub(REDACTED, text))


def redact_body(body: str | None) -> str | None:
    if body is None:
        return None
    try:
        text = json.dumps(_redact_json(json.loads(body)), indent=2, ensure_ascii=False)
    except (json.JSONDecodeError, RecursionError):
        text = _scrub_text(body)
    if len(text) > MAX_BODY_CHARS:
        text = text[:MAX_BODY_CHARS] + "\n… [truncated]"
    return text


def redact_url(url: str | None) -> str | None:
    """Mask values of sensitive query parameters (?token=..., ?api_key=...)."""
    if url is None:
        return None
    return re.sub(
        r"([?&][^=&#]*(?:token|key|secret|pass|auth)[^=&#]*=)[^&#]*", rf"\1{REDACTED}", url, flags=re.IGNORECASE
    )
