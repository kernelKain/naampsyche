import type { DiffSpan } from "@/types/api";
import { cn } from "@/lib/utils";

interface DiffTextProps {
  spans: DiffSpan[];
  fallbackText?: string;
  compact?: boolean;
  className?: string;
}

export function DiffText({
  spans,
  fallbackText = "",
  compact = false,
  className,
}: DiffTextProps) {
  if (spans.length === 0) {
    return (
      <span className={cn("font-mono text-xs text-[var(--lab-ink)] break-words", className)}>
        {fallbackText || "—"}
      </span>
    );
  }

  return (
    <span
      className={cn(
        "font-mono leading-snug break-words",
        compact ? "text-xs" : "text-sm",
        className,
      )}
    >
      {spans.map((span, idx) => {
        const key = `${span.kind}-${span.start_idx}-${idx}`;
        if (span.kind === "equal") {
          return (
            <span key={key} className="text-[var(--lab-pass)]">
              {span.heard || span.expected}
            </span>
          );
        }
        if (span.kind === "replace") {
          return (
            <span
              key={key}
              className="rounded-[2px] bg-[var(--lab-drift-bg)] px-0.5 font-semibold text-[var(--lab-drift)] underline decoration-2 underline-offset-2"
              title={`Expected "${span.expected}", heard "${span.heard}"`}
            >
              <span className="sr-only">
                drift: expected {span.expected}, heard{" "}
              </span>
              {span.heard}
            </span>
          );
        }
        if (span.kind === "delete") {
          return (
            <span
              key={key}
              className="rounded-[2px] bg-[var(--lab-drift-bg)] px-0.5 text-[var(--lab-drift)] line-through decoration-2"
              title={`Omitted "${span.expected}"`}
            >
              <span className="sr-only">omitted {span.expected}</span>
              {span.expected}
            </span>
          );
        }
        return (
          <span
            key={key}
            className="rounded-[2px] bg-[var(--lab-caution-bg)] px-0.5 text-[var(--lab-caution)] underline decoration-dashed underline-offset-2"
            title={`Inserted "${span.heard}"`}
          >
            <span className="sr-only">inserted {span.heard}</span>
            {span.heard}
          </span>
        );
      })}
    </span>
  );
}
