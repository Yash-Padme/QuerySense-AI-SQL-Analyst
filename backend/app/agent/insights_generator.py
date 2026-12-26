import json
import os
import threading
import time
from typing import Any, Dict, Optional, Tuple

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from sqlalchemy import text

from app.core.rbac import DEFAULT_ROLE, check_sql_access, get_role_policy, normalize_role
from app.database.connection import get_engine
from app.database.schema_viewer import get_interactive_schema
from app.database.sql_guard import strip_comments_and_strings, validate_readonly_sql

DEFAULT_MODEL = "openai/gpt-oss-120b"
CACHE_TTL_SECONDS = int(os.getenv("INSIGHTS_CACHE_TTL", "300"))

_llm_instance: Optional[ChatGroq] = None
_cache_lock = threading.Lock()
# Role-partitioned cache so HR insights can NEVER leak to BA/Sales/PM
_cached_insights: Dict[str, Tuple[float, Dict[str, Any]]] = {}

SYSTEM_PROMPT_TEMPLATE = """You are an automated Business Intelligence (BI) Query Engine.
Active Role: {role_label}
Given a {dialect} database schema containing ONLY the tables permitted for this role, generate analytical SQL queries for an interactive dashboard.

Return ONLY a strict JSON object matching this exact structure:
{{
  "kpis": [
    {{"label": "Metric 1 Name", "query": "SELECT COUNT(*) AS val FROM ..."}},
    {{"label": "Metric 2 Name", "query": "SELECT ... AS val FROM ..."}},
    {{"label": "Metric 3 Name", "query": "SELECT ... AS val FROM ..."}}
  ],
  "charts": [
    {{
      "title": "Categorical Distribution Title",
      "type": "bar",
      "query": "SELECT category_column AS label, numeric_metric AS value FROM ... GROUP BY ... ORDER BY value DESC LIMIT 8",
      "xAxisKey": "label",
      "dataKey": "value"
    }},
    {{
      "title": "Time Trend or Status Breakdown Title",
      "type": "area",
      "query": "SELECT date_or_group_col AS label, numeric_or_count_metric AS value FROM ... GROUP BY ... ORDER BY label ASC LIMIT 10",
      "xAxisKey": "label",
      "dataKey": "value"
    }},
    {{
      "title": "Share Breakdown Title",
      "type": "pie",
      "query": "SELECT status_or_group AS label, COUNT(*) AS value FROM ... GROUP BY ... ORDER BY value DESC LIMIT 6",
      "xAxisKey": "label",
      "dataKey": "value"
    }}
  ],
  "summary": "2-line executive summary about the data visible to this role."
}}

Rules:
1. ONLY write valid {dialect} read-only SELECT or WITH queries using ONLY the tables listed below.
2. Each KPI query MUST return a single value aliased as 'val'.
3. Each Chart query MUST return columns aliased as 'label' and 'value'.
4. Allowed chart types: "bar", "area", "line", "pie".
5. Return raw JSON only.
"""


def _get_llm() -> ChatGroq:
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = ChatGroq(
            model=os.getenv("GROQ_MODEL", DEFAULT_MODEL),
            temperature=0.1,
            groq_api_key=os.getenv("GROQ_API_KEY") or "gsk_dummy_key_for_ci_testing_1234567890",
        )
    return _llm_instance


def _extract_json_object(content: str) -> Dict[str, Any]:
    text_content = content.strip()
    if text_content.startswith("```"):
        text_content = text_content.strip("`")
        if text_content.lower().startswith("json"):
            text_content = text_content[4:].strip()

    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text_content):
        if ch == "{":
            try:
                obj, _end = decoder.raw_decode(text_content[idx:])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    raise ValueError(f"Failed to parse valid JSON object from LLM output: {content[:300]}")


def _format_kpi_value(val: Any) -> str:
    if val is None:
        return "0"
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, float):
        return f"{val:,.2f}"
    return str(val)


