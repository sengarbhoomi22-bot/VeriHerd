# VeriHerd – ReproCare 360

VeriHerd – ReproCare 360 is a modular backend and Progressive Web App (PWA) platform designed to support dairy reproductive care, recovery tracking, explainable animal welfare scoring, and verifiable welfare traceability.

> **Current status:** Project initialization complete. Only the clean folder structure, configuration layer, Swagger docs, `GET /api/v1/health`, and foundational tests are implemented. No domain business logic, database tables, or Phase 2 computer-vision/sensor components exist yet.

## Repository Structure

```text
VeriHerd/
├── backend/                  # FastAPI backend application & tests
│   ├── app/
│   │   ├── main.py           # FastAPI app entrypoint & health endpoint
│   │   ├── core/             # Config, security placeholder, dependencies
│   │   ├── api/v1/endpoints/ # Future versioned domain routers
│   │   ├── db/               # SQLAlchemy Base & lazy PostgreSQL session
│   │   ├── models/           # Future SQLAlchemy ORM models
│   │   ├── schemas/          # Future Pydantic request/response schemas
│   │   ├── services/         # Future domain business logic
│   │   ├── repositories/     # Future data access layer
│   │   ├── utils/            # Future shared helpers (PDF, QR, dates)
│   │   └── integrations/
│   │       └── supabase/     # Future Supabase Auth & Storage integration
│   ├── alembic/              # Future database migrations
│   ├── tests/                # Pytest suite (currently health & docs tests)
│   ├── requirements.txt      # Backend Python dependencies
│   ├── .env.example          # Environment variable placeholders
│   └── alembic.ini           # Alembic configuration
├── frontend/                 # Reserved for Next.js + React + TypeScript PWA
├── docs/                     # Architecture, DB, API, and Phase 2 docs
├── scripts/                  # Reserved for future utility scripts
├── .gitignore
├── LICENSE
└── README.md
```

## Technology Stack

**Backend**
- Python (3.11+, tested on 3.12)
- FastAPI & Uvicorn
- Pydantic v2 & Pydantic Settings
- SQLAlchemy 2.x & PostgreSQL
- Supabase (authentication & file storage — planned integration)
- Alembic (database migrations)
- ReportLab (future PDF generation)
- Pytest & HTTPX

**Frontend Foundation (planned)**
- Next.js, React, TypeScript, Tailwind CSS
- PWA-ready architecture

## Quick Start (Backend)

1. Navigate to `backend/`:
   ```bash
   cd backend
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. *(Optional)* Copy the environment template:
   ```bash
   # Windows PowerShell:
   Copy-Item .env.example .env
   # macOS / Linux:
   cp .env.example .env
   ```
   The API starts cleanly even without `DATABASE_URL` or Supabase credentials.

5. Start the development server:
   ```bash
   uvicorn app.main:app --reload
   ```

6. Verify the running service:
   - Health endpoint: `http://127.0.0.1:8000/api/v1/health`
   - Swagger UI: `http://127.0.0.1:8000/docs`
   - ReDoc: `http://127.0.0.1:8000/redoc`

7. Run tests:
   ```bash
   pytest
   ```

## Documentation

- [Project Overview](docs/project_overview.md)
- [System Architecture](docs/system_architecture.md)
- [Database Design](docs/database_design.md)
- [API Documentation](docs/api_documentation.md)
- [Phase 2 Integration Contract](docs/phase2_integration_contract.md)

## Security Note

Never commit `.env` files, API keys, service-role keys, JWT secrets, or database passwords to version control. Use `backend/.env.example` as a reference for required variables.

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE).
