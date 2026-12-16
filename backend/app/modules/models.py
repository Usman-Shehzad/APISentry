"""Import every module's models here so they register on Base.metadata."""

from app.modules.accounts import models as accounts_models
from app.modules.audit import models as audit_models
from app.modules.authz import models as authz_models
from app.modules.bola import models as bola_models
from app.modules.findings import models as findings_models
from app.modules.inventory import models as inventory_models
from app.modules.invitations import models as invitations_models
from app.modules.notifications import models as notifications_models
from app.modules.openapi import models as openapi_models
from app.modules.organizations import models as organizations_models
from app.modules.ratelimit import models as ratelimit_models
from app.modules.reports import models as reports_models
from app.modules.scans import models as scans_models
from app.modules.schedules import models as schedules_models

__all__ = [
    "accounts_models",
    "audit_models",
    "authz_models",
    "bola_models",
    "findings_models",
    "inventory_models",
    "invitations_models",
    "notifications_models",
    "openapi_models",
    "organizations_models",
    "ratelimit_models",
    "reports_models",
    "scans_models",
    "schedules_models",
]
