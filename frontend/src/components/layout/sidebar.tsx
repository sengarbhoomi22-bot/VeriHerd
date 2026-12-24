"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  PawPrint,
  HeartPulse,
  Video,
  ShieldCheck,
  Bell,
  HeartHandshake,
  QrCode,
  FileBarChart2,
  Settings,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { toast } from "sonner";

const NAV_ITEMS = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Animals", href: "/animals", icon: PawPrint },
  { label: "Reproductive Care", href: "/reproductive-care", icon: HeartPulse },
  { label: "Smart Shed", href: "/smart-shed", icon: Video },
  { label: "Welfare", href: "/welfare", icon: ShieldCheck },
  { label: "Alerts & Follow-ups", href: "/alerts", icon: Bell },
  { label: "CalfCare", href: "/calfcare", icon: HeartHandshake },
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
  const { alerts, activeRole } = useVeriHerd();
  const openAlertsCount = alerts.filter(
    (a) => a.status === "Open" || a.status === "Assigned"
  ).length;

  const isActive = (href: string) =>
    pathname === href || (href !== "/dashboard" && pathname.startsWith(`${href}/`));

  const renderBrand = (isMobile = false) => (
    <div
      className={cn(
        "flex h-16 items-center border-b border-white/10 px-4",
        collapsed && !isMobile ? "justify-center px-2" : "justify-between"
      )}
    >
      <Link
        href="/dashboard"
        className="flex items-center gap-2.5 overflow-hidden"
        onClick={isMobile ? onCloseMobile : undefined}
      >
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/12 ring-1 ring-white/20">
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
            <span className="text-[10px] font-medium uppercase tracking-wider text-[#A8B9A0] leading-tight truncate">
              ReproCare 360
            </span>
          </div>
        )}
      </Link>
      {isMobile ? (
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1.5 text-white/75 hover:bg-white/10 hover:text-white cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      ) : (
        !collapsed && (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            className="rounded-md p-1.5 text-white/70 hover:bg-white/10 hover:text-white transition-colors cursor-pointer"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )
      )}
    </div>
  );

  const renderNav = (isMobile = false) => (
    <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-1" aria-label="Main Navigation">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = isActive(item.href);
        const showAlertDot = item.href === "/alerts" && openAlertsCount > 0;

        const linkEl = (
          <Link
            key={item.href}
            href={item.href}
            onClick={isMobile ? onCloseMobile : undefined}
            className={cn(
              "group flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors relative",
              collapsed && !isMobile ? "justify-center px-2" : "",
              active
                ? "bg-white/14 text-white shadow-2xs"
                : "text-white/75 hover:bg-white/8 hover:text-white"
            )}
          >
            {active && (
              <span
                className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r bg-[#A8B9A0]"
                aria-hidden="true"
              />
            )}
            <Icon
              className={cn(
                "h-4 w-4 shrink-0 transition-colors",
                active ? "text-[#C6D5BE]" : "text-white/65 group-hover:text-white"
              )}
            />
            {(!collapsed || isMobile) && (
              <>
                <span className="truncate flex-1">{item.label}</span>
                {showAlertDot && (
                  <span className="ml-auto inline-flex h-5 min-w-[20px] items-center justify-center rounded-md bg-[#E6B85C]/25 px-1.5 text-[10px] font-semibold text-[#F6DFAA] tabular-nums">
                    {openAlertsCount}
                  </span>
                )}
              </>
            )}
            {collapsed && !isMobile && showAlertDot && (
              <span
                className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-[#E6B85C]"
                aria-label={`${openAlertsCount} open alerts`}
              />
            )}
          </Link>
        );

        if (collapsed && !isMobile) {
          return (
            <Tooltip key={item.href} delayDuration={150}>
              <TooltipTrigger asChild>{linkEl}</TooltipTrigger>
              <TooltipContent side="right">
                {item.label}
                {showAlertDot ? ` (${openAlertsCount})` : ""}
              </TooltipContent>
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
        <Tooltip delayDuration={150}>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              className="flex w-full items-center justify-center rounded-lg px-2 py-2 text-white/70 hover:bg-white/10 hover:text-white transition-colors cursor-pointer"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="right">Expand sidebar</TooltipContent>
        </Tooltip>
      )}

      <Link
        href="/settings"
        onClick={isMobile ? onCloseMobile : undefined}
        className={cn(
          "flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
          collapsed && !isMobile ? "justify-center px-2" : "",
          pathname === "/settings"
            ? "bg-white/14 text-white"
            : "text-white/75 hover:bg-white/8 hover:text-white"
        )}
      >
        <Settings className="h-4 w-4 shrink-0 text-white/65" />
        {(!collapsed || isMobile) && <span>Settings</span>}
      </Link>

      <div
        className={cn(
          "flex items-center gap-2.5 rounded-lg bg-white/7 px-2.5 py-2 mt-1",
          collapsed && !isMobile ? "justify-center px-1.5" : ""
        )}
      >
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#A8B9A0] text-[11px] font-semibold text-[#10392E]">
          AS
        </div>
        {(!collapsed || isMobile) && (
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium text-white leading-tight">
              Ananya Sharma
            </p>
            <p className="truncate text-[10px] text-[#A8B9A0] leading-tight">
              {activeRole}
            </p>
          </div>
        )}
      </div>

      <button
        type="button"
        onClick={() =>
          toast.info("Sign-out placeholder", {
            description:
              "Authentication will connect to Supabase Auth when the FastAPI backend phase begins.",
          })
        }
        className={cn(
          "flex w-full items-center gap-3 rounded-lg px-2.5 py-1.5 text-xs font-medium text-white/65 hover:bg-white/8 hover:text-white transition-colors cursor-pointer",
          collapsed && !isMobile ? "justify-center px-2" : ""
        )}
      >
        <LogOut className="h-3.5 w-3.5 shrink-0" />
        {(!collapsed || isMobile) && <span>Log out</span>}
      </button>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={cn(
          "hidden lg:flex fixed inset-y-0 left-0 z-30 flex-col bg-[#10392E] border-r border-[#0C2D24] transition-[width] duration-200 ease-in-out no-print",
          collapsed ? "w-[68px]" : "w-[244px]"
        )}
      >
        {renderBrand(false)}
        {renderNav(false)}
        {renderFooter(false)}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden no-print">
          <div
            className="fixed inset-0 bg-[#10392E]/45 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="fixed inset-y-0 left-0 z-50 flex w-[264px] flex-col bg-[#10392E] shadow-2xl">
            {renderBrand(true)}
            {renderNav(true)}
            {renderFooter(true)}
          </aside>
        </div>
      )}
    </>
  );
}
