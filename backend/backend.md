# QuerySense Backend — Technical Reference

FastAPI backend for **QuerySense (AI SQL Analyst)** providing role-scoped natural language to SQL execution, SSE progress streaming, read-only query guardrails, semantic glossary prompt injection, dynamic BI insights, persistent conversation memory, audit logging, shareable reports, and isolated CSV ingestion.

---

## 1. Quick Start

### Prerequisites
- Python `3.10+`
- Groq API key (`GROQ_API_KEY`)

### Setup & Run (Local)
```powershell
cd backend
python -m pip install -r requirements.txt
# Copy .env.example to .env and set GROQ_API_KEY
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Interactive API Docs
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Health check: `http://localhost:8000/api/v1/analyst/health`

### Production Server (Gunicorn + Uvicorn Workers)
```bash
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:${PORT:-8000}
```

### Seed Databases
```powershell
# Standard commerce + HR demo database (data/company.db)
python -m app.database.seed_db

# Blinkit-style quick-commerce demo database (data/blinkit_demo.db)
python -m app.database.seed_blinkit_db
```

---

## 2. Directory Structure

```text
backend/
├── Dockerfile                      # python:3.11-slim + Gunicorn (4 Uvicorn workers)
├── requirements.txt                # Runtime & test dependencies
├── .env.example                    # Environment variable template
├── .gitignore
├── backend.md                      # This reference
└── app/
    ├── __init__.py
    ├── main.py                     # FastAPI app, lifespan hook, CORS, router mounting
    ├── api/
    │   ├── __init__.py
    │   ├── router.py               # Mounts endpoints under /api/v1/analyst
    │   └── endpoints.py            # All REST & SSE route handlers + Pydantic models
    ├── core/
    │   ├── __init__.py
    │   ├── auth.py                 # Clerk RS256 JWT verification & Demo Mode context
    │   ├── rbac.py                 # Role policies, table allowlists, SQL access & LIMIT enforcement
    │   └── rate_limiter.py         # Sliding-window rate limiter (per IP + identity)
    ├── database/
    │   ├── __init__.py
    │   ├── connection.py           # Singleton read-only engine/SQLDatabase & path resolution
    │   ├── sql_guard.py            # Single-statement read-only SQL sanitizer/validator
    │   ├── query_runner.py         # Timeout-bounded query executor, chart inference & audit logger
    │   ├── chat_history_db.py      # Isolated app state DB CRUD & legacy migration
    │   ├── schema_viewer.py        # Role-filtered table/view introspection, row counts & FKs
    │   ├── seed_db.py              # Baseline e-commerce + HR seeder
    │   ├── company_hr_seed.py      # Idempotent HR tables & masked views migration
    │   ├── seed_blinkit_db.py      # Blinkit quick-commerce demo DB seeder (5,549 rows + 3 views)
    │   ├── postgres_init.sql       # PostgreSQL DDL + read-only roles + RLS example (standard)
    │   └── blinkit_postgres_init.sql # PostgreSQL DDL + read-only roles (Blinkit)
    ├── agent/
    │   ├── __init__.py
    │   ├── analyst.py              # Per-role cached LangChain agents & structured execution
    │   ├── insights_generator.py   # Role-partitioned cached BI KPI & chart generator
    │   ├── memory.py               # SQLite-backed per-request message history loader
    │   └── prompts.py              # Dialect-aware, RBAC + glossary system prompt builder
    └── tools/
        ├── __init__.py
        ├── optimizer.py            # Dialect-aware EXPLAIN / SQLite 3.x SCAN analyzer
        └── chart_generator.py      # Row parser & chart-type recommendation tool
```

---

## 3. Startup & Request Lifecycle

### Application `lifespan` (`app/main.py`)
1. On startup, if `DATABASE_URL` starts with `sqlite:`:
   - Resolves the filesystem path via `resolve_sqlite_path()`.
   - If missing, runs `seed_database()`.
   - If present, runs `ensure_hr_and_views_in_sqlite()` idempotently to add HR tables and masked views without dropping existing tables.
2. Calls `init_history_tables()` to create all 8 tables in `chat_history.db` and migrate legacy chat rows from `company.db` non-destructively (only when `chat_history.db` is empty).
3. On shutdown, calls `reset_connections()` to dispose cached SQLAlchemy engine pools cleanly.

