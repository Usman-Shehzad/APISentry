# Open-source and live APIs to test APISentry with

Two kinds of targets: **public demo APIs** that need no setup, and **open-source vulnerable apps** you run
yourself. For anything you do not own, the "authorized" tick in APISentry is *your attestation* that you may
test it, so stick to services built for experimenting and keep traffic low. APISentry's own limits help: the
authentication test only sends GET/HEAD, at most 100 endpoints, with a short pause between requests.

> The results below come from real runs of APISentry (December 2026). Public services change over time.

## A. Live public demo APIs (no setup)

| API | Base URL | OpenAPI spec URL | Good for |
|---|---|---|---|
| **Swagger Petstore v3** | `https://petstore3.swagger.io/api/v3` | `https://petstore3.swagger.io/api/v3/openapi.json` | spec analyzer, authentication test |
| **Swagger Petstore v2** | `https://petstore.swagger.io/v2` | `https://petstore.swagger.io/v2/swagger.json` | Swagger 2.0 import |
| **httpbin** | `https://httpbin.org` | `https://httpbin.org/spec.json` | large inventory (73 operations), JWT tamper test on `/bearer` |

Register each with **Environment** `lab`, tick the authorization box, then use **Import from URL** with the spec
URL (it is on the same host, which the importer requires).

**Verified results**

| Target | Import | Spec analyzer | Authentication test | JWT analyzer |
|---|---|---|---|---|
| Petstore v3 | 19 endpoints | 18 findings (9 high, 3 medium, 5 low, 1 info), mostly state-changing endpoints with no security declared | 4 secured GET endpoints probed, **0 issues** (they correctly return 401), a healthy baseline | n/a (no JWT) |
| httpbin | 73 endpoints | 2 findings (no auth scheme defined at all, unbounded input) | nothing to probe (spec declares no security) | `GET /bearer` accepts `alg: none`, a changed payload and a bad signature, because it only checks that *some* bearer token is present. That is httpbin's documented behaviour, so it makes a clean demo of a **server that does not verify signatures** |

Other free sandbox APIs that answer without a key (checked: they respond; they publish no OpenAPI file, so
register them and add endpoints by hand): `https://jsonplaceholder.typicode.com`, `https://dummyjson.com`,
`https://fakestoreapi.com`, `https://reqres.in`, `https://api.restful-api.dev`, `https://pokeapi.co`.
Their terms were not reviewed here; read them before testing, and never point APISentry at a service you have
no right to test.

## B. Open-source vulnerable apps you run yourself

Run these only on a machine you control. All have images on Docker Hub.

| App | Run | Base URL | Notes |
|---|---|---|---|
| **OWASP crAPI** | `cd lab && docker compose up -d && python3 seed.py` | `http://localhost:8888` | flagship BOLA target; see [sample-api.md](sample-api.md). Verified. |
| **VAmPI** (Vulnerable API, Flask) | `docker run -d --rm --name vampi -p 127.0.0.1:5000:5000 erev0s/vampi` then `curl localhost:5000/createdb` | `http://localhost:5000` | serves its own spec at `/openapi.json` (14 operations, 6 secured, bearer JWT; analyzer reports 12 findings). Has SQL injection, broken object-level authorization and mass assignment by design. Verified to start and serve its spec. |
| **OWASP Juice Shop** | `docker run -d --rm -p 127.0.0.1:3000:3000 bkimminich/juice-shop` | `http://localhost:3000` | large REST API, no OpenAPI spec shipped. Image exists; not run here. |
| **vAPI** (OWASP API Top 10 exercises) | image `roottusk/vapi` | per its README | one challenge per API Top 10 category. Image exists; not run here. |
| **DVGA** (GraphQL) | image `dolevf/dvga` | | **GraphQL is not supported** by APISentry yet. |

If APISentry itself runs in Docker, `localhost` inside its backend container is the container: use the host's
LAN address (or `host.docker.internal` on Docker Desktop) as the Base URL, e.g. `http://192.168.100.15:5000`.

Stop an app with `docker stop <name>`; `--rm` removes the container.

## What each APISentry module needs from a target

| Module | Needs | Best target |
|---|---|---|
| Spec analyzer | an OpenAPI/Swagger spec | Petstore, VAmPI, crAPI |
| Authentication test | spec with `security` on GET endpoints | crAPI (finds a real exposure), Petstore (clean baseline) |
| JWT analyzer | an endpoint that takes a bearer JWT + a token | crAPI (accepts `alg: none`), httpbin `/bearer`, VAmPI |
| BOLA test (next module) | two test users and object ids | crAPI, VAmPI |
