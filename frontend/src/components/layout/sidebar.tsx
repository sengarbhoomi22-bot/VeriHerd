"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  CalendarCheck,
  PawPrint,
  ShieldCheck,
  HeartPulse,
  Stethoscope,
  HeartHandshake,
  Video,
  QrCode,
  FileBarChart2,
  Settings,
  LogOut,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/auth-context";
import { useTranslations } from "@/contexts/language-context";
import { FarmIdentityPlaceholder } from "@/components/shared/farm-identity-placeholder";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

import type { TranslationKeys } from "@/i18n/types";

interface NavItem {
  labelKey: keyof TranslationKeys["nav"];
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  collapsed,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const { selectedFarmMembership, selectedFarmRole, signOut } = useAuth();
  const t = useTranslations();

  const DAILY_NAV_ITEMS: NavItem[] = [
    { labelKey: "today", href: "/dashboard", icon: CalendarCheck },
    { labelKey: "welfare", href: "/welfare", icon: ShieldCheck },
    { labelKey: "breeding", href: "/reproductive-care", icon: HeartPulse },
    { labelKey: "calfCare", href: "/calfcare", icon: HeartHandshake },
  ];

  const OPS_NAV_ITEMS: NavItem[] = [
    { labelKey: "animals", href: "/animals", icon: PawPrint },
    { labelKey: "recovery", href: "/recovery", icon: Stethoscope },
    { labelKey: "smartShed", href: "/smart-shed", icon: Video },
    { labelKey: "traceability", href: "/traceability", icon: QrCode },
    { labelKey: "reports", href: "/reports", icon: FileBarChart2 },
  ];

