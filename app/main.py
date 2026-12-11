from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.routers import auth, batches, compliance, dashboard, media, trips

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.LOCAL_UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Path(settings.LOCAL_UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.LOCAL_UPLOAD_DIR), name="uploads")


@app.get("/health", tags=["Health"])
def health_check():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok}


prefix = settings.API_PREFIX.rstrip("/")
app.include_router(auth.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(trips.router, prefix=prefix)
app.include_router(batches.router, prefix=prefix)
app.include_router(compliance.router, prefix=prefix)
app.include_router(media.router, prefix=prefix)


def init_and_seed(include_demo_trips: bool = True) -> None:
    """Create missing admin tables safely and seed default admin/demo data."""
    from app.models import admin as _admin_models  # noqa: F401
    from app.core.database import Base
    from app.services.seed import seed_initial_data

    Base.metadata.create_all(bind=engine, checkfirst=True)
    with SessionLocal() as db:
        seed_initial_data(db, include_demo_trips=include_demo_trips)
