from __future__ import annotations

import html
import os
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from app.db import get_connection

REPORTS_DIR = Path(os.getenv("REPORTS_DIR", Path(__file__).resolve().parents[1] / "reports"))
_report_lock = threading.Lock()


def get_report_data(connection) -> dict[str, Any]:
    total_orders = connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    total_revenue = connection.execute("SELECT COALESCE(SUM(amount), 0) FROM orders").fetchone()[0]

    top_products = connection.execute(
        """
        SELECT product, ROUND(SUM(amount), 2) AS revenue, COUNT(*) AS order_count
        FROM orders
        GROUP BY product
        ORDER BY revenue DESC
        LIMIT 5
        """
    ).fetchall()

    today = date.today()
    first_day = (today - timedelta(days=6)).isoformat()
    last_day = today.isoformat()
    daily_rows = connection.execute(
        """
        SELECT date(created_at) AS order_day, COUNT(*) AS order_count
        FROM orders
        WHERE date(created_at) >= ? AND date(created_at) <= ?
        GROUP BY date(created_at)
        ORDER BY order_day
        """,
        (first_day, last_day),
    ).fetchall()
    daily_counts = {row["order_day"]: row["order_count"] for row in daily_rows}
    orders_per_day = [
        {"date": (today - timedelta(days=offset)).isoformat(),
         "orders": daily_counts.get((today - timedelta(days=offset)).isoformat(), 0)}
        for offset in range(6, -1, -1)
    ]

    orders = connection.execute(
        "SELECT id, customer, product, amount, created_at FROM orders ORDER BY created_at DESC, id DESC"
    ).fetchall()

    return {
        "generated_date": today.isoformat(),
        "total_orders": int(total_orders),
        "total_revenue": round(float(total_revenue), 2),
        "top_products": [dict(row) for row in top_products],
        "orders_per_day": orders_per_day,
        "orders": [dict(row) for row in orders],
    }


def build_report_html(data: dict[str, Any]) -> str:
    top_rows = "".join(
        f"<tr><td>{html.escape(str(row['product']))}</td>"
        f"<td>{int(row['order_count'])}</td><td>${float(row['revenue']):,.2f}</td></tr>"
        for row in data["top_products"]
    ) or '<tr><td colspan="3">No product data</td></tr>'

    daily_rows = "".join(
        f"<tr><td>{html.escape(row['date'])}</td><td>{row['orders']}</td></tr>"
        for row in data["orders_per_day"]
    )
    order_rows = "".join(
        f"<tr><td>{row['id']}</td><td>{html.escape(str(row['customer']))}</td>"
        f"<td>{html.escape(str(row['product']))}</td><td>${float(row['amount']):,.2f}</td>"
        f"<td>{html.escape(str(row['created_at']))}</td></tr>"
        for row in data["orders"]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Sales Report</title>
<style>
  @page {{ size: A4; margin: 18mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, Helvetica, sans-serif; color: #172033; font-size: 10px; }}
  h1 {{ margin: 0 0 5px; font-size: 25px; }}
  h2 {{ margin: 22px 0 8px; font-size: 15px; }}
  .muted {{ color: #687386; }}
  .summary {{ display: flex; gap: 12px; margin: 20px 0; }}
  .metric {{ flex: 1; border: 1px solid #dce2eb; border-radius: 8px; padding: 13px; }}
  .metric strong {{ display: block; font-size: 20px; margin-top: 5px; }}
  table {{ width: 100%; table-layout: fixed; border-collapse: collapse; margin-top: 7px; }}
  th, td {{ border-bottom: 1px solid #e5e9f0; padding: 7px 6px; text-align: left; overflow-wrap: anywhere; }}
  th {{ background: #eef2f7; color: #273449; }}
  thead {{ display: table-header-group; }}
  tr {{ break-inside: avoid; page-break-inside: avoid; }}
  .section-note {{ color: #687386; margin-top: -3px; }}
</style>
</head>
<body>
  <h1>Sales Performance Report</h1>
  <div class="muted">Generated on {html.escape(data['generated_date'])} · Sample sales dataset</div>
  <div class="summary">
    <div class="metric">Total orders<strong>{data['total_orders']:,}</strong></div>
    <div class="metric">Total revenue<strong>${data['total_revenue']:,.2f}</strong></div>
  </div>
  <h2>Top 5 products by revenue</h2>
  <table><thead><tr><th>Product</th><th>Orders</th><th>Revenue</th></tr></thead><tbody>{top_rows}</tbody></table>
  <h2>Orders per day · Last 7 days</h2>
  <table><thead><tr><th>Date</th><th>Orders</th></tr></thead><tbody>{daily_rows}</tbody></table>
  <h2>All orders</h2>
  <p class="section-note">Complete order-level detail for the seeded dataset.</p>
  <table><thead><tr><th>ID</th><th>Customer</th><th>Product</th><th>Amount</th><th>Order date</th></tr></thead>
  <tbody>{order_rows}</tbody></table>
</body>
</html>"""


def render_pdf(report_html: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(report_html, wait_until="networkidle")
        page.pdf(path=str(destination), format="A4", print_background=True)
        browser.close()


def create_report(force: bool = False) -> tuple[dict[str, Any], bool]:
    """Create today's report once. Returns (report row, was_reused)."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with _report_lock:
        connection = get_connection()
        output_path: Path | None = None
        try:
            # Serializes concurrent report requests at the SQLite database level too.
            connection.execute("BEGIN IMMEDIATE")
            if not force:
                existing = connection.execute(
                    "SELECT id, path, created_at FROM reports WHERE date(created_at, 'localtime') = date('now', 'localtime') ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if existing and Path(existing["path"]).is_file():
                    connection.commit()
                    return dict(existing), True

            created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            cursor = connection.execute(
                "INSERT INTO reports (path, created_at) VALUES (?, ?)", ("pending", created_at)
            )
            report_id = int(cursor.lastrowid)
            output_path = REPORTS_DIR / f"sales-report-{report_id}.pdf"
            connection.execute("UPDATE reports SET path = ? WHERE id = ?", (str(output_path), report_id))

            data = get_report_data(connection)
            render_pdf(build_report_html(data), output_path)
            connection.commit()
            row = connection.execute(
                "SELECT id, path, created_at FROM reports WHERE id = ?", (report_id,)
            ).fetchone()
            return dict(row), False
        except Exception:
            connection.rollback()
            if output_path and output_path.exists():
                output_path.unlink()
            raise
        finally:
            connection.close()
