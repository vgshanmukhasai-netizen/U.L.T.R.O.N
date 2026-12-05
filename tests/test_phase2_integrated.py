"""Integrated verification suite for MongoDB memory, Windows control, Voice, and PySide6 HUD."""

from pathlib import Path
import time

import mongomock
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import pytest

from automation.command_router import CommandRouter
from automation.windows_control import WindowsController
from config.settings import UltronSettings
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.security import SecurityGate
from interface.hud import UltronHUDWindow
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore
from voice.listener import extract_wake_command
from voice.tts import clean_text_for_speech


class _MockGemini:
    def __init__(self, reply: str = "Systems optimal.") -> None:
        self.model_name = "gemini-2.5-flash"
        self.reply = reply
        self.last_system_prompt = ""
        self.last_messages: list[ChatMessage] = []

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        self.last_messages = list(messages)
        self.last_system_prompt = system_prompt
        return self.reply


class _MockOllama:
    model_name = "llama3.2"

    def list_models(self, timeout: float = 2.0) -> list[str]:
        return []

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


def test_mongo_memory_profile_facts_preferences_and_hydration(tmp_path: Path) -> None:
    mock_client = mongomock.MongoClient()
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_test",
        fallback_path=tmp_path / "fallback.json",
        client=mock_client,
    )

    assert store.get_status().backend == "mongodb"
    assert store.get_status().connected is True

    store.set_operator_name("Shanmukh")
    store.add_fact("Uses Lenovo laptop with 16 GB RAM")
    store.add_fact("uses lenovo laptop with 16 gb ram")  # duplicate case-insensitive
    store.set_preference("theme", "black and crimson")

    profile = store.get_profile()
    assert profile.operator_name == "Shanmukh"
    assert len(profile.facts) == 1
    assert profile.preferences["theme"] == "black and crimson"

    manager = MemoryManager(store=store)
    settings = UltronSettings(gemini_api_key="test-key")
    gemini = _MockGemini(reply="Hello Shanmukh.")
    brain = UltronBrain(
        settings=settings,
        gemini_provider=gemini,
        ollama_provider=_MockOllama(),
        memory_manager=manager,
    )
    resp = brain.think("Who am I?")
    assert resp.text == "Hello Shanmukh."
    assert "Shanmukh" in gemini.last_system_prompt
    assert "Lenovo laptop" in gemini.last_system_prompt

    # Re-open against same mongomock database to confirm persistence & hydration
    store2 = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_test",
        fallback_path=tmp_path / "fallback.json",
        client=mock_client,
    )
    manager2 = MemoryManager(store=store2)
    brain2 = UltronBrain(
        settings=settings,
        gemini_provider=gemini,
        ollama_provider=_MockOllama(),
        memory_manager=manager2,
    )
    assert len(brain2.history) == 2
    assert brain2.history[0].content == "Who am I?"


def test_memory_manager_extraction_and_forget(tmp_path: Path) -> None:
    store = MongoMemoryStore(
        uri="mongodb://127.0.0.1:1",  # unreachable -> local JSON fallback
        db_name="ultron_test",
        fallback_path=tmp_path / "fallback.json",
    )
    assert store.get_status().backend == "local_json"
    assert store.get_status().connected is False

    bus = EventBus()
    manager = MemoryManager(store=store, event_bus=bus)

    u1 = manager.extract_and_store("My name is Shanmukh")
    u2 = manager.extract_and_store("Remember that I prefer dark themes")
    assert any("Shanmukh" in item for item in u1)
    assert any("dark themes" in item for item in u2)
    assert manager.get_profile().operator_name == "Shanmukh"
    assert len(manager.get_profile().facts) == 1

    u3 = manager.extract_and_store("Forget dark themes")
    assert any("Removed" in item for item in u3)
    assert manager.get_profile().facts == []


