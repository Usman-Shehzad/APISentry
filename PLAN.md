# APISentry — Development Plan

API security assessment & continuous testing framework.

**Approach:** Hybrid — custom engines for BOLA, JWT, auth and authorization testing; ZAP and Schemathesis integrated later for broader coverage.
**Depth:** MVP first, built incrementally (one step at a time, each step runnable and tested before the next).

> Use only on systems you own or are explicitly authorized to test. BOLA tests use disposable test accounts and seeded data, never real customer records. Automated results are *suspected* findings until the response and access-control context are validated.

---

## 0. Product model: multi-tenant SaaS

APISentry is a SaaS platform: many customers (organizations) use one deployment, and **one organization must never see another's data.**

- **Accounts:** email + password sign-up/login (hashed passwords, short-lived access JWT + refresh), logout, password change.
- **Organizations (workspaces):** every user belongs to one or more organizations; every resource (API, endpoint, spec, finding, scan, test account) carries `organization_id` and is filtered by it in the service layer.
- **Roles:** `owner`, `admin`, `analyst`, `viewer` (viewers read-only; only analysts and above can run scans or triage findings; only admins and owners manage members).
- **Invitations:** invite teammates by email token (✅ shared as a link for now; email delivery comes with the notifications work).
- **Audit log:** who did what and when (API registered, authorization granted, scan launched, finding triaged).
- **Plans & limits (later):** per-organization quotas (APIs, scans per month) enforced in one place; billing integration after MVP.
- **Test-account secrets:** credentials for BOLA test users are stored encrypted per organization, never returned by the API.
- **Safety stays per tenant:** the "authorized to test" attestation records *which user* made it and when.

Because tenancy touches every table, it is built **right after the findings foundation and before more features** (see Module order below).

### Module order (current)
1. ✅ Inventory (APIs, endpoints, summary, migrations)
2. ✅ OpenAPI import (file upload, URL with SSRF guard)
3. ✅ Findings & evidence (models, redaction, API, UI)
4. **✅ SaaS foundation:** ✅ 4.1 users + auth · ✅ 4.2 organizations, memberships, roles · ✅ 4.3 scope all data by organization (+ role gates, authorization attribution) · ✅ 4.4 login/signup UI + org switcher (built alongside 4.1–4.2) · ✅ 4.5 invitations · ✅ 4.6 audit log
5. ✅ Spec analyzer (writes findings: auth, TLS, sensitive data, BOLA candidates, unbounded inputs, error docs)
6. ✅ Security lab (crAPI, `lab/`, see docs/lab.md)
7. ✅ Authentication testing · 8. ✅ JWT analyzer · 9. ✅ BOLA · 10. ✅ Scan orchestration · 11. ✅ Dashboard polish (retest, evidence viewer, quick scan) → MVP **v0.1.0**
12. ✅ Background scans (job queue, live progress)
13. ✅ Scheduled scans + regression tracking (cron per API, run-to-run diff, regressed markers, trend)
14. ✅ Reports (HTML + PDF)
15. ✅ Authorization matrix (function-level access, API5; GET/HEAD only)
16. ✅ Notifications (email, Slack, signed webhooks)
17. ✅ Rate-limit testing (API4)
18. ✅ Sensitive data in live responses (API3)
19. ✅ Schema-based fuzzing (Schemathesis)
20. ✅ OWASP API Top 10 coverage view
21. ✅ Attack-surface map
22. ✅ Hardening and release (v1.0.0): security headers, docs hidden in prod, CI, operations guide
23. ✅ OWASP ZAP integration (spider + passive scan)

---

## 1. Architecture

| Component | Responsibility |
|---|---|
| Next.js Frontend | API inventory, scan config, findings, reports |
| FastAPI Backend | Auth, API management, scan orchestration |
| Discovery Engine | Endpoint discovery (OpenAPI, crawling, ZAP) |
| Specification Analyzer | OpenAPI security analysis |
| Security Test Engine | BOLA, JWT, auth, rate-limit tests |
| Monitoring Engine | Scheduled regression scans |
| Storage | PostgreSQL: findings, evidence, audit logs, reports |

