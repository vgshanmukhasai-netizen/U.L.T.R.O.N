"""Phase 24 tests: Music/Mood-Reactive Neural Core & Screen-to-Note / Error Clipper Vault."""

from __future__ import annotations

import json
from pathlib import Path

import mongomock
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.audio_visualizer import compute_spectrum
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.screen_clipper import ScreenClipperEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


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


class _StubVisionProvider:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def generate_with_image(self, prompt: str, image_bytes: bytes, mime_type: str = "image/jpeg", system_prompt: str = "") -> str:
        assert image_bytes.startswith(b"\xff\xd8")
        return "```json\n" + json.dumps(self._payload) + "\n```"


class _StubBrain:
    def __init__(self, payload: dict) -> None:
        self._gemini = _StubVisionProvider(payload)
        self._ollama = None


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
        db_name="ultron_phase24_test",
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


def test_compute_spectrum_bass_vs_treble_and_beat() -> None:
    sr = 44100
    t = np.linspace(0.0, 2048.0 / sr, 2048, endpoint=False, dtype=np.float32)

    bass_wave = 0.7 * np.sin(2.0 * np.pi * 100.0 * t)
    bass_spec = compute_spectrum(bass_wave, sample_rate=sr, num_bands=12)
    assert bass_spec["bass"] > 0.5
    assert bass_spec["bass"] > bass_spec["treble"] * 4.0
    assert bass_spec["beat"] is True
    assert len(bass_spec["bands"]) == 12
    assert all(0.0 <= b <= 1.0 for b in bass_spec["bands"])
    assert 0.0 <= bass_spec["level"] <= 1.0

    treble_wave = 0.7 * np.sin(2.0 * np.pi * 5000.0 * t)
    treble_spec = compute_spectrum(treble_wave, sample_rate=sr, num_bands=12)
    assert treble_spec["treble"] > 0.5
    assert treble_spec["treble"] > treble_spec["bass"] * 4.0
    assert treble_spec["beat"] is False

    silence_spec = compute_spectrum(np.zeros(2048, dtype=np.float32), sample_rate=sr)
    assert silence_spec["level"] == 0.0
    assert silence_spec["beat"] is False
    assert all(b == 0.0 for b in silence_spec["bands"])


def test_screen_clipper_vision_and_offline_crud(tmp_path: Path) -> None:
    fake_img = Image.new("RGB", (800, 450), color=(24, 18, 14))
    engine = ScreenClipperEngine(
        storage_path=tmp_path / "vault.json",
        clips_dir=tmp_path / "clips",
        capture_fn=lambda: fake_img,
    )

    stub_brain = _StubBrain(
        {
            "title": "TypeError in API Route",
            "category": "error",
            "extracted_text": "TypeError: 'NoneType' object is not subscriptable",
            "summary": "A None response was indexed before checking.",
            "explanation": "Guard against None before accessing dict keys.",
            "flashcards": [
                {"q": "Why does TypeError NoneType not subscriptable occur?", "a": "Indexing or slicing a None value."}
            ],
        }
    )

    note = engine.capture_and_clip(mode="error", prompt="fix it", brain=stub_brain, active_window="VS Code")
    assert note["provider"] == "gemini"
    assert note["category"] == "error"
    assert Path(note["thumbnail_path"]).exists()
    assert note["preview_data_url"].startswith("data:image/jpeg;base64,")
    assert len(note["flashcards"]) == 1

    # Offline text clip fallback
    text_note = engine.clip_text(
        title="",
        raw_text="Traceback (most recent call last):\n  File 'app.py', line 9\nKeyError: 'token'",
        category="auto",
        brain=None,
    )
    assert text_note["provider"] == "offline"
    assert text_note["category"] == "error"
    assert len(text_note["flashcards"]) >= 1

    # Pin, search, filter, delete
    pinned = engine.toggle_pin(text_note["id"])
    assert pinned is not None and pinned["pinned"] is True
    listed = engine.list_notes(category="error")
    assert listed[0]["id"] == text_note["id"]
    found = engine.list_notes(search="subscriptable")
    assert len(found) == 1 and found[0]["id"] == note["id"]

    thumb_file = Path(note["thumbnail_path"])
    assert engine.delete_note(note["id"]) is True
    assert not thumb_file.exists()
    assert engine.delete_note("does_not_exist") is False


