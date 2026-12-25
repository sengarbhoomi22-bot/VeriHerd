import * as React from "react";

interface PageHeaderProps {
  title: string;
  description?: string;
  context?: React.ReactNode;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
}

export function PageHeader({
  title,
  description,
  context,
  badge,
  actions,
}: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between border-b-2 border-ink pb-3">
      <div className="space-y-1 min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="font-display text-[28px] sm:text-[34px] font-extrabold leading-none tracking-tight text-ink">
            {title}
          </h1>
          {badge}
        </div>
        {description && (
          <p className="text-xs sm:text-sm text-muted-foreground max-w-2xl leading-relaxed">
            {description}
          </p>
        )}
      </div>
      {(context || actions) && (
        <div className="flex flex-wrap items-center gap-2.5 shrink-0 no-print">
          {context && (
            <span className="text-xs font-semibold text-muted-foreground tabular-nums">
              {context}
            </span>
          )}
          {actions}
        </div>
      )}
    </div>
  );
}
