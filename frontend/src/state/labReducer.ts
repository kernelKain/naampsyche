/** Explicit RunLifecycle & MutationLoop state machines (Blueprint §4 & §5). */

import type {
  FixMyNameResponse,
  NameResult,
  NameSurgeryRetestResponse,
  TelephoneTestResponse,
} from "@/types/api";

export type RunPhase =
  | "idle"
  | "loading"
  | "slow"
  | "success"
  | "partial"
  | "error";

export interface RunLifecycleState {
  phase: RunPhase;
  response: TelephoneTestResponse | null;
  errorMessage: string | null;
  errorCode: number | null;
  elapsedMs: number;
  retryingCellKey: string | null;
}

export type RunLifecycleAction =
  | { type: "START_RUN" }
  | { type: "TICK_ELAPSED"; elapsedMs: number }
  | { type: "CANCEL_RUN" }
  | { type: "RUN_SUCCEEDED"; response: TelephoneTestResponse }
  | { type: "RUN_FAILED"; message: string; code?: number }
  | { type: "START_CELL_RETRY"; cellKey: string }
  | { type: "MERGE_NAME_RESULT"; originalName: string; updated: NameResult }
  | { type: "REPLACE_NAME_IN_MATRIX"; sourceName: string; replacement: NameResult }
  | { type: "RESET" };

export const initialRunLifecycleState: RunLifecycleState = {
  phase: "idle",
  response: null,
  errorMessage: null,
  errorCode: null,
  elapsedMs: 0,
  retryingCellKey: null,
};

function rerankResults(results: NameResult[]): NameResult[] {
  return [...results]
    .sort((a, b) => b.overall_survival_pct - a.overall_survival_pct)
    .map((item, idx) => ({ ...item, rank: idx + 1 }));
}

export function runLifecycleReducer(
  state: RunLifecycleState,
  action: RunLifecycleAction,
): RunLifecycleState {
  switch (action.type) {
    case "START_RUN":
      return {
        ...state,
        phase: "loading",
        errorMessage: null,
        errorCode: null,
        elapsedMs: 0,
        retryingCellKey: null,
      };
    case "TICK_ELAPSED": {
      if (state.phase !== "loading" && state.phase !== "slow") {
        return state;
      }
      return {
        ...state,
        phase: action.elapsedMs >= 8000 ? "slow" : "loading",
        elapsedMs: action.elapsedMs,
      };
    }
    case "CANCEL_RUN":
      return {
        ...state,
        phase: state.response
          ? state.response.status === "PARTIAL"
            ? "partial"
            : "success"
          : "idle",
        elapsedMs: 0,
      };
    case "RUN_SUCCEEDED":
      return {
        phase: action.response.status === "PARTIAL" ? "partial" : "success",
        response: {
          ...action.response,
          results: rerankResults(action.response.results),
        },
        errorMessage: null,
        errorCode: null,
        elapsedMs: action.response.timing_ms,
        retryingCellKey: null,
      };
    case "RUN_FAILED":
      return {
        ...state,
        phase: "error",
        errorMessage: action.message,
        errorCode: action.code ?? null,
        retryingCellKey: null,
      };
    case "START_CELL_RETRY":
      return {
        ...state,
        retryingCellKey: action.cellKey,
      };
    case "MERGE_NAME_RESULT": {
      if (!state.response) return state;
      const mergedResults = state.response.results.map((existing) => {
        if (existing.name.toLowerCase() !== action.originalName.toLowerCase()) {
          return existing;
        }
        const updatedCellsByLang = new Map(
          action.updated.cells.map((cell) => [cell.lang, cell]),
        );
        const cells = existing.cells.map(
          (cell) => updatedCellsByLang.get(cell.lang) ?? cell,
        );
        const okCells = cells.filter(
          (c) => c.status === "OK" && c.survival_pct !== null,
        );
        const overall =
          okCells.length > 0
            ? Number(
                (
                  okCells.reduce((acc, c) => acc + (c.survival_pct ?? 0), 0) /
                  okCells.length
                ).toFixed(1),
              )
            : 0;
        const passed = okCells.filter((c) => (c.survival_pct ?? 0) >= 85).length;
        return {
          ...existing,
          name: action.updated.name,
          cells,
          overall_survival_pct: overall,
          passed_regions: passed,
          total_regions: cells.length,
          prism: action.updated.prism ?? existing.prism,
        };
      });
      const hasErrorCell = mergedResults.some((nr) =>
        nr.cells.some((c) => c.status === "ERROR"),
      );
      const nextStatus = hasErrorCell ? "PARTIAL" : "COMPLETE";
      return {
        ...state,
        phase: nextStatus === "PARTIAL" ? "partial" : "success",
        retryingCellKey: null,
        response: {
          ...state.response,
          status: nextStatus,
          warnings: hasErrorCell
            ? state.response.warnings
            : state.response.warnings.filter(
                (w) => !w.toLowerCase().includes("timed out"),
              ),
          results: rerankResults(mergedResults),
        },
      };
    }
    case "REPLACE_NAME_IN_MATRIX": {
      if (!state.response) return state;
      const replaced = state.response.results.map((item) =>
        item.name.toLowerCase() === action.sourceName.toLowerCase()
          ? action.replacement
          : item,
      );
      return {
        ...state,
        response: {
          ...state.response,
          results: rerankResults(replaced),
        },
      };
    }
    case "RESET":
      return initialRunLifecycleState;
    default:
      return state;
  }
}

