# Project Overview

**VeriHerd – ReproCare 360** is a structured dairy reproductive health, recovery tracking, and verifiable animal welfare platform designed to connect farmers, veterinarians, and dairy cooperatives around transparent, auditable lifetime records.

## Current Phase: Project Initialization

This repository currently provides only the clean architectural foundation:
- Modular FastAPI backend layout
- Pydantic Settings environment configuration
- Lazy SQLAlchemy PostgreSQL engine/session setup
- Alembic configuration placeholder
- Supabase configuration placeholders (no real credentials)
- Working `GET /api/v1/health` endpoint and Swagger/OpenAPI docs
- Foundational Pytest tests

## Planned Phase 1 Domains

The backend is structured to host the following independent business domains in Phase 1:

1. **Authentication and role management** — User identity via Supabase Auth with role-based access control.
2. **Farm management** — Farm registration, membership, and organizational boundaries.
3. **Animal registration and lifetime profiles** — Unique ear-tag/identity tracking and lifetime health records.
4. **Reproductive events and complications** — Calving, heat, AI/breeding, pregnancy checks, and reproductive complications.
5. **Recovery cases and veterinary follow-ups** — Structured post-event recovery workflows and follow-up schedules.
6. **Intervention and drug records** — Treatments, medication dosages, routes, and withdrawal period tracking.
7. **CalfCare adoption** — Calf birth records, colostrum/care milestones, and adoption tracking.
8. **Explainable welfare rule engine** — Deterministic, human-readable rules producing auditable welfare evaluations.
9. **Digital Welfare Passport** — Exportable (future ReportLab PDF) animal welfare record summarizing verified history.
10. **Cooperative incentives and milk batch QR** — Traceability linking cooperative milk batches and incentive eligibility to verified welfare data.
11. **Grounded AI lifetime health summaries** — Source-grounded narrative summaries derived strictly from recorded lifetime events.
12. **Audit logs** — Immutable trail of critical record mutations, rule evaluations, and access actions.

## Out of Scope for Phase 1

The following Phase 2 capabilities are **not** built inside this repository:
- CCTV / camera ingestion
- Computer vision models (e.g., YOLO, ByteTrack)
- MQTT brokers or IoT sensor pipelines
- Machine learning training pipelines

See [phase2_integration_contract.md](phase2_integration_contract.md) for how an external Smart Shed service will integrate later.
