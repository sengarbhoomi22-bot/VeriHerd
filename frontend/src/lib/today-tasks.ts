import type {
  AnimalResponse,
  CalfResponse,
  RecoveryCaseResponse,
  ReminderJobResponse,
} from "@/types/api";

export type HerdCellState = "act_now" | "due" | "fine" | "inactive";

export type TaskGroupKey = "now" | "today" | "this_week";

export interface TodayTaskItem {
  id: string;
  group: TaskGroupKey;
  source: "recovery_case" | "reminder" | "death_verification" | "calf_adoption";
  animalId: string | null;
  animalTag: string | null;
  animalName: string;
  title: string;
  detail: string;
  href: string;
  actionLabel: string;
  sortDate: string | null;
  reminderId?: string;
}

export interface HerdGridEntry {
  animal: AnimalResponse;
  state: HerdCellState;
  reason: string;
}

export interface TodayDashboardModel {
  groups: Record<TaskGroupKey, TodayTaskItem[]>;
  herdEntries: HerdGridEntry[];
  /** Number of distinct animals with at least one task in `now` or `today`. */
  animalsNeedingAttentionCount: number;
  /** Number of distinct animals in `now` (act-now / overdue). */
  actNowAnimalCount: number;
  totalTasks: number;
}

/** Return YYYY-MM-DD in local calendar time (avoids UTC midnight skew). */
export function toLocalDateKey(value: Date | string): string | null {
  const d = typeof value === "string" ? parseDateValue(value) : value;
  if (!d || Number.isNaN(d.getTime())) return null;
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function parseDateValue(raw: string): Date | null {
  // Date-only strings (YYYY-MM-DD) should stay in local timezone.
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw.trim());
  if (dateOnly) {
    return new Date(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]));
  }
  const d = new Date(raw);
  return Number.isNaN(d.getTime()) ? null : d;
}

function addDays(dateKey: string, days: number): string {
  const d = parseDateValue(dateKey)!;
  d.setDate(d.getDate() + days);
  return toLocalDateKey(d)!;
}

export function formatShortDate(
  raw: string | null | undefined,
  locale: string = "en-IN"
): string {
  if (!raw) return "No due date";
  const d = parseDateValue(raw);
  if (!d) return raw;
  return d.toLocaleDateString(locale, {
    day: "numeric",
    month: "short",
  });
}

function formatAnimalName(animal: AnimalResponse | undefined, fallbackId: string): string {
  if (!animal) return `Animal ${fallbackId.slice(0, 8)}`;
  return animal.display_name?.trim() || animal.pashu_aadhaar_tag || `Animal ${animal.id.slice(0, 8)}`;
}

function upgradeState(current: HerdCellState, next: HerdCellState): HerdCellState {
  const rank: Record<HerdCellState, number> = {
    inactive: 0,
    fine: 1,
    due: 2,
    act_now: 3,
  };
  return rank[next] > rank[current] ? next : current;
}

/**
 * Derive synchronized prioritized tasks and herd grid statuses strictly from
 * real backend API records. Never fabricates scores, priorities, or items.
 */
