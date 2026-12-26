/** Single-source-of-truth TypeScript mirror of backend/app/schemas.py */

export type ChannelType = "clean" | "phone_8khz";
export type PresetId = "startup" | "creator" | "d2c" | "app_tagline";
export type ModeDisclosure = "LIVE" | "FIXTURE" | "FALLBACK";
export type RunStatus = "COMPLETE" | "PARTIAL" | "ERROR";
export type CellStatus = "OK" | "ERROR";
export type DiffOpKind = "equal" | "replace" | "delete" | "insert";
export type RiskLevel = "LOW" | "MODERATE" | "HIGH";

export const SUPPORTED_LANGS = [
  "hi-IN",
  "ta-IN",
  "mr-IN",
  "te-IN",
  "kn-IN",
  "en-IN",
] as const;

export type SupportedLang = (typeof SUPPORTED_LANGS)[number];

export const PRISM_DISCLAIMER =
  "Probabilistic check — confirm with a native speaker.";

export interface TelephoneTestRequest {
  names: string[];
  preset_id: PresetId;
  channel: ChannelType;
}

export interface NameSurgeryRetestRequest {
  original_name: string;
  edited_name: string;
  preset_id: PresetId;
  channel: ChannelType;
  target_langs?: SupportedLang[] | null;
}

export interface FailingCellSummary {
  lang: SupportedLang;
  heard: string;
  survival_pct: number;
}

export interface FixMyNameRequest {
  name: string;
  preset_id: PresetId;
  channel: ChannelType;
  baseline_survival_pct: number;
  failing_cells: FailingCellSummary[];
  max_mutations?: number;
}

export interface DiffSpan {
  kind: DiffOpKind;
  expected: string;
  heard: string;
  start_idx: number;
  end_idx: number;
}

export interface RegionCellResult {
  lang: SupportedLang;
  label: string;
  speaker: string;
  status: CellStatus;
  audio_sha1: string | null;
  audio_url: string | null;
  raw_transcript: string;
  stripped_transcript: string;
  strip_matched: boolean;
  cer: number | null;
  survival_pct: number | null;
  diff_spans: DiffSpan[];
  failed_indices: number[];
  explanation: string;
  cache_hit: boolean;
  latency_ms: number;
  error_message: string | null;
}

export interface PrismAssessment {
  status: CellStatus;
  bouba_prob: number;
  kiki_prob: number;
  sound_choice: "bouba" | "kiki" | "unknown";
  category_fit_prob: number;
  regional_risk_prob: number;
  regional_risk_level: RiskLevel;
  spellability_prob: number;
  disclaimer: string;
  latency_ms: number;
  error_message: string | null;
}

export interface NameResult {
  name: string;
  rank: number;
  overall_survival_pct: number;
  passed_regions: number;
  total_regions: number;
  cells: RegionCellResult[];
  prism: PrismAssessment | null;
  rationale: string | null;
}

export interface TelephoneTestResponse {
  run_id: string;
  status: RunStatus;
  preset_id: PresetId;
  channel_requested: ChannelType;
  channel_applied: string;
  mode_disclosure: ModeDisclosure;
  timing_ms: number;
  upstream_calls_used: number;
  results: NameResult[];
  warnings: string[];
}

export interface NameSurgeryRetestResponse {
  run_id: string;
  status: RunStatus;
  original_name: string;
  edited_name: string;
  channel_applied: string;
  mode_disclosure: ModeDisclosure;
  timing_ms: number;
  upstream_calls_used: number;
  name_result: NameResult;
  explanation: string;
  failed_spans: DiffSpan[];
}

export interface FixMyNameResponse {
  run_id: string;
  status: RunStatus;
  source_name: string;
  baseline_survival_pct: number;
  channel_applied: string;
  mode_disclosure: ModeDisclosure;
  timing_ms: number;
  upstream_calls_used: number;
  mutations_tested: NameResult[];
  best_mutation: NameResult | null;
  warnings: string[];
}

export interface RegionVoiceInfo {
  lang: SupportedLang;
  label: string;
  speaker: string;
}

export interface PresetInfo {
  id: PresetId;
  label: string;
  description: string;
  prism_category: string;
  carrier_version: string;
}

export interface SampleShortlist {
  label: string;
  names: string[];
  preset_id: PresetId;
  channel: ChannelType;
  disclosure: ModeDisclosure;
}

export interface PresetsResponse {
  presets: PresetInfo[];
  languages: RegionVoiceInfo[];
  sample_shortlist: SampleShortlist;
}

export interface HealthResponse {
  status: "ok";
  git_sha: string;
  mode: ModeDisclosure;
  active_channel_capability: string;
  cache_entries: number;
}
