"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronRight,
  Menu,
  ShieldCheck,
  UserCircle,
  LogOut,
  Building2,
} from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { useTranslations } from "@/contexts/language-context";
import { formatRoleLabel } from "@/i18n";
import { BRAND } from "@/lib/brand";
import { getRouteMeta } from "@/components/layout/route-meta";
import { LanguageSelector } from "@/components/layout/language-selector";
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
  onToggleDesktopSidebar: () => void;
  sidebarCollapsed: boolean;
}

export function Topbar({
  onOpenMobileMenu,
  onToggleDesktopSidebar,
  sidebarCollapsed,
}: TopbarProps) {
  const pathname = usePathname();
  const t = useTranslations();
  const meta = getRouteMeta(pathname, t);
  const {
    user,
    farmMemberships,
    selectedFarmId,
    selectedFarmMembership,
    selectedFarmRole,
    isPlatformAdmin,
    selectFarm,
    signOut,
  } = useAuth();

  const headerTitle = selectedFarmMembership?.farm_name || BRAND.name;

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between gap-3 border-b-2 border-ink bg-header px-3 sm:px-5 text-surface no-print">
      <div className="flex items-center gap-3 min-w-0">
        {/* Mobile drawer trigger */}
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label={t.header.openMenu}
          className="inline-flex lg:hidden h-11 w-11 shrink-0 items-center justify-center rounded-sm border-2 border-surface/70 bg-deep-green/60 text-surface transition-colors hover:bg-deep-green focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-gold cursor-pointer"
        >
          <Menu className="h-5 w-5" aria-hidden="true" />
        </button>

        {/* Desktop sidebar collapse/expand trigger */}
        <button
          type="button"
          onClick={onToggleDesktopSidebar}
          aria-label={sidebarCollapsed ? t.header.expandSidebar : t.header.collapseSidebar}
          aria-expanded={!sidebarCollapsed}
          className="hidden lg:inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-sm border-2 border-surface/65 bg-deep-green/60 text-surface transition-colors hover:bg-deep-green focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-gold cursor-pointer"
        >
          <Menu className="h-5 w-5" aria-hidden="true" />
        </button>

        <div className="min-w-0">
          <div className="font-display text-lg sm:text-[22px] font-extrabold leading-tight tracking-tight text-surface truncate">
            {headerTitle}
          </div>
          <nav
            aria-label={t.header.breadcrumb}
            className="hidden md:flex items-center gap-1 text-[11px] font-medium text-[#DCE8D2] leading-none mt-0.5"
          >
            {meta.breadcrumbs.map((crumb, idx) => (
              <React.Fragment key={`${crumb.label}-${idx}`}>
                {idx > 0 && <ChevronRight className="h-3 w-3 opacity-75" aria-hidden="true" />}
                {crumb.href ? (
                  <Link
                    href={crumb.href}
                    className="hover:text-accent-gold transition-colors truncate focus-visible:outline-none focus-visible:underline"
                  >
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="truncate font-semibold text-surface/95">
                    {crumb.label}
                  </span>
                )}
              </React.Fragment>
            ))}
          </nav>
        </div>
      </div>

      <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
        {/* Language Selector */}
        <LanguageSelector />

        {farmMemberships.length > 0 ? (
          <div className="flex items-center gap-1.5">
            <Building2 className="h-4 w-4 text-[#DCE8D2] hidden sm:block shrink-0" aria-hidden="true" />
            <Select
              value={selectedFarmId ?? undefined}
              onValueChange={(val) => selectFarm(val)}
            >
              <SelectTrigger
                className="h-10 w-[148px] sm:w-[228px] rounded-sm border-2 border-surface/65 bg-deep-green text-xs font-semibold text-surface hover:bg-[#1E3D2A] focus:ring-accent-gold focus:border-accent-gold [&>svg]:text-surface [&>svg]:opacity-90"
                aria-label={t.header.selectFarm}
              >
                <SelectValue placeholder={t.header.switchFarm} />
              </SelectTrigger>
              <SelectContent>
                {farmMemberships.map((m) => (
                  <SelectItem key={m.farm_id} value={m.farm_id}>
                    {m.farm_name} ({formatRoleLabel(m.membership_role, t)})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ) : (
          <span className="hidden sm:inline-block rounded-sm border border-surface/50 bg-deep-green px-2.5 py-1.5 text-[11px] font-semibold text-[#DCE8D2]">
            {t.header.noFarmMembership}
          </span>
        )}

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              aria-label={t.auth.accountMenu}
              className="inline-flex h-10 items-center gap-2 rounded-sm border-2 border-surface/65 bg-deep-green px-2.5 sm:px-3 text-xs font-semibold text-surface transition-colors hover:bg-[#1E3D2A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-gold cursor-pointer"
            >
              <UserCircle className="h-4 w-4 text-accent-gold shrink-0" aria-hidden="true" />
              <span className="hidden sm:inline max-w-[130px] truncate">
                {user?.full_name || user?.email || t.header.account}
              </span>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuLabel className="font-normal">
              <div className="font-display text-sm font-bold text-ink truncate">
                {user?.full_name || `${BRAND.name} User`}
              </div>
              <div className="text-[11px] text-muted-foreground truncate mt-0.5">
                {user?.email || user?.id}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {selectedFarmRole && (
                  <span className="inline-flex items-center gap-1 rounded-sm border border-[#9AB58E] bg-success px-1.5 py-0.5 text-[10px] font-bold uppercase text-success-ink">
                    <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                    {selectedFarmRole}
                  </span>
                )}
                {isPlatformAdmin && (
                  <span className="inline-flex items-center rounded-sm border border-ink bg-accent-gold px-1.5 py-0.5 text-[10px] font-bold uppercase text-ink">
                    {t.header.platformAdmin}
                  </span>
                )}
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings">{t.auth.settings}</Link>
            </DropdownMenuItem>
            <DropdownMenuItem onClick={signOut} className="text-urgent focus:bg-red-soft focus:text-[#6D1E14]">
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              {t.auth.signOut}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
