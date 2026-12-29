# PDF Report Generator

A small FastAPI application that queries a SQLite sales dataset, aggregates the results with SQL, renders a multi-page PDF using Playwright/Chromium, stores the PDF on disk, and serves it through a download endpoint.

FlyRank BE-08 / A8. `POST /reports` runs the pipeline synchronously, inside the request.

"Today" for the once-per-day rule means the server's local date.

![Page 1 of a generated report](docs/report-page-1.png)

## Stack

- Python 3.10+
- FastAPI + Uvicorn
- SQLite (`sqlite3`, Python standard library)
- Playwright + Chromium for HTML-to-PDF rendering
- Pytest + HTTPX for tests

## Project structure

```text
pdf-report-generator/
├── app/
│   ├── db.py                 # SQLite connection and schema
│   ├── main.py               # FastAPI endpoints
│   └── report_service.py     # SQL aggregation, HTML template, PDF, idempotency
├── reports/                  # Generated PDFs (ignored by Git)
├── scripts/
│   └── seed.py               # Reproducible 200-order sample dataset
├── tests/
│   ├── test_api.py
│   └── test_report_service.py
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium
```

On a minimal Ubuntu/WSL installation, if Chromium reports missing system libraries, run:

```bash
playwright install-deps chromium
```

## Run the application

From the project root, seed the database. The script deletes old rows before inserting 200 fresh sample orders, so running it twice still leaves exactly 200 rows.

```bash
python scripts/seed.py
uvicorn app.main:app --reload
```

Open the interactive API docs at `http://127.0.0.1:8000/docs`.

## API usage

### 1. Health check

```bash
curl -i http://127.0.0.1:8000/health
```

Expected: `200 OK` and `{"status":"ok"}`.

### 2. Generate today's report

```bash
curl -i -X POST http://127.0.0.1:8000/reports
```

The first successful request returns `201 Created` with a small JSON response similar to:

```json
{
  "id": 1,
  "file": "/reports/1/file",
  "created_at": "2026-12-29T00:00:00+00:00",
  "reused": false
}
```

The timestamp and ID are generated at runtime. The request takes a few seconds because the endpoint performs the complete report pipeline synchronously.

### 3. Read report metadata

```bash
curl -i http://127.0.0.1:8000/reports/1
```

An unknown report ID returns `404 Not Found`.

### 4. Download the PDF

```bash
curl -o my-report.pdf http://127.0.0.1:8000/reports/1/file
```

Open `my-report.pdf` in a PDF viewer. The PDF includes the two totals, top five products by revenue, order counts for the last seven days, and all order rows. The long table uses print CSS to avoid splitting rows and repeats its table header across pages.

### 5. Verify idempotency

Call the generation endpoint twice on the same day:

```bash
curl -i -X POST http://127.0.0.1:8000/reports
curl -i -X POST http://127.0.0.1:8000/reports
```

The first call creates a report (`201`); the second reuses it (`200`). Both return the same report ID and link. To deliberately generate another report, send `force: true`:

```bash
curl -i -X POST http://127.0.0.1:8000/reports \
  -H 'Content-Type: application/json' \
  -d '{"force": true}'
```

## Aggregation SQL

The report uses these SQL aggregations:

```sql
-- Total number of orders
SELECT COUNT(*) FROM orders;

-- Total revenue
SELECT COALESCE(SUM(amount), 0) FROM orders;

-- Top five products by revenue
SELECT product, ROUND(SUM(amount), 2) AS revenue, COUNT(*) AS order_count
FROM orders
GROUP BY product
ORDER BY revenue DESC
LIMIT 5;

-- Orders per day for the last seven days (the two ? are local dates passed from Python)
SELECT date(created_at) AS order_day, COUNT(*) AS order_count
FROM orders
WHERE date(created_at) >= ? AND date(created_at) <= ?
GROUP BY date(created_at)
ORDER BY order_day;
```

## Tests

```bash
pytest -q
```

The tests cover aggregation results, report HTML sections, HTML escaping, health checks, and 404 responses for unknown reports. The PDF-rendering path should also be verified manually with the end-to-end curl flow above after installing Chromium.

## Design notes (required assignment reflections)

**Stage 4 — when would this move out of the request?** If report generation becomes slow enough to risk request timeouts, or many users request reports concurrently, move the work to a background job. The API could then return `202 Accepted` immediately and expose a status endpoint while a worker generates the PDF.

**Stage 5 — what does the idempotency check protect against?** It protects against duplicate reports and unnecessary work when a user double-clicks or retries the same request. A similar missing check in a payment or email workflow could charge a customer twice or send duplicate messages.

**Store and link:** The PDF bytes are stored on disk. JSON endpoints return only report metadata and a URL; only the file endpoint streams the PDF. Generated PDFs and the SQLite database are excluded from Git.

## AI assistance

AI was used to review, test and fix this project.
