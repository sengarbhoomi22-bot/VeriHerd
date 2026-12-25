import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-sm border px-2 py-0.5 text-[11px] font-semibold leading-tight whitespace-nowrap transition-colors",
  {
    variants: {
      variant: {
        default: "border-ink bg-ink text-surface",
        secondary: "border-rule-strong bg-secondary text-ink",
        outline: "border-ink/70 bg-surface text-ink",
        gold: "border-ink bg-accent-gold text-ink font-bold",
        success: "border-[#9AB58E] bg-success text-success-ink",
        warning: "border-[#C99B17] bg-amber-soft text-[#5C3F00]",
        danger: "border-urgent bg-red-soft text-[#7D2418]",
        neutral: "border-rule-strong bg-[#F3ECDF] text-[#4A423B]",
        info: "border-[#8FA7B5] bg-[#E8F0F3] text-[#1E3F52]",
      },
    },
    defaultVariants: {
      variant: "secondary",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <div className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
