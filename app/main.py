from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Annotated

from app.db import get_connection, init_db
from app.report_service import create_report

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="PDF Report Generator API",
    description="Generate, store, and download a sales report PDF from SQLite data.",
    version="1.0.0",
    lifespan=lifespan,
)


# SQLite integers are 64-bit; anything larger must be rejected before the query.
ReportId = Annotated[int, PathParam(le=2**63 - 1)]


class ReportRequest(BaseModel):
    force: bool = False


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/reports")
def generate_report(response: Response, request: ReportRequest | None = None):
    force = request.force if request else False
    try:
        report, reused = create_report(force=force)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {exc}") from exc

    response.status_code = 200 if reused else 201
    return {
        "id": report["id"],
        "file": f"/reports/{report['id']}/file",
        "created_at": report["created_at"],
        "reused": reused,
    }


@app.get("/reports/{report_id}")
def get_report(report_id: ReportId) -> dict:
    with get_connection() as connection:
        report = connection.execute(
            "SELECT id, path, created_at FROM reports WHERE id = ?", (report_id,)
        ).fetchone()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return {
        "id": report["id"],
        "file": f"/reports/{report['id']}/file",
        "created_at": report["created_at"],
    }


@app.get("/reports/{report_id}/file")
def download_report(report_id: ReportId) -> FileResponse:
    with get_connection() as connection:
        report = connection.execute(
            "SELECT path FROM reports WHERE id = ?", (report_id,)
        ).fetchone()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    file_path = Path(report["path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Report file not found")
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=f"sales-report-{report_id}.pdf",
    )
