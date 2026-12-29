"""OWASP ZAP integration: discovery (spider) and passive analysis of one authorized API.

ZAP runs as a separate daemon that the operator configures (ZAP_URL). We drive it through its REST API: spider the
registered base URL (subtree only, capped children, wall-clock budget), let the passive scanner finish, then read
the alerts for that base URL. **No active scan is ever started**: the spider only issues GET requests and passive
rules only read traffic, so this stays a low-impact check consistent with the other modules.
"""

import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from app.modules.findings.schemas import (
    Confidence,
    EvidenceDraft,
    FindingDraft,
    Severity,
)

SPIDER_MAX_CHILDREN = 50
MAX_ALERTS = 300
MIN_BUDGET, DEFAULT_BUDGET, MAX_BUDGET = 30, 90, 300  # seconds for spider + passive scan together
POLL_SECONDS = 2.0

_SEVERITY = {"high": Severity.high, "medium": Severity.medium, "low": Severity.low, "informational": Severity.info}
_CONFIDENCE = {"high": Confidence.high, "medium": Confidence.medium, "low": Confidence.low}


class ZapError(Exception):
    """ZAP is unreachable, rejected the API key, or answered something unexpected."""


@dataclass
class RunResult:
    drafts: list[FindingDraft] = field(default_factory=list)
    urls_found: int = 0
    alerts: int = 0
    stopped: str | None = None  # "time budget" when the spider or passive scan was cut short


def _get(client: httpx.Client, zap_url: str, path: str, key: str, **params) -> dict:
    try:
        r = client.get(f"{zap_url.rstrip('/')}{path}", params={**params, "apikey": key} if key else params)
        data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ZapError(f"ZAP request failed: {type(exc).__name__}") from None
    if r.status_code != 200 or not isinstance(data, dict):
        raise ZapError(str(data.get("code", r.status_code)) if isinstance(data, dict) else f"HTTP {r.status_code}")
    return data


def in_scope(url: str, base_url: str) -> bool:
    u, b = urlsplit(url), urlsplit(base_url)
    if (u.scheme, u.netloc.lower()) != (b.scheme, b.netloc.lower()):
        return False
    prefix = b.path.rstrip("/")
    return not prefix or u.path == prefix or u.path.startswith(prefix + "/")


def to_drafts(alerts: list[dict], base_url: str) -> list[FindingDraft]:
    seen: set[tuple] = set()
    drafts = []
    for a in alerts:
        url = str(a.get("url") or "")
        risk = str(a.get("risk", "")).lower()
        if risk not in _SEVERITY or str(a.get("confidence", "")).lower() == "false positive" or not in_scope(url, base_url):
            continue
        plugin, param, method = str(a.get("pluginId", "")), str(a.get("param") or ""), str(a.get("method") or "GET").upper()
        path = urlsplit(url).path or "/"
        key = (plugin, method, path, param)
        if key in seen:
            continue
        seen.add(key)
        name = str(a.get("alert") or a.get("name") or f"ZAP alert {plugin}")
        details = [str(a["description"]).strip()] if a.get("description") else []
        if param:
            details.append(f"Parameter: {param}")
        if a.get("cweid") not in (None, "", "-1", "0"):
            details.append(f"CWE-{a['cweid']}")
        note = " | ".join(x for x in (f"Matched: {a.get('evidence')}" if a.get("evidence") else "", str(a.get("other") or "")) if x)
        drafts.append(
            FindingDraft(
                check_id=f"zap.{plugin}"[:80],
                title=f"{name} (ZAP)"[:300],
                description="\n".join(details) or name,
                severity=_SEVERITY[risk],
                confidence=_CONFIDENCE.get(str(a.get("confidence", "")).lower(), Confidence.medium),
                remediation=str(a["solution"]).strip() if a.get("solution") else None,
                owasp_category="API8:2023",
                method=method,
                path=path[:500],
                discriminator=param,
                evidence=[EvidenceDraft(label="ZAP passive scan", account_context="ZAP spider", request_method=method,
                                        request_url=url[:2000], note=note[:1000] or None)],
            )
        )
    return drafts


def run(
    client: httpx.Client, zap_url: str, api_key: str, base_url: str, *, budget: int = DEFAULT_BUDGET,
    sleep=time.sleep, clock=time.monotonic,
) -> RunResult:  # fmt: skip
    """Raises ZapError. `sleep`/`clock` are injectable so tests do not wait."""
    budget = max(MIN_BUDGET, min(budget, MAX_BUDGET))
    deadline = clock() + budget
    result = RunResult()

    def call(path, **params):
        return _get(client, zap_url, path, api_key, **params)

    started = call("/JSON/spider/action/scan/", url=base_url, maxChildren=SPIDER_MAX_CHILDREN, recurse="true", subtreeOnly="true")
    scan_id = str(started.get("scan", ""))
    if not scan_id:
        raise ZapError("ZAP did not start the spider")
    while True:
        if int(call("/JSON/spider/view/status/", scanId=scan_id).get("status", 0)) >= 100:
            break
        if clock() >= deadline:
            call("/JSON/spider/action/stop/", scanId=scan_id)
            result.stopped = "time budget"
            break
        sleep(POLL_SECONDS)
    while int(call("/JSON/pscan/view/recordsToScan/").get("recordsToScan", 0)) > 0:
        if clock() >= deadline:
            result.stopped = "time budget"
            break
        sleep(POLL_SECONDS)

    try:
        result.urls_found = len(call("/JSON/spider/view/results/", scanId=scan_id).get("results", []))
    except ZapError:
        pass  # a count for the summary only
    alerts = call("/JSON/core/view/alerts/", baseurl=base_url, start=0, count=MAX_ALERTS).get("alerts", [])
    result.alerts = len(alerts)
    result.drafts = to_drafts(alerts, base_url)
    return result
