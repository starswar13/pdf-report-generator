from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from app.report_service import build_report_html, get_report_data


def make_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer TEXT, product TEXT, amount REAL, created_at TEXT)"
    )
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    connection.executemany(
        "INSERT INTO orders (customer, product, amount, created_at) VALUES (?, ?, ?, ?)",
        [
            ("Asha", "Keyboard", 100.0, today),
            ("Ravi", "Mouse", 50.0, today),
            ("Asha", "Keyboard", 25.0, yesterday),
        ],
    )
    return connection


def test_report_aggregations_are_correct() -> None:
    connection = make_connection()
    data = get_report_data(connection)
    assert data["total_orders"] == 3
    assert data["total_revenue"] == 175.0
    assert data["top_products"][0]["product"] == "Keyboard"
    assert data["top_products"][0]["revenue"] == 125.0
    assert sum(day["orders"] for day in data["orders_per_day"]) == 3
    assert len(data["orders"]) == 3
    connection.close()


def test_html_contains_report_sections_and_all_orders() -> None:
    connection = make_connection()
    html = build_report_html(get_report_data(connection))
    assert "Sales Performance Report" in html
    assert "Top 5 products by revenue" in html
    assert "Orders per day" in html
    assert "All orders" in html
    assert "Asha" in html
    assert "break-inside: avoid" in html
    assert "<thead>" in html
    connection.close()


def test_html_escapes_customer_and_product_text() -> None:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer TEXT, product TEXT, amount REAL, created_at TEXT)"
    )
    connection.execute(
        "INSERT INTO orders (customer, product, amount, created_at) VALUES (?, ?, ?, ?)",
        ("<script>alert(1)</script>", "Safe product", 10, date.today().isoformat()),
    )
    html = build_report_html(get_report_data(connection))
    assert "&lt;script&gt;" in html
    assert "<script>alert(1)</script>" not in html
    connection.close()
