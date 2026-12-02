"""Import every module's models here so they register on Base.metadata."""

from app.modules.findings import models as findings_models
from app.modules.inventory import models as inventory_models
from app.modules.openapi import models as openapi_models

__all__ = ["findings_models", "inventory_models", "openapi_models"]
