"""Repository helpers for NGO organizations, NGO memberships, calves, and adoptions."""

from collections.abc import Collection
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.calfcare import Calf, CalfAdoption, NgoMembership, NgoOrganization
from app.models.identity import Farm


def _ngo_for_update_stmt(ngo_id: uuid.UUID):
    return (
        select(NgoOrganization)
        .where(NgoOrganization.id == ngo_id)
        .with_for_update()
    )


def _calf_for_update_stmt(calf_id: uuid.UUID):
    return select(Calf).where(Calf.id == calf_id).with_for_update()


def _adoption_for_update_stmt(adoption_id: uuid.UUID):
    return (
        select(CalfAdoption)
        .where(CalfAdoption.id == adoption_id)
        .with_for_update()
    )


def get_ngo_by_id(db: Session, ngo_id: uuid.UUID) -> NgoOrganization | None:
    return db.execute(
        select(NgoOrganization).where(NgoOrganization.id == ngo_id)
    ).scalar_one_or_none()


def get_ngo_by_id_for_update(db: Session, ngo_id: uuid.UUID) -> NgoOrganization | None:
    return db.execute(_ngo_for_update_stmt(ngo_id)).scalar_one_or_none()


def get_ngo_by_registration_no(
    db: Session,
    registration_no: str,
) -> NgoOrganization | None:
    return db.execute(
        select(NgoOrganization).where(
            NgoOrganization.registration_no == registration_no
        )
    ).scalar_one_or_none()


def list_ngo_organizations(
    db: Session,
    *,
    verified_only: bool,
    limit: int,
    offset: int,
) -> tuple[list[NgoOrganization], int]:
    stmt = select(NgoOrganization)
    if verified_only:
        stmt = stmt.where(
            NgoOrganization.verification_status == "verified",
            NgoOrganization.is_active.is_(True),
        )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(NgoOrganization.created_at.desc(), NgoOrganization.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_ngo_membership(
    db: Session,
    user_id: uuid.UUID,
    ngo_id: uuid.UUID,
) -> NgoMembership | None:
    return db.execute(
        select(NgoMembership).where(
            NgoMembership.user_id == user_id,
            NgoMembership.ngo_organization_id == ngo_id,
        )
    ).scalar_one_or_none()


def list_active_verified_ngo_ids_for_user(
    db: Session,
    user_id: uuid.UUID,
) -> list[uuid.UUID]:
    stmt = (
        select(NgoMembership.ngo_organization_id)
        .join(
            NgoOrganization,
            NgoOrganization.id == NgoMembership.ngo_organization_id,
        )
        .where(
            NgoMembership.user_id == user_id,
            NgoMembership.status == "active",
            NgoOrganization.is_active.is_(True),
            NgoOrganization.verification_status == "verified",
        )
    )
    return list(db.execute(stmt).scalars())


def list_ngo_memberships(
    db: Session,
    ngo_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[NgoMembership], int]:
    stmt = select(NgoMembership).where(NgoMembership.ngo_organization_id == ngo_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(NgoMembership.created_at.asc(), NgoMembership.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_calf_by_id(db: Session, calf_id: uuid.UUID) -> Calf | None:
    return db.execute(select(Calf).where(Calf.id == calf_id)).scalar_one_or_none()


def get_calf_by_id_for_update(db: Session, calf_id: uuid.UUID) -> Calf | None:
    return db.execute(_calf_for_update_stmt(calf_id)).scalar_one_or_none()


def list_farm_calves(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Calf], int]:
    stmt = select(Calf).where(Calf.farm_id == farm_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(Calf.born_at.desc(), Calf.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_adoption_by_id(db: Session, adoption_id: uuid.UUID) -> CalfAdoption | None:
    return db.execute(
        select(CalfAdoption).where(CalfAdoption.id == adoption_id)
    ).scalar_one_or_none()


def get_adoption_by_id_for_update(
    db: Session,
    adoption_id: uuid.UUID,
) -> CalfAdoption | None:
    return db.execute(_adoption_for_update_stmt(adoption_id)).scalar_one_or_none()


def get_active_adoption_for_calf(
    db: Session,
    calf_id: uuid.UUID,
) -> CalfAdoption | None:
    return db.execute(
        select(CalfAdoption).where(
            CalfAdoption.calf_id == calf_id,
            CalfAdoption.listing_status.in_(
                ("listed", "claimed", "handover_completed", "survival_confirmed")
            ),
        )
    ).scalar_one_or_none()


def list_visible_adoptions(
    db: Session,
    *,
    actor_farm_ids: Collection[uuid.UUID],
    actor_verified_ngo_ids: Collection[uuid.UUID],
    limit: int,
    offset: int,
) -> tuple[list[CalfAdoption], int]:
    conditions = []
    if actor_farm_ids:
        conditions.append(CalfAdoption.farm_id.in_(tuple(actor_farm_ids)))
    if actor_verified_ngo_ids:
        conditions.append(CalfAdoption.listing_status == "listed")
        conditions.append(
            CalfAdoption.claiming_ngo_id.in_(tuple(actor_verified_ngo_ids))
        )
    if not conditions:
        return [], 0
    stmt = (
        select(CalfAdoption)
        .join(Farm, Farm.id == CalfAdoption.farm_id)
        .where(Farm.is_active.is_(True), or_(*conditions))
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(CalfAdoption.listed_at.desc(), CalfAdoption.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total
