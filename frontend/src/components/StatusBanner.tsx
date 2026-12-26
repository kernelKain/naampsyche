import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { RunPhase } from "@/state/labReducer";
import type { ModeDisclosure, TelephoneTestResponse } from "@/types/api";

interface StatusBannerProps {
  phase: RunPhase;
  backendMode: ModeDisclosure;
  backendUnavailable: boolean;
  response: TelephoneTestResponse | null;
  elapsedMs: number;
  errorMessage: string | null;
  errorCode: number | null;
  audioError: string | null;
  onRetry: () => void;
  onCancel: () => void;
}

export function StatusBanner({
  phase,
  backendMode,
  backendUnavailable,
  response,
  elapsedMs,
  errorMessage,
  errorCode,
  audioError,
  onRetry,
  onCancel,
}: StatusBannerProps) {
  const seconds = (elapsedMs / 1000).toFixed(1);
  const warnings = response?.warnings ?? [];
  const cacheHits = response
    ? response.results.reduce(
        (sum, nr) => sum + nr.cells.filter((c) => c.cache_hit).length,
        0,
      )
    : 0;

  return (
    <div aria-live="polite" className="space-y-2">
      {(backendMode === "FIXTURE" || backendUnavailable) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-blue-200 bg-blue-50/70 px-3.5 py-2 text-xs text-[var(--lab-ink)]">
          <div className="flex min-w-0 items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-[var(--lab-cta)]" aria-hidden="true" />
            <span>
              <strong className="font-mono">FIXTURE</strong> mode active:{" "}
              {backendUnavailable
                ? "FastAPI backend is unreachable; showing deterministic fixture previews (0 Sarvam calls)."
                : "Backend reported unconfigured Sarvam API key; showing deterministic fixture previews."}
            </span>
          </div>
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
                : "Running 6-region Sarvam TTS → ASR Telephone Test & Prism scoring…"}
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

      {phase === "success" && response && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] px-3.5 py-2 text-xs text-[var(--lab-muted)]"
        >
          <div className="flex flex-wrap items-center gap-2">
            {response.mode_disclosure === "FALLBACK" ? (
              <Badge variant="caution">FALLBACK</Badge>
            ) : response.mode_disclosure === "LIVE" ? (
              <Badge variant="pass">
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                LIVE
              </Badge>
            ) : (
              <Badge variant="cta">FIXTURE</Badge>
            )}
            <span className="font-mono tabular-nums text-[var(--lab-ink)]">
              {(response.timing_ms / 1000).toFixed(2)}s
            </span>
            <span>·</span>
            <span className="font-mono tabular-nums">
              {response.upstream_calls_used} upstream{" "}
              {response.upstream_calls_used === 1 ? "call" : "calls"}
            </span>
            {cacheHits > 0 && (
              <>
                <span>·</span>
                <span className="font-mono tabular-nums text-[var(--lab-pass)]">
                  {cacheHits} cached
                </span>
              </>
            )}
            <span>·</span>
            <span className="font-mono">{response.channel_applied}</span>
          </div>
          {warnings.length > 0 && (
            <span className="text-[var(--lab-caution)]">{warnings[0]}</span>
          )}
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
                <Badge variant="caution">
                  {response?.mode_disclosure === "FALLBACK" ? "PARTIAL · FALLBACK" : "PARTIAL"}
                </Badge>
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
          {errorCode !== 402 && (
            <Button variant="secondary" size="sm" onClick={onRetry}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Retry
            </Button>
          )}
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
