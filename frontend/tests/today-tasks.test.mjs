import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { after, before, describe, it } from "node:test";
import { pathToFileURL } from "node:url";

const frontendDir = path.resolve(import.meta.dirname, "..");
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), "vatasara-today-test-"));
const require = createRequire(import.meta.url);
const ts = require(path.join(frontendDir, "node_modules", "typescript"));

let buildTodayModel;
let toLocalDateKey;

before(async () => {
  const src = fs.readFileSync(
    path.join(frontendDir, "src", "lib", "today-tasks.ts"),
    "utf8"
  );
  const { outputText } = ts.transpileModule(src, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  });
  fs.writeFileSync(path.join(outDir, "today-tasks.js"), outputText, "utf8");
  const mod = await import(pathToFileURL(path.join(outDir, "today-tasks.js")).href);
  buildTodayModel = mod.buildTodayModel;
  toLocalDateKey = mod.toLocalDateKey;
});

after(() => {
  fs.rmSync(outDir, { recursive: true, force: true });
});

describe("buildTodayModel", () => {
  const refDate = new Date(2026, 11, 25, 10, 0, 0); // 2026-12-25 local

  it("groups overdue, due-today, and upcoming items and synchronizes herd grid states", () => {
    const animals = [
      {
        id: "a1",
        pashu_aadhaar_tag: "MH-NSK-001",
        display_name: "Sitara",
        status: "active",
        death_verification_status: "not_applicable",
      },
      {
        id: "a2",
        pashu_aadhaar_tag: "MH-NSK-002",
        display_name: "Chandrika",
        status: "active",
        death_verification_status: "not_applicable",
      },
      {
        id: "a3",
        pashu_aadhaar_tag: "MH-NSK-003",
        display_name: "Kaveri-N",
        status: "active",
        death_verification_status: "not_applicable",
      },
      {
        id: "a4",
        pashu_aadhaar_tag: "MH-NSK-004",
        display_name: "Savitri",
        status: "inactive",
        death_verification_status: "not_applicable",
      },
    ];

    const cases = [
      {
        id: "c-overdue",
        animal_id: "a2",
        status: "overdue",
        opened_at: "2026-11-16T08:00:00Z",
        due_date: "2026-12-18",
      },
      {
        id: "c-today",
        animal_id: "a3",
        status: "planned",
        opened_at: "2026-12-10T08:00:00Z",
        due_date: "2026-12-25",
      },
      {
        id: "c-closed",
        animal_id: "a1",
        status: "completed",
        opened_at: "2026-10-01T08:00:00Z",
        due_date: "2026-10-20",
      },
    ];

    const reminders = [
      {
        id: "r-overdue",
        recovery_case_id: "c-overdue",
        reminder_type: "overdue_followup",
        scheduled_for: "2026-12-19T08:00:00Z",
        status: "pending",
      },
      {
        id: "r-upcoming",
        recovery_case_id: "c-today",
        reminder_type: "upcoming_due",
        scheduled_for: "2026-12-28T08:00:00Z",
        status: "pending",
      },
      {
        id: "r-acked",
        recovery_case_id: "c-overdue",
        reminder_type: "overdue_followup",
        scheduled_for: "2026-12-18T08:00:00Z",
        status: "acknowledged",
      },
    ];

    const calves = [
      {
        id: "cf-1",
        mother_animal_id: "a1",
        calf_animal_id: null,
        sex: "male",
        born_at: "2026-10-24T08:00:00Z",
        registration_status: "listed_for_adoption",
      },
      {
        id: "cf-2",
        mother_animal_id: "a2",
        calf_animal_id: null,
        sex: "female",
        born_at: "2026-11-11T08:00:00Z",
        registration_status: "retained",
      },
    ];

    const model = buildTodayModel({
      animals,
      cases,
      reminders,
      calves,
      referenceDate: refDate,
    });

    assert.equal(model.groups.now.length, 2); // overdue reminder + overdue case
    assert.equal(model.groups.today.length, 1); // due-today case
    assert.equal(model.groups.this_week.length, 2); // upcoming reminder + listed calf
    assert.equal(model.actNowAnimalCount, 1); // deduplicated (a2)
    assert.equal(model.animalsNeedingAttentionCount, 2); // a2 + a3

    const stateById = new Map(model.herdEntries.map((e) => [e.animal.id, e.state]));
    assert.equal(stateById.get("a2"), "act_now");
    assert.equal(stateById.get("a3"), "due");
    assert.equal(stateById.get("a1"), "fine"); // completed case does not flag a1
    assert.equal(stateById.get("a4"), "inactive");
    // Unlinked calf leaves animalTag null instead of fabricating an ID badge
    const calfTask = model.groups.this_week.find((t) => t.source === "calf_adoption");
    assert.equal(calfTask.animalTag, null);
  });

  it("handles empty farms without fabricating tasks or statuses", () => {
    const model = buildTodayModel({
      animals: [],
      cases: [],
      reminders: [],
      calves: [],
      referenceDate: refDate,
    });
    assert.equal(model.totalTasks, 0);
    assert.equal(model.animalsNeedingAttentionCount, 0);
    assert.equal(model.herdEntries.length, 0);
  });

  it("flags pending vet death verification in Now group", () => {
    const model = buildTodayModel({
      animals: [
        {
          id: "d1",
          pashu_aadhaar_tag: "MH-SAT-099",
          display_name: "Old Cow",
          status: "deceased",
          deceased_at: "2026-12-24T12:00:00Z",
          death_verification_status: "pending_vet_verification",
          updated_at: "2026-12-24T12:00:00Z",
        },
      ],
      cases: [],
      reminders: [],
      calves: [],
      referenceDate: refDate,
    });
    assert.equal(model.groups.now.length, 1);
    assert.equal(model.groups.now[0].source, "death_verification");
    assert.equal(model.herdEntries[0].state, "act_now");
    assert.equal(toLocalDateKey("2026-12-25"), "2026-12-25");
  });
});
