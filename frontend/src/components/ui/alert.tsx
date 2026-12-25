import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/utils";

const alertVariants = cva(
  "relative flex items-start gap-3 rounded-sm border-2 px-4 py-3 text-xs leading-relaxed",
  {
    variants: {
      variant: {
        info: "border-header/50 bg-sidebar/55 text-ink",
        success: "border-header bg-success text-success-ink",
        warning: "border-ink bg-mustard-soft text-ink",
        urgent: "border-urgent bg-red-soft text-[#6D1E14]",
      },
    },
    defaultVariants: {
      variant: "info",
    },
  }
);

const ICONS = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  urgent: ShieldAlert,
};

export interface AlertProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof alertVariants> {
  title?: string;
}

const Alert = React.forwardRef<HTMLDivElement, AlertProps>(
  ({ className, variant = "info", title, children, ...props }, ref) => {
    const key = variant ?? "info";
    const Icon = ICONS[key];
    return (
      <div
        ref={ref}
        role={key === "urgent" ? "alert" : "status"}
        className={cn(alertVariants({ variant }), className)}
        {...props}
      >
        <Icon
          className={cn(
            "mt-0.5 h-4 w-4 shrink-0",
            key === "urgent"
              ? "text-urgent"
              : key === "warning"
              ? "text-amber-muted"
              : "text-header"
          )}
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1 space-y-0.5">
          {title && <p className="font-bold text-ink">{title}</p>}
          <div>{children}</div>
        </div>
      </div>
    );
  }
);
Alert.displayName = "Alert";

export { Alert, alertVariants };
