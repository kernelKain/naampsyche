"""Unit tests for carrier stripping, Indic romanization CER, and letter diffing (AC-04)."""

from __future__ import annotations

from app.core.carriers import strip_carrier_transcript
from app.core.scoring import normalize_indic_roman, score_region_transcript

# >=12 paired strings: benign Indic romanization variants vs true phonetic drift
BENIGN_ROMANIZATION_PAIRS: list[tuple[str, str]] = [
    ("Mithra", "Mitra"),
    ("Vaayu", "Vayu"),
    ("Khaata", "Khata"),
    ("Shreeji", "Shriji"),
    ("Kaavya", "Kavya"),
    ("Aarogya", "Arogya"),
    ("Swara", "Svara"),
    ("Bhaarat", "Bharat"),
    ("Dhaara", "Dhara"),
    ("Pooja", "Puja"),
    ("Neev", "Niv"),
    ("Chhaya", "Chaya"),
]

TRUE_DRIFT_PAIRS: list[tuple[str, str, list[int]]] = [
    ("Xyliq", "Zylic", [0, 4]),
    ("Xyliq", "Sailik", [0, 1, 4]),
    ("Zephryx", "Zeffrix", [2, 3, 5]),
    ("Zephryx", "Zephricks", [5, 6]),
    ("Qwikr", "Quikr", [1]),
    ("Phyzix", "Fiziks", [0, 1, 2, 5]),
]


def test_benign_indic_romanization_variants_pass() -> None:
    for expected, heard in BENIGN_ROMANIZATION_PAIRS:
        outcome = score_region_transcript(expected, heard, "Hindi")
        assert outcome.cer <= 0.10, f"Benign pair ({expected}, {heard}) got CER={outcome.cer}"
        assert outcome.survival_pct >= 90.0
        assert outcome.failed_indices == []


def test_true_phonetic_drift_penalized_with_failing_indices() -> None:
    for expected, heard, must_flag in TRUE_DRIFT_PAIRS:
        outcome = score_region_transcript(expected, heard, "Telugu")
        assert outcome.cer > 0.10, f"Drift pair ({expected}, {heard}) should have CER > 0.10"
        assert outcome.survival_pct < 90.0
        for idx in must_flag:
            assert idx in outcome.failed_indices, (
                f"Expected index {idx} ('{expected[idx]}') flagged in {outcome.failed_indices} "
                f"for ({expected}, {heard})"
            )
        assert outcome.explanation


def test_carrier_stripping_handles_all_6_languages_and_repeated_suffix() -> None:
    cases = [
        ("startup", "hi-IN", "Hamara naya app Xylic hai.", "xylic"),
        ("startup", "ta-IN", "Engal pudhiya app Mithra aagum.", "mithra"),
        ("startup", "mr-IN", "Aamche navin app Zylik aahe.", "zylik"),
        ("startup", "te-IN", "Maa kotta app peru Zylic andi.", "zylic"),
        ("startup", "kn-IN", "Namma hosa app hesaru Khata aagide.", "khata"),
        ("startup", "en-IN", "Our new app is called Vayu Today Today.", "vayu"),
        ("d2c", "en-IN", "Our new brand is called Swara today.", "swara"),
        ("creator", "en-IN", "Welcome to the Kalaa podcast today.", "kalaa"),
        ("app_tagline", "en-IN", "Try QuickPay Bharat right now.", "quickpay bharat"),
    ]
    for preset_id, lang, raw, want in cases:
        stripped, matched = strip_carrier_transcript(raw, preset_id, lang)  # type: ignore[arg-type]
        assert matched is True, f"Carrier strip failed to match for {preset_id}/{lang}: {raw}"
        assert stripped == want, f"Expected '{want}', got '{stripped}' for {raw}"


def test_ambiguous_letters_preserved_in_normalizer() -> None:
    assert normalize_indic_roman("Xyliq") != normalize_indic_roman("Zylic")
    assert normalize_indic_roman("Qwikr") != normalize_indic_roman("Quikr")


def test_repeated_digits_preserved_in_normalizer_and_cer() -> None:
    assert normalize_indic_roman("A11") != normalize_indic_roman("A1")
    outcome = score_region_transcript("A11", "A1", "English (IN)")
    assert outcome.cer > 0.0
    assert outcome.survival_pct < 100.0
    assert outcome.failed_indices


def test_benign_deleted_h_forgiven_while_real_mismatch_flagged() -> None:
    outcome = score_region_transcript("Xylith", "Zylit", "Hindi")
    assert 0 in outcome.failed_indices  # 'X' -> 'Z' must remain flagged
    assert 5 not in outcome.failed_indices  # benign 'th' -> 't' deleted 'h' must not be flagged


def test_candidate_aware_suffix_stripping_preserves_candidate_tail_words() -> None:
    cases = [
        ("startup", "en-IN", "Our new app is called Pay Now today.", "Pay Now", "pay now"),
        ("startup", "en-IN", "Our new app is called News Today today.", "News Today", "news today"),
        ("creator", "en-IN", "Welcome to the Tech Podcast podcast today.", "Tech Podcast", "tech podcast"),
        ("startup", "en-IN", "Our new app is called Vayu Today Today.", "Vaayu", "vayu"),
    ]
    for preset_id, lang, raw, expected, want in cases:
        stripped, matched = strip_carrier_transcript(
            raw, preset_id, lang, expected_name=expected  # type: ignore[arg-type]
        )
        assert matched is True
        assert stripped == want, f"Expected '{want}', got '{stripped}' for {expected} / {raw}"
