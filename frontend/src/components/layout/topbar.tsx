"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Menu,
  Search,
  Bell,
  ChevronRight,
  CheckCircle2,
  UserCircle,
  Settings,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { getRouteMeta } from "@/components/layout/route-meta";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { formatRelativeDays } from "@/lib/utils";
import { toast } from "sonner";

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const meta = getRouteMeta(pathname);
  const { animals, alerts, activeRole, setActiveRole, updateAlert } = useVeriHerd();
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);

  const openAlerts = useMemo(
    () => alerts.filter((a) => a.status === "Open" || a.status === "Assigned"),
    [alerts]
  );

  const searchResults = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    return animals
      .filter(
        (a) =>
          a.name.toLowerCase().includes(q) ||
          a.id.toLowerCase().includes(q) ||
          a.earTagId.toLowerCase().includes(q) ||
          a.breed.toLowerCase().includes(q)
      )
      .slice(0, 5);
  }, [animals, searchQuery]);

  const handleSelectAnimal = (id: string) => {
    setSearchQuery("");
    setSearchFocused(false);
    router.push(`/animals/${id}`);
  };

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-border bg-white/95 px-4 backdrop-blur-sm sm:px-6 no-print">
      {/* Left: mobile menu + title/breadcrumbs */}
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
                  <Link
                    href={crumb.href}
                    className="hover:text-forest transition-colors truncate"
                  >
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="truncate font-medium text-charcoal/80">
                    {crumb.label}
                  </span>
                )}
              </React.Fragment>
            ))}
          </div>
          <h2 className="text-[15px] font-semibold tracking-tight text-charcoal leading-tight truncate">
            {meta.title}
          </h2>
        </div>
      </div>

      {/* Right: search + notifications + profile */}
      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        {/* Global Quick Search */}
        <div className="relative hidden md:block w-60 lg:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onFocus={() => setSearchFocused(true)}
            onBlur={() => setTimeout(() => setSearchFocused(false), 160)}
            placeholder="Search animal ID, name, breed…"
            aria-label="Search animals"
            className="h-9 w-full rounded-lg border border-border bg-[#F7F6F0]/70 pl-9 pr-3 text-xs text-charcoal placeholder:text-muted-foreground focus:bg-white focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/25 transition-all"
          />
          {searchFocused && searchQuery.trim().length > 0 && (
            <div className="absolute left-0 right-0 top-10 z-50 rounded-lg border border-border bg-white p-1.5 shadow-lg">
              {searchResults.length > 0 ? (
                searchResults.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    onMouseDown={() => handleSelectAnimal(a.id)}
                    className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs hover:bg-sage-soft transition-colors cursor-pointer"
                  >
                    <div>
                      <p className="font-medium text-charcoal">{a.name}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {a.id} · {a.breed}
                      </p>
                    </div>
                    <span className="text-[10px] font-medium text-forest">
                      View
                    </span>
                  </button>
                ))
              ) : (
                <div className="px-3 py-3 text-xs text-muted-foreground">
                  No animals match &ldquo;{searchQuery}&rdquo;.
                </div>
              )}
            </div>
          )}
        </div>

        {/* Demo Mode Pill */}
        <span
          className="hidden xl:inline-flex items-center gap-1.5 rounded-md border border-[#E9CFA0] bg-[#FBF6EA] px-2.5 py-1 text-[11px] font-medium text-[#845700]"
          title="All data shown in this prototype is illustrative demo data."
        >
          <span className="h-1.5 w-1.5 rounded-full bg-[#C28A1A]" />
          Demo Data
        </span>

        {/* Notifications */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="outline"
              size="icon"
              className="relative h-9 w-9 rounded-lg border-border"
              aria-label={`Notifications (${openAlerts.length} unread)`}
            >
              <Bell className="h-4 w-4 text-charcoal" />
              {openAlerts.length > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#A1322A] px-1 text-[9px] font-semibold text-white tabular-nums">
                  {openAlerts.length}
                </span>
              )}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-80">
            <div className="flex items-center justify-between px-2.5 py-1.5">
              <DropdownMenuLabel className="p-0 text-charcoal">
                Alerts & Follow-ups ({openAlerts.length})
              </DropdownMenuLabel>
              <Link
                href="/alerts"
                className="text-[11px] font-medium text-forest hover:underline"
              >
                View all
              </Link>
            </div>
            <DropdownMenuSeparator />
            {openAlerts.length === 0 ? (
              <div className="flex flex-col items-center gap-1 py-6 text-center text-xs text-muted-foreground">
                <CheckCircle2 className="h-5 w-5 text-forest" />
                <span>All alerts reviewed</span>
              </div>
            ) : (
              openAlerts.slice(0, 4).map((al) => (
                <div
                  key={al.id}
                  className="flex flex-col gap-1 rounded-md px-2.5 py-2 hover:bg-muted/70 transition-colors"
                >
                  <div className="flex items-start justify-between gap-2">
                    <Link
                      href="/alerts"
                      className="text-xs font-medium text-charcoal leading-snug hover:text-forest"
                    >
                      {al.title}
                    </Link>
                    <span
                      className={
                        al.severity === "Critical"
                          ? "h-2 w-2 mt-1 shrink-0 rounded-full bg-red-muted"
                          : al.severity === "Warning"
                          ? "h-2 w-2 mt-1 shrink-0 rounded-full bg-[#C28A1A]"
                          : "h-2 w-2 mt-1 shrink-0 rounded-full bg-[#4F7896]"
                      }
                    />
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                    <span>
                      {al.category} · {formatRelativeDays(al.createdAt)}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        updateAlert(al.id, { status: "Reviewed" });
                        toast.success(`Marked ${al.id} as reviewed`);
                      }}
                      className="font-medium text-forest hover:underline cursor-pointer"
                    >
                      Mark reviewed
                    </button>
                  </div>
                </div>
              ))
            )}
          </DropdownMenuContent>
        </DropdownMenu>

        {/* User Profile Menu */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="flex items-center gap-2 rounded-lg border border-border bg-white px-2 py-1.5 text-left hover:bg-muted/60 transition-colors cursor-pointer"
              aria-label="Open user profile menu"
            >
              <div className="flex h-6 w-6 items-center justify-center rounded-full bg-forest text-[10px] font-semibold text-white">
                AS
              </div>
              <div className="hidden sm:block leading-tight pr-1">
                <p className="text-xs font-medium text-charcoal">Ananya Sharma</p>
                <p className="text-[10px] text-muted-foreground">{activeRole}</p>
              </div>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>
              <p className="text-xs font-semibold text-charcoal">Ananya Sharma</p>
              <p className="text-[10px] font-normal text-muted-foreground">
                ananya.sharma@veriherd.demo
              </p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuLabel className="text-[10px] uppercase tracking-wider">
              Preview Role Perspective
            </DropdownMenuLabel>
            {(
              [
                "Cooperative Admin",
                "Veterinarian",
                "Dairy Farmer",
                "Welfare Inspector",
              ] as const
            ).map((role) => (
              <DropdownMenuItem
                key={role}
                onClick={() => {
                  setActiveRole(role);
                  toast.success(`Role perspective set to ${role}`);
                }}
              >
                <ShieldCheck
                  className={
                    activeRole === role
                      ? "h-3.5 w-3.5 text-forest"
                      : "h-3.5 w-3.5 opacity-30"
                  }
                />
                <span className={activeRole === role ? "font-semibold text-forest" : ""}>
                  {role}
                </span>
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings">
                <Settings className="h-3.5 w-3.5" />
                Platform Settings
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={() =>
                toast.info("User profile synced in demo mode", {
                  description: "Supabase Auth integration planned for backend phase.",
                })
              }
            >
              <UserCircle className="h-3.5 w-3.5" />
              Profile & Credentials
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={() =>
                toast.info("Sign-out placeholder", {
                  description: "Demo workspace remains active.",
                })
              }
            >
              <LogOut className="h-3.5 w-3.5" />
              Log out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
