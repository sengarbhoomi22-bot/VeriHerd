"use client";

import React from "react";
import { AlertTriangle, Lock, RefreshCw, ServerOff, Sprout } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatRoleLabel, useTranslations } from "@/i18n";

export function LoadingState({ label }: { label?: string }) {
  const t = useTranslations();
  const displayLabel = label ?? t.stateViews.loadingRecords;
  return (
    <div className="space-y-4" role="status" aria-live="polite">
      <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground">
        <RefreshCw className="h-4 w-4 animate-spin text-header" aria-hidden="true" />
        <span>{displayLabel}</span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {[1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24 w-full" />
        ))}
      </div>
      <Skeleton className="h-48 w-full" />
    </div>
  );
}

export function ErrorState({
  title,
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  const t = useTranslations();
  const displayTitle = title ?? t.stateViews.unableToLoad;
  return (
    <Alert variant="urgent" title={displayTitle}>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-0.5">
        <p className="text-xs text-[#6D1E14]">{message}</p>
        {onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry} className="shrink-0">
            <RefreshCw className="h-3.5 w-3.5" />
            {t.stateViews.retry}
          </Button>
        )}
      </div>
    </Alert>
  );
}

export function EmptyFarmState({
  title,
  description,
  action,
}: {
  title?: string;
  description?: string;
  action?: React.ReactNode;
}) {
  const t = useTranslations();
  const displayTitle = title ?? t.stateViews.noFarmTitle;
  const displayDescription = description ?? t.stateViews.noFarmDescription;
  return (
    <Card emphasis="strong" className="bg-surface">
      <CardContent className="flex flex-col items-center text-center py-10 px-4">
        <div className="h-11 w-11 rounded-sm border-2 border-ink bg-sidebar flex items-center justify-center mb-3">
          <Sprout className="h-5 w-5 text-header" aria-hidden="true" />
        </div>
        <h3 className="font-display text-xl font-bold text-ink">{displayTitle}</h3>
        <p className="text-xs sm:text-sm text-muted-foreground max-w-md mt-1.5 leading-relaxed">
          {displayDescription}
        </p>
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
    <Alert variant="warning" title={title}>
      <div className="flex items-start gap-2">
        <ServerOff className="h-3.5 w-3.5 mt-0.5 shrink-0 text-amber-muted" aria-hidden="true" />
        <span>{description}</span>
      </div>
    </Alert>
  );
}

export function PermissionNotice({
  requiredRole,
  currentRole,
}: {
  requiredRole: string;
  currentRole?: string | null;
}) {
  const t = useTranslations();
  return (
    <div className="flex items-center gap-2.5 rounded-sm border border-rule-strong bg-secondary px-3 py-2.5 text-xs text-ink">
      <Lock className="h-4 w-4 shrink-0 text-ink/80" aria-hidden="true" />
      <span>
        {t.stateViews.restrictedAction}{" "}
        <strong className="font-bold">{formatRoleLabel(requiredRole, t)}</strong>
        {currentRole
          ? ` (${t.stateViews.yourFarmRole} ${formatRoleLabel(currentRole, t)})`
          : ""}
        .
      </span>
    </div>
  );
}

export function OfflineNotice({ message }: { message?: string }) {
  const t = useTranslations();
  const displayMessage =
    message ?? `${t.stateViews.couldNotReach} ${t.brand.name} ${t.stateViews.backendVerify}`;

  return (
    <Alert variant="warning" title={t.stateViews.connectionIssue}>
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-muted" aria-hidden="true" />
        <span>{displayMessage}</span>
      </div>
    </Alert>
  );
}
