"""Import every module's models here so they register on Base.metadata."""

from app.modules.inventory import models as inventory_models

__all__ = ["inventory_models"]