### Request Pipeline (NL-to-SQL Chat)
```text
POST /api/v1/analyst/chat/stream
  1. Pydantic validates message (1..4000 chars) & session_id (1..128 chars)
  2. resolve_user_context()  -> verifies Bearer JWT (if configured/required) & resolves role
  3. check_rate_limit()      -> sliding-window 60 req/min per IP + user
  4. session_belongs_to()    -> prevents appending to another user's session_id (403)
  5. run_structured_analyst_chat()
       a. Loads role-scoped cached agent (invalidated on glossary hash change)
       b. Loads last 20 messages from chat_history.db via SQLiteReadOnlySessionHistory
       c. Injects role policy + Semantic Glossary into system prompt
       d. Executes LangChain tool loop (max_iterations=10) with guarded sql_db_query
       e. Extracts last successful SELECT/WITH SQL
       f. Re-runs via execute_safe_query() (LIMIT 200, 5s timeout, audit log, chart_spec)
  6. save_chat_turn()        -> stores prose + structured metadata_json in chat_history.db
  7. Streams SSE event: "result" (or "error")
```

Note: `POST /chat` is defined as a sync `def` (not `async def`) so FastAPI runs synchronous LangChain `.invoke()` calls on a worker threadpool without blocking the asyncio event loop.

---

## 4. Three-Database Isolation

| Database | Default Path / Env | Access Mode | Purpose |
|---|---|---|---|
| **Analytics DB** | `DATABASE_URL` (`data/company.db` or `data/blinkit_demo.db` or PostgreSQL) | **Read-only** | Business, ops, and HR data queried by the AI agent and SQL runner |
| **App State DB** | `CHAT_HISTORY_DB_PATH` (`data/chat_history.db`) | Read/Write | Sessions, messages, roles, audit logs, feedback, glossary, pins, shares |
| **Uploads Sandbox** | `<state_dir>/uploads.db` | Read/Write | Ad-hoc user-uploaded CSV tables (isolated from company tables) |

### App State DB Schema (`chat_history.db`)

| Table | Purpose | Key Columns |
|---|---|---|
| `user_chat_sessions` | User-owned chat threads | `session_id` (PK), `user_email`, `title`, `created_at`, `updated_at` |
| `chat_messages` | Turn storage + rich UI metadata | `id` (PK), `session_id` (FK CASCADE), `sender`, `content`, `timestamp`, `metadata_json` |
| `user_roles` | Persistent RBAC assignments | `user_email` (PK), `role`, `updated_at` |
| `query_audit_logs` | Every executed/blocked/denied SQL | `id`, `user_email`, `role`, `question`, `sql_query`, `status`, `row_count`, `execution_ms`, `error_message`, `created_at` |
| `query_feedback` | Thumbs up (`1`) / down (`-1`) | `id`, `session_id`, `message_id`, `user_email`, `rating`, `comment`, `created_at` |
| `semantic_glossary` | Business metric definitions & few-shot SQL | `id`, `term` (UNIQUE), `sql_definition`, `description`, `example_question`, `example_sql`, `created_by`, `created_at` |
| `pinned_charts` | Charts pinned from chat to BI dashboard | `id`, `user_email`, `role`, `title`, `chart_type`, `x_key`, `y_key`, `data_json`, `sql_query`, `created_at` |
| `shared_reports` | Read-only shareable snapshots | `share_id` (PK), `user_email`, `title`, `question`, `answer`, `sql_query`, `columns_json`, `rows_json`, `chart_json`, `created_at` |

`PRAGMA foreign_keys = ON` is enabled on every SQLite state connection. All connections use `contextlib.closing(...)` so handles never leak.

---

## 5. Module Reference

### `app/core/`
- **`auth.py`**
  - `is_auth_required()` — reads `AUTH_REQUIRED` (default `false`).
  - `is_demo_mode_enabled()` — **always returns `False`** if `AUTH_REQUIRED=true`; otherwise reads `DEMO_MODE` (default `true`).
  - `_verify_clerk_bearer_token(token)` — verifies RS256 Clerk JWT using `PyJWT[crypto]` and either `CLERK_JWT_KEY` or `CLERK_JWKS_URL` (+ optional `CLERK_ISSUER`, `CLERK_AUDIENCE`). Fails closed with `503` if libraries or keys are missing.
  - `resolve_user_context(...)` — returns `UserContext(email, role, is_demo_mode)`. Role precedence: `X-Demo-Role` (only when `demo_mode=True`) → JWT role claim → `user_roles` DB lookup → `business_analyst`.
