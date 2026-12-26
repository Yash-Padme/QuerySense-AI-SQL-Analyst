import sqlite3
from contextlib import closing
from pathlib import Path

from app.database.connection import DATABASE_URL, reset_connections, resolve_sqlite_path


def ensure_hr_and_views_in_sqlite(db_path: Path | None = None) -> None:
    """
    Idempotently add HR tables (departments, employees, salaries, attendance) and
    masked analytical views (v_customers_anonymized, v_product_metrics) to SQLite
    without dropping or modifying existing e-commerce tables.
    """
    if not DATABASE_URL.startswith("sqlite:") and db_path is None:
        return

    target = db_path or resolve_sqlite_path(DATABASE_URL)
    if not target.exists():
        return

    reset_connections()

    with closing(sqlite3.connect(target)) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")

        cursor.executescript("""
        CREATE TABLE IF NOT EXISTS departments (
            department_id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_name TEXT UNIQUE NOT NULL,
            location TEXT NOT NULL,
            budget REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS employees (
            employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            role_title TEXT NOT NULL,
            department_id INTEGER NOT NULL,
            hire_date DATE NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('Active', 'On Leave', 'Terminated')),
            FOREIGN KEY (department_id) REFERENCES departments (department_id)
        );

        CREATE TABLE IF NOT EXISTS salaries (
            salary_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            annual_salary REAL NOT NULL,
            bonus REAL NOT NULL DEFAULT 0,
            effective_date DATE NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES employees (employee_id)
        );

        CREATE TABLE IF NOT EXISTS attendance (
            attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            month TEXT NOT NULL,
            days_present INTEGER NOT NULL,
            days_total INTEGER NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES employees (employee_id)
        );

        CREATE INDEX IF NOT EXISTS idx_employees_dept ON employees(department_id);
        CREATE INDEX IF NOT EXISTS idx_salaries_emp ON salaries(employee_id);
        CREATE INDEX IF NOT EXISTS idx_attendance_emp ON attendance(employee_id);
        """)

        # Seed HR data only if empty
        dept_count = cursor.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
        if dept_count == 0:
            cursor.executemany(
                "INSERT INTO departments (department_name, location, budget) VALUES (?, ?, ?)",
                [
                    ("Engineering", "San Francisco", 1200000.0),
                    ("Product", "New York", 650000.0),
                    ("Sales", "Chicago", 900000.0),
                    ("Human Resources", "Austin", 380000.0),
                    ("Analytics", "Remote", 520000.0),
                ],
            )
            dept_map = {
                name: did
                for did, name in cursor.execute(
                    "SELECT department_id, department_name FROM departments"
                ).fetchall()
            }

            employees_seed = [
                ("Aarav", "Mehta", "aarav.m@company.com", "Senior Engineer", "Engineering", "2022-03-10", "Active"),
                ("Maya", "Patel", "maya.p@company.com", "Staff Engineer", "Engineering", "2021-07-15", "Active"),
                ("Liam", "Carter", "liam.c@company.com", "Product Manager", "Product", "2022-09-01", "Active"),
                ("Sophia", "Kim", "sophia.k@company.com", "UX Lead", "Product", "2023-01-20", "Active"),
                ("Noah", "Garcia", "noah.g@company.com", "Sales Manager", "Sales", "2021-11-05", "Active"),
                ("Priya", "Nair", "priya.n@company.com", "Account Executive", "Sales", "2023-04-12", "Active"),
                ("Ethan", "Brooks", "ethan.b@company.com", "HR Manager", "Human Resources", "2020-08-19", "Active"),
                ("Chloe", "Wilson", "chloe.w@company.com", "Recruiter", "Human Resources", "2023-06-01", "On Leave"),
                ("Rohan", "Verma", "rohan.v@company.com", "Business Analyst", "Analytics", "2022-05-14", "Active"),
                ("Olivia", "Chen", "olivia.c@company.com", "Data Engineer", "Analytics", "2023-02-28", "Active"),
            ]
            for fn, ln, email, title, dept, hire, status in employees_seed:
                cursor.execute(
                    "INSERT INTO employees (first_name, last_name, email, role_title, department_id, hire_date, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (fn, ln, email, title, dept_map[dept], hire, status),
                )

            emp_ids = [r[0] for r in cursor.execute("SELECT employee_id FROM employees ORDER BY employee_id").fetchall()]
            salary_rows = [
                (emp_ids[0], 145000.0, 15000.0, "2024-01-01"),
                (emp_ids[1], 175000.0, 22000.0, "2024-01-01"),
                (emp_ids[2], 138000.0, 14000.0, "2024-01-01"),
                (emp_ids[3], 122000.0, 10000.0, "2024-01-01"),
                (emp_ids[4], 132000.0, 28000.0, "2024-01-01"),
                (emp_ids[5], 95000.0, 24000.0, "2024-01-01"),
                (emp_ids[6], 118000.0, 9000.0, "2024-01-01"),
                (emp_ids[7], 78000.0, 5000.0, "2024-01-01"),
                (emp_ids[8], 108000.0, 8000.0, "2024-01-01"),
                (emp_ids[9], 136000.0, 12000.0, "2024-01-01"),
            ]
            cursor.executemany(
                "INSERT INTO salaries (employee_id, annual_salary, bonus, effective_date) VALUES (?, ?, ?, ?)",
                salary_rows,
            )

            months = ["2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06"]
            att_rows = []
            for idx, eid in enumerate(emp_ids):
                for m_idx, month in enumerate(months):
                    total = 22 if m_idx != 1 else 20
                    missed = (idx + m_idx) % 3
                    if idx == 7 and m_idx >= 4:
                        missed = 8
                    att_rows.append((eid, month, total - missed, total))
            cursor.executemany(
                "INSERT INTO attendance (employee_id, month, days_present, days_total) VALUES (?, ?, ?, ?)",
                att_rows,
            )

        # Masked analytical views for BA / PM roles (only create when source tables exist)
        existing_tables = {
            r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "customers" in existing_tables:
            cursor.execute("DROP VIEW IF EXISTS v_customers_anonymized;")
            cursor.execute("""
            CREATE VIEW v_customers_anonymized AS
            SELECT customer_id, city, country, created_at
            FROM customers;
            """)
        if {"products", "categories", "order_items"}.issubset(existing_tables):
            cursor.execute("DROP VIEW IF EXISTS v_product_metrics;")
            cursor.execute("""
            CREATE VIEW v_product_metrics AS
            SELECT
                p.product_id,
                p.product_name,
                c.category_name,
                p.price,
                COALESCE(SUM(oi.quantity), 0) AS total_units_sold,
                ROUND(COALESCE(SUM(oi.quantity * oi.unit_price), 0), 2) AS total_revenue
            FROM products p
            JOIN categories c ON p.category_id = c.category_id
            LEFT JOIN order_items oi ON p.product_id = oi.product_id
            GROUP BY p.product_id, p.product_name, c.category_name, p.price;
            """)

        conn.commit()