export type MutationPhase = "idle" | "mutating" | "ready" | "error";

export interface MutationLoopState {
  surgeryPhase: "idle" | "retesting" | "ready" | "error";
  surgeryResult: NameSurgeryRetestResponse | null;
  surgeryError: string | null;
  mutationPhase: MutationPhase;
  mutationResult: FixMyNameResponse | null;
  mutationError: string | null;
}

export type MutationLoopAction =
  | { type: "START_SURGERY_RETEST" }
  | { type: "SURGERY_SUCCEEDED"; result: NameSurgeryRetestResponse }
  | { type: "SURGERY_FAILED"; message: string }
  | { type: "START_FIX_MY_NAME" }
  | { type: "FIX_MY_NAME_SUCCEEDED"; result: FixMyNameResponse }
  | { type: "FIX_MY_NAME_FAILED"; message: string }
  | { type: "RESET_DRAWER_STATE" };

export const initialMutationLoopState: MutationLoopState = {
  surgeryPhase: "idle",
  surgeryResult: null,
  surgeryError: null,
  mutationPhase: "idle",
  mutationResult: null,
  mutationError: null,
};

export function mutationLoopReducer(
  state: MutationLoopState,
  action: MutationLoopAction,
): MutationLoopState {
  switch (action.type) {
    case "START_SURGERY_RETEST":
      return {
        ...state,
        surgeryPhase: "retesting",
        surgeryError: null,
      };
    case "SURGERY_SUCCEEDED":
      return {
        ...state,
        surgeryPhase: "ready",
        surgeryResult: action.result,
        surgeryError: null,
      };
    case "SURGERY_FAILED":
      return {
        ...state,
        surgeryPhase: "error",
        surgeryError: action.message,
      };
    case "START_FIX_MY_NAME":
      return {
        ...state,
        mutationPhase: "mutating",
        mutationError: null,
      };
    case "FIX_MY_NAME_SUCCEEDED":
      return {
        ...state,
        mutationPhase: "ready",
        mutationResult: action.result,
        mutationError: null,
      };
    case "FIX_MY_NAME_FAILED":
      return {
        ...state,
        mutationPhase: "error",
        mutationError: action.message,
      };
    case "RESET_DRAWER_STATE":
      return initialMutationLoopState;
    default:
      return state;
  }
}
