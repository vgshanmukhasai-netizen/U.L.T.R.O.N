"""Phase 3 tests: synced TTS playback, STT normalization/alternatives, fuzzy wake word, and FastAPI/WS."""

from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient
import mongomock
import numpy as np
import pytest

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from memory.mongo_store import MongoMemoryStore
from voice.listener import extract_wake_command
from voice.stt import normalize_pcm, select_best_transcript
from voice.tts import VoiceSynthesizer


class _MockGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return f"Confirmed: {messages[-1].content}"


class _MockOllama:
    model_name = "llama3.2"

    def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
        return False, []

    def list_models(self, timeout: float = 0.6) -> list[str]:
        return []

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


def test_tts_prepare_and_sync_playback_callback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    tts = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    fake_mp3 = tmp_path / "tts_cache" / "sample.mp3"

    async def _fake_synth(text: str, out_path: Path) -> None:
        out_path.write_bytes(b"ID3FAKE")

    monkeypatch.setattr(tts, "_synthesize_edge_tts", _fake_synth)

    def _fake_play(mp3_path: Path, on_playback_start=None) -> None:
        assert mp3_path.exists()
        assert tts.is_speaking is True
        if on_playback_start is not None:
            on_playback_start()
        time.sleep(0.03)

    monkeypatch.setattr(tts, "_play_mp3_blocking", _fake_play)

    mp3_path, spoken = tts.prepare_audio("**Hello** `Operator`")
    assert mp3_path is not None and mp3_path.exists()
    assert spoken == "Hello Operator"

    started = threading.Event()
    finished = threading.Event()
    tts.speak_prepared_async(
        mp3_path,
        spoken,
        on_playback_start=started.set,
        on_finish=finished.set,
    )

    assert started.wait(timeout=2.0)
    assert finished.wait(timeout=2.0)
    assert tts.is_speaking is False


def test_stt_normalize_and_alternative_selection() -> None:
    quiet = np.array([100, -100, 300, -300], dtype=np.int16)
    boosted = normalize_pcm(quiet)
    assert boosted.dtype == np.int16
    assert int(np.max(np.abs(boosted))) > 300
    assert int(np.max(np.abs(boosted))) <= 32767

    raw_google = {
        "alternative": [
            {"transcript": "hey electron open chrome", "confidence": 0.91},
            {"transcript": "hey ultron open chrome", "confidence": 0.85},
        ]
    }
    picked = select_best_transcript(raw_google, wake_word="hey ultron")
    assert picked == "hey electron open chrome"

    raw_plain = {
        "alternative": [
            {"transcript": "open vs code", "confidence": 0.72},
            {"transcript": "open visual studio code", "confidence": 0.94},
        ]
    }
    assert select_best_transcript(raw_plain, wake_word="hey ultron") == "open visual studio code"


def test_wake_word_phonetic_and_fuzzy_matching() -> None:
    for phrase, expected_cmd in [
        ("Hey Ultron", ""),
        ("Hey Altron open chrome", "open chrome"),
        ("hey ultra check system status", "check system status"),
        ("Hey electron lock screen", "lock screen"),
        ("hey ultran open vs code", "open vs code"),
    ]:
        matched, cmd = extract_wake_command(phrase, wake_word="hey ultron")
        assert matched is True, f"Expected wake match for {phrase!r}"
        assert cmd == expected_cmd

    for unrelated in ["what is the weather today", "open visual studio code", "hello computer"]:
        matched, _ = extract_wake_command(unrelated, wake_word="hey ultron")
        assert matched is False, f"Unexpected wake match for {unrelated!r}"


