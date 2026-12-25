"""Repository helpers for identity, farm, cooperative, and membership queries."""

from collections.abc import Sequence
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.identity import (
    Cooperative,
    CooperativeMembership,
    Farm,
    FarmMembership,
    User,
)


def get_user_by_auth_subject(db: Session, auth_subject: str) -> User | None:
    """Return a user matching `auth_subject` (active or inactive), or None."""
    return db.execute(
        select(User).where(User.auth_subject == auth_subject)
    ).scalar_one_or_none()


def get_user_by_email_ci(db: Session, email: str) -> User | None:
    """Return a user matching `email` case-insensitively (active or inactive), or None."""
    normalized = email.strip().lower()
    if not normalized:
        return None
    return db.execute(
        select(User).where(func.lower(User.email) == normalized)
    ).scalar_one_or_none()


def get_active_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    """Return an active user by primary key, or None."""
    return db.execute(
        select(User).where(User.id == user_id, User.is_active.is_(True))
    ).scalar_one_or_none()


def list_active_farm_memberships_for_user(
    db: Session,
    user_id: uuid.UUID,
) -> list[tuple[FarmMembership, Farm]]:
    """Return active farm memberships joined with active farms for a user."""
    stmt = (
        select(FarmMembership, Farm)
        .join(Farm, Farm.id == FarmMembership.farm_id)
        .where(
            FarmMembership.user_id == user_id,
            FarmMembership.status == "active",
            Farm.is_active.is_(True),
        )
        .order_by(Farm.name.asc(), Farm.id.asc())
    )
    return list(db.execute(stmt).all())


def list_active_coop_memberships_for_user(
    db: Session,
    user_id: uuid.UUID,
) -> list[tuple[CooperativeMembership, Cooperative]]:
    """Return active cooperative memberships joined with active cooperatives."""
    stmt = (
        select(CooperativeMembership, Cooperative)
        .join(Cooperative, Cooperative.id == CooperativeMembership.cooperative_id)
        .where(
            CooperativeMembership.user_id == user_id,
            CooperativeMembership.status == "active",
            Cooperative.is_active.is_(True),
        )
        .order_by(Cooperative.name.asc(), Cooperative.id.asc())
    )
    return list(db.execute(stmt).all())


def get_active_farm_by_id(db: Session, farm_id: uuid.UUID) -> Farm | None:
    """Return an active farm by ID, or None."""
    return db.execute(
        select(Farm).where(Farm.id == farm_id, Farm.is_active.is_(True))
    ).scalar_one_or_none()


def _active_farm_for_update_stmt(farm_id: uuid.UUID):
    """Build `SELECT ... FOR UPDATE` statement locking an active farm row."""
    return (
        select(Farm)
        .where(Farm.id == farm_id, Farm.is_active.is_(True))
        .with_for_update()
    )


def get_active_farm_by_id_for_update(db: Session, farm_id: uuid.UUID) -> Farm | None:
    """Lock and return an active farm row (`SELECT ... FOR UPDATE`), or None.

    Used to serialize concurrent membership/last-owner and cooperative-link
    updates against the same parent farm row within a transaction.
    """
    return db.execute(_active_farm_for_update_stmt(farm_id)).scalar_one_or_none()


