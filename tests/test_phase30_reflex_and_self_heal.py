"""Phase 30 tests: Two-Layer Reflex Engine, Streaming Sentence TTS, Adaptive VAD & ULTRON Self-Heal."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import threading

from fastapi.testclient import TestClient
import mongomock
import numpy as np

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.reflex_engine import ReflexEngine
from core.self_heal import SelfHealEngine
from core.voice_pipeline import AdaptiveVAD, VoicePipelineManager, split_into_speech_chunks
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore
from voice.tts import VoiceSynthesizer


class _OfflineGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return False

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


class _OfflineOllama:
    model_name = "llama3.2"

    def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
        return False, []

    def list_models(self, timeout: float = 0.6) -> list[str]:
        return []

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


class _SilentTts:
    enabled = False
    voice_name = "en-US-ChristopherNeural"
    is_speaking = False

    def set_style(self, rate: str, pitch: str) -> None:
        pass

    def stop(self) -> None:
        pass

    def prepare_audio(self, text: str, cache_only: bool = False):
        return None, text

    def synthesize_mp3_bytes(self, text: str) -> bytes | None:
        return b"ID3"

    def speak_prepared_async(self, mp3_path, text: str, **kwargs) -> None:
        if kwargs.get("on_playback_start"):
            kwargs["on_playback_start"]()
        if kwargs.get("on_finish"):
            kwargs["on_finish"]()

    def is_echo_of_tts(self, text: str) -> bool:
        return False

    def in_echo_cooldown(self, seconds: float = 0.9) -> bool:
        return False

    def has_interrupted_speech(self) -> bool:
        return False


def _make_service(tmp_path: Path) -> UltronService:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    settings = UltronSettings(
        base_dir=tmp_path,
        data_dir=data_dir,
        logs_dir=tmp_path / "logs",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_greet_on_boot=False,
        ultron_welcome_back_on_resume=False,
        ultron_mobile_lan_enabled=False,
        ultron_mobile_token="",
    )
    event_bus = EventBus()
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_phase30_test",
        fallback_path=data_dir / "memory_fallback.json",
        client=mongomock.MongoClient(),
    )
    store.ensure_admin_profile("Shannu")
    mem_mgr = MemoryManager(store=store, event_bus=event_bus)
    brain = UltronBrain(
        settings=settings,
        event_bus=event_bus,
        gemini_provider=_OfflineGemini(),
        ollama_provider=_OfflineOllama(),
        memory_manager=mem_mgr,
    )
    dataset = InstantDatasetEngine(cache_path=data_dir / "learned_cache.json")
    return UltronService(
        settings=settings,
        brain=brain,
        memory_store=store,
        event_bus=event_bus,
        tts=_SilentTts(),
        instant_dataset=dataset,
        start_wake_listener=False,
        start_warmup=False,
    )


def test_reflex_engine_layer1_vs_layer2_routing() -> None:
    rfx = ReflexEngine()

    hit_time = rfx.try_handle("what time is it", now=datetime(2026, 12, 19, 11, 5), execute_actions=False)
    assert hit_time is not None
    assert hit_time["layer"] == "layer_1_reflex"
    assert "11:05" in hit_time["reply"]

    hit_date = rfx.try_handle("hey ultron what date is it", now=datetime(2026, 12, 19, 11, 5), execute_actions=False)
    assert hit_date is not None and "December 19, 2026" in hit_date["reply"]

    assert rfx.try_handle("ping", execute_actions=False) is not None
    assert rfx.try_handle("check battery", execute_actions=False) is not None
    assert rfx.try_handle("volume up", execute_actions=False) is not None

    # Must NOT intercept complex, compound, or non-allowlisted prompts
    assert rfx.classify_layer("open chrome and start doing code tantra")["layer"] == "layer_2_intelligence"
    assert rfx.classify_layer("explain neural networks")["layer"] == "layer_2_intelligence"
    assert rfx.classify_layer("hello ultron check core")["layer"] == "layer_2_intelligence"
    assert rfx.classify_layer("open nonexistent_web_tool")["layer"] == "layer_2_intelligence"

    metrics = rfx.get_metrics()
    assert metrics["reflex_hits"] == 5
    assert metrics["api_calls_saved"] == 5


def test_adaptive_vad_chunking_and_streaming_tts(tmp_path: Path) -> None:
    chunks = split_into_speech_chunks("First sentence is fast. Second sentence prefetches! Third sentence finishes.")
    assert len(chunks) == 3
    assert chunks[0] == "First sentence is fast."

    vad = AdaptiveVAD(initial_noise_floor=0.008, sensitivity=0.7)
    silence = np.zeros(512, dtype=np.float32)
    res_sil = vad.analyze_frame(silence, sample_rate=16000)
    assert res_sil["is_speech"] is False
    assert res_sil["silence_ms"] > 0

    t = np.linspace(0.0, 512.0 / 16000.0, 512, endpoint=False, dtype=np.float32)
    speech_like = 0.25 * np.sin(2.0 * np.pi * 440.0 * t)
    res_sp = vad.analyze_frame(speech_like, sample_rate=16000)
    assert res_sp["is_speech"] is True
    assert res_sp["silence_ms"] == 0.0

    vp = VoicePipelineManager(storage_path=tmp_path / "vp.json")
    cfg = vp.update_config(sensitivity=0.8, frame_size=320, streaming_tts_enabled=True)
    assert cfg["sensitivity"] == 0.8 and cfg["frame_size"] == 320
    assert vp.get_state()["engines"]["adaptive_vad"] is True

    # Streaming TTS invokes first-sentence & finish callbacks cleanly across chunks
    synth = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    prepared: list[str] = []
    first_evt = threading.Event()
    done_evt = threading.Event()

    def _fake_prepare(txt: str, cache_only: bool = False):
        prepared.append(txt)
        return None, txt

    synth.prepare_audio = _fake_prepare  # type: ignore[method-assign]
    synth._speak_sapi_fallback = lambda _txt, on_playback_start=None: None  # type: ignore[method-assign]
    synth.speak_streaming_async(
        "Hello Shannu. Streaming speech starts fast!",
        on_first_sentence_start=first_evt.set,
        on_finish=done_evt.set,
    )
    assert done_evt.wait(timeout=5.0)
    assert first_evt.is_set()
    assert len(prepared) == 2


def test_self_heal_and_phase30_api_endpoints(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc)
    client = TestClient(app)

    # Layer 1 instant reflex through /api/chat
    r_time = client.post("/api/chat", json={"message": "what time is it"})
    assert r_time.status_code == 200
    assert r_time.json()["assistant"]["provider"] == "reflex_engine"
    assert r_time.json()["assistant"]["badge"] == "REFLEX · LAYER 1"

    # Self-Heal status & recovery
    r_st = client.get("/api/self-heal/status")
    assert r_st.status_code == 200
    assert "ULTRON STATUS" in r_st.json()["status_banner"]
    assert "System Health:" in r_st.json()["status_banner"]
    assert r_st.json()["measured_commands"] >= 1

    r_rec = client.post("/api/self-heal/recover")
    assert r_rec.status_code == 200
    assert len(r_rec.json()["actions_taken"]) >= 1

    # Reflex test & Voice pipeline endpoints
    r_rfx = client.post("/api/reflex/test", json={"text": "check battery"})
    assert r_rfx.status_code == 200
    assert r_rfx.json()["classification"]["layer"] == "layer_1_reflex"

    assert client.get("/api/voice-pipeline/mics").status_code == 200
    assert client.post("/api/voice-pipeline/config", json={"sensitivity": 0.75, "frame_size": 512}).status_code == 200

    # Chat shortcuts
    assert client.post("/api/chat", json={"message": "ultron status"}).json()["assistant"]["provider"] == "self_heal"
    assert client.post("/api/chat", json={"message": "run self heal"}).json()["assistant"]["badge"] == "SELF-HEAL · RECOVERED"

    svc.shutdown()


def test_phase30_ui_static_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    page = (root / "ui" / "src" / "pages" / "SelfHealPage.tsx").read_text(encoding="utf-8")
    for token in ("ULTRON STATUS", "Reflex", "Self-Heal", "Streaming", "glass-card"):
        assert token in page
    assert "bg-slate-" not in page
    assert "text-slate-" not in page

    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    assert "id: 'selfheal'" in sidebar

    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "SelfHealPage.tsx" in app_jsx
