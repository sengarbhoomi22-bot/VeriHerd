"use client";

import React from "react";
import { RotateCcw, Server, ShieldCheck, UserCog } from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { veriHerdService } from "@/lib/services/api";
import { PageHeader } from "@/components/shared/page-header";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { toast } from "sonner";

export default function SettingsPage() {
  const { activeRole, setActiveRole, resetDemoData } = useVeriHerd();
  const cfg = veriHerdService.getConfig();

  return (
    <div className="space-y-5 max-w-4xl">
      <PageHeader
        title="Settings & Platform Configuration"
        description="Prototype preferences, role perspective preview, and future FastAPI backend integration readiness."
      />

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <UserCog className="h-4 w-4 text-forest" />
            Role Perspective Preview
          </CardTitle>
          <CardDescription>
            Preview how VeriHerd labels actions and records across primary user roles.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {(
            [
              "Cooperative Admin",
              "Veterinarian",
              "Dairy Farmer",
              "Welfare Inspector",
            ] as const
          ).map((role) => (
            <Button
              key={role}
              variant={activeRole === role ? "default" : "outline"}
              size="sm"
              onClick={() => {
                setActiveRole(role);
                toast.success(`Switched demo role perspective to ${role}`);
              }}
            >
              {role}
            </Button>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <Server className="h-4 w-4 text-forest" />
            Future FastAPI Integration Settings
          </CardTitle>
          <CardDescription>
            Environment-driven placeholders ready for Phase 1 API connection. No fake HTTP requests are made during this stage.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3">
              <p className="text-[11px] text-muted-foreground">Configured API Base URL</p>
              <p className="font-mono font-medium text-charcoal mt-0.5 break-all">
                {cfg.apiBaseUrl}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3">
              <p className="text-[11px] text-muted-foreground">Runtime Mode</p>
              <div className="mt-1">
                <Badge variant="warning">
                  {cfg.mode.toUpperCase()} — Local Mock Store
                </Badge>
              </div>
            </div>
          </div>
          <p className="text-[11px] text-muted-foreground">
            Copy <code className="text-forest">frontend/.env.example</code> to{" "}
            <code className="text-forest">frontend/.env.local</code> when connecting to the FastAPI backend (<code className="text-forest">GET {cfg.healthEndpoint}</code>).
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-forest" />
            Non-Negotiable Ethical Boundaries
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="grid gap-2 sm:grid-cols-2 text-xs text-charcoal/90 list-disc pl-5 leading-relaxed">
            <li>Does not optimize milk extraction.</li>
            <li>Does not diagnose diseases or prescribe treatments.</li>
            <li>Does not automatically accuse farmers of cruelty.</li>
            <li>Never lowers animal welfare scores simply for illness.</li>
            <li>Marks missing fields as &ldquo;Not Recorded&rdquo; or &ldquo;Not Verified&rdquo;.</li>
            <li>Separates simulated, manual, camera-observed, and verified records.</li>
          </ul>
        </CardContent>
      </Card>

      <Card className="border-[#E7BEB9]">
        <CardHeader className="pb-3">
          <CardTitle>Reset Local Demo State</CardTitle>
          <CardDescription>
            Restores animals, reproductive events, recovery cases, alerts, and adoption applications back to the default graph-consistent mock dataset.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              resetDemoData();
              toast.success("Demo workspace reset to initial records");
            }}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Demo Data
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