## 2. Stack

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI, SQLAlchemy + Alembic
- **DB:** PostgreSQL (SQLite acceptable for the very first steps)
- **Queue:** Celery + Redis (introduced in Phase 3, not before)
- **Testing libs:** HTTPX, PyJWT, Schemathesis, OWASP ZAP
- **Reporting:** Python, HTML → PDF
- **Deploy:** Docker, Docker Compose
- **Test lab:** OWASP crAPI (primary BOLA target), Juice Shop (secondary)

## 3. Repository layout (target)

```
APISentry/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/          # config, db, security
│   │   ├── models/        # SQLAlchemy models
│   │   ├── schemas/       # Pydantic schemas
│   │   ├── api/           # routers
│   │   ├── services/      # business logic
│   │   └── engines/
│   │       ├── spec_analyzer/
│   │       ├── auth_tester/
│   │       ├── jwt_analyzer/
│   │       ├── bola/
│   │       └── common/    # HTTP client, evidence capture
│   ├── tests/
│   └── pyproject.toml
├── frontend/              # Next.js + TS + Tailwind
├── lab/                   # docker-compose for crAPI / vulnerable targets
├── docs/
├── docker-compose.yml
└── PLAN.md
```

## 4. MVP (build these five first)

- [ ] 1. API registration and inventory
- [ ] 2. OpenAPI specification analyzer
- [ ] 3. Authentication and JWT testing
- [ ] 4. BOLA testing with two controlled users
- [ ] 5. Findings dashboard with request/response evidence

---

## 5. Step-by-step build order

Each step ends with a **Done when** check. We do not start the next step until it passes.

### Step 0 — Project setup
- Git hygiene: `.gitignore`, `.env.example`, license, README skeleton
- Backend skeleton: FastAPI app, `/health`, config via env, pytest wired up
- Frontend skeleton: Next.js + TS + Tailwind, one placeholder page
- **Done when:** `GET /health` returns 200 under pytest and the frontend dev server renders.

### Step 1 — Security lab (target to test against)
- `lab/docker-compose.yml` running OWASP crAPI
- Document how to start it and create two test users (User A, User B) with seeded data
- **Done when:** crAPI is reachable locally and two users can log in.
- *Why early:* every later engine needs a real target to prove it works.

### Step 2 — API registration & inventory (MVP 1)
- Models: `Api` (name, base_url, environment, auth type), `Endpoint` (path, method, auth_required, source)
- CRUD endpoints for APIs; endpoint list per API
- Simple scope guard: scans only allowed against registered APIs, with an explicit "I am authorized to test this" flag
- **Done when:** register crAPI via API call and see it stored.

### Step 3 — OpenAPI import & endpoint extraction (MVP 1/2)
- Import by file upload or URL (OpenAPI 3.x / Swagger 2.0)
- Extract paths, methods, parameters, security schemes, request/response schemas
- Persist as `Endpoint` rows with spec status (`documented` / `undocumented`)
- **Done when:** importing crAPI's spec yields a complete endpoint inventory.

### Step 4 — Specification analyzer (MVP 2)
Static checks, no network traffic:
- Missing/empty `security` on operations; global vs operation-level security
- HTTP (non-TLS) servers
- Unconstrained schemas (no `maxLength`, `maxItems`, unbounded strings/arrays)
- Sensitive-looking fields in responses (password, token, ssn, etc.)
- Object-ID path parameters (BOLA candidates, e.g. `/users/{id}/orders`)
- Missing 401/403/429 response definitions
- **Done when:** analyzer emits structured findings, with unit tests on fixture specs.

