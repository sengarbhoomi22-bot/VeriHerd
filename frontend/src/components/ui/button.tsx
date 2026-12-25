import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-sm text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:ring-offset-canvas disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0 cursor-pointer",
  {
    variants: {
      variant: {
        /* design_new.md primary action: dark ink fill, light text */
        default:
          "border-2 border-ink bg-ink text-surface hover:bg-[#3F2A22] active:bg-[#1E130F]",
        /* Secondary high-emphasis outlined action: warm surface, 2px dark border */
        outline:
          "border-2 border-ink bg-surface text-ink hover:bg-secondary active:bg-[#E7DEC9]",
        /* Forest green utility action */
        forest:
          "border-2 border-deep-green bg-header text-surface hover:bg-deep-green active:bg-[#1A3525]",
        /* Golden-yellow priority highlight action */
        accent:
          "border-2 border-ink bg-accent-gold text-ink hover:bg-[#E0A714] active:bg-[#CA9610]",
        /* Urgent / destructive action */
        destructive:
          "border-2 border-urgent bg-urgent text-surface hover:bg-[#8E3224] active:bg-[#77281C]",
        secondary:
          "border border-rule-strong bg-secondary text-ink hover:bg-[#E6DCCB]",
        ghost:
          "border border-transparent text-ink hover:bg-secondary/80",
        link: "text-header underline underline-offset-4 hover:text-ink font-semibold",
      },
      size: {
        default: "h-10 px-4 py-2",
        sm: "h-9 px-3 text-xs",
        lg: "min-h-[44px] h-11 px-5 text-sm",
        touch: "min-h-[44px] px-4 py-2.5 text-sm",
        icon: "min-h-[40px] min-w-[40px] h-10 w-10",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

export { Button, buttonVariants };
