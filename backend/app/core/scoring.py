"""Indic romanization-aware CER engine, letter-level diff ops, and drift explanations."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from app.schemas import DiffSpan

# Ordered benign Indic romanization equivalences.
# Preserves English ambiguity traps (x, q, z, ph vs f, c vs s/k) so phone spellability loss is penalized.
INDIC_ROMAN_RULES: tuple[tuple[str, str], ...] = (
    ("aa", "a"),
    ("ee", "i"),
    ("ii", "i"),
    ("oo", "u"),
    ("uu", "u"),
    ("kh", "k"),
    ("gh", "g"),
    ("chh", "ch"),
    ("th", "t"),
    ("dh", "d"),
    ("bh", "b"),
    ("sh", "s"),
    ("w", "v"),
)

AMBIGUOUS_LETTERS = set("xqz")


@dataclass(frozen=True)
class ScoreOutcome:
    ref_norm: str
    hyp_norm: str
    cer: float
    survival_pct: float
    diff_spans: list[DiffSpan]
    failed_indices: list[int]
    explanation: str


def normalize_indic_roman(text: str) -> str:
    """Normalize benign Indic romanization variants while preserving digits and consonant drift."""
    s = re.sub(r"[^a-z0-9]", "", text.lower())
    for src, dst in INDIC_ROMAN_RULES:
        s = s.replace(src, dst)
    # Collapse repeated letters only — preserve repeated digits such as A11 vs A1
    s = re.sub(r"([a-z])\1+", r"\1", s)
    return s


def levenshtein_distance(a: str, b: str) -> int:
    """Exact character-level Levenshtein edit distance."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def compute_letter_diff(expected: str, heard: str, cer: float) -> tuple[list[DiffSpan], list[int]]:
    """Produce letter-level diff spans and failing character indices in the target name."""
    if cer == 0.0:
        return [
            DiffSpan(
                kind="equal",
                expected=expected,
                heard=heard or expected,
                start_idx=0,
                end_idx=len(expected),
            )
        ], []

    exp_lower = expected.lower()
    exp_norm = normalize_indic_roman(expected)
    heard_clean = re.sub(r"\s+", " ", heard.strip())
    heard_lower = heard_clean.lower()

    matcher = difflib.SequenceMatcher(None, exp_lower, heard_lower, autojunk=False)
    spans: list[DiffSpan] = []
    failed_indices: list[int] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        exp_seg = expected[i1:i2]
        heard_seg = heard_clean[j1:j2]
        if tag == "equal":
            spans.append(DiffSpan(kind="equal", expected=exp_seg, heard=heard_seg, start_idx=i1, end_idx=i2))
        elif tag == "replace":
            if exp_seg and heard_seg and normalize_indic_roman(exp_seg) == normalize_indic_roman(heard_seg):
                spans.append(DiffSpan(kind="equal", expected=exp_seg, heard=heard_seg, start_idx=i1, end_idx=i2))
            else:
                spans.append(DiffSpan(kind="replace", expected=exp_seg, heard=heard_seg, start_idx=i1, end_idx=i2))
                failed_indices.extend(range(i1, i2))
        elif tag == "delete":
            # Forgive benign Indic romanization deletions in context (e.g. 'th'->'t' dropping 'h', 'aa'->'a')
            without_deleted = expected[:i1] + expected[i2:]
            if without_deleted and normalize_indic_roman(without_deleted) == exp_norm:
                spans.append(DiffSpan(kind="equal", expected=exp_seg, heard="", start_idx=i1, end_idx=i2))
            else:
                spans.append(DiffSpan(kind="delete", expected=exp_seg, heard="", start_idx=i1, end_idx=i2))
                failed_indices.extend(range(i1, i2))
        elif tag == "insert":
            spans.append(DiffSpan(kind="insert", expected="", heard=heard_seg, start_idx=i1, end_idx=i1))

    return spans, failed_indices


def explain_drift(
    expected: str,
    heard: str,
    diff_spans: list[DiffSpan],
    lang_label: str,
    cer: float,
) -> str:
    """Generate a concise plain-English phonetic explanation for the Name Surgery drawer."""
    if cer == 0.0:
        if expected.lower().strip() == heard.lower().strip():
            return f"Exact phonetic survival in {lang_label}."
        return (
            f"Clean survival in {lang_label} — '{heard}' is a benign Indic romanization "
            "variant with zero acoustic drift."
        )

    if not heard.strip():
        return f"{lang_label} transcription returned empty after carrier stripping — name was lost in speech."

    shifts: list[str] = []
    flagged_ambiguous: list[str] = []
    for span in diff_spans:
        if span.kind == "replace":
            shifts.append(f"'{span.expected}' -> '{span.heard}'")
            for ch in span.expected.lower():
                if ch in AMBIGUOUS_LETTERS and ch not in flagged_ambiguous:
                    flagged_ambiguous.append(ch)
        elif span.kind == "delete":
            shifts.append(f"dropped '{span.expected}'")
        elif span.kind == "insert":
            shifts.append(f"added '{span.heard}'")

    shift_text = ", ".join(shifts[:3]) if shifts else f"heard '{heard}'"
    if flagged_ambiguous:
        amb_text = "/".join(f"'{c}'" for c in flagged_ambiguous)
        return (
            f"{lang_label} drifted ({shift_text}) — ambiguous letters {amb_text} "
            "frequently collapse under regional pronunciation and phone bandwidth."
        )
    if "ph" in expected.lower() and "f" in heard.lower():
        return (
            f"{lang_label} drifted ({shift_text}) — 'ph' is heard as 'f', causing "
            "spelling ambiguity when spoken aloud."
        )
    return f"{lang_label} drifted ({shift_text}); simplifying the failing syllable improves spoken recall."


def score_region_transcript(expected: str, heard: str, lang_label: str) -> ScoreOutcome:
    """Score one region's stripped transcript against the target candidate name."""
    ref_norm = normalize_indic_roman(expected)
    hyp_norm = normalize_indic_roman(heard)
    dist = levenshtein_distance(ref_norm, hyp_norm)
    cer = round(dist / max(len(ref_norm), 1), 4)
    survival_pct = round(max(0.0, 1.0 - cer) * 100.0, 1)
    diff_spans, failed_indices = compute_letter_diff(expected, heard, cer)
    explanation = explain_drift(expected, heard, diff_spans, lang_label, cer)
    return ScoreOutcome(
        ref_norm=ref_norm,
        hyp_norm=hyp_norm,
        cer=cer,
        survival_pct=survival_pct,
        diff_spans=diff_spans,
        failed_indices=failed_indices,
        explanation=explanation,
    )
