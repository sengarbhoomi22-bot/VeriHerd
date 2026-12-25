"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight, Menu, ShieldCheck, UserCircle, LogOut, Building2 } from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { getRouteMeta } from "@/components/layout/route-meta";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const pathname = usePathname();
  const meta = getRouteMeta(pathname);
  const {
    user,
    farmMemberships,
    selectedFarmId,
    selectedFarmRole,
    isPlatformAdmin,
    selectFarm,
    signOut,
  } = useAuth();

  return (
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border bg-white px-4 sm:px-6 no-print">
      <div className="flex items-center gap-3 min-w-0">
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden shrink-0"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </Button>

        <div className="min-w-0">
          <div className="hidden sm:flex items-center gap-1 text-[11px] text-muted-foreground leading-none mb-1">
            {meta.breadcrumbs.map((crumb, idx) => (
              <React.Fragment key={`${crumb.label}-${idx}`}>
                {idx > 0 && <ChevronRight className="h-3 w-3 opacity-60" />}
                {crumb.href ? (
                  <Link href={crumb.href} className="hover:text-forest transition-colors truncate">
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="truncate font-medium text-charcoal/80">{crumb.label}</span>
                )}
              </React.Fragment>
            ))}
          </div>
          <h1 className="text-[15px] font-semibold tracking-tight text-charcoal truncate leading-tight">
            {meta.title}
          </h1>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        {farmMemberships.length > 0 ? (
          <div className="flex items-center gap-1.5">
            <Building2 className="h-4 w-4 text-forest hidden sm:block shrink-0" />
            <Select
              value={selectedFarmId ?? undefined}
              onValueChange={(val) => selectFarm(val)}
            >
              <SelectTrigger
                className="h-8 w-[170px] sm:w-[220px] rounded-md border-border bg-warm text-xs font-medium"
                aria-label="Select active farm"
              >
                <SelectValue placeholder="Select farm" />
              </SelectTrigger>
              <SelectContent>
                {farmMemberships.map((m) => (
                  <SelectItem key={m.farm_id} value={m.farm_id}>
                    {m.farm_name} ({m.membership_role})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ) : (
          <span className="hidden sm:inline-block rounded-md border border-border bg-muted px-2.5 py-1 text-[11px] text-muted-foreground">
            No farm membership
          </span>
        )}

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="outline"
              size="sm"
              className="h-8 gap-2 rounded-md border-border bg-white px-2.5 text-xs font-medium"
            >
              <UserCircle className="h-4 w-4 text-forest" />
              <span className="hidden sm:inline max-w-[130px] truncate">
                {user?.full_name || user?.email || "Account"}
              </span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-60">
            <DropdownMenuLabel className="font-normal">
              <div className="text-xs font-semibold text-charcoal truncate">
                {user?.full_name || "VeriHerd User"}
              </div>
              <div className="text-[11px] text-muted-foreground truncate">
                {user?.email || user?.id}
              </div>
              <div className="mt-1 flex flex-wrap gap-1">
                {selectedFarmRole && (
                  <span className="inline-flex items-center gap-1 rounded bg-sage-soft px-1.5 py-0.5 text-[10px] font-medium text-deep-green">
                    <ShieldCheck className="h-3 w-3" />
                    {selectedFarmRole}
                  </span>
                )}
                {isPlatformAdmin && (
                  <span className="inline-flex items-center rounded bg-mustard-soft px-1.5 py-0.5 text-[10px] font-medium text-amber-muted">
                    platform_admin
                  </span>
                )}
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings">Farm & Account Settings</Link>
            </DropdownMenuItem>
            <DropdownMenuItem onClick={signOut} className="text-red-muted">
              <LogOut className="h-3.5 w-3.5 mr-2" />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
