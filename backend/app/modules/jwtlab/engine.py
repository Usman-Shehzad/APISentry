"""JWT analyzer engine. Static checks are offline and pure; tamper tests send a few GET requests.

Nothing here verifies a token's signature to trust it: tokens are decoded as untrusted data, for
inspection only. This supports the platform's own authenticated-testing feature, used by the
platform's operator against APIs they registered and marked authorized.
"""

import base64
import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.modules.authtest.engine import fill_path
from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

MAX_TOKEN_BYTES = 8192
DAY = 86400
# A short list of default/example secrets that appear in framework docs and tutorials. A hit means
# the signing key was never changed from a well-known default, so anyone can forge tokens.
COMMON_DEFAULT_SECRETS = (
    "secret", "changeme", "your-256-bit-secret", "jwtsecret", "jwt_secret", "default",
)  # fmt: skip
SENSITIVE_CLAIM = re.compile(r"pass(word|wd)?|secret|ssn|credit|card|cvv|private|api[_-]?key", re.IGNORECASE)
PII_CLAIM = re.compile(r"e-?mail|phone|address|birth|dob", re.IGNORECASE)
HMAC_DIGESTS = {"HS256": hashlib.sha256, "HS384": hashlib.sha384, "HS512": hashlib.sha512}


class TokenError(ValueError):
    """Not a decodable JWT."""


