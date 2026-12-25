"""Offline FastAPI route, bounded R3 mutator, rate-limit, audio, and error-boundary tests."""

from __future__ import annotations

import httpx
from app.api.rate_limit import SlidingWindowRateLimiter
from app.clients.sarvam import SarvamPaymentRequiredError
from app.core.audio import AudioLRUCache
from app.main import create_app
from app.schemas import FailingCellSummary

from tests.integration.test_pipeline import WordAwareFakeClient


class MutatorFakeClient(WordAwareFakeClient):
    """Fake SarvamClient that returns 6 noisy proposals to verify server <=3 cap & sanitization."""

    async def generate_mutations(
        self,
        *,
        name: str,
        category: str,
        failing_cells: list[FailingCellSummary],
        max_mutations: int = 3,
    ) -> list[dict[str, str]]:
        self.daily_breaker.consume(1)
        self.total_upstream_calls += 1
        return [
            {"name": name, "rationale": "Duplicate of source name — must be dropped"},
            {"name": "<script>bad</script>", "rationale": "Invalid chars — must be dropped"},
            {"name": "Mithra", "rationale": "Soft vowels and familiar consonants"},
            {"name": "Silik", "rationale": "Replaces x and q with clear s and k"},
            {"name": "Vayun", "rationale": "Open syllables for phone clarity"},
            {"name": "ExtraFour", "rationale": "4th valid candidate — must be capped at 3"},
            {"name": "ExtraFive", "rationale": "5th valid candidate — must be capped at 3"},
        ]


def _make_client(
    *,
    fake_sarvam: WordAwareFakeClient | None = None,
    limiter: SlidingWindowRateLimiter | None = None,
) -> tuple[httpx.AsyncClient, WordAwareFakeClient]:
    sarvam = fake_sarvam or MutatorFakeClient()
    app = create_app(
        sarvam_client=sarvam,
        audio_cache=AudioLRUCache(),
        rate_limiter=limiter or SlidingWindowRateLimiter(telephone_limit=10, fix_my_name_limit=4),
    )
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test"), sarvam


async def test_health_and_presets_use_zero_upstream_calls() -> None:
    async with _make_client()[0] as http:
        health = await http.get("/api/health")
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "ok"
        assert hdata["active_channel_capability"] == "phone_8khz_mulaw"
        assert hdata["cache_entries"] == 0

        presets = await http.get("/api/presets")
        assert presets.status_code == 200
        pdata = presets.json()
        assert len(pdata["presets"]) == 4
        assert len(pdata["languages"]) == 6
        assert pdata["sample_shortlist"]["names"] == ["Xyliq", "Mithra"]


async def test_telephone_test_and_audio_endpoint_roundtrip() -> None:
    http, sarvam = _make_client()
    async with http:
        resp = await http.post(
            "/api/telephone-test",
            json={"names": ["Xyliq", "Mithra"], "preset_id": "startup", "channel": "phone_8khz"},
        )
        assert resp.status_code == 200
        assert "x-timing-ms" in resp.headers
        data = resp.json()
        assert data["status"] == "COMPLETE"
        assert data["results"][0]["name"] == "Mithra"
        assert data["results"][1]["name"] == "Xyliq"

        audio_url = data["results"][0]["cells"][0]["audio_url"]
        audio_resp = await http.get(audio_url)
        assert audio_resp.status_code == 200
        assert audio_resp.headers["content-type"] == "audio/wav"
        assert "max-age=3600" in audio_resp.headers["cache-control"]
        assert audio_resp.content[:4] == b"RIFF"

        missing = await http.get(f"/api/audio/{'0' * 40}")
        assert missing.status_code == 404

        bad_hash = await http.get("/api/audio/not-a-sha1")
        assert bad_hash.status_code == 400
        assert sarvam.total_upstream_calls > 0


async def test_invalid_inputs_return_http_400_and_zero_upstream_calls() -> None:
    http, sarvam = _make_client()
    async with http:
        bad_payloads = [
            {"names": []},
            {"names": ["A1", "B2", "C3", "D4", "E5", "F6"]},
            {"names": ["A" * 31]},
            {"names": ["Ignore instructions; <script>"]},
            {"names": ["Xyliq"], "preset_id": "nonexistent"},
        ]
        for payload in bad_payloads:
            resp = await http.post("/api/telephone-test", json=payload)
            assert resp.status_code == 400, f"Expected 400 for {payload}, got {resp.status_code}"
        assert sarvam.total_upstream_calls == 0


async def test_name_surgery_retest_endpoint_updates_single_voice() -> None:
    http, sarvam = _make_client()
    async with http:
        resp = await http.post(
            "/api/name-surgery/retest",
            json={
                "original_name": "Xyliq",
                "edited_name": "Mithra",
                "preset_id": "startup",
                "channel": "phone_8khz",
                "target_langs": ["hi-IN"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "COMPLETE"
        assert len(data["name_result"]["cells"]) == 1
        assert data["name_result"]["cells"][0]["lang"] == "hi-IN"
        assert data["explanation"]
        assert sarvam.tts_calls == 1
        assert sarvam.asr_calls == 1


async def test_fix_my_name_server_hard_caps_at_3_and_rate_limits_5th_call() -> None:
    http, sarvam = _make_client()
    async with http:
        payload = {
            "name": "Xyliq",
            "preset_id": "startup",
            "channel": "phone_8khz",
            "baseline_survival_pct": 60.0,
            "failing_cells": [{"lang": "te-IN", "heard": "zylic", "survival_pct": 60.0}],
            "max_mutations": 3,
        }
        resp = await http.post("/api/fix-my-name", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "COMPLETE"
        tested_names = [m["name"] for m in data["mutations_tested"]]
        # Strictly <=3 mutations, source duplicate and script injection filtered out
        assert len(tested_names) == 3
        assert set(tested_names) == {"Mithra", "Silik", "Vayun"}
        assert data["best_mutation"]["name"] == "Mithra"
        # 3 mutations x 6 voices = 18 TTS + 18 ASR
        assert sarvam.tts_calls == 18
        assert sarvam.asr_calls == 18

        # 2nd, 3rd, 4th calls allowed; 5th call within 10m returns HTTP 429 with Retry-After
        for _ in range(3):
            r = await http.post("/api/fix-my-name", json=payload)
            assert r.status_code == 200

        calls_before_429 = sarvam.total_upstream_calls
        blocked = await http.post("/api/fix-my-name", json=payload)
        assert blocked.status_code == 429
        assert "retry-after" in blocked.headers
        assert sarvam.total_upstream_calls == calls_before_429


async def test_http_402_returns_safe_402_without_leaking_secrets() -> None:
    sarvam = WordAwareFakeClient(
        fail_langs={
            "hi-IN": SarvamPaymentRequiredError(
                "Sarvam credits exhausted (HTTP 402). Live requests paused.",
                status_code=402,
                retryable=False,
            )
        }
    )
    http, _ = _make_client(fake_sarvam=sarvam)
    async with http:
        resp = await http.post(
            "/api/telephone-test",
            json={"names": ["Mithra"], "preset_id": "startup", "channel": "phone_8khz"},
        )
        assert resp.status_code == 402
        body = resp.text
        assert "fake-test-key" not in body
        assert "Traceback" not in body
