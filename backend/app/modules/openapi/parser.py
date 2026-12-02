"""Pure OpenAPI / Swagger parsing: bytes in, structured result out. No DB, no network."""

import json
from dataclasses import dataclass, field
from typing import Any

import yaml

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch")
MAX_OPERATIONS = 5000


class SpecError(ValueError):
    """The document is not a usable OpenAPI 3.x / Swagger 2.0 specification."""


@dataclass(frozen=True)
class ParsedOperation:
    path: str
    method: str  # upper-case
    auth_required: bool
    summary: str | None = None


@dataclass
class ParsedSpec:
    spec_version: str  # e.g. "3.0.3" or "2.0"
    title: str
    version: str
    servers: list[str]
    security_schemes: dict[str, str]  # name -> type (http, apiKey, oauth2, ...)
    operations: list[ParsedOperation]
    skipped: list[str] = field(default_factory=list)
    document: dict[str, Any] = field(default_factory=dict, repr=False)


def load_document(raw: bytes) -> dict[str, Any]:
    """Decode JSON or YAML (JSON is a YAML subset, but try it first: faster and stricter)."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SpecError("File is not valid UTF-8 text") from exc
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise SpecError("File is neither valid JSON nor valid YAML") from exc
    if not isinstance(doc, dict):
        raise SpecError("Specification must be a JSON/YAML object")
    return doc


def _spec_version(doc: dict[str, Any]) -> str:
    if isinstance(doc.get("openapi"), str) and doc["openapi"].startswith("3."):
        return doc["openapi"]
    if str(doc.get("swagger")) == "2.0":
        return "2.0"
    raise SpecError("Not an OpenAPI 3.x or Swagger 2.0 document (missing 'openapi'/'swagger' field)")


def _servers(doc: dict[str, Any], spec_version: str) -> list[str]:
    if spec_version == "2.0":
        host = doc.get("host")
        if not isinstance(host, str) or not host:
            return []
        schemes = doc.get("schemes") or ["https"]
        base = doc.get("basePath") or ""
        return [f"{s}://{host}{base}" for s in schemes if isinstance(s, str)]
    servers = doc.get("servers") or []
    return [s["url"] for s in servers if isinstance(s, dict) and isinstance(s.get("url"), str)]


def _security_schemes(doc: dict[str, Any], spec_version: str) -> dict[str, str]:
    raw = doc.get("securityDefinitions") if spec_version == "2.0" else (doc.get("components") or {}).get("securitySchemes")
    if not isinstance(raw, dict):
        return {}
    return {
        name: str(scheme.get("type", "unknown"))
        for name, scheme in raw.items()
        if isinstance(scheme, dict)
    }


def _requires_auth(security: Any) -> bool:
    """A security list requires auth unless it is empty or contains an empty requirement ({} = anonymous)."""
    if not isinstance(security, list) or not security:
        return False
    return all(isinstance(req, dict) and req for req in security)


def parse_spec(raw: bytes) -> ParsedSpec:
    doc = load_document(raw)
    spec_version = _spec_version(doc)

    paths = doc.get("paths")
    if not isinstance(paths, dict):
        raise SpecError("Specification has no 'paths' object")

    info = doc.get("info") if isinstance(doc.get("info"), dict) else {}
    global_security = doc.get("security")

    operations: list[ParsedOperation] = []
    skipped: list[str] = []
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        if not isinstance(path, str) or not path.startswith("/") or any(c in path for c in "?# "):
            skipped.append(f"invalid path: {path!r}")
            continue
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            # Operation-level `security` (even empty) overrides the global one.
            security = op.get("security", global_security)
            summary = op.get("summary")
            operations.append(
                ParsedOperation(
                    path=path,
                    method=method.upper(),
                    auth_required=_requires_auth(security),
                    summary=summary if isinstance(summary, str) else None,
                )
            )
            if len(operations) > MAX_OPERATIONS:
                raise SpecError(f"Specification has more than {MAX_OPERATIONS} operations")

    if not operations:
        raise SpecError("Specification defines no operations")

    return ParsedSpec(
        spec_version=spec_version,
        title=str(info.get("title") or "Untitled"),
        version=str(info.get("version") or ""),
        servers=_servers(doc, spec_version),
        security_schemes=_security_schemes(doc, spec_version),
        operations=operations,
        skipped=skipped,
        document=doc,
    )
