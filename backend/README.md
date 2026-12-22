# VeriHerd Backend

FastAPI backend foundation for **VeriHerd – ReproCare 360**.

## Stack

- **Python 3.11+** (tested with Python 3.12)
- **FastAPI** + **Uvicorn**
- **Pydantic v2** + **Pydantic Settings**
- **SQLAlchemy 2.x** + **PostgreSQL** (`psycopg[binary]`)
- **Alembic** (database migrations)
- **Supabase** (planned authentication and file storage)
- **ReportLab** (planned PDF Digital Welfare Passport generation)
- **Pytest** + **HTTPX** (testing)

## Local Setup

From the `backend/` directory:

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Optionally copy the environment template:

```bash
cp .env.example .env
```

> The application starts and passes health-check tests even without `DATABASE_URL` or Supabase credentials configured.

## Running the API

```bash
uvicorn app.main:app --reload
```

- Health check: `http://127.0.0.1:8000/api/v1/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI schema: `http://127.0.0.1:8000/api/v1/openapi.json`

## Running Tests

```bash
pytest
```
