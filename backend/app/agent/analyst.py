import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from sqlalchemy import inspect
from langchain.agents import AgentExecutor, create_openai_tools_agent
from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langchain_community.utilities import SQLDatabase
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_core.tools import tool
from langchain_groq import ChatGroq

from app.agent.memory import get_chat_session_history
from app.agent.prompts import get_analyst_prompt
from app.core.rbac import (
    DEFAULT_ROLE,
    check_sql_access,
    enforce_row_limit,
    get_role_policy,
    normalize_role,
)
from app.database.chat_history_db import list_glossary_terms
from app.database.connection import get_db_connection, get_engine
from app.database.query_runner import execute_safe_query
from app.database.sql_guard import strip_comments_and_strings, validate_readonly_sql
from app.tools.chart_generator import suggest_chart_json
from app.tools.optimizer import analyze_query_performance

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv()

DEFAULT_MODEL = "openai/gpt-oss-120b"

_SQL_BLOCK_RE = re.compile(r"```(?:sql)?\s*(SELECT|WITH)(.*?)```", re.IGNORECASE | re.DOTALL)
_agent_cache_lock = threading.Lock()
_role_agents: Dict[str, Tuple[int, RunnableWithMessageHistory]] = {}


def _format_glossary_context() -> str:
    try:
        terms = list_glossary_terms()
    except Exception:
        return "None defined."
    if not terms:
        return "None defined."
    lines = []
    for t in terms[:20]:
        line = f"- {t['term']}: {t['sql_definition']} ({t['description']})"
        if t.get("example_sql"):
            line += f" | Example SQL: {t['example_sql']}"
        lines.append(line)
    return "\n".join(lines)


def _glossary_signature() -> int:
    try:
        return hash(tuple((t["term"], t["sql_definition"]) for t in list_glossary_terms()))
    except Exception:
        return 0


def _make_role_scoped_db(role: str) -> SQLDatabase:
    """Create a read-only SQLDatabase exposing only existing tables/views allowed for `role`."""
    policy = get_role_policy(role)
    engine = get_engine()
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    try:
        existing |= set(inspector.get_view_names())
    except Exception:
        pass

    allowed = [t for t in policy.allowed_tables if t in existing]
    if not allowed:
        return get_db_connection()

    return SQLDatabase(
        engine=engine,
        include_tables=allowed,
        view_support=True,
    )


def _make_guarded_sql_query_tool(db: SQLDatabase, role: str):
    """Wrap database query execution with SQL safety + RBAC + row limit."""

    @tool("sql_db_query")
    def guarded_sql_db_query(query: str) -> str:
        """Execute a single read-only SELECT or WITH SQL query scoped to the user's role."""
        is_safe, result_or_err = validate_readonly_sql(query)
        if not is_safe:
            return f"Error: {result_or_err}"
        stripped = strip_comments_and_strings(result_or_err)
        allowed, deny_reason = check_sql_access(stripped, role)
        if not allowed:
            return f"Error: {deny_reason}"
        limited_sql = enforce_row_limit(result_or_err, max_rows=200)
        try:
            return str(db.run(limited_sql))
        except Exception as exc:
            return f"Error executing query: {exc}"

    return guarded_sql_db_query


def initialize_analyst_agent(role: str = DEFAULT_ROLE) -> RunnableWithMessageHistory:
    norm_role = normalize_role(role)
    policy = get_role_policy(norm_role)

    # Fall back gracefully if role tables don't exist yet
    try:
        db = _make_role_scoped_db(norm_role)
    except Exception:
        db = get_db_connection()

    groq_api_key = os.getenv("GROQ_API_KEY") or "gsk_dummy_key_for_ci_testing_1234567890"
    model_name = os.getenv("GROQ_MODEL", DEFAULT_MODEL)

    llm = ChatGroq(
        model=model_name,
        temperature=0,
        groq_api_key=groq_api_key,
    )

    toolkit = SQLDatabaseToolkit(db=db, llm=llm)
    base_tools = [t for t in toolkit.get_tools() if t.name != "sql_db_query"]
    guarded_query_tool = _make_guarded_sql_query_tool(db, norm_role)

    all_tools = base_tools + [
        guarded_query_tool,
        analyze_query_performance,
        suggest_chart_json,
    ]

    prompt = get_analyst_prompt(
        dialect=db.dialect,
        role_label=policy.label,
        role_description=policy.description,
        allowed_tables=list(policy.allowed_tables),
        glossary_context=_format_glossary_context(),
    )
    agent = create_openai_tools_agent(llm, all_tools, prompt)

    executor = AgentExecutor(
        agent=agent,
        tools=all_tools,
        verbose=os.getenv("AGENT_VERBOSE", "false").lower() in ("1", "true", "yes"),
        max_iterations=10,
        handle_parsing_errors=True,
        return_intermediate_steps=True,
    )

    return RunnableWithMessageHistory(
        executor,
        get_chat_session_history,
        input_messages_key="input",
        history_messages_key="history",
    )


