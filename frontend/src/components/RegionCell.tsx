import {
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Square,
  Volume2,
  XCircle,
} from "lucide-react";
import { DiffText } from "@/components/DiffText";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn, formatPct, survivalTier } from "@/lib/utils";
import type { RegionCellResult } from "@/types/api";

interface RegionCellProps {
  candidateName: string;
  cell: RegionCellResult;
  clipId: string;
  isPlaying: boolean;
  isRetrying: boolean;
  onToggleAudio: () => void;
  onInspectCell: () => void;
  onRetryCell: () => void;
}

export function RegionCell({
  candidateName,
  cell,
  clipId,
  isPlaying,
  isRetrying,
  onToggleAudio,
  onInspectCell,
  onRetryCell,
}: RegionCellProps) {
  if (cell.status === "ERROR") {
    return (
      <article
        aria-label={`${cell.label} failed for ${candidateName}`}
        className="flex flex-col justify-between gap-2 rounded-[6px] border border-amber-300 bg-[var(--lab-caution-bg)] p-2.5"
      >
        <div className="flex items-center justify-between gap-1">
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-[var(--lab-ink)]">
              {cell.label}
            </p>
            <p className="font-mono text-[10px] text-[var(--lab-muted)]">
              {cell.lang}
            </p>
          </div>
          <Badge variant="caution" className="shrink-0 px-1.5">
            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
            ERR
          </Badge>
        </div>

        <p className="text-[11px] leading-snug text-[var(--lab-caution)]">
          {cell.error_message ?? "Voice call failed."}
        </p>

        <Button
          variant="secondary"
          size="sm"
          onClick={onRetryCell}
          disabled={isRetrying}
          aria-label={`Retry ${cell.label} voice for ${candidateName}`}
          className="w-full"
        >
          <RefreshCw
            className={cn("h-3 w-3", isRetrying && "animate-spin")}
            aria-hidden="true"
          />
          {isRetrying ? "Retrying…" : "Retry Cell"}
        </Button>
      </article>
    );
  }

  const tier = survivalTier(cell.survival_pct);
  const borderClass =
    tier === "pass"
      ? "border-[var(--lab-border)] hover:border-emerald-300"
      : tier === "caution"
        ? "border-amber-200 hover:border-amber-400"
        : "border-red-200 hover:border-red-400";

  const TierIcon =
    tier === "pass"
      ? CheckCircle2
      : tier === "caution"
        ? AlertTriangle
        : XCircle;

  const badgeVariant =
    tier === "pass" ? "pass" : tier === "caution" ? "caution" : "drift";

  return (
    <article
      className={cn(
        "lab-transition flex flex-col justify-between gap-2 rounded-[6px] border bg-[var(--lab-surface)] p-2.5",
        borderClass,
      )}
    >
      <div className="flex items-start justify-between gap-1">
        <div className="min-w-0">
          <p className="truncate text-xs font-semibold text-[var(--lab-ink)]">
            {cell.label}
          </p>
          <p className="font-mono text-[10px] text-[var(--lab-muted)]">
            {cell.lang}
          </p>
        </div>
        <Badge variant={badgeVariant} className="shrink-0 tabular-nums px-1.5">
          <TierIcon className="h-3 w-3" aria-hidden="true" />
          {formatPct(cell.survival_pct)}
        </Badge>
      </div>

      <button
        type="button"
        onClick={onInspectCell}
        aria-label={`Open Name Surgery for ${candidateName} in ${cell.label}, survival ${formatPct(cell.survival_pct)}, heard ${cell.stripped_transcript || "nothing"}`}
        className="lab-transition group flex flex-1 flex-col items-start gap-1 rounded-[4px] bg-slate-50/80 px-2 py-1.5 text-left hover:bg-slate-100 cursor-pointer"
      >
        <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--lab-muted)]">
          ASR heard
        </span>
        <DiffText
          spans={cell.diff_spans}
          fallbackText={cell.stripped_transcript}
          compact
        />
        <span className="mt-auto pt-1 text-[11px] font-medium text-[var(--lab-cta)] group-hover:underline">
          Inspect surgery →
        </span>
      </button>

      <div className="flex items-center justify-between gap-1.5 pt-0.5">
        <Button
          variant={isPlaying ? "primary" : "secondary"}
          size="sm"
          onClick={onToggleAudio}
          aria-pressed={isPlaying}
          aria-label={
            isPlaying
              ? `Stop ${cell.label} audio for ${candidateName}`
              : `Play ${cell.label} audio for ${candidateName}`
          }
          data-clip-id={clipId}
          className="h-7 flex-1 px-2 text-[11px]"
        >
          {isPlaying ? (
            <>
              <Square className="h-3 w-3" aria-hidden="true" />
              Stop
            </>
          ) : (
            <>
              <Volume2 className="h-3 w-3" aria-hidden="true" />
              Play
            </>
          )}
        </Button>
        {cell.cache_hit && (
          <span
            className="font-mono text-[10px] text-[var(--lab-muted)]"
            title="Served from SHA-1 audio cache"
          >
            CACHED
          </span>
        )}
      </div>
    </article>
  );
}