def test_windows_control_and_command_router(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    launched: list[list[str]] = []
    monkeypatch.setattr("automation.windows_control.shutil.which", lambda cmd: f"C:\\Fake\\{cmd}.exe")
    monkeypatch.setattr("automation.windows_control.subprocess.Popen", lambda args, **kw: launched.append(list(args)))
    monkeypatch.setattr(WindowsController, "_tap_vk", staticmethod(lambda vk, times=1: launched.append([f"vk:{vk}:{times}"])))

    gate = SecurityGate(approval_handler=lambda _req: False, require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)
    router = CommandRouter(controller=controller)

    res_vscode = router.try_execute("open vs code")
    assert res_vscode is not None and res_vscode.success is True
    assert launched[0][0].endswith("code.exe")

    res_wake_chrome = router.try_execute("Hey Ultron open chrome")
    assert res_wake_chrome is not None and res_wake_chrome.success is True
    assert launched[1][0].endswith("chrome.exe")

    res_folder = router.try_execute("open downloads")
    assert res_folder is not None and res_folder.success is True
    assert launched[2][0] == "explorer.exe"

    res_vol = router.try_execute("volume up")
    assert res_vol is not None and res_vol.success is True

    res_sys = router.try_execute("system status")
    assert res_sys is not None and res_sys.success is True
    assert "CPU:" in res_sys.message

    # High-risk command must be denied when SecurityGate rejects and NEVER invoke shutdown
    before_count = len(launched)
    res_shutdown = router.try_execute("shutdown computer")
    assert res_shutdown is not None
    assert res_shutdown.approved is False
    assert res_shutdown.success is False
    assert len(launched) == before_count

    # Conversational query passes through to LLM
    assert router.try_execute("Explain quantum computing in simple terms") is None


def test_voice_helpers() -> None:
    spoken = clean_text_for_speech("**ULTRON** `status`: [System](https://example.com)\n```python\nx=1\n```")
    assert "**" not in spoken
    assert "`" not in spoken
    assert "Code block omitted." in spoken
    assert "System" in spoken

    triggered, cmd = extract_wake_command("Hey Ultron open notepad", wake_word="hey ultron")
    assert triggered is True
    assert cmd == "open notepad"

    triggered_only, empty_cmd = extract_wake_command("hey ultron", wake_word="hey ultron")
    assert triggered_only is True
    assert empty_cmd == ""

    not_triggered, _ = extract_wake_command("what is the weather today", wake_word="hey ultron")
    assert not_triggered is False


def test_hud_offscreen_smoke(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    bus = EventBus()
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_hud_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    memory_manager = MemoryManager(store=store, event_bus=bus)
    gate = SecurityGate(event_bus=bus, approval_handler=lambda _req: False)
    settings = UltronSettings(gemini_api_key="test-key", ultron_voice_enabled=False)
    brain = UltronBrain(
        settings=settings,
        event_bus=bus,
        gemini_provider=_MockGemini(reply="HUD response verified."),
        ollama_provider=_MockOllama(),
        memory_manager=memory_manager,
    )
    controller = WindowsController(security_gate=gate, data_dir=tmp_path, memory_manager=memory_manager, event_bus=bus)
    router = CommandRouter(controller=controller, memory_manager=memory_manager)

    window = UltronHUDWindow(
        settings=settings,
        brain=brain,
        memory_manager=memory_manager,
        command_router=router,
        event_bus=bus,
        tts=None,
        stt=None,
    )

    assert window.windowTitle() == "ULTRON OS v7.0"
    assert window.core_widget is not None
    assert window.radar_widget is not None
    assert window.power_gauge is not None
    assert window.network_widget is not None

    window.refresh_telemetry()
    window.bridge.summon_requested.emit()
    window.submit_text("Report diagnostics")

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        app.processEvents()
        if (
            "HUD response verified." in window.chat_feed.toPlainText()
            and window._bars["OS CONTROL"][1].text() == "100%"
        ):
            break
        time.sleep(0.02)

    assert "HUD response verified." in window.chat_feed.toPlainText()
    assert window._bars["OS CONTROL"][1].text() == "100%"
    assert window.isVisible()

    window.set_always_on_top(True)
    assert bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    window.set_always_on_top(False)
    assert not bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)

    window.request_quit()
