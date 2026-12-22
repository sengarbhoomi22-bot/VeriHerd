# Database Design

**Status:** Placeholder — no tables, ORM models, or migrations have been created yet.

## Database Stack

- **Engine:** PostgreSQL
- **ORM:** SQLAlchemy 2.x (`DeclarativeBase` defined in `backend/app/db/base.py`)
- **Session management:** Lazy engine creation and `get_db()` dependency in `backend/app/db/session.py`
- **Migrations:** Alembic configured via `backend/alembic.ini` and `backend/alembic/`
- **Connection configuration:** `DATABASE_URL` environment variable in `backend/.env`

## Planned Domain Entity Groups (Phase 1)

Future schema design will organize normalized relational tables around these domains:

1. **Identity & Access** — User profiles (linked to external Supabase auth UIDs), roles, farm memberships.
2. **Farms & Animals** — Farm entities, animal identity/lifetime profile records, status history.
3. **Reproductive Care** — Reproductive events, complications, calving outcomes.
4. **Recovery & Clinical Care** — Recovery cases, veterinary follow-ups, interventions, drug/treatment records (including withdrawal dates).
5. **CalfCare Adoption** — Calf profiles, early-care milestones, adoption events.
6. **Welfare & Traceability** — Welfare rule definitions, evaluation snapshots (with explainable rule outcomes), Digital Welfare Passports, cooperative milk batches, QR references, incentive records.
7. **AI Summaries** — Grounded lifetime health summaries with references to the source record IDs used to generate them.
8. **Governance** — Append-only audit logs capturing actor, action, entity type/ID, timestamp, and change metadata.

## Migration Guidelines

- Every schema change must be captured as an Alembic migration in `backend/alembic/versions/`.
- Never store database passwords inside `backend/alembic.ini` or source code.
- Load `DATABASE_URL` dynamically from `app.core.config.get_settings()` in `alembic/env.py` when migrations are initialized.
