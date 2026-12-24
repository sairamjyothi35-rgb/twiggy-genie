import json
import math
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(__file__), "twiggy.db")
DATASET_DIR = os.path.join(os.path.dirname(__file__), "..", "twiggy_genie_v1")

CITY_COORDS = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE,
            password_hash TEXT,
            name TEXT,
            city TEXT,
            address TEXT,
            lat REAL,
            lng REAL,
            diet TEXT DEFAULT 'nonveg',
            allergens TEXT DEFAULT '[]',
            budget REAL DEFAULT 500.0,
            token TEXT UNIQUE
        );

        CREATE TABLE IF NOT EXISTS restaurants (
            id TEXT PRIMARY KEY,
            name TEXT,
            city TEXT,
            cuisine TEXT,
            description TEXT,
            lat REAL,
            lng REAL,
            rating REAL,
            open_hours TEXT,
            is_open INTEGER,
            price_band INTEGER
        );

        CREATE TABLE IF NOT EXISTS dishes (
            id TEXT PRIMARY KEY,
            restaurant_id TEXT,
            name TEXT,
            veg_type TEXT,
            jain_friendly INTEGER,
            spice_level INTEGER,
            allergens TEXT,
            price REAL,
            prep_minutes INTEGER,
            rating REAL,
            FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
        );

        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            dish_id TEXT,
            quantity INTEGER DEFAULT 1,
            UNIQUE(user_id, dish_id)
        );

        CREATE TABLE IF NOT EXISTS order_previews (
            confirmation_id TEXT PRIMARY KEY,
            user_id TEXT,
            cart_snapshot TEXT,
            total_amount REAL,
            requires_high_value_ack INTEGER,
            expires_at TEXT,
            used INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            restaurant_id TEXT,
            restaurant_name TEXT,
            items TEXT,
            total_amount REAL,
            status TEXT,
            eta_minutes INTEGER,
            created_at TEXT
        );
        """
    )

    count = cur.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
    if count == 0:
        with open(os.path.join(DATASET_DIR, "restaurants.json"), encoding="utf-8") as f:
            restaurants = json.load(f)
        for r in restaurants:
            cur.execute(
                """INSERT INTO restaurants
                   (id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    r["id"],
                    r["name"],
                    r["city"],
                    r["cuisine"],
                    r["description"],
                    r["lat"],
                    r["lng"],
                    r["rating"],
                    r["open_hours"],
                    1 if r["is_open"] else 0,
                    r["price_band"],
                ),
            )

        with open(os.path.join(DATASET_DIR, "dishes.json"), encoding="utf-8") as f:
            dishes = json.load(f)
        for d in dishes:
            cur.execute(
                """INSERT INTO dishes
                   (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    d["id"],
                    d["restaurant_id"],
                    d["name"],
                    d["veg_type"],
                    1 if d["jain_friendly"] else 0,
                    d["spice_level"],
                    json.dumps([a.lower() for a in d.get("allergens", [])]),
                    d["price"],
                    d["prep_minutes"],
                    d["rating"],
                ),
            )

        demo_lat, demo_lng = CITY_COORDS["bengaluru"]
        cur.execute(
            """INSERT OR IGNORE INTO users
               (id, email, password_hash, name, city, address, lat, lng, diet, allergens, budget, token)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "user_demo",
                "demo@twiggy.in",
                "demo123",
                "Demo User",
                "Bengaluru",
                "Indiranagar, Bengaluru",
                demo_lat,
                demo_lng,
                "veg",
                json.dumps(["peanut"]),
                500.0,
                "demo-token-123",
            ),
        )

    conn.commit()
    conn.close()


def calc_eta(prep_minutes: int, rest_lat: float, rest_lng: float, user_lat: float, user_lng: float) -> int:
    r = 6371.0
    dlat = math.radians(user_lat - rest_lat)
    dlng = math.radians(user_lng - rest_lng)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(rest_lat))
        * math.cos(math.radians(user_lat))
        * math.sin(dlng / 2) ** 2
    )
    km = 2 * r * math.asin(math.sqrt(a))
    travel_mins = max(5, round(km * 3))
    return prep_minutes + travel_mins
