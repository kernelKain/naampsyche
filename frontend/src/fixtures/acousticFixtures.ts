/**
 * Representative FIXTURE datasets for fixture-mode visual, responsive, and keyboard verification.
 * All fixture responses carry mode_disclosure: "FIXTURE" and mirror backend/app/schemas.py.
 */

import type {
  ChannelType,
  DiffSpan,
  FixMyNameResponse,
  NameResult,
  NameSurgeryRetestResponse,
  PresetId,
  PresetInfo,
  PresetsResponse,
  PrismAssessment,
  RegionCellResult,
  RegionVoiceInfo,
  SupportedLang,
  TelephoneTestResponse,
} from "@/types/api";
import { PRISM_DISCLAIMER } from "@/types/api";

export const DEFAULT_PRESETS: PresetInfo[] = [
  {
    id: "startup",
    label: "Startup / SaaS",
    description:
      "Tech & consumer apps tested inside regional 'Our new app is called...' carriers.",
    prism_category: "Indian consumer technology startup or mobile app",
    carrier_version: "startup-v1",
  },
  {
    id: "creator",
    label: "Creator / Podcast",
    description:
      "Podcast, channel, and newsletter names tested for word-of-mouth spoken recall.",
    prism_category: "Indian podcast, YouTube channel, or creator media brand",
    carrier_version: "creator-v1",
  },
  {
    id: "d2c",
    label: "D2C / Consumer Brand",
    description:
      "Packaged goods, wellness, food, and retail brands tested for shelf-to-speech recall.",
    prism_category: "Indian D2C consumer goods, wellness, or food brand",
    carrier_version: "d2c-v1",
  },
  {
    id: "app_tagline",
    label: "App + 3-Word Tagline",
    description:
      "Short app name paired with a crisp 2–3 word spoken hook (up to 30 chars).",
    prism_category: "Indian mobile app name with a short spoken tagline",
    carrier_version: "app_tagline-v1",
  },
];

export const DEFAULT_LANGUAGES: RegionVoiceInfo[] = [
  { lang: "hi-IN", label: "Hindi", speaker: "shubh_hi_ecomm" },
  { lang: "ta-IN", label: "Tamil", speaker: "gokul_ta_narration" },
  { lang: "mr-IN", label: "Marathi", speaker: "ishita_mr_conversational" },
  { lang: "te-IN", label: "Telugu", speaker: "kavitha_te_conversation" },
  { lang: "kn-IN", label: "Kannada", speaker: "chaitra_kn_conversation" },
  { lang: "en-IN", label: "English (IN)", speaker: "simran_en_conversation" },
];

export const DEFAULT_PRESETS_RESPONSE: PresetsResponse = {
  presets: DEFAULT_PRESETS,
  languages: DEFAULT_LANGUAGES,
  sample_shortlist: {
    label: "Try Xyliq vs Mithra",
    names: ["Xyliq", "Mithra"],
    preset_id: "startup",
    channel: "phone_8khz",
    disclosure: "FIXTURE",
  },
};

export const CARRIER_PREVIEW_BY_PRESET: Record<PresetId, string> = {
  startup: 'Our new app is called "{name}" today.',
  creator: 'Welcome to the "{name}" podcast today.',
  d2c: 'Our new brand is called "{name}" today.',
  app_tagline: 'Try "{name}" right now.',
};

function makeCell(
  voice: RegionVoiceInfo,
  params: {
    raw: string;
    stripped: string;
    survival: number;
    diff_spans: DiffSpan[];
    failed_indices: number[];
    explanation: string;
    latency_ms: number;
    status?: "OK" | "ERROR";
    error_message?: string | null;
  },
): RegionCellResult {
  const isErr = params.status === "ERROR";
  return {
    lang: voice.lang,
    label: voice.label,
    speaker: voice.speaker,
    status: isErr ? "ERROR" : "OK",
    audio_sha1: null,
    audio_url: null,
    raw_transcript: isErr ? "" : params.raw,
    stripped_transcript: isErr ? "" : params.stripped,
    strip_matched: !isErr,
    cer: isErr ? null : Number(((100 - params.survival) / 100).toFixed(3)),
    survival_pct: isErr ? null : params.survival,
    diff_spans: isErr ? [] : params.diff_spans,
    failed_indices: isErr ? [] : params.failed_indices,
    explanation: isErr
      ? "Voice clip did not complete within the 8s upstream timeout."
      : params.explanation,
    cache_hit: false,
    latency_ms: params.latency_ms,
    error_message: params.error_message ?? null,
  };
}

