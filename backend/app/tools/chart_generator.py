import ast
import json
import re
from typing import Any, List, Optional, Tuple

from langchain_core.tools import tool

_DATE_LIKE_RE = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?")


def _parse_rows(raw_result: str) -> Optional[List[Tuple[Any, ...]]]:
    """Attempt to parse LangChain SQLDatabase output (JSON or Python literal list of tuples)."""
    text = (raw_result or "").strip()
    if not text:
        return None

    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
        except (ValueError, SyntaxError):
            continue

        if isinstance(parsed, list) and parsed:
            if isinstance(parsed[0], (list, tuple)) and len(parsed[0]) >= 2:
                return [tuple(r) for r in parsed if isinstance(r, (list, tuple)) and len(r) >= 2]
            if isinstance(parsed[0], dict) and len(parsed[0]) >= 2:
                keys = list(parsed[0].keys())
                return [tuple(r.get(k) for k in keys) for r in parsed if isinstance(r, dict)]
    return None


@tool
def suggest_chart_json(query_result: str) -> str:
    """
    Inspect a query result (list of rows or JSON array) and return a structured
    chart specification JSON suggesting whether and how to visualize the data.
    """
    rows = _parse_rows(query_result)
    if not rows:
        return json.dumps(
            {
                "should_render_chart": False,
                "explanation": "Query result could not be parsed into multi-column chartable rows.",
                "type": None,
                "data": [],
            }
        )

    labels = [str(r[0]) for r in rows[:20]]
    values: List[float] = []
    for r in rows[:20]:
        try:
            values.append(float(r[1]))
        except (TypeError, ValueError):
            return json.dumps(
                {
                    "should_render_chart": False,
                    "explanation": "Second column is not numeric, so a standard chart is not recommended.",
                    "type": None,
                    "data": [],
                }
            )

    if len(labels) < 2:
        return json.dumps(
            {
                "should_render_chart": False,
                "explanation": "Single data point is better displayed as a KPI metric rather than a chart.",
                "type": None,
                "data": [],
            }
        )

    if all(_DATE_LIKE_RE.match(lbl) for lbl in labels):
        chart_type = "area"
        explanation = "Time-series labels detected; an area/line chart best highlights the trend."
    elif len(labels) <= 5 and all(v >= 0 for v in values):
        chart_type = "pie"
        explanation = "Small set of non-negative categories detected; a pie or bar chart works well."
    else:
        chart_type = "bar"
        explanation = "Categorical comparison detected; a bar chart clearly compares the values."

    return json.dumps(
        {
            "should_render_chart": True,
            "explanation": explanation,
            "type": chart_type,
            "xAxisKey": "label",
            "dataKey": "value",
            "data": [{"label": lbl, "value": val} for lbl, val in zip(labels, values)],
        }
    )


generate_chart = suggest_chart_json
