import { AudioWaveform, Phone, Radio } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { ChannelType, ModeDisclosure } from "@/types/api";

interface LabHeaderProps {
  modeDisclosure: ModeDisclosure;
  channel: ChannelType;
}

export function LabHeader({ modeDisclosure, channel }: LabHeaderProps) {
  const modeVariant =
    modeDisclosure === "LIVE"
      ? "pass"
      : modeDisclosure === "FALLBACK"
        ? "caution"
        : "cta";

  return (
    <header className="border-b border-[var(--lab-border)] bg-[var(--lab-surface)]">
      <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-2.5">
          <div
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] border border-[var(--lab-border)] bg-[var(--lab-ink)] text-white"
            aria-hidden="true"
          >
            <AudioWaveform className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="text-base font-semibold tracking-tight text-[var(--lab-ink)]">
                NaamPsyche
              </h1>
              <span className="hidden font-mono text-[11px] text-[var(--lab-muted)] sm:inline">
                ACOUSTIC LAB
              </span>
            </div>
            <p className="truncate text-xs text-[var(--lab-muted)]">
              6-Region Indian TTS → ASR Brand Telephone Test
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={modeVariant} aria-label={`Data mode: ${modeDisclosure}`}>
            {modeDisclosure}
          </Badge>
          <Badge variant="neutral">
            {channel === "phone_8khz" ? (
              <>
                <Phone className="h-3 w-3" aria-hidden="true" />
                8kHz Phone · μ-law
              </>
            ) : (
              <>
                <Radio className="h-3 w-3" aria-hidden="true" />
                Clean Room · 16kHz
              </>
            )}
          </Badge>
        </div>
      </div>
    </header>
  );
}
