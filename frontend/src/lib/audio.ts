/**
 * Single-active HTML5 <audio> playback controller.
 * Enforces mutual exclusion across all region cells, drawer clips, and Fix My Name rows.
 */

type Listener = (activeId: string | null, errorMsg: string | null) => void;

class SingleActiveAudioController {
  private audioEl: HTMLAudioElement | null = null;
  private activeId: string | null = null;
  private listeners = new Set<Listener>();
  private fixtureUrlCache = new Map<string, string>();

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private emit(errorMsg: string | null = null) {
    for (const listener of this.listeners) {
      listener(this.activeId, errorMsg);
    }
  }

  stop() {
    if (this.audioEl) {
      this.audioEl.pause();
      this.audioEl.currentTime = 0;
      this.audioEl.onended = null;
      this.audioEl.onerror = null;
      this.audioEl = null;
    }
    if (this.activeId !== null) {
      this.activeId = null;
      this.emit(null);
    }
  }

  async toggle(clipId: string, audioUrl: string | null, fixtureSeed?: string): Promise<void> {
    if (this.activeId === clipId) {
      this.stop();
      return;
    }

    this.stop();

    const resolvedUrl =
      audioUrl ?? (fixtureSeed ? this.getFixtureToneDataUrl(fixtureSeed) : null);
    if (!resolvedUrl) {
      this.emit("Audio clip is unavailable for this cell.");
      return;
    }

    const el = new Audio(resolvedUrl);
    this.audioEl = el;
    this.activeId = clipId;
    this.emit(null);

    el.onended = () => {
      if (this.activeId === clipId) {
        this.activeId = null;
        this.audioEl = null;
        this.emit(null);
      }
    };

    el.onerror = () => {
      if (this.activeId === clipId) {
        this.activeId = null;
        this.audioEl = null;
        this.emit("Could not play audio clip. Re-run the test if the cache expired.");
      }
    };

    try {
      await el.play();
    } catch {
      if (this.activeId === clipId) {
        this.activeId = null;
        this.audioEl = null;
        this.emit("Browser blocked audio playback. Click Play again to start audio.");
      }
    }
  }

  /**
   * Generates a short, deterministic PCM16 WAV tone purely for FIXTURE mode
   * so single-active audio UX can be verified in fixture mode before live audio playback.
   */
  private getFixtureToneDataUrl(seed: string): string {
    const cached = this.fixtureUrlCache.get(seed);
    if (cached) return cached;

    let hash = 0;
    for (let i = 0; i < seed.length; i += 1) {
      hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
    }

    const sampleRate = 8000;
    const durationSec = 0.65;
    const numSamples = Math.floor(sampleRate * durationSec);
    const baseFreq = 260 + (hash % 180);
    const secondFreq = baseFreq * (seed.includes("phone") ? 1.18 : 1.33);

    const buffer = new ArrayBuffer(44 + numSamples * 2);
    const view = new DataView(buffer);

    const writeString = (offset: number, value: string) => {
      for (let i = 0; i < value.length; i += 1) {
        view.setUint8(offset + i, value.charCodeAt(i));
      }
    };

    writeString(0, "RIFF");
    view.setUint32(4, 36 + numSamples * 2, true);
    writeString(8, "WAVE");
    writeString(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeString(36, "data");
    view.setUint32(40, numSamples * 2, true);

    for (let i = 0; i < numSamples; i += 1) {
      const t = i / sampleRate;
      const env = Math.sin((Math.PI * i) / numSamples);
      const freq = t < durationSec * 0.5 ? baseFreq : secondFreq;
      const sample = Math.sin(2 * Math.PI * freq * t) * env * 0.25;
      view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * 32767, true);
    }

    const bytes = new Uint8Array(buffer);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 1) {
      binary += String.fromCharCode(bytes[i]);
    }
    const dataUrl = `data:audio/wav;base64,${btoa(binary)}`;
    this.fixtureUrlCache.set(seed, dataUrl);
    return dataUrl;
  }
}

export const audioController = new SingleActiveAudioController();
