"""Static OpenAPI security checks. Pure: a parsed spec in, finding drafts out. No DB, no network.

Heuristics only. Every finding is a *suspicion about the specification*, never proof about the
running API, so confidence is low or medium and descriptions say what to verify.
"""

import logging
import re
from collections.abc import Iterator
from itertools import pairwise
from typing import Any
from urllib.parse import urlparse

from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)
from app.modules.openapi.parser import HTTP_METHODS, ParsedOperation, ParsedSpec

log = logging.getLogger("apisentry.analyzer")

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
MAX_SCHEMA_DEPTH = 6
MAX_LISTED = 15  # items named in an aggregated finding

# Endpoints that are legitimately anonymous (sign-in, health, docs...): reported as info only.
PUBLIC_HINTS = (
    "login", "signin", "sign-in", "signup", "sign-up", "register", "health", "ping",
    "forgot", "reset", "verify", "token", "refresh", "oauth", "openapi", "swagger", "docs", "status",
)
AUTH_PATH_HINTS = ("login", "signin", "sign-in", "token", "refresh", "oauth", "auth", "session")

_SENSITIVE_WORDS = {
    "password": Severity.high, "passwd": Severity.high, "secret": Severity.high, "ssn": Severity.high,
    "cvv": Severity.high, "salt": Severity.high, "token": Severity.medium, "otp": Severity.medium,
}
_SENSITIVE_PAIRS = {
    "creditcard": Severity.high, "cardnumber": Severity.high, "apikey": Severity.high,
    "privatekey": Severity.high, "socialsecurity": Severity.high, "passwordhash": Severity.high,
    "refreshtoken": Severity.medium, "accesstoken": Severity.medium,
}
_BOUNDED_FORMATS = {"date", "date-time", "time", "uuid", "ipv4", "ipv6", "binary", "byte"}


# --- helpers -----------------------------------------------------------------------------------


def _words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [w for w in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if w]


def _is_id_param(name: str) -> bool:
    words = _words(name)
    return bool(words) and words[-1] in {"id", "uuid", "guid"}


def _looks_public(path: str) -> bool:
    low = path.lower()
    return any(h in low for h in PUBLIC_HINTS)


def _looks_auth_related(path: str) -> bool:
    low = path.lower()
    return any(h in low for h in AUTH_PATH_HINTS)


def _resolve(doc: dict[str, Any], node: Any) -> Any:
    """Follow a local $ref (#/...) a few hops; anything else is returned unchanged."""
    for _ in range(5):
        if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
            return node
        ref = node["$ref"]
        if not ref.startswith("#/"):
            return {}
        target: Any = doc
        for part in ref[2:].split("/"):
            target = target.get(part.replace("~1", "/").replace("~0", "~")) if isinstance(target, dict) else None
        node = target
    return {}


