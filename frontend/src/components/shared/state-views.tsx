"use client";

import React from "react";
import { AlertTriangle, Lock, RefreshCw, ServerOff, Sprout } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function LoadingState({ label = "Loading records..." }: { label?: string }) {
  return (
    <div className="space-y-3" role="status" aria-live="polite">
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <RefreshCw className="h-3.5 w-3.5 animate-spin text-forest" />
        <span>{label}</span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {[1, 2, 3].map((i) => (
          <div
            key={i}
            className="h-24 rounded-md border border-border bg-white/80 animate-pulse"
          />
        ))}
      </div>
      <div className="h-44 rounded-md border border-border bg-white/80 animate-pulse" />
    </div>
  );
}

export function ErrorState({
  title = "Unable to load data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <Card className="border-red-muted/30 bg-red-soft/40">
      <CardContent className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4">
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-red-muted shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-semibold text-charcoal">{title}</p>
            <p className="text-xs text-muted-foreground mt-0.5">{message}</p>
          </div>
        </div>
        {onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry} className="shrink-0">
            <RefreshCw className="h-3.5 w-3.5 mr-1.5" />
            Retry
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

export function EmptyFarmState({
  title = "No active farm selected",
  description = "Select an accessible farm from the top bar, or register a new farm in Settings.",
  action,
}: {
  title?: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <Card className="border-border bg-white">
      <CardContent className="flex flex-col items-center text-center py-10 px-4">
        <div className="h-10 w-10 rounded-md bg-sage-soft flex items-center justify-center mb-3">
          <Sprout className="h-5 w-5 text-forest" />
        </div>
        <h3 className="text-sm font-semibold text-charcoal">{title}</h3>
        <p className="text-xs text-muted-foreground max-w-md mt-1">{description}</p>
        {action && <div className="mt-4">{action}</div>}
      </CardContent>
    </Card>
  );
}

export function DisabledFeatureState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <Card className="border-mustard/40 bg-mustard-soft/50">
      <CardContent className="flex items-start gap-3 p-4">
        <ServerOff className="h-5 w-5 text-amber-muted shrink-0 mt-0.5" />
        <div>
          <p className="text-sm font-semibold text-charcoal">{title}</p>
          <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
        </div>
      </CardContent>
    </Card>
  );
}

export function PermissionNotice({
  requiredRole,
  currentRole,
}: {
  requiredRole: string;
  currentRole?: string | null;
}) {
  return (
    <div className="flex items-center gap-2 rounded-md border border-border bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
      <Lock className="h-3.5 w-3.5 shrink-0 text-charcoal/70" />
      <span>
        Restricted action: requires <strong className="text-charcoal">{requiredRole}</strong>
        {currentRole ? ` (your farm role: ${currentRole})` : ""}.
      </span>
    </div>
  );
}