def get_analyst_agent_for_role(role: str) -> RunnableWithMessageHistory:
    norm_role = normalize_role(role)
    sig = _glossary_signature()
    with _agent_cache_lock:
        cached = _role_agents.get(norm_role)
        if cached is not None and cached[0] == sig:
            return cached[1]
        agent = initialize_analyst_agent(norm_role)
        _role_agents[norm_role] = (sig, agent)
        return agent


def invalidate_agent_cache() -> None:
    with _agent_cache_lock:
        _role_agents.clear()


def _extract_last_sql(intermediate_steps: List[Any], response_text: str) -> Optional[str]:
    """Extract the most recent SELECT/WITH SQL executed by the agent (or from markdown)."""
    last_sql: Optional[str] = None
    for step in intermediate_steps or []:
        if not isinstance(step, (tuple, list)) or len(step) < 2:
            continue
        action, observation = step[0], step[1]
        if getattr(action, "tool", "") == "sql_db_query":
            obs_str = str(observation)
            if not obs_str.startswith("Error"):
                tool_input = getattr(action, "tool_input", None)
                if isinstance(tool_input, dict):
                    candidate = tool_input.get("query")
                else:
                    candidate = tool_input
                if isinstance(candidate, str) and candidate.strip():
                    last_sql = candidate.strip()

    if last_sql:
        return last_sql

    matches = _SQL_BLOCK_RE.findall(response_text or "")
    if matches:
        kw, rest = matches[-1]
        return f"{kw}{rest}".strip()
    return None


def _build_follow_ups(role: str, sql: Optional[str]) -> List[str]:
    """Return contextual follow-up suggestions based on role and executed SQL."""
    policy = get_role_policy(role)
    suggestions: List[str] = []
    lower_sql = (sql or "").lower()

    if "order" in lower_sql:
        suggestions.append("Break this down by order status")
        suggestions.append("Show the monthly trend for this metric")
    elif "product" in lower_sql or "categor" in lower_sql:
        suggestions.append("Show the top 5 categories by revenue")
        suggestions.append("Compare average price vs units sold")
    elif "employee" in lower_sql or "department" in lower_sql or "salar" in lower_sql:
        suggestions.append("Show average salary and bonus by department")
        suggestions.append("Compare attendance rates across departments")

    if sql:
        suggestions.append("Check query performance and index advice")

    for prompt in policy.suggested_prompts:
        if prompt not in suggestions:
            suggestions.append(prompt)
        if len(suggestions) >= 3:
            break
    return suggestions[:3]


def run_structured_analyst_chat(
    message: str,
    session_id: str,
    role: str = DEFAULT_ROLE,
    user_email: str = "guest",
) -> Dict[str, Any]:
    """Execute the role-scoped analyst agent and return answer + structured table & chart data."""
    norm_role = normalize_role(role)
    agent_runtime = get_analyst_agent_for_role(norm_role)
    config = {"configurable": {"session_id": session_id}}

    result = agent_runtime.invoke({"input": message}, config=config)
    response_text = str(result.get("output", ""))
    intermediate_steps = result.get("intermediate_steps") or []

    executed_sql = _extract_last_sql(intermediate_steps, response_text)
    structured: Dict[str, Any] = {
        "response": response_text,
        "sql": None,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "execution_ms": 0.0,
        "chart_spec": None,
        "follow_ups": _build_follow_ups(norm_role, executed_sql),
    }

    if executed_sql:
        ok, payload = execute_safe_query(
            sql_query=executed_sql,
            role=norm_role,
            user_email=user_email,
            question=message,
        )
        if ok:
            structured.update(
                {
                    "sql": payload["sql"],
                    "columns": payload["columns"],
                    "rows": payload["rows"],
                    "row_count": payload["row_count"],
                    "execution_ms": payload["execution_ms"],
                    "chart_spec": payload["chart_spec"],
                }
            )

    return structured


# Lazily initialized on first request (after FastAPI lifespan seeds/prepares the DB)
analyst_agent_runtime = None
