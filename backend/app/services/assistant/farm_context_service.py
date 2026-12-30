"""Strictly authorized, bounded, read-only farm context retrieval (Step 3).

Security invariants:
- Every retrieval validates active farm membership via `require_active_farm_member()`
  (zero `platform_admin` bypass; respects `DEMO_FARM_ID` pinning).
- Cross-farm, missing, or unauthorized farm IDs raise `NotFoundError` (`404`).
- Respects Option A post-transfer privacy by scoping every animal, event, case,
  and intervention query strictly to `farm.id`.
- Never includes user emails, phone numbers, credentials, or full raw DB rows.
- Read-only: zero mutations are ever performed here.
"""

from dataclasses import dataclass, field
import uuid

from sqlalchemy.orm import Session

from app.models.identity import User
from app.repositories import animals as animals_repo
from app.repositories import calfcare as calfcare_repo
from app.repositories import interventions as interventions_repo
from app.repositories import recovery as recovery_repo
from app.repositories import reproduction as repro_repo
from app.repositories import welfare as welfare_repo
from app.services.animals import require_active_farm_member
from app.services.assistant.knowledge_service import AssistantIntent

_MAX_ANIMALS = 10
_MAX_CASES = 10
_MAX_REMINDERS = 5
_MAX_EVENTS_PER_ANIMAL = 5
_MAX_INTERVENTIONS_PER_ANIMAL = 5
_MAX_CALVES = 10
_MAX_TIERS = 3


@dataclass
class FarmContextResult:
    """Bounded, verified farm facts with exact source/event IDs."""

    farm_id: uuid.UUID
    farm_name: str
    role: str
    intent: AssistantIntent
    facts: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    truncated: bool = False


def _add_citation(citations: list[str], seen: set[str], raw_id: uuid.UUID | str) -> str:
    cid = str(raw_id)
    if cid not in seen:
        seen.add(cid)
        citations.append(cid)
    return cid


