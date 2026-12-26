import { useEffect, useReducer, useRef, useState } from "react";
import { InputBar } from "@/components/InputBar";
import { LabHeader } from "@/components/LabHeader";
import { NameSurgeryDrawer } from "@/components/NameSurgeryDrawer";
import { StatusBanner } from "@/components/StatusBanner";
import { SurvivalMatrix } from "@/components/SurvivalMatrix";
import { TooltipProvider } from "@/components/ui/tooltip";
import {
  buildFixtureFixMyNameResponse,
  buildFixtureNameSurgeryResponse,
  buildFixtureTelephoneResponse,
  DEFAULT_PRESETS,
  DEFAULT_PRESETS_RESPONSE,
} from "@/fixtures/acousticFixtures";
import {
  ApiError,
  fetchHealth,
  fetchPresets,
  isAbortError,
  runFixMyName,
  runNameSurgeryRetest,
  runTelephoneTest,
} from "@/lib/api";
import { audioController } from "@/lib/audio";
import { parseCandidateInput } from "@/lib/utils";
import {
  initialMutationLoopState,
  initialRunLifecycleState,
  mutationLoopReducer,
  runLifecycleReducer,
} from "@/state/labReducer";
import type {
  ChannelType,
  FailingCellSummary,
  ModeDisclosure,
  NameResult,
  PresetId,
  PresetInfo,
  RegionCellResult,
  SampleShortlist,
  SupportedLang,
} from "@/types/api";

