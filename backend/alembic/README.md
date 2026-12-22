# Alembic Migrations

This directory will hold database migration scripts generated and managed by [Alembic](https://alembic.sqlalchemy.org/) for **VeriHerd – ReproCare 360**.

## Status

Project initialization only — no database models or migrations exist yet.

## Planned Phase 1 Setup

When ORM models are added under `backend/app/models/`:

1. Initialize Alembic environment files (`env.py`, `script.py.mako`, and `versions/`) without overwriting `backend/alembic.ini`.
2. Configure `env.py` to read `DATABASE_URL` from `app.core.config.get_settings()` and target `app.db.base.Base.metadata`.
3. Import all ORM model modules before autogenerating migrations:
   ```bash
   alembic revision --autogenerate -m "initial schema"
   alembic upgrade head
   ```

Run all Alembic commands from the `backend/` directory.
