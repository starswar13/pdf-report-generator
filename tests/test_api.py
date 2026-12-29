from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_unknown_report_returns_404() -> None:
    with TestClient(app) as client:
        response = client.get("/reports/999999")
        assert response.status_code == 404


def test_unknown_report_file_returns_404() -> None:
    with TestClient(app) as client:
        response = client.get("/reports/999999/file")
        assert response.status_code == 404


def test_oversized_report_id_is_rejected() -> None:
    with TestClient(app) as client:
        for url in ("/reports/99999999999999999999", "/reports/99999999999999999999/file"):
            assert client.get(url).status_code == 422