export function buildTodayModel(input: {
  animals: AnimalResponse[];
  cases: RecoveryCaseResponse[];
  reminders: ReminderJobResponse[];
  calves: CalfResponse[];
  referenceDate?: Date;
}): TodayDashboardModel {
  const todayKey = toLocalDateKey(input.referenceDate ?? new Date())!;
  const weekEndKey = addDays(todayKey, 7);

  const animalById = new Map<string, AnimalResponse>();
  for (const a of input.animals) {
    animalById.set(a.id, a);
  }

  const caseById = new Map<string, RecoveryCaseResponse>();
  for (const c of input.cases) {
    caseById.set(c.id, c);
  }

  const groups: Record<TaskGroupKey, TodayTaskItem[]> = {
    now: [],
    today: [],
    this_week: [],
  };

  const stateByAnimal = new Map<string, { state: HerdCellState; reason: string }>();
  for (const a of input.animals) {
    if (a.status === "active") {
      stateByAnimal.set(a.id, { state: "fine", reason: "Active, no open recovery tasks" });
    } else {
      stateByAnimal.set(a.id, {
        state: "inactive",
        reason: `Status: ${a.status.replace(/_/g, " ")}`,
      });
    }
  }

  const markAnimal = (animalId: string | null, next: HerdCellState, reason: string) => {
    if (!animalId) return;
    const prev = stateByAnimal.get(animalId);
    if (!prev) return;
    const upgraded = upgradeState(prev.state, next);
    if (upgraded !== prev.state) {
      stateByAnimal.set(animalId, { state: upgraded, reason });
    }
  };

  // Track which recovery cases already appear in `now` via an overdue reminder
  // so the exact same case is not duplicated visually across redundant rows.
  const caseHasOverdueReminder = new Set<string>();
  const activeReminders = input.reminders.filter(
    (r) => r.status === "pending" || r.status === "dispatched"
  );

  for (const rem of activeReminders) {
    const linkedCase = caseById.get(rem.recovery_case_id);
    const animalId = linkedCase?.animal_id ?? null;
    const animal = animalId ? animalById.get(animalId) : undefined;
    const schedKey = toLocalDateKey(rem.scheduled_for);

    let group: TaskGroupKey = "this_week";
    if (rem.reminder_type === "overdue_followup" || (schedKey && schedKey < todayKey)) {
      group = "now";
      caseHasOverdueReminder.add(rem.recovery_case_id);
      markAnimal(animalId, "act_now", "Overdue follow-up reminder");
    } else if (rem.reminder_type === "due_today" || schedKey === todayKey) {
      group = "today";
      markAnimal(animalId, "due", "Reminder due today");
    } else {
      group = "this_week";
      markAnimal(animalId, "due", "Upcoming reminder scheduled");
    }

    const typeLabel = rem.reminder_type.replace(/_/g, " ");
    groups[group].push({
      id: `rem:${rem.id}`,
      group,
      source: "reminder",
      animalId,
      animalTag: animal?.pashu_aadhaar_tag ?? (animalId ? animalId.slice(0, 8) : null),
      animalName: animalId ? formatAnimalName(animal, animalId) : "Recovery reminder",
      title: `${typeLabel.charAt(0).toUpperCase()}${typeLabel.slice(1)}`,
      detail: `Scheduled ${formatShortDate(rem.scheduled_for)} · Status: ${rem.status}`,
      href: "/recovery?tab=reminders",
      actionLabel: "Acknowledge",
      sortDate: rem.scheduled_for,
      reminderId: rem.id,
    });
  }

  for (const rc of input.cases) {
    if (rc.status === "completed") continue;
    const animal = animalById.get(rc.animal_id);
    const dueKey = rc.due_date ? toLocalDateKey(rc.due_date) : null;
    const isOverdue = rc.status === "overdue" || (dueKey !== null && dueKey < todayKey);

    let group: TaskGroupKey = "this_week";
    if (isOverdue) {
      group = "now";
      markAnimal(rc.animal_id, "act_now", "Overdue recovery case");
      if (caseHasOverdueReminder.has(rc.id)) {
        // Still keep the overdue case visible as clinical action link.
      }
    } else if (dueKey === todayKey) {
      group = "today";
      markAnimal(rc.animal_id, "due", "Recovery case due today");
    } else if (dueKey && dueKey <= weekEndKey) {
      group = "this_week";
      markAnimal(rc.animal_id, "due", `Recovery due ${formatShortDate(rc.due_date)}`);
    } else {
      group = "this_week";
      markAnimal(
        rc.animal_id,
        "due",
        `Open recovery case (${rc.status.replace(/_/g, " ")})`
      );
    }

    const statusLabel = rc.status.replace(/_/g, " ");
    groups[group].push({
      id: `case:${rc.id}`,
      group,
      source: "recovery_case",
      animalId: rc.animal_id,
      animalTag: animal?.pashu_aadhaar_tag ?? rc.animal_id.slice(0, 8),
      animalName: formatAnimalName(animal, rc.animal_id),
      title: `Recovery case — ${statusLabel}`,
      detail: rc.due_date
        ? `Due ${formatShortDate(rc.due_date)} · Opened ${formatShortDate(rc.opened_at)}`
        : `Opened ${formatShortDate(rc.opened_at)} · No due date set`,
      href: "/recovery?tab=cases",
      actionLabel: "Open case",
      sortDate: rc.due_date ?? rc.opened_at,
    });
  }

  for (const a of input.animals) {
    if (a.death_verification_status === "pending_vet_verification") {
      markAnimal(a.id, "act_now", "Death report awaiting vet verification");
      groups.now.push({
        id: `death:${a.id}`,
        group: "now",
        source: "death_verification",
        animalId: a.id,
        animalTag: a.pashu_aadhaar_tag ?? a.id.slice(0, 8),
        animalName: formatAnimalName(a, a.id),
        title: "Death verification pending",
        detail: a.deceased_at
          ? `Reported ${formatShortDate(a.deceased_at)} · Requires veterinarian review`
          : "Requires veterinarian review",
        href: `/animals/${a.id}`,
        actionLabel: "Review record",
        sortDate: a.deceased_at ?? a.updated_at,
      });
    }
  }

  const listedCalves = input.calves.filter(
    (c) => c.registration_status === "listed_for_adoption"
  );
  for (const calf of listedCalves) {
    const calfAnimal = calf.calf_animal_id
      ? animalById.get(calf.calf_animal_id)
      : undefined;
    const motherAnimal = animalById.get(calf.mother_animal_id);
    const label = calfAnimal
      ? formatAnimalName(calfAnimal, calfAnimal.id)
      : `${calf.sex === "male" ? "Bull" : calf.sex === "female" ? "Heifer" : ""} calf`.trim();

    groups.this_week.push({
      id: `calf:${calf.id}`,
      group: "this_week",
      source: "calf_adoption",
      animalId: calf.calf_animal_id,
      animalTag: calfAnimal?.pashu_aadhaar_tag ?? null,
      animalName: label,
      title: "Listed for adoption",
      detail: `Born ${formatShortDate(calf.born_at)}${motherAnimal ? ` · Dam: ${formatAnimalName(motherAnimal, motherAnimal.id)}` : ""}`,
      href: "/calfcare",
      actionLabel: "View adoption",
      sortDate: calf.born_at,
    });
  }

  const sortGroup = (items: TodayTaskItem[]) =>
    items.sort((a, b) => {
      if (a.sortDate && b.sortDate) return a.sortDate.localeCompare(b.sortDate);
      if (a.sortDate) return -1;
      if (b.sortDate) return 1;
      return a.animalName.localeCompare(b.animalName);
    });

  sortGroup(groups.now);
  sortGroup(groups.today);
  sortGroup(groups.this_week);

  const attentionIds = new Set<string>();
  const actNowIds = new Set<string>();
  for (const item of groups.now) {
    if (item.animalId) {
      attentionIds.add(item.animalId);
      actNowIds.add(item.animalId);
    }
  }
  for (const item of groups.today) {
    if (item.animalId) {
      attentionIds.add(item.animalId);
    }
  }

  const herdEntries: HerdGridEntry[] = input.animals
    .map((animal) => {
      const info = stateByAnimal.get(animal.id) ?? {
        state: "fine" as const,
        reason: "Active",
      };
      return {
        animal,
        state: info.state,
        reason: info.reason,
      };
    })
    .sort((a, b) => {
      const rank: Record<HerdCellState, number> = {
        act_now: 0,
        due: 1,
        fine: 2,
        inactive: 3,
      };
      if (rank[a.state] !== rank[b.state]) return rank[a.state] - rank[b.state];
      const tagA = a.animal.pashu_aadhaar_tag ?? a.animal.id;
      const tagB = b.animal.pashu_aadhaar_tag ?? b.animal.id;
      return tagA.localeCompare(tagB);
    });

  return {
    groups,
    herdEntries,
    animalsNeedingAttentionCount: attentionIds.size,
    actNowAnimalCount: actNowIds.size,
    totalTasks: groups.now.length + groups.today.length + groups.this_week.length,
  };
}
