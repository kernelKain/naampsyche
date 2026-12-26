import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-[6px] border px-2 py-0.5 font-mono text-[11px] font-medium leading-4 tracking-tight",
  {
    variants: {
      variant: {
        neutral: "bg-slate-100 text-[var(--lab-ink)] border-[var(--lab-border)]",
        pass: "bg-[var(--lab-pass-bg)] text-[var(--lab-pass)] border-emerald-200",
        drift: "bg-[var(--lab-drift-bg)] text-[var(--lab-drift)] border-red-200",
        caution: "bg-[var(--lab-caution-bg)] text-[var(--lab-caution)] border-amber-200",
        cta: "bg-blue-50 text-[var(--lab-cta)] border-blue-200",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
