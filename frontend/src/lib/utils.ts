import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const NAME_ALLOWLIST_RE = /^[A-Za-z0-9 \-'.&]+$/;
const ALNUM_RE = /[A-Za-z0-9]/g;

export interface ValidationResult {
  valid: boolean;
  names: string[];
  error: string | null;
}

export function validateCandidateName(raw: string): {
  value: string | null;
  error: string | null;
} {
  if (/[\n\r\t]/.test(raw)) {
    return {
      value: null,
      error: "Candidate name must be a single line without control characters.",
    };
  }
  const cleaned = raw.trim().replace(/ +/g, " ");
  if (cleaned.length < 2 || cleaned.length > 30) {
    return {
      value: null,
      error: `"${cleaned || raw}" must be between 2 and 30 characters.`,
    };
  }
  if (!NAME_ALLOWLIST_RE.test(cleaned)) {
    return {
      value: null,
      error: `"${cleaned}" contains disallowed characters. Use letters, numbers, spaces, or - ' . & only.`,
    };
  }
  const alnumCount = (cleaned.match(ALNUM_RE) ?? []).length;
  if (alnumCount < 2) {
    return {
      value: null,
      error: `"${cleaned}" must contain at least 2 letters or digits.`,
    };
  }
  return { value: cleaned, error: null };
}

export function parseCandidateInput(rawInput: string): ValidationResult {
  const parts = rawInput
    .split(/[,\n]+/)
    .map((part) => part.trim())
    .filter((part) => part.length > 0);

  if (parts.length === 0) {
    return {
      valid: false,
      names: [],
      error: "Enter 1 to 5 candidate names (comma or newline separated).",
    };
  }
  if (parts.length > 5) {
    return {
      valid: false,
      names: [],
      error: `Too many names (${parts.length}). Test up to 5 candidate names per run.`,
    };
  }

  const seen = new Set<string>();
  const normalized: string[] = [];

  for (const raw of parts) {
    const { value, error } = validateCandidateName(raw);
    if (error || !value) {
      return { valid: false, names: [], error: error ?? "Invalid candidate name." };
    }
    const key = value.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      normalized.push(value);
    }
  }

  if (normalized.length === 0) {
    return { valid: false, names: [], error: "Provide at least 1 valid candidate name." };
  }

  return { valid: true, names: normalized, error: null };
}

export function survivalTier(pct: number | null): "pass" | "caution" | "drift" {
  if (pct === null) return "caution";
  if (pct >= 85) return "pass";
  if (pct >= 65) return "caution";
  return "drift";
}

export function formatPct(pct: number | null): string {
  if (pct === null) return "—";
  return `${Math.round(pct)}%`;
}
