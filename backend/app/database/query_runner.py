import re
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text

from app.core.rbac import check_sql_access, enforce_row_limit, get_role_policy
from app.database.chat_history_db import log_query_audit
from app.database.connection import get_engine
from app.database.sql_guard import strip_comments_and_strings, validate_readonly_sql

_DATE_LIKE_RE = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?")


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def infer_chart_spec(
    columns: List[str],
    rows: List[Dict[str, Any]],
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Infer an interactive Recharts specification from structured tabular query results."""
    if not columns or len(rows) < 2 or len(columns) < 2:
        return None

    sample = rows[:25]
    numeric_cols = [
        col for col in columns if any(_is_number(r.get(col)) for r in sample)
        and all(r.get(col) is None or _is_number(r.get(col)) for r in sample)
    ]
    if not numeric_cols:
        return None

    # Prefer a non-numeric column for X axis, else first numeric col (scatter)
    category_cols = [col for col in columns if col not in numeric_cols]
    # Avoid using raw ID columns as Y values when a better metric exists
    metric_cols = [c for c in numeric_cols if not c.lower().endswith("_id") and c.lower() != "id"]
    y_key = metric_cols[0] if metric_cols else numeric_cols[0]

    if category_cols:
        x_key = category_cols[0]
        labels = [str(r.get(x_key, "")) for r in sample]
        if all(_DATE_LIKE_RE.match(lbl) for lbl in labels if lbl):
            chart_type = "area"
        elif len(sample) <= 6 and all((r.get(y_key) or 0) >= 0 for r in sample):
            chart_type = "pie"
        else:
            chart_type = "bar"
    else:
        if len(numeric_cols) < 2:
            return None
        x_key = numeric_cols[0]
        y_key = numeric_cols[1] if numeric_cols[1] != x_key else numeric_cols[0]
        chart_type = "scatter"

    chart_data = [
        {
            x_key: r.get(x_key),
            y_key: float(r.get(y_key)) if r.get(y_key) is not None else 0.0,
        }
        for r in sample
    ]

    return {
        "title": title or f"{y_key.replace('_', ' ').title()} by {x_key.replace('_', ' ').title()}",
        "type": chart_type,
        "xKey": x_key,
        "yKey": y_key,
        "availableTypes": ["bar", "line", "area", "pie"] if chart_type != "scatter" else ["scatter", "line", "bar"],
        "data": chart_data,
    }


def execute_safe_query(
    sql_query: str,
    role: str,
    user_email: str = "guest",
    question: Optional[str] = None,
    max_rows: int = 200,
    timeout_seconds: float = 5.0,
) -> Tuple[bool, Dict[str, Any]]:
    """
    Validate SQL safety + RBAC permissions, enforce a row limit & timeout,
    execute against the analytics DB (read-only), infer chart spec, and log audit entry.
    """
    is_safe, cleaned_or_err = validate_readonly_sql(sql_query)
    if not is_safe:
        log_query_audit(user_email, role, sql_query, "blocked_unsafe", question=question, error_message=cleaned_or_err)
        return False, {"error": cleaned_or_err, "status_code": 400}

    stripped = strip_comments_and_strings(cleaned_or_err)
    allowed, deny_reason = check_sql_access(stripped, role)
    if not allowed:
        log_query_audit(user_email, role, cleaned_or_err, "denied_rbac", question=question, error_message=deny_reason)
        return False, {"error": deny_reason, "status_code": 403}

    limited_sql = enforce_row_limit(cleaned_or_err, max_rows=max_rows)
    engine = get_engine()
    policy = get_role_policy(role)
    start = time.perf_counter()

    try:
        with engine.connect() as conn:
            if engine.dialect.name == "sqlite":
                deadline = time.monotonic() + timeout_seconds
                raw_conn = conn.connection.dbapi_connection
                raw_conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
                try:
                    result = conn.execute(text(limited_sql))
                    columns = list(result.keys())
                    fetched = result.fetchmany(max_rows)
                finally:
                    raw_conn.set_progress_handler(None, 0)
            else:
                if engine.dialect.name in ("postgresql", "postgres"):
                    conn.execute(text(f"SET LOCAL statement_timeout = {int(timeout_seconds * 1000)}"))
                    # Use DB-native read-only role when configured
                    try:
                        conn.execute(text(f"SET LOCAL ROLE {policy.pg_role}"))
                    except Exception:
                        pass
                result = conn.execute(text(limited_sql))
                columns = list(result.keys())
                fetched = result.fetchmany(max_rows)

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        rows = [
            {col: _json_safe(val) for col, val in zip(columns, raw_row)}
            for raw_row in fetched
        ]
        chart_spec = infer_chart_spec(columns, rows)

        log_query_audit(
            user_email=user_email,
            role=role,
            sql_query=limited_sql,
            status="success",
            question=question,
            row_count=len(rows),
            execution_ms=elapsed_ms,
        )
        return True, {
            "sql": limited_sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "execution_ms": round(elapsed_ms, 2),
            "chart_spec": chart_spec,
        }
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        log_query_audit(
            user_email=user_email,
            role=role,
            sql_query=limited_sql,
            status="error",
            question=question,
            execution_ms=elapsed_ms,
            error_message=str(exc),
        )
        return False, {"error": str(exc), "status_code": 400}