### Step 5 — Findings model + evidence capture (foundation for 6–8)
- `Finding`: title, severity, category, OWASP API Top 10 mapping, endpoint, status (`open`, `confirmed`, `false_positive`, `fixed`), confidence
- `Evidence`: request, response (headers/body, redacted secrets), test account context, timestamp
- Shared HTTPX client that records every request/response pair automatically
- **Done when:** a finding can be created with attached evidence and read back via API.

### Step 6 — Authentication testing (MVP 3a)
- Call each endpoint with no token, malformed token, expired token; flag endpoints that succeed
- Compare against spec's declared `security`
- **Done when:** unauthenticated access to a protected crAPI endpoint is flagged with evidence.

### Step 7 — JWT analyzer (MVP 3b)
- Decode without trusting: `alg`, `typ`, `kid`, claims (`exp`, `iat`, `nbf`, `iss`, `aud`, `sub`)
- Checks: `alg: none` accepted, weak/HS-vs-RS confusion, missing/long expiry, sensitive data in claims, signature actually validated (tamper payload → server must reject)
- Tamper tests run only against registered, authorized targets
- **Done when:** analyzer reports on a real crAPI token and tamper tests behave correctly.

### Step 8 — BOLA testing (MVP 4) — the flagship feature
1. Store two test identities per API (User A, User B) with credentials/tokens
2. As A, fetch A's own object → **baseline**
3. As B, request A's object
4. Compare to baseline (status code, body similarity, key-field match)
5. Flag **suspected BOLA** if B receives A's data; record both request/response pairs and account context
- Candidate selection from Step 4 (object-ID path params)
- Verdict tiers: `confirmed-likely` / `needs-review` — never claim certainty without validation
- **Done when:** crAPI's known BOLA is detected with reproducible evidence.

### Step 9 — Scan orchestration
- `Scan` + `ScanRun` models, selectable test modules, status/progress
- Run synchronously/background task first; Celery comes in Phase 3
- **Done when:** one API call launches spec + auth + JWT + BOLA and stores all findings.

### Step 10 — Findings dashboard (MVP 5)
- Next.js pages: Overview, API Inventory, Scan Launcher, Findings list/detail (with request/response viewer), JWT view
- Finding triage: confirm / false positive / retest
- **Done when:** the full MVP flow works from the UI against crAPI.

**→ MVP complete. Tag `v0.1.0`.**

---

## 6. Post-MVP phases

### Post-MVP module plan (current)

Same working method as the MVP: each feature is backend → tests → frontend → commit, one module at a time.
Every module that sends traffic keeps the existing safety rules: authorized APIs only, GET/HEAD unless stated,
hard caps on volume, everything audited. Module 11 (dashboard polish, live crAPI run, tag `v0.1.0`) comes first.

#### Module 12 — Background scans
*Goal: scans run in a worker, not inside the web request, with live progress.*
- 12.1 Redis + Celery worker added to `docker-compose.yml` and the dev setup (as planned for Phase 3)
- 12.2 `ScanRun` gains `queued` / `running` states, per-module progress, `cancel_requested`
- 12.3 Launch enqueues and returns immediately; the worker runs each module and updates progress
- 12.4 Cancel a running scan; stuck-scan timeout; a worker restart never leaves a scan "running" forever
- 12.5 UI: progress bar per module, auto-refresh, cancel button
- **Done when:** launching a scan returns at once, progress updates live, and a killed worker leaves the scan marked failed.

#### Module 13 — Scheduled scans + regression tracking
*Goal: continuous testing.*
- 13.1 `ScanSchedule` per API: frequency (daily / weekly / cron), modules, enabled flag, next run time
- 13.2 Celery beat ticks every minute and enqueues due schedules (one run at a time per API)
- 13.3 Regression diff stored on each run versus the previous one: **new**, **resolved**, **regressed** (was fixed, came back), **still open**
- 13.4 Findings get a "first seen in run" / "regressed" marker; trend data per API
- 13.5 UI: schedule editor on the Scan tab, run-to-run diff view, trend chart (open findings over time) on the Overview
- **Done when:** a weekly schedule runs on its own and the second run correctly lists what is new, resolved and regressed.