def generate_dynamic_bi_insights(
    force_refresh: bool = False,
    role: str = DEFAULT_ROLE,
) -> Dict[str, Any]:
    """Generate and execute role-scoped read-only BI KPI and chart queries."""
    norm_role = normalize_role(role)
    policy = get_role_policy(norm_role)

    if not force_refresh and CACHE_TTL_SECONDS > 0:
        with _cache_lock:
            entry = _cached_insights.get(norm_role)
            if entry is not None and (time.monotonic() - entry[0]) < CACHE_TTL_SECONDS:
                return entry[1]

    engine = get_engine()
    dialect = engine.dialect.name
    raw_schema = get_interactive_schema(role=norm_role)
    tables_dict = raw_schema.get("tables", {}) if isinstance(raw_schema, dict) else {}

    schema_lines = []
    for table_name, cols in tables_dict.items():
        if isinstance(cols, list):
            col_desc = ", ".join(
                f"{c.get('name', 'col')} ({c.get('type', 'TEXT')})"
                for c in cols
                if isinstance(c, dict)
            )
            schema_lines.append(f"Table: {table_name} -> Columns: [{col_desc}]")

    schema_str = "\n".join(schema_lines)
    if not schema_str.strip():
        return {
            "role": norm_role,
            "role_label": policy.label,
            "summary": "No tables are accessible for your current role.",
            "kpis": [],
            "charts": [],
        }

    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
        dialect=dialect.upper(),
        role_label=policy.label,
    )
    user_prompt = (
        f"Active Role Schema ({dialect.upper()} - {policy.label}):\n{schema_str}\n\n"
        "Generate meaningful KPI and Chart queries according to the rules."
    )

    response = _get_llm().invoke([SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)])
    bi_spec = _extract_json_object(str(response.content))

    executed_kpis = []
    executed_charts = []

    with engine.connect() as conn:
        for kpi in bi_spec.get("kpis", []):
            label = str(kpi.get("label", "Metric"))
            query = str(kpi.get("query", ""))
            is_safe, clean_query = validate_readonly_sql(query)
            if not is_safe:
                executed_kpis.append({"label": label, "value": "N/A"})
                continue
            allowed, _reason = check_sql_access(strip_comments_and_strings(clean_query), norm_role)
            if not allowed:
                continue
            try:
                val = conn.execute(text(clean_query)).scalar()
                executed_kpis.append({"label": label, "value": _format_kpi_value(val)})
            except Exception:
                executed_kpis.append({"label": label, "value": "N/A"})

        for chart in bi_spec.get("charts", []):
            query = str(chart.get("query", ""))
            is_safe, clean_query = validate_readonly_sql(query)
            if not is_safe:
                continue
            allowed, _reason = check_sql_access(strip_comments_and_strings(clean_query), norm_role)
            if not allowed:
                continue
            try:
                rows = conn.execute(text(clean_query)).mappings().all()
                data_points = []
                for row in rows:
                    raw_val = row.get("value")
                    try:
                        numeric_val = float(raw_val) if raw_val is not None else 0.0
                    except (TypeError, ValueError):
                        continue
                    data_points.append(
                        {
                            "label": str(row.get("label", "Unknown")),
                            "value": numeric_val,
                        }
                    )
                if data_points:
                    chart_type = chart.get("type", "bar")
                    if chart_type not in ("bar", "area", "line", "pie"):
                        chart_type = "bar"
                    executed_charts.append(
                        {
                            "title": str(chart.get("title", "Metric Chart")),
                            "type": chart_type,
                            "data": data_points,
                        }
                    )
            except Exception:
                continue

    result = {
        "role": norm_role,
        "role_label": policy.label,
        "summary": str(bi_spec.get("summary", "Automated Database Insights")),
        "kpis": executed_kpis,
        "charts": executed_charts,
    }

    with _cache_lock:
        _cached_insights[norm_role] = (time.monotonic(), result)

    return result
