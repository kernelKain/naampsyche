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
} from "@/fixtures/acousticFixtures";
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
  ModeDisclosure,
  NameResult,
  PresetId,
  RegionCellResult,
  SupportedLang,
} from "@/types/api";

export function App() {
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

  const timerRef = useRef<number | null>(null);
  const tickRef = useRef<number | null>(null);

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
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      if (tickRef.current !== null) window.clearInterval(tickRef.current);
    };
  }, []);

  const clearPendingTimers = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (tickRef.current !== null) {
      window.clearInterval(tickRef.current);
      tickRef.current = null;
    }
  };

  const executeFixtureRun = (
    names: string[],
    targetPreset: PresetId,
    targetChannel: ChannelType,
    options?: { simulatePartial?: boolean; simulateSlowMs?: number },
  ) => {
    clearPendingTimers();
    audioController.stop();
    dispatchRun({ type: "START_RUN" });

    const startedAt = Date.now();
    const delayMs = options?.simulateSlowMs ?? 240;

    if (delayMs > 1000) {
      dispatchRun({ type: "TICK_ELAPSED", elapsedMs: 8500 });
    }

    tickRef.current = window.setInterval(() => {
      const elapsed =
        delayMs > 1000 ? 8500 + (Date.now() - startedAt) : Date.now() - startedAt;
      dispatchRun({ type: "TICK_ELAPSED", elapsedMs: elapsed });
    }, 200);

    timerRef.current = window.setTimeout(() => {
      clearPendingTimers();
      const response = buildFixtureTelephoneResponse(
        names,
        targetPreset,
        targetChannel,
        { simulatePartial: options?.simulatePartial },
      );
      dispatchRun({ type: "RUN_SUCCEEDED", response });
    }, delayMs);
  };

  const handleRunTest = () => {
    const parsed = parseCandidateInput(namesInput);
    if (!parsed.valid) {
      setValidationError(parsed.error);
      return;
    }
    setValidationError(null);
    executeFixtureRun(parsed.names, presetId, channel);
  };

  const handleCancelRun = () => {
    clearPendingTimers();
    dispatchRun({ type: "CANCEL_RUN" });
  };

  const handleLoadSampleShortlist = () => {
    const sample = "Xyliq, Mithra";
    setNamesInput(sample);
    setPresetId("startup");
    setChannel("phone_8khz");
    setValidationError(null);
    executeFixtureRun(["Xyliq", "Mithra"], "startup", "phone_8khz");
  };

  const handleLoadStressSample = () => {
    const sample = "Vayu, Xyliq, QuickPay Bharat Express";
    setNamesInput(sample);
    setValidationError(null);
    executeFixtureRun(
      ["Vayu", "Xyliq", "QuickPay Bharat Express"],
      presetId,
      channel,
    );
  };

  const handleSimulatePartial = () => {
    const parsed = parseCandidateInput(namesInput || "Xyliq, Mithra");
    const names = parsed.valid ? parsed.names : ["Xyliq", "Mithra"];
    if (!namesInput.trim()) setNamesInput("Xyliq, Mithra");
    setValidationError(null);
    executeFixtureRun(names, presetId, channel, { simulatePartial: true });
  };

  const handleSimulateSlow = () => {
    const parsed = parseCandidateInput(namesInput || "Xyliq, Mithra");
    const names = parsed.valid ? parsed.names : ["Xyliq", "Mithra"];
    if (!namesInput.trim()) setNamesInput("Xyliq, Mithra");
    setValidationError(null);
    executeFixtureRun(names, presetId, channel, { simulateSlowMs: 3500 });
  };

  const handleSimulateError = () => {
    clearPendingTimers();
    dispatchRun({
      type: "RUN_FAILED",
      code: 503,
      message:
        "Acoustic service temporarily unavailable (HTTP 503). No credits were charged. Please retry.",
    });
  };

  const handleRetryCell = (nameResult: NameResult, cell: RegionCellResult) => {
    const retryKey = `${nameResult.name}::${cell.lang}`;
    dispatchRun({ type: "START_CELL_RETRY", cellKey: retryKey });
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
    }, 320);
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

  const handleRunSurgeryRetest = (
    originalName: string,
    editedName: string,
    targetLangs: SupportedLang[] | null,
  ) => {
    dispatchMutation({ type: "START_SURGERY_RETEST" });
    window.setTimeout(() => {
      const res = buildFixtureNameSurgeryResponse(
        originalName,
        editedName,
        channel,
        targetLangs,
      );
      dispatchMutation({ type: "SURGERY_SUCCEEDED", result: res });
    }, 260);
  };

  const handleApplySurgeryResult = (originalName: string, updated: NameResult) => {
    dispatchRun({ type: "MERGE_NAME_RESULT", originalName, updated });
    setSelectedNameKey(updated.name);
  };

  const handleRunFixMyName = (nameResult: NameResult) => {
    dispatchMutation({ type: "START_FIX_MY_NAME" });
    window.setTimeout(() => {
      const res = buildFixtureFixMyNameResponse(
        nameResult.name,
        nameResult.overall_survival_pct,
        channel,
      );
      dispatchMutation({ type: "FIX_MY_NAME_SUCCEEDED", result: res });
    }, 340);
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

  const handleToggleAudio = (
    clipId: string,
    audioUrl: string | null,
    seed: string,
  ) => {
    void audioController.toggle(clipId, audioUrl, seed);
  };

  const results = runState.response?.results ?? [];
  const activeModeDisclosure: ModeDisclosure =
    runState.response?.mode_disclosure ?? "FIXTURE";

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
        <LabHeader modeDisclosure={activeModeDisclosure} channel={channel} />

        <main className="mx-auto max-w-[1280px] space-y-4 px-4 py-5 sm:px-6">
          <InputBar
            presets={DEFAULT_PRESETS}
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
            onLoadStressSample={handleLoadStressSample}
          />

          <StatusBanner
            phase={runState.phase}
            modeDisclosure={activeModeDisclosure}
            elapsedMs={runState.elapsedMs}
            errorMessage={runState.errorMessage}
            warnings={runState.response?.warnings ?? []}
            audioError={audioError}
            onRetry={handleRunTest}
            onCancel={handleCancelRun}
            onSimulatePartial={handleSimulatePartial}
            onSimulateSlow={handleSimulateSlow}
            onSimulateError={handleSimulateError}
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
            onRetryCell={handleRetryCell}
          />
        </main>

        <NameSurgeryDrawer
          open={drawerOpen}
          onOpenChange={(open) => {
            setDrawerOpen(open);
            if (!open) audioController.stop();
          }}
          nameResult={selectedNameResult}
          selectedCell={selectedCell}
          channel={channel}
          activeAudioId={activeAudioId}
          mutationState={mutationState}
          onToggleAudio={handleToggleAudio}
          onRunSurgeryRetest={handleRunSurgeryRetest}
          onApplySurgeryResult={handleApplySurgeryResult}
          onRunFixMyName={handleRunFixMyName}
          onApplyMutation={handleApplyMutation}
        />
      </div>
    </TooltipProvider>
  );
}

export default App;
