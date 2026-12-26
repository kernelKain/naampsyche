"""Pure-Python G.711 u-law -> PCM16 WAV framing and bounded SHA-1 single-flight LRU cache."""

from __future__ import annotations

import asyncio
import hashlib
import io
import struct
import wave
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from app.schemas import ModeDisclosure

T = TypeVar("T")

DEFAULT_MAX_CACHE_ENTRIES = 200
DEFAULT_MAX_CACHE_BYTES = 64 * 1024 * 1024  # 64 MB


class AudioCacheOversizedError(Exception):
    """Raised when a synthesized audio clip exceeds the configured cache byte budget."""


def _build_ulaw_lut() -> tuple[int, ...]:
    """ITU-T G.711 u-law byte -> signed 16-bit PCM lookup table (zero native/FFmpeg deps)."""
    lut: list[int] = []
    for byte in range(256):
        u = ~byte & 0xFF
        sign = u & 0x80
        exponent = (u >> 4) & 0x07
        mantissa = u & 0x0F
        sample = ((mantissa << 3) + 0x84) << exponent
        sample -= 0x84
        lut.append(-sample if sign else sample)
    return tuple(lut)


ULAW_LUT: tuple[int, ...] = _build_ulaw_lut()


def ulaw_to_pcm16_wav(raw: bytes, default_sample_rate: int = 8000) -> bytes:
    """Convert raw headerless G.711 u-law bytes (or u-law RIFF WAV) to browser-playable PCM16 WAV."""
    sample_rate = default_sample_rate
    channels = 1
    ulaw_payload = raw

    if raw[:4] == b"RIFF" and len(raw) >= 44:
        fmt_idx = raw.find(b"fmt ")
        if fmt_idx != -1 and fmt_idx + 24 <= len(raw):
            audio_fmt, wav_channels, wav_rate = struct.unpack_from("<HHI", raw, fmt_idx + 8)
            if audio_fmt == 1:
                return raw  # Already standard PCM16 WAV
            channels = max(int(wav_channels), 1)
            sample_rate = int(wav_rate) or default_sample_rate
        data_idx = raw.find(b"data")
        if data_idx != -1 and data_idx + 8 <= len(raw):
            data_len = struct.unpack_from("<I", raw, data_idx + 4)[0]
            ulaw_payload = raw[data_idx + 8 : data_idx + 8 + data_len]

    pcm_samples = struct.pack(f"<{len(ulaw_payload)}h", *(ULAW_LUT[b] for b in ulaw_payload))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_samples)
    return buf.getvalue()


def compute_clip_sha1(
    *,
    name: str,
    lang: str,
    speaker: str,
    carrier_version: str,
    channel: str,
) -> str:
    """Deterministic SHA-1 key for TTS+ASR clip caching and single-flight deduplication."""
    payload = f"{name.strip().lower()}|{lang}|{speaker}|{carrier_version}|{channel}"
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CachedClip:
    sha1: str
    audio_bytes: bytes
    raw_transcript: str
    channel_applied: str
    mode_disclosure: ModeDisclosure

    @property
    def size_bytes(self) -> int:
        return len(self.audio_bytes) + len(self.raw_transcript.encode("utf-8"))


@dataclass
class _InFlightSlot:
    task: asyncio.Task[CachedClip]
    waiters: int = 0


class AudioLRUCache:
    """Bounded in-memory SHA-1 LRU cache with independent-task single-flight deduplication."""

    def __init__(
        self,
        max_entries: int = DEFAULT_MAX_CACHE_ENTRIES,
        max_bytes: int = DEFAULT_MAX_CACHE_BYTES,
    ) -> None:
        self.max_entries = max(1, max_entries)
        self.max_bytes = max(1024, max_bytes)
        self._entries: OrderedDict[str, CachedClip] = OrderedDict()
        self._total_bytes: int = 0
        self._inflight: dict[str, _InFlightSlot] = {}

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    @property
    def total_bytes(self) -> int:
        return self._total_bytes

    def get(self, sha1: str) -> CachedClip | None:
        entry = self._entries.get(sha1)
        if entry is None:
            return None
        self._entries.move_to_end(sha1)
        return entry

    def get_audio(self, sha1: str) -> bytes | None:
        entry = self.get(sha1)
        return entry.audio_bytes if entry is not None else None

    def put(self, entry: CachedClip) -> bool:
        if entry.size_bytes > self.max_bytes:
            return False  # Refuse to store a single clip larger than total budget
        existing = self._entries.pop(entry.sha1, None)
        if existing is not None:
            self._total_bytes -= existing.size_bytes
        self._entries[entry.sha1] = entry
        self._total_bytes += entry.size_bytes
        self._evict()
        return True

    def _evict(self) -> None:
        while self._entries and (
            len(self._entries) > self.max_entries or self._total_bytes > self.max_bytes
        ):
            _, oldest = self._entries.popitem(last=False)
            self._total_bytes -= oldest.size_bytes

    async def get_or_compute(
        self,
        sha1: str,
        producer: Callable[[], Awaitable[CachedClip]],
    ) -> tuple[CachedClip, bool]:
        """Return (entry, cache_hit) with independent producer task and waiter refcounting."""
        cached = self.get(sha1)
        if cached is not None:
            return cached, True

        slot = self._inflight.get(sha1)
        joined = slot is not None
        if slot is None:

            async def _run_and_store() -> CachedClip:
                try:
                    entry = await producer()
                    if not self.put(entry):
                        raise AudioCacheOversizedError(
                            f"Audio clip ({entry.size_bytes} bytes) exceeds cache budget ({self.max_bytes} bytes)."
                        )
                    return entry
                finally:
                    current = self._inflight.get(sha1)
                    if current is not None and current.task is asyncio.current_task():
                        self._inflight.pop(sha1, None)

            task = asyncio.create_task(_run_and_store())
            slot = _InFlightSlot(task=task, waiters=0)
            self._inflight[sha1] = slot

        slot.waiters += 1
        try:
            entry = await asyncio.shield(slot.task)
            return entry, joined
        finally:
            slot.waiters -= 1
            if slot.waiters <= 0 and not slot.task.done():
                slot.task.cancel()
                if self._inflight.get(sha1) is slot:
                    self._inflight.pop(sha1, None)
                await asyncio.gather(slot.task, return_exceptions=True)
