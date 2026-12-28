"use client";

import React, { useCallback, useEffect, useState } from "react";
import { HeartHandshake, Building, CheckCircle2, Users } from "lucide-react";
import { toast } from "sonner";
import {
  formatDate,
  formatDynamicStatusLabel,
  formatRoleLabel,
  useLanguage,
  useTranslations,
} from "@/i18n";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  AnimalResponse,
  CalfAdoptionResponse,
  CalfResponse,
  NgoMembershipResponse,
  NgoOrganizationResponse,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
  PermissionNotice,
} from "@/components/shared/state-views";

export default function CalfCarePage() {
  const { selectedFarmId, selectedFarmRole, isPlatformAdmin } = useAuth();
  const t = useTranslations();
  const { language } = useLanguage();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<
    { kind: "api"; detail: string } | { kind: "loadCalfcare" } | null
  >(null);
  const errorMessage =
    error === null
      ? null
      : error.kind === "api"
      ? error.detail
      : t.calfcare.failedToLoadCalfcare;
  const [calves, setCalves] = useState<CalfResponse[]>([]);
  const [animals, setAnimals] = useState<AnimalResponse[]>([]);
  const [adoptions, setAdoptions] = useState<CalfAdoptionResponse[]>([]);
  const [ngos, setNgos] = useState<NgoOrganizationResponse[]>([]);

  // Register calf form
  const [motherId, setMotherId] = useState("");
  const [calfSex, setCalfSex] = useState<"male" | "female" | "unknown">("male");
  const [bornAt, setBornAt] = useState("");

  // Register NGO form
  const [ngoName, setNgoName] = useState("");
  const [ngoRegion, setNgoRegion] = useState("");

  // H-4 Adoption action dialogs
  const [claimTarget, setClaimTarget] = useState<CalfAdoptionResponse | null>(null);
  const [claimNgoId, setClaimNgoId] = useState("");
  const [claimNotes, setClaimNotes] = useState("");

  const [handoverTarget, setHandoverTarget] = useState<CalfAdoptionResponse | null>(null);
  const [handoverNotes, setHandoverNotes] = useState("");

  const [survivalTarget, setSurvivalTarget] = useState<CalfAdoptionResponse | null>(null);
  const [survivalStatus, setSurvivalStatus] = useState<
    "confirmed_alive" | "not_verified" | "concern_flagged"
  >("confirmed_alive");
  const [survivalNotes, setSurvivalNotes] = useState("");

  // H-4 NGO membership dialog
  const [memberNgo, setMemberNgo] = useState<NgoOrganizationResponse | null>(null);
  const [ngoMembers, setNgoMembers] = useState<NgoMembershipResponse[]>([]);
  const [memberUserId, setMemberUserId] = useState("");
  const [memberRole, setMemberRole] = useState<"ngo_admin" | "ngo_staff">("ngo_staff");

  const canRegisterCalf =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";
  const isOwner = selectedFarmRole === "owner";

  // H-1: Reset farm-scoped selections immediately when selectedFarmId changes
  useEffect(() => {
    setCalves([]);
    setAnimals([]);
    setMotherId("");
    setBornAt("");
    setError(null);
  }, [selectedFarmId]);

  const loadCalfCare = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedFarmId) return;
      setLoading(true);
      setError(null);
      try {
        const [cRes, aRes, adRes, nRes] = await Promise.all([
          vatasaraApi.calfcare.listFarmCalves(
            selectedFarmId,
            { limit: 50, offset: 0 },
            signal
          ),
          vatasaraApi.animals.listForFarm(
            selectedFarmId,
            { limit: 100, offset: 0 },
            signal
          ),
          vatasaraApi.calfcare.listAdoptions({ limit: 50, offset: 0 }, signal),
          vatasaraApi.calfcare.listNgos({ limit: 50, offset: 0 }, signal),
        ]);
        if (signal?.aborted) return;
        setCalves(cRes.items);
        setAnimals(aRes.items);
        setAdoptions(adRes.items);
        setNgos(nRes.items);
        const femaleAnimals = aRes.items.filter((a) => a.sex === "female");
        setMotherId((prev) =>
          prev && femaleAnimals.some((a) => a.id === prev)
            ? prev
            : femaleAnimals[0]?.id ?? ""
        );
        const verifiedNgos = nRes.items.filter(
          (n) => n.verification_status === "verified"
        );
        if (verifiedNgos.length > 0 && !claimNgoId) {
          setClaimNgoId(verifiedNgos[0].id);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(
          err instanceof ApiError
            ? { kind: "api", detail: err.detail }
            : { kind: "loadCalfcare" }
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [claimNgoId, selectedFarmId]
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadCalfCare(ac.signal);
    return () => ac.abort();
  }, [loadCalfCare]);

  const handleRegisterCalf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !motherId || !bornAt) return;
    try {
      await vatasaraApi.calfcare.registerCalf(selectedFarmId, {
        mother_animal_id: motherId,
        sex: calfSex,
        born_at: new Date(bornAt).toISOString(),
      });
      toast.success(t.calfcare.calfRegistered);
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.calfcare.failedToRegister
      );
    }
  };

  const handleListAdoption = async (calfId: string) => {
    try {
      await vatasaraApi.calfcare.listCalfForAdoption(calfId, {});
      toast.success(t.calfcare.addedToQueue);
      await loadCalfCare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.calfcare.failedToAddQueue);
    }
  };

  const handleClaimAdoption = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!claimTarget || !claimNgoId) return;
    try {
      await vatasaraApi.calfcare.claimAdoption(claimTarget.id, {
        ngo_organization_id: claimNgoId,
        version: claimTarget.version,
        transport_notes: claimNotes.trim() || null,
      });
      toast.success(t.calfcare.adoptionClaimed);
      setClaimTarget(null);
      setClaimNotes("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.calfcare.failedToClaim
      );
    }
  };

  const handleRecordHandover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!handoverTarget) return;
    try {
      await vatasaraApi.calfcare.recordHandover(handoverTarget.id, {
        version: handoverTarget.version,
        handover_at: new Date().toISOString(),
        transport_notes: handoverNotes.trim() || null,
      });
      toast.success(t.calfcare.handoverRecorded);
      setHandoverTarget(null);
      setHandoverNotes("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.calfcare.failedToRecordHandover
      );
    }
  };

  const handleRecordSurvival = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!survivalTarget) return;
    try {
      await vatasaraApi.calfcare.recordSurvivalCheck(survivalTarget.id, {
        version: survivalTarget.version,
        survival_check_status: survivalStatus,
        survival_checked_at: new Date().toISOString(),
        survival_notes: survivalNotes.trim() || null,
      });
      toast.success(t.calfcare.survivalRecorded);
      setSurvivalTarget(null);
      setSurvivalNotes("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.calfcare.failedToRecordSurvival
      );
    }
  };

  const handleRegisterNgo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ngoName.trim()) return;
    try {
      await vatasaraApi.calfcare.registerNgo({
        name: ngoName.trim(),
        region: ngoRegion.trim() || null,
      });
      toast.success(t.calfcare.ngoCreated);
      setNgoName("");
      setNgoRegion("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.calfcare.failedToCreateNgo
      );
    }
  };

  const handleVerifyNgo = async (ngoId: string) => {
    try {
      await vatasaraApi.calfcare.verifyNgo(ngoId, {
        verification_status: "verified",
      });
      toast.success(t.calfcare.ngoVerified);
      await loadCalfCare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.calfcare.failedToVerifyNgo);
    }
  };

  const openNgoMembers = async (ngo: NgoOrganizationResponse) => {
    setMemberNgo(ngo);
    setNgoMembers([]);
    try {
      const res = await vatasaraApi.calfcare.listNgoMemberships(ngo.id, {
        limit: 50,
        offset: 0,
      });
      setNgoMembers(res.items);
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.detail
          : t.calfcare.failedToLoadMembers
      );
    }
  };

  const handleAddNgoMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memberNgo || !memberUserId.trim()) return;
    try {
      await vatasaraApi.calfcare.addNgoMembership(memberNgo.id, {
        user_id: memberUserId.trim(),
        membership_role: memberRole,
      });
      toast.success(t.calfcare.memberAdded);
      setMemberUserId("");
      await openNgoMembers(memberNgo);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.calfcare.failedToAddMember
      );
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && calves.length === 0)
    return <LoadingState label={t.calfcare.loadingCalfcare} />;

  const verifiedNgos = ngos.filter((n) => n.verification_status === "verified");

  return (
    <div className="space-y-4">
      {errorMessage && (
        <ErrorState message={errorMessage} onRetry={() => void loadCalfCare()} />
      )}

      <Tabs defaultValue="calves">
        <TabsList>
          <TabsTrigger value="calves">{t.calfcare.myCalves} ({calves.length})</TabsTrigger>
          <TabsTrigger value="adoptions">
            {t.calfcare.adoptionQueue} ({adoptions.length})
          </TabsTrigger>
          <TabsTrigger value="ngos">
            {t.calfcare.ngoDirectory} ({ngos.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent
          value="calves"
          className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-3"
        >
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <HeartHandshake className="h-4 w-4 text-forest" />
                {t.calfcare.registerCalf}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {!canRegisterCalf ? (
                <PermissionNotice
                  requiredRole="owner, farmer, or veterinarian"
                  currentRole={selectedFarmRole}
                />
              ) : (
                <form onSubmit={handleRegisterCalf} className="space-y-2.5">
                  <div className="space-y-1">
                    <Label className="text-xs">{t.calfcare.motherAnimal}</Label>
                    <Select value={motherId} onValueChange={setMotherId}>
                      <SelectTrigger className="text-xs">
                        <SelectValue placeholder={t.calfcare.selectMother} />
                      </SelectTrigger>
                      <SelectContent>
                        {animals
                          .filter((a) => a.sex === "female")
                          .map((a) => (
                            <SelectItem key={a.id} value={a.id}>
                              {a.display_name ||
                                a.pashu_aadhaar_tag ||
                                a.id.slice(0, 8)}
                            </SelectItem>
                          ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">{t.calfcare.calfSex}</Label>
                    <Select
                      value={calfSex}
                      onValueChange={(v) => setCalfSex(v as typeof calfSex)}
                    >
                      <SelectTrigger className="text-xs">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="male">{t.calfcare.male}</SelectItem>
                        <SelectItem value="female">{t.calfcare.female}</SelectItem>
                        <SelectItem value="unknown">{t.calfcare.unknown}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">{t.calfcare.bornAt}</Label>
                    <Input
                      type="datetime-local"
                      required
                      value={bornAt}
                      onChange={(e) => setBornAt(e.target.value)}
                    />
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    className="w-full bg-forest text-white"
                    disabled={!motherId}
                  >
                    {t.calfcare.registerButton}
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white lg:col-span-2">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">{t.calfcare.registeredCalves}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {calves.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  {t.calfcare.noCalves}
                </p>
              ) : (
                calves.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-md border border-border p-3 text-xs flex justify-between items-center gap-2"
                  >
                    <div>
                      <p className="font-medium capitalize">
                        {c.sex === 'male' ? t.calfcare.male : c.sex === 'female' ? t.calfcare.female : t.calfcare.unknown} {t.calfcare.calf} · {t.calfcare.born}{" "}
                        {formatDate(c.born_at, language)}
                      </p>
                      <p className="text-muted-foreground">
                        {t.calfcare.registrationStatus}: {formatDynamicStatusLabel(c.registration_status, t)}
                      </p>
                    </div>
                    {isOwner && c.registration_status === "registered" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => void handleListAdoption(c.id)}
                      >
                        {t.calfcare.addToAdoptionQueue}
                      </Button>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="adoptions" className="pt-3">
          <Card className="border-border bg-white">
            <CardContent className="p-4 space-y-2">
              {adoptions.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  {t.calfcare.noAdoptions}
                </p>
              ) : (
                adoptions.map((a) => (
                  <div
                    key={a.id}
                    className="rounded-md border border-border p-3 text-xs flex flex-wrap justify-between items-center gap-2"
                  >
                    <div>
                      <p className="font-medium">
                        {t.calfcare.listedBy} {a.calf_id.slice(0, 8)} · {t.calfcare.adoptionListings}:{" "}
                        {a.listing_status.replace(/_/g, " ")}
                      </p>
                      <p className="text-muted-foreground">
                        {t.calfcare.survivalCheckStatus}:{" "}
                        {a.survival_check_status.replace(/_/g, " ")}
                        {a.claiming_ngo_id
                          ? ` · ${t.calfcare.ngo} ${a.claiming_ngo_id.slice(0, 8)}`
                          : ""}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Badge variant="outline">{a.listing_status}</Badge>
                      {a.listing_status === "listed" && verifiedNgos.length > 0 && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs"
                          onClick={() => setClaimTarget(a)}
                        >
                          {t.calfcare.claim}
                        </Button>
                      )}
                      {a.listing_status === "claimed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs"
                          onClick={() => setHandoverTarget(a)}
                        >
                          {t.calfcare.handover}
                        </Button>
                      )}
                      {a.listing_status === "handover_completed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs"
                          onClick={() => setSurvivalTarget(a)}
                        >
                          {t.calfcare.survival}
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent
          value="ngos"
          className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-3"
        >
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Building className="h-4 w-4 text-forest" />
                {t.calfcare.registerNgo}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleRegisterNgo} className="space-y-2.5">
                <Input
                  required
                  value={ngoName}
                  onChange={(e) => setNgoName(e.target.value)}
                  placeholder={t.calfcare.ngoOrgName}
                  className="text-xs"
                />
                <Input
                  value={ngoRegion}
                  onChange={(e) => setNgoRegion(e.target.value)}
                  placeholder={t.calfcare.region}
                  className="text-xs"
                />
                <Button
                  type="submit"
                  size="sm"
                  className="w-full bg-forest text-white"
                >
                  {t.calfcare.registerNgoButton}
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card className="border-border bg-white lg:col-span-2">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">{t.calfcare.ngoOrganizations}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {ngos.map((n) => (
                <div
                  key={n.id}
                  className="rounded-md border border-border p-3 text-xs flex flex-wrap justify-between items-center gap-2"
                >
                  <div>
                    <p className="font-medium">{n.name}</p>
                    <p className="text-muted-foreground">
                      {n.region || t.calfcare.regionNotRecorded}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">{formatDynamicStatusLabel(n.verification_status, t)}</Badge>
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs"
                      onClick={() => void openNgoMembers(n)}
                    >
                      <Users className="h-3.5 w-3.5 mr-1" />
                      {t.calfcare.viewMembers}
                    </Button>
                    {isPlatformAdmin && n.verification_status === "pending" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => void handleVerifyNgo(n.id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5 mr-1 text-forest" />{" "}
                        {t.calfcare.verifyNgo}
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Claim Adoption Dialog */}
      <Dialog
        open={claimTarget !== null}
        onOpenChange={(o) => {
          if (!o) setClaimTarget(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.calfcare.claimAdoption}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleClaimAdoption} className="space-y-3">
            <div className="space-y-1.5">
              <Label>{t.calfcare.verifiedNgoOrg}</Label>
              <Select value={claimNgoId} onValueChange={setClaimNgoId}>
                <SelectTrigger className="text-xs">
                  <SelectValue placeholder={t.calfcare.selectNgo} />
                </SelectTrigger>
                <SelectContent>
                  {verifiedNgos.map((n) => (
                    <SelectItem key={n.id} value={n.id}>
                      {n.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>{t.calfcare.notes}</Label>
              <Textarea
                value={claimNotes}
                onChange={(e) => setClaimNotes(e.target.value)}
                rows={2}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setClaimTarget(null)}
              >
                {t.calfcare.cancel}
              </Button>
              <Button
                type="submit"
                className="bg-forest text-white"
                disabled={!claimNgoId}
              >
                {t.calfcare.confirmClaim}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Handover Dialog */}
      <Dialog
        open={handoverTarget !== null}
        onOpenChange={(o) => {
          if (!o) setHandoverTarget(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.calfcare.recordHandover}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleRecordHandover} className="space-y-3">
            <div className="space-y-1.5">
              <Label>{t.calfcare.handoverNotes}</Label>
              <Textarea
                value={handoverNotes}
                onChange={(e) => setHandoverNotes(e.target.value)}
                rows={2}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setHandoverTarget(null)}
              >
                {t.calfcare.cancel}
              </Button>
              <Button type="submit" className="bg-forest text-white">
                {t.calfcare.confirmHandover}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Survival Check Dialog */}
      <Dialog
        open={survivalTarget !== null}
        onOpenChange={(o) => {
          if (!o) setSurvivalTarget(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.calfcare.recordSurvival}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleRecordSurvival} className="space-y-3">
            <div className="space-y-1.5">
              <Label>{t.calfcare.survivalStatus}</Label>
              <Select
                value={survivalStatus}
                onValueChange={(v) =>
                  setSurvivalStatus(v as typeof survivalStatus)
                }
              >
                <SelectTrigger className="text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="confirmed_alive">
                    {t.calfcare.confirmedAlive}
                  </SelectItem>
                  <SelectItem value="not_verified">{t.calfcare.notVerified}</SelectItem>
                  <SelectItem value="concern_flagged">
                    {t.calfcare.concernFlagged}
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>{t.calfcare.survivalNotes}</Label>
              <Textarea
                value={survivalNotes}
                onChange={(e) => setSurvivalNotes(e.target.value)}
                rows={2}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setSurvivalTarget(null)}
              >
                {t.calfcare.cancel}
              </Button>
              <Button type="submit" className="bg-forest text-white">
                {t.calfcare.confirmSurvival}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* NGO Memberships Dialog */}
      <Dialog
        open={memberNgo !== null}
        onOpenChange={(o) => {
          if (!o) setMemberNgo(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.calfcare.ngoMembers} — {memberNgo?.name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs">
            <form onSubmit={handleAddNgoMember} className="space-y-2 border-b border-border pb-3">
              <Input
                required
                value={memberUserId}
                onChange={(e) => setMemberUserId(e.target.value)}
                placeholder={t.calfcare.userId}
                className="text-xs font-mono"
              />
              <div className="flex gap-2">
                <Select
                  value={memberRole}
                  onValueChange={(v) => setMemberRole(v as typeof memberRole)}
                >
                  <SelectTrigger className="text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="ngo_staff">{t.calfcare.ngoStaff}</SelectItem>
                    <SelectItem value="ngo_admin">{t.calfcare.ngoAdmin}</SelectItem>
                  </SelectContent>
                </Select>
                <Button type="submit" size="sm" className="bg-forest text-white">
                  {t.calfcare.addButton}
                </Button>
              </div>
            </form>
            {ngoMembers.length === 0 ? (
              <p className="text-muted-foreground">
                {t.calfcare.noMembers}
              </p>
            ) : (
              ngoMembers.map((m) => (
                <div
                  key={m.id}
                  className="flex justify-between rounded border border-border px-2.5 py-1.5"
                >
                  <span className="font-mono text-[11px]">{m.user_id}</span>
                  <Badge variant="outline">{formatRoleLabel(m.membership_role, t)}</Badge>
                </div>
              ))
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
