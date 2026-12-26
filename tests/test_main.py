import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("GROQ_API_KEY", "gsk_dummy_key_for_ci_testing_1234567890")
os.environ["DEMO_MODE"] = "true"
_TEST_TMPDIR = tempfile.TemporaryDirectory()
os.environ["CHAT_HISTORY_DB_PATH"] = str(Path(_TEST_TMPDIR.name) / "test_chat_history.db")

root_dir = Path(__file__).resolve().parent.parent
backend_dir = root_dir / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))
if str(root_dir) not in sys.path:
    sys.path.insert(1, str(root_dir))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.agent.insights_generator import _extract_json_object  # noqa: E402
from app.agent.memory import get_chat_session_history  # noqa: E402
from app.core.rbac import check_sql_access, enforce_row_limit  # noqa: E402
from app.database.chat_history_db import (  # noqa: E402
    delete_user_chat_session,
    get_user_chat_history,
    save_chat_turn,
    session_belongs_to,
)
from app.database.company_hr_seed import ensure_hr_and_views_in_sqlite  # noqa: E402
from app.database.connection import get_db_connection, get_engine  # noqa: E402
from app.database.sql_guard import validate_readonly_sql  # noqa: E402
from app.main import app  # noqa: E402
from app.tools.chart_generator import suggest_chart_json  # noqa: E402
from app.tools.optimizer import analyze_query_performance  # noqa: E402

# Ensure HR tables and masked views exist in SQLite before running API checks
ensure_hr_and_views_in_sqlite()
client = TestClient(app)


def test_read_root_and_health():
    res = client.get("/")
    assert res.status_code == 200
    assert res.json()["status"] == "online"

    health = client.get("/api/v1/analyst/health")
    assert health.status_code == 200
    assert health.json()["status"] == "online"


def test_schema_excludes_internal_tables_and_scopes_by_role():
    ba_res = client.get("/api/v1/analyst/schema", headers={"X-Demo-Role": "business_analyst"})
    assert ba_res.status_code == 200
    ba_data = ba_res.json()
    assert "dialect" in ba_data
    assert "row_counts" in ba_data
    assert "user_chat_sessions" not in ba_data["tables"]
    assert "chat_messages" not in ba_data["tables"]
    assert "v_customers_anonymized" in ba_data["tables"]
    assert "customers" not in ba_data["tables"]
    assert "salaries" not in ba_data["tables"]

    hr_res = client.get("/api/v1/analyst/schema", headers={"X-Demo-Role": "hr_manager"})
    assert hr_res.status_code == 200
    hr_tables = hr_res.json()["tables"]
    assert "employees" in hr_tables
    assert "salaries" in hr_tables
    assert "orders" not in hr_tables


def test_sql_guard_and_rbac_enforcement():
    ok, sql = validate_readonly_sql("```sql\nSELECT * FROM orders;\n```")
    assert ok is True
    assert sql == "SELECT * FROM orders"
    assert enforce_row_limit(sql, max_rows=50).endswith("LIMIT 50")

    ok_cte, _ = validate_readonly_sql("WITH x AS (SELECT 1 AS a) SELECT * FROM x")
    assert ok_cte is True

    ok_lit, _ = validate_readonly_sql("SELECT 'DELETE FROM orders' AS note FROM customers")
    assert ok_lit is True

    for bad in [
        "DELETE FROM orders",
        "DROP TABLE customers",
        "SELECT 1; DROP TABLE orders",
        "PRAGMA writable_schema = ON",
        "ATTACH DATABASE 'evil.db' AS evil",
        "SELECT * FROM orders -- comment\n; UPDATE orders SET status='Cancelled'",
    ]:
        allowed, _reason = validate_readonly_sql(bad)
        assert allowed is False, f"Expected blocked SQL: {bad}"

    # RBAC checks
    assert check_sql_access("SELECT * FROM salaries", "business_analyst")[0] is False
    assert check_sql_access("SELECT * FROM orders", "hr_manager")[0] is False
    assert check_sql_access("SELECT * FROM customers", "product_manager")[0] is False
    assert check_sql_access("SELECT * FROM customers", "sales_manager")[0] is True
    assert check_sql_access("SELECT * FROM salaries", "hr_manager")[0] is True
    assert check_sql_access("SELECT * FROM salaries", "admin")[0] is True


