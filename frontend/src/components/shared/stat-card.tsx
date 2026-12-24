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
  const iconTone = {
    default: "bg-sage-soft text-forest",
    forest: "bg-forest text-white",
    warning: "bg-amber-soft text-amber-muted",
    danger: "bg-red-soft text-red-muted",
  }[tone];

  const inner = (
    <div
      className={cn(
        "group relative flex h-full flex-col justify-between rounded-xl border border-border bg-white p-5 shadow-[0_1px_2px_rgba(16,57,46,0.04)] transition-all",
        href && "hover:border-sage hover:shadow-[0_4px_12px_rgba(16,57,46,0.06)] cursor-pointer"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1">
          <p className="text-xs font-medium text-muted-foreground">{label}</p>
          <p className="text-2xl font-semibold tracking-tight text-charcoal tabular-nums">
            {value}
          </p>
        </div>
        <div
          className={cn(
            "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
            iconTone
          )}
        >
          <Icon className="h-4 w-4" />
        </div>
      </div>
      {(helper || trend || href) && (
        <div className="mt-3 flex items-center justify-between gap-2 pt-2.5 border-t border-border/60">
          <span className="text-[11px] text-muted-foreground truncate">
            {helper ?? trend}
          </span>
          {href && (
            <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-forest" />
          )}
        </div>
      )}
    </div>
  );

  if (href) {
    return (
      <Link href={href} className="block h-full focus:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xl">
        {inner}
      </Link>
    );
  }
  return inner;
}
