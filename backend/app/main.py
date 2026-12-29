from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.modules import models  # noqa: F401  registers models on Base.metadata
from app.modules.accounts.bootstrap import run_on_startup
from app.modules.accounts.deps import get_current_user
from app.modules.accounts.router import router as auth_router
from app.modules.analyzer.router import router as analyzer_router
from app.modules.audit.router import router as audit_router
from app.modules.authtest.router import router as authtest_router
from app.modules.authz.router import router as authz_router
from app.modules.bola.router import refs_router as bola_refs_router
from app.modules.bola.router import router as bola_router
from app.modules.bola.router import run_router as bola_run_router
from app.modules.coverage.router import router as coverage_router
from app.modules.exposure.router import router as exposure_router
from app.modules.findings.router import router as findings_router
from app.modules.fuzz.router import router as fuzz_router
from app.modules.health.router import router as health_router
from app.modules.inventory.router import router as inventory_router
from app.modules.invitations.router import org_router as org_invitations_router
from app.modules.invitations.router import router as invitations_router
from app.modules.jwtlab.router import router as jwt_router
from app.modules.notifications.router import router as notifications_router
from app.modules.openapi.router import router as openapi_router
from app.modules.organizations.router import router as organizations_router
from app.modules.ratelimit.router import router as ratelimit_router
from app.modules.reports.router import router as reports_router
from app.modules.scans.router import org_router as scans_org_router
from app.modules.scans.router import retest_router as scans_retest_router
from app.modules.scans.router import router as scans_router
from app.modules.schedules.router import router as schedules_router
from app.modules.surface.router import router as surface_router
from app.modules.zap.router import router as zap_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    run_on_startup()
    yield


_prod = settings.environment != "dev"
# The interactive docs and schema describe every route; keep them for development only.
app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    lifespan=lifespan,
    docs_url=None if _prod else "/docs",
    redoc_url=None if _prod else "/redoc",
    openapi_url=None if _prod else "/openapi.json",
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Defensive headers on every response; routes that set their own (e.g. report downloads) keep theirs."""
    response = await call_next(request)
    defaults = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    }
    if _prod:
        defaults["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    for name, value in defaults.items():
        response.headers.setdefault(name, value)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Public: health and the auth endpoints themselves. Everything else requires a signed-in user.
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(organizations_router)  # authenticates per route; role-checked inside
app.include_router(org_invitations_router)
app.include_router(invitations_router)
app.include_router(audit_router)
_protected = [Depends(get_current_user)]
app.include_router(inventory_router, dependencies=_protected)
app.include_router(openapi_router, dependencies=_protected)
app.include_router(analyzer_router, dependencies=_protected)
app.include_router(authtest_router, dependencies=_protected)
app.include_router(bola_router, dependencies=_protected)
app.include_router(bola_refs_router, dependencies=_protected)
app.include_router(bola_run_router, dependencies=_protected)
app.include_router(authz_router, dependencies=_protected)
app.include_router(exposure_router, dependencies=_protected)
app.include_router(fuzz_router, dependencies=_protected)
app.include_router(coverage_router, dependencies=_protected)
app.include_router(surface_router, dependencies=_protected)
app.include_router(zap_router, dependencies=_protected)
app.include_router(ratelimit_router, dependencies=_protected)
app.include_router(scans_router, dependencies=_protected)
app.include_router(scans_org_router, dependencies=_protected)
app.include_router(scans_retest_router, dependencies=_protected)
app.include_router(schedules_router, dependencies=_protected)
app.include_router(reports_router, dependencies=_protected)
app.include_router(notifications_router, dependencies=_protected)
app.include_router(jwt_router, dependencies=_protected)
app.include_router(findings_router, dependencies=_protected)
