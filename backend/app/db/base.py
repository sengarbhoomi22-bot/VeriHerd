"""SQLAlchemy declarative base for VeriHerd ORM models.

Future domain models in `app/models/` should inherit from `Base`. Importing
all model modules before running Alembic migrations ensures autogenerate
discovers every table definition.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