def _walk_schema(
    doc: dict[str, Any], schema: Any, name: str = "", depth: int = 0, seen: frozenset[int] = frozenset()
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield (dotted property path, schema) for a schema and everything nested in it."""
    schema = _resolve(doc, schema)
    if not isinstance(schema, dict) or depth > MAX_SCHEMA_DEPTH or id(schema) in seen:
        return
    seen = seen | {id(schema)}
    yield name, schema
    for key in ("allOf", "oneOf", "anyOf"):
        for sub in schema.get(key) or []:
            yield from _walk_schema(doc, sub, name, depth + 1, seen)
    props = schema.get("properties")
    if isinstance(props, dict):
        for prop, sub in props.items():
            yield from _walk_schema(doc, sub, f"{name}.{prop}" if name else str(prop), depth + 1, seen)
    if "items" in schema:
        yield from _walk_schema(doc, schema["items"], f"{name}[]", depth + 1, seen)


def _content_schemas(doc: dict[str, Any], container: Any) -> Iterator[Any]:
    """Schemas of an OpenAPI 3 requestBody/response (`content`) or a Swagger 2 response (`schema`)."""
    container = _resolve(doc, container)
    if not isinstance(container, dict):
        return
    if "schema" in container:
        yield container["schema"]
    content = container.get("content")
    if isinstance(content, dict):
        for media in content.values():
            if isinstance(media, dict) and "schema" in media:
                yield media["schema"]


def _request_schemas(doc: dict[str, Any], op: dict[str, Any]) -> Iterator[Any]:
    yield from _content_schemas(doc, op.get("requestBody"))
    for param in op.get("parameters") or []:  # Swagger 2: body parameter
        param = _resolve(doc, param)
        if isinstance(param, dict) and param.get("in") == "body" and "schema" in param:
            yield param["schema"]


def _raw_operations(doc: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any], list[Any]]]:
    """(path, METHOD, operation, path-level parameters) for every operation in the document."""
    for path, item in (doc.get("paths") or {}).items():
        if not isinstance(item, dict) or not isinstance(path, str):
            continue
        shared = item.get("parameters") if isinstance(item.get("parameters"), list) else []
        for method in HTTP_METHODS:
            op = item.get(method)
            if isinstance(op, dict):
                yield path, method.upper(), op, shared


def _path_params(doc: dict[str, Any], path: str, op: dict[str, Any], shared: list[Any]) -> list[str]:
    names = set(re.findall(r"\{([^}/]+)\}", path))
    for p in [*shared, *(op.get("parameters") or [])]:
        p = _resolve(doc, p)
        if isinstance(p, dict) and p.get("in") == "path" and isinstance(p.get("name"), str):
            names.add(p["name"])
    return sorted(names)


def _draft(
    check_id: str, title: str, description: str, severity: Severity, confidence: Confidence,
    owasp: str, remediation: str, *, op: ParsedOperation | None = None, location: str = "",
    discriminator: str = "",
) -> FindingDraft:
    return FindingDraft(
        check_id=check_id,
        title=title,
        description=description,
        severity=severity,
        confidence=confidence,
        owasp_category=owasp,
        remediation=remediation,
        method=op.method if op else None,
        path=op.path if op else None,
        discriminator=discriminator,
        evidence=[EvidenceDraft(label="Specification", note=location)] if location else [],
    )


def _listed(items: list[str]) -> str:
    shown = ", ".join(items[:MAX_LISTED])
    return shown + (f" and {len(items) - MAX_LISTED} more" if len(items) > MAX_LISTED else "")


# --- checks ------------------------------------------------------------------------------------


def check_no_auth(spec: ParsedSpec) -> list[FindingDraft]:
    """Operations (or the whole API) declared without any security requirement."""
    anonymous = [o for o in spec.operations if not o.auth_required]
    if not anonymous:
        return []
    if not spec.security_schemes and len(anonymous) == len(spec.operations):
        return [
            _draft(
                "spec.no_security_scheme",
                "The specification defines no authentication at all",
                "No security scheme is declared and no operation requires authentication. Either the API is "
                "fully public or the specification is incomplete; both deserve a deliberate decision.",
                Severity.high, Confidence.medium, "API2:2023",
                "Declare a security scheme (OAuth 2, bearer JWT or API key) and apply it globally; opt "
                "individual public operations out explicitly.",
                location="components.securitySchemes / securityDefinitions is empty",
            )
        ]
    out = []
    for op in anonymous:
        public = _looks_public(op.path)
        if public:
            severity, confidence = Severity.info, Confidence.low
        elif op.method in MUTATING:
            severity, confidence = Severity.high, Confidence.medium
        else:
            severity, confidence = Severity.medium, Confidence.medium
        out.append(
            _draft(
                "spec.no_auth", f"{op.method} {op.path} requires no authentication",
                "The specification declares no security requirement for this operation"
                + (" (it looks like a public endpoint such as sign-in or health, which may be intended)." if public
                   else ", so anyone could call it. Confirm that is intended and that the server really enforces it."),
                severity, confidence, "API2:2023",
                "Add a security requirement to the operation, or document why it is public.",
                op=op, location=f"paths.{op.path}.{op.method.lower()}.security",
            )
        )
    return out


def check_non_tls(spec: ParsedSpec) -> list[FindingDraft]:
    out = []
    for url in spec.servers:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "http" or host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost"):
            continue
        out.append(
            _draft(
                "spec.non_tls_server", f"Server {url} uses plain HTTP",
                "Traffic to this server is unencrypted, so credentials, tokens and data can be read or "
                "modified in transit.",
                Severity.high if spec.security_schemes else Severity.medium, Confidence.high, "API8:2023",
                "Serve the API over HTTPS only and redirect or reject HTTP.",
                location=f"servers: {url}", discriminator=url,
            )
        )
    return out


def check_sensitive_responses(spec: ParsedSpec) -> list[FindingDraft]:
    doc, out = spec.document, []
    for path, method, op, _ in _raw_operations(doc):
        parsed_op = ParsedOperation(path=path, method=method, auth_required=True)
        hits: dict[str, Severity] = {}
        for code, response in (op.get("responses") or {}).items():
            if not str(code).startswith("2"):
                continue
            for schema in _content_schemas(doc, response):
                for prop_path, _s in _walk_schema(doc, schema):
                    leaf = prop_path.rsplit(".", 1)[-1].removesuffix("[]")
                    words = _words(leaf)
                    pairs = {"".join(p) for p in pairwise(words)} | {"".join(words)}
                    sev = max(
                        [_SENSITIVE_PAIRS[p] for p in pairs if p in _SENSITIVE_PAIRS]
                        + [_SENSITIVE_WORDS[w] for w in words if w in _SENSITIVE_WORDS],
                        key=lambda s: list(Severity).index(s), default=None,
                    )
                    # Returning a token from a sign-in style endpoint is the point of the endpoint.
                    if sev == Severity.medium and _looks_auth_related(path):
                        continue
                    if sev:
                        hits[prop_path] = sev
        if not hits:
            continue
        worst = max(hits.values(), key=lambda s: list(Severity).index(s))
        out.append(
            _draft(
                "spec.sensitive_response", f"{method} {path} response exposes sensitive-looking fields",
                f"The success response schema includes: {_listed(sorted(hits))}. Sensitive values should "
                "not be returned to clients; verify the real response does not contain them.",
                worst, Confidence.medium, "API3:2023",
                "Remove these fields from the response or return only what the caller needs.",
                op=parsed_op, location=f"paths.{path}.{method.lower()}.responses",
            )
        )
    return out


def check_bola_candidates(spec: ParsedSpec) -> list[FindingDraft]:
    """Secured operations addressing an object by id: where object-level authorization must be tested."""
    doc, out = spec.document, []
    secured = {(o.method, o.path): o for o in spec.operations if o.auth_required}
    for path, method, op, shared in _raw_operations(doc):
        parsed_op = secured.get((method, path))
        if parsed_op is None:
            continue
        for param in _path_params(doc, path, op, shared):
            if not _is_id_param(param):
                continue
            out.append(
                _draft(
                    "spec.bola_candidate", f"{method} {path}: object id '{param}' is a BOLA test candidate",
                    f"This authenticated operation selects an object by '{param}'. If the server only checks "
                    "that the caller is logged in, one user could read or change another user's object. This "
                    "is a candidate for testing with two accounts, not a confirmed vulnerability.",
                    Severity.low, Confidence.low, "API1:2023",
                    "Verify the server checks that the caller owns or may access the object on every request.",
                    op=parsed_op, location=f"paths.{path}.{method.lower()}.parameters[{param}]",
                    discriminator=param,
                )
            )
    return out


def _unbounded_inputs(doc: dict[str, Any], schema: Any) -> list[str]:
    found = []
    for prop_path, s in _walk_schema(doc, schema):
        kind = s.get("type")
        if kind == "string" and not any(k in s for k in ("maxLength", "enum", "pattern", "const")):
            if s.get("format") not in _BOUNDED_FORMATS and prop_path:
                found.append(f"{prop_path} (string)")
        elif kind == "array" and "maxItems" not in s and prop_path:
            found.append(f"{prop_path} (array)")
    return found


def check_unbounded_inputs(spec: ParsedSpec) -> list[FindingDraft]:
    """One aggregated finding: request-body strings/arrays with no size limit (resource consumption)."""
    doc, affected = spec.document, []
    for path, method, op, _ in _raw_operations(doc):
        names = [n for schema in _request_schemas(doc, op) for n in _unbounded_inputs(doc, schema)]
        if names:
            affected.append(f"{method} {path} [{_listed(sorted(set(names))[:4])}]")
    if not affected:
        return []
    return [
        _draft(
            "spec.unbounded_inputs", f"{len(affected)} operation(s) accept unbounded strings or arrays",
            f"Request bodies define strings without maxLength or arrays without maxItems, so a client can "
            f"send arbitrarily large values: {_listed(affected)}.",
            Severity.low, Confidence.low, "API4:2023",
            "Set maxLength and maxItems in the schema and enforce them, along with a request size limit.",
            location="requestBody schemas",
        )
    ]


def _documents(op: dict[str, Any], code: str) -> bool:
    keys = {str(k).upper() for k in (op.get("responses") or {})}
    return code in keys or f"{code[0]}XX" in keys or "DEFAULT" in keys


def check_missing_error_responses(spec: ParsedSpec) -> list[FindingDraft]:
    doc, secured = spec.document, {(o.method, o.path) for o in spec.operations if o.auth_required}
    no_401, no_403, any_429 = [], [], False
    for path, method, op, shared in _raw_operations(doc):
        if _documents(op, "429"):
            any_429 = True
        if (method, path) not in secured:
            continue
        if not _documents(op, "401"):
            no_401.append(f"{method} {path}")
        if any(_is_id_param(p) for p in _path_params(doc, path, op, shared)) and not _documents(op, "403"):
            no_403.append(f"{method} {path}")
    out = []
    if no_401:
        out.append(
            _draft(
                "spec.missing_401", f"{len(no_401)} secured operation(s) do not document a 401 response",
                f"Authenticated operations should document how unauthenticated calls are rejected: {_listed(no_401)}.",
                Severity.info, Confidence.low, "API2:2023",
                "Document 401 (and enforce it) for every secured operation.", location="responses",
            )
        )
    if no_403:
        out.append(
            _draft(
                "spec.missing_403", f"{len(no_403)} object-level operation(s) do not document a 403 response",
                f"Operations on a specific object should document access-denied behaviour: {_listed(no_403)}.",
                Severity.info, Confidence.low, "API1:2023",
                "Document 403 or 404 for objects the caller may not access.", location="responses",
            )
        )
    if not any_429:
        out.append(
            _draft(
                "spec.no_rate_limit_documented", "No operation documents rate limiting (429)",
                "No operation defines a 429 response, which suggests rate limiting may not exist or is not "
                "part of the contract. Verify the server throttles clients.",
                Severity.low, Confidence.low, "API4:2023",
                "Apply rate limits and document 429 responses and rate-limit headers.", location="responses",
            )
        )
    return out


CHECKS = (
    check_no_auth,
    check_non_tls,
    check_sensitive_responses,
    check_bola_candidates,
    check_unbounded_inputs,
    check_missing_error_responses,
)


def analyze_spec(spec: ParsedSpec) -> list[FindingDraft]:
    """Run every check. A broken check never takes the others down."""
    drafts: list[FindingDraft] = []
    for check in CHECKS:
        try:
            drafts.extend(check(spec))
        except Exception:
            log.exception("Spec check %s failed", check.__name__)
    return drafts
