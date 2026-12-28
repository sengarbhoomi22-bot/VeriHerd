"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Building2, Plus, UserCheck, Save, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type { FarmMembershipResponse, FarmResponse } from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ErrorState, PermissionNotice } from "@/components/shared/state-views";
import { formatNumber, useLanguage, useTranslations } from "@/i18n";

export default function SettingsPage() {
  const t = useTranslations();
  const { language } = useLanguage();
  const {
    user,
    selectedFarmId,
    selectedFarmRole,
    isPlatformAdmin,
    isDemoMode,
    refreshMe,
    selectFarm,
  } = useAuth();

  const [farm, setFarm] = useState<FarmResponse | null>(null);
  const [memberships, setMemberships] = useState<FarmMembershipResponse[]>([]);
  const [apiErrorDetail, setApiErrorDetail] = useState<string | null>(null);
  const [hasLoadError, setHasLoadError] = useState(false);

  const error =
    apiErrorDetail ?? (hasLoadError ? t.settings.failedToLoadSettings : null);

  const formatHousingType = (value: "tied" | "loose" | "mixed" | "unknown") => {
    switch (value) {
      case "loose":
        return t.settings.housingLoose;
      case "tied":
        return t.settings.housingTied;
      case "mixed":
        return t.settings.housingMixed;
      case "unknown":
        return t.settings.housingUnknown;
      default:
        return value;
    }
  };

  const formatRole = (role: string | null | undefined) => {
    switch (role) {
      case "owner":
        return t.settings.roleOwner;
      case "farmer":
        return t.settings.roleFarmer;
      case "veterinarian":
        return t.settings.roleVeterinarian;
      case "inspector":
        return t.settings.roleInspector;
      case "viewer":
        return t.settings.roleViewer;
      case "standard":
        return t.settings.roleStandard;
      case "platform_admin":
        return t.settings.rolePlatformAdmin;
      default:
        return role ?? null;
    }
  };

  const formatMembershipStatus = (
    status: FarmMembershipResponse["status"] | "active" | "suspended" | "revoked"
  ) => {
    switch (status) {
      case "active":
        return t.settings.statusActive;
      case "suspended":
        return t.settings.statusSuspended;
      case "revoked":
        return t.settings.statusRevoked;
      default:
        return status;
    }
  };

  // Create new farm
  const [newFarmName, setNewFarmName] = useState("");
  const [newFarmRegion, setNewFarmRegion] = useState("");
  const [housingType, setHousingType] = useState<
    "tied" | "loose" | "mixed" | "unknown"
  >("loose");

  // M-5: Edit selected farm (owner only)
  const [editName, setEditName] = useState("");
  const [editRegion, setEditRegion] = useState("");
  const [editAddress, setEditAddress] = useState("");
  const [editHousing, setEditHousing] = useState<
    "tied" | "loose" | "mixed" | "unknown"
  >("loose");

  // M-5: Add farm membership (owner or platform_admin)
  const [memberUserId, setMemberUserId] = useState("");
  const [memberRole, setMemberRole] = useState<
    "owner" | "farmer" | "veterinarian" | "inspector" | "viewer"
  >("farmer");

  const isOwner = selectedFarmRole === "owner";
  const canManageMemberships = isOwner || isPlatformAdmin;

  const loadFarmDetails = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedFarmId) {
        setFarm(null);
        setMemberships([]);
        return;
      }
      setApiErrorDetail(null);
      setHasLoadError(false);
      try {
        const f = await vatasaraApi.farms.get(selectedFarmId, signal);
        if (signal?.aborted) return;
        setFarm(f);
        setEditName(f.name);
        setEditRegion(f.region ?? "");
        setEditAddress(f.address_text ?? "");
        setEditHousing(f.housing_type);
        if (canManageMemberships) {
          const m = await vatasaraApi.farms.listMemberships(
            selectedFarmId,
            { limit: 50, offset: 0 },
            signal
          );
          if (!signal?.aborted) setMemberships(m.items);
        } else {
          setMemberships([]);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (err instanceof ApiError) {
          setApiErrorDetail(err.detail);
        } else {
          setHasLoadError(true);
        }
      }
    },
    [canManageMemberships, selectedFarmId]
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadFarmDetails(ac.signal);
    return () => ac.abort();
  }, [loadFarmDetails]);

  const handleCreateFarm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFarmName.trim()) return;
    try {
      const created = await vatasaraApi.farms.create({
        name: newFarmName.trim(),
        region: newFarmRegion.trim() || null,
        housing_type: housingType,
      });
      toast.success(
        `${t.settings.farmCreatedPrefix} "${created.name}" ${t.settings.farmCreatedSuffix}`
      );
      setNewFarmName("");
      setNewFarmRegion("");
      await refreshMe();
      selectFarm(created.id);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.settings.failedToCreateFarm
      );
    }
  };

  const handleUpdateFarm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !editName.trim()) return;
    try {
      await vatasaraApi.farms.update(selectedFarmId, {
        name: editName.trim(),
        region: editRegion.trim() || null,
        address_text: editAddress.trim() || null,
        housing_type: editHousing,
      });
      toast.success(t.settings.farmUpdatedSuccess);
      await refreshMe();
      await loadFarmDetails();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.settings.failedToUpdateFarm
      );
    }
  };

  const handleAddMembership = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !memberUserId.trim()) return;
    try {
      await vatasaraApi.farms.createMembership(selectedFarmId, {
        user_id: memberUserId.trim(),
        membership_role: memberRole,
        status: "active",
      });
      toast.success(t.settings.membershipCreatedSuccess);
      setMemberUserId("");
      await loadFarmDetails();
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.detail
          : t.settings.failedToCreateMembership
      );
    }
  };

  const handleUpdateMembershipStatus = async (
    m: FarmMembershipResponse,
    newStatus: "active" | "suspended" | "revoked"
  ) => {
    if (!selectedFarmId) return;
    try {
      await vatasaraApi.farms.updateMembership(selectedFarmId, m.id, {
        status: newStatus,
      });
      toast.success(
        `${t.settings.membershipUpdatedPrefix} ${formatMembershipStatus(newStatus)}`
      );
      await loadFarmDetails();
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.detail
          : t.settings.failedToUpdateMembership
      );
    }
  };

  return (
    <div className="space-y-4">
      {error && (
        <ErrorState message={error} onRetry={() => void loadFarmDetails()} />
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-forest" aria-hidden="true" />
              {t.settings.userProfileTitle}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs space-y-1.5">
            <p>
              <span className="text-muted-foreground">{t.settings.nameLabel}</span>{" "}
              {user?.full_name || t.settings.notRecorded}
            </p>
            <p>
              <span className="text-muted-foreground">{t.settings.emailLabel}</span>{" "}
              {user?.email || t.settings.notRecorded}
            </p>
            <p>
              <span className="text-muted-foreground">
                {t.settings.platformRoleLabel}
              </span>{" "}
              {formatRole(user?.platform_role || "standard")}
            </p>
            <p className="font-mono text-[11px] text-muted-foreground">
              {t.settings.userIdLabel} {user?.id}
            </p>
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Plus className="h-4 w-4 text-forest" aria-hidden="true" />
              {t.settings.registerFarmTitle}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isDemoMode ? (
              <PermissionNotice
                requiredRole={t.settings.demoModeRequiredRole}
                currentRole={formatRole(selectedFarmRole)}
              />
            ) : (
            <form onSubmit={handleCreateFarm} className="space-y-2.5 text-xs">
              <div className="space-y-1">
                <Label className="text-xs">{t.settings.farmNameLabel}</Label>
                <Input
                  required
                  value={newFarmName}
                  onChange={(e) => setNewFarmName(e.target.value)}
                  placeholder={t.settings.farmNamePlaceholder}
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Input
                  value={newFarmRegion}
                  onChange={(e) => setNewFarmRegion(e.target.value)}
                  placeholder={t.settings.regionDistrictPlaceholder}
                />
                <Select
                  value={housingType}
                  onValueChange={(v) =>
                    setHousingType(v as typeof housingType)
                  }
                >
                  <SelectTrigger className="text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="loose">{t.settings.housingLoose}</SelectItem>
                    <SelectItem value="tied">{t.settings.housingTied}</SelectItem>
                    <SelectItem value="mixed">{t.settings.housingMixed}</SelectItem>
                    <SelectItem value="unknown">{t.settings.housingUnknown}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <Button type="submit" size="sm" className="bg-forest text-white">
                {t.settings.createFarmButton}
              </Button>
            </form>
            )}
          </CardContent>
        </Card>
      </div>

      {farm && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Building2 className="h-4 w-4 text-forest" aria-hidden="true" />
                {t.settings.selectedFarmLabel} {farm.name}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {!isOwner ? (
                <>
                  <p className="text-muted-foreground">
                    {t.settings.regionLabel}: {farm.region || t.settings.notRecorded} ·{" "}
                    {t.settings.housingLabel}: {formatHousingType(farm.housing_type)} ·{" "}
                    {t.settings.activeLabel}:{" "}
                    {farm.is_active ? t.settings.yes : t.settings.no}
                  </p>
                  <PermissionNotice
                    requiredRole={t.settings.roleOwner}
                    currentRole={formatRole(selectedFarmRole)}
                  />
                </>
              ) : (
                <form onSubmit={handleUpdateFarm} className="space-y-2.5">
                  <div className="space-y-1">
                    <Label className="text-xs">{t.settings.farmNameLabel}</Label>
                    <Input
                      required
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div className="space-y-1">
                      <Label className="text-xs">{t.settings.regionLabel}</Label>
                      <Input
                        value={editRegion}
                        onChange={(e) => setEditRegion(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">{t.settings.housingTypeLabel}</Label>
                      <Select
                        value={editHousing}
                        onValueChange={(v) =>
                          setEditHousing(v as typeof editHousing)
                        }
                      >
                        <SelectTrigger className="text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="loose">{t.settings.housingLoose}</SelectItem>
                          <SelectItem value="tied">{t.settings.housingTied}</SelectItem>
                          <SelectItem value="mixed">{t.settings.housingMixed}</SelectItem>
                          <SelectItem value="unknown">{t.settings.housingUnknown}</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">{t.settings.addressLabel}</Label>
                    <Input
                      value={editAddress}
                      onChange={(e) => setEditAddress(e.target.value)}
                    />
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    className="bg-forest text-white"
                  >
                    <Save className="h-3.5 w-3.5 mr-1.5" aria-hidden="true" />{" "}
                    {t.settings.saveFarmSettingsButton}
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <UserPlus className="h-4 w-4 text-forest" aria-hidden="true" />
                {t.settings.farmMembershipsTitle} ({formatNumber(memberships.length, language)})
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {!canManageMemberships ? (
                <PermissionNotice
                  requiredRole={t.settings.ownerOrAdminRequiredRole}
                  currentRole={formatRole(selectedFarmRole)}
                />
              ) : (
                <>
                  <form
                    onSubmit={handleAddMembership}
                    className="space-y-2 border-b border-border pb-3"
                  >
                    <Input
                      required
                      value={memberUserId}
                      onChange={(e) => setMemberUserId(e.target.value)}
                      placeholder={t.settings.userUuidPlaceholder}
                      className="font-mono text-xs"
                    />
                    <div className="flex gap-2">
                      <Select
                        value={memberRole}
                        onValueChange={(v) =>
                          setMemberRole(v as typeof memberRole)
                        }
                      >
                        <SelectTrigger className="text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="farmer">{t.settings.roleFarmer}</SelectItem>
                          <SelectItem value="owner">{t.settings.roleOwner}</SelectItem>
                          <SelectItem value="viewer">{t.settings.roleViewer}</SelectItem>
                          {isPlatformAdmin && (
                            <>
                              <SelectItem value="veterinarian">
                                {t.settings.roleVeterinarian}
                              </SelectItem>
                              <SelectItem value="inspector">
                                {t.settings.roleInspector}
                              </SelectItem>
                            </>
                          )}
                        </SelectContent>
                      </Select>
                      <Button
                        type="submit"
                        size="sm"
                        className="bg-forest text-white shrink-0"
                      >
                        {t.settings.addMemberButton}
                      </Button>
                    </div>
                  </form>

                  <div className="space-y-1.5">
                    {memberships.map((m) => (
                      <div
                        key={m.id}
                        className="flex flex-wrap justify-between items-center gap-2 rounded border border-border px-3 py-1.5"
                      >
                        <span className="font-mono text-[11px]">
                          {m.user_id}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <Badge variant="outline">
                            {formatRole(m.membership_role)}
                          </Badge>
                          <Badge variant="outline">
                            {formatMembershipStatus(m.status)}
                          </Badge>
                          {m.status === "active" ? (
                            <Button
                              size="sm"
                              variant="outline"
                              className="h-6 text-[10px] text-red-muted"
                              onClick={() =>
                                void handleUpdateMembershipStatus(m, "suspended")
                              }
                            >
                              {t.settings.suspendButton}
                            </Button>
                          ) : (
                            <Button
                              size="sm"
                              variant="outline"
                              className="h-6 text-[10px]"
                              onClick={() =>
                                void handleUpdateMembershipStatus(m, "active")
                              }
                            >
                              {t.settings.activateButton}
                            </Button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
