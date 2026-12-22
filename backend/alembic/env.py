"""Alembic migration environment for VeriHerd – ReproCare 360.

Reads `DATABASE_URL` dynamically from `app.core.config.get_settings()` so no
database credentials are ever hardcoded in `alembic.ini` or version control.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
import app.models  # noqa: F401 - ensures ORM models register on Base.metadata
from app.db.base import Base

# Alembic Config object providing access to values in alembic.ini.
config = context.config

# Configure Python logging using alembic.ini if present.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Populate sqlalchemy.url dynamically from environment-backed Settings.
settings = get_settings()
if settings.is_database_configured:
    config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))

# Target metadata for autogenerate support.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode to emit PostgreSQL DDL without a live DB."""
    url = config.get_main_option("sqlalchemy.url") or "postgresql+psycopg://"
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against the configured PostgreSQL database."""
    if not settings.is_database_configured:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in backend/.env "
            "or environment variables before running online Alembic migrations."
        )

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
