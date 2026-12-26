import re
from langchain_core.tools import tool
from sqlalchemy import text

from app.database.connection import get_engine
from app.database.sql_guard import validate_readonly_sql

_SQLITE_SCAN_RE = re.compile(r"\bSCAN(?:\s+TABLE)?\s+([A-Za-z_][\w]*)", re.IGNORECASE)
_PG_SEQ_SCAN_RE = re.compile(r"\bSeq Scan on\s+([A-Za-z_][\w]*)", re.IGNORECASE)


@tool
def analyze_query_performance(sql_query: str) -> str:
    """
    Analyze a read-only SELECT or WITH SQL query using EXPLAIN / EXPLAIN QUERY PLAN
    and report potential full table scans and indexing recommendations.
    """
    is_safe, result_or_err = validate_readonly_sql(sql_query)
    if not is_safe:
        return f"Error: {result_or_err}"

    clean_query = result_or_err
    engine = get_engine()
    dialect = engine.dialect.name

    if dialect == "sqlite":
        explain_sql = f"EXPLAIN QUERY PLAN {clean_query}"
    else:
        explain_sql = f"EXPLAIN {clean_query}"

    try:
        with engine.connect() as conn:
            rows = conn.execute(text(explain_sql)).fetchall()
        raw_plan = "\n".join(str(row) for row in rows)

        scanned_tables = []
        if dialect == "sqlite":
            scanned_tables = sorted(set(_SQLITE_SCAN_RE.findall(raw_plan)))
        elif dialect in ("postgresql", "postgres"):
            scanned_tables = sorted(set(_PG_SEQ_SCAN_RE.findall(raw_plan)))
        elif re.search(r"\bALL\b", raw_plan):
            scanned_tables = ["(full table scan detected)"]

        if scanned_tables:
            advice = (
                f"Detected full table scan on: {', '.join(scanned_tables)}. "
                "Consider adding targeted indexes on columns used in WHERE, JOIN, or ORDER BY clauses "
                "(note: full scans are expected for very small tables or queries reading most rows)."
            )
        else:
            advice = "Query plan appears to use existing indexes or avoids full table scans."

        return f"Raw Plan Analysis ({dialect}):\n{raw_plan}\n\nOptimization Tip: {advice}"
    except Exception as exc:
        return f"Failed to execute performance validation plan: {exc}"
