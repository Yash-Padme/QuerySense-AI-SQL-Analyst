import os
import sqlite3
from pathlib import Path
from typing import Optional
from urllib.parse import quote
from dotenv import load_dotenv
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from langchain_community.utilities import SQLDatabase

# Resolve backend root and load backend/.env regardless of current working directory
_CURRENT_FILE = Path(__file__).resolve()
BACKEND_DIR = _CURRENT_FILE.parents[2]
load_dotenv(BACKEND_DIR / ".env")
load_dotenv()

INTERNAL_TABLES = ("user_chat_sessions", "chat_messages")


def _find_default_data_dir() -> Path:
    """Locate the shared data directory for both monorepo and standalone layouts."""
    if (BACKEND_DIR / "data").exists():
        return BACKEND_DIR / "data"
    if (BACKEND_DIR.parent / "data").exists():
        return BACKEND_DIR.parent / "data"
    return BACKEND_DIR / "data"


def resolve_sqlite_path(db_url: str) -> Path:
    """Convert a SQLAlchemy sqlite:/// or sqlite://// URL into an absolute filesystem Path."""
    if not db_url.startswith("sqlite:"):
        raise ValueError(f"Expected a SQLite URL, got: {db_url}")

    # Handle sqlite:////absolute/unix/path vs sqlite:///relative/or/win/path
    if db_url.startswith("sqlite:////"):
        raw_path = "/" + db_url[len("sqlite:////"):]
    elif db_url.startswith("sqlite:///"):
        raw_path = db_url[len("sqlite:///"):]
    else:
        raw_path = db_url[len("sqlite:"):]

    # Strip any URI query parameters (e.g. ?mode=ro&uri=true)
    raw_path = raw_path.split("?", 1)[0]
    if raw_path.startswith("file:"):
        raw_path = raw_path[len("file:"):]

    path = Path(raw_path)
    if path.is_absolute():
        return path.resolve()

    # Prefer monorepo root data/ when running from repo root or backend/
    repo_candidate = (BACKEND_DIR.parent / path).resolve()
    backend_candidate = (BACKEND_DIR / path).resolve()
    if repo_candidate.exists():
        return repo_candidate
    if backend_candidate.exists():
        return backend_candidate
    return backend_candidate


_DEFAULT_DB_PATH = _find_default_data_dir() / "company.db"
DATABASE_URL: str = os.getenv("DATABASE_URL") or f"sqlite:///{_DEFAULT_DB_PATH.as_posix()}"


def get_chat_history_db_path() -> Path:
    """Return the path to the dedicated chat history SQLite database (isolated from analytics data)."""
    explicit = os.getenv("CHAT_HISTORY_DB_PATH")
    if explicit:
        path = Path(explicit)
        return path.resolve() if path.is_absolute() else (BACKEND_DIR / path).resolve()

    if DATABASE_URL.startswith("sqlite:"):
        analytics_path = resolve_sqlite_path(DATABASE_URL)
        return analytics_path.parent / "chat_history.db"

    return _find_default_data_dir() / "chat_history.db"


def _build_engine() -> Engine:
    """Create a read-only-hardened SQLAlchemy engine for the analytics database."""
    if DATABASE_URL.startswith("sqlite:"):
        db_path = resolve_sqlite_path(DATABASE_URL)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        if db_path.exists():
            # Open existing SQLite DB in read-only URI mode so DDL/DML is impossible at engine level.
            encoded_path = quote(db_path.as_posix(), safe="/:")
            ro_uri = f"file:{encoded_path}?mode=ro"
            engine = create_engine(
                "sqlite://",
                creator=lambda: sqlite3.connect(ro_uri, uri=True, check_same_thread=False),
                future=True,
            )
        else:
            engine = create_engine(
                f"sqlite:///{db_path.as_posix()}",
                connect_args={"check_same_thread": False},
                future=True,
            )

        @event.listens_for(engine, "connect")
        def _set_sqlite_readonly(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA query_only = ON;")
            except sqlite3.Error:
                pass
            finally:
                cursor.close()

        return engine

    return create_engine(DATABASE_URL, pool_pre_ping=True, future=True)


_engine_instance: Optional[Engine] = None
_sql_db_instance: Optional[SQLDatabase] = None


def get_engine() -> Engine:
    """Return the cached singleton SQLAlchemy engine for the analytics database."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = _build_engine()
    return _engine_instance


def get_db_connection() -> SQLDatabase:
    """Return the cached singleton LangChain SQLDatabase excluding existing internal chat tables."""
    global _sql_db_instance
    if _sql_db_instance is None:
        engine = get_engine()
        inspector = inspect(engine)
        existing = set(inspector.get_table_names())
        try:
            existing |= set(inspector.get_view_names())
        except Exception:
            pass
        present_internal = [t for t in INTERNAL_TABLES if t in existing]
        _sql_db_instance = SQLDatabase(
            engine=engine,
            ignore_tables=present_internal if present_internal else None,
        )
    return _sql_db_instance


def reset_connections() -> None:
    """Dispose cached engines and reset singletons (used on shutdown and after seeding)."""
    global _engine_instance, _sql_db_instance
    if _engine_instance is not None:
        _engine_instance.dispose()
    _engine_instance = None
    _sql_db_instance = None
