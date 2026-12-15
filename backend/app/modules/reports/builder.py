"""Turns findings into a report: scoring, OWASP grouping and the HTML document."""

from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

SEVERITIES = ("critical", "high", "medium", "low", "info")
_WEIGHT = {"critical": 25, "high": 10, "medium": 4, "low": 1, "info": 0}
MAX_EVIDENCE = 3  # evidence pairs shown per finding
BODY_LIMIT = 1500  # characters of a request/response body shown

OWASP_NAMES = {
    "API1": "Broken Object Level Authorization",
    "API2": "Broken Authentication",
    "API3": "Broken Object Property Level Authorization",
    "API4": "Unrestricted Resource Consumption",
    "API5": "Broken Function Level Authorization",
    "API6": "Unrestricted Access to Sensitive Business Flows",
    "API7": "Server Side Request Forgery",
    "API8": "Security Misconfiguration",
    "API9": "Improper Inventory Management",
    "API10": "Unsafe Consumption of APIs",
}

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


def risk_score(counts: dict[str, int]) -> int:
    """0-100, saturating: a single critical already reads as serious."""
    return min(100, sum(_WEIGHT[s] * counts.get(s, 0) for s in SEVERITIES))


def risk_label(score: int) -> str:
    return "Critical" if score >= 75 else "High" if score >= 40 else "Moderate" if score >= 15 else "Low"


def _owasp_key(category: str | None) -> str:
    return (category or "").split(":")[0] or "Other"


def _sort_key(key: str) -> tuple[int, str]:
    digits = key[3:]
    return (int(digits), key) if key.startswith("API") and digits.isdigit() else (99, key)


def group_by_owasp(findings: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for f in findings:
        groups.setdefault(_owasp_key(f["owasp_category"]), []).append(f)
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    return [
        {
            "key": key,
            "name": OWASP_NAMES.get(key, "Other checks"),
            "findings": sorted(groups[key], key=lambda f: (rank.get(f["severity"], 9), f["title"])),
        }
        for key in sorted(groups, key=_sort_key)
    ]


def _clip(text: str | None) -> str | None:
    if text and len(text) > BODY_LIMIT:
        return text[:BODY_LIMIT] + f"\n… ({len(text) - BODY_LIMIT} more characters not shown)"
    return text


def finding_view(f, api_name: str) -> dict:
    """A plain dict for the template. Evidence is already redacted when stored."""
    return {
        "id": f.id,
        "title": f.title,
        "severity": f.severity,
        "confidence": f.confidence,
        "status": f.status,
        "owasp_category": f.owasp_category,
        "api_name": api_name,
        "method": f.method,
        "path": f.path,
        "description": f.description,
        "remediation": f.remediation,
        "first_seen_at": f.first_seen_at,
        "regressed": f.regression_count > 0 and f.status != "fixed",
        "evidence": [
            {
                "label": e.label,
                "account": e.account_context,
                "request": f"{e.request_method or ''} {e.request_url or ''}".strip(),
                "request_body": _clip(e.request_body),
                "status": e.response_status,
                "response_body": _clip(e.response_body),
                "note": e.note,
            }
            for e in f.evidence[:MAX_EVIDENCE]
        ],
        "evidence_total": len(f.evidence),
    }


def render(*, title: str, scope_label: str, findings: list[dict], resolved: list[dict], changes: dict | None,
           since: datetime | None, generated_at: datetime | None = None) -> tuple[str, dict]:  # fmt: skip
    """Returns (html, summary). `findings` are unresolved ones; `resolved` is shown only when requested."""
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES}
    score = risk_score(counts)
    summary = {
        "risk_score": score,
        "risk_label": risk_label(score),
        "unresolved": len(findings),
        "resolved": len(resolved),
        "by_severity": counts,
        "regressed": sum(1 for f in findings if f["regressed"]),
    }
    html = _env.get_template("report.html").render(
        title=title,
        scope_label=scope_label,
        summary=summary,
        severities=SEVERITIES,
        top=[f for f in sorted(findings, key=lambda f: SEVERITIES.index(f["severity"]))][:5],
        groups=group_by_owasp(findings),
        resolved=resolved,
        changes=changes,
        since=since,
        generated_at=generated_at or datetime.now(UTC),
    )
    return html, summary
