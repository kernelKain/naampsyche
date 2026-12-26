import {
  AlertTriangle,
  Clock,
  Info,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { RunPhase } from "@/state/labReducer";
import type { ModeDisclosure } from "@/types/api";

interface StatusBannerProps {
  phase: RunPhase;
  modeDisclosure: ModeDisclosure;
  elapsedMs: number;
  errorMessage: string | null;
  warnings: string[];
  audioError: string | null;
  onRetry: () => void;
  onCancel: () => void;
  onSimulatePartial?: () => void;
  onSimulateSlow?: () => void;
  onSimulateError?: () => void;
}

export function StatusBanner({
  phase,
  modeDisclosure,
  elapsedMs,
  errorMessage,
  warnings,
  audioError,
  onRetry,
  onCancel,
  onSimulatePartial,
  onSimulateSlow,
  onSimulateError,
}: StatusBannerProps) {
  const seconds = (elapsedMs / 1000).toFixed(1);

  return (
    <div aria-live="polite" className="space-y-2">
      {modeDisclosure === "FIXTURE" && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-blue-200 bg-blue-50/70 px-3.5 py-2 text-xs text-[var(--lab-ink)]">
          <div className="flex min-w-0 items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-[var(--lab-cta)]" aria-hidden="true" />
            <span>
              <strong className="font-mono">FIXTURE</strong> preview mode: deterministic
              sample outputs &amp; synthetic audio tones (0 Sarvam calls). Live Sarvam
              TTS/ASR/Prism wiring connects in the next step.
            </span>
          </div>
          {onSimulatePartial && onSimulateSlow && onSimulateError && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-[10px] uppercase text-[var(--lab-muted)]">
                Inspect states:
              </span>
              <Button variant="secondary" size="sm" onClick={onSimulatePartial}>
                Partial / Retry
              </Button>
              <Button variant="secondary" size="sm" onClick={onSimulateSlow}>
                Slow (&gt;8s)
              </Button>
              <Button variant="secondary" size="sm" onClick={onSimulateError}>
                503 Error
              </Button>
            </div>
          )}
        </div>
      )}

      {(phase === "loading" || phase === "slow") && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] px-3.5 py-2.5 text-xs"
        >
          <div className="flex items-center gap-2 text-[var(--lab-ink)]">
            <Clock className="h-4 w-4 shrink-0 text-[var(--lab-cta)]" aria-hidden="true" />
            <span>
              {phase === "slow"
                ? "Still waiting on regional Sarvam voices (>8s). Completed voices will appear as soon as the batch finishes."
                : "Running 6-region TTS → ASR Telephone Test & Prism scoring…"}
            </span>
            <Badge variant={phase === "slow" ? "caution" : "neutral"} className="tabular-nums">
              {seconds}s
            </Badge>
          </div>
          <Button variant="ghost" size="sm" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      )}

      {phase === "partial" && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-amber-200 bg-[var(--lab-caution-bg)] px-3.5 py-2.5 text-xs text-[var(--lab-caution)]"
        >
          <div className="flex min-w-0 items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div className="space-y-0.5">
              <div className="flex items-center gap-1.5 font-medium">
                <Badge variant="caution">PARTIAL</Badge>
                <span>Some regional voices failed or timed out.</span>
              </div>
              {warnings.map((w, idx) => (
                <p key={idx} className="text-[var(--lab-ink)]">
                  {w}
                </p>
              ))}
            </div>
          </div>
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Re-run Batch
          </Button>
        </div>
      )}

      {phase === "error" && errorMessage && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-red-200 bg-[var(--lab-drift-bg)] px-3.5 py-2.5 text-xs text-[var(--lab-drift)]"
        >
          <div className="flex min-w-0 items-center gap-2">
            <XCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="font-medium">{errorMessage}</span>
          </div>
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </Button>
        </div>
      )}

      {audioError && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-[6px] border border-amber-200 bg-[var(--lab-caution-bg)] px-3.5 py-2 text-xs text-[var(--lab-caution)]"
        >
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{audioError}</span>
        </div>
      )}
    </div>
  );
}
