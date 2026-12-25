import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap transition-colors",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-border bg-muted text-foreground",
        outline: "border-border bg-white text-foreground",
        success: "border-[#C5D6BF] bg-[#E9EFE6] text-[#174B3B]",
        warning: "border-[#E9CFA0] bg-[#FBF3E0] text-[#845700]",
        danger: "border-[#E7BEB9] bg-[#FAECEA] text-[#8E2A23]",
        neutral: "border-[#DDDBD0] bg-[#F3F2EB] text-[#4C5550]",
        info: "border-[#CAD7E0] bg-[#EDF3F7] text-[#284E68]",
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
