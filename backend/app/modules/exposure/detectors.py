"""Find secrets and personal data in a response body, and return a copy with every detected value masked.

The caller never needs the raw values: `scan_body` returns the masked body plus what was found (type and field
path only), and that masked copy is the only thing stored as evidence.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

MAX_DEPTH = 12
MAX_HITS = 200

# type -> (severity, human label)
KINDS = {
    "private_key": ("critical", "private key"),
    "cloud_key": ("critical", "cloud/API key"),
    "card_number": ("critical", "card number"),
    "jwt": ("high", "JWT"),
    "password_field": ("high", "password/secret field"),
    "email": ("medium", "email address"),
    "phone": ("medium", "phone number"),
}
SECRET_KINDS = {"private_key", "cloud_key", "card_number", "jwt", "password_field"}

_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.DOTALL)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
_CLOUD_KEY = re.compile(
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{35}\b|\b(?:sk|rk)_live_[0-9A-Za-z]{16,}\b"
    r"|\bgh[pousr]_[0-9A-Za-z]{30,}\b|\bxox[abprs]-[0-9A-Za-z-]{10,}\b"
)
_CARD = re.compile(r"(?<![\d.])(?:\d[ -]?){12,18}\d(?![\d.])")
_CARD_PREFIX = re.compile(r"^(?:4|5[1-5]|2(?:2[2-9]|[3-6]\d|7[01]|720)|3[47]|6011|65|35)")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
_PHONE_VALUE = re.compile(r"(?<![\w.])\+\d[\d\s().-]{7,17}\d(?![\w.])")  # international format only, no field name needed
_PHONE_BARE = re.compile(r"^\+?\d[\d\s().-]{6,17}\d$")  # accepted when the field name says it is a phone
_PHONE_KEY = re.compile(r"phone|mobile|tel(ephone)?$|cell|fax|msisdn", re.IGNORECASE)
_SECRET_KEY = re.compile(r"pass(word|wd)?$|passphrase|secret|api[-_]?key|private[-_]?key|access[-_]?token|refresh[-_]?token|auth[-_]?token|^token$", re.IGNORECASE)  # fmt: skip
_BENIGN_KEYS = re.compile(r"token[-_]?(type|url|endpoint|count|limit|expires?)|expires|password[-_]?(reset|policy|hint|required|min)", re.IGNORECASE)  # fmt: skip


@dataclass
class ScanResult:
    hits: list[tuple[str, str]] = field(default_factory=list)  # (kind, field path)
    masked: str = ""

    @property
    def kinds(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for kind, _ in self.hits:
            out[kind] = out.get(kind, 0) + 1
        return out


def luhn_ok(digits: str) -> bool:
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def mask_email(value: str) -> str:
    local, _, domain = value.partition("@")
    return f"{local[:1]}***@{domain}"


def mask_digits(value: str, keep: int) -> str:
    """Replace every digit except the last `keep`, preserving separators and any leading +."""
    total = sum(c.isdigit() for c in value)
    seen = 0
    out = []
    for c in value:
        if c.isdigit():
            seen += 1
            out.append(c if seen > total - keep else "*")
        else:
            out.append(c)
    return "".join(out)


def _scan_string(text: str, path: str, key: str | None, hits: list[tuple[str, str]]) -> str:
    def sub(pattern: re.Pattern, kind: str, mask) -> None:
        nonlocal text
        def repl(m: re.Match) -> str:
            hits.append((kind, path))
            return mask(m.group(0))
        text = pattern.sub(repl, text)

    sub(_PRIVATE_KEY, "private_key", lambda v: "[REDACTED:private-key]")
    sub(_JWT, "jwt", lambda v: "[REDACTED:jwt]")
    sub(_CLOUD_KEY, "cloud_key", lambda v: "[REDACTED:key]")

    def card(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if luhn_ok(digits) and _CARD_PREFIX.match(digits):
            hits.append(("card_number", path))
            return mask_digits(m.group(0), 4)
        return m.group(0)

    text = _CARD.sub(card, text)
    sub(_EMAIL, "email", mask_email)
    if key and _PHONE_KEY.search(key) and _PHONE_BARE.match(text.strip()):
        hits.append(("phone", path))
        return mask_digits(text, 2)
    sub(_PHONE_VALUE, "phone", lambda v: mask_digits(v, 2))
    return text


def _walk(value: Any, path: str, key: str | None, hits: list[tuple[str, str]], depth: int) -> Any:
    if len(hits) >= MAX_HITS or depth > MAX_DEPTH:
        return value
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            child = f"{path}.{k}" if path else str(k)
            if isinstance(v, str) and v and _SECRET_KEY.search(str(k)) and not _BENIGN_KEYS.search(str(k)):
                # A secret-named field is always hidden; if its value is also a recognisable key/JWT, say so.
                found: list[tuple[str, str]] = []
                _scan_string(v, child, str(k), found)
                typed = [h for h in found if h[0] in {"private_key", "cloud_key", "jwt", "card_number"}]
                hits.extend(typed or [("password_field", child)])
                out[k] = "[REDACTED]"
            else:
                out[k] = _walk(v, child, str(k), hits, depth + 1)
        return out
    if isinstance(value, list):
        return [_walk(v, f"{path}[]", key, hits, depth + 1) for v in value]
    if isinstance(value, str):
        return _scan_string(value, path, key, hits)
    if isinstance(value, int) and not isinstance(value, bool) and key is not None:
        text = str(value)
        if luhn_ok(text) and _CARD_PREFIX.match(text):
            hits.append(("card_number", path))
            return mask_digits(text, 4)
    return value


def scan_body(body: str) -> ScanResult:
    """Scan one response body. JSON is walked field by field; anything else is scanned as text."""
    hits: list[tuple[str, str]] = []
    try:
        masked = json.dumps(_walk(json.loads(body), "", None, hits, 0), indent=2, ensure_ascii=False)
    except (json.JSONDecodeError, RecursionError, ValueError):
        masked = _scan_string(body, "(body)", None, hits)
    return ScanResult(hits=hits, masked=masked)


def dedupe_paths(hits: list[tuple[str, str]]) -> dict[str, list[str]]:
    """kind -> sorted unique field paths."""
    out: dict[str, set[str]] = {}
    for kind, path in hits:
        out.setdefault(kind, set()).add(path)
    return {k: sorted(v) for k, v in out.items()}