export function App() {
  const [presets, setPresets] = useState<PresetInfo[]>(DEFAULT_PRESETS);
  const [sampleShortlist, setSampleShortlist] = useState<SampleShortlist>(
    DEFAULT_PRESETS_RESPONSE.sample_shortlist,
  );
  const [backendMode, setBackendMode] = useState<ModeDisclosure>("LIVE");
  const [backendUnavailable, setBackendUnavailable] = useState(false);

  const [presetId, setPresetId] = useState<PresetId>("startup");
  const [channel, setChannel] = useState<ChannelType>("phone_8khz");
  const [namesInput, setNamesInput] = useState<string>("");
  const [validationError, setValidationError] = useState<string | null>(null);

  const [runState, dispatchRun] = useReducer(
    runLifecycleReducer,
    initialRunLifecycleState,
  );
  const [mutationState, dispatchMutation] = useReducer(
    mutationLoopReducer,
    initialMutationLoopState,
  );

  const [activeAudioId, setActiveAudioId] = useState<string | null>(null);
  const [audioError, setAudioError] = useState<string | null>(null);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedNameKey, setSelectedNameKey] = useState<string | null>(null);
  const [selectedLang, setSelectedLang] = useState<SupportedLang | null>(null);

  const runAbortRef = useRef<AbortController | null>(null);
  const retryAbortRef = useRef<AbortController | null>(null);
  const surgeryAbortRef = useRef<AbortController | null>(null);
  const fixAbortRef = useRef<AbortController | null>(null);
  const tickRef = useRef<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([fetchHealth(controller.signal), fetchPresets(controller.signal)])
      .then(([health, presetsPayload]) => {
        setBackendMode(health.mode);
        setBackendUnavailable(false);
        if (presetsPayload.presets.length > 0) {
          setPresets(presetsPayload.presets);
        }
        if (presetsPayload.sample_shortlist) {
          setSampleShortlist(presetsPayload.sample_shortlist);
        }
      })
      .catch((err) => {
        if (isAbortError(err)) return;
        setBackendMode("FIXTURE");
        setBackendUnavailable(true);
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    const unsubscribe = audioController.subscribe((clipId, err) => {
      setActiveAudioId(clipId);
      setAudioError(err);
    });
    return () => {
      unsubscribe();
      audioController.stop();
    };
  }, []);

  useEffect(() => {
    return () => {
      runAbortRef.current?.abort();
      retryAbortRef.current?.abort();
      surgeryAbortRef.current?.abort();
      fixAbortRef.current?.abort();
      if (tickRef.current !== null) window.clearInterval(tickRef.current);
    };
  }, []);

  const stopElapsedTimer = () => {
    if (tickRef.current !== null) {
      window.clearInterval(tickRef.current);
      tickRef.current = null;
    }
  };

  const executeTelephoneTest = async (
    names: string[],
    targetPreset: PresetId,
    targetChannel: ChannelType,
  ) => {
    runAbortRef.current?.abort();
    stopElapsedTimer();
    audioController.stop();
    dispatchRun({ type: "START_RUN" });

    const startedAt = Date.now();
    tickRef.current = window.setInterval(() => {
      dispatchRun({ type: "TICK_ELAPSED", elapsedMs: Date.now() - startedAt });
    }, 200);

    if (backendUnavailable || backendMode === "FIXTURE") {
      window.setTimeout(() => {
        stopElapsedTimer();
        const fixtureRes = buildFixtureTelephoneResponse(
          names,
          targetPreset,
          targetChannel,
        );
        dispatchRun({ type: "RUN_SUCCEEDED", response: fixtureRes });
      }, 220);
      return;
    }

    const controller = new AbortController();
    runAbortRef.current = controller;

    try {
      const response = await runTelephoneTest(
        { names, preset_id: targetPreset, channel: targetChannel },
        controller.signal,
      );
      stopElapsedTimer();
      dispatchRun({ type: "RUN_SUCCEEDED", response });
    } catch (err) {
      stopElapsedTimer();
      if (isAbortError(err)) return;
      if (err instanceof ApiError) {
        if (err.status === 400) {
          setValidationError(err.message);
          dispatchRun({ type: "CANCEL_RUN" });
          return;
        }
        dispatchRun({
          type: "RUN_FAILED",
          code: err.status,
          message: err.message,
        });
        return;
      }
      dispatchRun({
        type: "RUN_FAILED",
        message: "Unexpected error running Telephone Test. Please retry.",
      });
    }
  };

  const handleRunTest = () => {
    const parsed = parseCandidateInput(namesInput);
    if (!parsed.valid) {
      setValidationError(parsed.error);
      return;
    }
    setValidationError(null);
    void executeTelephoneTest(parsed.names, presetId, channel);
  };

  const handleCancelRun = () => {
    runAbortRef.current?.abort();
    stopElapsedTimer();
    dispatchRun({ type: "CANCEL_RUN" });
  };

  const handleLoadSampleShortlist = () => {
    const targetNames = sampleShortlist.names;
    const targetPreset = sampleShortlist.preset_id;
    const targetChannel = sampleShortlist.channel;
    setNamesInput(targetNames.join(", "));
    setPresetId(targetPreset);
    setChannel(targetChannel);
    setValidationError(null);
    void executeTelephoneTest(targetNames, targetPreset, targetChannel);
  };

  const handleRetryCell = async (
    nameResult: NameResult,
    cell: RegionCellResult,
  ) => {
    retryAbortRef.current?.abort();
    const retryKey = `${nameResult.name}::${cell.lang}`;
    dispatchRun({ type: "START_CELL_RETRY", cellKey: retryKey });

    if (backendUnavailable || backendMode === "FIXTURE") {
      window.setTimeout(() => {
        const recovered = buildFixtureNameSurgeryResponse(
          nameResult.name,
          nameResult.name,
          channel,
          [cell.lang],
        );
        dispatchRun({
          type: "MERGE_NAME_RESULT",
          originalName: nameResult.name,
          updated: recovered.name_result,
        });
      }, 260);
      return;
    }

    const controller = new AbortController();
    retryAbortRef.current = controller;

    try {
      const recovered = await runNameSurgeryRetest(
        {
          original_name: nameResult.name,
          edited_name: nameResult.name,
          preset_id: presetId,
          channel,
          target_langs: [cell.lang],
        },
        controller.signal,
      );
      dispatchRun({
        type: "MERGE_NAME_RESULT",
        originalName: nameResult.name,
        updated: recovered.name_result,
      });
    } catch (err) {
      if (isAbortError(err)) return;
      dispatchRun({
        type: "RUN_FAILED",
        code: err instanceof ApiError ? err.status : undefined,
        message:
          err instanceof ApiError
            ? err.message
            : `Could not retry ${cell.label} cell. Please try again.`,
      });
    }
  };

  const handleInspectCell = (nameResult: NameResult, cell: RegionCellResult) => {
    setSelectedNameKey(nameResult.name);
    setSelectedLang(cell.lang);
    dispatchMutation({ type: "RESET_DRAWER_STATE" });
    setDrawerOpen(true);
  };

  const handleOpenFixMyName = (nameResult: NameResult) => {
    const weakest =
      [...nameResult.cells]
        .filter((c) => c.status === "OK")
        .sort((a, b) => (a.survival_pct ?? 100) - (b.survival_pct ?? 100))[0] ??
      nameResult.cells[0];
    setSelectedNameKey(nameResult.name);
    setSelectedLang(weakest?.lang ?? null);
    dispatchMutation({ type: "RESET_DRAWER_STATE" });
    setDrawerOpen(true);
  };

  const handleRunSurgeryRetest = async (
    originalName: string,
    editedName: string,
    targetLangs: SupportedLang[] | null,
  ) => {
    surgeryAbortRef.current?.abort();
    dispatchMutation({ type: "START_SURGERY_RETEST" });

    if (backendUnavailable || backendMode === "FIXTURE") {
      window.setTimeout(() => {
        const res = buildFixtureNameSurgeryResponse(
          originalName,
          editedName,
          channel,
          targetLangs,
        );
        dispatchMutation({ type: "SURGERY_SUCCEEDED", result: res });
      }, 240);
      return;
    }

    const controller = new AbortController();
    surgeryAbortRef.current = controller;

    try {
      const res = await runNameSurgeryRetest(
        {
          original_name: originalName,
          edited_name: editedName,
          preset_id: presetId,
          channel,
          target_langs: targetLangs,
        },
        controller.signal,
      );
      dispatchMutation({ type: "SURGERY_SUCCEEDED", result: res });
    } catch (err) {
      if (isAbortError(err)) return;
      dispatchMutation({
        type: "SURGERY_FAILED",
        message:
          err instanceof ApiError
            ? err.message
            : "Could not complete Name Surgery re-test. Please retry.",
      });
    }
  };

  const handleApplySurgeryResult = (
    originalName: string,
    updated: NameResult,
    isFullReplace: boolean,
  ) => {
    if (isFullReplace) {
      dispatchRun({
        type: "REPLACE_NAME_IN_MATRIX",
        sourceName: originalName,
        replacement: updated,
      });
    } else {
      dispatchRun({ type: "MERGE_NAME_RESULT", originalName, updated });
    }
    setSelectedNameKey(updated.name);
  };

  const handleRunFixMyName = async (nameResult: NameResult) => {
    fixAbortRef.current?.abort();
    dispatchMutation({ type: "START_FIX_MY_NAME" });

    if (backendUnavailable || backendMode === "FIXTURE") {
      window.setTimeout(() => {
        const res = buildFixtureFixMyNameResponse(
          nameResult.name,
          nameResult.overall_survival_pct,
          channel,
        );
        dispatchMutation({ type: "FIX_MY_NAME_SUCCEEDED", result: res });
      }, 300);
      return;
    }

    const failingCells: FailingCellSummary[] = nameResult.cells
      .filter((c) => c.status === "OK" && c.survival_pct !== null)
      .sort((a, b) => (a.survival_pct ?? 100) - (b.survival_pct ?? 100))
      .slice(0, 6)
      .map((c) => ({
        lang: c.lang,
        heard: (c.stripped_transcript || c.raw_transcript || "").slice(0, 80),
        survival_pct: c.survival_pct ?? 0,
      }));

    const controller = new AbortController();
    fixAbortRef.current = controller;

    try {
      const res = await runFixMyName(
        {
          name: nameResult.name,
          preset_id: presetId,
          channel,
          baseline_survival_pct: nameResult.overall_survival_pct,
          failing_cells: failingCells,
          max_mutations: 3,
        },
        controller.signal,
      );
      dispatchMutation({ type: "FIX_MY_NAME_SUCCEEDED", result: res });
    } catch (err) {
      if (isAbortError(err)) return;
      dispatchMutation({
        type: "FIX_MY_NAME_FAILED",
        message:
          err instanceof ApiError
            ? err.message
            : "Could not complete Fix My Name run. Please retry.",
      });
    }
  };

  const handleApplyMutation = (sourceName: string, mutation: NameResult) => {
    dispatchRun({
      type: "REPLACE_NAME_IN_MATRIX",
      sourceName,
      replacement: mutation,
    });
    setSelectedNameKey(mutation.name);
    setDrawerOpen(false);
  };

  const activeModeDisclosure: ModeDisclosure =
    runState.response?.mode_disclosure ?? backendMode;

  const handleToggleAudio = (
    clipId: string,
    audioUrl: string | null,
    seed: string,
  ) => {
    const fixtureFallbackSeed =
      activeModeDisclosure === "FIXTURE" ? seed : undefined;
    void audioController.toggle(clipId, audioUrl, fixtureFallbackSeed);
  };

  const results = runState.response?.results ?? [];

  const selectedNameResult =
    results.find(
      (r) => r.name.toLowerCase() === (selectedNameKey ?? "").toLowerCase(),
    ) ?? null;

  const selectedCell =
    selectedNameResult?.cells.find((c) => c.lang === selectedLang) ??
    selectedNameResult?.cells[0] ??
    null;

  return (
    <TooltipProvider delayDuration={200}>
      <div className="min-h-screen bg-[var(--lab-canvas)] text-[var(--lab-ink)]">
        <LabHeader
          modeDisclosure={activeModeDisclosure}
          channel={channel}
          channelApplied={runState.response?.channel_applied}
        />

        <main className="mx-auto max-w-[1280px] space-y-4 px-4 py-5 sm:px-6">
          <InputBar
            presets={presets}
            sampleShortlist={sampleShortlist}
            selectedPreset={presetId}
            onPresetChange={setPresetId}
            channel={channel}
            onChannelChange={setChannel}
            namesInput={namesInput}
            onNamesInputChange={(val) => {
              setNamesInput(val);
              if (validationError) setValidationError(null);
            }}
            validationError={validationError}
            isLoading={runState.phase === "loading" || runState.phase === "slow"}
            onRunTest={handleRunTest}
            onCancelRun={handleCancelRun}
            onLoadSampleShortlist={handleLoadSampleShortlist}
          />

          <StatusBanner
            phase={runState.phase}
            backendMode={backendMode}
            backendUnavailable={backendUnavailable}
            response={runState.response}
            elapsedMs={runState.elapsedMs}
            errorMessage={runState.errorMessage}
            errorCode={runState.errorCode}
            audioError={audioError}
            onRetry={handleRunTest}
            onCancel={handleCancelRun}
          />

          <SurvivalMatrix
            results={results}
            isLoading={runState.phase === "loading" || runState.phase === "slow"}
            activeAudioId={activeAudioId}
            retryingCellKey={runState.retryingCellKey}
            channel={channel}
            onToggleAudio={handleToggleAudio}
            onInspectCell={handleInspectCell}
            onOpenFixMyName={handleOpenFixMyName}
            onRetryCell={(nr, cell) => void handleRetryCell(nr, cell)}
          />
        </main>

        <NameSurgeryDrawer
          open={drawerOpen}
          onOpenChange={(open) => {
            setDrawerOpen(open);
            if (!open) {
              surgeryAbortRef.current?.abort();
              fixAbortRef.current?.abort();
              audioController.stop();
            }
          }}
          nameResult={selectedNameResult}
          selectedCell={selectedCell}
          channel={channel}
          activeAudioId={activeAudioId}
          mutationState={mutationState}
          onToggleAudio={handleToggleAudio}
          onRunSurgeryRetest={(orig, edited, langs) =>
            void handleRunSurgeryRetest(orig, edited, langs)
          }
          onApplySurgeryResult={handleApplySurgeryResult}
          onRunFixMyName={(nr) => void handleRunFixMyName(nr)}
          onApplyMutation={handleApplyMutation}
        />
      </div>
    </TooltipProvider>
  );
}

export default App;