def test_query_runner_and_audit_logs():
    # Allowed query for BA
    res = client.post(
        "/api/v1/analyst/query/run",
        json={"sql": "SELECT c.category_name, COUNT(*) AS product_count FROM products p JOIN categories c ON p.category_id = c.category_id GROUP BY c.category_name"},
        headers={"X-Demo-Role": "business_analyst"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "category_name" in body["columns"]
    assert body["row_count"] >= 1
    assert body["chart_spec"] is not None

    # Forbidden query for BA must return 403
    denied = client.post(
        "/api/v1/analyst/query/run",
        json={"sql": "SELECT * FROM salaries"},
        headers={"X-Demo-Role": "business_analyst"},
    )
    assert denied.status_code == 403

    # Audit log recorded both
    logs = client.get("/api/v1/analyst/audit-logs", headers={"X-Demo-Role": "admin"})
    assert logs.status_code == 200
    statuses = {entry["status"] for entry in logs.json()}
    assert "success" in statuses
    assert "denied_rbac" in statuses


def test_analytics_db_is_read_only_and_hides_chat_tables():
    db = get_db_connection()
    usable = set(db.get_usable_table_names())
    assert "user_chat_sessions" not in usable
    assert "chat_messages" not in usable

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        try:
            with engine.connect() as conn:
                conn.execute(text("CREATE TABLE __should_fail (id INT)"))
                conn.commit()
            assert False, "Write statement unexpectedly succeeded on read-only analytics engine!"
        except Exception:
            pass


def test_optimizer_detects_sqlite_full_table_scan():
    # Filter on an unindexed column so SQLite must perform a full SCAN on both company.db and blinkit_demo.db
    output = analyze_query_performance.invoke({"sql_query": "SELECT * FROM orders WHERE total_amount > 10"})
    assert "Raw Plan Analysis" in output
    assert "Detected full table scan on: orders" in output

    rejected = analyze_query_performance.invoke({"sql_query": "DELETE FROM orders"})
    assert rejected.startswith("Error:")


def test_chat_history_isolation_rename_search_and_delete():
    sid = "test-session-owner-1"
    save_chat_turn(sid, "alice@example.com", "How many customers?", "There are 10 customers.")

    assert session_belongs_to(sid, "alice@example.com") is True
    assert session_belongs_to(sid, "bob@example.com") is False

    # Rename & search
    rename_res = client.patch(
        f"/api/v1/analyst/history/{sid}",
        params={"user_email": "alice@example.com"},
        json={"title": "Customer Count Check"},
    )
    assert rename_res.status_code == 200
    search_res = client.get("/api/v1/analyst/history", params={"user_email": "alice@example.com", "q": "Customer Count"})
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1

    # Bob must NOT delete Alice's session
    assert delete_user_chat_session(sid, "bob@example.com") is False
    assert client.delete(f"/api/v1/analyst/history/{sid}", params={"user_email": "bob@example.com"}).status_code == 404

    rehydrated = get_chat_session_history(sid)
    assert len(rehydrated.messages) == 2

    assert client.delete(f"/api/v1/analyst/history/{sid}", params={"user_email": "alice@example.com"}).status_code == 200
    assert get_user_chat_history("alice@example.com") == []


def test_me_roles_glossary_pins_share_feedback_and_csv_upload():
    me = client.get("/api/v1/analyst/me", headers={"X-Demo-Role": "hr_manager"})
    assert me.status_code == 200
    assert me.json()["role"] == "hr_manager"

    # Admin role assignment
    assign = client.put(
        "/api/v1/analyst/admin/roles",
        json={"user_email": "carol@company.com", "role": "sales_manager"},
        headers={"X-Demo-Role": "admin"},
    )
    assert assign.status_code == 200
    assert assign.json()["role"] == "sales_manager"

    # Glossary CRUD
    term = client.post(
        "/api/v1/analyst/glossary",
        json={"term": "Test Metric", "sql_definition": "COUNT(*)", "description": "Counts rows"},
    )
    assert term.status_code == 200
    tid = term.json()["id"]
    assert client.delete(f"/api/v1/analyst/glossary/{tid}").status_code == 200

    # Pin CRUD
    pin = client.post(
        "/api/v1/analyst/pins",
        json={
            "title": "Demo Pin",
            "chart_type": "bar",
            "x_key": "label",
            "y_key": "value",
            "data": [{"label": "A", "value": 10}],
        },
        headers={"X-Demo-Role": "business_analyst"},
    )
    assert pin.status_code == 200
    pid = pin.json()["id"]
    assert len(client.get("/api/v1/analyst/pins", headers={"X-Demo-Role": "business_analyst"}).json()) >= 1
    assert client.delete(f"/api/v1/analyst/pins/{pid}", headers={"X-Demo-Role": "business_analyst"}).status_code == 200

    # Shareable report
    share = client.post(
        "/api/v1/analyst/share",
        json={
            "title": "Sales Snapshot",
            "question": "Total sales?",
            "answer": "Total sales were $1000.",
            "sql_query": "SELECT 1000 AS total",
        },
    )
    assert share.status_code == 200
    share_id = share.json()["share_id"]
    read_back = client.get(f"/api/v1/analyst/share/{share_id}")
    assert read_back.status_code == 200
    assert read_back.json()["title"] == "Sales Snapshot"

    # Feedback
    fb = client.post("/api/v1/analyst/feedback", json={"rating": 1})
    assert fb.status_code == 200

    # CSV upload
    csv_bytes = b"region,sales\nNorth,120\nSouth,240\n"
    up = client.post(
        "/api/v1/analyst/dataset/upload",
        files={"file": ("regions.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 200
    assert up.json()["table_name"] == "csv_regions"
    assert up.json()["row_count"] == 2


def test_chart_generator_and_insights_json_and_no_duplicate_routes():
    ts = json.dumps([["2024-01", 100.0], ["2024-02", 150.0], ["2024-03", 120.0]])
    spec = json.loads(suggest_chart_json.invoke({"query_result": ts}))
    assert spec["should_render_chart"] is True
    assert spec["type"] == "area"

    raw = 'Here is the JSON:\n```json\n{"kpis": [], "charts": [], "summary": "ok"}\n```\nDone.'
    assert _extract_json_object(raw)["summary"] == "ok"

    api_root_routes = [
        r for r in app.routes if getattr(r, "path", None) == "/api/v1" and "GET" in getattr(r, "methods", set())
    ]
    assert len(api_root_routes) == 1