def test_phase24_api_endpoints_promote_kb_and_chat_shortcut(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    fake_img = Image.new("RGB", (640, 360), color=(30, 22, 16))
    svc.screen_clipper = ScreenClipperEngine(
        storage_path=tmp_path / "screen_notes_vault.json",
        clips_dir=tmp_path / "clips",
        capture_fn=lambda: fake_img,
    )
    app = create_app(service=svc)
    client = TestClient(app)

    # Visualizer status endpoint
    r_vis = client.get("/api/visualizer/status")
    assert r_vis.status_code == 200
    assert r_vis.json()["active"] is False

    # Text clip -> pin -> promote to Personal KB -> verify in KB -> delete
    r_text = client.post(
        "/api/notes/clip-text",
        json={
            "title": "Dijkstra Shortest Path",
            "category": "lecture",
            "text": "Dijkstra algorithm finds shortest paths with non-negative weights in O((V+E) log V).",
        },
    )
    assert r_text.status_code == 200
    note_id = r_text.json()["note"]["id"]

    r_list = client.get("/api/notes?category=lecture")
    assert r_list.status_code == 200
    assert any(n["id"] == note_id for n in r_list.json()["notes"])

    r_pin = client.post(f"/api/notes/{note_id}/pin")
    assert r_pin.status_code == 200
    assert r_pin.json()["note"]["pinned"] is True

    r_promote = client.post(f"/api/notes/{note_id}/promote-kb")
    assert r_promote.status_code == 200
    assert r_promote.json()["promoted_count"] >= 1
    kb_hits = svc.personal_kb.search("Dijkstra", top_k=3)
    assert any("dijkstra" in (h["question"] + h["answer"]).lower() for h in kb_hits)

    # Screen clip endpoint
    r_clip = client.post("/api/notes/clip-screen", json={"mode": "auto"})
    assert r_clip.status_code == 200
    clip_id = r_clip.json()["note"]["id"]
    assert r_clip.json()["note"]["source"] == "screen"

    # Chat shortcut: "clip screen"
    r_chat = client.post("/api/chat", json={"message": "clip screen"})
    assert r_chat.status_code == 200
    assert r_chat.json()["assistant"]["provider"] == "screen_clipper"

    # Delete
    r_del = client.delete(f"/api/notes/{clip_id}")
    assert r_del.status_code == 200
    svc.shutdown()


def test_phase24_ui_static_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    ai_core = (root / "ui" / "src" / "components" / "AICore.jsx").read_text(encoding="utf-8")
    assert "MOOD_PALETTES" in ai_core
    assert "audioSpectrumRef" in ai_core

    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    assert "id: 'notes'" in sidebar
    assert "Notes & Clipper" in sidebar

    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "audio_spectrum" in app_jsx
    assert "audioSpectrumRef" in app_jsx
    assert "mood_state" in app_jsx
    assert "'u'" in app_jsx or '"u"' in app_jsx
    assert "NotesVaultPage" in app_jsx

    overview = (root / "ui" / "src" / "pages" / "OverviewPage.jsx").read_text(encoding="utf-8")
    assert "Ctrl+Shift+U" in overview
    assert "audioSpectrumRef" in overview

    notes_page = (root / "ui" / "src" / "pages" / "NotesVaultPage.jsx").read_text(encoding="utf-8")
    assert "glass-card" in notes_page
    assert "Ctrl+Shift+U" in notes_page
    assert "promote-kb" in notes_page
    assert "bg-slate-" not in notes_page
    assert "text-slate-" not in notes_page