  useEffect(() => {
    if (!mobileOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseMobile();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [mobileOpen, onCloseMobile]);

  const isActive = (href: string) =>
    pathname === href ||
    (href === "/recovery" && pathname === "/alerts") ||
    (href !== "/dashboard" && pathname.startsWith(`${href}/`));

  const renderBrand = (isMobile = false) => (
    <div
      className={cn(
        "flex h-16 shrink-0 items-center border-b-2 border-ink bg-header text-surface",
        collapsed && !isMobile ? "justify-center px-2" : "justify-between px-4"
      )}
    >
      <Link
        href="/dashboard"
        onClick={isMobile ? onCloseMobile : undefined}
        aria-label={collapsed && !isMobile ? t.brand.name : undefined}
        className="flex items-center gap-2.5 min-w-0 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-gold"
      >
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border-2 border-accent-gold bg-deep-green">
          <svg
            viewBox="0 0 24 24"
            className="h-5 w-5 text-accent-gold"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 3L4.5 6.5v5.3c0 4.6 3.2 8.4 7.5 9.7 4.3-1.3 7.5-5.1 7.5-9.7V6.5L12 3z" />
            <path d="M9.2 12.2l1.9 1.9 3.7-3.9" />
          </svg>
        </div>
        {(!collapsed || isMobile) && (
          <div className="flex flex-col min-w-0">
            <span className="font-display text-lg font-extrabold tracking-tight text-surface leading-none truncate">
              {t.brand.name}
            </span>
            <span className="text-[10px] font-bold uppercase tracking-wider text-[#DCE8D2] leading-tight mt-0.5 truncate">
              {t.brand.subtitle}
            </span>
          </div>
        )}
      </Link>
      {isMobile && (
        <button
          type="button"
          onClick={onCloseMobile}
          className="inline-flex h-10 w-10 items-center justify-center rounded-sm border-2 border-surface/65 bg-deep-green text-surface hover:bg-[#1E3D2A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-gold cursor-pointer"
          aria-label={t.header.closeMenu}
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      )}
    </div>
  );

  const renderGroup = (
    label: string,
    items: NavItem[],
    isMobile: boolean
  ) => (
    <div className="space-y-1">
      {(!collapsed || isMobile) && (
        <p className="px-2.5 pb-1 text-[10px] font-bold uppercase tracking-widest text-ink/65">
          {label}
        </p>
      )}
      {items.map((item) => {
        const Icon = item.icon;
        const active = isActive(item.href);
        const label = t.nav[item.labelKey];

        const linkEl = (
          <Link
            key={item.href}
            href={item.href}
            onClick={isMobile ? onCloseMobile : undefined}
            aria-label={collapsed && !isMobile ? label : undefined}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group flex min-h-[44px] items-center gap-3 rounded-sm px-3 py-2 text-[14px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-1 focus-visible:ring-offset-sidebar",
              active
                ? "border-2 border-ink bg-accent-gold font-bold text-ink"
                : "border-2 border-transparent font-semibold text-ink hover:border-ink/25 hover:bg-[#CCE0BE]",
              collapsed && !isMobile && "justify-center px-2"
            )}
          >
            <Icon
              className={cn(
                "h-4 w-4 shrink-0",
                active ? "text-ink" : "text-header"
              )}
              aria-hidden="true"
            />
            {(!collapsed || isMobile) && (
              <span className="flex-1 truncate">{label}</span>
            )}
          </Link>
        );

        if (collapsed && !isMobile) {
          return (
            <Tooltip key={item.href} delayDuration={150}>
              <TooltipTrigger asChild>{linkEl}</TooltipTrigger>
              <TooltipContent side="right">{label}</TooltipContent>
            </Tooltip>
          );
        }
        return linkEl;
      })}
    </div>
  );

  const renderContent = (isMobile = false) => (
    <div className="flex flex-1 flex-col overflow-y-auto px-3 py-4 gap-5">
      <nav className="space-y-5" aria-label={t.header.mainNavigation}>
        {renderGroup(t.nav.dailyOps, DAILY_NAV_ITEMS, isMobile)}
        <div className="border-t border-sidebar-border" />
        {renderGroup(t.nav.operations, OPS_NAV_ITEMS, isMobile)}
      </nav>

      {(!collapsed || isMobile) && (
        <div className="mt-auto pt-2">
          <FarmIdentityPlaceholder
            farmName={selectedFarmMembership?.farm_name}
            roleLabel={selectedFarmRole}
          />
        </div>
      )}
    </div>
  );

  const renderFooter = (isMobile = false) => {
    const settingsActive = pathname === "/settings";
    const isCollapsedDesktop = collapsed && !isMobile;

    const settingsLink = (
      <Link
        href="/settings"
        onClick={isMobile ? onCloseMobile : undefined}
        aria-label={isCollapsedDesktop ? t.nav.settings : undefined}
        aria-current={settingsActive ? "page" : undefined}
        className={cn(
          "flex min-h-[42px] items-center gap-3 rounded-sm px-3 py-2 text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink",
          settingsActive
            ? "border-2 border-ink bg-accent-gold font-bold text-ink"
            : "border-2 border-transparent font-semibold text-ink hover:border-ink/25 hover:bg-[#C3D6B4]",
          isCollapsedDesktop && "justify-center px-2"
        )}
      >
        <Settings className="h-4 w-4 shrink-0 text-header" aria-hidden="true" />
        {!isCollapsedDesktop && <span>{t.nav.settings}</span>}
      </Link>
    );

    const signOutButton = (
      <button
        type="button"
        aria-label={isCollapsedDesktop ? t.auth.signOut : undefined}
        onClick={() => {
          if (isMobile) onCloseMobile();
          signOut();
        }}
        className={cn(
          "flex min-h-[42px] w-full items-center gap-3 rounded-sm border-2 border-transparent px-3 py-2 text-[13px] font-semibold text-ink transition-colors hover:border-ink/25 hover:bg-[#C3D6B4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink cursor-pointer",
          isCollapsedDesktop && "justify-center px-2"
        )}
      >
        <LogOut className="h-4 w-4 shrink-0 text-urgent" aria-hidden="true" />
        {!isCollapsedDesktop && (
          <span className="truncate">{t.auth.signOut}</span>
        )}
      </button>
    );

    return (
      <div className="shrink-0 border-t-2 border-sidebar-border bg-[#D1E0C6] p-2.5 space-y-1">
        {isCollapsedDesktop ? (
          <Tooltip delayDuration={150}>
            <TooltipTrigger asChild>{settingsLink}</TooltipTrigger>
            <TooltipContent side="right">{t.nav.settings}</TooltipContent>
          </Tooltip>
        ) : (
          settingsLink
        )}

        {isCollapsedDesktop ? (
          <Tooltip delayDuration={150}>
            <TooltipTrigger asChild>{signOutButton}</TooltipTrigger>
            <TooltipContent side="right">{t.auth.signOut}</TooltipContent>
          </Tooltip>
        ) : (
          signOutButton
        )}
      </div>
    );
  };

  return (
    <>
      {/* Desktop persistent collapsible sage-green sidebar */}
      <aside
        className={cn(
          "hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:flex lg:flex-col border-r-2 border-ink bg-sidebar text-ink transition-[width] duration-200 ease-in-out no-print",
          collapsed ? "lg:w-[72px]" : "lg:w-[248px]"
        )}
      >
        {renderBrand(false)}
        {renderContent(false)}
        {renderFooter(false)}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden no-print"
          role="dialog"
          aria-modal="true"
          aria-label={t.header.navigationMenu}
        >
          <div
            className="fixed inset-0 bg-ink/50"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="fixed inset-y-0 left-0 flex w-[272px] max-w-[85vw] flex-col border-r-2 border-ink bg-sidebar text-ink">
            {renderBrand(true)}
            {renderContent(true)}
            {renderFooter(true)}
          </aside>
        </div>
      )}
    </>
  );
}
