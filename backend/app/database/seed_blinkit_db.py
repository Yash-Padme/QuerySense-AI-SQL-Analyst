"""
Seed a realistic quick-commerce demo database inspired by Blinkit (10-minute delivery).

Creates:  data/blinkit_demo.db  (leaves data/company.db untouched unless --replace is passed)

Usage (from backend/):
    python -m app.database.seed_blinkit_db
    python -m app.database.seed_blinkit_db --out ../data/blinkit_demo.db
"""

import argparse
import random
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

DEFAULT_OUT = Path(__file__).resolve().parents[3] / "data" / "blinkit_demo.db"

CITIES_AND_STORES = [
    ("BLR-KRM-01", "Koramangala Dark Store", "Bengaluru", "Karnataka", "12.9352,77.6245", 12000),
    ("BLR-IND-02", "Indiranagar Dark Store", "Bengaluru", "Karnataka", "12.9784,77.6408", 11000),
    ("MUM-BND-01", "Bandra West Dark Store", "Mumbai", "Maharashtra", "19.0596,72.8295", 13500),
    ("MUM-POW-02", "Powai Dark Store", "Mumbai", "Maharashtra", "19.1176,72.9060", 10500),
    ("DEL-CP-01", "Connaught Place Dark Store", "New Delhi", "Delhi", "28.6315,77.2167", 14000),
    ("DEL-GGN-02", "Gurgaon CyberHub Dark Store", "Gurugram", "Haryana", "28.4950,77.0895", 12500),
    ("HYD-JUB-01", "Jubilee Hills Dark Store", "Hyderabad", "Telangana", "17.4319,78.4071", 10000),
    ("PUN-KOT-01", "Kothrud Dark Store", "Pune", "Maharashtra", "18.5074,73.8077", 9500),
]

CATEGORIES = [
    "Fruits & Vegetables",
    "Dairy & Breakfast",
    "Snacks & Munchies",
    "Cold Drinks & Juices",
    "Instant & Frozen Food",
    "Staples & Cooking",
    "Personal Care",
    "Household Essentials",
]