def retrieve_authorized_farm_context(
    db: Session,
    *,
    actor: User,
    farm_id: uuid.UUID,
    intent: AssistantIntent,
) -> FarmContextResult:
    """Authorize `actor` on `farm_id` and fetch minimal relevant farm facts."""
    # Enforces active farm, active membership, demo-mode DEMO_FARM_ID pinning,
    # and zero platform_admin bypass (raises 404 on unauthorized/cross-farm).
    farm, membership = require_active_farm_member(db, actor, farm_id)

    result = FarmContextResult(
        farm_id=farm.id,
        farm_name=farm.name,
        role=membership.membership_role,
        intent=intent,
    )
    seen_citations: set[str] = set()
    fid = _add_citation(result.citations, seen_citations, farm.id)
    result.facts.append(
        f"Farm [{fid}]: name='{farm.name}', region='{farm.region or 'not recorded'}', "
        f"housing_type='{farm.housing_type}', is_active={farm.is_active}, caller_role='{membership.membership_role}'."
    )

    # Always include concise verified counts for farm-scoped questions.
    animals, animal_total = animals_repo.list_farm_animals(
        db, farm.id, limit=_MAX_ANIMALS, offset=0
    )
    result.facts.append(f"Verified animal count on farm [{fid}]: {animal_total}.")
    if animal_total > len(animals):
        result.truncated = True

    if intent in {
        "FARM_OVERVIEW",
        "ANIMAL_INFORMATION",
        "REPRODUCTION",
        "INTERVENTIONS",
    }:
        if not animals:
            result.facts.append("No animals are currently registered on this farm.")
        for a in animals:
            aid = _add_citation(result.citations, seen_citations, a.id)
            dob_text = a.dob.isoformat() if a.dob else "not recorded"
            result.facts.append(
                f"Animal [{aid}]: name='{a.display_name or 'unnamed'}', tag='{a.pashu_aadhaar_tag or 'none'}', "
                f"species='{a.species}', breed='{a.breed or 'not recorded'}', sex='{a.sex}', "
                f"dob='{dob_text}' (estimated={a.dob_is_estimated}), status='{a.status}', "
                f"death_verification_status='{a.death_verification_status}'."
            )

    if intent == "REPRODUCTION":
        for a in animals[:3]:
            events, ev_total = repro_repo.list_reproductive_events_for_animal_and_farm(
                db, a.id, farm.id, limit=_MAX_EVENTS_PER_ANIMAL, offset=0
            )
            if ev_total > len(events):
                result.truncated = True
            for e in events:
                eid = _add_citation(result.citations, seen_citations, e.id)
                result.facts.append(
                    f"Historical reproductive event [{eid}] for animal [{a.id}]: "
                    f"type='{e.event_type}', occurred_at='{e.occurred_at.date().isoformat()}', "
                    f"verification='{e.vet_verification_status}'."
                )

    if intent == "INTERVENTIONS":
        for a in animals[:3]:
            logs, log_total = interventions_repo.list_interventions_for_animal_and_farm(
                db, a.id, farm.id, limit=_MAX_INTERVENTIONS_PER_ANIMAL, offset=0
            )
            if log_total > len(logs):
                result.truncated = True
            for itv in logs:
                iid = _add_citation(result.citations, seen_citations, itv.id)
                result.facts.append(
                    f"Historical intervention [{iid}] for animal [{a.id}] (NOT proof of active current treatment): "
                    f"type='{itv.intervention_type}', occurred_at='{itv.occurred_at.date().isoformat()}', "
                    f"vet_verification_status='{itv.vet_verification_status}'."
                )

    if intent in {"FARM_OVERVIEW", "RECOVERY"}:
        cases, case_total = recovery_repo.list_farm_recovery_cases(
            db, farm.id, limit=_MAX_CASES, offset=0
        )
        reminders, rem_total = recovery_repo.list_farm_reminders(
            db, farm.id, limit=_MAX_REMINDERS, offset=0
        )
        result.facts.append(
            f"Verified recovery case count: {case_total}; reminder count: {rem_total}."
        )
        if case_total > len(cases) or rem_total > len(reminders):
            result.truncated = True
        for rc in cases:
            rcid = _add_citation(result.citations, seen_citations, rc.id)
            due_text = rc.due_date.isoformat() if rc.due_date else "no due date"
            result.facts.append(
                f"Recovery case [{rcid}] (animal [{rc.animal_id}], linked_event [{rc.linked_event_id}]): "
                f"status='{rc.status}', due_date='{due_text}'."
            )
        for rem in reminders:
            rid = _add_citation(result.citations, seen_citations, rem.id)
            result.facts.append(
                f"Reminder [{rid}] (case [{rem.recovery_case_id}]): "
                f"type='{rem.reminder_type}', status='{rem.status}', scheduled_for='{rem.scheduled_for.isoformat()}'."
            )

    if intent in {"FARM_OVERVIEW", "WELFARE"}:
        tiers, tier_total = welfare_repo.list_farm_welfare_tiers(
            db, farm.id, limit=_MAX_TIERS, offset=0
        )
        if tier_total > len(tiers):
            result.truncated = True
        if not tiers:
            result.facts.append("No welfare tier snapshots have been calculated yet for this farm.")
        for t in tiers:
            tid = _add_citation(result.citations, seen_citations, t.id)
            result.facts.append(
                f"Welfare tier [{tid}]: tier='{t.tier}', period='{t.period_start.isoformat()} to {t.period_end.isoformat()}', "
                f"confidence='{t.confidence_score}', critical_floor_breached={t.critical_floor_breached}."
            )

    if intent == "CALFCARE":
        calves, calf_total = calfcare_repo.list_farm_calves(
            db, farm.id, limit=_MAX_CALVES, offset=0
        )
        result.facts.append(f"Verified calf count on farm [{fid}]: {calf_total}.")
        if calf_total > len(calves):
            result.truncated = True
        for c in calves:
            cid = _add_citation(result.citations, seen_citations, c.id)
            result.facts.append(
                f"Calf [{cid}]: sex='{c.sex}', born_at='{c.born_at.date().isoformat()}', status='{c.status}'."
            )

    if intent in {"PASSPORT", "TRACEABILITY"}:
        result.facts.append(
            f"Note: Use the dedicated Vatasara {intent.lower()} pages for full consent-scoped passport snapshots or cooperative milk batch QR details."
        )

    return result
