# System Architecture

VeriHerd – ReproCare 360 follows a layered, modular architecture with clear separation of concerns so each Phase 1 domain can evolve independently.

## High-Level Architecture

```text
[ Next.js PWA Frontend (Planned) ]
              │
              │ HTTPS / JSON (/api/v1)
              ▼
[ FastAPI Backend ]
   ├── core/          -> Config (Pydantic Settings), Security, Dependencies
   ├── api/v1/        -> HTTP routing, request/response validation
   ├── schemas/       -> Pydantic DTOs (input/output contracts)
   ├── services/      -> Domain business logic & orchestration
   ├── repositories/  -> SQLAlchemy queries & persistence isolation
   ├── models/        -> SQLAlchemy ORM entities
   ├── db/            -> Declarative Base & PostgreSQL session factory
   ├── utils/         -> Shared helpers (PDF via ReportLab, QR, formatting)
   └── integrations/  -> External adapters (Supabase Auth & Storage)
              │
              ├──► [ PostgreSQL ] (via SQLAlchemy + Alembic)
              └──► [ Supabase ]   (Auth & File Storage — planned)
```

## Layer Responsibilities

| Layer | Directory | Responsibility |
| --- | --- | --- |
| Configuration & Cross-Cutting | `backend/app/core/` | Environment settings, JWT/RBAC security utilities, shared FastAPI dependencies |
| API Transport | `backend/app/api/v1/endpoints/` | Route handlers, status codes, dependency injection, OpenAPI metadata |
| Validation & Serialization | `backend/app/schemas/` | Pydantic models separating API contracts from database entities |
| Business Logic | `backend/app/services/` | Domain rules, recovery workflows, explainable welfare rules, audit triggers |
| Data Access | `backend/app/repositories/` | Focused database queries and persistence operations |
| ORM Models | `backend/app/models/` | SQLAlchemy table definitions inheriting from `app.db.base.Base` |
| Database Infrastructure | `backend/app/db/` | Declarative `Base`, lazy SQLAlchemy `Engine`, and `get_db` session dependency |
| Utilities | `backend/app/utils/` | Reusable stateless helpers (future ReportLab PDF rendering, QR encoding) |
| External Integrations | `backend/app/integrations/` | Thin adapters isolating third-party SDKs (starting with `supabase/`) |

## Design Principles

- **No business logic in routers:** Endpoints delegate to services.
- **No raw SQLAlchemy sessions in business rules:** Services interact with repositories.
- **Centralized configuration:** Environment variables are parsed once in `app/core/config.py`.
- **Safe startup without secrets:** The database engine initializes lazily, and Supabase is optional during initialization and health checks.
- **Strict Phase 2 boundary:** Computer vision and sensor ingestion live in an external service and integrate solely via versioned API contracts.