# (product_name, brand, category, unit_label, mrp, selling_price, margin_pct)
PRODUCTS = [
    # Fruits & Vegetables
    ("Fresh Banana Robusta", "FreshFarm", "Fruits & Vegetables", "6 pcs", 50.0, 39.0, 28.0),
    ("Organic Tomato Hybrid", "FreshFarm", "Fruits & Vegetables", "500 g", 40.0, 29.0, 26.0),
    ("Onion Red", "FreshFarm", "Fruits & Vegetables", "1 kg", 55.0, 42.0, 22.0),
    ("Potato Fresh", "FreshFarm", "Fruits & Vegetables", "1 kg", 45.0, 34.0, 24.0),
    ("Shimla Apple", "HimachalGold", "Fruits & Vegetables", "4 pcs", 180.0, 149.0, 25.0),
    # Dairy & Breakfast
    ("Amul Gold Full Cream Milk", "Amul", "Dairy & Breakfast", "500 ml", 35.0, 34.0, 10.0),
    ("Amul Taaza Toned Milk", "Amul", "Dairy & Breakfast", "1 L", 58.0, 56.0, 10.0),
    ("Mother Dairy Classic Curd", "Mother Dairy", "Dairy & Breakfast", "400 g", 35.0, 32.0, 15.0),
    ("Amul Salted Butter", "Amul", "Dairy & Breakfast", "100 g", 60.0, 58.0, 12.0),
    ("Brown Bread Whole Wheat", "Harvest Gold", "Dairy & Breakfast", "400 g", 55.0, 50.0, 20.0),
    ("Farm Fresh White Eggs", "Eggoz", "Dairy & Breakfast", "6 pcs", 75.0, 62.0, 24.0),
    ("Kellogg's Corn Flakes", "Kellogg's", "Dairy & Breakfast", "475 g", 230.0, 199.0, 22.0),
    # Snacks & Munchies
    ("Lay's India's Magic Masala", "Lay's", "Snacks & Munchies", "50 g", 20.0, 20.0, 20.0),
    ("Kurkure Masala Munch", "Kurkure", "Snacks & Munchies", "75 g", 20.0, 20.0, 22.0),
    ("Haldiram's Aloo Bhujia", "Haldiram's", "Snacks & Munchies", "200 g", 60.0, 54.0, 25.0),
    ("ACT II Golden Sizzle Popcorn", "ACT II", "Snacks & Munchies", "3 x 30 g", 45.0, 38.0, 26.0),
    ("Cadbury Dairy Milk Silk", "Cadbury", "Snacks & Munchies", "60 g", 90.0, 82.0, 18.0),
    ("Bikano Roasted Salted Peanuts", "Bikano", "Snacks & Munchies", "200 g", 70.0, 59.0, 27.0),
    # Cold Drinks & Juices
    ("Coca-Cola Zero Sugar", "Coca-Cola", "Cold Drinks & Juices", "750 ml", 45.0, 40.0, 20.0),
    ("Thums Up Soft Drink", "Thums Up", "Cold Drinks & Juices", "750 ml", 45.0, 42.0, 19.0),
    ("Real Activ Orange Juice", "Real", "Cold Drinks & Juices", "1 L", 145.0, 119.0, 28.0),
    ("Paper Boat Aamras", "Paper Boat", "Cold Drinks & Juices", "250 ml", 35.0, 30.0, 30.0),
    ("Bisleri Mineral Water", "Bisleri", "Cold Drinks & Juices", "1 L", 20.0, 20.0, 18.0),
    # Instant & Frozen Food
    ("Maggi 2-Minute Masala Noodles", "Nestle", "Instant & Frozen Food", "4 x 70 g", 60.0, 56.0, 15.0),
    ("McCain French Fries", "McCain", "Instant & Frozen Food", "420 g", 135.0, 115.0, 26.0),
    ("ID Fresh Idli Dosa Batter", "iD Fresh", "Instant & Frozen Food", "1 kg", 95.0, 84.0, 24.0),
    ("Yippee Magic Masala Noodles", "Sunfeast", "Instant & Frozen Food", "280 g", 60.0, 52.0, 19.0),
    ("Knorr Classic Tomato Soup", "Knorr", "Instant & Frozen Food", "53 g", 65.0, 57.0, 25.0),
    # Staples & Cooking
    ("Aashirvaad Superior MP Atta", "Aashirvaad", "Staples & Cooking", "5 kg", 295.0, 259.0, 14.0),
    ("Fortune Sunlite Sunflower Oil", "Fortune", "Staples & Cooking", "1 L", 165.0, 142.0, 12.0),
    ("Tata Salt Iodised", "Tata", "Staples & Cooking", "1 kg", 28.0, 27.0, 14.0),
    ("India Gate Basmati Rice", "India Gate", "Staples & Cooking", "1 kg", 145.0, 119.0, 18.0),
    ("Tata Sampann Toor Dal", "Tata Sampann", "Staples & Cooking", "1 kg", 215.0, 189.0, 17.0),
    # Personal Care
    ("Dove Cream Beauty Bathing Bar", "Dove", "Personal Care", "3 x 100 g", 195.0, 165.0, 23.0),
    ("Colgate Strong Teeth Toothpaste", "Colgate", "Personal Care", "200 g", 125.0, 108.0, 22.0),
    ("Head & Shoulders Shampoo", "Head & Shoulders", "Personal Care", "340 ml", 349.0, 289.0, 27.0),
    # Household Essentials
    ("Surf Excel Matic Liquid", "Surf Excel", "Household Essentials", "1 L", 245.0, 215.0, 21.0),
    ("Vim Dishwash Gel Lemon", "Vim", "Household Essentials", "500 ml", 130.0, 112.0, 23.0),
    ("Lizol Citrus Disinfectant", "Lizol", "Household Essentials", "975 ml", 215.0, 182.0, 24.0),
    ("Harpic Power Plus Toilet Cleaner", "Harpic", "Household Essentials", "500 ml", 109.0, 96.0, 22.0),
]

COUPONS = [
    ("FIRST50", "Flat", 50.0, 199.0, 1),
    ("BLINKIT100", "Flat", 100.0, 699.0, 1),
    ("FREEDEL", "Delivery", 25.0, 149.0, 1),
    ("WEEKEND20", "Percent", 20.0, 399.0, 1),
    ("DAIRY15", "Percent", 15.0, 249.0, 1),
    ("MIDNIGHT25", "Flat", 25.0, 199.0, 0),
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Reyansh", "Rohan", "Karan",
    "Ananya", "Diya", "Isha", "Kavya", "Meera", "Neha", "Priya", "Riya",
    "Sneha", "Tanvi", "Pooja", "Shruti", "Siddharth", "Nikhil", "Rahul", "Varun",
]
LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Mehta", "Nair", "Reddy", "Iyer", "Gupta",
    "Singh", "Joshi", "Kulkarni", "Bhat", "Malhotra", "Kapoor", "Desai", "Rao",
]

