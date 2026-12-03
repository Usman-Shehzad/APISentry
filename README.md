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
