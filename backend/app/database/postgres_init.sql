-- ============================================================================
-- QuerySense AI SQL Analyst — Centralized PostgreSQL Schema & RBAC Setup
-- ============================================================================
-- Run against a fresh PostgreSQL database:
--   psql "$POSTGRES_ADMIN_URL" -f backend/app/database/postgres_init.sql
-- ============================================================================

-- 1. Commercial / E-Commerce Tables
CREATE TABLE IF NOT EXISTS customers (
    customer_id SERIAL PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL,
    created_at DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    category_id SERIAL PRIMARY KEY,
    category_name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id SERIAL PRIMARY KEY,
    product_name TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(category_id),
    price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date DATE NOT NULL,
    total_amount NUMERIC(12, 2) NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Completed', 'Pending', 'Cancelled', 'Shipped'))
);

CREATE TABLE IF NOT EXISTS order_items (
    order_item_id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL
);

-- 2. HR Tables
CREATE TABLE IF NOT EXISTS departments (
    department_id SERIAL PRIMARY KEY,
    department_name TEXT UNIQUE NOT NULL,
    location TEXT NOT NULL,
    budget NUMERIC(12, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS employees (
    employee_id SERIAL PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    role_title TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(department_id),
    hire_date DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Active', 'On Leave', 'Terminated'))
);

CREATE TABLE IF NOT EXISTS salaries (
    salary_id SERIAL PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id),
    annual_salary NUMERIC(12, 2) NOT NULL,
    bonus NUMERIC(12, 2) NOT NULL DEFAULT 0,
    effective_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS attendance (
    attendance_id SERIAL PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id),
    month TEXT NOT NULL,
    days_present INTEGER NOT NULL,
    days_total INTEGER NOT NULL
);

-- 3. Masked / Aggregated Analytical Views (No PII)
CREATE OR REPLACE VIEW v_customers_anonymized AS
SELECT customer_id, city, country, created_at
FROM customers;

CREATE OR REPLACE VIEW v_product_metrics AS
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

-- 4. Indexes
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_employees_dept ON employees(department_id);
CREATE INDEX IF NOT EXISTS idx_salaries_emp ON salaries(employee_id);
CREATE INDEX IF NOT EXISTS idx_attendance_emp ON attendance(employee_id);

-- 5. Read-Only RBAC Roles (defense-in-depth at the database engine level)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_ba') THEN
        CREATE ROLE role_ba NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_pm') THEN
        CREATE ROLE role_pm NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_sales') THEN
        CREATE ROLE role_sales NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_hr') THEN
        CREATE ROLE role_hr NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_admin') THEN
        CREATE ROLE role_admin NOLOGIN;
    END IF;
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;

-- Business Analyst: commerce metrics + anonymized customer view
GRANT USAGE ON SCHEMA public TO role_ba;
GRANT SELECT ON categories, products, orders, order_items, v_customers_anonymized TO role_ba;

-- Product Manager: catalog + aggregated product metrics
GRANT USAGE ON SCHEMA public TO role_pm;
GRANT SELECT ON categories, products, order_items, v_product_metrics TO role_pm;

-- Sales Manager: full commercial visibility (no HR)
GRANT USAGE ON SCHEMA public TO role_sales;
GRANT SELECT ON customers, categories, products, orders, order_items TO role_sales;

-- HR Manager: people & payroll only (no commerce)
GRANT USAGE ON SCHEMA public TO role_hr;
GRANT SELECT ON departments, employees, salaries, attendance TO role_hr;

-- Admin: read-only access across all tables and views
GRANT USAGE ON SCHEMA public TO role_admin;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO role_admin;

-- Optional Row-Level Security (RLS) example for regional Sales Managers:
-- ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
-- CREATE POLICY sales_country_policy ON customers
--   FOR SELECT TO role_sales
--   USING (current_setting('app.allowed_country', true) IS NULL
--          OR country = current_setting('app.allowed_country', true));
