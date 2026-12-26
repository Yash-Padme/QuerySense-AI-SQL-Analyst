from sqlalchemy import inspect, text

from app.core.rbac import get_role_policy
from app.database.connection import INTERNAL_TABLES, get_engine


def get_interactive_schema(role: str | None = None):
    """
    Inspect the connected database to extract tables and views visible to `role`:
    - Dialect name (sqlite, postgresql, mysql, ...)
    - Column metadata (name, type, primary key flag, nullable flag)
    - Exact row counts per table/view
    - Foreign key relationships
    """
    engine = get_engine()
    inspector = inspect(engine)

    excluded = set(INTERNAL_TABLES) | {"sqlite_sequence"}
    all_tables = inspector.get_table_names()
    all_views = []
    try:
        all_views = inspector.get_view_names()
    except Exception:
        all_views = []

    all_objects = [t for t in (all_tables + all_views) if t not in excluded and not t.startswith("sqlite_")]
    # Preserve unique order
    all_objects = list(dict.fromkeys(all_objects))

    if role is not None:
        allowed = {t.lower() for t in get_role_policy(role).allowed_tables}
        visible_objects = [t for t in all_objects if t.lower() in allowed]
    else:
        visible_objects = all_objects

    view_set = set(all_views)
    schema_tables = {}
    row_counts = {}
    table_kinds = {}
    relationships = []

    with engine.connect() as conn:
        for table_name in visible_objects:
            pk_constraint = {}
            if table_name not in view_set:
                try:
                    pk_constraint = inspector.get_pk_constraint(table_name)
                except Exception:
                    pk_constraint = {}
            primary_keys = set(pk_constraint.get("constrained_columns", []))

            columns_info = []
            for col in inspector.get_columns(table_name):
                col_name = col["name"]
                columns_info.append(
                    {
                        "name": col_name,
                        "type": str(col["type"]),
                        "is_pk": col_name in primary_keys,
                        "nullable": bool(col.get("nullable", True)),
                    }
                )
            schema_tables[table_name] = columns_info
            table_kinds[table_name] = "view" if table_name in view_set else "table"

            try:
                quoted = f'"{table_name}"'
                cnt = conn.execute(text(f"SELECT COUNT(*) FROM {quoted}")).scalar()
                row_counts[table_name] = int(cnt or 0)
            except Exception:
                row_counts[table_name] = 0

            if table_name not in view_set:
                for fk in inspector.get_foreign_keys(table_name):
                    target_table = fk.get("referred_table")
                    if target_table in visible_objects:
                        constrained_cols = fk.get("constrained_columns", [])
                        referred_cols = fk.get("referred_columns", [])
                        src_col = constrained_cols[0] if constrained_cols else None
                        tgt_col = referred_cols[0] if referred_cols else None
                        relationships.append(
                            {
                                "id": f"fk_{table_name}_{target_table}_{src_col or 'col'}",
                                "source": table_name,
                                "target": target_table,
                                "source_col": src_col,
                                "target_col": tgt_col,
                            }
                        )

    return {
        "dialect": engine.dialect.name,
        "role": role,
        "tables": schema_tables,
        "row_counts": row_counts,
        "table_kinds": table_kinds,
        "relationships": relationships,
    }


get_schema_data = get_interactive_schema
