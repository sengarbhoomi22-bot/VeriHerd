"use client";

import React, { useCallback, useEffect, useState } from "react";
import { HeartHandshake, Building, CheckCircle2, Users } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { veriherdApi } from "@/services/veriherd-api";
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
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
          veriherdApi.calfcare.listFarmCalves(
            selectedFarmId,
            { limit: 50, offset: 0 },
            signal
          ),
          veriherdApi.animals.listForFarm(
            selectedFarmId,
            { limit: 100, offset: 0 },
            signal
          ),
          veriherdApi.calfcare.listAdoptions({ limit: 50, offset: 0 }, signal),
          veriherdApi.calfcare.listNgos({ limit: 50, offset: 0 }, signal),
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
            ? err.detail
            : "Failed to load Calf Care records."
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
      await veriherdApi.calfcare.registerCalf(selectedFarmId, {
        mother_animal_id: motherId,
        sex: calfSex,
        born_at: new Date(bornAt).toISOString(),
      });
      toast.success("Calf registered");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to register calf."
      );
    }
  };

  const handleListAdoption = async (calfId: string) => {
    try {
      await veriherdApi.calfcare.listCalfForAdoption(calfId, {});
      toast.success("Calf listed for NGO adoption");
      await loadCalfCare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to list calf.");
    }
  };

  const handleClaimAdoption = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!claimTarget || !claimNgoId) return;
    try {
      await veriherdApi.calfcare.claimAdoption(claimTarget.id, {
        ngo_organization_id: claimNgoId,
        version: claimTarget.version,
        transport_notes: claimNotes.trim() || null,
      });
      toast.success("Adoption claimed by verified NGO");
      setClaimTarget(null);
      setClaimNotes("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to claim adoption."
      );
    }
  };

  const handleRecordHandover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!handoverTarget) return;
    try {
      await veriherdApi.calfcare.recordHandover(handoverTarget.id, {
        version: handoverTarget.version,
        handover_at: new Date().toISOString(),
        transport_notes: handoverNotes.trim() || null,
      });
      toast.success("Calf handover recorded");
      setHandoverTarget(null);
      setHandoverNotes("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to record handover."
      );
    }
  };

  const handleRecordSurvival = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!survivalTarget) return;
    try {
      await veriherdApi.calfcare.recordSurvivalCheck(survivalTarget.id, {
        version: survivalTarget.version,
        survival_check_status: survivalStatus,
        survival_checked_at: new Date().toISOString(),
        survival_notes: survivalNotes.trim() || null,
      });
      toast.success("Survival check recorded");
      setSurvivalTarget(null);
      setSurvivalNotes("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to record survival check."
      );
    }
  };

  const handleRegisterNgo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ngoName.trim()) return;
    try {
      await veriherdApi.calfcare.registerNgo({
        name: ngoName.trim(),
        region: ngoRegion.trim() || null,
      });
      toast.success("NGO registered (pending platform_admin verification)");
      setNgoName("");
      setNgoRegion("");
      await loadCalfCare();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to register NGO."
      );
    }
  };

  const handleVerifyNgo = async (ngoId: string) => {
    try {
      await veriherdApi.calfcare.verifyNgo(ngoId, {
        verification_status: "verified",
      });
      toast.success("NGO verified");
      await loadCalfCare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to verify NGO.");
    }
  };

  const openNgoMembers = async (ngo: NgoOrganizationResponse) => {
    setMemberNgo(ngo);
    setNgoMembers([]);
    try {
      const res = await veriherdApi.calfcare.listNgoMemberships(ngo.id, {
        limit: 50,
        offset: 0,
      });
      setNgoMembers(res.items);
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.detail
          : "Unable to load NGO memberships."
      );
    }
  };

  const handleAddNgoMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memberNgo || !memberUserId.trim()) return;
    try {
      await veriherdApi.calfcare.addNgoMembership(memberNgo.id, {
        user_id: memberUserId.trim(),
        membership_role: memberRole,
      });
      toast.success("NGO membership added");
      setMemberUserId("");
      await openNgoMembers(memberNgo);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to add NGO membership."
      );
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && calves.length === 0)
    return <LoadingState label="Loading Calf Care & NGO workflows..." />;

  const verifiedNgos = ngos.filter((n) => n.verification_status === "verified");

  return (
    <div className="space-y-4">
      {error && (
        <ErrorState message={error} onRetry={() => void loadCalfCare()} />
      )}

      <Tabs defaultValue="calves">
        <TabsList>
          <TabsTrigger value="calves">Farm Calves ({calves.length})</TabsTrigger>
          <TabsTrigger value="adoptions">
            Adoptions ({adoptions.length})
          </TabsTrigger>
          <TabsTrigger value="ngos">
            NGO Organizations ({ngos.length})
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
                Register Calf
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
                    <Label className="text-xs">Mother Animal *</Label>
                    <Select value={motherId} onValueChange={setMotherId}>
                      <SelectTrigger className="text-xs">
                        <SelectValue placeholder="Select dam" />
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
                    <Label className="text-xs">Sex *</Label>
                    <Select
                      value={calfSex}
                      onValueChange={(v) => setCalfSex(v as typeof calfSex)}
                    >
                      <SelectTrigger className="text-xs">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="male">Male</SelectItem>
                        <SelectItem value="female">Female</SelectItem>
                        <SelectItem value="unknown">Unknown</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">Born At *</Label>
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
                    Register Calf
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white lg:col-span-2">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Registered Calves</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {calves.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No calves recorded for this farm.
                </p>
              ) : (
                calves.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-md border border-border p-3 text-xs flex justify-between items-center gap-2"
                  >
                    <div>
                      <p className="font-medium capitalize">
                        {c.sex} calf · Born{" "}
                        {new Date(c.born_at).toLocaleDateString()}
                      </p>
                      <p className="text-muted-foreground">
                        Status: {c.registration_status.replace(/_/g, " ")}
                      </p>
                    </div>
                    {isOwner && c.registration_status === "registered" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => void handleListAdoption(c.id)}
                      >
                        List for Adoption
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
                  No visible adoption records.
                </p>
              ) : (
                adoptions.map((a) => (
                  <div
                    key={a.id}
                    className="rounded-md border border-border p-3 text-xs flex flex-wrap justify-between items-center gap-2"
                  >
                    <div>
                      <p className="font-medium">
                        Calf {a.calf_id.slice(0, 8)} · Listing:{" "}
                        {a.listing_status.replace(/_/g, " ")}
                      </p>
                      <p className="text-muted-foreground">
                        Survival check:{" "}
                        {a.survival_check_status.replace(/_/g, " ")}
                        {a.claiming_ngo_id
                          ? ` · NGO ${a.claiming_ngo_id.slice(0, 8)}`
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
                          Claim (NGO)
                        </Button>
                      )}
                      {a.listing_status === "claimed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs"
                          onClick={() => setHandoverTarget(a)}
                        >
                          Record Handover
                        </Button>
                      )}
                      {a.listing_status === "handover_completed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs"
                          onClick={() => setSurvivalTarget(a)}
                        >
                          Record Survival Check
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
                Register NGO Organization
              </CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleRegisterNgo} className="space-y-2.5">
                <Input
                  required
                  value={ngoName}
                  onChange={(e) => setNgoName(e.target.value)}
                  placeholder="NGO name"
                  className="text-xs"
                />
                <Input
                  value={ngoRegion}
                  onChange={(e) => setNgoRegion(e.target.value)}
                  placeholder="Region / District"
                  className="text-xs"
                />
                <Button
                  type="submit"
                  size="sm"
                  className="w-full bg-forest text-white"
                >
                  Register NGO
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card className="border-border bg-white lg:col-span-2">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Registered NGOs</CardTitle>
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
                      {n.region || "Region not recorded"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">{n.verification_status}</Badge>
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs"
                      onClick={() => void openNgoMembers(n)}
                    >
                      <Users className="h-3.5 w-3.5 mr-1" />
                      Members
                    </Button>
                    {isPlatformAdmin && n.verification_status === "pending" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => void handleVerifyNgo(n.id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5 mr-1 text-forest" />{" "}
                        Verify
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
            <DialogTitle>Claim Calf Adoption (Verified NGO)</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleClaimAdoption} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Verified NGO Organization *</Label>
              <Select value={claimNgoId} onValueChange={setClaimNgoId}>
                <SelectTrigger className="text-xs">
                  <SelectValue placeholder="Select verified NGO" />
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
              <Label>Transport Notes</Label>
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
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-forest text-white"
                disabled={!claimNgoId}
              >
                Claim Adoption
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
            <DialogTitle>Record Calf Handover</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleRecordHandover} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Handover / Transport Notes</Label>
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
                Cancel
              </Button>
              <Button type="submit" className="bg-forest text-white">
                Confirm Handover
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
            <DialogTitle>Record Calf Survival Check</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleRecordSurvival} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Survival Status *</Label>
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
                    Confirmed Alive
                  </SelectItem>
                  <SelectItem value="not_verified">Not Verified</SelectItem>
                  <SelectItem value="concern_flagged">
                    Concern Flagged
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Survival Notes</Label>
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
                Cancel
              </Button>
              <Button type="submit" className="bg-forest text-white">
                Save Survival Check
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
            <DialogTitle>NGO Memberships — {memberNgo?.name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs">
            <form onSubmit={handleAddNgoMember} className="space-y-2 border-b border-border pb-3">
              <Input
                required
                value={memberUserId}
                onChange={(e) => setMemberUserId(e.target.value)}
                placeholder="User UUID"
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
                    <SelectItem value="ngo_staff">ngo_staff</SelectItem>
                    <SelectItem value="ngo_admin">ngo_admin</SelectItem>
                  </SelectContent>
                </Select>
                <Button type="submit" size="sm" className="bg-forest text-white">
                  Add Member
                </Button>
              </div>
            </form>
            {ngoMembers.length === 0 ? (
              <p className="text-muted-foreground">
                No memberships visible (requires ngo_admin/member or platform_admin).
              </p>
            ) : (
              ngoMembers.map((m) => (
                <div
                  key={m.id}
                  className="flex justify-between rounded border border-border px-2.5 py-1.5"
                >
                  <span className="font-mono text-[11px]">{m.user_id}</span>
                  <Badge variant="outline">{m.membership_role}</Badge>
                </div>
              ))
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
