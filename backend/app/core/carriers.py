"""Locked 6-region bulbul:v4-flash personas, F5 naming presets, and deterministic carrier stripping."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas import PresetId, PresetInfo, RegionVoiceInfo, SampleShortlist

CARRIER_VERSION = "v1"


@dataclass(frozen=True)
class CarrierTemplate:
    lang: str
    template: str
    prefix_re: re.Pattern[str]
    suffix_step_re: re.Pattern[str]


@dataclass(frozen=True)
class RegionVoice:
    lang: str
    label: str
    speaker: str


@dataclass(frozen=True)
class NamingPreset:
    id: PresetId
    label: str
    description: str
    prism_category: str
    carrier_version: str
    carriers: dict[str, CarrierTemplate]


# Locked from EP-02 live proof (sarvamai==0.1.52 bulbul:v4-flash catalog)
REGION_VOICES: tuple[RegionVoice, ...] = (
    RegionVoice(lang="hi-IN", label="Hindi", speaker="shubh_hi_ecomm"),
    RegionVoice(lang="ta-IN", label="Tamil", speaker="gokul_ta_narration"),
    RegionVoice(lang="mr-IN", label="Marathi", speaker="ishita_mr_conversational"),
    RegionVoice(lang="te-IN", label="Telugu", speaker="kavitha_te_conversation"),
    RegionVoice(lang="kn-IN", label="Kannada", speaker="chaitra_kn_conversation"),
    RegionVoice(lang="en-IN", label="English (IN)", speaker="simran_en_conversation"),
)

VOICE_BY_LANG: dict[str, RegionVoice] = {v.lang: v for v in REGION_VOICES}


def _t(lang: str, template: str, prefix: str, suffix_step: str) -> CarrierTemplate:
    return CarrierTemplate(
        lang=lang,
        template=template,
        prefix_re=re.compile(prefix, re.IGNORECASE),
        suffix_step_re=re.compile(suffix_step, re.IGNORECASE),
    )


STARTUP_CARRIERS: dict[str, CarrierTemplate] = {
    "hi-IN": _t(
        "hi-IN",
        "हमारा नया ऐप {name} है",
        r"^(?:hamara|hamari|hamaara|mera)?\s*(?:naya|nayi)?\s*(?:app|aap|ep)\s+",
        r"\s+(hai|hain|he)$",
    ),
    "ta-IN": _t(
        "ta-IN",
        "எங்கள் புதிய ஆப் {name} ஆகும்",
        r"^(?:engal|engaludaiya|indha)?\s*(?:pudhiya|puthiya|pudiya)?\s*(?:app|aap|ep)\s+",
        r"\s+(aagum|agum|aakum|akum)$",
    ),
    "mr-IN": _t(
        "mr-IN",
        "आमचे नवीन ॲप {name} आहे",
        r"^(?:aamche|amche|amcha|aamcha)?\s*(?:navin|naveen)?\s*(?:app|aap|ep)\s+",
        r"\s+(aahe|ahe)$",
    ),
    "te-IN": _t(
        "te-IN",
        "మా కొత్త యాప్ పేరు {name} అండి",
        r"^(?:maa|ma)?\s*(?:kotta|kottha|kotha)?\s*(?:app|yaap|yap|aap)?\s*(?:peru|per|pairu)\s+",
        r"\s+(andi|aandi|undhi|undi)$",
    ),
    "kn-IN": _t(
        "kn-IN",
        "ನಮ್ಮ ಹೊಸ ಆ್ಯಪ್ ಹೆಸರು {name} ಆಗಿದೆ",
        r"^(?:namma|nama)?\s*(?:hosa|hosaa)?\s*(?:app|aap|ep)?\s*(?:hesaru|hesru)\s+",
        r"\s+(aagide|agide|ide)$",
    ),
    "en-IN": _t(
        "en-IN",
        "Our new app is called {name} today.",
        r"^(?:our|the|a)?\s*(?:new)?\s*(?:app|aap)?\s*(?:is)?\s*(?:called|named)\s+",
        r"\s+(today|now)$",
    ),
}

CREATOR_CARRIERS: dict[str, CarrierTemplate] = {
    "hi-IN": _t(
        "hi-IN",
        "हमारा नया पॉडकास्ट {name} है",
        r"^(?:hamara|hamari|hamaara|mera)?\s*(?:naya|nayi)?\s*(?:podcast|podkast|show)\s+",
        r"\s+(hai|hain|he)$",
    ),
    "ta-IN": _t(
        "ta-IN",
        "எங்கள் புதிய பாட்காஸ்ட் {name} ஆகும்",
        r"^(?:engal|engaludaiya|indha)?\s*(?:pudhiya|puthiya|pudiya)?\s*(?:podcast|podkast|paatkaast|show)\s+",
        r"\s+(aagum|agum|aakum|akum)$",
    ),
    "mr-IN": _t(
        "mr-IN",
        "आमचे नवीन पॉडकास्ट {name} आहे",
        r"^(?:aamche|amche|amcha|aamcha)?\s*(?:navin|naveen)?\s*(?:podcast|podkast|show)\s+",
        r"\s+(aahe|ahe)$",
    ),
    "te-IN": _t(
        "te-IN",
        "మా కొత్త పాడ్కాస్ట్ పేరు {name} అండి",
        r"^(?:maa|ma)?\s*(?:kotta|kottha|kotha)?\s*(?:podcast|podkast|paatkaast)?\s*(?:peru|per|pairu)\s+",
        r"\s+(andi|aandi|undhi|undi)$",
    ),
    "kn-IN": _t(
        "kn-IN",
        "ನಮ್ಮ ಹೊಸ ಪಾಡ್ಕ್ಯಾಸ್ಟ್ ಹೆಸರು {name} ಆಗಿದೆ",
        r"^(?:namma|nama)?\s*(?:hosa|hosaa)?\s*(?:podcast|podkast|paadkyast)?\s*(?:hesaru|hesru)\s+",
        r"\s+(aagide|agide|ide)$",
    ),
    "en-IN": _t(
        "en-IN",
        "Welcome to the {name} podcast today.",
        r"^(?:welcome\s+to\s+the|this\s+is\s+the|listen\s+to\s+the)\s+",
        r"\s+(podcast|show|today|now)$",
    ),
}

D2C_CARRIERS: dict[str, CarrierTemplate] = {
    "hi-IN": _t(
        "hi-IN",
        "हमारा नया ब्रांड {name} है",
        r"^(?:hamara|hamari|hamaara|mera)?\s*(?:naya|nayi)?\s*(?:brand|braand)\s+",
        r"\s+(hai|hain|he)$",
    ),
    "ta-IN": _t(
        "ta-IN",
        "எங்கள் புதிய பிராண்ட் {name} ஆகும்",
        r"^(?:engal|engaludaiya|indha)?\s*(?:pudhiya|puthiya|pudiya)?\s*(?:brand|braand|piraand)\s+",
        r"\s+(aagum|agum|aakum|akum)$",
    ),
    "mr-IN": _t(
        "mr-IN",
        "आमचा नवीन ब्रँड {name} आहे",
        r"^(?:aamcha|amcha|aamche|amche)?\s*(?:navin|naveen)?\s*(?:brand|braand)\s+",
        r"\s+(aahe|ahe)$",
    ),
    "te-IN": _t(
        "te-IN",
        "మా కొత్త బ్రాండ్ పేరు {name} అండి",
        r"^(?:maa|ma)?\s*(?:kotta|kottha|kotha)?\s*(?:brand|braand)?\s*(?:peru|per|pairu)\s+",
        r"\s+(andi|aandi|undhi|undi)$",
    ),
    "kn-IN": _t(
        "kn-IN",
        "ನಮ್ಮ ಹೊಸ ಬ್ರಾಂಡ್ ಹೆಸರು {name} ಆಗಿದೆ",
        r"^(?:namma|nama)?\s*(?:hosa|hosaa)?\s*(?:brand|braand)?\s*(?:hesaru|hesru)\s+",
        r"\s+(aagide|agide|ide)$",
    ),
    "en-IN": _t(
        "en-IN",
        "Our new brand is called {name} today.",
        r"^(?:our|the|a)?\s*(?:new)?\s*(?:brand)?\s*(?:is)?\s*(?:called|named)\s+",
        r"\s+(today|now)$",
    ),
}

APP_TAGLINE_CARRIERS: dict[str, CarrierTemplate] = {
    "hi-IN": _t(
        "hi-IN",
        "आज ही आजमाएं {name} ऐप",
        r"^(?:aaj|aj)?\s*(?:hi)?\s*(?:aazmayein|azmayein|azmayen|aajmaye|try)\s+",
        r"\s+(app|aap|ep|hai)$",
    ),
    "ta-IN": _t(
        "ta-IN",
        "இன்றே பயன்படுத்துங்கள் {name} ஆப்",
        r"^(?:indrai|indre|inre)?\s*(?:payanpaduthungal|payanpadutungal|try)\s+",
        r"\s+(app|aap|ep|aagum)$",
    ),
    "mr-IN": _t(
        "mr-IN",
        "आजच वापरा {name} ॲप",
        r"^(?:aajach|ajach|aajch)?\s*(?:vaapara|vapara|wapra|try)\s+",
        r"\s+(app|aap|ep|aahe)$",
    ),
    "te-IN": _t(
        "te-IN",
        "ఈరోజే వాడండి {name} యాప్",
        r"^(?:iroje|eeroje|eroje)?\s*(?:vaadandi|vadandi|wadandi|try)\s+",
        r"\s+(app|yaap|yap|aap|andi)$",
    ),
    "kn-IN": _t(
        "kn-IN",
        "ಇಂದೇ ಬಳಸಿ {name} ಆ್ಯಪ್",
        r"^(?:inde|indhe)?\s*(?:balasi|balisi|try)\s+",
        r"\s+(app|aap|ep|aagide)$",
    ),
    "en-IN": _t(
        "en-IN",
        "Try {name} right now.",
        r"^(?:please\s+)?(?:try|download|use)\s+",
        r"\s+(right\s+now|now|today)$",
    ),
}

PRESETS: dict[PresetId, NamingPreset] = {
    "startup": NamingPreset(
        id="startup",
        label="Startup / SaaS",
        description="Tech & consumer apps tested inside regional 'Our new app is called...' carriers.",
        prism_category="Indian consumer technology startup or mobile app",
        carrier_version=f"startup-{CARRIER_VERSION}",
        carriers=STARTUP_CARRIERS,
    ),
    "creator": NamingPreset(
        id="creator",
        label="Creator / Podcast",
        description="Podcast, channel, and newsletter names tested for word-of-mouth spoken recall.",
        prism_category="Indian podcast, YouTube channel, or creator media brand",
        carrier_version=f"creator-{CARRIER_VERSION}",
        carriers=CREATOR_CARRIERS,
    ),
    "d2c": NamingPreset(
        id="d2c",
        label="D2C / Consumer Brand",
        description="Packaged goods, wellness, food, and retail brands tested for shelf-to-speech recall.",
        prism_category="Indian D2C consumer goods, wellness, or food brand",
        carrier_version=f"d2c-{CARRIER_VERSION}",
        carriers=D2C_CARRIERS,
    ),
    "app_tagline": NamingPreset(
        id="app_tagline",
        label="App + 3-Word Tagline",
        description="Short app name paired with a crisp 2–3 word spoken hook (up to 30 chars).",
        prism_category="Indian mobile app name with a short spoken tagline",
        carrier_version=f"app_tagline-{CARRIER_VERSION}",
        carriers=APP_TAGLINE_CARRIERS,
    ),
}

SAMPLE_SHORTLIST = SampleShortlist(
    label="Try Xyliq vs Mithra",
    names=["Xyliq", "Mithra"],
    preset_id="startup",
    channel="phone_8khz",
    disclosure="FIXTURE",
)


def get_preset(preset_id: PresetId) -> NamingPreset:
    return PRESETS[preset_id]


def render_carrier_sentence(name: str, preset_id: PresetId, lang: str) -> str:
    return PRESETS[preset_id].carriers[lang].template.format(name=name)


def _normalize_words(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\s'-]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip().split()


def _count_trailing_phrase(words: list[str], phrase_words: list[str]) -> int:
    plen = len(phrase_words)
    if plen == 0:
        return 0
    count = 0
    end = len(words)
    while end >= plen and words[end - plen : end] == phrase_words:
        count += 1
        end -= plen
    return count


def strip_carrier_transcript(
    transcript: str,
    preset_id: PresetId,
    lang: str,
    *,
    expected_name: str | None = None,
) -> tuple[str, bool]:
    """Deterministically strip carrier prefix/suffix while protecting candidate tail words."""
    template = PRESETS[preset_id].carriers[lang]
    cleaned = re.sub(r"[^\w\s'-]", " ", transcript.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "", False

    after_prefix, n_pre = template.prefix_re.subn("", cleaned, count=1)
    current = after_prefix.strip()
    expected_words = _normalize_words(expected_name) if expected_name else []

    n_suf = 0
    while current:
        match = template.suffix_step_re.search(current)
        if not match:
            break
        phrase_words = _normalize_words(match.group(1))
        if expected_words:
            expected_tail = _count_trailing_phrase(expected_words, phrase_words)
            current_tail = _count_trailing_phrase(_normalize_words(current), phrase_words)
            if current_tail <= expected_tail:
                break
        next_val = current[: match.start()].strip()
        if not next_val:
            break
        current = next_val
        n_suf += 1

    stripped = current.strip()
    matched = (n_pre > 0 or n_suf > 0) and bool(stripped)
    return (stripped if stripped else cleaned), matched


def list_presets_payload() -> tuple[list[PresetInfo], list[RegionVoiceInfo], SampleShortlist]:
    preset_infos = [
        PresetInfo(
            id=p.id,
            label=p.label,
            description=p.description,
            prism_category=p.prism_category,
            carrier_version=p.carrier_version,
        )
        for p in PRESETS.values()
    ]
    voice_infos = [RegionVoiceInfo(lang=v.lang, label=v.label, speaker=v.speaker) for v in REGION_VOICES]
    return preset_infos, voice_infos, SAMPLE_SHORTLIST
