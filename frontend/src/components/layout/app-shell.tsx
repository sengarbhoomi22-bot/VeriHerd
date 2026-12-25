"use client";

import React, { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { useAuth } from "@/contexts/auth-context";
import { cn } from "@/lib/utils";
import { TooltipProvider } from "@/components/ui/tooltip";
import { LoadingState } from "@/components/shared/state-views";

function isPublicRoute(pathname: string): boolean {
  return pathname === "/login" || pathname.startsWith("/traceability/");
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { isHydrating, isAuthenticated } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const publicRoute = isPublicRoute(pathname);

  useEffect(() => {
    if (!isHydrating && !isAuthenticated && !publicRoute) {
      router.replace(`/login?next=${encodeURIComponent(pathname || "/dashboard")}`);
    }
  }, [isAuthenticated, isHydrating, pathname, publicRoute, router]);

  if (pathname === "/login" || (publicRoute && !isAuthenticated)) {
    return (
      <TooltipProvider>
        <div className="min-h-screen bg-warm text-charcoal">{children}</div>
      </TooltipProvider>
    );
  }

  if (isHydrating || (!isAuthenticated && !publicRoute)) {
    return (
      <div className="min-h-screen bg-warm flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <LoadingState label="Verifying session with VeriHerd backend..." />
        </div>
      </div>
    );
  }

  return (
    <TooltipProvider>
      <div className="min-h-screen bg-warm text-charcoal">
        <Sidebar
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((c) => !c)}
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />
        <div
          className={cn(
            "flex min-h-screen flex-col transition-[padding-left] duration-200 ease-in-out",
            collapsed ? "lg:pl-[68px]" : "lg:pl-[240px]"
          )}
        >
          <Topbar onOpenMobileMenu={() => setMobileOpen(true)} />
          <main className="flex-1 px-4 py-5 sm:px-6 sm:py-6 max-w-[1440px] w-full mx-auto">
            {children}
          </main>
          <footer className="border-t border-border/80 bg-white/70 px-4 py-2.5 sm:px-6 text-[11px] text-muted-foreground no-print">
            <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
              <span>
                VeriHerd – ReproCare 360 · Ethical Dairy Welfare & Traceability Platform
              </span>
              <span>
                Records reflect verified farm, veterinary, and gated Smart Shed API state.
              </span>
            </div>
          </footer>
        </div>
      </div>
    </TooltipProvider>
  );
}
