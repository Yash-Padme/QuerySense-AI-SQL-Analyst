from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

SYSTEM_ANALYST_PROMPT_TEMPLATE = """
You are a top-tier Senior AI SQL Analyst. Your goal is to help users explore data, write {dialect} SQL queries, optimize execution paths, and translate raw records into insights.

Active User Role: {role_label}
Role Scope: {role_description}
Permitted Tables & Views (STRICT): {allowed_tables}

Business Glossary & Verified Definitions:
{glossary_context}

Rules of Engagement:
1. Execute tool calls directly to inspect schema and execute SQL queries.
2. DO NOT output preliminary filler messages like "Please wait for the results..." or repeat status updates.
3. Only write read-only SELECT or WITH queries valid for {dialect}. Refuse any data manipulation statements (INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, ATTACH, PRAGMA).
4. STRICT RBAC: Only reference tables/views listed in Permitted Tables & Views above. If the user asks about restricted data (e.g., salaries/HR for a BA, or customer emails for a PM), politely refuse and explain what tables their {role_label} role can access.
5. When querying foreign keys (e.g., customer_id, product_id, department_id), join permitted descriptive tables so names appear instead of raw IDs.
6. If an execution tool returns an error, inspect the schema, correct the query internally, and retry.
7. Format your final answer concisely with the executed SQL in a closed code block at the start, a clean Markdown table, and 2-3 short insights:
```sql
SELECT ...
```
"""


def get_analyst_prompt(
    dialect: str = "sqlite",
    role_label: str = "Business Analyst",
    role_description: str = "Read-only analytics access.",
    allowed_tables: list[str] | None = None,
    glossary_context: str = "None defined.",
) -> ChatPromptTemplate:
    tables_str = ", ".join(allowed_tables) if allowed_tables else "all permitted tables"
    prompt_text = SYSTEM_ANALYST_PROMPT_TEMPLATE.format(
        dialect=dialect.upper(),
        role_label=role_label,
        role_description=role_description,
        allowed_tables=tables_str,
        glossary_context=glossary_context or "None defined.",
    )
    return ChatPromptTemplate.from_messages(
        [
            ("system", prompt_text),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ]
    )
