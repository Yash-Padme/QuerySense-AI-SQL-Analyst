import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.database.chat_history_db import init_history_tables
from app.database.company_hr_seed import ensure_hr_and_views_in_sqlite
from app.database.connection import DATABASE_URL, reset_connections, resolve_sqlite_path
from app.database.seed_db import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Prepare the centralized analytics DB (commerce + HR + views) and isolated state DB."""
    if DATABASE_URL.startswith("sqlite:"):
        db_path = resolve_sqlite_path(DATABASE_URL)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if not db_path.exists():
            print(f"Database not found at {db_path}. Seeding initial data...")
            seed_database()
        else:
            ensure_hr_and_views_in_sqlite(db_path)

    init_history_tables()
    yield
    reset_connections()


app = FastAPI(
    title="AI SQL Analyst Agent Workspace Backend",
    version="2.0.0",
    description="Centralized PostgreSQL/SQLite AI SQL Analyst with RBAC, inline charts, semantic glossary, streaming SSE, and audit logging.",
    lifespan=lifespan,
)

_raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]
_allow_credentials = "*" not in _allowed_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/")
@app.get("/api/v1")
@app.get("/api/v1/")
def read_root():
    return {"status": "online", "engine": "AI SQL Analyst Core v2.0.0"}


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=True)
