import re
from typing import Tuple

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|"
    r"ATTACH|DETACH|VACUUM|REINDEX|PRAGMA|GRANT|REVOKE|MERGE|"
    r"CALL|EXEC|EXECUTE|LOAD_EXTENSION|INTO\s+OUTFILE"
    r")\b",
    re.IGNORECASE,
)

_ALLOWED_START = re.compile(r"^(SELECT|WITH)\b", re.IGNORECASE)


def strip_comments_and_strings(sql: str) -> str:
    """Replace SQL string literals and comments with spaces while keeping structure."""
    result = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""

        # Single-line comment
        if ch == "-" and nxt == "-":
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
            result.append(" ")
            continue

        # Block comment
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i += 2
            result.append(" ")
            continue

        # Single-quoted string literal (handles escaped '')
        if ch == "'":
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            result.append("''")
            continue

        # Double-quoted identifier (keep text out of keyword checks? preserve spaces)
        if ch == '"':
            i += 1
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            result.append('""')
            continue

        result.append(ch)
        i += 1

    return "".join(result)


def validate_readonly_sql(raw_sql: str) -> Tuple[bool, str]:
    """
    Validate that a SQL string is a single read-only SELECT/WITH statement.

    Returns (True, cleaned_sql) if safe, or (False, error_message) if rejected.
    """
    if not raw_sql or not isinstance(raw_sql, str):
        return False, "Empty SQL query."

    cleaned = raw_sql.strip()

    # Strip optional markdown code fences if the LLM wrapped the query
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    # Allow a single trailing semicolon, disallow internal statement separators
    stripped_structure = strip_comments_and_strings(cleaned).strip()
    if stripped_structure.endswith(";"):
        stripped_structure = stripped_structure[:-1].rstrip()
        cleaned = cleaned[:-1].rstrip()

    if not stripped_structure:
        return False, "Empty SQL query after stripping comments."

    if ";" in stripped_structure:
        return False, "Multiple SQL statements are not allowed."

    if not _ALLOWED_START.match(stripped_structure):
        return False, "Only read-only SELECT or WITH queries are permitted."

    forbidden_match = _FORBIDDEN_KEYWORDS.search(stripped_structure)
    if forbidden_match:
        return False, f"Forbidden SQL keyword detected: {forbidden_match.group(1).upper()}."

    return True, cleaned
