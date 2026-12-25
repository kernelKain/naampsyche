"""Single-source-of-truth Pydantic v2 API contracts and input allowlists."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChannelType = Literal["clean", "phone_8khz"]
PresetId = Literal["startup", "creator", "d2c", "app_tagline"]
ModeDisclosure = Literal["LIVE", "FIXTURE", "FALLBACK"]
RunStatus = Literal["COMPLETE", "PARTIAL", "ERROR"]
CellStatus = Literal["OK", "ERROR"]
DiffOpKind = Literal["equal", "replace", "delete", "insert"]
RiskLevel = Literal["LOW", "MODERATE", "HIGH"]

SUPPORTED_LANGS: tuple[str, ...] = (
    "hi-IN",
    "ta-IN",
    "mr-IN",
    "te-IN",
    "kn-IN",
    "en-IN",
)

PRISM_DISCLAIMER = "Probabilistic check — confirm with a native speaker."
NAME_ALLOWLIST_RE = re.compile(r"^[A-Za-z0-9\s\-'\.&]+$")
ALNUM_RE = re.compile(r"[A-Za-z0-9]")


def validate_candidate_name(raw: str) -> str:
    """Normalize whitespace and enforce strict candidate name allowlist."""
    if not isinstance(raw, str):
        raise TypeError("Candidate name must be a string.")
    if "\n" in raw or "\r" in raw or "\t" in raw:
        raise ValueError("Candidate name must be a single line without control characters.")
    cleaned = re.sub(r" +", " ", raw.strip())
    if len(cleaned) < 2 or len(cleaned) > 30:
        raise ValueError("Candidate name must be between 2 and 30 characters.")
    if not NAME_ALLOWLIST_RE.fullmatch(cleaned):
        raise ValueError(
            "Candidate name contains disallowed characters. Use letters, numbers, spaces, or - ' . & only."
        )
    if len(ALNUM_RE.findall(cleaned)) < 2:
        raise ValueError("Candidate name must contain at least 2 letters or digits.")
    return cleaned


class TelephoneTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    names: list[str] = Field(..., min_length=1, max_length=5)
    preset_id: PresetId = "startup"
    channel: ChannelType = "phone_8khz"

    @field_validator("names")
    @classmethod
    def validate_names(cls, values: list[str]) -> list[str]:
        if not 1 <= len(values) <= 5:
            raise ValueError("Provide between 1 and 5 candidate names.")
        seen: set[str] = set()
        normalized: list[str] = []
        for item in values:
            clean = validate_candidate_name(item)
            key = clean.lower()
            if key not in seen:
                seen.add(key)
                normalized.append(clean)
        if not normalized:
            raise ValueError("Provide at least 1 valid candidate name.")
        return normalized


class NameSurgeryRetestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_name: str
    edited_name: str
    preset_id: PresetId = "startup"
    channel: ChannelType = "phone_8khz"
    target_langs: list[str] | None = Field(default=None, min_length=1, max_length=6)

    @field_validator("original_name", "edited_name")
    @classmethod
    def validate_name_fields(cls, value: str) -> str:
        return validate_candidate_name(value)

    @field_validator("target_langs")
    @classmethod
    def validate_langs(cls, langs: list[str] | None) -> list[str] | None:
        if langs is None:
            return None
        deduped: list[str] = []
        for lang in langs:
            if lang not in SUPPORTED_LANGS:
                raise ValueError(f"Unsupported language code: {lang}")
            if lang not in deduped:
                deduped.append(lang)
        return deduped


class FailingCellSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lang: str
    heard: str = Field(..., max_length=80)
    survival_pct: float = Field(..., ge=0.0, le=100.0)

    @field_validator("lang")
    @classmethod
    def validate_lang(cls, lang: str) -> str:
        if lang not in SUPPORTED_LANGS:
            raise ValueError(f"Unsupported language code: {lang}")
        return lang


class FixMyNameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    preset_id: PresetId = "startup"
    channel: ChannelType = "phone_8khz"
    baseline_survival_pct: float = Field(..., ge=0.0, le=100.0)
    failing_cells: list[FailingCellSummary] = Field(default_factory=list, max_length=6)
    max_mutations: int = Field(default=3, ge=1, le=3)

    @field_validator("name")
    @classmethod
    def validate_name_field(cls, value: str) -> str:
        return validate_candidate_name(value)


class DiffSpan(BaseModel):
    kind: DiffOpKind
    expected: str
    heard: str
    start_idx: int = Field(..., ge=0)
    end_idx: int = Field(..., ge=0)


class RegionCellResult(BaseModel):
    lang: str
    label: str
    speaker: str
    status: CellStatus
    audio_sha1: str | None = None
    audio_url: str | None = None
    raw_transcript: str = ""
    stripped_transcript: str = ""
    strip_matched: bool = False
    cer: float | None = None
    survival_pct: float | None = None
    diff_spans: list[DiffSpan] = Field(default_factory=list)
    failed_indices: list[int] = Field(default_factory=list)
    explanation: str = ""
    cache_hit: bool = False
    latency_ms: float = 0.0
    error_message: str | None = None


class PrismAssessment(BaseModel):
    status: CellStatus
    bouba_prob: float = Field(default=0.5, ge=0.0, le=1.0)
    kiki_prob: float = Field(default=0.5, ge=0.0, le=1.0)
    sound_choice: Literal["bouba", "kiki", "unknown"] = "unknown"
    category_fit_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    regional_risk_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    regional_risk_level: RiskLevel = "LOW"
    spellability_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    disclaimer: str = PRISM_DISCLAIMER
    latency_ms: float = 0.0
    error_message: str | None = None


class NameResult(BaseModel):
    name: str
    rank: int = Field(default=1, ge=1)
    overall_survival_pct: float = Field(..., ge=0.0, le=100.0)
    passed_regions: int = Field(..., ge=0)
    total_regions: int = Field(..., ge=1)
    cells: list[RegionCellResult]
    prism: PrismAssessment | None = None
    rationale: str | None = None


class TelephoneTestResponse(BaseModel):
    run_id: str
    status: RunStatus
    preset_id: PresetId
    channel_requested: ChannelType
    channel_applied: str
    mode_disclosure: ModeDisclosure
    timing_ms: float
    upstream_calls_used: int = Field(..., ge=0)
    results: list[NameResult]
    warnings: list[str] = Field(default_factory=list)


class NameSurgeryRetestResponse(BaseModel):
    run_id: str
    status: RunStatus
    original_name: str
    edited_name: str
    channel_applied: str
    mode_disclosure: ModeDisclosure
    timing_ms: float
    upstream_calls_used: int = Field(..., ge=0)
    name_result: NameResult
    explanation: str
    failed_spans: list[DiffSpan]


class FixMyNameResponse(BaseModel):
    run_id: str
    status: RunStatus
    source_name: str
    baseline_survival_pct: float
    channel_applied: str
    mode_disclosure: ModeDisclosure
    timing_ms: float
    upstream_calls_used: int = Field(..., ge=0)
    mutations_tested: list[NameResult] = Field(..., max_length=3)
    best_mutation: NameResult | None = None
    warnings: list[str] = Field(default_factory=list)


class RegionVoiceInfo(BaseModel):
    lang: str
    label: str
    speaker: str


class PresetInfo(BaseModel):
    id: PresetId
    label: str
    description: str
    prism_category: str
    carrier_version: str


class SampleShortlist(BaseModel):
    label: str
    names: list[str]
    preset_id: PresetId
    channel: ChannelType
    disclosure: ModeDisclosure = "FIXTURE"


class PresetsResponse(BaseModel):
    presets: list[PresetInfo]
    languages: list[RegionVoiceInfo]
    sample_shortlist: SampleShortlist


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    git_sha: str
    mode: ModeDisclosure
    active_channel_capability: str
    cache_entries: int = Field(..., ge=0)