- **`rbac.py`**
  - Defines 5 immutable `RolePolicy` records: `business_analyst`, `product_manager`, `sales_manager`, `hr_manager`, `admin`.
  - `extract_referenced_tables(sql_without_literals)` — parses `FROM`/`JOIN` targets, strips schema prefixes (`public.orders` → `orders`), and ignores CTE aliases.
  - `check_sql_access(sql_without_literals, role)` — rejects any table/view not in the role's allowlist with a descriptive `403` error.
  - `enforce_row_limit(sql, max_rows=200)` — appends `LIMIT 200` when no `LIMIT` clause exists.
- **`rate_limiter.py`**
  - Thread-safe sliding-window deque keyed by `client_ip:identity`, returning HTTP `429` when `RATE_LIMIT_PER_MINUTE` (default `60`) is exceeded.

### `app/database/`
- **`connection.py`**
  - Loads `backend/.env` explicitly regardless of working directory.
  - `resolve_sqlite_path(db_url)` handles `sqlite:///rel`, `sqlite:////unix/abs`, and Windows `sqlite:///D:/...` URLs cleanly while stripping query params.
  - `get_engine()` returns a **cached singleton** SQLAlchemy engine. For existing SQLite files, connects via `?mode=ro` URI and sets `PRAGMA query_only = ON`.
  - `get_db_connection()` returns a cached `SQLDatabase` excluding internal tables (`user_chat_sessions`, `chat_messages`).
- **`sql_guard.py`**
  - `strip_comments_and_strings(sql)` removes `--` line comments, `/* */` block comments, and replaces string/quoted literals so keywords inside strings (e.g., `SELECT 'DELETE FROM orders'`) are not false-positives.
  - `validate_readonly_sql(raw_sql)` strips optional markdown fences, permits at most one trailing `;`, rejects stacked queries (`;`), enforces leading `SELECT` or `WITH`, and blocks `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `REPLACE`, `TRUNCATE`, `ATTACH`, `DETACH`, `VACUUM`, `REINDEX`, `PRAGMA`, `GRANT`, `REVOKE`, `MERGE`, `CALL`, `EXEC`, `EXECUTE`, `LOAD_EXTENSION`, `INTO OUTFILE`.
- **`query_runner.py`**
  - `execute_safe_query(sql_query, role, user_email, question, max_rows=200, timeout_seconds=5.0)` runs the full safety pipeline: `validate_readonly_sql` → `check_sql_access` → `enforce_row_limit` → timeout execution (SQLite `set_progress_handler` / Postgres `SET LOCAL statement_timeout` + `SET LOCAL ROLE`) → JSON-safe row serialization → `infer_chart_spec()` → `log_query_audit()`.
  - Audit statuses: `success`, `denied_rbac`, `blocked_unsafe`, `error`.
  - `infer_chart_spec()` picks `area` (date-like X labels), `pie` (<= 6 non-negative rows), `bar` (categorical), or `scatter` (two numeric columns).
- **`schema_viewer.py`**
  - Returns `{ dialect, role, tables, row_counts, table_kinds, relationships }` filtered strictly to `role`'s allowed tables and views (excluding `sqlite_*` and internal chat tables).
- **`seed_blinkit_db.py`**
  - Deterministic (`random.Random(2025)`) generator creating `data/blinkit_demo.db`:
    - `dark_stores` (8), `delivery_partners` (24), `categories` (8), `products` (40), `inventory` (320), `coupons` (6), `customers` (120), `orders` (1,200), `order_items` (3,567), `departments` (6), `employees` (30), `salaries` (30), `attendance` (180), plus views `v_customers_anonymized`, `v_product_metrics`, `v_store_sla_metrics`.

### `app/agent/`
- **`analyst.py`**
  - Caches one `RunnableWithMessageHistory` agent per normalized role alongside `_glossary_signature()`. Adding/editing/deleting a glossary term invalidates the cache automatically.
  - Builds a role-scoped `SQLDatabase(engine=get_engine(), include_tables=allowed, view_support=True)` and replaces LangChain's default `sql_db_query` tool with a guarded wrapper enforcing `sql_guard` + `rbac` + `enforce_row_limit`.
  - `run_structured_analyst_chat()` runs the agent with `return_intermediate_steps=True`, extracts the last successful SQL query, re-executes it through `execute_safe_query()` for exact JSON rows & charts, and returns `{ response, sql, columns, rows, row_count, execution_ms, chart_spec, follow_ups }`.
- **`memory.py`**
  - `SQLiteReadOnlySessionHistory` loads the latest `MAX_HISTORY_MESSAGES = 20` turns from `chat_history.db` on every request. Safe across restarts and multi-worker Gunicorn (`-w 4`), with zero unbounded memory growth.
- **`prompts.py`**
  - Formats system prompt with database `dialect`, `role_label`, `role_description`, `allowed_tables`, and `glossary_context`. Instructs the LLM to refuse unauthorized requests and output closed ```` ```sql ```` blocks.
