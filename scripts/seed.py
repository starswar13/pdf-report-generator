from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "report.db"
PRODUCTS = ["Laptop Stand", "Wireless Mouse", "Keyboard", "USB-C Hub", "Monitor", "Webcam"]
CUSTOMERS = ["Aarav", "Diya", "Ishaan", "Kavya", "Meera", "Rohan", "Sara", "Vivaan", "Anaya", "Kabir"]


def seed_database() -> int:
    random.seed(42)
    today = date.today()
    rows = []
    for _ in range(200):
        order_date = today - timedelta(days=random.randint(0, 29))
        rows.append(
            (
                random.choice(CUSTOMERS),
                random.choice(PRODUCTS),
                round(random.uniform(5, 200), 2),
                order_date.isoformat(),
            )
        )

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer TEXT NOT NULL,
                product TEXT NOT NULL,
                amount REAL NOT NULL CHECK (amount >= 0),
                created_at TEXT NOT NULL
            )"""
        )
        # Clear first so running this script repeatedly never duplicates seed data.
        connection.execute("DELETE FROM orders")
        connection.execute("DELETE FROM sqlite_sequence WHERE name = 'orders'")
        connection.executemany(
            "INSERT INTO orders (customer, product, amount, created_at) VALUES (?, ?, ?, ?)",
            rows,
        )
    return len(rows)


if __name__ == "__main__":
    count = seed_database()
    print(f"Seeded {count} orders into {DB_PATH}")
