import { useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  Loader2,
  RefreshCw,
  Square,
  Volume2,
} from "lucide-react";
import { DiffText } from "@/components/DiffText";
import { FixMyNamePanel } from "@/components/FixMyNamePanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { formatPct, survivalTier, validateCandidateName } from "@/lib/utils";
import type { MutationLoopState } from "@/state/labReducer";
import type {
  ChannelType,
  NameResult,
  RegionCellResult,
  SupportedLang,
} from "@/types/api";

interface NameSurgeryDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  nameResult: NameResult | null;
  selectedCell: RegionCellResult | null;
  channel: ChannelType;
  activeAudioId: string | null;
  mutationState: MutationLoopState;
  onToggleAudio: (clipId: string, audioUrl: string | null, seed: string) => void;
  onRunSurgeryRetest: (
    originalName: string,
    editedName: string,
    targetLangs: SupportedLang[] | null,
  ) => void;
  onApplySurgeryResult: (
    originalName: string,
    updated: NameResult,
    isFullReplace: boolean,
  ) => void;
  onRunFixMyName: (nameResult: NameResult) => void;
  onApplyMutation: (sourceName: string, mutation: NameResult) => void;
}

export function NameSurgeryDrawer({
  open,
  onOpenChange,
  nameResult,
  selectedCell,
  channel,
  activeAudioId,
  mutationState,
  onToggleAudio,
  onRunSurgeryRetest,
  onApplySurgeryResult,
  onRunFixMyName,
  onApplyMutation,
}: NameSurgeryDrawerProps) {
  const [editedName, setEditedName] = useState("");
  const [scope, setScope] = useState<"single" | "all">("single");
  const [editError, setEditError] = useState<string | null>(null);

  useEffect(() => {
    if (nameResult) {
      setEditedName(nameResult.name);
      setEditError(null);
    }
  }, [nameResult, selectedCell]);

  if (!nameResult) {
    return null;
  }

  const activeCell = selectedCell ?? nameResult.cells[0] ?? null;
  const drawerClipId = activeCell
    ? `drawer::${nameResult.name}::${activeCell.lang}::${channel}`
    : "";
  const isPlaying = drawerClipId !== "" && activeAudioId === drawerClipId;

  const cellTier = survivalTier(activeCell?.survival_pct ?? null);
  const badgeVariant =
    cellTier === "pass" ? "pass" : cellTier === "caution" ? "caution" : "drift";

  const handleRetestSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const { value, error } = validateCandidateName(editedName);
    if (error || !value) {
      setEditError(error ?? "Invalid candidate name.");
      return;
    }
    setEditError(null);
    const targetLangs =
      scope === "single" && activeCell ? [activeCell.lang] : null;
    onRunSurgeryRetest(nameResult.name, value, targetLangs);
  };

  const surgeryResult = mutationState.surgeryResult;
  const surgeryFirstCell = surgeryResult?.name_result.cells[0] ?? null;
  const surgeryClipId = surgeryResult
    ? `surgery::${surgeryResult.edited_name}::${surgeryFirstCell?.lang ?? "hi-IN"}::${channel}`
    : "";
  const isSurgeryPlaying =
    surgeryClipId !== "" && activeAudioId === surgeryClipId;

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent>
        <SheetHeader>
          <div className="flex flex-wrap items-center gap-2">
            <SheetTitle>{nameResult.name}</SheetTitle>
            {activeCell && (
              <Badge variant={badgeVariant} className="tabular-nums">
                {activeCell.label} · {formatPct(activeCell.survival_pct)}
              </Badge>
            )}
          </div>
          <SheetDescription>
            Name Surgery Lab ·{" "}
            {channel === "phone_8khz" ? "8kHz Phone Call" : "Clean Room 16kHz"}
          </SheetDescription>
        </SheetHeader>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          {activeCell && (
            <section
              aria-label="Selected region acoustic evidence"
              className="space-y-3 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-canvas)] p-3.5"
            >
              <div className="flex items-center justify-between gap-2">
                <div>
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--lab-muted)]">
                    {activeCell.label} ({activeCell.lang})
                  </p>
                  <p className="font-mono text-[11px] text-[var(--lab-muted)]">
                    Voice: {activeCell.speaker}
                  </p>
                </div>
                <Button
                  variant={isPlaying ? "primary" : "secondary"}
                  size="sm"
                  onClick={() =>
                    onToggleAudio(drawerClipId, activeCell.audio_url, drawerClipId)
                  }
                  aria-pressed={isPlaying}
                >
                  {isPlaying ? (
                    <>
                      <Square className="h-3.5 w-3.5" aria-hidden="true" />
                      Stop Audio
                    </>
                  ) : (
                    <>
                      <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Play Audio
                    </>
                  )}
                </Button>
              </div>

              <div className="space-y-1.5 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] p-2.5">
                <div className="flex items-center justify-between text-[11px] text-[var(--lab-muted)]">
                  <span>Letter-level drift</span>
                  <span className="font-mono tabular-nums">
                    CER:{" "}
                    {activeCell.cer !== null
                      ? activeCell.cer.toFixed(2)
                      : "—"}
                  </span>
                </div>
                <DiffText
                  spans={activeCell.diff_spans}
                  fallbackText={activeCell.stripped_transcript}
                />
                {activeCell.raw_transcript && (
                  <p className="pt-1 font-mono text-[11px] text-[var(--lab-muted)] break-words">
                    Raw transcript: &ldquo;{activeCell.raw_transcript}&rdquo;
                  </p>
                )}
              </div>

              <p className="text-xs leading-relaxed text-[var(--lab-ink)]">
                {activeCell.explanation}
              </p>
            </section>
          )}

          <section
            aria-label="Inline 1-syllable Name Surgery edit"
            className="space-y-3 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] p-3.5"
          >
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--lab-ink)]">
                Inline 1-Syllable Surgery (R1)
              </h4>
              <p className="text-xs text-[var(--lab-muted)]">
                Swap a failing syllable and re-test immediately in place.
              </p>
            </div>

            <form onSubmit={handleRetestSubmit} noValidate className="space-y-2.5">
              <div className="space-y-1">
                <label
                  htmlFor="surgery-edit-input"
                  className="block text-xs font-medium text-[var(--lab-ink)]"
                >
                  Edited candidate name
                </label>
                <input
                  id="surgery-edit-input"
                  type="text"
                  value={editedName}
                  onChange={(e) => {
                    setEditedName(e.target.value);
                    setEditError(null);
                  }}
                  aria-invalid={editError ? "true" : "false"}
                  className="lab-transition h-9 w-full rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] px-3 font-mono text-sm text-[var(--lab-ink)] focus:border-[var(--lab-cta)]"
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <ToggleGroup
                  type="single"
                  value={scope}
                  aria-label="Re-test scope"
                  onValueChange={(v) => {
                    if (v) setScope(v as "single" | "all");
                  }}
                >
                  <ToggleGroupItem value="single">
                    {activeCell ? activeCell.label : "1 Region"}
                  </ToggleGroupItem>
                  <ToggleGroupItem value="all">All 6 Regions</ToggleGroupItem>
                </ToggleGroup>

                <Button
                  type="submit"
                  variant="secondary"
                  size="sm"
                  disabled={mutationState.surgeryPhase === "retesting"}
                >
                  {mutationState.surgeryPhase === "retesting" ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      Testing…
                    </>
                  ) : (
                    <>
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      Re-test Edit
                    </>
                  )}
                </Button>
              </div>

              {editError && (
                <p
                  role="alert"
                  className="text-xs font-medium text-[var(--lab-drift)]"
                >
                  {editError}
                </p>
              )}

              {mutationState.surgeryError && (
                <p
                  role="alert"
                  className="text-xs font-medium text-[var(--lab-drift)]"
                >
                  {mutationState.surgeryError}
                </p>
              )}
            </form>

            {surgeryResult && (
              <div className="space-y-2 rounded-[6px] border border-emerald-200 bg-[var(--lab-pass-bg)] p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                  <span className="font-mono font-semibold text-[var(--lab-ink)]">
                    {surgeryResult.original_name}{" "}
                    <ArrowRight className="inline h-3 w-3" aria-hidden="true" />{" "}
                    {surgeryResult.edited_name}
                  </span>
                  <Badge
                    variant={
                      survivalTier(surgeryResult.name_result.overall_survival_pct) ===
                      "pass"
                        ? "pass"
                        : "caution"
                    }
                    className="tabular-nums"
                  >
                    {formatPct(surgeryResult.name_result.overall_survival_pct)}
                  </Badge>
                </div>
                {surgeryFirstCell && (
                  <div className="rounded-[4px] bg-[var(--lab-surface)] px-2 py-1.5">
                    <DiffText
                      spans={surgeryFirstCell.diff_spans}
                      fallbackText={surgeryFirstCell.stripped_transcript}
                      compact
                    />
                  </div>
                )}
                <p className="text-xs text-[var(--lab-ink)]">
                  {surgeryResult.explanation}
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  {surgeryFirstCell && (
                    <Button
                      variant={isSurgeryPlaying ? "primary" : "secondary"}
                      size="sm"
                      onClick={() =>
                        onToggleAudio(
                          surgeryClipId,
                          surgeryFirstCell.audio_url,
                          surgeryClipId,
                        )
                      }
                      aria-pressed={isSurgeryPlaying}
                    >
                      {isSurgeryPlaying ? (
                        <>
                          <Square className="h-3 w-3" aria-hidden="true" />
                          Stop
                        </>
                      ) : (
                        <>
                          <Volume2 className="h-3 w-3" aria-hidden="true" />
                          Play Edit
                        </>
                      )}
                    </Button>
                  )}
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() =>
                      onApplySurgeryResult(
                        surgeryResult.original_name,
                        surgeryResult.name_result,
                        surgeryResult.name_result.cells.length >= 6,
                      )
                    }
                  >
                    <Check className="h-3.5 w-3.5 text-[var(--lab-pass)]" aria-hidden="true" />
                    Apply Edit to Matrix
                  </Button>
                </div>
              </div>
            )}
          </section>

          <FixMyNamePanel
            sourceName={nameResult.name}
            baselineSurvivalPct={nameResult.overall_survival_pct}
            phase={mutationState.mutationPhase}
            result={mutationState.mutationResult}
            error={mutationState.mutationError}
            activeAudioId={activeAudioId}
            onRunFixMyName={() => onRunFixMyName(nameResult)}
            onToggleAudio={onToggleAudio}
            onApplyMutation={(mut) => onApplyMutation(nameResult.name, mut)}
          />
        </div>
      </SheetContent>
    </Sheet>
  );
}
