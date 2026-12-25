"use client";

import React, { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Eye } from "lucide-react";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { useAuth } from "@/contexts/auth-context";
import { BRAND } from "@/lib/brand";
import { cn } from "@/lib/utils";
import { TooltipProvider } from "@/components/ui/tooltip";
import { LoadingState } from "@/components/shared/state-views";
import { sanitizeNextPath } from "@/lib/supabase-auth";

function isPublicRoute(pathname: string): boolean {
  return pathname === "/login" || pathname.startsWith("/traceability/");
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { isHydrating, isAuthenticated, isDemoMode } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const publicRoute = isPublicRoute(pathname);

  useEffect(() => {
    if (!isHydrating && isAuthenticated === false && !publicRoute) {
      const target = sanitizeNextPath(pathname);
      router.replace(`/login?next=${encodeURIComponent(target)}`);
    }
  }, [isAuthenticated, isHydrating, pathname, publicRoute, router]);

  if (pathname === "/login" || (publicRoute && !isAuthenticated)) {
    return (
      <TooltipProvider>
        <div className="min-h-screen bg-canvas text-ink">{children}</div>
      </TooltipProvider>
    );
  }

  if (isHydrating || (!isAuthenticated && !publicRoute)) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <LoadingState label={`Verifying session with ${BRAND.name} backend...`} />
        </div>
      </div>
    );
  }

  return (
    <TooltipProvider>
      <div className="min-h-screen bg-canvas text-ink">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-sm focus:border-2 focus:border-ink focus:bg-accent-gold focus:px-3 focus:py-2 focus:text-xs focus:font-bold focus:text-ink"
        >
          Skip to main content
        </a>

        <Sidebar
          collapsed={collapsed}
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />

        <div
          className={cn(
            "flex min-h-screen flex-col transition-[padding-left] duration-200 ease-in-out",
            collapsed ? "lg:pl-[72px]" : "lg:pl-[248px]"
          )}
        >
          <Topbar
            onOpenMobileMenu={() => setMobileOpen(true)}
            onToggleDesktopSidebar={() => setCollapsed((c) => !c)}
            sidebarCollapsed={collapsed}
          />

          {isDemoMode && (
            <div
              role="status"
              className="border-b-2 border-ink bg-mustard-soft px-4 py-2 sm:px-6 text-xs text-ink no-print"
            >
              <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
                <span className="flex items-center gap-2 font-bold">
                  <Eye className="h-4 w-4 text-ink shrink-0" aria-hidden="true" />
                  <span>
                    DEMO MODE — Read-only preview using illustrative seeded records.
                  </span>
                </span>
                <span className="text-[11px] font-medium text-muted-foreground">
                  Modifications, deletions, uploads, and admin actions are blocked by the backend.
                </span>
              </div>
            </div>
          )}

          <main
            id="main-content"
            tabIndex={-1}
            className="flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8 max-w-[1440px] w-full mx-auto focus:outline-none"
          >
            {children}
          </main>

          <footer className="border-t-2 border-rule bg-surface px-4 py-3 sm:px-6 lg:px-8 text-[11px] text-muted-foreground no-print">
            <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
              <span className="font-semibold text-ink/80">
                {BRAND.fullName} · Dairy Welfare &amp; Traceability Operations
              </span>
              <span>
                Displayed data reflects live backend API records and verified farm memberships.
              </span>
            </div>
          </footer>
        </div>
      </div>
    </TooltipProvider>
  );
}
