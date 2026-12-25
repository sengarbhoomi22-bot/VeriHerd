"use client";

import React from "react";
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
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/auth-context";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const NAV_ITEMS = [
  { label: "Today", href: "/dashboard", icon: CalendarCheck },
  { label: "Animals", href: "/animals", icon: PawPrint },
  { label: "Welfare", href: "/welfare", icon: ShieldCheck },
  { label: "Breeding", href: "/reproductive-care", icon: HeartPulse },
  { label: "Recovery", href: "/recovery", icon: Stethoscope },
  { label: "Calf Care", href: "/calfcare", icon: HeartHandshake },
  { label: "Smart Shed", href: "/smart-shed", icon: Video },
  { label: "Traceability", href: "/traceability", icon: QrCode },
  { label: "Reports", href: "/reports", icon: FileBarChart2 },
];

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const { user, selectedFarmRole, signOut } = useAuth();

  const isActive = (href: string) =>
    pathname === href ||
    (href === "/recovery" && pathname === "/alerts") ||
    (href !== "/dashboard" && pathname.startsWith(`${href}/`));

  const renderBrand = (isMobile = false) => (
    <div
      className={cn(
        "flex h-14 items-center border-b border-white/10 px-4",
        collapsed && !isMobile ? "justify-center px-2" : "justify-between"
      )}
    >
      <Link
        href="/dashboard"
        className="flex items-center gap-2.5 overflow-hidden"
        onClick={isMobile ? onCloseMobile : undefined}
      >
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-white/12 ring-1 ring-white/20">
          <svg
            viewBox="0 0 24 24"
            className="h-5 w-5 text-white"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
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
            <span className="text-[15px] font-semibold tracking-tight text-white leading-tight truncate">
              VeriHerd
            </span>
            <span className="text-[10px] font-medium uppercase tracking-wider text-sage leading-tight truncate">
              ReproCare 360
            </span>
          </div>
        )}
      </Link>
      {isMobile ? (
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-white/70 hover:bg-white/10 hover:text-white"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      ) : (
        !collapsed && (
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden lg:flex rounded-md p-1 text-white/70 hover:bg-white/10 hover:text-white transition-colors"
            aria-label="Collapse sidebar"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )
      )}
    </div>
  );

  const renderNavLinks = (isMobile = false) => (
    <nav className="flex-1 space-y-0.5 px-2.5 py-3 overflow-y-auto" aria-label="Main Navigation">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = isActive(item.href);

        const linkEl = (
          <Link
            key={item.href}
            href={item.href}
            onClick={isMobile ? onCloseMobile : undefined}
            className={cn(
              "group flex items-center gap-3 rounded-md px-3 py-2 text-[13px] font-medium transition-colors",
              active
                ? "bg-white/15 text-white border-l-2 border-mustard"
                : "text-white/75 hover:bg-white/8 hover:text-white",
              collapsed && !isMobile && "justify-center px-2"
            )}
          >
            <Icon
              className={cn(
                "h-4 w-4 shrink-0",
                active ? "text-white" : "text-sage group-hover:text-white"
              )}
            />
            {(!collapsed || isMobile) && <span className="flex-1 truncate">{item.label}</span>}
          </Link>
        );

        if (collapsed && !isMobile) {
          return (
            <Tooltip key={item.href} delayDuration={150}>
              <TooltipTrigger asChild>{linkEl}</TooltipTrigger>
              <TooltipContent side="right">{item.label}</TooltipContent>
            </Tooltip>
          );
        }
        return linkEl;
      })}
    </nav>
  );

  const renderFooter = (isMobile = false) => (
    <div className="border-t border-white/10 p-2.5 space-y-1">
      {collapsed && !isMobile && (
        <button
          type="button"
          onClick={onToggleCollapse}
          className="hidden lg:flex w-full items-center justify-center rounded-md p-2 text-white/70 hover:bg-white/10 hover:text-white transition-colors"
          aria-label="Expand sidebar"
        >
          <PanelLeftOpen className="h-4 w-4" />
        </button>
      )}
      <Link
        href="/settings"
        onClick={isMobile ? onCloseMobile : undefined}
        className={cn(
          "flex items-center gap-3 rounded-md px-3 py-2 text-[13px] font-medium transition-colors",
          pathname === "/settings"
            ? "bg-white/15 text-white"
            : "text-white/75 hover:bg-white/8 hover:text-white",
          collapsed && !isMobile && "justify-center px-2"
        )}
      >
        <Settings className="h-4 w-4 shrink-0 text-sage" />
        {(!collapsed || isMobile) && <span>Settings</span>}
      </Link>

      <button
        type="button"
        onClick={() => {
          if (isMobile) onCloseMobile();
          signOut();
        }}
        className={cn(
          "flex w-full items-center gap-3 rounded-md px-3 py-2 text-[13px] font-medium text-white/70 hover:bg-white/8 hover:text-white transition-colors",
          collapsed && !isMobile && "justify-center px-2"
        )}
      >
        <LogOut className="h-4 w-4 shrink-0 text-sage/80" />
        {(!collapsed || isMobile) && (
          <span className="truncate">
            Sign out {selectedFarmRole ? `(${selectedFarmRole})` : user?.full_name ? "" : ""}
          </span>
        )}
      </button>
    </div>
  );

  return (
    <>
      <aside
        className={cn(
          "hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:flex lg:flex-col bg-deep-green text-white transition-[width] duration-200 ease-in-out no-print",
          collapsed ? "lg:w-[68px]" : "lg:w-[240px]"
        )}
      >
        {renderBrand(false)}
        {renderNavLinks(false)}
        {renderFooter(false)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden no-print">
          <div
            className="fixed inset-0 bg-charcoal/50 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="fixed inset-y-0 left-0 flex w-[256px] flex-col bg-deep-green text-white shadow-xl">
            {renderBrand(true)}
            {renderNavLinks(true)}
            {renderFooter(true)}
          </aside>
        </div>
      )}
    </>
  );
}