def _b64d(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@dataclass
class DecodedToken:
    header: dict[str, Any]
    claims: dict[str, Any]
    signature: str
    parts: tuple[str, str]  # raw header and payload segments, still base64url-encoded


def decode(token: str) -> DecodedToken:
    token = token.strip()
    if len(token.encode()) > MAX_TOKEN_BYTES:
        raise TokenError("Token is too large")
    pieces = token.split(".")
    if len(pieces) != 3 or not pieces[0] or not pieces[1]:
        raise TokenError("A JWT has three dot-separated parts")
    try:
        header, claims = json.loads(_b64d(pieces[0])), json.loads(_b64d(pieces[1]))
    except (ValueError, UnicodeDecodeError) as exc:
        raise TokenError("Header or payload is not base64url-encoded JSON") from exc
    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise TokenError("Header and payload must be JSON objects")
    return DecodedToken(header, claims, pieces[2], (pieces[0], pieces[1]))


def _matches_default_secret(token: str, tok: DecodedToken) -> str | None:
    """Checks only a handful of well-known example secrets, nothing more."""
    digest = HMAC_DIGESTS.get(str(tok.header.get("alg")))
    if digest is None or not tok.signature:
        return None
    signing_input = f"{tok.parts[0]}.{tok.parts[1]}".encode()
    try:
        expected = _b64d(tok.signature)
    except ValueError:
        return None
    for candidate in COMMON_DEFAULT_SECRETS:
        if hmac.compare_digest(hmac.new(candidate.encode(), signing_input, digest).digest(), expected):
            return candidate
    return None


def _sign_hs256(header: dict, payload: dict, secret: str) -> str:
    h = _b64e(json.dumps(header, separators=(",", ":")).encode())
    p = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64e(hmac.new(secret.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


def _finding(check: str, title: str, desc: str, sev: Severity, conf: Confidence, rem: str,
             owasp: str = "API2:2023", note: str = "") -> FindingDraft:  # fmt: skip
    ev = [EvidenceDraft(label="Token", account_context="supplied token", note=note)] if note else []
    return FindingDraft(
        check_id=check, title=title, description=desc, severity=sev, confidence=conf,
        owasp_category=owasp, remediation=rem, evidence=ev,
    )  # fmt: skip


def analyze_token(token: str, now: float | None = None) -> tuple[DecodedToken, list[FindingDraft]]:
    """Offline checks: structure, algorithm, expiry, and claim content. No network I/O."""
    now = time.time() if now is None else now
    tok = decode(token)
    header, claims, out = tok.header, tok.claims, []
    alg = str(header.get("alg", "")).strip()

    if alg.lower() in {"", "none"}:
        out.append(_finding(
            "jwt.alg_none", "Token uses alg 'none' (unsigned)",
            "The token header declares no signing algorithm, so the token carries no integrity "
            "protection at all: anyone can change its claims.",
            Severity.critical, Confidence.high,
            "Always sign tokens with a strong algorithm and reject 'none' on the server.",
            note=f"header.alg = {alg!r}",
        ))  # fmt: skip

    default_secret = _matches_default_secret(token, tok)
    if default_secret is not None:
        out.append(_finding(
            "jwt.default_secret", "Token is signed with a well-known example secret",
            "The signature verifies against a secret that is a published framework default or "
            "tutorial example, not a value chosen for this deployment. Anyone who knows the default "
            "can mint valid tokens.",
            Severity.critical, Confidence.high,
            "Generate a unique, random signing secret (32+ bytes) for this deployment and rotate it; "
            "invalidate tokens signed under the old one.",
            note="signature matches a documented default/example secret",
        ))  # fmt: skip
    elif alg in HMAC_DIGESTS:
        out.append(_finding(
            "jwt.symmetric_alg", f"Token uses symmetric algorithm {alg}",
            "Every service that verifies this token must hold the same secret used to sign it. If "
            "that secret is shared more widely than necessary, or is weak, any holder can forge "
            "tokens. An asymmetric algorithm (RS256/ES256) lets services verify without being able "
            "to sign.",
            Severity.info, Confidence.low,
            "Prefer an asymmetric algorithm if multiple services only need to verify, not issue, tokens.",
        ))

    if header.get("alg") in {"RS256", "ES256", "PS256"} and str(header.get("kid", "")):
        kid = str(header["kid"])
        if any(c in kid for c in "/\\.") or kid.strip() != kid:
            out.append(_finding(
                "jwt.kid_injection_shape", "Token header's 'kid' looks like a path, not an identifier",
                f"The 'kid' header value ({kid!r}) contains path-like characters. Some JWT libraries "
                "let 'kid' select a key file or database row; an attacker-controlled 'kid' can then "
                "be used to make the server verify against an attacker-chosen key or file.",
                Severity.medium, Confidence.low,
                "Validate 'kid' against an allow-list of known key ids; never use it to build a file path.",
                note=f"header.kid = {kid!r}",
            ))  # fmt: skip

    exp = claims.get("exp")
    if exp is None:
        out.append(_finding(
            "jwt.no_expiry", "Token has no expiry (exp) claim",
            "Without 'exp', a leaked token remains valid forever unless revoked by other means.",
            Severity.medium, Confidence.high, "Add a short-lived 'exp' claim and a refresh mechanism.",
        ))
    elif isinstance(exp, (int, float)):
        lifetime = exp - (claims.get("iat") if isinstance(claims.get("iat"), (int, float)) else now)
        if lifetime > 30 * DAY:
            out.append(_finding(
                "jwt.long_expiry", f"Token lifetime is about {int(lifetime / DAY)} days",
                "A very long-lived access token widens the window an attacker can use a stolen token.",
                Severity.low, Confidence.medium, "Shorten access-token lifetime; use refresh tokens for longer sessions.",
            ))  # fmt: skip
        if exp < now:
            out.append(_finding(
                "jwt.already_expired", "The supplied token is already expired",
                "This token's 'exp' is in the past. The tamper test below checks whether the server "
                "still accepts it.",
                Severity.info, Confidence.high, "Confirm the server rejects expired tokens (see the tamper test).",
            ))

    if "nbf" in claims and isinstance(claims["nbf"], (int, float)) and claims["nbf"] > now + DAY:
        out.append(_finding(
            "jwt.future_nbf", "Token is not valid until more than a day from now",
            "The 'nbf' (not before) claim is far in the future, which is unusual and may indicate a "
            "clock issue or a token meant for a different purpose.",
            Severity.low, Confidence.low, "Confirm 'nbf' is set intentionally.",
        ))

    sensitive = sorted(k for k in claims if SENSITIVE_CLAIM.search(str(k)))
    pii = sorted(k for k in claims if PII_CLAIM.search(str(k)) and k not in sensitive)
    if sensitive:
        out.append(_finding(
            "jwt.sensitive_claims", "Token payload contains sensitive-looking claims",
            f"Claims: {', '.join(sensitive)}. JWT payloads are only base64-encoded, not encrypted, so "
            "anyone who sees the token can read these values.",
            Severity.high, Confidence.medium, "Remove secrets from the token; look them up server-side by subject instead.",
            owasp="API3:2023", note=f"claims: {sensitive}",
        ))  # fmt: skip
    if pii:
        out.append(_finding(
            "jwt.pii_claims", "Token payload contains personal data",
            f"Claims: {', '.join(pii)}. Consider whether this needs to be in a token that may be "
            "logged, cached or stored by intermediaries.",
            Severity.low, Confidence.low, "Keep tokens to an identifier and minimal claims; fetch personal data server-side.",
            owasp="API3:2023", note=f"claims: {pii}",
        ))  # fmt: skip

    return tok, out


@dataclass
class TamperOutcome:
    name: str
    accepted: bool
    status: int | None
    request: httpx.Request | None = None
    response: httpx.Response | None = None
    error: str | None = None


def _variant_none_alg(tok: DecodedToken) -> str:
    header = {**tok.header, "alg": "none"}
    h = _b64e(json.dumps(header, separators=(",", ":")).encode())
    return f"{h}.{tok.parts[1]}."


def _variant_tampered_payload(tok: DecodedToken) -> str:
    payload = dict(tok.claims)
    for key in ("sub", "user_id", "uid", "id"):
        if key in payload:
            payload[key] = "0"
            break
    else:
        payload["role"] = "admin"
    p = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    return f"{tok.parts[0]}.{p}.{tok.signature}"  # original signature, changed payload


def _variant_wrong_signature(tok: DecodedToken) -> str:
    bad_sig = _b64e(b"\x00" * 32)
    return f"{tok.parts[0]}.{tok.parts[1]}.{bad_sig}"


def _variant_forged_with_default_secret(tok: DecodedToken, secret: str) -> str:
    return _sign_hs256(tok.header, {**tok.claims, "sub": "0"}, secret)


def run_tamper_tests(
    client: httpx.Client, base_url: str, method: str, path: str, token: str, tok: DecodedToken
) -> list[TamperOutcome]:
    """Resend one GET/HEAD endpoint with tampered variants of the token; the server must reject all."""
    filled = fill_path(path)
    if filled is None or method not in {"GET", "HEAD"}:
        return []
    url = f"{base_url.rstrip('/')}{filled}"

    variants = [("alg=none", _variant_none_alg(tok)), ("tampered payload", _variant_tampered_payload(tok)),
                ("wrong signature", _variant_wrong_signature(tok))]  # fmt: skip
    default_secret = _matches_default_secret(token, tok)
    if default_secret is not None:
        variants.append(("forged with default secret", _variant_forged_with_default_secret(tok, default_secret)))

    outcomes = []
    for name, variant_token in variants:
        try:
            response = client.request(method, url, headers={"Authorization": f"Bearer {variant_token}"})
        except httpx.HTTPError as exc:
            outcomes.append(TamperOutcome(name, False, None, error=str(exc)))
            continue
        accepted = 200 <= response.status_code < 300
        outcomes.append(TamperOutcome(name, accepted, response.status_code, response.request, response))
    return outcomes


def tamper_findings(method: str, path: str, outcomes: list[TamperOutcome]) -> list[FindingDraft]:
    out = []
    for o in outcomes:
        if not o.accepted:
            continue
        check = {
            "alg=none": "jwt.alg_none_accepted",
            "tampered payload": "jwt.tampered_payload_accepted",
            "wrong signature": "jwt.signature_not_verified",
            "forged with default secret": "jwt.forged_token_accepted",
        }[o.name]
        ev = EvidenceDraft(
            label=o.name.capitalize(), account_context="tampered token",
            request_method=o.request.method if o.request else method,
            request_url=str(o.request.url) if o.request else None,
            request_headers=dict(o.request.headers) if o.request else None,
            response_status=o.status,
            response_headers=dict(o.response.headers) if o.response else None,
            response_body=o.response.text[:2000] if o.response and method != "HEAD" else None,
        )  # fmt: skip
        out.append(FindingDraft(
            check_id=check, title=f"{method} {path} accepted a {o.name} token",
            description=(
                f"Resending this request with a {o.name} token returned {o.status}. The server is not "
                "properly validating the token's signature or algorithm."
            ),
            severity=Severity.critical, confidence=Confidence.high, owasp_category="API2:2023",
            remediation="Verify the signature with a fixed, expected algorithm on every request; never trust the token's own 'alg' header.",
            method=method, path=path, discriminator=o.name, evidence=[ev],
        ))  # fmt: skip
    return out
