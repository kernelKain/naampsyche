import { AudioWaveform, Phone, Radio } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { ChannelType, ModeDisclosure } from "@/types/api";

interface LabHeaderProps {
  modeDisclosure: ModeDisclosure;
  channel: ChannelType;
  channelApplied?: string | null;
}

function formatChannelBadge(channel: ChannelType, channelApplied?: string | null): string {
  if (channelApplied === "phone_8khz_wav") return "8kHz Phone · WAV Fallback";
  if (channelApplied === "phone_8khz_mulaw") return "8kHz Phone · μ-law";
  if (channelApplied === "clean_16khz_wav") return "Clean Room · 16kHz";
  return channel === "phone_8khz" ? "8kHz Phone · μ-law" : "Clean Room · 16kHz";
}

export function LabHeader({ modeDisclosure, channel, channelApplied }: LabHeaderProps) {
  const modeVariant =
    modeDisclosure === "LIVE"
      ? "pass"
      : modeDisclosure === "FALLBACK"
        ? "caution"
        : "cta";

  const isPhone = channelApplied
    ? channelApplied.startsWith("phone_")
    : channel === "phone_8khz";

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
          <Badge variant={channelApplied === "phone_8khz_wav" ? "caution" : "neutral"}>
            {isPhone ? (
              <Phone className="h-3 w-3" aria-hidden="true" />
            ) : (
              <Radio className="h-3 w-3" aria-hidden="true" />
            )}
            {formatChannelBadge(channel, channelApplied)}
          </Badge>
        </div>
      </div>
    </header>
  );
}
