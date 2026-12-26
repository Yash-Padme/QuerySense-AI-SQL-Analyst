-- ============================================================================
-- Blinkit-Style Quick-Commerce Database Schema & RBAC (PostgreSQL)
-- ============================================================================

CREATE TABLE IF NOT EXISTS dark_stores (
    store_id SERIAL PRIMARY KEY,
    store_code TEXT UNIQUE NOT NULL,
    store_name TEXT NOT NULL,
    city TEXT NOT NULL,
    state TEXT NOT NULL,
    geo_coords TEXT NOT NULL,
    capacity_skus INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_partners (
    partner_id SERIAL PRIMARY KEY,
    full_name TEXT NOT NULL,
    phone TEXT UNIQUE NOT NULL,
    store_id INTEGER NOT NULL REFERENCES dark_stores(store_id),
    vehicle_type TEXT NOT NULL CHECK (vehicle_type IN ('EV Scooter', 'Petrol Bike', 'Bicycle')),
    shift TEXT NOT NULL CHECK (shift IN ('Morning', 'Afternoon', 'Night')),
    rating NUMERIC(3, 2) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS categories (
    category_id SERIAL PRIMARY KEY,
    category_name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id SERIAL PRIMARY KEY,
    product_name TEXT NOT NULL,
    brand TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(category_id),
    unit_label TEXT NOT NULL,
    mrp NUMERIC(10, 2) NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    margin_pct NUMERIC(5, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    inventory_id SERIAL PRIMARY KEY,
    store_id INTEGER NOT NULL REFERENCES dark_stores(store_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    stock_qty INTEGER NOT NULL,
    reorder_level INTEGER NOT NULL,
    last_restocked DATE NOT NULL,
    UNIQUE (store_id, product_id)
);

CREATE TABLE IF NOT EXISTS coupons (
    coupon_code TEXT PRIMARY KEY,
    discount_type TEXT NOT NULL CHECK (discount_type IN ('Flat', 'Percent', 'Delivery')),
    discount_value NUMERIC(10, 2) NOT NULL,
    min_order_value NUMERIC(10, 2) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id SERIAL PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    city TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    segment TEXT NOT NULL CHECK (segment IN ('Regular', 'VIP', 'New')),
    created_at DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    dark_store_id INTEGER NOT NULL REFERENCES dark_stores(store_id),
    delivery_partner_id INTEGER REFERENCES delivery_partners(partner_id),
    order_date DATE NOT NULL,
    order_hour INTEGER NOT NULL,
    subtotal NUMERIC(12, 2) NOT NULL,
    discount_amount NUMERIC(10, 2) NOT NULL DEFAULT 0,
    delivery_fee NUMERIC(10, 2) NOT NULL DEFAULT 0,
    total_amount NUMERIC(12, 2) NOT NULL,
    coupon_code TEXT REFERENCES coupons(coupon_code),
    payment_method TEXT NOT NULL CHECK (payment_method IN ('UPI', 'Card', 'Wallet', 'COD')),
    delivery_time_minutes INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Completed', 'Pending', 'Cancelled', 'Shipped'))
);

CREATE TABLE IF NOT EXISTS order_items (
    order_item_id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL
);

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

-- Masked & aggregated views
CREATE OR REPLACE VIEW v_customers_anonymized AS
SELECT customer_id, city, country, segment, created_at FROM customers;

CREATE OR REPLACE VIEW v_product_metrics AS
SELECT
    p.product_id, p.product_name, p.brand, c.category_name, p.mrp, p.price, p.margin_pct,
    COALESCE(SUM(oi.quantity), 0) AS total_units_sold,
    ROUND(COALESCE(SUM(oi.quantity * oi.unit_price), 0), 2) AS total_revenue
FROM products p
JOIN categories c ON p.category_id = c.category_id
LEFT JOIN order_items oi ON p.product_id = oi.product_id
GROUP BY p.product_id, p.product_name, p.brand, c.category_name, p.mrp, p.price, p.margin_pct;

CREATE OR REPLACE VIEW v_store_sla_metrics AS
SELECT
    ds.store_id, ds.store_code, ds.store_name, ds.city,
    COUNT(o.order_id) AS total_orders,
    ROUND(AVG(o.delivery_time_minutes), 2) AS avg_delivery_minutes,
    ROUND(100.0 * SUM(CASE WHEN o.delivery_time_minutes <= 15 THEN 1 ELSE 0 END) / NULLIF(COUNT(o.order_id), 0), 2) AS on_time_15min_pct,
    ROUND(SUM(CASE WHEN o.status = 'Completed' THEN o.total_amount ELSE 0 END), 2) AS completed_revenue
FROM dark_stores ds
LEFT JOIN orders o ON ds.store_id = o.dark_store_id
GROUP BY ds.store_id, ds.store_code, ds.store_name, ds.city;

-- RBAC Read-Only Roles
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_ba') THEN CREATE ROLE role_ba NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_pm') THEN CREATE ROLE role_pm NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_sales') THEN CREATE ROLE role_sales NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_hr') THEN CREATE ROLE role_hr NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'role_admin') THEN CREATE ROLE role_admin NOLOGIN; END IF;
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO role_ba, role_pm, role_sales, role_hr, role_admin;
GRANT SELECT ON categories, products, orders, order_items, dark_stores, inventory, coupons, v_customers_anonymized, v_store_sla_metrics TO role_ba;
GRANT SELECT ON categories, products, order_items, inventory, coupons, v_product_metrics TO role_pm;
GRANT SELECT ON customers, categories, products, orders, order_items, dark_stores, delivery_partners, coupons, v_store_sla_metrics TO role_sales;
GRANT SELECT ON departments, employees, salaries, attendance TO role_hr;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO role_admin;