def get_farm_membership(
    db: Session,
    user_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> FarmMembership | None:
    """Return a farm membership for `(user_id, farm_id)` regardless of status."""
    return db.execute(
        select(FarmMembership).where(
            FarmMembership.user_id == user_id,
            FarmMembership.farm_id == farm_id,
        )
    ).scalar_one_or_none()


def get_farm_membership_by_id(
    db: Session,
    farm_id: uuid.UUID,
    membership_id: uuid.UUID,
) -> FarmMembership | None:
    """Return a farm membership scoped to `farm_id`, or None."""
    return db.execute(
        select(FarmMembership).where(
            FarmMembership.id == membership_id,
            FarmMembership.farm_id == farm_id,
        )
    ).scalar_one_or_none()


def list_accessible_farms(
    db: Session,
    user_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Farm], int]:
    """Return paginated active farms where `user_id` holds an active membership."""
    base_filter = (
        select(Farm)
        .join(FarmMembership, FarmMembership.farm_id == Farm.id)
        .where(
            FarmMembership.user_id == user_id,
            FarmMembership.status == "active",
            Farm.is_active.is_(True),
        )
    )
    total = int(db.execute(select(func.count()).select_from(base_filter.subquery())).scalar_one())
    items = list(
        db.execute(
            base_filter.order_by(Farm.created_at.desc(), Farm.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def list_farm_memberships(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    roles_filter: Sequence[str] | None = None,
) -> tuple[list[FarmMembership], int]:
    """Return paginated memberships for `farm_id`, optionally filtered by role."""
    stmt = select(FarmMembership).where(FarmMembership.farm_id == farm_id)
    if roles_filter is not None:
        stmt = stmt.where(FarmMembership.membership_role.in_(tuple(roles_filter)))
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(FarmMembership.created_at.asc(), FarmMembership.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def count_active_farm_owners(db: Session, farm_id: uuid.UUID) -> int:
    """Count active `owner` memberships on a farm for last-owner protection.

    Callers mutating ownership MUST hold a `SELECT ... FOR UPDATE` lock on the
    parent `Farm` row first via `get_active_farm_by_id_for_update()`.
    """
    stmt = (
        select(func.count())
        .select_from(FarmMembership)
        .where(
            FarmMembership.farm_id == farm_id,
            FarmMembership.membership_role == "owner",
            FarmMembership.status == "active",
        )
    )
    return int(db.execute(stmt).scalar_one())


def get_active_cooperative_by_id(
    db: Session,
    cooperative_id: uuid.UUID,
) -> Cooperative | None:
    """Return an active cooperative by ID, or None."""
    return db.execute(
        select(Cooperative).where(
            Cooperative.id == cooperative_id,
            Cooperative.is_active.is_(True),
        )
    ).scalar_one_or_none()


def _active_cooperative_for_update_stmt(cooperative_id: uuid.UUID):
    """Build `SELECT ... FOR UPDATE` statement locking an active cooperative row."""
    return (
        select(Cooperative)
        .where(
            Cooperative.id == cooperative_id,
            Cooperative.is_active.is_(True),
        )
        .with_for_update()
    )


def get_active_cooperative_by_id_for_update(
    db: Session,
    cooperative_id: uuid.UUID,
) -> Cooperative | None:
    """Lock and return an active cooperative row (`SELECT ... FOR UPDATE`), or None.

    Used to serialize concurrent last-`coop_admin` changes and farm cooperative
    reassignments within a transaction.
    """
    return db.execute(
        _active_cooperative_for_update_stmt(cooperative_id)
    ).scalar_one_or_none()


def get_cooperative_by_code(db: Session, code: str) -> Cooperative | None:
    """Return a cooperative by its unique code, or None."""
    return db.execute(
        select(Cooperative).where(Cooperative.code == code)
    ).scalar_one_or_none()


def get_cooperative_membership(
    db: Session,
    user_id: uuid.UUID,
    cooperative_id: uuid.UUID,
) -> CooperativeMembership | None:
    """Return a cooperative membership for `(user_id, cooperative_id)`."""
    return db.execute(
        select(CooperativeMembership).where(
            CooperativeMembership.user_id == user_id,
            CooperativeMembership.cooperative_id == cooperative_id,
        )
    ).scalar_one_or_none()


def get_cooperative_membership_by_id(
    db: Session,
    cooperative_id: uuid.UUID,
    membership_id: uuid.UUID,
) -> CooperativeMembership | None:
    """Return a cooperative membership scoped to `cooperative_id`, or None."""
    return db.execute(
        select(CooperativeMembership).where(
            CooperativeMembership.id == membership_id,
            CooperativeMembership.cooperative_id == cooperative_id,
        )
    ).scalar_one_or_none()


def list_accessible_cooperatives(
    db: Session,
    user_id: uuid.UUID,
    *,
    is_platform_admin: bool,
    limit: int,
    offset: int,
) -> tuple[list[Cooperative], int]:
    """Return paginated active cooperatives accessible to the caller."""
    if is_platform_admin:
        base_stmt = select(Cooperative).where(Cooperative.is_active.is_(True))
    else:
        base_stmt = (
            select(Cooperative)
            .join(
                CooperativeMembership,
                CooperativeMembership.cooperative_id == Cooperative.id,
            )
            .where(
                CooperativeMembership.user_id == user_id,
                CooperativeMembership.status == "active",
                Cooperative.is_active.is_(True),
            )
        )
    total = int(db.execute(select(func.count()).select_from(base_stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            base_stmt.order_by(Cooperative.created_at.desc(), Cooperative.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def list_cooperative_memberships(
    db: Session,
    cooperative_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[CooperativeMembership], int]:
    """Return paginated memberships for `cooperative_id`."""
    stmt = select(CooperativeMembership).where(
        CooperativeMembership.cooperative_id == cooperative_id
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(
                CooperativeMembership.created_at.asc(),
                CooperativeMembership.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def count_active_cooperative_admins(db: Session, cooperative_id: uuid.UUID) -> int:
    """Count active `coop_admin` memberships for last-admin protection.

    Callers mutating admin status/role MUST hold a `SELECT ... FOR UPDATE` lock
    on the parent `Cooperative` row first via
    `get_active_cooperative_by_id_for_update()`.
    """
    stmt = (
        select(func.count())
        .select_from(CooperativeMembership)
        .where(
            CooperativeMembership.cooperative_id == cooperative_id,
            CooperativeMembership.membership_role == "coop_admin",
            CooperativeMembership.status == "active",
        )
    )
    return int(db.execute(stmt).scalar_one())