- **`insights_generator.py`**
  - Caches generated BI specs **per role** (`_cached_insights[role]`) with TTL `INSIGHTS_CACHE_TTL` (default `300s`).
  - Validates every LLM-generated KPI and chart query with `validate_readonly_sql()` and `check_sql_access()`.
  - Safely extracts JSON via `json.JSONDecoder().raw_decode()`. Supports `bar`, `area`, `line`, `pie`.

### `app/tools/`
- **`optimizer.py`**
  - Validates query via `sql_guard`, runs `EXPLAIN QUERY PLAN` (SQLite) or `EXPLAIN` (Postgres/MySQL).
  - Detects SQLite 3.x full scans using `\bSCAN(?:\s+TABLE)?\s+([A-Za-z_][\w]*)` (handles both `SCAN orders` and legacy `SCAN TABLE orders`), Postgres `Seq Scan on <table>`, and MySQL `ALL`.
- **`chart_generator.py`**
  - Parses JSON or Python literal lists of tuples/dicts and recommends `area`, `pie`, or `bar` (or `should_render_chart: false` for non-chartable results).

---

## 6. RBAC Role Permission Matrix

| Role ID | Label | PG Role | Allowed Objects (Blinkit Schema) |
|---|---|---|---|
| `business_analyst` | Business Analyst | `role_ba` | `categories`, `coupons`, `dark_stores`, `inventory`, `order_items`, `orders`, `products`, `v_customers_anonymized`, `v_store_sla_metrics` |
| `product_manager` | Product Manager | `role_pm` | `categories`, `coupons`, `inventory`, `order_items`, `products`, `v_product_metrics` |
| `sales_manager` | Sales Manager | `role_sales` | `customers`, `categories`, `coupons`, `dark_stores`, `delivery_partners`, `order_items`, `orders`, `products`, `v_store_sla_metrics` |
| `hr_manager` | HR Manager | `role_hr` | `departments`, `employees`, `salaries`, `attendance` |
| `admin` | Admin | `role_admin` | All 16 tables & views (read-only) + `/admin/roles` + global `/audit-logs` |

Note: `schema_viewer.py` only returns objects that actually exist in the active DB, so `rbac.py` works seamlessly on both `company.db` and `blinkit_demo.db`.

---

## 7. Complete API Reference

Base URL: `/api/v1/analyst` (root health also at `/`, `/api/v1`, `/api/v1/`).

Auth headers accepted on all analyst routes:
- `Authorization: Bearer <clerk_jwt>` (mandatory when `AUTH_REQUIRED=true`)
- `X-Demo-Role: <role_id>` (active only when `DEMO_MODE=true` and `AUTH_REQUIRED=false`)

