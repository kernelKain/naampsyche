import {
  ArrowRight,
  Check,
  Loader2,
  Square,
  Volume2,
  Wand2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatPct } from "@/lib/utils";
import type { FixMyNameResponse, NameResult } from "@/types/api";

interface FixMyNamePanelProps {
  sourceName: string;
  baselineSurvivalPct: number;
  phase: "idle" | "mutating" | "ready" | "error";
  result: FixMyNameResponse | null;
  error: string | null;
  activeAudioId: string | null;
  onRunFixMyName: () => void;
  onToggleAudio: (clipId: string, audioUrl: string | null, seed: string) => void;
  onApplyMutation: (mutation: NameResult) => void;
}

export function FixMyNamePanel({
  sourceName,
  baselineSurvivalPct,
  phase,
  result,
  error,
  activeAudioId,
  onRunFixMyName,
  onToggleAudio,
  onApplyMutation,
}: FixMyNamePanelProps) {
  return (
    <section
      aria-label="Fix My Name auto-mutator"
      className="space-y-3 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-canvas)] p-3.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--lab-ink)]">
            Fix My Name (R3)
          </h4>
          <p className="text-xs text-[var(--lab-muted)]">
            Generates phonetic mutations and re-tests top candidates live.
          </p>
        </div>
        <Badge variant="neutral">Cap: ≤3 live tests</Badge>
      </div>

      <Button
        variant="primary"
        size="md"
        onClick={onRunFixMyName}
        disabled={phase === "mutating"}
        className="w-full"
      >
        {phase === "mutating" ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Generating &amp; testing up to 3 mutations…
          </>
        ) : (
          <>
            <Wand2 className="h-4 w-4" aria-hidden="true" />
            Fix &ldquo;{sourceName}&rdquo; Automatically
          </>
        )}
      </Button>

      {error && (
        <p
          role="alert"
          className="rounded-[6px] border border-red-200 bg-[var(--lab-drift-bg)] px-2.5 py-2 text-xs text-[var(--lab-drift)]"
        >
          {error}
        </p>
      )}

      {result && result.mutations_tested.length > 0 && (
        <div className="space-y-2.5 pt-1">
          {result.warnings.map((w, idx) => (
            <p key={idx} className="font-mono text-[11px] text-[var(--lab-muted)]">
              {w}
            </p>
          ))}

          {result.mutations_tested.map((mut) => {
            const delta = Math.round(mut.overall_survival_pct - baselineSurvivalPct);
            const firstCell = mut.cells[0];
            const clipId = `mutation::${mut.name}::${firstCell?.lang ?? "hi-IN"}`;
            const isPlaying = activeAudioId === clipId;

            return (
              <div
                key={mut.name}
                className="space-y-2 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-1.5">
                    <span className="font-mono text-sm font-semibold text-[var(--lab-ink)] break-words">
                      {mut.name}
                    </span>
                    <Badge variant={mut.overall_survival_pct >= 80 ? "pass" : "caution"}>
                      {formatPct(mut.overall_survival_pct)}
                    </Badge>
                    <span
                      className={
                        delta >= 0
                          ? "font-mono text-[11px] font-medium tabular-nums text-[var(--lab-pass)]"
                          : "font-mono text-[11px] font-medium tabular-nums text-[var(--lab-drift)]"
                      }
                    >
                      {delta >= 0 ? `+${delta}` : delta} pts
                    </span>
                  </div>
                  <span className="font-mono text-[11px] tabular-nums text-[var(--lab-muted)]">
                    {formatPct(baselineSurvivalPct)}{" "}
                    <ArrowRight className="inline h-3 w-3" aria-hidden="true" />{" "}
                    {formatPct(mut.overall_survival_pct)}
                  </span>
                </div>

                {mut.rationale && (
                  <p className="text-xs text-[var(--lab-muted)]">{mut.rationale}</p>
                )}

                <div className="flex items-center gap-2">
                  <Button
                    variant={isPlaying ? "primary" : "secondary"}
                    size="sm"
                    onClick={() =>
                      onToggleAudio(clipId, firstCell?.audio_url ?? null, clipId)
                    }
                    aria-pressed={isPlaying}
                  >
                    {isPlaying ? (
                      <>
                        <Square className="h-3 w-3" aria-hidden="true" />
                        Stop
                      </>
                    ) : (
                      <>
                        <Volume2 className="h-3 w-3" aria-hidden="true" />
                        Listen
                      </>
                    )}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => onApplyMutation(mut)}
                    className="ml-auto"
                  >
                    <Check className="h-3.5 w-3.5 text-[var(--lab-pass)]" aria-hidden="true" />
                    Apply to Shortlist
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
