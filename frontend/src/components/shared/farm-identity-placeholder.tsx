"use client";

import * as React from "react";
import { Building2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTranslations } from "@/i18n";

interface FarmIdentityPlaceholderProps {
  farmName?: string | null;
  roleLabel?: string | null;
  className?: string;
}

/**
 * Neutral farm/cow identity block matching design_new.md §4.2 and §4.6.
 * Renders only verified farm membership metadata (never invented statistics
 * or fake photos). Replace with real farm photography when supported by backend.
 */
export function FarmIdentityPlaceholder({
  farmName,
  roleLabel,
  className,
}: FarmIdentityPlaceholderProps) {
  const t = useTranslations();

  const formatRoleLabel = (role: string) => {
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
        return role;
    }
  };

  return (
    <div
      className={cn(
        "rounded-sm border-2 border-ink/75 bg-surface p-3 text-ink",
        className
      )}
    >
      <div
        className="flex aspect-[16/9] w-full flex-col items-center justify-center rounded-sm border border-dashed border-rule-strong bg-canvas text-muted-foreground"
        aria-hidden="true"
      >
        <Building2 className="h-6 w-6 text-header/70 mb-1" />
        <span className="text-[11px] font-semibold uppercase tracking-wide">
          {t.header.farmIdentity}
        </span>
      </div>
      <div className="mt-2.5 min-w-0 space-y-0.5">
        <p className="font-display text-[15px] font-bold leading-snug text-ink truncate">
          {farmName || t.header.noFarmSelected}
        </p>
        {roleLabel && (
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground truncate">
            {t.header.rolePrefix} {formatRoleLabel(roleLabel)}
          </p>
        )}
      </div>
    </div>
  );
}