| Method | Path | Body / Params | Response / Notes |
|---|---|---|---|
| `GET` | `/health` | — | `{"status": "online"}` (zero DB reflection) |
| `GET` | `/me` | `?user_email=` | Effective `email`, `role`, `role_label`, `pg_role`, `allowed_tables`, `suggested_prompts`, `demo_mode`, `available_roles` |
| `GET` | `/roles` | — | List of all 5 `RolePolicy` objects |
| `GET` | `/admin/roles` | `?user_email=` | All `user_roles` rows (requires `admin` or `demo_mode`) |
| `PUT` | `/admin/roles` | `{"user_email", "role"}` | Upsert user role (requires `admin` or `demo_mode`) |
| `GET` | `/audit-logs` | `?limit=100&role=` | Query audit logs (`admin`/demo sees all; others scoped to own role) |
| `POST` | `/chat` | `{"message", "session_id", "user_email?"}` | Returns `ChatResponse`: `response`, `message_id`, `sql`, `columns`, `rows`, `row_count`, `execution_ms`, `chart_spec`, `follow_ups`, `role` (`403` on session mismatch, `429` on rate limit) |
| `POST` | `/chat/stream` | `{"message", "session_id", "user_email?"}` | `text/event-stream` emitting `event: step`, `event: result`, `event: error` |
| `POST` | `/query/run` | `{"sql", "question?"}` | Direct safe SQL execution returning `sql`, `columns`, `rows`, `row_count`, `execution_ms`, `chart_spec` (`400` unsafe/SQL error, `403` RBAC denied) |
| `GET` | `/schema` | `?user_email=` | Role-scoped `{ dialect, role, tables, row_counts, table_kinds, relationships }` |
| `GET` | `/insights` | `?refresh=false` | Role-scoped `{ role, role_label, summary, kpis, charts }` (cached per role) |
| `GET` | `/history` | `?user_email=&q=` | User's sessions & messages with optional substring search across titles and message contents |
| `PATCH` | `/history/{session_id}` | `{"title"}` | Owner-scoped session rename (`404` if missing/not owned) |
| `DELETE` | `/history/{session_id}` | `?user_email=` | Owner-scoped deletion (`404` if missing/not owned) |
| `POST` | `/feedback` | `{"rating": 1\|-1, "session_id?", "message_id?", "comment?"}` | Records user rating in `query_feedback` |
| `GET` | `/glossary` | — | Lists all Semantic Layer terms |
| `POST` | `/glossary` | `{"term", "sql_definition", "description", "example_question?", "example_sql?"}` | Upserts term and invalidates cached agents |
| `DELETE` | `/glossary/{term_id}` | — | Deletes term (`404` if not found) and invalidates agent cache |
| `GET` | `/pins` | `?user_email=` | Lists pinned charts for caller's role (`admin` sees all) |
| `POST` | `/pins` | `{"title", "chart_type", "x_key", "y_key", "data", "sql_query?"}` | Pins a chart to the BI dashboard |
| `DELETE` | `/pins/{pin_id}` | `?user_email=` | Unpins chart (`404` if missing/unauthorized) |
| `POST` | `/share` | `{"title", "question", "answer", "sql_query?", "columns?", "rows?", "chart?"}` | Creates snapshot returning `{"share_id", "created_at"}` |
| `GET` | `/share/{share_id}` | — | Reads snapshot (`404` if not found) |
| `POST` | `/dataset/upload` | multipart `file` (`.csv`) | Validates UTF-8 & <= 5 MB, sanitizes table/column names, loads up to 5,000 rows into `uploads.db`, returns preview |

### SSE Stream Format Example (`/chat/stream`)
```text
event: step
data: {"step": "Applying RBAC scope for Business Analyst (9 tables)..."}

event: step
data: {"step": "Loading semantic glossary & generating SQL query..."}

event: step
data: {"step": "Preparing table & interactive visualization..."}

event: result
data: {"response": "...", "sql": "SELECT ...", "columns": [...], "rows": [...], "row_count": 8, "execution_ms": 1.4, "chart_spec": {...}, "follow_ups": [...], "message_id": "54", "role": "business_analyst"}
```

---

## 8. Environment Variables (`backend/.env`)

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | Yes | — | Groq API key for LLM inference |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` | Override Groq model (e.g., `llama-3.3-70b-versatile`) |
| `DATABASE_URL` | No | `sqlite:///data/company.db` | SQLAlchemy URI for the read-only analytics DB (SQLite or PostgreSQL) |
| `CHAT_HISTORY_DB_PATH` | No | `<analytics_dir>/chat_history.db` | Path to the isolated app state SQLite DB |
| `CORS_ORIGINS` | No | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed origins (credentials disabled if `*`) |
| `AUTH_REQUIRED` | No | `false` | Set `true` in production to enforce RS256 Clerk JWTs |
| `DEMO_MODE` | No | `true` | Enables `X-Demo-Role` header (automatically `false` when `AUTH_REQUIRED=true`) |
| `CLERK_JWKS_URL` | Prod | — | Clerk JWKS endpoint for JWT signature verification |
| `CLERK_JWT_KEY` | Alt Prod | — | PEM public key (alternative to JWKS URL) |
| `CLERK_ISSUER` | Prod | — | Expected JWT `iss` claim |
| `CLERK_AUDIENCE` | No | — | Optional expected JWT `aud` claim |
| `RATE_LIMIT_PER_MINUTE` | No | `60` | Sliding-window limit per client IP + user (`0` disables) |
| `INSIGHTS_CACHE_TTL` | No | `300` | Seconds to cache per-role BI insights |
| `AGENT_VERBOSE` | No | `false` | Enables LangChain executor stdout logging |
| `PORT` | No | `8000` | Server listen port |

