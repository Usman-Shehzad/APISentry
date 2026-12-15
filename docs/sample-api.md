# Sample API to test APISentry with: OWASP crAPI

crAPI is an **intentionally vulnerable** API, so every APISentry module has something real to find.
Only run it on a machine you control. Full lab notes: [lab.md](lab.md).

## 1. Start it

```bash
cd lab
docker compose up -d          # first run downloads the images
python3 seed.py               # creates two test users: alice.lab@example.com and bob.lab@example.com
```

crAPI is then at **http://localhost:8888** (on a server, use its IP instead, e.g. `http://192.168.100.15:8888`).

## 2. Register it in APISentry

On **API Inventory → Register an API**:

| Field | Value |
|---|---|
| Name | `crAPI` |
| Base URL | `http://localhost:8888` (must be reachable from the **backend**, see the Docker note below) |
| Environment | `lab` |
| Auth type | `bearer` |
| Authorization checkbox | tick it (admins and owners only): you are attesting you may test it |

Then open the API and under **OpenAPI specification** upload
[`docs/samples/crapi-openapi-spec.json`](samples/crapi-openapi-spec.json) (40 paths, 44 operations).

> **Docker note:** if APISentry itself runs in Docker, `localhost` inside the backend container is the
> container, not your machine. Use the host's address (`http://host.docker.internal:8888` on Docker Desktop,
> or the machine's LAN IP, e.g. `http://192.168.100.15:8888`) as the Base URL.

## 3. What you should see

| Module | How to run it | Expected result on crAPI |
|---|---|---|
| Spec analyzer | runs automatically on import | ~23 findings: missing 401/403/429 documentation, BOLA candidates, unbounded inputs, anonymous endpoints |
| Authentication test | **Run authentication test** on the API page | `GET /workshop/api/shop/orders/{order_id}` answers **200 with no token**, exposing another user's order |
| JWT analyzer | paste a token (below) and pick `GET /identity/api/v2/user/dashboard` | the server **accepts `alg: none` and a corrupted signature** (critical) |
| Audit log | Audit Log in the sidebar | every action above, with who and when |

Get a token to paste into the JWT analyzer (a disposable lab account):

```bash
curl -s -X POST http://localhost:8888/identity/api/auth/login \
  -H 'content-type: application/json' \
  -d '{"email":"alice.lab@example.com","password":"Sentry!Test123"}'
```

Copy the `token` value from the response.

## 4. Known flaw reserved for BOLA testing (Module 9)

`GET /identity/api/v2/vehicle/{vehicle_id}/location` returns the vehicle's owner and position to **any**
signed-in user: Bob can read Alice's vehicle. `lab/users.json` (created by `seed.py`, git-ignored) holds
both users' ids and tokens.

## 5. Verified end-to-end on crAPI (v0.1.0)

A full scan of crAPI (spec + authentication + BOLA) with User A, User B and Alice's vehicle as the object:

| Module | Result |
|---|---|
| Spec analyzer | 44 endpoints imported, 23 findings |
| Authentication test | 3 findings (`GET /workshop/api/shop/orders/{order_id}` answers 200 with no token) |
| BOLA test | 1 finding, **confirmed-likely**: User B reads User A's vehicle location, with both requests as evidence and credentials redacted |
| Retest | re-running the BOLA finding reports it still reproduces (`open -> open`) |

Register the objects by hand: add Alice's vehicle (`/identity/api/v2/vehicle/<vehicle_id>/location`, from `lab/users.json`) as an object owned by User A.
