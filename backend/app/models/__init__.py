"""SQLAlchemy ORM models package.

Importing this package registers all active milestone models on
`app.db.base.Base.metadata` for Alembic migrations.

Current milestone models registered:
- 0001_m1_identity_and_tenants: User, Cooperative, Farm, FarmMembership,
  CooperativeMembership, AuditLog.
- 0002_step2_animals: Animal.
- 0003_step2_repro_and_transfers: ComplicationCategory, ReproductiveEvent,
  Complication, AnimalTransfer.
- 0004_step3_media_and_recovery: MediaFile, RecoveryCase, Followup.
- 0005_step3_reminder_jobs: ReminderJob.
- 0006_step3_interventions_and_drugs: InterventionLog, DrugDeclaration.
- 0007_step4_welfare_rules_and_tiers: WelfareRuleVersion, WelfareTier.
- 0008_step4_passports_and_inspector: FieldCheck, WelfarePassport, PassportConsent.
- 0009_step4_coop_incentives_and_batch_qr: CooperativeBonusRun, FarmBonusLine,
  MilkBatch, BatchFarmShare.
- 0010_step5_calfcare_and_ngo: NgoOrganization, NgoMembership, Calf, CalfAdoption.
- 0011_step5_ai_summaries: AiSummary.
- 0012_m10_idempotency_keys: IdempotencyKey.
"""

from app.db.base import Base
from app.models.ai import AiSummary
from app.models.idempotency import IdempotencyKey
from app.models.animals import Animal, AnimalTransfer
from app.models.audit import AuditLog
from app.models.calfcare import Calf, CalfAdoption, NgoMembership, NgoOrganization
from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)
from app.models.interventions import DrugDeclaration, InterventionLog
from app.models.media import MediaFile
from app.models.passports import FieldCheck, PassportConsent, WelfarePassport
from app.models.recovery import Followup, RecoveryCase, ReminderJob
from app.models.reproduction import (
    Complication,
    ComplicationCategory,
    ReproductiveEvent,
)
from app.models.traceability import (
    BatchFarmShare,
    CooperativeBonusRun,
    FarmBonusLine,
    MilkBatch,
)
from app.models.welfare import WelfareRuleVersion, WelfareTier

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
    "MediaFile",
    "RecoveryCase",
    "Followup",
    "ReminderJob",
    "InterventionLog",
    "DrugDeclaration",
    "WelfareRuleVersion",
    "WelfareTier",
    "FieldCheck",
    "WelfarePassport",
    "PassportConsent",
    "CooperativeBonusRun",
    "FarmBonusLine",
    "MilkBatch",
    "BatchFarmShare",
    "NgoOrganization",
    "NgoMembership",
    "Calf",
    "CalfAdoption",
    "AiSummary",
    "IdempotencyKey",
]
