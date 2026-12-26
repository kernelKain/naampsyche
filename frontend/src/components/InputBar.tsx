import { Phone, Play, Radio, Sparkles, Square, TestTubes } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { CARRIER_PREVIEW_BY_PRESET } from "@/fixtures/acousticFixtures";
import type { ChannelType, PresetId, PresetInfo } from "@/types/api";

interface InputBarProps {
  presets: PresetInfo[];
  selectedPreset: PresetId;
  onPresetChange: (preset: PresetId) => void;
  channel: ChannelType;
  onChannelChange: (channel: ChannelType) => void;
  namesInput: string;
  onNamesInputChange: (value: string) => void;
  validationError: string | null;
  isLoading: boolean;
  onRunTest: () => void;
  onCancelRun: () => void;
  onLoadSampleShortlist: () => void;
  onLoadStressSample: () => void;
}

export function InputBar({
  presets,
  selectedPreset,
  onPresetChange,
  channel,
  onChannelChange,
  namesInput,
  onNamesInputChange,
  validationError,
  isLoading,
  onRunTest,
  onCancelRun,
  onLoadSampleShortlist,
  onLoadStressSample,
}: InputBarProps) {
  const activePresetInfo =
    presets.find((p) => p.id === selectedPreset) ?? presets[0];

  const enteredCount = namesInput
    .split(/[,\n]+/)
    .map((s) => s.trim())
    .filter(Boolean).length;

  const firstPreviewName =
    namesInput
      .split(/[,\n]+/)
      .map((s) => s.trim())
      .find(Boolean) ?? "Xyliq";

  const carrierExample = CARRIER_PREVIEW_BY_PRESET[selectedPreset].replace(
    "{name}",
    firstPreviewName.slice(0, 30),
  );

  return (
    <section
      aria-label="Acoustic test controls"
      className="rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] p-4 sm:p-5"
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0 flex-1 space-y-1.5">
            <span
              id="preset-group-label"
              className="block font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--lab-muted)]"
            >
              Naming Preset (F5)
            </span>
            <ToggleGroup
              type="single"
              value={selectedPreset}
              aria-labelledby="preset-group-label"
              onValueChange={(val) => {
                if (val) onPresetChange(val as PresetId);
              }}
            >
              {presets.map((preset) => (
                <ToggleGroupItem key={preset.id} value={preset.id}>
                  {preset.label}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
            {activePresetInfo && (
              <p className="text-xs text-[var(--lab-muted)]">
                {activePresetInfo.description}{" "}
                <span className="font-mono text-[11px] text-[var(--lab-ink)]">
                  Carrier: {carrierExample}
                </span>
              </p>
            )}
          </div>

          <div className="shrink-0 space-y-1.5">
            <span
              id="channel-group-label"
              className="block font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--lab-muted)]"
            >
              Stress Channel (R2)
            </span>
            <ToggleGroup
              type="single"
              value={channel}
              aria-labelledby="channel-group-label"
              onValueChange={(val) => {
                if (val) onChannelChange(val as ChannelType);
              }}
            >
              <ToggleGroupItem value="clean">
                <Radio className="h-3.5 w-3.5" aria-hidden="true" />
                Clean Room
              </ToggleGroupItem>
              <ToggleGroupItem value="phone_8khz">
                <Phone className="h-3.5 w-3.5" aria-hidden="true" />
                8kHz Phone Call
              </ToggleGroupItem>
            </ToggleGroup>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            onRunTest();
          }}
          noValidate
          className="space-y-3 border-t border-[var(--lab-border)] pt-4"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <label
              htmlFor="candidate-names-input"
              className="text-sm font-medium text-[var(--lab-ink)]"
            >
              Candidate names (1–5, comma or newline separated)
            </label>
            <span className="font-mono text-xs tabular-nums text-[var(--lab-muted)]">
              {enteredCount} / 5 names · 2–30 chars each
            </span>
          </div>

          <div className="flex flex-col gap-2.5 sm:flex-row">
            <input
              id="candidate-names-input"
              name="candidateNames"
              type="text"
              value={namesInput}
              onChange={(e) => onNamesInputChange(e.target.value)}
              placeholder="e.g. Xyliq, Mithra"
              aria-invalid={validationError ? "true" : "false"}
              aria-describedby={
                validationError ? "candidate-names-error" : "candidate-names-hint"
              }
              autoComplete="off"
              spellCheck={false}
              className="lab-transition h-10 min-w-0 flex-1 rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-surface)] px-3 font-mono text-sm text-[var(--lab-ink)] placeholder:text-slate-400 focus:border-[var(--lab-cta)]"
            />
            {isLoading ? (
              <Button
                type="button"
                variant="danger"
                size="lg"
                onClick={onCancelRun}
                className="shrink-0"
              >
                <Square className="h-3.5 w-3.5" aria-hidden="true" />
                Cancel Run
              </Button>
            ) : (
              <Button
                type="submit"
                variant="primary"
                size="lg"
                className="shrink-0"
              >
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                Run Telephone Test
              </Button>
            )}
          </div>

          {validationError ? (
            <p
              id="candidate-names-error"
              role="alert"
              className="rounded-[6px] border border-red-200 bg-[var(--lab-drift-bg)] px-3 py-2 text-xs font-medium text-[var(--lab-drift)]"
            >
              {validationError}
            </p>
          ) : (
            <p
              id="candidate-names-hint"
              className="text-xs text-[var(--lab-muted)]"
            >
              Allowed: letters, numbers, spaces, and{" "}
              <code className="font-mono">- &apos; . &amp;</code>. Tested blindly
              across Hindi, Tamil, Marathi, Telugu, Kannada, and Indian English.
            </p>
          )}

          <div className="flex flex-wrap items-center gap-2 pt-0.5">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={onLoadSampleShortlist}
              disabled={isLoading}
            >
              <Sparkles className="h-3.5 w-3.5 text-[var(--lab-cta)]" aria-hidden="true" />
              Try Xyliq vs Mithra
              <Badge variant="cta" className="ml-0.5 px-1.5 py-0 text-[10px]">
                FIXTURE
              </Badge>
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onLoadStressSample}
              disabled={isLoading}
            >
              <TestTubes className="h-3.5 w-3.5" aria-hidden="true" />
              Short / Typical / Long Sample
            </Button>
          </div>
        </form>
      </div>
    </section>
  );
}