---

## 9. Switching to Centralized PostgreSQL (Production)

1. Uncomment and install optional packages in `backend/requirements.txt`:
   ```bash
   pip install psycopg2-binary "PyJWT[crypto]"
   ```
2. Start PostgreSQL (or use the `postgres:16-alpine` service in `../docker-compose.yml`) and initialize schema + read-only roles:
   ```bash
   # Standard schema:
   psql "$DATABASE_URL" -f app/database/postgres_init.sql
   # Or Blinkit quick-commerce schema:
   psql "$DATABASE_URL" -f app/database/blinkit_postgres_init.sql
   ```
3. Configure production environment:
   ```env
   DATABASE_URL="postgresql://querysense:strong_password@host:5432/company_db"
   AUTH_REQUIRED=true
   DEMO_MODE=false
   CLERK_JWKS_URL="https://your-instance.clerk.accounts.dev/.well-known/jwks.json"
   CLERK_ISSUER="https://your-instance.clerk.accounts.dev"
   CORS_ORIGINS="https://your-frontend.example.com"
   ```
4. **Optional RLS:** Uncomment the `ALTER TABLE customers ENABLE ROW LEVEL SECURITY` block in `postgres_init.sql` to enforce row-level filtering (e.g., Sales Managers restricted by `country`).

> **Note:** When migrating to multi-instance horizontal scaling, move `chat_history.db` tables to managed PostgreSQL and `rate_limiter.py` / `_cached_insights` to Redis.

---

## 10. Testing

Run from the repository root:
```powershell
pytest -v
```

`tests/test_main.py` runs 9 tests using an isolated temporary `CHAT_HISTORY_DB_PATH`:
1. Root & `/analyst/health` liveness checks
2. Role-scoped `/schema` excluding internal chat tables and sensitive PII/HR tables
3. `sql_guard` validation (fences, CTEs, string literals, stacked/DML/PRAGMA/ATTACH blocking) + RBAC table matrix + `enforce_row_limit`
4. Direct `/query/run` execution, chart inference, `403` denial, and `query_audit_logs` recording
5. Engine-level read-only enforcement rejecting `CREATE TABLE`
6. `optimizer.py` detecting SQLite 3.x `SCAN orders` and blocking mutations
7. Chat history ownership isolation, rename, search, memory rehydration, and owner-only delete (`404` on mismatch)
8. `/me`, `/admin/roles`, `/glossary` CRUD, `/pins` CRUD, `/share` snapshot roundtrip, `/feedback`, and `/dataset/upload` CSV ingestion
9. `chart_generator.py` inference, `_extract_json_object()` parsing, and no duplicate `/api/v1` route registrations

Syntax lint check (matches CI):
```bash
flake8 backend --exclude=backend/ai_sql,backend/venv,backend/.venv --count --select=E9,F63,F7,F82 --show-source --statistics
```

---

## 11. Known Limitations & Hardening Notes

- **SQL table extraction is regex-based:** `rbac.py` handles standard `FROM`/`JOIN` clauses, schema prefixes, and CTE aliases well, while PostgreSQL's native `GRANT SELECT` roles provide the hard database boundary. For complex nested SQL on SQLite, consider upgrading `extract_referenced_tables()` to `sqlglot` AST parsing.
- **CSV uploads stay sandboxed:** Uploaded CSVs live in `uploads.db` for previewing and do not join into the centralized RBAC analytics engine.
- **SQLite concurrency:** Fine for local development and demos; use PostgreSQL for concurrent multi-user production deployments.
