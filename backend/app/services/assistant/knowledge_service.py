"""Verified, curated Vatasara platform knowledge and deterministic intent classification.

Only describes modules, roles, workflows, and Phase 1/Phase 2 boundaries verified
in the actual VeriHerd/Vatasara repository.
"""

from typing import Literal

AssistantIntent = Literal[
    "GENERAL_PLATFORM",
    "FARM_OVERVIEW",
    "ANIMAL_INFORMATION",
    "REPRODUCTION",
    "RECOVERY",
    "INTERVENTIONS",
    "WELFARE",
    "CALFCARE",
    "PASSPORT",
    "TRACEABILITY",
]

PLATFORM_KNOWLEDGE_SUMMARY = """
Vatasara Platform Modules (verified capabilities):
- Today / Dashboard (/dashboard): Shows urgent tasks, overdue recovery cases, pending reminders, herd status grid (Act now, Task due, Fine, Inactive farm), active farm summary, and quick workflow links.
- Animals (/animals, /animals/[id]): Register cattle/buffalo under an active farm, view profile, Pashu Aadhaar tag, DOB, status (active/deceased), edit profile, report death (pending veterinarian verification), initiate/accept/reject/cancel farm transfers (Option A privacy: destination farm sees only current profile and its own farm's reproductive records).
- Breeding & Reproductive Care (/reproductive-care): Record reproductive events (service_ai, pregnancy_check, calving, complication), view chronological history, manage complications (vet-approved categories).
- Recovery & Interventions (/recovery, /alerts): Track recovery cases linked to reproductive events, follow-ups (planned, completed, overdue, not_verified, cancelled), reminder jobs (sync overdue & acknowledge), intervention logs, drug declarations (farmer-declared vs vet-verified), and private evidence media metadata.
- Welfare (/welfare): View approved versioned welfare rules, calculate farm welfare tier snapshots (Gold/Silver/Bronze/Needs Support using Reproductive Health and Calf Care while Feeding and Housing remain deferred until valid Phase 2 data), and inspector field checks (requires inspector role).
- Calf Care (/calfcare): Track farm calves, register NGOs (start pending; platform_admin verifies), list male calves for adoption, and NGO claiming/handover workflows.
- Smart Shed (/smart-shed): Phase 2 recorded-video prototype detecting cow tracks with temporary ByteTrack IDs and behaviour states (Standing, Lying, Walking, Inactive, Unknown; Feeding and Drinking remain unavailable without a validated classifier). Numerical scoring is disabled by default.
- Traceability (/traceability, /traceability/[batchId]): Cooperative memberships, milk batch QR traceability (public aggregate JSON without exposing farm names/IDs/animal IDs/PII), and bonus maker-checker workflows.
- Reports (/reports): Farm summary reports, herd composition, recovery statuses, and CSV exports.
- Settings (/settings): Profile, create/edit farms, farm membership management (owner manages owner/farmer/viewer; platform_admin manages veterinarian/inspector).

Role Rules:
- Roles: owner, farmer, veterinarian, inspector, viewer, platform_admin, coop_admin, coop_analyst, coop_viewer, ngo_admin, ngo_staff.
- platform_admin is a governance role and does NOT automatically grant farm or clinical access.
- Demo mode is strictly read-only and pinned to the configured demo farm.

Languages Supported:
- English (en / en-IN), Hindi (hi / hi-IN), Marathi (mr / mr-IN) via the header language selector.

Assistant Limitations:
- Read-only assistant: cannot create, edit, delete, or verify any farm records.
- Educational only: cannot diagnose animals, prescribe medicines, or replace a qualified veterinarian.
""".strip()

_INTENT_KEYWORDS: list[tuple[AssistantIntent, tuple[str, ...]]] = [
    ("RECOVERY", ("recovery", "follow-up", "followup", "reminder", "overdue", "स्वास्थ्य लाभ", "रिकवरी", "अनुस्मारक", "आरोग्य लाभ", "पाठपुरावा", "आठवण")),
    ("INTERVENTIONS", ("intervention", "drug", "medicine", "oxytocin", "treatment", "हस्तक्षेप", "दवा", "औषध", "उपचार")),
    ("REPRODUCTION", ("breeding", "reproduct", "calving", "pregnancy", "insemination", "complication", "प्रजनन", "गर्भ", "ब्याना", "जटिलता", "गाभण", "गुंतागुंत")),
    ("WELFARE", ("welfare", "tier", "gold", "silver", "bronze", "field check", "कल्याण", "तपासणी", "निरीक्षण")),
    ("CALFCARE", ("calf", "adoption", "ngo", "बछड़ा", "बछड़े", "गोद", "वासरू", "वासरा", "दत्तक")),
    ("PASSPORT", ("passport", "consent", "inspector", "पासपोर्ट", "सहमति", "निरीक्षक")),
    ("TRACEABILITY", ("traceability", "batch", "milk qr", "cooperative", "ट्रेसेबिलिटी", "बैच", "दूध", "सहकारी")),
    ("ANIMAL_INFORMATION", ("animal", "cow", "buffalo", "tag", "surbhi", "herd", "breed", "dob", "पशु", "गाय", "भैंस", "टैग", "जनावरे", "म्हैस", "टॅग")),
    ("FARM_OVERVIEW", ("my farm", "farm summary", "farm overview", "how many", "count", "total", "मेरा फार्म", "कितने", "कुल", "माझे शेत", "किती", "एकूण")),
]

_MUTATION_KEYWORDS: tuple[str, ...] = (
    "create ",
    "add ",
    "register ",
    "delete ",
    "remove ",
    "update ",
    "edit ",
    "modify ",
    "approve ",
    "verify ",
    "cancel ",
    "transfer ",
    "report death",
    "हटाएं",
    "बदलें",
    "जोड़ें",
    "काढा",
    "बदला",
)


def classify_intent(message: str) -> AssistantIntent:
    """Deterministically classify a user question into a supported category."""
    lower = message.lower()
    for intent, keywords in _INTENT_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return intent
    return "GENERAL_PLATFORM"


def is_mutation_request(message: str) -> bool:
    """Return True if the user message appears to request a write/mutation action."""
    lower = message.lower()
    return any(kw in lower for kw in _MUTATION_KEYWORDS)
