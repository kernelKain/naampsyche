"""Offline FastAPI route, bounded R3 mutator, rate-limit, audio, and error-boundary tests."""

from __future__ import annotations

import httpx
import pytest
from app.api.rate_limit import RateLimitExceededError, SlidingWindowRateLimiter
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
        self._record_upstream_attempt()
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


async def test_spa_fallback_returns_404_for_unknown_api_and_uses_relative_containment(tmp_path) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html>SPA</html>")
    sibling_dir = tmp_path / "dist_secret"
    sibling_dir.mkdir()
    (sibling_dir / "leak.txt").write_text("TOP_SECRET")

    app = create_app(
        sarvam_client=MutatorFakeClient(),
        audio_cache=AudioLRUCache(),
        rate_limiter=SlidingWindowRateLimiter(),
        static_dist_dir=dist_dir,
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        api_root = await http.get("/api")
        assert api_root.status_code == 404
        api_missing = await http.get("/api/nonexistent")
        assert api_missing.status_code == 404
        spa_route = await http.get("/lab/surgery")
        assert spa_route.status_code == 200
        assert "SPA" in spa_route.text
        sibling_attempt = await http.get("/%2e%2e/dist_secret/leak.txt")
        assert sibling_attempt.status_code == 200
        assert "SPA" in sibling_attempt.text
        assert "TOP_SECRET" not in sibling_attempt.text


async def test_rate_limiter_ignores_spoofed_xff_by_default_and_fails_closed_at_capacity() -> None:
    limiter = SlidingWindowRateLimiter(telephone_limit=2, fix_my_name_limit=1, max_tracked_keys=2)
    http, _ = _make_client(limiter=limiter)
    async with http:
        payload = {
            "name": "Xyliq",
            "preset_id": "startup",
            "channel": "phone_8khz",
            "baseline_survival_pct": 60.0,
            "max_mutations": 1,
        }
        r1 = await http.post("/api/fix-my-name", json=payload, headers={"X-Forwarded-For": "1.1.1.1"})
        assert r1.status_code == 200
        # Spoofing a different X-Forwarded-For must NOT bypass default direct-IP limiting
        r2 = await http.post("/api/fix-my-name", json=payload, headers={"X-Forwarded-For": "2.2.2.2"})
        assert r2.status_code == 429

    # Fail-closed when all tracked buckets are active
    cap_limiter = SlidingWindowRateLimiter(telephone_limit=5, max_tracked_keys=2)
    cap_limiter.check_and_record("10.0.0.1", "telephone_test")
    cap_limiter.check_and_record("10.0.0.2", "telephone_test")
    with pytest.raises(RateLimitExceededError):
        cap_limiter.check_and_record("10.0.0.3", "telephone_test")

    # Capacity-recovery retry_after uses latest timestamp dq[-1] (when a bucket can be pruned),
    # while individual bucket limits still use oldest timestamp timestamps[0]
    import time as time_mod
    from collections import deque

    now = time_mod.monotonic()
    rec_limiter = SlidingWindowRateLimiter(telephone_limit=2, window_seconds=100.0, max_tracked_keys=2)
    # Bucket A has an old first hit (expires in 10s) and a very recent hit (expires in 95s)
    rec_limiter._buckets[("10.0.0.1", "telephone_test")] = deque([now - 90.0, now - 5.0])
    # Bucket B's latest hit expires in 50s -> earliest full-bucket eviction is ~50s, NOT ~10s
    rec_limiter._buckets[("10.0.0.2", "telephone_test")] = deque([now - 50.0])

    with pytest.raises(RateLimitExceededError) as cap_exc:
        rec_limiter.check_and_record("10.0.0.3", "telephone_test")
    assert 45 <= cap_exc.value.retry_after_s <= 55

    # Bucket A's own per-bucket request limit still recovers on timestamps[0] (~10s)
    with pytest.raises(RateLimitExceededError) as bucket_exc:
        rec_limiter.check_and_record("10.0.0.1", "telephone_test")
    assert 5 <= bucket_exc.value.retry_after_s <= 15


async def test_best_mutation_picks_ok_candidate_over_all_error_candidate() -> None:
    from app.clients.sarvam import SarvamClientError

    class SelectiveFailMutatorClient(MutatorFakeClient):
        async def synthesize_tts(self, *, text: str, **kwargs):  # type: ignore[override]
            if "Mithra" in text:
                self._record_upstream_attempt()
                self.tts_calls += 1
                raise SarvamClientError("Timeout", status_code=504, retryable=True)
            return await super().synthesize_tts(text=text, **kwargs)

    http, _ = _make_client(fake_sarvam=SelectiveFailMutatorClient())
    async with http:
        resp = await http.post(
            "/api/fix-my-name",
            json={
                "name": "Xyliq",
                "preset_id": "startup",
                "channel": "clean",
                "baseline_survival_pct": 60.0,
                "max_mutations": 2,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "PARTIAL"
        assert len(data["mutations_tested"]) == 2
        assert data["best_mutation"]["name"] == "Silik"
        assert any(c["status"] == "OK" for c in data["best_mutation"]["cells"])


async def test_inline_audio_data_uri_flag_and_size_guard(monkeypatch) -> None:
    import base64

    monkeypatch.setenv("INLINE_AUDIO_DATA_URI", "true")
    http, _ = _make_client()
    async with http:
        tel = await http.post(
            "/api/telephone-test",
            json={"names": ["Mithra"], "preset_id": "startup", "channel": "phone_8khz"},
        )
        assert tel.status_code == 200
        cells = tel.json()["results"][0]["cells"]
        assert len(cells) == 6
        for cell in cells:
            assert cell["audio_url"].startswith("data:audio/wav;base64,")
            raw = base64.b64decode(cell["audio_url"].split(",", 1)[1])
            assert raw[:4] == b"RIFF"

        surg = await http.post(
            "/api/name-surgery/retest",
            json={
                "original_name": "Xyliq",
                "edited_name": "Mithra",
                "preset_id": "startup",
                "channel": "phone_8khz",
                "target_langs": ["hi-IN"],
            },
        )
        assert surg.status_code == 200
        assert surg.json()["name_result"]["cells"][0]["audio_url"].startswith("data:audio/wav;base64,")

        fix = await http.post(
            "/api/fix-my-name",
            json={
                "name": "Xyliq",
                "preset_id": "startup",
                "channel": "phone_8khz",
                "baseline_survival_pct": 50.0,
                "max_mutations": 1,
            },
        )
        assert fix.status_code == 200
        assert fix.json()["mutations_tested"][0]["cells"][0]["audio_url"].startswith("data:audio/wav;base64,")

    # Verify cumulative size guard leaves overflow cells on /api/audio/{sha1}
    app = create_app(sarvam_client=MutatorFakeClient(), audio_cache=AudioLRUCache())
    orch = app.state.orchestrator
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http2:
        monkeypatch.setenv("INLINE_AUDIO_DATA_URI", "false")
        res = await http2.post(
            "/api/telephone-test",
            json={"names": ["Mithra"], "preset_id": "startup", "channel": "phone_8khz"},
        )
        from app.schemas import TelephoneTestResponse

        parsed = TelephoneTestResponse.model_validate(res.json())
        monkeypatch.setenv("INLINE_AUDIO_DATA_URI", "true")
        first_bytes = app.state.audio_cache.get_audio(parsed.results[0].cells[0].audio_sha1)
        assert first_bytes is not None
        one_uri_len = len(f"data:audio/wav;base64,{base64.b64encode(first_bytes).decode('ascii')}")
        # Allow room for strictly 1 WAV data URI
        orch.apply_inline_audio_if_enabled(parsed.results, max_total_chars=one_uri_len + 10)
        urls = [c.audio_url for c in parsed.results[0].cells]
        assert sum(1 for u in urls if u and u.startswith("data:audio/wav;base64,")) == 1
        assert sum(1 for u in urls if u and u.startswith("/api/audio/")) == 5


async def test_vercel_api_entrypoint_imports_and_serves_health(monkeypatch) -> None:
    import importlib.util
    from pathlib import Path

    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "abcdef1234567890")
    monkeypatch.delenv("GIT_SHA", raising=False)
    monkeypatch.delenv("INLINE_AUDIO_DATA_URI", raising=False)
    monkeypatch.delenv("TRUST_PROXY_HEADERS", raising=False)

    entrypoint = Path(__file__).resolve().parents[3] / "api" / "index.py"
    spec = importlib.util.spec_from_file_location("naampsyche_vercel_api_test", entrypoint)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mod.app), base_url="http://test") as http:
        health = await http.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["git_sha"] == "abcdef1"
        presets = await http.get("/api/presets")
        assert presets.status_code == 200
        assert len(presets.json()["presets"]) == 4
