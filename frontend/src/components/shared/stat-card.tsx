import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: string | number;
  helper?: string;
  icon: LucideIcon;
  tone?: "default" | "forest" | "warning" | "danger";
  href?: string;
  trend?: string;
}

export function StatCard({
  label,
  value,
  helper,
  icon: Icon,
  tone = "default",
  href,
  trend,
}: StatCardProps) {
  const accentBorder = {
    default: "border-l-rule-strong",
    forest: "border-l-header",
    warning: "border-l-accent-gold",
    danger: "border-l-urgent",
  }[tone];

  const iconTone = {
    default: "bg-sidebar text-header border-ink/20",
    forest: "bg-header text-surface border-deep-green",
    warning: "bg-accent-gold text-ink border-ink",
    danger: "bg-urgent text-surface border-ink",
  }[tone];

  const inner = (
    <div
      className={cn(
        "group relative flex h-full flex-col justify-between rounded-md border border-rule-strong border-l-4 bg-surface p-4 transition-colors",
        accentBorder,
        href && "hover:border-ink hover:bg-[#FFFBF2] cursor-pointer"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">
            {label}
          </p>
          <p className="font-display text-3xl font-extrabold leading-none tracking-tight text-ink tabular-nums">
            {value}
          </p>
        </div>
        <div
          className={cn(
            "flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border",
            iconTone
          )}
          aria-hidden="true"
        >
          <Icon className="h-4 w-4" />
        </div>
      </div>
      {(helper || trend || href) && (
        <div className="mt-3 flex items-center justify-between gap-2 pt-2 border-t border-rule">
          <span className="text-xs text-muted-foreground truncate">
            {helper ?? trend}
          </span>
          {href && (
            <ArrowUpRight className="h-4 w-4 shrink-0 text-ink/70 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-ink" />
          )}
        </div>
      )}
    </div>
  );

  if (href) {
    return (
      <Link
        href={href}
        className="block h-full rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
      >
        {inner}
      </Link>
    );
  }
  return inner;
}