DEPARTMENTS = [
    ("Dark Store Operations", "Bengaluru", 2400000.0),
    ("Supply Chain & Logistics", "Gurugram", 1850000.0),
    ("Engineering & Tech", "Bengaluru", 3200000.0),
    ("Growth & Marketing", "Mumbai", 1450000.0),
    ("Customer Support", "Hyderabad", 980000.0),
    ("Human Resources", "Gurugram", 620000.0),
]

ROLE_TITLES = {
    "Dark Store Operations": ["Store Ops Manager", "Shift Lead", "Inventory Planner", "Quality Executive", "Ops Analyst"],
    "Supply Chain & Logistics": ["Supply Chain Lead", "Fleet Coordinator", "Procurement Manager", "Demand Planner", "Hub Analyst"],
    "Engineering & Tech": ["Staff Backend Engineer", "Senior Frontend Engineer", "ML Engineer", "Data Engineer", "DevOps Engineer"],
    "Growth & Marketing": ["Growth Manager", "Category Manager", "Brand Strategist", "Performance Marketer", "Pricing Analyst"],
    "Customer Support": ["Support Lead", "Escalation Specialist", "QA Analyst", "Support Associate", "Ops Coordinator"],
    "Human Resources": ["HR Manager", "Talent Acquisition Lead", "People Partner", "Payroll Specialist", "L&D Coordinator"],
}


