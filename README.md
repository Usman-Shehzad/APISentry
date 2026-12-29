# APISentry

API security assessment and continuous testing framework. See [PLAN.md](PLAN.md) for the roadmap.

> Use only on systems you own or are explicitly authorized to test.

## Run locally

**Backend** (FastAPI, port 7001)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # points at local PostgreSQL (see "Database" below)
alembic upgrade head          # create / update the database schema
uvicorn app.main:app --reload --port 7001
```

**Frontend** (Next.js, port 7000)

```bash
cd frontend
pnpm install
pnpm dev                      # runs on :7000 and proxies /api/* to :7001
```

**Tests:** `cd backend && pytest -q`

## Database migrations

Schema changes go through Alembic (`backend/migrations/`).

```bash
alembic revision --autogenerate -m "describe change"   # after editing models
alembic upgrade head
```

## Database

PostgreSQL is the default (`postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel`). Start one with
Docker (`docker compose up -d db`) or natively:

```bash
sudo apt install postgresql                      # Debian/Ubuntu
sudo -u postgres psql -c "CREATE USER sentinel WITH PASSWORD 'sentinel';"
sudo -u postgres psql -c "CREATE DATABASE sentinel OWNER sentinel;"
```

Then run `alembic upgrade head`. On startup the backend creates a default platform administrator from `backend/.env`
(`SUPERADMIN_EMAIL` / `SUPERADMIN_PASSWORD`, default `admin@example.com` / `Admin@12345678` in dev). Change them before deploying: outside dev the default password is rejected. Existing accounts are never overwritten. Set `DATABASE_URL` in `backend/.env` to point elsewhere. The test suite
always uses an in-memory SQLite database, so tests need no server.

## Try it on a sample API

[docs/test-targets.md](docs/test-targets.md) lists live public demo APIs and other open-source vulnerable apps to try, with the
results APISentry produced on them.

[docs/sample-api.md](docs/sample-api.md) walks through registering the OWASP crAPI lab, with its OpenAPI spec in
`docs/samples/`, and lists the findings each module should produce.

## Running the whole stack with Docker

No local Python or Node setup needed — this builds Postgres, the backend and the frontend and wires
them together.

```bash
docker compose up -d --build
```

- Frontend: http://localhost:7000
- Backend (OpenAPI docs): http://localhost:7001/docs
- Sign in with the default superadmin: `admin@example.com` / `Admin@12345678`

The frontend proxies `/api/*` to the backend using a URL that Next.js bakes in **at build time**
(`BACKEND_URL` build arg, default `http://backend:7001`, the compose service name). If you ever change it, rebuild
the frontend image: `docker compose up -d --build frontend`.

The first build downloads base images and installs dependencies, so it takes a few minutes; later
runs are fast. The backend container runs `alembic upgrade head` automatically every time it starts,
so the schema is always current. Logs: `docker compose logs -f backend frontend`. Stop everything
with `docker compose down` (add `-v` to also delete the database volume).

To run only Postgres in Docker while developing the backend/frontend natively, use `docker compose up -d db`
instead (see "Database" above).

### Deploying

The compose file as checked in is a **local/dev stack**: `ENVIRONMENT=dev` keeps the refresh-token
cookie usable over plain HTTP, and the superadmin password is the public default from this README.
Before putting it anywhere reachable by anyone else:

1. Put a real reverse proxy with TLS (nginx, Caddy, Traefik, your cloud load balancer) in front of
   the frontend container; browsers only send `Secure` cookies over HTTPS.
2. Create a `.env` file next to `docker-compose.yml` (git-ignored; Compose reads it automatically):

   ```
   ENVIRONMENT=prod
   SECRET_KEY=<python3 -c "import secrets; print(secrets.token_urlsafe(48))">
   POSTGRES_PASSWORD=<a long random password>
   SUPERADMIN_PASSWORD=<12+ characters, unique>
   ```

   The backend, worker and scheduler all read these, and the app refuses to start in `prod` with the dev
   defaults. `SECRET_KEY` also encrypts stored test-identity credentials and notification URLs, so changing it
   later means re-entering those.
3. `POSTGRES_PASSWORD` only takes effect when the database volume is first created. On an existing install either
   run `docker compose exec db psql -U sentinel -c "ALTER USER sentinel PASSWORD '<new>'"` first, or start fresh
   with `docker compose down -v` (this deletes the data). Postgres is published on `127.0.0.1:5432` only.
4. Backups, upgrades and a production checklist are in [docs/operations.md](docs/operations.md).
5. Keep `backend/.env` and any `.env` passed to Docker out of git (already git-ignored) and out of
   the built image (`.dockerignore` already excludes it).

## Background scans (worker)

Scans can run in a background worker so launching one returns immediately and progress updates live
(queued → running → done, with a cancel button). This is controlled by `SCAN_EXECUTOR`:

| Value | Behaviour |
|---|---|
| `inline` (default) | the scan runs inside the web request. No Redis needed: fine for local development |
| `celery` | the scan is queued in Redis and run by a worker. This is what `docker compose` uses |

With Docker nothing extra is needed: `docker compose up -d --build` starts Redis, the backend and a `worker`.

To try it without Docker, start Redis and the worker yourself:

```bash
docker run -d --name apisentry-redis -p 6379:6379 redis:7-alpine
cd backend && source .venv/bin/activate
export SCAN_EXECUTOR=celery CELERY_BROKER_URL=redis://localhost:6379/0
uvicorn app.main:app --port 7001 &                      # the API
celery -A app.worker worker --loglevel=info             # the worker
```

Safety nets: a scan whose worker died is abandoned after `SCAN_STALE_MINUTES` (default 15) so nothing stays
"running" forever; a single scan is stopped after `SCAN_TIME_LIMIT_SECONDS` (default 30 minutes); if Redis is
unreachable the launch fails at once with a 503 and the scan is recorded as failed.

### Scheduled scans

Each API can have one recurring scan (API → Scan tab → *Scheduled scans*; daily, weekly or a custom cron, in UTC).
It needs the `worker` **and** the `scheduler` service (celery beat), both started by `docker compose up`. Without
Docker, run beat next to the worker: `celery -A app.worker beat --loglevel=info`. The inline executor has no
scheduler. Schedules cannot fire more often than `SCHEDULE_MIN_INTERVAL_MINUTES` (default 15); if the API already
has a scan running the tick is skipped, and after downtime you get one catch-up scan, not a burst.

Every finished scan stores what changed since the last one (new, resolved, regressed, still open). A finding that was
marked fixed and is detected again is reopened and flagged *regressed*.

### Reports

Reports page → pick an API (or all), optionally a "seen since" date, and generate. Each report has an executive
summary (risk score, counts by severity, latest scan changes) and the findings grouped by OWASP API Top 10 with
their (already redacted) evidence. Download as PDF or HTML; analysts and above generate and delete, viewers download.
PDFs are rendered with WeasyPrint, which needs the Pango system libraries; the Docker image installs them. If they are
missing the PDF download returns 503 and the HTML still works.

### Access matrix (function-level authorization)

API detail → *Access matrix*. Give each test identity its real role (`user`, `manager`, `admin`, set on the BOLA tab)
and mark which endpoints need which minimum role (or use *Suggest from paths* for `/admin/...`). *Run access test*
calls each marked endpoint as every identity and fills a grid: green = allowed, red = allowed although the role is
too low (an OWASP API5 finding with both identities' evidence), grey = denied. It is also a scan module (`authz`).
Only `GET`/`HEAD` endpoints are called; endpoints that change data are listed as "not tested".

### Notifications

Notifications page (admins) → add an **email**, **Slack** or **webhook** channel, pick the minimum severity, the
events (new finding, regression, scan failed) and optionally which APIs; use *Send test* to check it. One message is
sent per channel per finished scan, with titles and severities only (no evidence). Email needs `SMTP_HOST` etc. (set
them in the environment before `docker compose up`). Webhook URLs must be public `https`; each request carries
`X-APISentry-Timestamp` and `X-APISentry-Signature: sha256=HMAC(secret, "<timestamp>." + body)`. With the worker,
failed deliveries are retried (3 attempts); without it there is a single attempt.

### Rate-limit check

API detail → *Security tests* → *Rate limiting*. Pick a GET/HEAD endpoint (optionally send as a test identity). The
burst is sequential, 10-50 requests over about 5 seconds, and stops at the first 429, `Retry-After` or rate-limit
header, or at any non-2xx answer (reported as inconclusive). If every request succeeds you get a low-confidence API4
finding. One burst per API every `RATE_LIMIT_COOLDOWN_SECONDS` (default 30). As a scan module it is off by default
and reuses the endpoint you chose. Only run it against APIs you are allowed to test.

### Sensitive data in responses

API detail → *Security tests* → *Sensitive data in responses*. Fetches up to 40 `GET` endpoints (anonymously or as a
test identity) and looks in the real responses for private keys, cloud/API keys, JWTs, card numbers (Luhn-checked),
password-like fields, emails and phone numbers. One finding per endpoint names the field paths and data types. Every
detected value is masked before anything is stored (emails `j***@example.com`, cards keep the last four digits, secrets
become `[REDACTED]`), so the findings and reports never hold the raw data. Emails and phone numbers are low confidence
because they may be the caller's own. It is part of the default scan (as the first test identity, or anonymous).

### Schema-based fuzzing

API detail → *Security tests* → *Schema-based fuzzing*. Runs [Schemathesis](https://schemathesis.io) as a library
against the imported OpenAPI spec and the API's authorized base URL (anonymously or as a test identity). It generates
valid-looking inputs for the `GET`/`HEAD` operations and reports two things: **5xx responses** (medium, API8) and
**responses that break the documented schema** (low, API9). Each finding carries the failing request as evidence with a
`curl -i` line to reproduce it, and is recorded once per operation and kind.

Bounds, because fuzzing generates a lot of traffic: only `GET`/`HEAD`, at most 40 operations, a rate limit of 10
requests/second, a hard request cap (about 10 per example per operation, never more than 600) and a time budget of
10/30/120 seconds; redirects are not followed and specs with external `$ref`s are refused so loading never fetches
other URLs. Schemathesis also sends a few probe requests at startup (`GET /`). Fuzzing is randomized, so a clean run
never auto-resolves a finding: analysts mark it fixed, and a later hit reopens it as a regression. Only one run per API
at a time. It is a scan module that is **off by default**.

### OWASP API Top 10 coverage

*OWASP Coverage* in the sidebar lists the ten 2023 categories with the scan modules that check each one (green once
that module has completed in a scan), how many APIs it has run on, and the unresolved findings by severity; scope it to
one API or all. A category reads *Not run yet* until a covering module has finished OK, and API6, API7 and API10 are
shown as *No automated check*. A clean row means the checks found nothing, not that the category is secure.

### Attack-surface map

API detail → *Attack surface*. Endpoints are grouped by their first path segment (a resource), and each one shows
whether it needs authentication, the minimum role set in the access matrix, whether the spec documents it, and its open
findings, with the worst severity as the card edge. The totals at the top count unauthenticated, auth-unknown,
undocumented and finding-bearing endpoints. Fixed and false-positive findings are not counted.

### OWASP ZAP (optional)

Start ZAP next to the stack with `docker compose --profile zap up -d` after adding `ZAP_API_KEY=<random>` and
`ZAP_URL=http://zap:8090` to `.env` (the ZAP container is only reachable from the compose network). API detail →
*Security tests* → *OWASP ZAP* (or the `zap` scan module, off by default) spiders the API's registered base URL, waits
for ZAP's passive scanner, and imports the alerts for that address as findings (API8, with ZAP's description and
solution). Only the spider's GET requests are sent, **no active scan is ever started**, alerts for other hosts or paths
are dropped, ZAP's false positives are skipped, and the run is bounded by a time budget (30/90/300 s). ZAP keeps old
alerts in its session, so a clean run never auto-resolves a finding. Without `ZAP_URL` the module is skipped.
