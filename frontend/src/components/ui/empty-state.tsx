import * as React from "react";
import type { LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  actionLabel,
  onAction,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-md border-2 border-dashed border-rule-strong bg-surface px-6 py-10 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-sm border border-ink/20 bg-sidebar text-header">
        <Icon className="h-5 w-5" />
      </div>
      <h4 className="font-display text-lg font-bold text-ink">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-muted-foreground leading-relaxed">
        {description}
      </p>
      {actionLabel && onAction && (
        <Button variant="outline" size="sm" className="mt-4" onClick={onAction}>
          {actionLabel}
        </Button>
      )}
    </div>
  );
}
