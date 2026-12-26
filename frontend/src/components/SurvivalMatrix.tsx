import {
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  ShieldAlert,
  ShieldCheck,
  Wand2,
} from "lucide-react";
import { RegionCell } from "@/components/RegionCell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { formatPct, survivalTier } from "@/lib/utils";
import type { NameResult, RegionCellResult } from "@/types/api";
import { PRISM_DISCLAIMER } from "@/types/api";

interface SurvivalMatrixProps {
  results: NameResult[];
  isLoading: boolean;
  activeAudioId: string | null;
  retryingCellKey: string | null;
  channel: string;
  onToggleAudio: (clipId: string, audioUrl: string | null, seed: string) => void;
  onInspectCell: (nameResult: NameResult, cell: RegionCellResult) => void;
  onOpenFixMyName: (nameResult: NameResult) => void;
  onRetryCell: (nameResult: NameResult, cell: RegionCellResult) => void;
}

export function SurvivalMatrix({
  results,
  isLoading,
  activeAudioId,
  retryingCellKey,
  channel,
  onToggleAudio,
  onInspectCell,
  onOpenFixMyName,
  onRetryCell,
}: SurvivalMatrixProps) {
  if (isLoading && results.length === 0) {
    return (
      <section aria-label="Loading acoustic matrix" className="space-y-4">
        {[0, 1].map((cardIdx) => (
          <div
            key={cardIdx}
            className="rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] p-4"
          >
            <div className="mb-3 flex items-center justify-between gap-3">
              <div className="h-5 w-40 rounded bg-slate-200 animate-pulse" />
              <div className="h-5 w-24 rounded bg-slate-200 animate-pulse" />
            </div>
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-28 rounded-[6px] border border-[var(--lab-border)] bg-slate-100 animate-pulse"
                />
              ))}
            </div>
          </div>
        ))}
      </section>
    );
  }

  if (results.length === 0) {
    return (
      <section
        aria-label="Empty acoustic matrix"
        className="rounded-[6px] border border-dashed border-[var(--lab-border)] bg-[var(--lab-surface)] px-6 py-10 text-center"
      >
        <p className="text-sm font-medium text-[var(--lab-ink)]">
          Enter 1–5 candidate names above or click{" "}
          <span className="font-mono text-[var(--lab-cta)]">
            Try Xyliq vs Mithra
          </span>{" "}
          to run the 6-region Telephone Test.
        </p>
        <p className="mt-1.5 text-xs text-[var(--lab-muted)]">
          Each name is spoken by 6 Indian regional voices, transcribed blindly by
          ASR, scored for letter drift, and checked for Bouba-Kiki sound symbolism
          &amp; regional risk.
        </p>
      </section>
    );
  }

  return (
    <section aria-label="6-Region Acoustic Survival Matrix" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--lab-muted)]">
        <div className="flex items-center gap-2">
          <h2 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--lab-ink)]">
            6-Region Survival Matrix ({results.length}{" "}
            {results.length === 1 ? "candidate" : "candidates"})
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px]">
          <span className="text-[var(--lab-pass)]">✓ match</span>
          <span className="text-[var(--lab-drift)] underline decoration-2 underline-offset-2">
            drift
          </span>
          <span className="text-[var(--lab-drift)] line-through decoration-2">
            omitted
          </span>
          <span className="text-[var(--lab-caution)] underline decoration-dashed underline-offset-2">
            inserted
          </span>
        </div>
      </div>

      {results.map((item) => {
        const tier = survivalTier(item.overall_survival_pct);
        const overallVariant =
          tier === "pass" ? "pass" : tier === "caution" ? "caution" : "drift";
        const prism = item.prism;
        const boubaPct = prism ? Math.round(prism.bouba_prob * 100) : 50;
        const kikiPct = prism ? Math.round(prism.kiki_prob * 100) : 50;
        const riskVariant =
          prism?.regional_risk_level === "HIGH"
            ? "drift"
            : prism?.regional_risk_level === "MODERATE"
              ? "caution"
              : "pass";

        return (
          <article
            key={item.name}
            aria-label={`Candidate ${item.name}, ranked number ${item.rank}`}
            className="rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] p-4"
          >
            <div className="flex flex-col gap-3 border-b border-[var(--lab-border)] pb-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex min-w-0 flex-wrap items-center gap-2.5">
                <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-[6px] bg-[var(--lab-ink)] px-1.5 font-mono text-xs font-semibold tabular-nums text-white">
                  #{item.rank}
                </span>
                <h3 className="min-w-0 text-lg font-semibold tracking-tight text-[var(--lab-ink)] break-words">
                  {item.name}
                </h3>
                <Badge variant={overallVariant} className="tabular-nums text-xs">
                  {formatPct(item.overall_survival_pct)} survival
                </Badge>
                <span className="font-mono text-xs tabular-nums text-[var(--lab-muted)]">
                  {item.passed_regions}/{item.total_regions} regions ≥80%
                </span>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <Button
                  variant={item.overall_survival_pct < 80 ? "primary" : "secondary"}
                  size="sm"
                  onClick={() => onOpenFixMyName(item)}
                >
                  <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Fix My Name
                </Button>
              </div>
            </div>

            {prism && (
              <div className="mt-3 flex flex-col gap-3 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-canvas)] px-3 py-2.5 lg:flex-row lg:items-center lg:justify-between">
                <div className="flex min-w-0 flex-1 flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
                  <div className="min-w-0 flex-1 max-w-[300px]">
                    <div className="mb-1 flex items-center justify-between font-mono text-[11px] tabular-nums">
                      <span className="font-medium text-[var(--lab-ink)]">
                        Bouba {boubaPct}%
                      </span>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <button
                            type="button"
                            className="inline-flex items-center gap-1 text-[10px] text-[var(--lab-muted)] hover:text-[var(--lab-ink)] cursor-pointer"
                            aria-label="Explain Bouba-Kiki sound symbolism"
                          >
                            Sound Symbolism
                            <HelpCircle className="h-3 w-3" aria-hidden="true" />
                          </button>
                        </TooltipTrigger>
                        <TooltipContent>
                          Bouba sounds feel rounded, warm, and approachable; Kiki sounds
                          feel sharp, crisp, and high-tech (sarvam-prism calibrated score).
                        </TooltipContent>
                      </Tooltip>
                      <span className="font-medium text-[var(--lab-ink)]">
                        Kiki {kikiPct}%
                      </span>
                    </div>
                    <div
                      className="flex h-2 w-full overflow-hidden rounded-full bg-slate-200"
                      role="img"
                      aria-label={`Sound symbolism: ${boubaPct}% Bouba, ${kikiPct}% Kiki`}
                    >
                      <div
                        className="bg-[var(--lab-pass)]"
                        style={{ width: `${boubaPct}%` }}
                      />
                      <div
                        className="bg-[var(--lab-cta)]"
                        style={{ width: `${kikiPct}%` }}
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-3 font-mono text-xs tabular-nums text-[var(--lab-muted)]">
                    <span>
                      Fit:{" "}
                      <strong className="text-[var(--lab-ink)]">
                        {Math.round(prism.category_fit_prob * 100)}%
                      </strong>
                    </span>
                    <span>
                      Spellability:{" "}
                      <strong className="text-[var(--lab-ink)]">
                        {Math.round(prism.spellability_prob * 100)}%
                      </strong>
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={riskVariant}>
                    {prism.regional_risk_level === "LOW" ? (
                      <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                    ) : prism.regional_risk_level === "MODERATE" ? (
                      <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                    )}
                    Regional Risk: {prism.regional_risk_level} (
                    {Math.round(prism.regional_risk_prob * 100)}%)
                  </Badge>
                  <span className="text-[11px] text-[var(--lab-muted)]">
                    {prism.disclaimer || PRISM_DISCLAIMER}
                  </span>
                </div>
              </div>
            )}

            <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
              {item.cells.map((cell) => {
                const clipId = `matrix::${item.name}::${cell.lang}::${channel}`;
                const retryKey = `${item.name}::${cell.lang}`;
                return (
                  <RegionCell
                    key={cell.lang}
                    candidateName={item.name}
                    cell={cell}
                    clipId={clipId}
                    isPlaying={activeAudioId === clipId}
                    isRetrying={retryingCellKey === retryKey}
                    onToggleAudio={() =>
                      onToggleAudio(clipId, cell.audio_url, clipId)
                    }
                    onInspectCell={() => onInspectCell(item, cell)}
                    onRetryCell={() => onRetryCell(item, cell)}
                  />
                );
              })}
            </div>

            {item.passed_regions === item.total_regions && (
              <div className="mt-2.5 flex items-center gap-1.5 text-xs text-[var(--lab-pass)]">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Survived all {item.total_regions} Indian regional voices at ≥80%.</span>
              </div>
            )}
          </article>
        );
      })}
    </section>
  );
}