#### Module 14 — Reports (HTML + PDF)
*Goal: something to hand to management or auditors.*
- 14.1 Report builder: per API or whole organization, chosen time range or a specific scan run
- 14.2 Executive summary (risk score, counts by severity, trend) + technical section grouped by **OWASP API Top 10** with evidence (already redacted)
- 14.3 HTML via Jinja2 templates; PDF via WeasyPrint (added to the backend Docker image)
- 14.4 Stored reports with download links; audited; viewers may download, analysts may generate
- 14.5 UI: Reports page (generate, list, download)
- **Done when:** a PDF for crAPI lists the BOLA and auth findings under API1 / API2 with their evidence.

#### Module 15 — Authorization matrix (function-level access, API5)
*Goal: can a normal user call admin-only functions?*
- 15.1 Test identities get a **role** (e.g. `admin`, `user`); endpoints get an **expected minimum role** (set by hand or suggested from paths like `/admin/*`)
- 15.2 Engine calls each endpoint as each identity and builds an allow / deny **matrix**
- 15.3 Finding when a lower role gets 2xx on an endpoint marked for a higher role (OWASP **API5**); verdict tiers like BOLA
- 15.4 GET/HEAD only by default; mutating methods only with an explicit per-API opt-in, intended for lab targets
- 15.5 UI: matrix view (endpoints × identities, green/red cells), role assignment; added as a scan module
- **Done when:** on crAPI, a regular user reaching an admin-only endpoint is flagged with both identities' evidence.

#### Module 16 — Notifications
*Goal: alert the team instead of watching the dashboard.*
- 16.1 Channels per organization: **email** (SMTP), **Slack** incoming webhook, generic **webhook** (HMAC-signed payload)
- 16.2 Rules: severity threshold, which APIs, events (new finding, regression, scan failed)
- 16.3 Sent after a scan finishes, as a background job, with retries; SSRF guard on webhook URLs; secrets stored encrypted
- 16.4 UI: Notifications settings (admin+), "send test" button, delivery log
- **Done when:** a scheduled scan that finds a new critical finding posts one Slack message and one email.

#### Module 17 — Rate-limit testing (API4)
*Goal: check that the API throttles callers.*
- 17.1 Pick one safe GET endpoint (optionally as a test identity); send a short, **hard-capped** burst (e.g. 30 requests over ~5 s, configurable but never above a fixed maximum)
- 17.2 Pass when a 429 / `Retry-After` / rate-limit headers appear; finding when all succeed (OWASP **API4**)
- 17.3 Stops early on 429 or errors; added as a scan module (off by default)
- **Done when:** a mock without throttling is flagged and one with a 429 after N requests passes.

#### Module 18 — Sensitive data in live responses (API3)
*Goal: find secrets and personal data the API really returns, not just what the spec declares.*
- 18.1 Detectors: JWTs, API keys / cloud keys, private keys, card numbers (Luhn-checked), emails, phone numbers, password-like fields
- 18.2 Scans responses already captured by the auth / BOLA engines plus a capped crawl of safe GET endpoints as a test identity
- 18.3 Finding per endpoint with the field names and data types found; **values are masked** in evidence
- 18.4 Added as a scan module
- **Done when:** a crAPI response that leaks another user's email and phone is reported with masked evidence.

#### Module 19 — Schema-based fuzzing (Schemathesis) ✅
*Goal: generate many inputs from the OpenAPI spec to find crashes and validation gaps.*
- 19.1 Run Schemathesis as a library against the stored spec and the authorized base URL
- 19.2 **Read-only by default** (GET/HEAD); capped examples per operation and total time budget
- 19.3 Findings for 5xx responses and responses that violate the documented schema, with the failing request as evidence
- 19.4 Added as a scan module (off by default)
- **Done when:** a mock endpoint that returns 500 on an edge-case input is reported with a reproducible request.

