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
7. ✅ Authentication testing · 8. ✅ JWT analyzer · 9. **▶ BOLA** · 10. Scan orchestration · 11. Dashboard polish → MVP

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
