import * as React from "react";
import { Info, ShieldCheck, AlertTriangle } from "lucide-react";
import { cn } from "@/lib/utils";

interface EthicalNoticeProps {
  title?: string;
  children: React.ReactNode;
  tone?: "sage" | "amber";
  className?: string;
}

export function EthicalNotice({
  title,
  children,
  tone = "sage",
  className,
}: EthicalNoticeProps) {
  const isAmber = tone === "amber";
  return (
    <div
      className={cn(
        "flex items-start gap-3 rounded-sm border border-l-4 px-4 py-3 text-xs leading-relaxed",
        isAmber
          ? "border-[#C99B17] border-l-accent-gold bg-mustard-soft text-ink"
          : "border-[#9AB58E] border-l-header bg-sidebar/65 text-ink",
        className
      )}
    >
      {isAmber ? (
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-muted" aria-hidden="true" />
      ) : title ? (
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-header" aria-hidden="true" />
      ) : (
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-header" aria-hidden="true" />
      )}
      <div className="space-y-0.5">
        {title && <p className="font-bold text-ink">{title}</p>}
        <div>{children}</div>
      </div>
    </div>
  );
}