#### Module 20 — OWASP API Top 10 coverage ✅
*Goal: show which of the ten categories are checked, whether the checks have run, and what is still open.*
- 20.1 `GET /coverage[?api_id=]`: per category the scan modules that cover it, which completed OK, APIs tested, unresolved findings by severity
- 20.2 State per category: open findings / checked, nothing open / not run yet / no automated check (API6, API7, API10)
- 20.3 "OWASP Coverage" page with an API scope selector
- **Done when:** a category with no completed module reads "not run yet", never "clear".

#### Module 21 — Attack-surface map ✅
- 21.1 `GET /apis/{id}/surface`: endpoints grouped by resource with auth, minimum role, documented or not, open findings and worst severity, plus totals
- 21.2 "Attack surface" tab on the API detail page (severity-edged cards per resource group)
- **Done when:** unauthenticated, undocumented and finding-bearing endpoints stand out per resource; resolved findings are ignored.

#### Module 23 — OWASP ZAP integration ✅
- 23.1 Optional ZAP daemon (`docker compose --profile zap`, never published); backend talks to its REST API (`ZAP_URL`, `ZAP_API_KEY`)
- 23.2 Spider the registered base URL (subtree only, capped children, time budget) and import passive-scan alerts in scope as findings (API8)
- 23.3 **No active scan**; scan module `zap`, off by default; skipped when ZAP is not configured
- **Done when:** alerts for the API are imported once with ZAP's solution text, alerts outside the base URL are dropped, and the spider is stopped when the budget runs out.

### Phase 3 — Advanced testing
- Rate-limit testing (controlled, capped bursts)
- Sensitive data detection in responses (patterns + schema)
- Schemathesis integration (schema-driven fuzzing)
- OWASP ZAP integration (discovery + passive/active scan via API)
- Celery + Redis for async scans
- OWASP API Security Top 10 (2023) mapping engine

### Phase 4 — Professionalization
- Scheduled monitoring (Celery beat / APScheduler)
- Historical comparison: new / resolved / regressed findings
- HTML + PDF reports (executive summary + technical)
- Full Docker Compose deployment
- Documentation and demo lab walkthrough

### Stand-out extras (after MVP)
- Authorization matrix across roles/users
- Intelligent test generation from OpenAPI schemas
- API attack-surface graph
- Regression detection for previously fixed issues
- False-positive management workflow and retest

## 7. OWASP API Security Top 10 (2023) mapping targets

| ID | Category | Covered by |
|---|---|---|
| API1 | Broken Object Level Authorization | BOLA engine |
| API2 | Broken Authentication | Auth tester, JWT analyzer |
| API3 | Broken Object Property Level Authorization | Sensitive data detection, spec analyzer |
| API4 | Unrestricted Resource Consumption | Rate-limit tester, spec analyzer |
| API5 | Broken Function Level Authorization | Authorization matrix |
| API8 | Security Misconfiguration | Spec analyzer, ZAP |
| API9 | Improper Inventory Management | Discovery, undocumented endpoints |

## 8. Engineering rules

- Every engine is a pure, testable module: input = endpoint + context, output = findings + evidence.
- Every finding carries reproducible evidence (request, response, account context).
- Redact secrets in stored evidence; log all scans to an audit trail.
- Scans refuse unregistered or non-authorized targets.
- Tests per step; no step is "done" without them.
- Small commits, one step per branch/PR.

## 9. Timeline (approximate)

| Phase | Weeks |
|---|---|
| Steps 0–4 (foundation, lab, inventory, spec analysis) | 1–3 |
| Steps 5–8 (evidence, auth, JWT, BOLA) | 4–6 |
| Steps 9–10 (orchestration, dashboard) → **MVP** | 7–8 |
| Phase 3 | 9–11 |
| Phase 4 | 12+ |
