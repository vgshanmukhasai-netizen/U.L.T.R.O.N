"""Phase 7 tests: Continuous ScreenWatcher, privacy guards, permission proposals, and UI API routes."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import mongomock
import pytest

from automation.windows_control import ActionResult
from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import BrainResponse, ChatMessage, UltronBrain
from core.security import RiskLevel
from memory.mongo_store import MongoMemoryStore
from vision.screen_watcher import ScreenProposal, ScreenWatcher, _is_self_window, _is_sensitive_window


class _MockVisionGemini:
    model_name = "gemini-2.5-flash"

    def __init__(self, proposal_json: dict | None = None) -> None:
        self.vision_calls = 0
        self.proposal_json = proposal_json or {
            "needs_help": True,
            "screen_summary": "VS Code has an unfinished Python function with a syntax error.",
            "detected_situation": "Paused mid-edit in VS Code",
            "suggestion_title": "Write the completed solution",
            "explanation": "I can type the fixed implementation into your editor.",
            "actions": [
                {"tool": "type_text", "args": {"text": "return a + b", "press_enter": True}},
            ],
        }

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return "Ready."

    def generate_with_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        system_prompt: str = "",
    ) -> str:
        self.vision_calls += 1
        return json.dumps(self.proposal_json)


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


def _build_service(tmp_path: Path, gemini: _MockVisionGemini | None = None) -> UltronService:
    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_screen_watch_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name=f"ultron_phase7_{tmp_path.name}",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(
        settings=settings,
        gemini_provider=gemini or _MockVisionGemini(),
        ollama_provider=_OfflineOllama(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
        start_warmup=False,
        start_screen_watcher=False,
    )
    service.tts.enabled = False
    return service


def test_screen_watcher_privacy_and_pause_gating() -> None:
    assert _is_sensitive_window("Bitwarden Password Manager - Chrome") is True
    assert _is_sensitive_window("HDFC NetBanking - InPrivate") is True
    assert _is_sensitive_window("New Tab - Incognito") is True
    assert _is_sensitive_window("CodeTantra - Google Chrome") is False

    assert _is_self_window("ULTRON OS — Shannu Command Center") is True
    assert _is_self_window("Visual Studio Code") is False

    proposals: list[ScreenProposal] = []
    analyzed: list[str] = []
    clock = [100.0]
    idle = [2.0]
    win = ["Bitwarden Password Vault"]
    frame_sig = ["sig-1"]

    watcher = ScreenWatcher(
        analyze_frame=lambda prompt, img, mime: analyzed.append(prompt)
        or BrainResponse(
            text=json.dumps(
                {
                    "needs_help": True,
                    "screen_summary": "CodeTantra exercise open.",
                    "detected_situation": "Paused on coding question",
                    "suggestion_title": "Insert solution code",
                    "explanation": "I can type the Python solution into CodeTantra.",
                    "actions": [{"tool": "type_text", "args": {"text": "print(42)", "press_enter": False}}],
                }
            ),
            provider="gemini",
            model="gemini-2.5-flash",
            latency_ms=10,
        ),
        on_proposal=proposals.append,
        pause_threshold_seconds=8.0,
        cooldown_seconds=20.0,
        capture_fn=lambda: (b"JPEG_BYTES", b"\x10" * (64 * 36), frame_sig[0]),
        window_fn=lambda: win[0],
        idle_fn=lambda: idle[0],
        time_fn=lambda: clock[0],
    )

    # 1. Sensitive window skips capture completely
    assert watcher.step_once() is None
    assert watcher.get_latest_frame() is None
    assert watcher.get_status()["paused_reason"] == "sensitive_window"

    # 2. Normal window below pause_threshold does NOT analyze or propose
    win[0] = "CodeTantra - Google Chrome"
    idle[0] = 3.0
    assert watcher.step_once() is None
    assert watcher.get_latest_frame() == b"JPEG_BYTES"
    assert analyzed == []

    # 3. User pauses >= threshold -> proposes action WITHOUT executing automatically
    clock[0] = 110.0
    idle[0] = 9.5
    prop = watcher.step_once()
    assert prop is not None
    assert prop.status == "pending"
    assert prop.active_window == "CodeTantra - Google Chrome"
    assert len(proposals) == 1
    assert len(analyzed) == 1

    # 4. Same unchanged frame signature does NOT re-trigger even after dismissal
    assert watcher.resolve_proposal(prop.proposal_id, approved=False) is not None
    clock[0] = 150.0
    idle[0] = 15.0
    assert watcher.step_once() is None
    assert len(analyzed) == 1


def test_screen_proposal_permission_via_api_and_chat(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    gemini = _MockVisionGemini()
    service = _build_service(tmp_path, gemini=gemini)

    typed: list[tuple[str, bool]] = []
    focused: list[str] = []
    monkeypatch.setattr(
        service.controller,
        "focus_window",
        lambda title: focused.append(title),
    )
    monkeypatch.setattr(
        service.controller,
        "type_text",
        lambda text, press_enter=False: typed.append((text, press_enter))
        or ActionResult(
            handled=True,
            success=True,
            action_name="type_text",
            message=f"Typed {text}",
            risk_level=RiskLevel.LOW,
        ),
    )
    monkeypatch.setattr("core.api_server.time.sleep", lambda _s: None)

    # Configure deterministic capture on service.screen_watcher
    service.screen_watcher._capture_fn = lambda: (b"FAKE_JPEG_DATA", b"\x22" * (64 * 36), "sig-a")
    service.screen_watcher._window_fn = lambda: "Visual Studio Code"
    service.screen_watcher._idle_fn = lambda: 10.0

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        # 1. Trigger check_now via /api/vision/watcher -> creates proposal, does NOT type yet
        r_watch = client.post("/api/vision/watcher", json={"check_now": True})
        assert r_watch.status_code == 200
        prop = r_watch.json()["proposal"]
        assert prop is not None
        assert prop["status"] == "pending"
        assert typed == []

        # Live frame endpoint serves image/jpeg
        r_frame = client.get("/api/vision/live-frame")
        assert r_frame.status_code == 200
        assert r_frame.headers["content-type"].startswith("image/jpeg")
        assert r_frame.content == b"FAKE_JPEG_DATA"

        # 2. Approve via REST endpoint -> executes action after permission
        r_dec = client.post(f"/api/vision/proposals/{prop['proposal_id']}/decision", json={"approved": True})
        assert r_dec.status_code == 200
        assert r_dec.json()["status"] == "executed"
        assert focused == ["Visual Studio Code"]
        assert typed == [("return a + b", True)]

        # 3. Second proposal dismissed via chat ("no, skip")
        service.screen_watcher._capture_fn = lambda: (b"FAKE_JPEG_2", b"\x33" * (64 * 36), "sig-b")
        prop2 = service.screen_watcher.step_once(force_analyze=True)
        assert prop2 is not None
        r_no = client.post("/api/chat", json={"message": "no, skip"})
        assert r_no.status_code == 200
        assert r_no.json()["status"] == "dismissed"
        assert len(typed) == 1  # unchanged!

        # 4. Third proposal approved via chat ("yes, go ahead")
        service.screen_watcher._capture_fn = lambda: (b"FAKE_JPEG_3", b"\x44" * (64 * 36), "sig-c")
        prop3 = service.screen_watcher.step_once(force_analyze=True)
        assert prop3 is not None
        r_yes = client.post("/api/chat", json={"message": "yes, go ahead"})
        assert r_yes.status_code == 200
        assert r_yes.json()["status"] == "executed"
        assert len(typed) == 2

        # 5. Toggle screen watch via chat & API
        r_on = client.post("/api/chat", json={"message": "watch my screen"})
        assert r_on.status_code == 200
        assert service.screen_watcher.is_running is True

        r_off = client.post("/api/chat", json={"message": "stop watching my screen"})
        assert r_off.status_code == 200
        assert service.screen_watcher.is_running is False
