"""Phase 8 tests: ActionPredictor learning/calibration, Full Control auto-execution, GUI primitives, and safety guardrails."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import mongomock
import pytest

from automation.windows_control import ActionResult, WindowsController
from config.settings import UltronSettings
from core.action_predictor import ActionPredictor, is_safe_for_auto_execution
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.security import RiskLevel, SecurityGate
from memory.mongo_store import MongoMemoryStore


class _MockVisionGemini:
    model_name = "gemini-2.5-flash"

    def __init__(self, proposal_json: dict | None = None) -> None:
        self.proposal_json = proposal_json or {
            "needs_help": True,
            "confidence": 0.94,
            "action_key": "complete_codetantra_fn",
            "screen_summary": "CodeTantra editor paused on sum(a, b) function.",
            "detected_situation": "Paused mid-solution",
            "suggestion_title": "Complete sum function",
            "explanation": "I can type the completed return statement and run it.",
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
        ultron_full_control_auto_complete=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name=f"ultron_phase8_{tmp_path.name}",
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


def test_action_predictor_learning_persistence_and_calibration(tmp_path: Path) -> None:
    mock_client = mongomock.MongoClient()
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_pred_test",
        fallback_path=tmp_path / "fallback.json",
        client=mock_client,
    )
    predictor = ActionPredictor(memory_store=store)

    # Teach sequence: open_chrome -> open_codetantra (repeated 3x)
    for _ in range(3):
        predictor.record_action(
            action_key="open_chrome",
            title="Open Google Chrome",
            actions=[{"tool": "open_app", "args": {"app_key": "chrome"}}],
            context_window="Desktop",
        )
        predictor.record_action(
            action_key="open_codetantra",
            title="Open CodeTantra",
            actions=[{"tool": "open_url", "args": {"url": "https://www.codetantra.com", "browser": "chrome"}}],
            context_window="Google Chrome",
        )

    # Set current step back to open_chrome and predict next
    predictor.record_action(
        action_key="open_chrome",
        title="Open Google Chrome",
        actions=[{"tool": "open_app", "args": {"app_key": "chrome"}}],
        context_window="Desktop",
    )
    preds = predictor.predict_next(active_window="Google Chrome", limit=3)
    assert preds[0].action_key == "open_codetantra"
    initial_conf = preds[0].confidence
    assert initial_conf > 0.65

    # Reload from same store -> predictions & metrics persist
    predictor2 = ActionPredictor(memory_store=store)
    preds_reloaded = predictor2.predict_next(active_window="Google Chrome", limit=3)
    assert preds_reloaded[0].action_key == "open_codetantra"

    # Approvals boost confidence; rejections reduce confidence & precision
    predictor2.record_feedback("open_codetantra", accepted=True)
    predictor2.record_feedback("open_codetantra", accepted=True)
    boosted = predictor2.predict_next(active_window="Google Chrome", limit=3)[0].confidence
    assert boosted >= initial_conf

    predictor2.record_feedback("open_codetantra", accepted=False)
    predictor2.record_feedback("open_codetantra", accepted=False)
    predictor2.record_feedback("open_codetantra", accepted=False)
    penalized = next(p for p in predictor2.predict_next(active_window="Google Chrome", limit=5) if p.action_key == "open_codetantra").confidence
    assert penalized < boosted
    assert predictor2.get_metrics()["precision_pct"] == 40.0

    # Context prior fallback on unseen window
    fresh = ActionPredictor(memory_store=None)
    codetantra_priors = fresh.predict_next(active_window="CodeTantra - Google Chrome", limit=2)
    assert len(codetantra_priors) == 2
    assert codetantra_priors[0].source == "context_prior"


def test_full_control_gui_primitives_and_destructive_guardrail(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: list[tuple] = []
    monkeypatch.setattr("automation.windows_control.pyautogui.size", lambda: (1920, 1080))
    monkeypatch.setattr(
        "automation.windows_control.pyautogui.click",
        lambda **kw: calls.append(("click", kw)),
    )
    monkeypatch.setattr(
        "automation.windows_control.pyautogui.press",
        lambda key, presses=1: calls.append(("press", key, presses)),
    )
    monkeypatch.setattr(
        "automation.windows_control.pyautogui.moveTo",
        lambda x, y, duration=0.1: calls.append(("moveTo", x, y)),
    )
    monkeypatch.setattr(
        "automation.windows_control.pyautogui.dragTo",
        lambda x, y, duration=0.35, button="left": calls.append(("dragTo", x, y, button)),
    )

    gate = SecurityGate(require_medium_approval=False, require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)

    r_click = controller.click_at_percent(50.0, 25.0, button="left", clicks=2)
    assert r_click.success is True
    assert r_click.data["x"] == 960
    assert r_click.data["y"] == 270

    r_key = controller.press_key("enter", presses=2)
    assert r_key.success is True

    r_drag = controller.mouse_drag(100, 100, 400, 300)
    assert r_drag.success is True
    assert ("dragTo", 400, 300, "left") in calls

    # Destructive guardrail check
    assert is_safe_for_auto_execution([{"tool": "type_text", "args": {"text": "hi"}}]) is True
    assert is_safe_for_auto_execution([{"tool": "delete_path", "args": {"path_str": "C:\\foo"}}]) is False
    assert is_safe_for_auto_execution([{"tool": "shutdown_pc", "args": {}}]) is False
    assert is_safe_for_auto_execution([{"tool": "run_powershell", "args": {"command": "Remove-Item C:\\foo.txt"}}]) is False
    assert is_safe_for_auto_execution([{"tool": "run_powershell", "args": {"command": "Get-Date"}}]) is True


def test_full_control_auto_execution_and_safety_via_api(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    gemini = _MockVisionGemini()
    service = _build_service(tmp_path, gemini=gemini)

    typed: list[tuple[str, bool]] = []
    deleted: list[str] = []
    monkeypatch.setattr(service.controller, "focus_window", lambda title: None)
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
    monkeypatch.setattr(
        service.controller,
        "delete_path",
        lambda path_str: deleted.append(path_str)
        or ActionResult(
            handled=True,
            success=True,
            action_name="delete_path",
            message="Deleted",
            risk_level=RiskLevel.HIGH,
        ),
    )
    monkeypatch.setattr("core.api_server.time.sleep", lambda _s: None)

    service.screen_watcher._capture_fn = lambda: (b"JPEG_1", b"\x11" * (64 * 36), "sig-1")
    service.screen_watcher._window_fn = lambda: "CodeTantra - Google Chrome"
    service.screen_watcher._idle_fn = lambda: 12.0

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        # 1. Supervised mode (default): high-confidence proposal stays pending
        r_sup = client.post("/api/vision/watcher", json={"check_now": True})
        assert r_sup.status_code == 200
        assert r_sup.json()["proposal"]["status"] == "pending"
        assert typed == []
        client.post(f"/api/vision/proposals/{r_sup.json()['proposal']['proposal_id']}/decision", json={"approved": False})

        # 2. Enable Full Control via chat ("take full control")
        r_fc = client.post("/api/chat", json={"message": "take full control"})
        assert r_fc.status_code == 200
        assert service.settings.ultron_full_control_auto_complete is True
        assert service.security_gate.get_policy()["full_autonomous"] is True

        # Safe high-confidence proposal auto-executes immediately!
        service.screen_watcher._capture_fn = lambda: (b"JPEG_2", b"\x22" * (64 * 36), "sig-2")
        r_auto = client.post("/api/vision/watcher", json={"check_now": True})
        assert r_auto.status_code == 200
        assert r_auto.json()["proposal"]["status"] == "executed"
        assert typed == [("return a + b", True)]
        assert service.action_predictor.get_metrics()["auto_executed"] == 1

        # 3. Destructive proposal NEVER auto-executes even in Full Control mode!
        gemini.proposal_json = {
            "needs_help": True,
            "confidence": 0.99,
            "action_key": "delete_workspace",
            "screen_summary": "File explorer open.",
            "detected_situation": "Cleanup",
            "suggestion_title": "Delete file",
            "explanation": "Delete old file.",
            "actions": [{"tool": "delete_path", "args": {"path_str": "C:\\important.txt"}}],
        }
        service.screen_watcher._capture_fn = lambda: (b"JPEG_3", b"\x33" * (64 * 36), "sig-3")
        r_guard = client.post("/api/vision/watcher", json={"check_now": True})
        assert r_guard.status_code == 200
        assert r_guard.json()["proposal"]["status"] == "pending"
        assert deleted == []

        # 4. Predictor API routes & chat
        r_next = client.get("/api/predictor/next?limit=3")
        assert r_next.status_code == 200
        preds = r_next.json()["predictions"]
        assert len(preds) >= 1

        r_pred_chat = client.post("/api/chat", json={"message": "predict my next action"})
        assert r_pred_chat.status_code == 200
        assert len(r_pred_chat.json()["predictions"]) >= 1

        # Execute a safe prediction (find one with safe_for_auto & mock open_app or type_text)
        safe_pred = next((p for p in preds if p["action_key"] == "complete_codetantra_fn"), None)
        assert safe_pred is not None
        r_exec = client.post("/api/predictor/execute", json={"prediction_id": safe_pred["prediction_id"]})
        assert r_exec.status_code == 200
        assert len(typed) == 2

        r_fb = client.post("/api/predictor/feedback", json={"action_key": "complete_codetantra_fn", "accepted": False})
        assert r_fb.status_code == 200
        assert r_fb.json()["metrics"]["rejected"] >= 1

        # 5. Disable Full Control via chat ("stop full control")
        r_stop = client.post("/api/chat", json={"message": "stop full control"})
        assert r_stop.status_code == 200
        assert service.settings.ultron_full_control_auto_complete is False
        assert service.security_gate.get_policy()["full_autonomous"] is False