function makePrism(partial: Partial<PrismAssessment>): PrismAssessment {
  return {
    status: "OK",
    bouba_prob: 0.5,
    kiki_prob: 0.5,
    sound_choice: "bouba",
    category_fit_prob: 0.78,
    regional_risk_prob: 0.14,
    regional_risk_level: "LOW",
    spellability_prob: 0.86,
    disclaimer: PRISM_DISCLAIMER,
    latency_ms: 410,
    error_message: null,
    ...partial,
  };
}

function buildXyliqResult(channel: ChannelType): NameResult {
  const phone = channel === "phone_8khz";
  const [hi, ta, mr, te, kn, en] = DEFAULT_LANGUAGES;
  const cells: RegionCellResult[] = [
    makeCell(hi, {
      raw: phone ? "hamara naya app sailik hai" : "hamara naya app zailik hai",
      stripped: phone ? "sailik" : "zailik",
      survival: phone ? 40 : 60,
      diff_spans: phone
        ? [
            { kind: "replace", expected: "Xy", heard: "Sai", start_idx: 0, end_idx: 2 },
            { kind: "equal", expected: "li", heard: "li", start_idx: 2, end_idx: 4 },
            { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
          ]
        : [
            { kind: "replace", expected: "Xy", heard: "Zai", start_idx: 0, end_idx: 2 },
            { kind: "equal", expected: "li", heard: "li", start_idx: 2, end_idx: 4 },
            { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
          ],
      failed_indices: [0, 1, 4],
      explanation:
        'Initial "Xy" collapsed into "Sai/Zai" and trailing "q" normalized to "k" under Indic ASR.',
      latency_ms: 1120,
    }),
    makeCell(ta, {
      raw: phone ? "engal pudhiya app silik aagum" : "engal pudhiya app sailik aagum",
      stripped: phone ? "silik" : "sailik",
      survival: phone ? 40 : 55,
      diff_spans: [
        { kind: "replace", expected: "Xy", heard: phone ? "Si" : "Sai", start_idx: 0, end_idx: 2 },
        { kind: "equal", expected: "li", heard: "li", start_idx: 2, end_idx: 4 },
        { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
      ],
      failed_indices: [0, 1, 4],
      explanation:
        'Tamil phonotactics softened initial "Xy" to "Si" and dropped the rare terminal "q".',
      latency_ms: 1290,
    }),
    makeCell(mr, {
      raw: phone ? "aamche navin app zailik aahe" : "aamche navin app zylik aahe",
      stripped: phone ? "zailik" : "zylik",
      survival: phone ? 50 : 68,
      diff_spans: [
        { kind: "replace", expected: "X", heard: "Z", start_idx: 0, end_idx: 1 },
        { kind: "replace", expected: "y", heard: phone ? "ai" : "y", start_idx: 1, end_idx: 2 },
        { kind: "equal", expected: "li", heard: "li", start_idx: 2, end_idx: 4 },
        { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
      ],
      failed_indices: [0, 4],
      explanation:
        'Leading "X" is transcribed as "Z" and ending "q" is consistently spelled "k".',
      latency_ms: 1080,
    }),
    makeCell(te, {
      raw: phone ? "maa kotta app peru kailik andi" : "maa kotta app peru zailik andi",
      stripped: phone ? "kailik" : "zailik",
      survival: phone ? 35 : 60,
      diff_spans: [
        { kind: "replace", expected: "Xy", heard: phone ? "Kai" : "Zai", start_idx: 0, end_idx: 2 },
        { kind: "equal", expected: "li", heard: "li", start_idx: 2, end_idx: 4 },
        { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
      ],
      failed_indices: [0, 1, 4],
      explanation:
        '8kHz phone compression caused the "Xy" onset to drift into a hard "Kai" stop.',
      latency_ms: 1240,
    }),
    makeCell(kn, {
      raw: phone ? "namma hosa app hesaru silik aagide" : "namma hosa app hesaru zailik aagide",
      stripped: phone ? "silik" : "zailik",
      survival: phone ? 45 : 62,
      diff_spans: [
        { kind: "replace", expected: "Xy", heard: phone ? "Si" : "Zai", start_idx: 0, end_idx: 2 },
        { kind: "equal", expected: "li", heard: "li", start_idx: 2, end_idx: 4 },
        { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
      ],
      failed_indices: [0, 1, 4],
      explanation:
        'Both "X" and "q" lack direct phonetic anchors in spoken Kannada carrier playback.',
      latency_ms: 1180,
    }),
    makeCell(en, {
      raw: phone ? "our new app is called zylik today" : "our new app is called zyliq today",
      stripped: phone ? "zylik" : "zyliq",
      survival: phone ? 60 : 80,
      diff_spans: phone
        ? [
            { kind: "replace", expected: "X", heard: "Z", start_idx: 0, end_idx: 1 },
            { kind: "equal", expected: "yli", heard: "yli", start_idx: 1, end_idx: 4 },
            { kind: "replace", expected: "q", heard: "k", start_idx: 4, end_idx: 5 },
          ]
        : [
            { kind: "replace", expected: "X", heard: "Z", start_idx: 0, end_idx: 1 },
            { kind: "equal", expected: "yliq", heard: "yliq", start_idx: 1, end_idx: 5 },
          ],
      failed_indices: phone ? [0, 4] : [0],
      explanation:
        'Even in Indian English, "X" defaults to "Z" when heard cold over a phone line.',
      latency_ms: 940,
    }),
  ];

  const overall = phone ? 45.0 : 64.2;
  return {
    name: "Xyliq",
    rank: 2,
    overall_survival_pct: overall,
    passed_regions: 0,
    total_regions: 6,
    cells,
    prism: makePrism({
      bouba_prob: 0.14,
      kiki_prob: 0.86,
      sound_choice: "kiki",
      category_fit_prob: 0.62,
      regional_risk_prob: 0.42,
      regional_risk_level: "MODERATE",
      spellability_prob: 0.24,
    }),
    rationale: null,
  };
}

function buildMithraResult(channel: ChannelType): NameResult {
  const phone = channel === "phone_8khz";
  const [hi, ta, mr, te, kn, en] = DEFAULT_LANGUAGES;
  const cells: RegionCellResult[] = [
    makeCell(hi, {
      raw: "hamara naya app mitra hai",
      stripped: "mitra",
      survival: 96,
      diff_spans: [{ kind: "equal", expected: "Mithra", heard: "mitra", start_idx: 0, end_idx: 6 }],
      failed_indices: [],
      explanation: 'Benign Indic romanization variant ("th" → "t") forgiven by CER normalizer.',
      latency_ms: 990,
    }),
    makeCell(ta, {
      raw: "engal pudhiya app mithra aagum",
      stripped: "mithra",
      survival: 100,
      diff_spans: [{ kind: "equal", expected: "Mithra", heard: "mithra", start_idx: 0, end_idx: 6 }],
      failed_indices: [],
      explanation: "Exact phonetic and spelling recovery across Tamil carrier playback.",
      latency_ms: 1060,
    }),
    makeCell(mr, {
      raw: "aamche navin app mitra aahe",
      stripped: "mitra",
      survival: 95,
      diff_spans: [{ kind: "equal", expected: "Mithra", heard: "mitra", start_idx: 0, end_idx: 6 }],
      failed_indices: [],
      explanation: 'Clean recovery; single aspirated "th"/"t" variant within tolerance.',
      latency_ms: 970,
    }),
    makeCell(te, {
      raw: phone ? "maa kotta app peru mithra andi" : "maa kotta app peru mithra andi",
      stripped: "mithra",
      survival: phone ? 94 : 100,
      diff_spans: [{ kind: "equal", expected: "Mithra", heard: "mithra", start_idx: 0, end_idx: 6 }],
      failed_indices: [],
      explanation: "Open syllables survive 8kHz telephony filtering cleanly in Telugu.",
      latency_ms: 1110,
    }),
    makeCell(kn, {
      raw: "namma hosa app hesaru mithra aagide",
      stripped: "mithra",
      survival: phone ? 91 : 98,
      diff_spans: [{ kind: "equal", expected: "Mithra", heard: "mithra", start_idx: 0, end_idx: 6 }],
      failed_indices: [],
      explanation: "Consistent consonant clarity in Kannada carrier speech.",
      latency_ms: 1050,
    }),
    makeCell(en, {
      raw: "our new app is called mithra today",
      stripped: "mithra",
      survival: 100,
      diff_spans: [{ kind: "equal", expected: "Mithra", heard: "mithra", start_idx: 0, end_idx: 6 }],
      failed_indices: [],
      explanation: "Exact match in Indian English.",
      latency_ms: 880,
    }),
  ];

  return {
    name: "Mithra",
    rank: 1,
    overall_survival_pct: phone ? 96.0 : 98.2,
    passed_regions: 6,
    total_regions: 6,
    cells,
    prism: makePrism({
      bouba_prob: 0.72,
      kiki_prob: 0.28,
      sound_choice: "bouba",
      category_fit_prob: 0.89,
      regional_risk_prob: 0.08,
      regional_risk_level: "LOW",
      spellability_prob: 0.93,
    }),
    rationale: null,
  };
}

function buildVayuResult(channel: ChannelType): NameResult {
  const phone = channel === "phone_8khz";
  const cells = DEFAULT_LANGUAGES.map((voice, idx) =>
    makeCell(voice, {
      raw: `carrier vayu tail`,
      stripped: idx === 1 && phone ? "vaayu" : "vayu",
      survival: idx === 1 && phone ? 94 : 100,
      diff_spans: [
        {
          kind: "equal",
          expected: "Vayu",
          heard: idx === 1 && phone ? "vaayu" : "vayu",
          start_idx: 0,
          end_idx: 4,
        },
      ],
      failed_indices: [],
      explanation:
        idx === 1 && phone
          ? 'Long vowel "aa"/"a" variant normalized as benign Indic romanization.'
          : "Short two-syllable CV structure survived intact.",
      latency_ms: 890 + idx * 45,
    }),
  );

  return {
    name: "Vayu",
    rank: 1,
    overall_survival_pct: phone ? 99.0 : 100.0,
    passed_regions: 6,
    total_regions: 6,
    cells,
    prism: makePrism({
      bouba_prob: 0.81,
      kiki_prob: 0.19,
      sound_choice: "bouba",
      category_fit_prob: 0.91,
      regional_risk_prob: 0.06,
      regional_risk_level: "LOW",
      spellability_prob: 0.96,
    }),
    rationale: null,
  };
}

function buildLongNameResult(channel: ChannelType): NameResult {
  const phone = channel === "phone_8khz";
  const name = "QuickPay Bharat Express";
  const [hi, ta, mr, te, kn, en] = DEFAULT_LANGUAGES;
  const cells: RegionCellResult[] = [
    makeCell(hi, {
      raw: "hamara naya app quickpay bharat express hai",
      stripped: "quickpay bharat express",
      survival: phone ? 88 : 96,
      diff_spans: [
        { kind: "equal", expected: "QuickPay Bharat Express", heard: "quickpay bharat express", start_idx: 0, end_idx: 23 },
      ],
      failed_indices: [],
      explanation: "Multi-word phrase survived Hindi playback with minor pacing compression.",
      latency_ms: 1320,
    }),
    makeCell(ta, {
      raw: "engal pudhiya app kwikpe bharat expres aagum",
      stripped: "kwikpe bharat expres",
      survival: phone ? 74 : 84,
      diff_spans: [
        { kind: "replace", expected: "QuickPay", heard: "kwikpe", start_idx: 0, end_idx: 8 },
        { kind: "equal", expected: " Bharat Expres", heard: " bharat expres", start_idx: 8, end_idx: 22 },
        { kind: "delete", expected: "s", heard: "", start_idx: 22, end_idx: 23 },
      ],
      failed_indices: [0, 1, 2, 3, 4, 22],
      explanation: '"QuickPay" compressed to "kwikpe" and trailing double "s" truncated.',
      latency_ms: 1410,
    }),
    makeCell(mr, {
      raw: "aamche navin app quickpay bharat express aahe",
      stripped: "quickpay bharat express",
      survival: phone ? 90 : 97,
      diff_spans: [
        { kind: "equal", expected: "QuickPay Bharat Express", heard: "quickpay bharat express", start_idx: 0, end_idx: 23 },
      ],
      failed_indices: [],
      explanation: "Clean recovery across Marathi carrier.",
      latency_ms: 1250,
    }),
    makeCell(te, {
      raw: "maa kotta app peru quick pay bharat express andi",
      stripped: "quick pay bharat express",
      survival: phone ? 86 : 94,
      diff_spans: [
        { kind: "equal", expected: "Quick", heard: "quick", start_idx: 0, end_idx: 5 },
        { kind: "insert", expected: "", heard: " ", start_idx: 5, end_idx: 5 },
        { kind: "equal", expected: "Pay Bharat Express", heard: "pay bharat express", start_idx: 5, end_idx: 23 },
      ],
      failed_indices: [],
      explanation: 'Inserted space in "Quick Pay" — minor word-boundary drift.',
      latency_ms: 1380,
    }),
    makeCell(kn, {
      raw: "namma hosa app hesaru kwikpay bharat express aagide",
      stripped: "kwikpay bharat express",
      survival: phone ? 79 : 88,
      diff_spans: [
        { kind: "replace", expected: "Qu", heard: "kw", start_idx: 0, end_idx: 2 },
        { kind: "equal", expected: "ickPay Bharat Express", heard: "ikpay bharat express", start_idx: 2, end_idx: 23 },
      ],
      failed_indices: [0, 1],
      explanation: 'Initial "Qu" phonetically spelled as "Kw" over 8kHz phone channel.',
      latency_ms: 1340,
    }),
    makeCell(en, {
      raw: "our new app is called quickpay bharat express today",
      stripped: "quickpay bharat express",
      survival: phone ? 95 : 100,
      diff_spans: [
        { kind: "equal", expected: "QuickPay Bharat Express", heard: "quickpay bharat express", start_idx: 0, end_idx: 23 },
      ],
      failed_indices: [],
      explanation: "Exact recovery in Indian English.",
      latency_ms: 1090,
    }),
  ];

  return {
    name,
    rank: 2,
    overall_survival_pct: phone ? 85.3 : 93.2,
    passed_regions: phone ? 4 : 5,
    total_regions: 6,
    cells,
    prism: makePrism({
      bouba_prob: 0.34,
      kiki_prob: 0.66,
      sound_choice: "kiki",
      category_fit_prob: 0.84,
      regional_risk_prob: 0.11,
      regional_risk_level: "LOW",
      spellability_prob: 0.72,
    }),
    rationale: null,
  };
}

function buildGenericFixtureResult(name: string, channel: ChannelType): NameResult {
  const lower = name.toLowerCase();
  if (lower === "xyliq") return buildXyliqResult(channel);
  if (lower === "mithra") return buildMithraResult(channel);
  if (lower === "vayu") return buildVayuResult(channel);
  if (lower === "quickpay bharat express") return buildLongNameResult(channel);

  const hasHardLetters = /[xqzw]/i.test(name);
  const phone = channel === "phone_8khz";
  const baseSurvival = hasHardLetters ? (phone ? 58 : 74) : phone ? 91 : 96;

  const cells = DEFAULT_LANGUAGES.map((voice, idx) => {
    const score = Math.max(35, Math.min(100, baseSurvival + ((idx % 3) - 1) * 5));
    const heard = hasHardLetters
      ? name.toLowerCase().replace(/x/g, "z").replace(/q/g, "k")
      : name.toLowerCase();
    const drifted = heard !== name.toLowerCase();
    const spans: DiffSpan[] = drifted
      ? [{ kind: "replace", expected: name, heard, start_idx: 0, end_idx: name.length }]
      : [{ kind: "equal", expected: name, heard, start_idx: 0, end_idx: name.length }];
    return makeCell(voice, {
      raw: `fixture carrier ${heard}`,
      stripped: heard,
      survival: score,
      diff_spans: spans,
      failed_indices: drifted ? [0] : [],
      explanation: drifted
        ? "FIXTURE preview: rare Latin consonant shifted under simulated ASR."
        : "FIXTURE preview: candidate name survived cleanly.",
      latency_ms: 920 + idx * 50,
    });
  });

  const avg = Number(
    (cells.reduce((sum, c) => sum + (c.survival_pct ?? 0), 0) / cells.length).toFixed(1),
  );
  return {
    name,
    rank: 1,
    overall_survival_pct: avg,
    passed_regions: cells.filter((c) => (c.survival_pct ?? 0) >= 85).length,
    total_regions: 6,
    cells,
    prism: makePrism({
      bouba_prob: hasHardLetters ? 0.25 : 0.68,
      kiki_prob: hasHardLetters ? 0.75 : 0.32,
      sound_choice: hasHardLetters ? "kiki" : "bouba",
      category_fit_prob: 0.79,
      regional_risk_prob: hasHardLetters ? 0.31 : 0.12,
      regional_risk_level: hasHardLetters ? "MODERATE" : "LOW",
      spellability_prob: hasHardLetters ? 0.48 : 0.9,
    }),
    rationale: null,
  };
}

export function buildFixtureTelephoneResponse(
  names: string[],
  presetId: PresetId,
  channel: ChannelType,
  options?: { simulatePartial?: boolean },
): TelephoneTestResponse {
  const results = names.map((n) => buildGenericFixtureResult(n, channel));

  if (options?.simulatePartial && results.length > 0) {
    const first = results[0];
    first.cells = first.cells.map((cell) => {
      if (cell.lang === "ta-IN" || cell.lang === "kn-IN") {
        return {
          ...cell,
          status: "ERROR",
          cer: null,
          survival_pct: null,
          raw_transcript: "",
          stripped_transcript: "",
          diff_spans: [],
          failed_indices: [],
          explanation: "Voice clip timed out (simulated 504 partial failure).",
          error_message: "Upstream voice timed out (504). Use Retry on this cell.",
        };
      }
      return cell;
    });
    const okCells = first.cells.filter((c) => c.status === "OK" && c.survival_pct !== null);
    first.overall_survival_pct = okCells.length
      ? Number(
          (okCells.reduce((s, c) => s + (c.survival_pct ?? 0), 0) / okCells.length).toFixed(1),
        )
      : 0;
    first.passed_regions = okCells.filter((c) => (c.survival_pct ?? 0) >= 85).length;
  }

  return {
    run_id: `fixture-${Date.now().toString(36)}`,
    status: options?.simulatePartial ? "PARTIAL" : "COMPLETE",
    preset_id: presetId,
    channel_requested: channel,
    channel_applied: channel === "phone_8khz" ? "phone_8khz_mulaw" : "clean_wav_16khz",
    mode_disclosure: "FIXTURE",
    timing_ms: 420,
    upstream_calls_used: 0,
    results,
    warnings: options?.simulatePartial
      ? [
          "2 of 6 regional voices timed out (Tamil, Kannada). Completed cells are shown; retry individual cells below.",
        ]
      : [],
  };
}

export function buildFixtureNameSurgeryResponse(
  originalName: string,
  editedName: string,
  channel: ChannelType,
  targetLangs?: SupportedLang[] | null,
): NameSurgeryRetestResponse {
  const full = buildGenericFixtureResult(editedName, channel);
  const filteredCells =
    targetLangs && targetLangs.length > 0
      ? full.cells.filter((c) => targetLangs.includes(c.lang))
      : full.cells;
  const okCells = filteredCells.filter((c) => c.survival_pct !== null);
  const avg = okCells.length
    ? Number(
        (okCells.reduce((s, c) => s + (c.survival_pct ?? 0), 0) / okCells.length).toFixed(1),
      )
    : 0;

  return {
    run_id: `fixture-surgery-${Date.now().toString(36)}`,
    status: "COMPLETE",
    original_name: originalName,
    edited_name: editedName,
    channel_applied: channel === "phone_8khz" ? "phone_8khz_mulaw" : "clean_wav_16khz",
    mode_disclosure: "FIXTURE",
    timing_ms: 280,
    upstream_calls_used: 0,
    name_result: {
      ...full,
      cells: filteredCells,
      overall_survival_pct: avg,
      passed_regions: okCells.filter((c) => (c.survival_pct ?? 0) >= 85).length,
      total_regions: filteredCells.length,
    },
    explanation: `FIXTURE re-test for "${editedName}" across ${filteredCells.length} region(s). Live Sarvam TTS→ASR re-testing runs in live API mode.`,
    failed_spans: filteredCells.flatMap((c) => c.diff_spans.filter((s) => s.kind !== "equal")),
  };
}

export function buildFixtureFixMyNameResponse(
  sourceName: string,
  baselineSurvival: number,
  channel: ChannelType,
): FixMyNameResponse {
  const candidates = [
    {
      name: sourceName.toLowerCase() === "xyliq" ? "Saila" : `${sourceName.slice(0, 4)}a`,
      score: 95.8,
      rationale: 'Replaces ambiguous "Xy"/"q" with open pan-Indian syllables ("Sai-la").',
    },
    {
      name: sourceName.toLowerCase() === "xyliq" ? "Zailik" : `${sourceName.slice(0, 3)}ra`,
      score: 91.5,
      rationale: 'Spells the spoken sound phonetically ("Zai-lik") so Indic ASR matches letters.',
    },
    {
      name: sourceName.toLowerCase() === "xyliq" ? "Silika" : `${sourceName.slice(0, 3)}va`,
      score: 88.2,
      rationale: "Adds a soft vowel ending to prevent consonant drop in Tamil and Kannada.",
    },
  ];

  const mutations: NameResult[] = candidates.map((cand, idx) => {
    const base = buildGenericFixtureResult(cand.name, channel);
    const cells = base.cells.map((c) => ({
      ...c,
      survival_pct: Math.min(100, Math.round(cand.score)),
      cer: Number(((100 - cand.score) / 100).toFixed(3)),
      stripped_transcript: cand.name.toLowerCase(),
      diff_spans: [
        {
          kind: "equal" as const,
          expected: cand.name,
          heard: cand.name.toLowerCase(),
          start_idx: 0,
          end_idx: cand.name.length,
        },
      ],
      failed_indices: [],
      explanation: "FIXTURE mutation preview — survived pan-Indian carrier playback.",
    }));
    return {
      ...base,
      rank: idx + 1,
      overall_survival_pct: cand.score,
      passed_regions: 6,
      total_regions: 6,
      cells,
      rationale: cand.rationale,
    };
  });

  return {
    run_id: `fixture-fix-${Date.now().toString(36)}`,
    status: "COMPLETE",
    source_name: sourceName,
    baseline_survival_pct: baselineSurvival,
    channel_applied: channel === "phone_8khz" ? "phone_8khz_mulaw" : "clean_wav_16khz",
    mode_disclosure: "FIXTURE",
    timing_ms: 510,
    upstream_calls_used: 0,
    mutations_tested: mutations,
    best_mutation: mutations[0],
    warnings: [
      "FIXTURE preview (0 Sarvam calls). Live sarvam-105b bounded mutations (cap <=3) run in live API mode.",
    ],
  };
}
