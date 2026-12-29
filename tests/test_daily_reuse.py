from datetime import datetime, timezone

from app import db, report_service


def test_report_from_today_local_time_is_reused(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(report_service, "REPORTS_DIR", tmp_path)
    db.init_db()
    pdf = tmp_path / "old.pdf"
    pdf.write_bytes(b"%PDF")
    # Local midnight today, stored in UTC: a different UTC date in India.
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with db.get_connection() as connection:
        connection.execute(
            "INSERT INTO reports (path, created_at) VALUES (?, ?)",
            (str(pdf), midnight.astimezone(timezone.utc).isoformat()),
        )

    _, reused = report_service.create_report()

    assert reused
