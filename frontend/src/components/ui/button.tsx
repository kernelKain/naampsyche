import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "lab-transition inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-[6px] text-sm font-medium disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary:
          "bg-[var(--lab-cta)] text-white hover:bg-[var(--lab-cta-hover)] border border-[var(--lab-cta)]",
        secondary:
          "bg-[var(--lab-surface)] text-[var(--lab-ink)] border border-[var(--lab-border)] hover:bg-slate-50",
        ghost:
          "bg-transparent text-[var(--lab-muted)] hover:bg-slate-100 hover:text-[var(--lab-ink)]",
        danger:
          "bg-[var(--lab-drift-bg)] text-[var(--lab-drift)] border border-red-200 hover:bg-red-100",
      },
      size: {
        sm: "h-8 px-2.5 text-xs",
        md: "h-9 px-3.5 text-sm",
        lg: "h-10 px-4 text-sm",
        icon: "h-8 w-8 p-0",
      },
    },
    defaultVariants: {
      variant: "secondary",
      size: "md",
    },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, type = "button", ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        type={asChild ? undefined : type}
        {...props}
      />
    );
  },
);
Button.displayName = "Button";
