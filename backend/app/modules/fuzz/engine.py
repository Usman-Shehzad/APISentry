"""Schema-driven fuzzing (Schemathesis) of GET/HEAD operations.

Generates inputs from the imported OpenAPI document and sends them to the registered base URL, looking for two
things only: server errors (5xx) and responses that break the documented schema. This is a bounded robustness
check, not a load test: GET/HEAD only, positive (spec-valid) inputs, one worker, a request rate limit, a cap on
operations, examples and total requests, and a wall-clock budget. External `$ref`s are refused so loading a
spec can never make us fetch a URL.
"""

import time
from dataclasses import dataclass, field
from typing import Any

import schemathesis
from schemathesis import engine
from schemathesis.config import SchemathesisConfig

from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

SAFE_METHODS = {"GET", "HEAD"}
MAX_OPERATIONS = 40
MIN_EXAMPLES, DEFAULT_EXAMPLES, MAX_EXAMPLES = 5, 20, 50
MIN_BUDGET, DEFAULT_BUDGET, MAX_BUDGET = 10, 30, 120  # seconds
MAX_REQUESTS = 600  # absolute ceiling per run
REQUESTS_PER_EXAMPLE = 10  # Schemathesis sends several requests per example (probes, retries, shrinking)
RATE_LIMIT = "10/s"
REQUEST_TIMEOUT = 10
MAX_BODY = 2000
SERVER_ERROR, SCHEMA_VIOLATION = "fuzz.server_error", "fuzz.schema_violation"
_CHECKS = {"not_a_server_error": SERVER_ERROR, "response_schema_conformance": SCHEMA_VIOLATION}


class ExternalRefError(ValueError):
    """The document points at something outside itself."""


@dataclass
class RunResult:
    drafts: list[FindingDraft] = field(default_factory=list)
    operations: int = 0
    requests: int = 0
    stopped: str | None = None  # why it ended early: time budget or request cap
    errors: int = 0  # operations that could not be exercised (invalid schema, connection failures)


def _external_refs(node: Any, depth: int = 0) -> bool:
    if depth > 60:
        return True  # absurdly deep: treat as hostile
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and not ref.startswith("#"):
            return True
        return any(_external_refs(v, depth + 1) for v in node.values())
    if isinstance(node, list):
        return any(_external_refs(v, depth + 1) for v in node)
    return False


def operation_labels(spec: dict) -> list[str]:
    """GET/HEAD operations in the document, in a stable order, capped."""
    labels = [
        f"{method.upper()} {path}"
        for path, item in sorted((spec.get("paths") or {}).items())
        if isinstance(item, dict)
        for method in item
        if method.upper() in SAFE_METHODS
    ]
    return labels[:MAX_OPERATIONS]


def _curl(url: str) -> str:
    return f"curl -i '{url}'"


def _evidence(interaction, label: str, who: str, note: str) -> EvidenceDraft:
    req, resp = interaction.request, interaction.response
    text = (resp.content or b"")[:MAX_BODY].decode("utf-8", "replace") if resp else ""
    return EvidenceDraft(
        label=label, account_context=who, request_method=req.method, request_url=req.uri,
        request_headers=dict(req.headers or {}), response_status=resp.status_code if resp else None,
        response_headers={k: ", ".join(v) if isinstance(v, list) else v for k, v in (resp.headers or {}).items()} if resp else None,
        response_body=text or None, note=note,
    )  # fmt: skip


