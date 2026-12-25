"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import { veriHerdService } from "@/lib/services/api";
import type {
  Cooperative,
  Farm,
  Animal,
  ReproductiveEvent,
  RecoveryCase,
  VetFollowUp,
  ShedCamera,
  BehaviorObservation,
  WelfareAssessment,
  WelfareAlert,
  MaleCalf,
  AdoptionApplication,
  MilkBatch,
  ActivityItem,
  Veterinarian,
  AlertStatus,
  AdoptionStatus,
  RecoveryCaseStatus,
} from "@/types";

const STORAGE_KEY = "veriherd_demo_state_v1";

interface PersistedState {
  animals: Animal[];
  reproductiveEvents: ReproductiveEvent[];
  recoveryCases: RecoveryCase[];
  vetFollowUps: VetFollowUp[];
  alerts: WelfareAlert[];
  maleCalves: MaleCalf[];
  adoptionApplications: AdoptionApplication[];
  activities: ActivityItem[];
  selectedScopeId: string; // "all" or farmId or coopId
  activeRole: "Cooperative Admin" | "Veterinarian" | "Dairy Farmer" | "Welfare Inspector";
}

interface VeriHerdContextValue {
  cooperatives: Cooperative[];
  farms: Farm[];
  veterinarians: Veterinarian[];
  shedCameras: ShedCamera[];
  behaviorObservations: BehaviorObservation[];
  welfareAssessments: WelfareAssessment[];
  milkBatches: MilkBatch[];

  animals: Animal[];
  reproductiveEvents: ReproductiveEvent[];
  recoveryCases: RecoveryCase[];
  vetFollowUps: VetFollowUp[];
  alerts: WelfareAlert[];
  maleCalves: MaleCalf[];
  adoptionApplications: AdoptionApplication[];
  activities: ActivityItem[];

  selectedScopeId: string;
  setSelectedScopeId: (id: string) => void;
  activeRole: PersistedState["activeRole"];
  setActiveRole: (role: PersistedState["activeRole"]) => void;
  isHydrated: boolean;

  // Lookup helpers
  getFarmById: (id: string) => Farm | undefined;
  getAnimalById: (id: string) => Animal | undefined;
  getCooperativeById: (id: string) => Cooperative | undefined;
  getFilteredFarmIds: () => string[];

  // Actions
  addAnimal: (animal: Omit<Animal, "id">) => Animal;
  addReproductiveEvent: (
    event: Omit<ReproductiveEvent, "id" | "recordedAt">,
    options?: { createRecoveryCase?: boolean; scheduleFollowUpDate?: string }
  ) => ReproductiveEvent;
  updateRecoveryCaseStatus: (caseId: string, status: RecoveryCaseStatus, note?: string) => void;
  updateAlert: (
    alertId: string,
    patch: Partial<Pick<WelfareAlert, "status" | "assignedVet" | "resolutionNote">>
  ) => void;
  updateFollowUpStatus: (followUpId: string, status: VetFollowUp["status"]) => void;
  submitAdoptionApplication: (
    app: Omit<AdoptionApplication, "id" | "submittedDate" | "status" | "reviewerNote">
  ) => AdoptionApplication;
  updateAdoptionStatus: (applicationId: string, status: AdoptionStatus, reviewerNote?: string) => void;
  updateCalfAdoptionStatus: (calfId: string, status: AdoptionStatus) => void;
  resetDemoData: () => void;
}

const VeriHerdContext = createContext<VeriHerdContextValue | null>(null);

function getInitialPersisted(): PersistedState {
  const ds = veriHerdService.getInitialDataset();
  return {
    animals: ds.animals,
    reproductiveEvents: ds.reproductiveEvents,
    recoveryCases: ds.recoveryCases,
    vetFollowUps: ds.vetFollowUps,
    alerts: ds.alerts,
    maleCalves: ds.maleCalves,
    adoptionApplications: ds.adoptionApplications,
    activities: ds.activities,
    selectedScopeId: "all",
    activeRole: "Cooperative Admin",
  };
}

