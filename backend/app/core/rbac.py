import re
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple


@dataclass(frozen=True)
class RolePolicy:
    id: str
    label: str
    description: str
    pg_role: str
    allowed_tables: Tuple[str, ...]
    suggested_prompts: Tuple[str, ...] = field(default_factory=tuple)


ROLE_POLICIES: Dict[str, RolePolicy] = {
    "business_analyst": RolePolicy(
        id="business_analyst",
        label="Business Analyst",
        description="Analytics access to orders, dark stores, inventory, coupons, and anonymized customer segments (no PII or HR data).",
        pg_role="role_ba",
        allowed_tables=(
            "categories",
            "products",
            "orders",
            "order_items",
            "dark_stores",
            "inventory",
            "coupons",
            "v_customers_anonymized",
            "v_store_sla_metrics",
        ),
        suggested_prompts=(
            "Show total revenue by category",
            "Which dark stores have the fastest 15-min SLA?",
            "Show peak order hours and average delivery time",
            "Which products are out of stock across dark stores?",
        ),
    ),
    "product_manager": RolePolicy(
        id="product_manager",
        label="Product Manager",
        description="Product performance, catalog pricing, inventory, coupons, and aggregated product metrics (no customer PII or HR data).",
        pg_role="role_pm",
        allowed_tables=(
            "categories",
            "products",
            "order_items",
            "inventory",
            "coupons",
            "v_product_metrics",
        ),
        suggested_prompts=(
            "Compare product metrics across categories",
            "Which products generate the highest revenue?",
            "List SKUs with low stock below reorder level",
            "Show top brands by units sold",
        ),
    ),
    "sales_manager": RolePolicy(
        id="sales_manager",
        label="Sales Manager",
        description="Full commercial access to customers, orders, dark stores, delivery partners, coupons, products, and categories (no HR or salary data).",
        pg_role="role_sales",
        allowed_tables=(
            "customers",
            "categories",
            "products",
            "orders",
            "order_items",
            "dark_stores",
            "delivery_partners",
            "coupons",
            "v_store_sla_metrics",
        ),
        suggested_prompts=(
            "Which customers have the highest total spend?",
            "Show revenue by city and payment method",
            "Which coupons drive the highest order value?",
            "Show top delivery partners by rating and order count",
        ),
    ),
    "hr_manager": RolePolicy(
        id="hr_manager",
        label="HR Manager",
        description="People analytics access to employees, departments, salaries, and attendance (no sales or customer data).",
        pg_role="role_hr",
        allowed_tables=(
            "departments",
            "employees",
            "salaries",
            "attendance",
        ),
        suggested_prompts=(
            "Show headcount and average salary by department",
            "Which employees have the highest attendance rate?",
            "List total payroll cost per department",
            "Show employee distribution by location",
        ),
    ),
    "admin": RolePolicy(
        id="admin",
        label="Admin",
        description="Full read-only visibility across business, quick-commerce ops, and HR tables plus role management and audit logs.",
        pg_role="role_admin",
        allowed_tables=(
            "customers",
            "categories",
            "products",
            "orders",
            "order_items",
            "dark_stores",
            "delivery_partners",
            "inventory",
            "coupons",
            "departments",
            "employees",
            "salaries",
            "attendance",
            "v_customers_anonymized",
            "v_product_metrics",
            "v_store_sla_metrics",
        ),
        suggested_prompts=(
            "Show dark store SLA and revenue summary",
            "Show headcount and payroll by department",
            "Which products are out of stock across cities?",
            "Compare payment method share for completed orders",
        ),
    ),
}

DEFAULT_ROLE = "business_analyst"

_TABLE_REF_RE = re.compile(
    r"\b(?:FROM|JOIN)\s+([`\"\[]?[A-Za-z_][\w.]*[`\"\]]?)",
    re.IGNORECASE,
)
_CTE_NAME_RE = re.compile(
    r"(?:\bWITH\s+|,\s*)([A-Za-z_][\w]*)\s+AS\s*\(",
    re.IGNORECASE,
)
_LIMIT_RE = re.compile(r"\bLIMIT\s+\d+\b", re.IGNORECASE)


def normalize_role(role: str | None) -> str:
    if not role:
        return DEFAULT_ROLE
    key = role.strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "ba": "business_analyst",
        "pm": "product_manager",
        "sales": "sales_manager",
        "hr": "hr_manager",
    }
    key = aliases.get(key, key)
    return key if key in ROLE_POLICIES else DEFAULT_ROLE


def get_role_policy(role: str | None) -> RolePolicy:
    return ROLE_POLICIES[normalize_role(role)]


def list_roles() -> List[Dict]:
    return [
        {
            "id": p.id,
            "label": p.label,
            "description": p.description,
            "pg_role": p.pg_role,
            "allowed_tables": list(p.allowed_tables),
            "suggested_prompts": list(p.suggested_prompts),
        }
        for p in ROLE_POLICIES.values()
    ]


def extract_referenced_tables(sql_without_literals: str) -> Set[str]:
    """Extract table/view names referenced after FROM/JOIN, excluding CTE aliases."""
    cte_names = {m.group(1).lower() for m in _CTE_NAME_RE.finditer(sql_without_literals)}
    tables: Set[str] = set()
    for match in _TABLE_REF_RE.finditer(sql_without_literals):
        raw = match.group(1).strip('`"[]')
        # Handle schema-qualified references like public.orders
        if "." in raw:
            raw = raw.split(".")[-1]
        lower = raw.lower()
        if lower and lower not in cte_names and not lower.startswith("sqlite_"):
            tables.add(lower)
    return tables


def check_sql_access(
    sql_without_literals: str,
    role: str,
    extra_allowed_tables: Set[str] | None = None,
) -> Tuple[bool, str]:
    """Verify every table referenced by a query is permitted for the given role."""
    policy = get_role_policy(role)
    allowed = {t.lower() for t in policy.allowed_tables}
    if extra_allowed_tables:
        allowed |= {t.lower() for t in extra_allowed_tables}

    referenced = extract_referenced_tables(sql_without_literals)
    denied = sorted(referenced - allowed)
    if denied:
        return (
            False,
            f"Access denied for role '{policy.label}'. "
            f"Unauthorized table(s): {', '.join(denied)}. "
            f"Allowed tables: {', '.join(sorted(allowed))}.",
        )
    return True, ""


def enforce_row_limit(sql: str, max_rows: int = 200) -> str:
    """Append a default LIMIT clause to prevent unbounded result sets."""
    cleaned = sql.strip().rstrip(";").strip()
    if _LIMIT_RE.search(cleaned):
        return cleaned
    return f"{cleaned} LIMIT {max_rows}"
