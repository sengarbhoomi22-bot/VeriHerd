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
        "flex items-start gap-3 rounded-lg border px-4 py-3 text-xs leading-relaxed",
        isAmber
          ? "border-[#E9CFA0] bg-[#FBF6EA] text-[#6D4800]"
          : "border-[#CFD9CA] bg-[#F1F5EE] text-[#1D4033]",
        className
      )}
    >
      {isAmber ? (
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#9A6700]" />
      ) : title ? (
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-forest" />
      ) : (
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-forest" />
      )}
      <div className="space-y-0.5">
        {title && <p className="font-semibold">{title}</p>}
        <div>{children}</div>
      </div>
    </div>
  );
}
