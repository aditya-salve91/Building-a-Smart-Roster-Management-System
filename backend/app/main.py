from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, engine, SessionLocal
from app.models import core
from app.seed import seed_database
from app.routers.auth import router as auth_router
from app.routers.employees import router as employees_router
from app.routers.reference import pod_router, brand_router, process_router, assignment_router
from app.routers.availability import leaves_router, holidays_router, comp_off_router
from app.routers.rosters import router as rosters_router
from app.routers.dashboard import router as dashboard_router


@asynccontextmanager
async def lifespan(app: FastAPI):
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
    description="Production-style smart roster management API",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(employees_router)
app.include_router(pod_router)
app.include_router(brand_router)
app.include_router(process_router)
app.include_router(assignment_router)
app.include_router(leaves_router)
app.include_router(holidays_router)
app.include_router(comp_off_router)
app.include_router(rosters_router)
app.include_router(dashboard_router)


@app.get("/api/health")
def health():
    return {"status": "healthy", "service": settings.app_name}
