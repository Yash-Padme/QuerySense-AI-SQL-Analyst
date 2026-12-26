<div align="center">

# QuerySense — AI SQL Analyst

### Role-Aware, Full-Stack Natural Language Analytics Platform

![CI/CD Pipeline](https://github.com/hirdeshds/ai-sql-analyst/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-22%2B-339933?logo=nodedotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-14-000000?logo=nextdotjs&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-0.3-1C3C3C?logo=langchain&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue.svg)

*Ask business questions in plain English — receive instant, RBAC-enforced, read-only SQL queries, sortable/exportable tables, interactive charts, executive insights, and performance advice.*

---

[Features](#features) · [Architecture](#system-architecture) · [RBAC Roles](#role-based-access-control-rbac) · [Quick Start](#quick-start) · [Blinkit Demo DB](#blinkit-quick-commerce-demo-database) · [API Reference](#api-reference) · [Deployment](#deployment)

</div>

---

## Features

| Category | Capability | Description |
|---|---|---|
| **AI SQL Agent** | Tool-Calling NL-to-SQL | LangChain `create_openai_tools_agent` powered by Groq (`openai/gpt-oss-120b` by default; configurable via `GROQ_MODEL`) that inspects schema, writes dialect-aware SQL, self-corrects errors, and summarizes insights |
| **RBAC & Security** | 4-Layer Defense-in-Depth | Role-based access control for **Business Analyst**, **Product Manager**, **Sales Manager**, **HR Manager**, and **Admin**, backed by `sql_guard.py`, `rbac.py`, agent table scoping, and engine-level read-only connections (SQLite `?mode=ro` / PostgreSQL `GRANT SELECT` roles) |
| **Streaming UX** | SSE Progress + Stop Button | `POST /api/v1/analyst/chat/stream` emits real-time progress steps with `AbortController` cancellation |
| **Interactive Data** | Sortable Table + Live SQL Editor | Filter, sort, paginate, export **CSV/JSON**, or click **Edit & Run** to tweak and re-execute SQL safely under the same RBAC rules |
| **Visualizations** | Inline Charts & BI Dashboard | Automatic Recharts rendering (`bar`, `line`, `area`, `pie`, `scatter`) with live chart-type switcher, **Pin to BI** support, and role-scoped AI insights dashboard with TTL caching & manual refresh |
| **ER Schema Graph** | Dagre + React Flow Visualizer | Auto-laid-out relational diagram showing PK/NN badges, `VIEW` distinctions, exact row counts, `source_col -> target_col` FK labels, live search, and **Ask AI about table** shortcuts |
| **Semantic Layer** | Business Glossary | Define reusable KPI formulas (e.g., *Revenue* excludes cancelled/pending orders) and verified SQL examples that auto-inject into the agent prompt and invalidate agent caches on update |
| **Collaboration** | Shareable Reports | Snapshot any insight to a read-only link (`/share/[id]`) with question, SQL, answer, table, and chart |
| **Persistence** | Isolated App State DB | Dedicated `chat_history.db` stores user sessions (search, inline rename, delete), persistent agent memory across Gunicorn workers, feedback (thumbs up/down), user roles, pinned charts, shared reports, and query audit logs |
| **Ad-Hoc Data** | CSV Upload Sandbox | Upload UTF-8 CSV files (up to 5 MB) into an isolated `uploads.db` with instant table preview without touching company tables |
| **Observability** | Audit Logs & Guardrails | Automatic `LIMIT 200` injection, 5-second query timeouts, sliding-window rate limiting (`60 req/min`), and full audit trail (`success`, `denied_rbac`, `blocked_unsafe`, `error`) |
| **Auth & Theme** | Clerk + Light/Dark Mode | Clerk authentication with optional RS256 backend JWT verification (`AUTH_REQUIRED=true`) and unified Light/Dark CSS variable theming |

---

## System Architecture

```mermaid
flowchart TB
    subgraph CLIENT["CLIENT LAYER — Next.js 14 (TypeScript)"]
        direction LR
        UI["ChatInterface · ChatMessage\nInlineChart · DataTable"]
        MODALS["SchemaModal (Dagre) · InsightsModal\nGlossaryModal · AdminModal · UploadModal"]
        SIDEBAR["Sidebar (RBAC Role Switcher,\nHistory Search/Rename, Theme)"]
        SHARE["/share/[id] Read-Only Report"]
    end

    subgraph API["API GATEWAY — FastAPI / Gunicorn"]
        AUTH["auth.py (Clerk JWT / Demo Role)"]
        RL["rate_limiter.py (60 req/min)"]
        ROUTES["REST + SSE Endpoints\n/api/v1/analyst/*"]
    end

    subgraph GUARD["SECURITY & INTELLIGENCE"]
        RBAC["rbac.py (Role Allowlists)"]
        GUARD_SQL["sql_guard.py (Read-Only Check)"]
        AGENT["analyst.py (Per-Role Cached Agent)\n+ Groq LLM + Semantic Glossary"]
        RUNNER["query_runner.py (LIMIT 200, 5s Timeout,\nChart Inference, Audit Log)"]
        OPT["optimizer.py (EXPLAIN / SCAN Check)"]
    end

    subgraph DATA["ISOLATED DATA LAYER"]
        DB_BIZ["Analytics DB (Read-Only)\nPostgreSQL 16 or SQLite\n(company.db / blinkit_demo.db)"]
        DB_STATE["App State DB (chat_history.db)\nSessions · Memory · Roles · Audit Logs\nGlossary · Pins · Shares · Feedback"]
        DB_UP["Uploads Sandbox (uploads.db)\nAd-Hoc CSV Tables"]
    end

    CLIENT -- "HTTP / SSE + Bearer JWT" --> API
    API --> GUARD
    AGENT --> DB_BIZ
    RUNNER --> DB_BIZ
    OPT --> DB_BIZ
    ROUTES --> DB_STATE
    RUNNER --> DB_STATE
    ROUTES --> DB_UP
```

### Three-Database Isolation
1. **Analytics DB (`DATABASE_URL`)** — Business, quick-commerce ops, and HR data opened **strictly read-only** (`?mode=ro` + `PRAGMA query_only = ON` on SQLite; `GRANT SELECT` roles + `SET LOCAL ROLE` on PostgreSQL).
2. **App State DB (`chat_history.db`)** — Chat history, memory snapshots, RBAC role assignments, audit logs, semantic glossary, pinned charts, feedback, and shared reports. Physically invisible to the SQL agent.
3. **Uploads Sandbox (`uploads.db`)** — Isolated storage for user-uploaded CSV files.

---

## Role-Based Access Control (RBAC)

Permissions are enforced at the **application layer (`rbac.py` + `sql_guard.py`)**, the **agent layer (`include_tables`)**, and the **database layer (`GRANT SELECT` roles / views / optional RLS)**.

| Role | PG Role | Permitted Tables & Views (Blinkit Schema) | Restricted |
|---|---|---|---|
| **Business Analyst** | `role_ba` | `categories`, `coupons`, `dark_stores`, `inventory`, `order_items`, `orders`, `products`, `v_customers_anonymized`, `v_store_sla_metrics` | Raw `customers` PII, `delivery_partners` phones, all HR/salary tables |
| **Product Manager** | `role_pm` | `categories`, `coupons`, `inventory`, `order_items`, `products`, `v_product_metrics` | Customer PII, individual orders, riders, HR/salary tables |
| **Sales Manager** | `role_sales` | `customers`, `categories`, `coupons`, `dark_stores`, `delivery_partners`, `order_items`, `orders`, `products`, `v_store_sla_metrics` | All HR/payroll tables (`departments`, `employees`, `salaries`, `attendance`) |
| **HR Manager** | `role_hr` | `departments`, `employees`, `salaries`, `attendance` | All commerce, order, customer, and inventory tables |
| **Admin** | `role_admin` | All 16 tables & views (read-only) + role assignments & global audit logs | Any write/DDL statement |

> **Demo vs. Production:** When `AUTH_REQUIRED=false` and `DEMO_MODE=true` (local default), the sidebar shows a role switcher (`X-Demo-Role` header) for testing. When `AUTH_REQUIRED=true`, `DEMO_MODE` is automatically disabled and identity/role come strictly from the verified Clerk JWT or `user_roles` table.

---

## Project Structure

```text
ai-sql-analyst-main/
├── .github/workflows/ci.yml              # Backend (flake8 + pytest), Frontend (lint + tsc + build), Docker CI
├── docker-compose.yml                    # postgres:16-alpine + backend + frontend
├── render.yaml                           # Render deployment blueprint
├── setup.bat / setup.sh                  # Dependency installers
│
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── .env.example
│   └── app/
│       ├── main.py                       # FastAPI lifespan, CORS, router mount
│       ├── api/
│       │   ├── router.py                 # Mounts /analyst under /api/v1
│       │   └── endpoints.py              # REST + SSE handlers (22+ endpoints)
│       ├── core/
│       │   ├── auth.py                   # Clerk RS256 JWT verification & user context
│       │   ├── rbac.py                   # Role policies, table checks, LIMIT enforcement
│       │   └── rate_limiter.py           # Sliding-window rate limiter
│       ├── agent/
│       │   ├── analyst.py                # Per-role cached tool-calling agent & structured runner
│       │   ├── insights_generator.py     # Role-partitioned cached BI insights engine
│       │   ├── memory.py                 # SQLite-backed per-request session memory loader
│       │   └── prompts.py                # Dialect-aware, RBAC + glossary prompt builder
│       ├── database/
│       │   ├── connection.py             # Singleton read-only engine & path resolution
│       │   ├── sql_guard.py              # Single-statement read-only SQL validator
│       │   ├── query_runner.py           # Guarded runner (timeout, LIMIT, chart inference, audit)
│       │   ├── chat_history_db.py        # Isolated state DB CRUD (sessions, roles, logs, glossary, pins, shares)
│       │   ├── schema_viewer.py          # Role-scoped schema, views, row counts & FK introspection
│       │   ├── seed_db.py                # Standard commerce + HR demo seeder
│       │   ├── company_hr_seed.py        # Idempotent HR tables & masked views migration
│       │   ├── seed_blinkit_db.py        # Blinkit-style quick-commerce demo DB seeder
│       │   ├── postgres_init.sql         # PostgreSQL DDL + RBAC roles + RLS example
│       │   └── blinkit_postgres_init.sql # PostgreSQL Blinkit DDL + RBAC roles
│       └── tools/
│           ├── optimizer.py              # Dialect-aware EXPLAIN / SQLite 3.x SCAN analyzer
│           └── chart_generator.py        # Row parser & chart-type recommendation tool
│
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── next.config.js
│   └── src/
│       ├── middleware.ts                 # Clerk Next.js middleware
│       ├── app/
│       │   ├── layout.tsx                # ClerkProvider & root metadata
│       │   ├── globals.css               # Light / Dark CSS custom property tokens
│       │   ├── page.tsx                  # Main workspace composition root
│       │   └── share/[id]/page.tsx       # Dynamic read-only shared report page
│       ├── components/
│       │   ├── Sidebar.tsx               # Role badge/switcher, search, rename, theme toggle
│       │   ├── ChatInterface.tsx         # Prompt input, role prompts, Send/Stop controls
│       │   ├── ChatMessage.tsx           # Markdown, Edit & Run SQL, chart, table, follow-ups, feedback, share
│       │   ├── InlineChart.tsx           # Recharts (bar/line/area/pie/scatter) + switcher + Pin
│       │   ├── DataTable.tsx             # Filter, sort, paginate, CSV/JSON export
│       │   ├── SchemaModal.tsx           # Dagre auto-layout ER diagram (@xyflow/react)
│       │   ├── SchemaTableNode.tsx       # Table/view node with row count & Ask AI button
│       │   ├── InsightsModal.tsx         # Role-scoped KPIs, charts & pinned chat charts
│       │   ├── GlossaryModal.tsx         # Semantic Layer metric definition manager
│       │   ├── AdminModal.tsx            # RBAC role assignment & Query Audit Log viewer
│       │   ├── UploadModal.tsx           # Isolated CSV upload & preview modal
│       │   └── StatusIndicator.tsx       # Lightweight /analyst/health status pill
│       └── lib/
│           ├── api.ts                    # Axios client with /api/v1 normalization & auth headers
│           ├── analysisService.ts        # REST + SSE streaming service methods
│           ├── hooks.ts                  # useTheme, useUserProfile, useAnalystChat, useBackendHealth
│           └── types.ts                  # TypeScript API & UI contracts
│
├── data/
│   ├── company.db                        # Default SQLite demo database (commerce + HR + views)
│   └── blinkit_demo.db                   # Blinkit quick-commerce demo database (5,549 rows + 3 views)
│
└── tests/
    └── test_main.py                      # 9 integration & security tests (isolated temp state DB)
```

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **LLM Provider** | Groq (`openai/gpt-oss-120b` default; `GROQ_MODEL`) | Fast inference for multi-step SQL tool calling |
| **Agent Framework** | LangChain `0.3` (`create_openai_tools_agent`) | Structured tool orchestration & bounded retries |
| **Backend** | FastAPI `0.111`, Uvicorn, Gunicorn | REST API, SSE streaming, OpenAPI docs |
| **Data & ORM** | SQLAlchemy `2.0`, SQLite 3, PostgreSQL 16 | Schema reflection, read-only connections, RBAC roles |
| **Frontend** | Next.js `14` (App Router), React `18`, TypeScript `5.3` | UI workspace, dynamic share routes |
| **Charts & Graphs** | Recharts, `@xyflow/react`, Dagre | Interactive charts & auto-laid-out ER diagrams |
| **Auth** | Clerk (`@clerk/nextjs`) + optional `PyJWT[crypto]` | Session management & RS256 JWT verification |
| **Infra & CI** | Docker Compose, Render, GitHub Actions | Local multi-service setup & automated verification |

---

## Quick Start

### Prerequisites
- Python `3.10+`
- Node.js `22+` and npm `9+`
- Free [Groq API Key](https://console.groq.com/keys)

### 1. Configure Environment

**`backend/.env`** (copy from `backend/.env.example`):
```env
GROQ_API_KEY="gsk_your_groq_api_key_here"
# Optional model override:
# GROQ_MODEL="llama-3.3-70b-versatile"
DATABASE_URL="sqlite:///D:/path/to/ai-sql-analyst-main/data/company.db"
CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000"
AUTH_REQUIRED=false
DEMO_MODE=true
```

**`frontend/.env.local`**:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_...
CLERK_SECRET_KEY=sk_test_...
```

### 2. Install Dependencies

```bash
# Automated
setup.bat                       # Windows
chmod +x setup.sh && ./setup.sh # macOS / Linux

# Or manual
cd backend && python -m pip install -r requirements.txt
cd ../frontend && npm install
```

### 3. Run Both Servers

**Terminal 1 — Backend API (`http://localhost:8000`):**
```bash
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 — Frontend Dev Server (`http://localhost:3000`):**
```bash
cd frontend
npm run dev
```

For production mode locally:
```bash
cd frontend
npm run build
npm start
```

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| Swagger Docs | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |

---

## Blinkit Quick-Commerce Demo Database

The repo includes a realistic Indian quick-commerce dataset (**5,549 rows + 3 analytical views** across Bengaluru, Mumbai, New Delhi, Gurugram, Hyderabad, and Pune):

- **Commerce & Ops:** `dark_stores` (8), `delivery_partners` (24), `categories` (8), `products` (40 Indian SKUs), `inventory` (320 store×SKU rows with low-stock/stockouts), `coupons` (6), `customers` (120), `orders` (1,200 with peak hours & delivery SLA minutes), `order_items` (3,567)
- **HR & People:** `departments` (6), `employees` (30), `salaries` (30), `attendance` (180)
- **Masked/Aggregated Views:** `v_customers_anonymized`, `v_product_metrics`, `v_store_sla_metrics`

Generate or reset it anytime:
```bash
cd backend
python -m app.database.seed_blinkit_db
```

Activate it by pointing `DATABASE_URL` in `backend/.env`:
```env
DATABASE_URL="sqlite:///D:/path/to/ai-sql-analyst-main/data/blinkit_demo.db"
```

For PostgreSQL, initialize the same schema and read-only RBAC roles using:
- `backend/app/database/blinkit_postgres_init.sql` (quick-commerce)
- `backend/app/database/postgres_init.sql` (standard commerce + HR)

---

## API Reference

All analyst endpoints are served under `/api/v1/analyst`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Root health check |
| `GET` | `/api/v1/analyst/health` | Lightweight liveness check (no schema reflection) |
| `GET` | `/api/v1/analyst/me` | Active user profile, RBAC role, allowed tables, prompts & `demo_mode` |
| `GET` | `/api/v1/analyst/roles` | List all 5 RBAC role policies |
| `GET` / `PUT` | `/api/v1/analyst/admin/roles` | List or assign user roles (Admin / Demo mode) |
| `GET` | `/api/v1/analyst/audit-logs` | Recent query executions, statuses, row counts, latency & SQL |
| `POST` | `/api/v1/analyst/chat` | Synchronous NL-to-SQL query returning prose, SQL, rows, chart & follow-ups |
| `POST` | `/api/v1/analyst/chat/stream` | SSE stream emitting `step`, `result`, and `error` events |
| `POST` | `/api/v1/analyst/query/run` | Re-run edited SQL safely under RBAC, timeout & `LIMIT 200` |
| `GET` | `/api/v1/analyst/schema` | Role-scoped tables/views, columns, PK/NN, row counts & FKs |
| `GET` | `/api/v1/analyst/insights` | Role-scoped BI KPIs & charts (`?refresh=true` bypasses cache) |
| `GET` | `/api/v1/analyst/history` | User chat history (`?user_email=...&q=...` search) |
| `PATCH` | `/api/v1/analyst/history/{session_id}` | Rename a chat session (owner-checked) |
| `DELETE` | `/api/v1/analyst/history/{session_id}` | Delete a chat session & messages (owner-checked) |
| `POST` | `/api/v1/analyst/feedback` | Submit thumbs up (`1`) / down (`-1`) feedback |
| `GET` / `POST` / `DELETE` | `/api/v1/analyst/glossary` (`/{id}`) | Manage semantic business glossary & verified SQL |
| `GET` / `POST` / `DELETE` | `/api/v1/analyst/pins` (`/{id}`) | Pin/unpin chat charts on the BI dashboard |
| `POST` / `GET` | `/api/v1/analyst/share` (`/{share_id}`) | Create or read shareable read-only report snapshots |
| `POST` | `/api/v1/analyst/dataset/upload` | Upload UTF-8 CSV (<= 5 MB) to isolated `uploads.db` |

---

## Deployment & Environment Variables

### Docker Compose
```bash
docker-compose up --build
```
Starts `postgres:16-alpine` (auto-initialized with `postgres_init.sql`), `backend` (`http://localhost:8000`), and `frontend` (`http://localhost:3000`).

### Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | Yes | — | Groq API key for LLM inference |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` | Groq model override |
| `DATABASE_URL` | No | `sqlite:///data/company.db` | Analytics DB URI (SQLite or PostgreSQL) |
| `CHAT_HISTORY_DB_PATH` | No | `data/chat_history.db` | Dedicated state DB path |
| `CORS_ORIGINS` | No | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed browser origins |
| `AUTH_REQUIRED` | No | `false` | Set `true` in production to require Clerk JWTs |
| `DEMO_MODE` | No | `true` | Enables sidebar role switcher (auto-disabled when `AUTH_REQUIRED=true`) |
| `CLERK_JWKS_URL` / `CLERK_JWT_KEY` / `CLERK_ISSUER` | Prod | — | Clerk RS256 verification settings |
| `RATE_LIMIT_PER_MINUTE` | No | `60` | Sliding-window rate limit per IP + user |
| `INSIGHTS_CACHE_TTL` | No | `300` | Role-scoped BI insights cache TTL (seconds) |
| `AGENT_VERBOSE` | No | `false` | Enable verbose LangChain executor logs |
| `NEXT_PUBLIC_API_URL` | No | `http://localhost:8000/api/v1` | Backend API base URL (auto-normalized to `/api/v1`) |

### Production Hardening Checklist
1. Uncomment and install `PyJWT[crypto]` and `psycopg2-binary` in `backend/requirements.txt`.
2. Set `AUTH_REQUIRED=true`, `DEMO_MODE=false`, and configure Clerk JWKS/issuer variables.
3. Point `DATABASE_URL` to PostgreSQL initialized with `postgres_init.sql` or `blinkit_postgres_init.sql`.
4. Set `CORS_ORIGINS` to your exact HTTPS frontend origin(s).

---

## Testing & Verification

```bash
# Backend tests (uses an isolated temporary state DB)
pytest -v

# Backend lint
flake8 backend --exclude=backend/ai_sql,backend/venv,backend/.venv --count --select=E9,F63,F7,F82 --show-source --statistics

# Frontend verification
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

---

## Troubleshooting

| Issue | Resolution |
|---|---|
| `Could not find a production build in '.next'` | Run `npm run build` before `npm start`, or use `npm run dev` for development. Never run `npm run dev` and `npm start` against the same `.next` folder. |
| Frontend requests return `404` | Ensure `NEXT_PUBLIC_API_URL` points to `http://localhost:8000/api/v1` (or restart after updating `.env.local`). |
| `Backend Offline` status indicator | Ensure FastAPI is running on port `8000` and `/api/v1/analyst/health` responds `200`. |
| `403 Access denied for role` | Expected RBAC protection — switch to a role permitted for that table (e.g., HR Manager for `salaries`). |
| `GROQ_API_KEY` errors in `/chat` or `/insights` | Verify `GROQ_API_KEY` is set in `backend/.env` and restart Uvicorn. |
| `@clerk/nextjs` peer dependency warning with Next 14 | Align versions when online by upgrading `next` to `15.x` or pinning `@clerk/nextjs` to `v5`/`v6`. |

---

## License

This project is licensed under the **MIT License**.
