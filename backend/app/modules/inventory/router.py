from fastapi import APIRouter

from app.modules.inventory.routes_apis import router as apis_router
from app.modules.inventory.routes_endpoints import router as endpoints_router

router = APIRouter()
router.include_router(apis_router)
router.include_router(endpoints_router)
