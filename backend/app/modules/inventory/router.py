from fastapi import APIRouter

from app.modules.inventory.routes_apis import router as apis_router

router = APIRouter()
router.include_router(apis_router)
