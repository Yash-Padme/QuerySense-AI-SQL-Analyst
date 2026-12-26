import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.rbac import DEFAULT_ROLE, normalize_role
from app.database.connection import (
    DATABASE_URL,
    get_chat_history_db_path,
    resolve_sqlite_path,
)

_DEFAULT_GLOSSARY = [
    (
        "Revenue",
        "SUM(total_amount) FROM orders WHERE status = 'Completed'",
        "Total realized revenue from completed orders only (excludes Pending/Cancelled).",
        "What is our total revenue?",
        "SELECT ROUND(SUM(total_amount), 2) AS revenue FROM orders WHERE status = 'Completed'",
    ),
    (
        "Average Order Value (AOV)",
        "AVG(total_amount) FROM orders WHERE status IN ('Completed', 'Shipped')",
        "Mean value of completed and shipped orders.",
        "What is the average order value?",
        "SELECT ROUND(AVG(total_amount), 2) AS avg_order_value FROM orders WHERE status IN ('Completed', 'Shipped')",
    ),
    (
        "Active Headcount",
        "COUNT(*) FROM employees WHERE status = 'Active'",
        "Number of currently active employees (HR/Admin roles only).",
        "How many active employees do we have?",
        "SELECT COUNT(*) AS active_headcount FROM employees WHERE status = 'Active'",
    ),
    (
        "Attendance Rate",
        "ROUND(100.0 * SUM(days_present) / NULLIF(SUM(days_total), 0), 2)",
        "Percentage of scheduled workdays attended (HR/Admin roles only).",
        "What is the attendance rate by department?",
        "SELECT d.department_name, ROUND(100.0 * SUM(a.days_present) / NULLIF(SUM(a.days_total), 0), 2) AS attendance_pct FROM attendance a JOIN employees e ON a.employee_id = e.employee_id JOIN departments d ON e.department_id = d.department_id GROUP BY d.department_name ORDER BY attendance_pct DESC",
    ),
]


