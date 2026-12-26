/** Typed same-origin REST client for NaamPsyche FastAPI backend (/api/*). */

import type {
  FixMyNameRequest,
  FixMyNameResponse,
  HealthResponse,
  NameSurgeryRetestRequest,
  NameSurgeryRetestResponse,
  PresetsResponse,
  TelephoneTestRequest,
  TelephoneTestResponse,
} from "@/types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfterSeconds: number | null;

  constructor(status: number, message: string, retryAfterSeconds: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

function safeMessageForStatus(
  status: number,
  detail: string | null,
  retryAfterSeconds: number | null,
): string {
  if (status === 400) {
    return detail || "Invalid request input. Check candidate name rules and try again.";
  }
  if (status === 402) {
    return (
      detail ||
      "Sarvam API credits are exhausted (HTTP 402). Live acoustic calls have stopped safely."
    );
  }
  if (status === 429) {
    const waitText =
      retryAfterSeconds && retryAfterSeconds > 0
        ? ` Please wait ${retryAfterSeconds}s before retrying.`
        : " Please wait a moment before retrying.";
    return detail ? `${detail}${detail.endsWith(".") ? "" : "."}${waitText}` : `Rate limit reached (HTTP 429).${waitText}`;
  }
  if (status === 502 || status === 503 || status === 504) {
    return (
      detail ||
      `Acoustic service temporarily unavailable (HTTP ${status}). Please retry.`
    );
  }
  return detail || `Unexpected server error (HTTP ${status}). Please retry.`;
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    if (isAbortError(err)) throw err;
    throw new ApiError(
      0,
      "Could not reach the NaamPsyche backend. Confirm the API server is running and retry.",
    );
  }

  if (!response.ok) {
    let detail: string | null = null;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body?.detail === "string" && body.detail.trim()) {
        detail = body.detail.trim();
      }
    } catch {
      detail = null;
    }
    const retryHeader = response.headers.get("Retry-After");
    const retryAfter = retryHeader ? Number.parseInt(retryHeader, 10) : null;
    const validRetryAfter =
      retryAfter !== null && Number.isFinite(retryAfter) ? retryAfter : null;

    throw new ApiError(
      response.status,
      safeMessageForStatus(response.status, detail, validRetryAfter),
      validRetryAfter,
    );
  }

  return (await response.json()) as T;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health", { method: "GET", signal });
}

export function fetchPresets(signal?: AbortSignal): Promise<PresetsResponse> {
  return requestJson<PresetsResponse>("/api/presets", { method: "GET", signal });
}

export function runTelephoneTest(
  payload: TelephoneTestRequest,
  signal?: AbortSignal,
): Promise<TelephoneTestResponse> {
  return requestJson<TelephoneTestResponse>("/api/telephone-test", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export function runNameSurgeryRetest(
  payload: NameSurgeryRetestRequest,
  signal?: AbortSignal,
): Promise<NameSurgeryRetestResponse> {
  return requestJson<NameSurgeryRetestResponse>("/api/name-surgery/retest", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export function runFixMyName(
  payload: FixMyNameRequest,
  signal?: AbortSignal,
): Promise<FixMyNameResponse> {
  return requestJson<FixMyNameResponse>("/api/fix-my-name", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}