def seed_blinkit_database(output_path: Path = DEFAULT_OUT) -> Path:
    rng = random.Random(2025)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    with closing(sqlite3.connect(output_path)) as conn:
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")

        cur.executescript("""
        CREATE TABLE dark_stores (
            store_id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_code TEXT UNIQUE NOT NULL,
            store_name TEXT NOT NULL,
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            geo_coords TEXT NOT NULL,
            capacity_skus INTEGER NOT NULL
        );

        CREATE TABLE delivery_partners (
            partner_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            phone TEXT UNIQUE NOT NULL,
            store_id INTEGER NOT NULL,
            vehicle_type TEXT NOT NULL CHECK (vehicle_type IN ('EV Scooter', 'Petrol Bike', 'Bicycle')),
            shift TEXT NOT NULL CHECK (shift IN ('Morning', 'Afternoon', 'Night')),
            rating REAL NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (store_id) REFERENCES dark_stores (store_id)
        );

        CREATE TABLE categories (
            category_id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            brand TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            unit_label TEXT NOT NULL,
            mrp REAL NOT NULL,
            price REAL NOT NULL,
            margin_pct REAL NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories (category_id)
        );

        CREATE TABLE inventory (
            inventory_id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            stock_qty INTEGER NOT NULL,
            reorder_level INTEGER NOT NULL,
            last_restocked DATE NOT NULL,
            UNIQUE (store_id, product_id),
            FOREIGN KEY (store_id) REFERENCES dark_stores (store_id),
            FOREIGN KEY (product_id) REFERENCES products (product_id)
        );

        CREATE TABLE coupons (
            coupon_code TEXT PRIMARY KEY,
            discount_type TEXT NOT NULL CHECK (discount_type IN ('Flat', 'Percent', 'Delivery')),
            discount_value REAL NOT NULL,
            min_order_value REAL NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            city TEXT NOT NULL,
            country TEXT NOT NULL DEFAULT 'India',
            segment TEXT NOT NULL CHECK (segment IN ('Regular', 'VIP', 'New')),
            created_at DATE NOT NULL
        );

        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            dark_store_id INTEGER NOT NULL,
            delivery_partner_id INTEGER,
            order_date DATE NOT NULL,
            order_hour INTEGER NOT NULL,
            subtotal REAL NOT NULL,
            discount_amount REAL NOT NULL DEFAULT 0,
            delivery_fee REAL NOT NULL DEFAULT 0,
            total_amount REAL NOT NULL,
            coupon_code TEXT,
            payment_method TEXT NOT NULL CHECK (payment_method IN ('UPI', 'Card', 'Wallet', 'COD')),
            delivery_time_minutes INTEGER NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('Completed', 'Pending', 'Cancelled', 'Shipped')),
            FOREIGN KEY (customer_id) REFERENCES customers (customer_id),
            FOREIGN KEY (dark_store_id) REFERENCES dark_stores (store_id),
            FOREIGN KEY (delivery_partner_id) REFERENCES delivery_partners (partner_id),
            FOREIGN KEY (coupon_code) REFERENCES coupons (coupon_code)
        );

        CREATE TABLE order_items (
            order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (order_id),
            FOREIGN KEY (product_id) REFERENCES products (product_id)
        );

        CREATE TABLE departments (
            department_id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_name TEXT UNIQUE NOT NULL,
            location TEXT NOT NULL,
            budget REAL NOT NULL
        );

        CREATE TABLE employees (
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

        CREATE TABLE salaries (
            salary_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            annual_salary REAL NOT NULL,
            bonus REAL NOT NULL DEFAULT 0,
            effective_date DATE NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES employees (employee_id)
        );

        CREATE TABLE attendance (
            attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            month TEXT NOT NULL,
            days_present INTEGER NOT NULL,
            days_total INTEGER NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES employees (employee_id)
        );

        CREATE INDEX idx_products_category ON products(category_id);
        CREATE INDEX idx_inventory_store ON inventory(store_id);
        CREATE INDEX idx_inventory_stock ON inventory(stock_qty);
        CREATE INDEX idx_orders_customer ON orders(customer_id);
        CREATE INDEX idx_orders_store ON orders(dark_store_id);
        CREATE INDEX idx_orders_date ON orders(order_date);
        CREATE INDEX idx_orders_status ON orders(status);
        CREATE INDEX idx_order_items_order ON order_items(order_id);
        CREATE INDEX idx_order_items_product ON order_items(product_id);
        CREATE INDEX idx_employees_dept ON employees(department_id);
        CREATE INDEX idx_salaries_emp ON salaries(employee_id);
        CREATE INDEX idx_attendance_emp ON attendance(employee_id);
        """)

        # 1. Dark stores
        cur.executemany(
            "INSERT INTO dark_stores (store_code, store_name, city, state, geo_coords, capacity_skus) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            CITIES_AND_STORES,
        )
        store_rows = cur.execute("SELECT store_id, city FROM dark_stores").fetchall()
        city_to_stores: dict[str, list[int]] = {}
        for sid, city in store_rows:
            city_to_stores.setdefault(city, []).append(sid)

        # 2. Delivery partners (3 per dark store)
        partner_rows = []
        vehicles = ["EV Scooter", "EV Scooter", "Petrol Bike", "Bicycle"]
        shifts = ["Morning", "Afternoon", "Night"]
        phone_seq = 9810000000
        partners_by_store: dict[int, list[int]] = {}
        for sid, _city in store_rows:
            for sh_idx in range(3):
                fn = rng.choice(FIRST_NAMES)
                ln = rng.choice(LAST_NAMES)
                phone_seq += 1
                cur.execute(
                    "INSERT INTO delivery_partners (full_name, phone, store_id, vehicle_type, shift, rating, is_active) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        f"{fn} {ln}",
                        f"+91-{phone_seq}",
                        sid,
                        rng.choice(vehicles),
                        shifts[sh_idx],
                        round(rng.uniform(4.1, 5.0), 2),
                        1 if rng.random() > 0.08 else 0,
                    ),
                )
                partners_by_store.setdefault(sid, []).append(cur.lastrowid)

        # 3. Categories & Products
        cur.executemany("INSERT INTO categories (category_name) VALUES (?)", [(c,) for c in CATEGORIES])
        cat_map = {
            name: cid for cid, name in cur.execute("SELECT category_id, category_name FROM categories").fetchall()
        }
        cur.executemany(
            "INSERT INTO products (product_name, brand, category_id, unit_label, mrp, price, margin_pct) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(n, b, cat_map[c], u, mrp, p, m) for n, b, c, u, mrp, p, m in PRODUCTS],
        )
        prod_rows = cur.execute("SELECT product_id, price FROM products").fetchall()

        # 4. Inventory across all dark stores (with realistic low-stock / stockout edge cases)
        inv_rows = []
        for sid, _city in store_rows:
            for pid, _price in prod_rows:
                roll = rng.random()
                if roll < 0.05:
                    qty = 0  # out of stock
                elif roll < 0.16:
                    qty = rng.randint(1, 9)  # low stock alert
                else:
                    qty = rng.randint(25, 180)
                restock_day = date(2025, 6, 28) - timedelta(days=rng.randint(0, 6))
                inv_rows.append((sid, pid, qty, 15, restock_day.isoformat()))
        cur.executemany(
            "INSERT INTO inventory (store_id, product_id, stock_qty, reorder_level, last_restocked) "
            "VALUES (?, ?, ?, ?, ?)",
            inv_rows,
        )

        # 5. Coupons
        cur.executemany(
            "INSERT INTO coupons (coupon_code, discount_type, discount_value, min_order_value, is_active) "
            "VALUES (?, ?, ?, ?, ?)",
            COUPONS,
        )

        # 6. Customers (120)
        cust_cities = list(city_to_stores.keys())
        customer_city_map: list[tuple[int, str]] = []
        for i in range(1, 121):
            fn = rng.choice(FIRST_NAMES)
            ln = rng.choice(LAST_NAMES)
            city = rng.choice(cust_cities)
            segment = rng.choices(["Regular", "VIP", "New"], weights=[60, 20, 20])[0]
            created = date(2024, 1, 1) + timedelta(days=rng.randint(0, 500))
            cur.execute(
                "INSERT INTO customers (first_name, last_name, email, city, country, segment, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (fn, ln, f"{fn.lower()}.{ln.lower()}.{i}@blinkdemo.in", city, "India", segment, created.isoformat()),
            )
            customer_city_map.append((cur.lastrowid, city))

        # 7. Orders (1,200 across Jul 2024 – Jun 2025) + Order Items
        start_date = date(2024, 7, 1)
        peak_hours = [7, 8, 9, 10, 12, 13, 17, 18, 19, 20, 21, 22, 23]
        hour_weights = [6, 12, 14, 8, 7, 6, 8, 13, 16, 15, 10, 6, 3]
        payments = ["UPI", "Card", "Wallet", "COD"]
        pay_weights = [64, 16, 12, 8]
        statuses = ["Completed", "Pending", "Shipped", "Cancelled"]
        status_weights = [80, 6, 8, 6]
        active_coupons = [c for c in COUPONS if c[4] == 1]

        for _ in range(1200):
            cid, city = rng.choice(customer_city_map)
            store_id = rng.choice(city_to_stores[city])
            partner_id = rng.choice(partners_by_store[store_id])
            o_date = start_date + timedelta(days=rng.randint(0, 364))
            o_hour = rng.choices(peak_hours, weights=hour_weights)[0]

            items = rng.sample(prod_rows, rng.randint(1, 5))
            subtotal = 0.0
            pending_items = []
            for pid, price in items:
                qty = rng.choices([1, 2, 3], weights=[70, 22, 8])[0]
                subtotal += price * qty
                pending_items.append((pid, qty, price))
            subtotal = round(subtotal, 2)

            delivery_fee = 0.0 if subtotal >= 199.0 else 25.0
            coupon_code = None
            discount = 0.0
            if rng.random() < 0.30:
                code, dtype, dval, min_ov, _act = rng.choice(active_coupons)
                if subtotal >= min_ov:
                    coupon_code = code
                    if dtype == "Flat":
                        discount = dval
                    elif dtype == "Percent":
                        discount = round(subtotal * dval / 100.0, 2)
                    elif dtype == "Delivery":
                        discount = delivery_fee

            total = round(max(0.0, subtotal - discount + delivery_fee), 2)
            # Peak evening orders take slightly longer (still mostly 8-18 min!)
            base_mins = rng.randint(7, 15)
            sla_mins = base_mins + (rng.randint(1, 6) if o_hour in (19, 20, 21) else 0)
            status = rng.choices(statuses, weights=status_weights)[0]
            payment = rng.choices(payments, weights=pay_weights)[0]

            cur.execute(
                "INSERT INTO orders ("
                "customer_id, dark_store_id, delivery_partner_id, order_date, order_hour, "
                "subtotal, discount_amount, delivery_fee, total_amount, coupon_code, "
                "payment_method, delivery_time_minutes, status"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    cid, store_id, partner_id, o_date.isoformat(), o_hour,
                    subtotal, discount, delivery_fee, total, coupon_code,
                    payment, sla_mins, status,
                ),
            )
            order_id = cur.lastrowid
            cur.executemany(
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
                [(order_id, pid, qty, price) for pid, qty, price in pending_items],
            )

        # 8. HR Tables (30 employees across 6 departments)
        cur.executemany(
            "INSERT INTO departments (department_name, location, budget) VALUES (?, ?, ?)",
            DEPARTMENTS,
        )
        dept_map = {
            name: did for did, name in cur.execute("SELECT department_id, department_name FROM departments").fetchall()
        }
        emp_seq = 0
        emp_ids = []
        for dept_name, _loc, _bud in DEPARTMENTS:
            titles = ROLE_TITLES[dept_name]
            for idx in range(5):
                emp_seq += 1
                fn = rng.choice(FIRST_NAMES)
                ln = rng.choice(LAST_NAMES)
                hire = date(2020, 1, 1) + timedelta(days=rng.randint(0, 1800))
                status = "On Leave" if emp_seq in (9, 22) else "Active"
                cur.execute(
                    "INSERT INTO employees (first_name, last_name, email, role_title, department_id, hire_date, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (fn, ln, f"{fn.lower()}.{ln.lower()}.{emp_seq}@blinkcorp.in", titles[idx], dept_map[dept_name], hire.isoformat(), status),
                )
                eid = cur.lastrowid
                emp_ids.append(eid)

                base_sal = {
                    "Engineering & Tech": 2400000,
                    "Supply Chain & Logistics": 1300000,
                    "Dark Store Operations": 950000,
                    "Growth & Marketing": 1450000,
                    "Customer Support": 650000,
                    "Human Resources": 1050000,
                }[dept_name]
                annual = round(base_sal * rng.uniform(0.75, 1.35), -3)
                bonus = round(annual * rng.uniform(0.08, 0.18), -3)
                cur.execute(
                    "INSERT INTO salaries (employee_id, annual_salary, bonus, effective_date) VALUES (?, ?, ?, ?)",
                    (eid, annual, bonus, "2025-01-01"),
                )

        att_rows = []
        for eid in emp_ids:
            for month in ["2025-01", "2025-02", "2025-03", "2025-04", "2025-05", "2025-06"]:
                total_days = 20 if month == "2025-02" else 22
                missed = rng.choices([0, 1, 2, 3, 5], weights=[40, 30, 18, 9, 3])[0]
                att_rows.append((eid, month, total_days - missed, total_days))
        cur.executemany(
            "INSERT INTO attendance (employee_id, month, days_present, days_total) VALUES (?, ?, ?, ?)",
            att_rows,
        )

        # 9. Masked & Aggregated Analytical Views (RBAC-safe)
        cur.executescript("""
        CREATE VIEW v_customers_anonymized AS
        SELECT customer_id, city, country, segment, created_at
        FROM customers;

        CREATE VIEW v_product_metrics AS
        SELECT
            p.product_id,
            p.product_name,
            p.brand,
            c.category_name,
            p.mrp,
            p.price,
            p.margin_pct,
            COALESCE(SUM(oi.quantity), 0) AS total_units_sold,
            ROUND(COALESCE(SUM(oi.quantity * oi.unit_price), 0), 2) AS total_revenue
        FROM products p
        JOIN categories c ON p.category_id = c.category_id
        LEFT JOIN order_items oi ON p.product_id = oi.product_id
        GROUP BY p.product_id, p.product_name, p.brand, c.category_name, p.mrp, p.price, p.margin_pct;

        CREATE VIEW v_store_sla_metrics AS
        SELECT
            ds.store_id,
            ds.store_code,
            ds.store_name,
            ds.city,
            COUNT(o.order_id) AS total_orders,
            ROUND(AVG(o.delivery_time_minutes), 2) AS avg_delivery_minutes,
            ROUND(100.0 * SUM(CASE WHEN o.delivery_time_minutes <= 15 THEN 1 ELSE 0 END) / NULLIF(COUNT(o.order_id), 0), 2) AS on_time_15min_pct,
            ROUND(SUM(CASE WHEN o.status = 'Completed' THEN o.total_amount ELSE 0 END), 2) AS completed_revenue
        FROM dark_stores ds
        LEFT JOIN orders o ON ds.store_id = o.dark_store_id
        GROUP BY ds.store_id, ds.store_code, ds.store_name, ds.city;
        """)

        conn.commit()

        print(f"Created Blinkit quick-commerce demo DB at: {output_path}")
        for tbl in [
            "dark_stores", "delivery_partners", "categories", "products",
            "inventory", "coupons", "customers", "orders", "order_items",
            "departments", "employees", "salaries", "attendance",
        ]:
            cnt = cur.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            print(f"  {tbl:20s} -> {cnt:,} rows")

    return output_path


def main():
    parser = argparse.ArgumentParser(description="Seed Blinkit-like quick-commerce demo SQLite DB.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output SQLite DB file path.")
    args = parser.parse_args()
    seed_blinkit_database(args.out.resolve())


if __name__ == "__main__":
    main()