def get_db_path() -> Path:
    """Return the dedicated SQLite database path used for app state & chat history."""
    path = get_chat_history_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _open_conn(path: Optional[Path] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or get_db_path())
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _migrate_legacy_history_if_needed(target_conn: sqlite3.Connection) -> None:
    """Non-destructively copy legacy chat tables from company.db if chat_history.db is empty."""
    if not DATABASE_URL.startswith("sqlite:"):
        return

    legacy_path = resolve_sqlite_path(DATABASE_URL)
    target_path = get_db_path()
    if legacy_path == target_path or not legacy_path.exists():
        return

    existing_count = target_conn.execute("SELECT COUNT(*) FROM user_chat_sessions").fetchone()[0]
    if existing_count > 0:
        return

    try:
        with closing(sqlite3.connect(legacy_path)) as legacy_conn:
            legacy_tables = {
                row[0]
                for row in legacy_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "user_chat_sessions" not in legacy_tables or "chat_messages" not in legacy_tables:
                return

            sessions = legacy_conn.execute(
                "SELECT session_id, user_email, title, created_at, updated_at FROM user_chat_sessions"
            ).fetchall()
            messages = legacy_conn.execute(
                "SELECT id, session_id, sender, content, timestamp FROM chat_messages ORDER BY id ASC"
            ).fetchall()

        if sessions:
            target_conn.executemany(
                "INSERT OR IGNORE INTO user_chat_sessions "
                "(session_id, user_email, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                sessions,
            )
        if messages:
            target_conn.executemany(
                "INSERT OR IGNORE INTO chat_messages "
                "(id, session_id, sender, content, timestamp) VALUES (?, ?, ?, ?, ?)",
                messages,
            )
        target_conn.commit()
    except sqlite3.Error:
        pass


def init_history_tables() -> None:
    """Initialize all app state tables in the isolated SQLite state database."""
    with closing(_open_conn()) as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS user_chat_sessions (
            session_id TEXT PRIMARY KEY,
            user_email TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            sender TEXT NOT NULL CHECK (sender IN ('user', 'assistant')),
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            metadata_json TEXT,
            FOREIGN KEY (session_id) REFERENCES user_chat_sessions (session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS user_roles (
            user_email TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS query_audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT NOT NULL,
            role TEXT NOT NULL,
            question TEXT,
            sql_query TEXT NOT NULL,
            status TEXT NOT NULL,
            row_count INTEGER DEFAULT 0,
            execution_ms REAL DEFAULT 0,
            error_message TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS query_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            message_id TEXT,
            user_email TEXT NOT NULL,
            rating INTEGER NOT NULL CHECK (rating IN (-1, 1)),
            comment TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS semantic_glossary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            term TEXT UNIQUE NOT NULL,
            sql_definition TEXT NOT NULL,
            description TEXT NOT NULL,
            example_question TEXT,
            example_sql TEXT,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS pinned_charts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_email TEXT NOT NULL,
            role TEXT NOT NULL,
            title TEXT NOT NULL,
            chart_type TEXT NOT NULL,
            x_key TEXT NOT NULL,
            y_key TEXT NOT NULL,
            data_json TEXT NOT NULL,
            sql_query TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS shared_reports (
            share_id TEXT PRIMARY KEY,
            user_email TEXT NOT NULL,
            title TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            sql_query TEXT,
            columns_json TEXT,
            rows_json TEXT,
            chart_json TEXT,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_user_sessions ON user_chat_sessions(user_email);
        CREATE INDEX IF NOT EXISTS idx_session_messages ON chat_messages(session_id);
        CREATE INDEX IF NOT EXISTS idx_audit_created ON query_audit_logs(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_pinned_role ON pinned_charts(role);
        """)

        # Ensure metadata_json exists on older chat_messages tables
        cols = {row[1] for row in conn.execute("PRAGMA table_info(chat_messages)").fetchall()}
        if "metadata_json" not in cols:
            conn.execute("ALTER TABLE chat_messages ADD COLUMN metadata_json TEXT")

        # Seed default semantic glossary entries if table is empty
        glossary_count = conn.execute("SELECT COUNT(*) FROM semantic_glossary").fetchone()[0]
        if glossary_count == 0:
            now = datetime.now(timezone.utc).isoformat()
            conn.executemany(
                "INSERT OR IGNORE INTO semantic_glossary "
                "(term, sql_definition, description, example_question, example_sql, created_by, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(t, s, d, eq, es, "system", now) for t, s, d, eq, es in _DEFAULT_GLOSSARY],
            )

        conn.commit()
        _migrate_legacy_history_if_needed(conn)


# ---------------------------------------------------------------------------
# Chat Sessions & Messages
# ---------------------------------------------------------------------------

def session_belongs_to(session_id: str, user_email: str) -> bool:
    init_history_tables()
    with closing(_open_conn()) as conn:
        row = conn.execute(
            "SELECT user_email FROM user_chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return row is None or row[0] == user_email


def save_chat_turn(
    session_id: str,
    user_email: str,
    user_message: str,
    assistant_response: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> int:
    """Persist a user/assistant turn and return the assistant message ID."""
    init_history_tables()
    now = datetime.now(timezone.utc).isoformat()
    metadata_str = json.dumps(metadata) if metadata else None

    with closing(_open_conn()) as conn:
        cursor = conn.cursor()
        row = cursor.execute(
            "SELECT user_email FROM user_chat_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

        if row is None:
            title = user_message[:45] + ("..." if len(user_message) > 45 else "")
            cursor.execute(
                "INSERT INTO user_chat_sessions (session_id, user_email, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (session_id, user_email, title, now, now),
            )
        elif row[0] != user_email:
            raise PermissionError("Session belongs to a different user.")
        else:
            cursor.execute(
                "UPDATE user_chat_sessions SET updated_at = ? WHERE session_id = ?",
                (now, session_id),
            )

        cursor.execute(
            "INSERT INTO chat_messages (session_id, sender, content, timestamp, metadata_json) "
            "VALUES (?, ?, ?, ?, NULL)",
            (session_id, "user", user_message, now),
        )
        cursor.execute(
            "INSERT INTO chat_messages (session_id, sender, content, timestamp, metadata_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (session_id, "assistant", assistant_response, now, metadata_str),
        )
        assistant_msg_id = int(cursor.lastrowid)
        conn.commit()
    return assistant_msg_id


def get_session_messages(session_id: str, limit: int = 20) -> List[Dict[str, str]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        rows = conn.execute(
            "SELECT id, sender, content, timestamp FROM chat_messages "
            "WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()

    rows.reverse()
    return [
        {"id": str(msg_id), "sender": sender, "content": content, "timestamp": timestamp}
        for msg_id, sender, content, timestamp in rows
    ]


def get_user_chat_history(user_email: str, search: Optional[str] = None) -> List[Dict[str, Any]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        if search and search.strip():
            like = f"%{search.strip()}%"
            sessions = conn.execute(
                "SELECT DISTINCT s.session_id, s.title, s.created_at, s.updated_at "
                "FROM user_chat_sessions s "
                "LEFT JOIN chat_messages m ON s.session_id = m.session_id "
                "WHERE s.user_email = ? AND (s.title LIKE ? OR m.content LIKE ?) "
                "ORDER BY s.updated_at DESC",
                (user_email, like, like),
            ).fetchall()
        else:
            sessions = conn.execute(
                "SELECT session_id, title, created_at, updated_at FROM user_chat_sessions "
                "WHERE user_email = ? ORDER BY updated_at DESC",
                (user_email,),
            ).fetchall()

        result = []
        for sess_id, title, created_at, updated_at in sessions:
            msg_rows = conn.execute(
                "SELECT id, sender, content, timestamp, metadata_json FROM chat_messages "
                "WHERE session_id = ? ORDER BY id ASC",
                (sess_id,),
            ).fetchall()
            messages = []
            for msg_id, sender, content, timestamp, meta_json in msg_rows:
                meta = None
                if meta_json:
                    try:
                        meta = json.loads(meta_json)
                    except json.JSONDecodeError:
                        meta = None
                messages.append(
                    {
                        "id": str(msg_id),
                        "sender": sender,
                        "content": content,
                        "timestamp": timestamp,
                        "metadata": meta,
                    }
                )
            result.append(
                {
                    "session_id": sess_id,
                    "title": title,
                    "created_at": created_at,
                    "updated_at": updated_at,
                    "messages": messages,
                }
            )
    return result


def rename_user_chat_session(session_id: str, user_email: str, new_title: str) -> bool:
    init_history_tables()
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        cursor = conn.execute(
            "UPDATE user_chat_sessions SET title = ?, updated_at = ? "
            "WHERE session_id = ? AND user_email = ?",
            (new_title.strip()[:80], now, session_id, user_email),
        )
        conn.commit()
        return cursor.rowcount > 0


def delete_user_chat_session(session_id: str, user_email: str) -> bool:
    init_history_tables()
    with closing(_open_conn()) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM user_chat_sessions WHERE session_id = ? AND user_email = ?",
            (session_id, user_email),
        )
        deleted = cursor.rowcount > 0
        if deleted:
            cursor.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
        conn.commit()
    return deleted


# ---------------------------------------------------------------------------
# User Roles (RBAC)
# ---------------------------------------------------------------------------

def get_user_role(user_email: str) -> str:
    init_history_tables()
    with closing(_open_conn()) as conn:
        row = conn.execute(
            "SELECT role FROM user_roles WHERE user_email = ?",
            (user_email,),
        ).fetchone()
    return normalize_role(row[0]) if row else DEFAULT_ROLE


def set_user_role(user_email: str, role: str) -> str:
    init_history_tables()
    normalized = normalize_role(role)
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        conn.execute(
            "INSERT INTO user_roles (user_email, role, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_email) DO UPDATE SET role = excluded.role, updated_at = excluded.updated_at",
            (user_email.strip().lower(), normalized, now),
        )
        conn.commit()
    return normalized


def list_user_roles() -> List[Dict[str, str]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        rows = conn.execute(
            "SELECT user_email, role, updated_at FROM user_roles ORDER BY updated_at DESC"
        ).fetchall()
    return [
        {"user_email": email, "role": role, "updated_at": updated_at}
        for email, role, updated_at in rows
    ]


# ---------------------------------------------------------------------------
# Audit Logs & Feedback
# ---------------------------------------------------------------------------

def log_query_audit(
    user_email: str,
    role: str,
    sql_query: str,
    status: str,
    question: Optional[str] = None,
    row_count: int = 0,
    execution_ms: float = 0.0,
    error_message: Optional[str] = None,
) -> None:
    init_history_tables()
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        conn.execute(
            "INSERT INTO query_audit_logs "
            "(user_email, role, question, sql_query, status, row_count, execution_ms, error_message, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_email, role, question, sql_query[:4000], status, row_count, round(execution_ms, 2), error_message, now),
        )
        conn.commit()


def get_audit_logs(limit: int = 100, role_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        if role_filter:
            rows = conn.execute(
                "SELECT id, user_email, role, question, sql_query, status, row_count, execution_ms, error_message, created_at "
                "FROM query_audit_logs WHERE role = ? ORDER BY id DESC LIMIT ?",
                (role_filter, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, user_email, role, question, sql_query, status, row_count, execution_ms, error_message, created_at "
                "FROM query_audit_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [
        {
            "id": r[0],
            "user_email": r[1],
            "role": r[2],
            "question": r[3],
            "sql_query": r[4],
            "status": r[5],
            "row_count": r[6],
            "execution_ms": r[7],
            "error_message": r[8],
            "created_at": r[9],
        }
        for r in rows
    ]


def save_feedback(
    user_email: str,
    rating: int,
    session_id: Optional[str] = None,
    message_id: Optional[str] = None,
    comment: Optional[str] = None,
) -> Dict[str, Any]:
    init_history_tables()
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        cursor = conn.execute(
            "INSERT INTO query_feedback (session_id, message_id, user_email, rating, comment, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, message_id, user_email, rating, comment, now),
        )
        conn.commit()
        return {"id": cursor.lastrowid, "rating": rating, "created_at": now}


# ---------------------------------------------------------------------------
# Semantic Glossary
# ---------------------------------------------------------------------------

def list_glossary_terms() -> List[Dict[str, Any]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        rows = conn.execute(
            "SELECT id, term, sql_definition, description, example_question, example_sql, created_by, created_at "
            "FROM semantic_glossary ORDER BY term ASC"
        ).fetchall()
    return [
        {
            "id": r[0],
            "term": r[1],
            "sql_definition": r[2],
            "description": r[3],
            "example_question": r[4],
            "example_sql": r[5],
            "created_by": r[6],
            "created_at": r[7],
        }
        for r in rows
    ]


def upsert_glossary_term(
    term: str,
    sql_definition: str,
    description: str,
    created_by: str,
    example_question: Optional[str] = None,
    example_sql: Optional[str] = None,
) -> Dict[str, Any]:
    init_history_tables()
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        conn.execute(
            "INSERT INTO semantic_glossary "
            "(term, sql_definition, description, example_question, example_sql, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(term) DO UPDATE SET "
            "sql_definition = excluded.sql_definition, "
            "description = excluded.description, "
            "example_question = excluded.example_question, "
            "example_sql = excluded.example_sql",
            (term.strip(), sql_definition.strip(), description.strip(), example_question, example_sql, created_by, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, term, sql_definition, description, example_question, example_sql, created_by, created_at "
            "FROM semantic_glossary WHERE term = ?",
            (term.strip(),),
        ).fetchone()
    return {
        "id": row[0],
        "term": row[1],
        "sql_definition": row[2],
        "description": row[3],
        "example_question": row[4],
        "example_sql": row[5],
        "created_by": row[6],
        "created_at": row[7],
    }


def delete_glossary_term(term_id: int) -> bool:
    init_history_tables()
    with closing(_open_conn()) as conn:
        cursor = conn.execute("DELETE FROM semantic_glossary WHERE id = ?", (term_id,))
        conn.commit()
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Pinned Charts (for BI Dashboard)
# ---------------------------------------------------------------------------

def list_pinned_charts(role: Optional[str] = None) -> List[Dict[str, Any]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        if role and role != "admin":
            rows = conn.execute(
                "SELECT id, user_email, role, title, chart_type, x_key, y_key, data_json, sql_query, created_at "
                "FROM pinned_charts WHERE role = ? ORDER BY id DESC",
                (role,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, user_email, role, title, chart_type, x_key, y_key, data_json, sql_query, created_at "
                "FROM pinned_charts ORDER BY id DESC"
            ).fetchall()
    return [
        {
            "id": r[0],
            "user_email": r[1],
            "role": r[2],
            "title": r[3],
            "chart_type": r[4],
            "x_key": r[5],
            "y_key": r[6],
            "data": json.loads(r[7]) if r[7] else [],
            "sql_query": r[8],
            "created_at": r[9],
        }
        for r in rows
    ]


def create_pinned_chart(
    user_email: str,
    role: str,
    title: str,
    chart_type: str,
    x_key: str,
    y_key: str,
    data: List[Dict[str, Any]],
    sql_query: Optional[str] = None,
) -> Dict[str, Any]:
    init_history_tables()
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        cursor = conn.execute(
            "INSERT INTO pinned_charts "
            "(user_email, role, title, chart_type, x_key, y_key, data_json, sql_query, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_email, role, title[:120], chart_type, x_key, y_key, json.dumps(data), sql_query, now),
        )
        conn.commit()
        return {
            "id": cursor.lastrowid,
            "user_email": user_email,
            "role": role,
            "title": title[:120],
            "chart_type": chart_type,
            "x_key": x_key,
            "y_key": y_key,
            "data": data,
            "sql_query": sql_query,
            "created_at": now,
        }


def delete_pinned_chart(pin_id: int, role: str, user_email: str) -> bool:
    init_history_tables()
    with closing(_open_conn()) as conn:
        if role == "admin":
            cursor = conn.execute("DELETE FROM pinned_charts WHERE id = ?", (pin_id,))
        else:
            cursor = conn.execute(
                "DELETE FROM pinned_charts WHERE id = ? AND (user_email = ? OR role = ?)",
                (pin_id, user_email, role),
            )
        conn.commit()
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Shareable Reports
# ---------------------------------------------------------------------------

def create_shared_report(
    user_email: str,
    title: str,
    question: str,
    answer: str,
    sql_query: Optional[str] = None,
    columns: Optional[List[str]] = None,
    rows: Optional[List[Dict[str, Any]]] = None,
    chart: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    init_history_tables()
    share_id = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc).isoformat()
    with closing(_open_conn()) as conn:
        conn.execute(
            "INSERT INTO shared_reports "
            "(share_id, user_email, title, question, answer, sql_query, columns_json, rows_json, chart_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                share_id,
                user_email,
                title[:120],
                question,
                answer,
                sql_query,
                json.dumps(columns or []),
                json.dumps(rows or []),
                json.dumps(chart) if chart else None,
                now,
            ),
        )
        conn.commit()
    return {"share_id": share_id, "created_at": now}


def get_shared_report(share_id: str) -> Optional[Dict[str, Any]]:
    init_history_tables()
    with closing(_open_conn()) as conn:
        row = conn.execute(
            "SELECT share_id, title, question, answer, sql_query, columns_json, rows_json, chart_json, created_at "
            "FROM shared_reports WHERE share_id = ?",
            (share_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "share_id": row[0],
        "title": row[1],
        "question": row[2],
        "answer": row[3],
        "sql_query": row[4],
        "columns": json.loads(row[5]) if row[5] else [],
        "rows": json.loads(row[6]) if row[6] else [],
        "chart": json.loads(row[7]) if row[7] else None,
        "created_at": row[8],
    }
