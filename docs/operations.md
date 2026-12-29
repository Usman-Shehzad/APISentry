# Operations

## Backups

All state is in Postgres (the `pgdata` volume). Redis only carries queued jobs and can be lost.

```bash
# Back up (run from the folder with docker-compose.yml)
docker compose exec -T db pg_dump -U sentinel -Fc sentinel > apisentry-$(date +%F).dump

# Restore into an empty database
docker compose exec -T db pg_restore -U sentinel -d sentinel --clean --if-exists < apisentry-2026-01-01.dump
```

Keep `SECRET_KEY` with the backup. Test-identity credentials and notification URLs are encrypted with it, so a restore
under a different key leaves them unreadable (re-enter them). Evidence is already redacted before it is stored.

## Upgrading

```bash
git pull
docker compose up -d --build   # the backend applies pending Alembic migrations on start
```

Take a backup first. Rolling back means restoring the backup and checking out the previous version.

## Production checklist

- `ENVIRONMENT=prod`, a random `SECRET_KEY` (32+ characters), a unique `POSTGRES_PASSWORD` and `SUPERADMIN_PASSWORD` in `.env`.
- TLS in front of the frontend. In `prod` the API sends HSTS, hides `/docs` and `/openapi.json`, and marks cookies `Secure`.
- Every response carries `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and
  `Cache-Control: no-store`.
- Sign-in locks an account for `LOCKOUT_MINUTES` after `MAX_FAILED_LOGINS` failures.
- Set `SMTP_*` if you want email notifications. Webhook and Slack URLs must be public https unless `NOTIFY_ALLOW_PRIVATE_URLS` is set (lab only).
- Only register and authorize APIs you are permitted to test. All scan modules refuse unauthorized targets.

## Continuous integration

`.github/workflows/ci.yml` runs ruff and the backend tests, then type-check, lint and build for the frontend, on every push to
`main` / `development` and on pull requests.
