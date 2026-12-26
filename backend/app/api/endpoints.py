import csv
import io
import json
import re
import sqlite3
from contextlib import closing
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agent.analyst import invalidate_agent_cache, run_structured_analyst_chat
from app.agent.insights_generator import generate_dynamic_bi_insights
from app.core.auth import resolve_user_context
from app.core.rate_limiter import check_rate_limit
from app.core.rbac import get_role_policy, list_roles, normalize_role
from app.database.chat_history_db import (
    create_pinned_chart,
    create_shared_report,
    delete_glossary_term,
    delete_pinned_chart,
    delete_user_chat_session,
    get_audit_logs,
    get_shared_report,
    get_user_chat_history,
    list_glossary_terms,
    list_pinned_charts,
    list_user_roles,
    rename_user_chat_session,
    save_chat_turn,
    save_feedback,
    session_belongs_to,
    set_user_role,
    upsert_glossary_term,
)
from app.database.connection import get_chat_history_db_path
from app.database.query_runner import execute_safe_query
from app.database.schema_viewer import get_interactive_schema

router = APIRouter()

_MAX_CSV_BYTES = 5 * 1024 * 1024  # 5 MB
_SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9_]+")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(..., min_length=1, max_length=128)
    user_email: Optional[str] = "guest"


class ChatResponse(BaseModel):
    response: str
    message_id: Optional[str] = None
    sql: Optional[str] = None
    columns: List[str] = Field(default_factory=list)
    rows: List[Dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0
    execution_ms: float = 0.0
    chart_spec: Optional[Dict[str, Any]] = None
    follow_ups: List[str] = Field(default_factory=list)
    role: str = "business_analyst"


class RunQueryRequest(BaseModel):
    sql: str = Field(..., min_length=1, max_length=8000)
    question: Optional[str] = None


class RenameSessionRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)


class RoleAssignRequest(BaseModel):
    user_email: str = Field(..., min_length=3, max_length=254)
    role: str = Field(..., min_length=2, max_length=40)


class FeedbackRequest(BaseModel):
    rating: int = Field(..., ge=-1, le=1)
    session_id: Optional[str] = None
    message_id: Optional[str] = None
    comment: Optional[str] = Field(default=None, max_length=500)


class GlossaryRequest(BaseModel):
    term: str = Field(..., min_length=1, max_length=100)
    sql_definition: str = Field(..., min_length=1, max_length=1000)
    description: str = Field(..., min_length=1, max_length=500)
    example_question: Optional[str] = None
    example_sql: Optional[str] = None


class PinChartRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    chart_type: str = Field(..., min_length=2, max_length=20)
    x_key: str
    y_key: str
    data: List[Dict[str, Any]]
    sql_query: Optional[str] = None


class ShareReportRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    question: str
    answer: str
    sql_query: Optional[str] = None
    columns: List[str] = Field(default_factory=list)
    rows: List[Dict[str, Any]] = Field(default_factory=list)
    chart: Optional[Dict[str, Any]] = None


