import * as React from "react";
import { cn } from "@/lib/utils";

function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-sm border border-rule/80 bg-[#EAE2D3]",
        className
      )}
      aria-hidden="true"
      {...props}
    />
  );
}

export { Skeleton };