export function VeriHerdProvider({ children }: { children: React.ReactNode }) {
  const staticData = veriHerdService.getInitialDataset();
  const [state, setState] = useState<PersistedState>(() => getInitialPersisted());
  const [isHydrated, setIsHydrated] = useState(false);

  // Hydrate from localStorage on client mount
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<PersistedState>;
        const defaults = getInitialPersisted();
        setState({
          animals: parsed.animals?.length ? parsed.animals : defaults.animals,
          reproductiveEvents: parsed.reproductiveEvents?.length
            ? parsed.reproductiveEvents
            : defaults.reproductiveEvents,
          recoveryCases: parsed.recoveryCases?.length
            ? parsed.recoveryCases
            : defaults.recoveryCases,
          vetFollowUps: parsed.vetFollowUps?.length
            ? parsed.vetFollowUps
            : defaults.vetFollowUps,
          alerts: parsed.alerts?.length ? parsed.alerts : defaults.alerts,
          maleCalves: parsed.maleCalves?.length ? parsed.maleCalves : defaults.maleCalves,
          adoptionApplications: parsed.adoptionApplications?.length
            ? parsed.adoptionApplications
            : defaults.adoptionApplications,
          activities: parsed.activities?.length ? parsed.activities : defaults.activities,
          selectedScopeId: parsed.selectedScopeId ?? "all",
          activeRole: parsed.activeRole ?? "Cooperative Admin",
        });
      }
    } catch {
      // Ignore corrupt localStorage and continue with defaults
    } finally {
      setIsHydrated(true);
    }
  }, []);

  // Persist updates to localStorage
  useEffect(() => {
    if (!isHydrated) return;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Ignore quota errors
    }
  }, [state, isHydrated]);

  const getFarmById = useCallback(
    (id: string) => staticData.farms.find((f) => f.id === id),
    [staticData.farms]
  );

  const getAnimalById = useCallback(
    (id: string) => state.animals.find((a) => a.id === id),
    [state.animals]
  );

  const getCooperativeById = useCallback(
    (id: string) => staticData.cooperatives.find((c) => c.id === id),
    [staticData.cooperatives]
  );

  const getFilteredFarmIds = useCallback(() => {
    if (state.selectedScopeId === "all") {
      return staticData.farms.map((f) => f.id);
    }
    if (state.selectedScopeId.startsWith("coop-")) {
      return staticData.farms
        .filter((f) => f.cooperativeId === state.selectedScopeId)
        .map((f) => f.id);
    }
    return [state.selectedScopeId];
  }, [state.selectedScopeId, staticData.farms]);

  const pushActivity = (
    prev: ActivityItem[],
    item: Omit<ActivityItem, "id" | "timestamp">
  ): ActivityItem[] => {
    const newItem: ActivityItem = {
      ...item,
      id: `ACT-${Date.now()}`,
      timestamp: new Date().toISOString(),
    };
    return [newItem, ...prev].slice(0, 30);
  };

  const setSelectedScopeId = useCallback((id: string) => {
    setState((prev) => ({ ...prev, selectedScopeId: id }));
  }, []);

  const setActiveRole = useCallback((role: PersistedState["activeRole"]) => {
    setState((prev) => ({ ...prev, activeRole: role }));
  }, []);

  const addAnimal = useCallback((input: Omit<Animal, "id">): Animal => {
    const nextNum = 1015 + Math.floor(Math.random() * 800);
    const created: Animal = {
      ...input,
      id: `VH-ANM-${nextNum}`,
    };
    setState((prev) => ({
      ...prev,
      animals: [created, ...prev.animals],
      activities: pushActivity(prev.activities, {
        title: `New animal registered: ${created.name}`,
        detail: `${created.id} · ${created.breed} (${created.species}) added to registry.`,
        farmId: created.farmId,
        animalId: created.id,
        category: "welfare",
        evidenceSource: "Manually recorded",
      }),
    }));
    return created;
  }, []);

  const addReproductiveEvent = useCallback(
    (
      event: Omit<ReproductiveEvent, "id" | "recordedAt">,
      options?: { createRecoveryCase?: boolean; scheduleFollowUpDate?: string }
    ): ReproductiveEvent => {
      const eventId = `RE-${3100 + Math.floor(Math.random() * 899)}`;
      let recoveryCaseId = event.recoveryCaseId;
      const nowIso = new Date().toISOString();

      setState((prev) => {
        const newRecoveryCases = [...prev.recoveryCases];
        const newFollowUps = [...prev.vetFollowUps];
        const newAlerts = [...prev.alerts];

        if (options?.createRecoveryCase || event.eventType === "Recovery Case") {
          recoveryCaseId = `RC-2026-${100 + Math.floor(Math.random() * 899)}`;
          newRecoveryCases.unshift({
            id: recoveryCaseId,
            animalId: event.animalId,
            farmId: event.farmId,
            linkedEventId: eventId,
            caseTitle: event.title,
            category: event.complicationCategory ?? "Other Clinical Observation",
            openedDate: event.eventDate,
            lastUpdated: event.eventDate,
            status: "Open — Active Care",
            severity: event.severity ?? "Moderate",
            assignedVet: event.veterinarianName ?? "Dr. Meenakshi Patel",
            nextFollowUpDate: options?.scheduleFollowUpDate ?? event.followUpDueDate ?? null,
            verificationStatus: event.verificationStatus,
            evidenceSource: event.evidenceSource,
            careProtocolNote: event.notes,
            responseTimeHours: 3,
            progressNotes: [
              {
                id: `pn-${Date.now()}`,
                date: event.eventDate,
                author: event.recordedBy,
                note: event.notes,
                verified: event.verificationStatus === "Verified",
              },
            ],
          });
        }

        if (options?.scheduleFollowUpDate || event.followUpDueDate) {
          const schedDate = options?.scheduleFollowUpDate ?? event.followUpDueDate!;
          const fuId = `FU-${600 + Math.floor(Math.random() * 399)}`;
          newFollowUps.unshift({
            id: fuId,
            animalId: event.animalId,
            farmId: event.farmId,
            recoveryCaseId,
            reason: `${event.eventType}: ${event.title}`,
            scheduledDate: schedDate,
            assignedVet: event.veterinarianName ?? "Dr. Meenakshi Patel",
            status: "Upcoming",
            priority: event.severity === "High" ? "Urgent" : "Important",
            verificationStatus: event.verificationStatus,
          });
        }

        const updatedAnimals = prev.animals.map((a) => {
          if (a.id !== event.animalId) return a;
          let nextStatus = a.reproductiveStatus;
          if (event.eventType === "Artificial Insemination") {
            nextStatus = "Inseminated (Awaiting Check)";
          } else if (
            event.eventType === "Pregnancy Confirmation" &&
            event.pregnancyResult === "Confirmed Pregnant"
          ) {
            nextStatus = "Pregnant";
          } else if (event.eventType === "Calving") {
            nextStatus = "Post-Calving";
          } else if (event.eventType === "Recovery Case" || options?.createRecoveryCase) {
            nextStatus = "Under Recovery";
          }
          return {
            ...a,
            reproductiveStatus: nextStatus,
            lifecycleStatus: nextStatus === "Under Recovery" ? "Under Care" : a.lifecycleStatus,
          };
        });

        const createdEvent: ReproductiveEvent = {
          ...event,
          id: eventId,
          recordedAt: nowIso,
          recoveryCaseId,
        };

        return {
          ...prev,
          animals: updatedAnimals,
          reproductiveEvents: [createdEvent, ...prev.reproductiveEvents],
          recoveryCases: newRecoveryCases,
          vetFollowUps: newFollowUps,
          alerts: newAlerts,
          activities: pushActivity(prev.activities, {
            title: `${event.eventType} recorded`,
            detail: `${event.title} (${event.animalId})`,
            farmId: event.farmId,
            animalId: event.animalId,
            category: "reproductive",
            evidenceSource: event.evidenceSource,
          }),
        };
      });

      return {
        ...event,
        id: eventId,
        recordedAt: nowIso,
        recoveryCaseId,
      };
    },
    []
  );

  const updateRecoveryCaseStatus = useCallback(
    (caseId: string, status: RecoveryCaseStatus, note?: string) => {
      setState((prev) => {
        const target = prev.recoveryCases.find((c) => c.id === caseId);
        const today = "2026-12-23";
        return {
          ...prev,
          recoveryCases: prev.recoveryCases.map((rc) => {
            if (rc.id !== caseId) return rc;
            const nextNotes = note
              ? [
                  ...rc.progressNotes,
                  {
                    id: `pn-${Date.now()}`,
                    date: today,
                    author: prev.activeRole,
                    note,
                    verified: prev.activeRole === "Veterinarian",
                  },
                ]
              : rc.progressNotes;
            return {
              ...rc,
              status,
              lastUpdated: today,
              progressNotes: nextNotes,
              verificationStatus:
                status === "Resolved — Vet Cleared" && prev.activeRole === "Veterinarian"
                  ? "Verified"
                  : rc.verificationStatus,
            };
          }),
          activities: target
            ? pushActivity(prev.activities, {
                title: `Recovery case updated: ${caseId}`,
                detail: `Status changed to ${status} for ${target.animalId}.`,
                farmId: target.farmId,
                animalId: target.animalId,
                category: "recovery",
                evidenceSource: prev.activeRole === "Veterinarian" ? "Verified" : "Manually recorded",
              })
            : prev.activities,
        };
      });
    },
    []
  );

  const updateAlert = useCallback(
    (
      alertId: string,
      patch: Partial<Pick<WelfareAlert, "status" | "assignedVet" | "resolutionNote">>
    ) => {
      setState((prev) => {
        const target = prev.alerts.find((a) => a.id === alertId);
        const nextStatus: AlertStatus | undefined = patch.status;
        return {
          ...prev,
          alerts: prev.alerts.map((al) =>
            al.id === alertId ? { ...al, ...patch } : al
          ),
          activities: target
            ? pushActivity(prev.activities, {
                title: `Alert ${nextStatus ?? "updated"}: ${target.id}`,
                detail: `${target.title}${patch.assignedVet ? ` · Assigned to ${patch.assignedVet}` : ""}`,
                farmId: target.farmId,
                animalId: target.animalId ?? undefined,
                category: "alert",
                evidenceSource: "Manually recorded",
              })
            : prev.activities,
        };
      });
    },
    []
  );

  const updateFollowUpStatus = useCallback(
    (followUpId: string, status: VetFollowUp["status"]) => {
      setState((prev) => ({
        ...prev,
        vetFollowUps: prev.vetFollowUps.map((fu) =>
          fu.id === followUpId ? { ...fu, status } : fu
        ),
      }));
    },
    []
  );

  const submitAdoptionApplication = useCallback(
    (
      app: Omit<AdoptionApplication, "id" | "submittedDate" | "status" | "reviewerNote">
    ): AdoptionApplication => {
      const created: AdoptionApplication = {
        ...app,
        id: `APP-${400 + Math.floor(Math.random() * 599)}`,
        submittedDate: "2026-12-23",
        status: "Application received",
        reviewerNote: "Awaiting cooperative shelter & care commitment review.",
      };
      setState((prev) => {
        const calf = prev.maleCalves.find((c) => c.id === app.calfId);
        return {
          ...prev,
          adoptionApplications: [created, ...prev.adoptionApplications],
          maleCalves: prev.maleCalves.map((c) =>
            c.id === app.calfId && c.adoptionStatus === "Available"
              ? { ...c, adoptionStatus: "Application received" }
              : c
          ),
          activities: calf
            ? pushActivity(prev.activities, {
                title: `Adoption application submitted for ${calf.name}`,
                detail: `${app.applicantName} (${app.organization}) · Non-commercial care pledge.`,
                farmId: calf.farmId,
                category: "calfcare",
                evidenceSource: "Manually recorded",
              })
            : prev.activities,
        };
      });
      return created;
    },
    []
  );

  const updateAdoptionStatus = useCallback(
    (applicationId: string, status: AdoptionStatus, reviewerNote?: string) => {
      setState((prev) => {
        const target = prev.adoptionApplications.find((a) => a.id === applicationId);
        return {
          ...prev,
          adoptionApplications: prev.adoptionApplications.map((a) =>
            a.id === applicationId
              ? { ...a, status, reviewerNote: reviewerNote ?? a.reviewerNote }
              : a
          ),
          maleCalves: target
            ? prev.maleCalves.map((c) =>
                c.id === target.calfId ? { ...c, adoptionStatus: status } : c
              )
            : prev.maleCalves,
          activities: target
            ? pushActivity(prev.activities, {
                title: `Adoption status updated: ${status}`,
                detail: `Application ${applicationId} for calf ${target.calfId}.`,
                farmId:
                  prev.maleCalves.find((c) => c.id === target.calfId)?.farmId ??
                  "farm-01",
                category: "calfcare",
                evidenceSource: "Manually recorded",
              })
            : prev.activities,
        };
      });
    },
    []
  );

  const updateCalfAdoptionStatus = useCallback((calfId: string, status: AdoptionStatus) => {
    setState((prev) => ({
      ...prev,
      maleCalves: prev.maleCalves.map((c) =>
        c.id === calfId ? { ...c, adoptionStatus: status } : c
      ),
    }));
  }, []);

  const resetDemoData = useCallback(() => {
    const fresh = getInitialPersisted();
    setState(fresh);
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // ignore
    }
  }, []);

  return (
    <VeriHerdContext.Provider
      value={{
        cooperatives: staticData.cooperatives,
        farms: staticData.farms,
        veterinarians: staticData.veterinarians,
        shedCameras: staticData.shedCameras,
        behaviorObservations: staticData.behaviorObservations,
        welfareAssessments: staticData.welfareAssessments,
        milkBatches: staticData.milkBatches,
        animals: state.animals,
        reproductiveEvents: state.reproductiveEvents,
        recoveryCases: state.recoveryCases,
        vetFollowUps: state.vetFollowUps,
        alerts: state.alerts,
        maleCalves: state.maleCalves,
        adoptionApplications: state.adoptionApplications,
        activities: state.activities,
        selectedScopeId: state.selectedScopeId,
        setSelectedScopeId,
        activeRole: state.activeRole,
        setActiveRole,
        isHydrated,
        getFarmById,
        getAnimalById,
        getCooperativeById,
        getFilteredFarmIds,
        addAnimal,
        addReproductiveEvent,
        updateRecoveryCaseStatus,
        updateAlert,
        updateFollowUpStatus,
        submitAdoptionApplication,
        updateAdoptionStatus,
        updateCalfAdoptionStatus,
        resetDemoData,
      }}
    >
      {children}
    </VeriHerdContext.Provider>
  );
}

export function useVeriHerd() {
  const ctx = useContext(VeriHerdContext);
  if (!ctx) {
    throw new Error("useVeriHerd must be used inside VeriHerdProvider");
  }
  return ctx;
}