def _sse_event(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _require_admin_or_demo(ctx) -> None:
    if ctx.role != "admin" and not ctx.is_demo_mode:
        raise HTTPException(status_code=403, detail="Admin role required for this action.")


@router.get("/health")
def analyst_health():
    """Lightweight liveness endpoint."""
    return {"status": "online"}


@router.get("/me")
def get_current_user_profile(
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    """Return effective user identity, RBAC role, allowed tables, and role-specific prompts."""
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    policy = get_role_policy(ctx.role)
    return {
        "email": ctx.email,
        "role": policy.id,
        "role_label": policy.label,
        "role_description": policy.description,
        "pg_role": policy.pg_role,
        "allowed_tables": list(policy.allowed_tables),
        "suggested_prompts": list(policy.suggested_prompts),
        "demo_mode": ctx.is_demo_mode,
        "available_roles": list_roles(),
    }


@router.get("/roles")
def fetch_role_policies():
    return list_roles()


@router.get("/admin/roles")
def fetch_user_role_assignments(
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    _require_admin_or_demo(ctx)
    return list_user_roles()


@router.put("/admin/roles")
def assign_user_role(
    payload: RoleAssignRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    _require_admin_or_demo(ctx)
    assigned = set_user_role(payload.user_email, normalize_role(payload.role))
    return {"user_email": payload.user_email.strip().lower(), "role": assigned}


@router.get("/audit-logs")
def fetch_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    role: Optional[str] = Query(default=None),
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    role_filter = role if (ctx.role == "admin" or ctx.is_demo_mode) else ctx.role
    return get_audit_logs(limit=limit, role_filter=role_filter)


@router.post("/chat", response_model=ChatResponse)
def process_analyst_chat(
    request: Request,
    payload: ChatRequest,
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    ctx = resolve_user_context(
        authorization=authorization,
        fallback_email=payload.user_email,
        demo_role=x_demo_role,
    )
    check_rate_limit(request, ctx.email)

    if not session_belongs_to(payload.session_id, ctx.email):
        raise HTTPException(status_code=403, detail="Access denied to this chat session.")

    try:
        structured = run_structured_analyst_chat(
            message=message,
            session_id=payload.session_id,
            role=ctx.role,
            user_email=ctx.email,
        )
        metadata = {
            "sql": structured["sql"],
            "columns": structured["columns"],
            "rows": structured["rows"],
            "row_count": structured["row_count"],
            "execution_ms": structured["execution_ms"],
            "chart_spec": structured["chart_spec"],
            "follow_ups": structured["follow_ups"],
            "role": ctx.role,
        }
        msg_id = save_chat_turn(
            payload.session_id,
            ctx.email,
            message,
            structured["response"],
            metadata=metadata,
        )
        return ChatResponse(**structured, message_id=str(msg_id), role=ctx.role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/chat/stream")
def stream_analyst_chat(
    request: Request,
    payload: ChatRequest,
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    """Server-Sent Events (SSE) endpoint emitting step progress and final structured result."""
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    ctx = resolve_user_context(
        authorization=authorization,
        fallback_email=payload.user_email,
        demo_role=x_demo_role,
    )
    check_rate_limit(request, ctx.email)

    if not session_belongs_to(payload.session_id, ctx.email):
        raise HTTPException(status_code=403, detail="Access denied to this chat session.")

    policy = get_role_policy(ctx.role)

    def event_stream():
        try:
            yield _sse_event("step", {"step": f"Applying RBAC scope for {policy.label} ({len(policy.allowed_tables)} tables)..."})
            yield _sse_event("step", {"step": "Loading semantic glossary & generating SQL query..."})
            structured = run_structured_analyst_chat(
                message=message,
                session_id=payload.session_id,
                role=ctx.role,
                user_email=ctx.email,
            )
            yield _sse_event("step", {"step": "Preparing table & interactive visualization..."})
            metadata = {
                "sql": structured["sql"],
                "columns": structured["columns"],
                "rows": structured["rows"],
                "row_count": structured["row_count"],
                "execution_ms": structured["execution_ms"],
                "chart_spec": structured["chart_spec"],
                "follow_ups": structured["follow_ups"],
                "role": ctx.role,
            }
            msg_id = save_chat_turn(
                payload.session_id,
                ctx.email,
                message,
                structured["response"],
                metadata=metadata,
            )
            yield _sse_event(
                "result",
                {
                    **structured,
                    "message_id": str(msg_id),
                    "role": ctx.role,
                },
            )
        except Exception as exc:
            yield _sse_event("error", {"detail": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/query/run")
def run_custom_readonly_query(
    request: Request,
    payload: RunQueryRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    """Execute an edited read-only SQL query safely under the caller's RBAC role."""
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    check_rate_limit(request, ctx.email)
    ok, result = execute_safe_query(
        sql_query=payload.sql,
        role=ctx.role,
        user_email=ctx.email,
        question=payload.question or "Direct SQL editor execution",
    )
    if not ok:
        raise HTTPException(status_code=result.get("status_code", 400), detail=result["error"])
    return result


@router.get("/schema")
def fetch_database_schema_tree(
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    try:
        return get_interactive_schema(role=ctx.role)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read metadata map: {exc}") from exc


@router.get("/history")
def fetch_user_chat_history(
    user_email: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, description="Search term across titles and messages"),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    if not user_email and not authorization:
        raise HTTPException(status_code=400, detail="user_email or Authorization header is required.")
    try:
        return get_user_chat_history(ctx.email, search=q)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not retrieve user chat history: {exc}") from exc


@router.patch("/history/{session_id}")
def rename_chat_session(
    session_id: str,
    payload: RenameSessionRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    updated = rename_user_chat_session(session_id, ctx.email, payload.title)
    if not updated:
        raise HTTPException(status_code=404, detail="Session not found or access denied.")
    return {"status": "success", "session_id": session_id, "title": payload.title.strip()}


@router.delete("/history/{session_id}")
def remove_user_chat_session(
    session_id: str,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    if not user_email and not authorization:
        raise HTTPException(status_code=400, detail="user_email or Authorization header is required.")
    try:
        deleted = delete_user_chat_session(session_id, ctx.email)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not delete session: {exc}") from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found or access denied.")
    return {"status": "success", "message": f"Session {session_id} deleted"}


@router.get("/insights")
def get_ai_powered_insights(
    refresh: bool = Query(default=False),
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    try:
        return generate_dynamic_bi_insights(force_refresh=refresh, role=ctx.role)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/feedback")
def submit_query_feedback(
    payload: FeedbackRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    if payload.rating not in (-1, 1):
        raise HTTPException(status_code=400, detail="Rating must be 1 or -1.")
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    return save_feedback(
        user_email=ctx.email,
        rating=payload.rating,
        session_id=payload.session_id,
        message_id=payload.message_id,
        comment=payload.comment,
    )


@router.get("/glossary")
def fetch_glossary():
    return list_glossary_terms()


@router.post("/glossary")
def create_or_update_glossary(
    payload: GlossaryRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    term = upsert_glossary_term(
        term=payload.term,
        sql_definition=payload.sql_definition,
        description=payload.description,
        created_by=ctx.email,
        example_question=payload.example_question,
        example_sql=payload.example_sql,
    )
    invalidate_agent_cache()
    return term


@router.delete("/glossary/{term_id}")
def remove_glossary_term(term_id: int):
    if not delete_glossary_term(term_id):
        raise HTTPException(status_code=404, detail="Glossary term not found.")
    invalidate_agent_cache()
    return {"status": "success", "id": term_id}


@router.get("/pins")
def fetch_pinned_charts(
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    return list_pinned_charts(role=ctx.role)


@router.post("/pins")
def pin_chart_to_dashboard(
    payload: PinChartRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    return create_pinned_chart(
        user_email=ctx.email,
        role=ctx.role,
        title=payload.title,
        chart_type=payload.chart_type,
        x_key=payload.x_key,
        y_key=payload.y_key,
        data=payload.data,
        sql_query=payload.sql_query,
    )


@router.delete("/pins/{pin_id}")
def unpin_chart(
    pin_id: int,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    if not delete_pinned_chart(pin_id, ctx.role, ctx.email):
        raise HTTPException(status_code=404, detail="Pinned chart not found.")
    return {"status": "success", "id": pin_id}


@router.post("/share")
def create_shareable_report(
    payload: ShareReportRequest,
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    return create_shared_report(
        user_email=ctx.email,
        title=payload.title,
        question=payload.question,
        answer=payload.answer,
        sql_query=payload.sql_query,
        columns=payload.columns,
        rows=payload.rows,
        chart=payload.chart,
    )


@router.get("/share/{share_id}")
def read_shared_report(share_id: str):
    report = get_shared_report(share_id)
    if not report:
        raise HTTPException(status_code=404, detail="Shared report not found.")
    return report


@router.post("/dataset/upload")
async def upload_csv_dataset(
    file: UploadFile = File(...),
    user_email: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None, alias="X-Demo-Role"),
):
    """Safely ingest a CSV file into an isolated SQLite uploads DB and return preview data."""
    _ctx = resolve_user_context(authorization=authorization, user_email=user_email, demo_role=x_demo_role)
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported.")

    raw = await file.read()
    if len(raw) > _MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 5 MB limit.")

    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV file is missing a header row.")

    raw_rows = list(reader)
    if not raw_rows:
        raise HTTPException(status_code=400, detail="CSV file contains no data rows.")

    stem = _SAFE_IDENT_RE.sub("_", file.filename.rsplit(".", 1)[0]).strip("_").lower() or "dataset"
    table_name = f"csv_{stem}"
    cols = [_SAFE_IDENT_RE.sub("_", c).strip("_").lower() or f"col_{i}" for i, c in enumerate(reader.fieldnames)]

    uploads_db_path = get_chat_history_db_path().parent / "uploads.db"
    uploads_db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(uploads_db_path)) as conn:
        col_defs = ", ".join(f'"{c}" TEXT' for c in cols)
        conn.execute(f'DROP TABLE IF EXISTS "{table_name}"')
        conn.execute(f'CREATE TABLE "{table_name}" ({col_defs})')
        placeholders = ", ".join("?" for _ in cols)
        conn.executemany(
            f'INSERT INTO "{table_name}" VALUES ({placeholders})',
            [[row.get(orig, "") for orig in reader.fieldnames] for row in raw_rows[:5000]],
        )
        conn.commit()

    preview_rows = [{cols[i]: row.get(orig, "") for i, orig in enumerate(reader.fieldnames)} for row in raw_rows[:25]]
    return {
        "table_name": table_name,
        "columns": cols,
        "row_count": min(len(raw_rows), 5000),
        "preview": preview_rows,
        "database": "uploads.db",
    }
