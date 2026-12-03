# Security lab: OWASP crAPI

crAPI is an **intentionally vulnerable** API. It is the target every APISentry test engine is proven
against. Run it only on a machine you control; ports are bound to `127.0.0.1`.

## Start

```bash
cd lab
docker compose up -d          # first run downloads the images (a few minutes)
python3 seed.py               # creates User A and User B, each with a vehicle and a post
```

| Service | URL |
|---|---|
| crAPI web + API | http://localhost:8888 |
| MailHog (lab e-mail) | http://localhost:8025 |

`seed.py` writes `lab/users.json` (git-ignored, mode 600) with both users' credentials, tokens, vehicle
ids and post ids. It is safe to re-run.

| User | E-mail | Password |
|---|---|---|
| A | alice.lab@example.com | see `lab/seed.py` |
| B | bob.lab@example.com | same |

## Known flaw used for BOLA testing

`GET /identity/api/v2/vehicle/{vehicle_id}/location` returns the vehicle's owner and location to **any**
signed-in user. Verified: User B can read User A's vehicle.

## Register it in APISentry

Register an API with base URL `http://localhost:8888`, mark it authorized (admin), then import
`http://localhost:8888/...` OpenAPI spec (crAPI ships `crapi-openapi-spec.json` in its repository).

## Stop / reset

```bash
docker compose down        # stop
docker compose down -v     # stop and delete all lab data
```

Note: only the `latest` image tag is published for every crAPI image, so the lab is not pinned.