def test_fastapi_endpoints_and_websocket(tmp_path: Path) -> None:
    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_api_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(
        settings=settings,
        gemini_provider=_MockGemini(),
        ollama_provider=_MockOllama(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
    )
    service.tts.enabled = False
    app = create_app(service=service, static_dir=tmp_path / "no_ui")

    with TestClient(app) as client:
        r_status = client.get("/api/status")
        assert r_status.status_code == 200
        assert r_status.json()["online"] is True

        r_tel = client.get("/api/telemetry")
        assert r_tel.status_code == 200
        assert "cpu_percent" in r_tel.json()["system"]

        r_name = client.post("/api/memory/name", json={"name": "Shanmukh"})
        assert r_name.status_code == 200
        assert r_name.json()["profile"]["operator_name"] == "Shanmukh"

        r_fact = client.post("/api/memory/fact", json={"fact": "Prefers cyan and blue UI"})
        assert r_fact.status_code == 200
        assert "Prefers cyan and blue UI" in r_fact.json()["profile"]["facts"]

        r_agents = client.get("/api/agents")
        assert r_agents.status_code == 200
        assert len(r_agents.json()["agents"]) == 6

        r_toggle = client.post("/api/agents/research/toggle")
        assert r_toggle.status_code == 200
        assert r_toggle.json()["agent"]["active"] is True

        r_run = client.post("/api/agents/coding/run", json={"task": "Build helper"})
        assert r_run.status_code == 200
        assert r_run.json()["ok"] is True

        r_chat = client.post("/api/chat", json={"message": "Report core readiness"})
        assert r_chat.status_code == 200
        assert "Confirmed: Report core readiness" in r_chat.json()["assistant"]["content"]

        r_root = client.get("/")
        assert r_root.status_code == 200

        with client.websocket_connect("/ws") as ws:
            packet = ws.receive_json()
            assert packet["type"] == "telemetry"


def test_uvicorn_config_safe_under_pythonw_null_stdout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import sys
    import uvicorn

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    app = create_app(
        service=UltronService(
            settings=UltronSettings(ultron_voice_enabled=False, ultron_wake_enabled=False),
            memory_store=MongoMemoryStore(
                uri="mongodb://localhost:27017",
                db_name="ultron_pythonw_test",
                fallback_path=tmp_path / "fallback.json",
                client=mongomock.MongoClient(),
            ),
            start_wake_listener=False,
        ),
        static_dir=tmp_path / "no_ui",
    )
    cfg = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=8765,
        log_level="warning",
        log_config=None,
        access_log=False,
    )
    cfg.load()
    assert cfg.loaded is True


def test_personalities_api_and_voice_switch(tmp_path: Path) -> None:
    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_persona_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(
        settings=settings,
        gemini_provider=_MockGemini(),
        ollama_provider=_MockOllama(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
    )
    service.tts.enabled = False
    app = create_app(service=service, static_dir=tmp_path / "no_ui")

    with TestClient(app) as client:
        r_list = client.get("/api/personalities")
        assert r_list.status_code == 200
        ids = [p["id"] for p in r_list.json()["personalities"]]
        assert ids == ["sovereign", "architect", "overdrive", "sentinel"]

        r_set = client.post("/api/personality", json={"personality_id": "architect"})
        assert r_set.status_code == 200
        assert r_set.json()["personality"]["id"] == "architect"
        assert "J.A.R.V.I.S. PROTOCOL" in brain._build_system_prompt(include_telemetry=False)

        r_chat = client.post("/api/chat", json={"message": "switch to overdrive mode"})
        assert r_chat.status_code == 200
        assert brain.active_personality["id"] == "overdrive"
        assert "COMBAT OVERDRIVE" in r_chat.json()["assistant"]["content"]


def test_shannu_seeded_as_system_admin(tmp_path: Path) -> None:
    settings = UltronSettings(ultron_voice_enabled=False, ultron_wake_enabled=False, ultron_user_name="Shannu")
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_admin_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        start_wake_listener=False,
        seed_admin=True,
    )
    profile = service.memory_manager.get_profile()
    assert profile.operator_name == "Shannu"
    assert profile.role == "System Administrator"
    assert profile.preferences["admin"] == "Shannu"
    assert "System Administrator: Shannu" in service.memory_store.format_memory_context()