def _draft(label: str, kind: str, failure, interaction, who: str) -> FindingDraft:
    method, _, path = label.partition(" ")
    status = interaction.response.status_code if interaction.response else None
    url = interaction.request.uri
    repro = f"To reproduce, send the same request ({_curl(url)}) with the same credentials."
    if kind == SERVER_ERROR:
        title = f"{label} returns a server error (HTTP {status}) for valid input"
        desc = (
            f"Schemathesis generated an input that the specification allows and {label} answered HTTP {status}. "
            "A 5xx for spec-valid input usually means an unhandled error, and error pages can leak internals. "
            + repro
        )  # fmt: skip
        sev, owasp = Severity.medium, "API8:2023"
        fix = "Validate input and handle errors so valid or invalid requests get a 4xx or a correct 2xx, never an unhandled 5xx."
    else:
        detail = " ".join((failure.message or "").split())[:300]
        title = f"{label} returns a response that does not match its documented schema"
        desc = f"{detail} The response of {label} breaks the schema in the specification. " + repro
        sev, owasp = Severity.low, "API9:2023"
        fix = "Make the implementation and the specification agree: fix the response or update the documented schema."
    return FindingDraft(
        check_id=kind, title=title, description=desc, severity=sev, confidence=Confidence.medium,
        owasp_category=owasp, remediation=fix, method=method, path=path,
        discriminator=failure.title if kind == SCHEMA_VIOLATION else "",
        evidence=[_evidence(interaction, "Failing request (reproducible)", who, f"Reproduce: {_curl(url)}")],
    )  # fmt: skip


def run(
    spec: dict, base_url: str, *, header: tuple[str, str] | None = None, who: str = "anonymously",
    examples: int = DEFAULT_EXAMPLES, budget: int = DEFAULT_BUDGET,
) -> RunResult:  # fmt: skip
    """Fuzz the GET/HEAD operations of `spec` against `base_url`. Raises ExternalRefError for outside `$ref`s."""
    if _external_refs(spec):
        raise ExternalRefError("The specification has external $ref values, which are not supported")
    examples = max(MIN_EXAMPLES, min(examples, MAX_EXAMPLES))
    budget = max(MIN_BUDGET, min(budget, MAX_BUDGET))
    labels = set(operation_labels(spec))
    result = RunResult(operations=len(labels))
    if not labels:
        return result

    settings: dict[str, Any] = {
        "max-time": budget, "workers": 1, "request-timeout": REQUEST_TIMEOUT,
        "generation": {"max-examples": examples, "database": "none", "mode": "positive", "unique-inputs": True},
        "phases": {"coverage": {"enabled": False}, "stateful": {"enabled": False}},
        "checks": {"enabled": False, **{name: {"enabled": True} for name in _CHECKS}},
    }  # fmt: skip
    if RATE_LIMIT:
        settings["rate-limit"] = RATE_LIMIT
    config = SchemathesisConfig.from_dict(settings)
    schema = schemathesis.openapi.from_dict(spec, config=config)
    schema = schema.include(func=lambda ctx: ctx.operation.label in labels)
    schema.config.update(base_url=base_url, headers={header[0]: header[1]} if header else None)

    request_cap = min(MAX_REQUESTS, len(labels) * examples * REQUESTS_PER_EXAMPLE)
    seen: set[tuple[str, str, str]] = set()
    deadline = time.monotonic() + budget + 5
    for event in engine.from_schema(schema).execute():
        name = type(event).__name__
        if name == "NonFatalError" or name == "FatalError":
            result.errors += 1
        elif name == "ScenarioFinished":
            rec = event.recorder
            result.requests += len(rec.interactions)
            for case_id, checks in rec.checks.items():  # keyed by the case that was sent
                for check in checks:
                    info = check.failure_info
                    kind = _CHECKS.get(check.name)
                    if info is None or kind is None:
                        continue
                    failure = info.failure
                    interaction = rec.interactions.get(case_id)
                    key = (rec.label, kind, failure.title if kind == SCHEMA_VIOLATION else "")
                    if interaction is None or key in seen:
                        continue
                    seen.add(key)
                    result.drafts.append(_draft(rec.label, kind, failure, interaction, who))
        if result.requests >= request_cap:
            result.stopped = "request cap"
            break
        if time.monotonic() > deadline:
            result.stopped = "time budget"
            break
    return result
