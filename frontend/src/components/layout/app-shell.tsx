"use client";

import React, { useState } from "react";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { cn } from "@/lib/utils";
import { TooltipProvider } from "@/components/ui/tooltip";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <TooltipProvider>
      <div className="min-h-screen bg-[#F7F6F0] text-charcoal">
        <Sidebar
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((c) => !c)}
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />
        <div
          className={cn(
            "flex min-h-screen flex-col transition-[padding-left] duration-200 ease-in-out",
            collapsed ? "lg:pl-[68px]" : "lg:pl-[244px]"
          )}
        >
          <Topbar onOpenMobileMenu={() => setMobileOpen(true)} />
          <main className="flex-1 px-4 py-5 sm:px-6 sm:py-6 max-w-[1440px] w-full mx-auto">
            {children}
          </main>
          <footer className="border-t border-border/80 bg-white/50 px-4 py-3 sm:px-6 text-[11px] text-muted-foreground no-print">
            <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
              <span>
                VeriHerd – ReproCare 360 · Ethical Dairy Welfare & Traceability Platform (Frontend Prototype)
              </span>
              <span>
                All records, scores, and Smart Shed feeds are clearly labelled demo data.
              </span>
            </div>
          </footer>
        </div>
      </div>
    </TooltipProvider>
  );
}
