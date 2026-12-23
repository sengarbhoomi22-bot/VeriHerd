"""SQLAlchemy ORM models package.

Importing this package registers all active milestone models on
`app.db.base.Base.metadata` for Alembic migrations.

Current milestone models registered:
- 0001_m1_identity_and_tenants: User, Cooperative, Farm, FarmMembership,
  CooperativeMembership, AuditLog.
- 0002_step2_animals: Animal.
- 0003_step2_repro_and_transfers: ComplicationCategory, ReproductiveEvent,
  Complication, AnimalTransfer.
"""

from app.db.base import Base
from app.models.animals import Animal, AnimalTransfer
from app.models.audit import AuditLog
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.models.reproduction import (
    Complication,
    ComplicationCategory,
    ReproductiveEvent,
)

__all__ = [
    "Base",
    "User",
    "Cooperative",
    "Farm",
    "FarmMembership",
    "CooperativeMembership",
    "AuditLog",
    "Animal",
    "AnimalTransfer",
    "ComplicationCategory",
    "ReproductiveEvent",
    "Complication",
]
