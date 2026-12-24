"""Alembic migration environment for VeriHerd – ReproCare 360.

Reads `DATABASE_URL` dynamically from `app.core.config.get_settings()` so no
database credentials are ever hardcoded in `alembic.ini` or version control.
"""

from logging.config import fileConfig

from alembic import context
from alembic.ddl.postgresql import PostgresqlImpl
from sqlalchemy import (
    Column,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    engine_from_config,
    inspect as sa_inspect,
    pool,
    text,
)

from app.core.config import get_settings
import app.models  # noqa: F401 - ensures ORM models register on Base.metadata
from app.db.base import Base

# Revision IDs 0006-0009 exceed Alembic's default VARCHAR(32) version_num
# column, so the version table must hold at least 64 characters.
_VERSION_NUM_LENGTH = 64
_VERSION_TABLE = "alembic_version"


class _PostgresqlImplWideVersionTable(PostgresqlImpl):
    """PostgreSQL impl whose Alembic version table uses VARCHAR(64).

    Uses the documented ``version_table_impl`` hook (Alembic >= 1.14) so both
    online migrations and offline ``--sql`` generation emit the wider column.
    Registering ``__dialect__ = "postgresql"`` swaps this impl in for the
    stock ``PostgresqlImpl`` inside this process only; every other behaviour
    is inherited unchanged.
    """

    __dialect__ = "postgresql"

    def version_table_impl(
        self,
        *,
        version_table: str,
        version_table_schema: str | None,
        version_table_pk: bool,
        **kw,
    ) -> Table:
        vt = Table(
            version_table,
            MetaData(),
            Column(
                "version_num",
                String(_VERSION_NUM_LENGTH),
                nullable=False,
            ),
            schema=version_table_schema,
        )
        if version_table_pk:
            vt.append_constraint(
                PrimaryKeyConstraint(
                    "version_num", name=f"{version_table}_pkc"
                )
            )
        return vt


def _ensure_version_num_width(connection) -> None:
    """Idempotently widen ``alembic_version.version_num`` on existing DBs.

    The impl hook above only controls version-table *creation*; databases
    that already have a VARCHAR(32) table need an explicit ALTER. Only ever
    widens — a column already >= 64 chars (or unbounded TEXT) is untouched.
    """
    if connection.dialect.name != "postgresql":
        return
    inspector = sa_inspect(connection)
    if _VERSION_TABLE not in inspector.get_table_names():
        return
    for col in inspector.get_columns(_VERSION_TABLE):
        if col["name"] != "version_num":
            continue
        length = getattr(col["type"], "length", None)
        if length is not None and length < _VERSION_NUM_LENGTH:
            connection.execute(
                text(
                    f"ALTER TABLE {_VERSION_TABLE} "
                    f"ALTER COLUMN version_num TYPE VARCHAR({_VERSION_NUM_LENGTH})"
                )
            )
        return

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

    # Widen any pre-existing narrow version table on a dedicated connection.
    # Inspecting the migration connection itself would leave an implicit
    # transaction open and break Alembic's commit flow, so this must run
    # before `connectable.connect()` is used for migrations.
    with connectable.connect() as widen_connection:
        _ensure_version_num_width(widen_connection)
        widen_connection.commit()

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
