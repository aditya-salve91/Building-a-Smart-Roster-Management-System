from contextlib import asynccontextmanager
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, engine, SessionLocal
from app.models import core  # noqa: F401
from app.seed import seed_database
from app.routers.auth import router as auth_router
from app.routers.employees import router as employees_router
from app.routers.reference import pod_router, brand_router, process_router, assignment_router
from app.routers.availability import (
    availability_router, comp_off_router, holidays_router,
    leaves_router, weekly_off_router,
)
from app.routers.rosters import router as rosters_router
from app.routers.dashboard import router as dashboard_router
from app.routers.analytics import router as analytics_router
from app.routers.conflicts import router as conflicts_router
from app.routers.preferences import router as preferences_router
from app.routers.notifications import router as notifications_router
from app.routers.exports import router as exports_router
from app.routers.conflict_explanations import router as conflict_explanations_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.environment.lower() == "development":
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_database(db)
        finally:
            db.close()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="DataStraw Smart Roster Management System API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROUTERS = [
    auth_router,
    employees_router,
    pod_router,
    brand_router,
    process_router,
    assignment_router,
    leaves_router,
    holidays_router,
    comp_off_router,
    availability_router,
    weekly_off_router,
    rosters_router,
    dashboard_router,
    analytics_router,
    conflicts_router,
    preferences_router,
    notifications_router,
    exports_router,
    conflict_explanations_router,
]

# Primary versioned API (/api/v1/...)
v1_router = APIRouter(prefix="/api/v1")
for r in ROUTERS:
    v1_router.include_router(r)
app.include_router(v1_router)

# Backwards-compatible alias (/api/...) hidden from OpenAPI schema
legacy_router = APIRouter(prefix="/api", include_in_schema=False)
for r in ROUTERS:
    legacy_router.include_router(r)
app.include_router(legacy_router)


@app.get("/api/v1/health", tags=["Health"])
@app.get("/api/health", tags=["Health"], include_in_schema=False)
def health():
    return {"status": "healthy", "service": settings.app_name, "version": "1.0.0"}
