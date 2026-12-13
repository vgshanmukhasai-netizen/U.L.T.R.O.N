"""Phase 6 tests: ChatGPT/Gemini-style intent understanding, multi-step ReAct loop, self-correction, and offline planning."""

from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import mongomock
import pytest

from automation.command_router import CommandRouter
from automation.windows_control import ActionResult, WindowsController
from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.security import RiskLevel, SecurityGate
from memory.mongo_store import MongoMemoryStore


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


def _build_test_service(
    tmp_path: Path,
    gemini_provider,
    ollama_provider=None,
    gemini_key: str = "test-key",
) -> UltronService:
    settings = UltronSettings(
        gemini_api_key=gemini_key,
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name=f"ultron_phase6_{tmp_path.name}",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(
        settings=settings,
        gemini_provider=gemini_provider,
        ollama_provider=ollama_provider or _OfflineOllama(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
        start_warmup=False,
    )
    service.tts.enabled = False
    return service


def test_command_router_skips_compound_and_conversational_goals(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    gate = SecurityGate(require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)
    router = CommandRouter(controller=controller)

    called: list[tuple[str, str]] = []
    monkeypatch.setattr(
        controller,
        "open_app",
        lambda app: called.append(("open_app", app))
        or ActionResult(handled=True, success=True, action_name="open_app", message=app, risk_level=RiskLevel.LOW),
    )
    monkeypatch.setattr(
        controller,
        "close_app",
        lambda app: called.append(("close_app", app))
        or ActionResult(handled=True, success=True, action_name="close_app", message=app, risk_level=RiskLevel.LOW),
    )
    monkeypatch.setattr(
        controller,
        "take_screenshot",
        lambda: called.append(("take_screenshot", ""))
        or ActionResult(handled=True, success=True, action_name="take_screenshot", message="shot", risk_level=RiskLevel.LOW),
    )
    monkeypatch.setattr(
        controller,
        "play_yt_music",
        lambda q: called.append(("play_yt_music", q))
        or ActionResult(handled=True, success=True, action_name="play_yt_music", message=q, risk_level=RiskLevel.LOW),
    )

    # Compound / conversational goals must pass through to the AI Brain
    assert router.try_execute("open chrome and start doing code tantra") is None
    assert router.try_execute("open notepad and write a leave letter") is None
    assert router.try_execute("how do I take a screenshot in python") is None
    assert router.try_execute("close chrome and mute volume") is None
    assert called == []

    # Atomic commands still execute deterministically
    assert router.try_execute("open chrome").action_name == "open_app"
    assert router.try_execute("open vs code").action_name == "open_app"
    assert router.try_execute("take a screenshot").action_name == "take_screenshot"
    assert router.try_execute("open yt music and play Kesariya").action_name == "play_yt_music"
    assert router.try_execute("close notepad").action_name == "close_app"
    assert [c[0] for c in called] == [
        "open_app",
        "open_app",
        "take_screenshot",
        "play_yt_music",
        "close_app",
    ]


def test_multistep_react_chrome_codetantra_and_clean_history(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(
        WindowsController,
        "_resolve_browser_executable",
        staticmethod(lambda b: ("Google Chrome", r"C:\Fake\chrome.exe") if "chrome" in b.lower() else None),
    )
    monkeypatch.setattr(
        "automation.windows_control.subprocess.Popen",
        lambda cmd, **kwargs: popen_calls.append(list(cmd)),
    )
    monkeypatch.setattr("automation.windows_control.time.sleep", lambda _s: None)

    class _ReActGemini:
        model_name = "gemini-2.5-flash"

        def __init__(self) -> None:
            self.calls = 0
            self.vision_prompts: list[str] = []

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            self.calls += 1
            if self.calls == 1:
                return (
                    "Opening CodeTantra in Chrome and checking your screen, Shannu.\n"
                    '[ULTRON_ACTION]{"tool": "open_url", "args": {"url": "https://www.codetantra.com", "browser": "chrome"}}[/ULTRON_ACTION]\n'
                    '[ULTRON_ACTION]{"tool": "wait", "args": {"seconds": 2.0}}[/ULTRON_ACTION]\n'
                    '[ULTRON_ACTION]{"tool": "analyze_screen", "args": {"question": "What CodeTantra problem is visible?"}}[/ULTRON_ACTION]'
                )
            last = messages[-1].content
            assert "Live Windows execution results:" in last
            assert "CodeTantra login page visible" in last
            return "Chrome is open on CodeTantra! Sign in and tell me which coding problem you want to tackle."

        def generate_with_image(
            self,
            prompt: str,
            image_bytes: bytes,
            mime_type: str = "image/png",
            system_prompt: str = "",
        ) -> str:
            self.vision_prompts.append(prompt)
            return "CodeTantra login page visible in Google Chrome."

    gemini = _ReActGemini()
    service = _build_test_service(tmp_path, gemini_provider=gemini)
    monkeypatch.setattr(
        service.controller,
        "capture_screen_bytes",
        lambda: (b"FAKE_PNG", tmp_path / "shot.png"),
    )

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        res = client.post("/api/chat", json={"message": "open chrome and start doing code tantra"})
        assert res.status_code == 200
        assistant = res.json()["assistant"]
        assert "OS ACTION" in assistant["badge"]
        assert "ULTRON_ACTION" not in assistant["content"]
        assert "CodeTantra" in assistant["content"]

    assert popen_calls == [[r"C:\Fake\chrome.exe", "https://www.codetantra.com"]]
    assert gemini.calls == 2
    assert len(gemini.vision_prompts) == 1

    # Brain history must only hold the clean user prompt and clean final reply
    assert len(service.brain.history) == 2
    assert service.brain.history[0].content == "open chrome and start doing code tantra"
    assert "Live Windows execution results" not in service.brain.history[1].content
    assert "ULTRON_ACTION" not in service.brain.history[1].content


def test_react_self_correction_on_tool_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(
        WindowsController,
        "_resolve_browser_executable",
        staticmethod(lambda b: ("Google Chrome", r"C:\Fake\chrome.exe") if "chrome" in b.lower() else None),
    )
    monkeypatch.setattr("automation.windows_control.shutil.which", lambda _n: None)
    monkeypatch.setattr(WindowsController, "_find_start_menu_shortcut", lambda _self, _q: None)
    monkeypatch.setattr(WindowsController, "_find_uwp_app_id", lambda _self, _q: None)
    monkeypatch.setattr(
        "automation.windows_control.subprocess.Popen",
        lambda cmd, **kwargs: popen_calls.append(list(cmd)),
    )

    class _SelfCorrectingGemini:
        model_name = "gemini-2.5-flash"

        def __init__(self) -> None:
            self.step = 0

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            self.step += 1
            if self.step == 1:
                return '[ULTRON_ACTION]{"tool": "open_app", "args": {"app_key": "codetantra"}}[/ULTRON_ACTION]'
            if self.step == 2:
                assert "[FAILED] open_app" in messages[-1].content
                return (
                    "CodeTantra isn't a local desktop app, opening it in Chrome instead.\n"
                    '[ULTRON_ACTION]{"tool": "open_url", "args": {"url": "https://www.codetantra.com", "browser": "chrome"}}[/ULTRON_ACTION]'
                )
            return "Opened CodeTantra in Google Chrome."

    gemini = _SelfCorrectingGemini()
    service = _build_test_service(tmp_path, gemini_provider=gemini)

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        res = client.post("/api/chat", json={"message": "launch codetantra for me"})
        assert res.status_code == 200
        body = res.json()["assistant"]
        assert "OS ACTION" in body["badge"]
        assert "Chrome" in body["content"]

    assert gemini.step == 2
    assert popen_calls == [[r"C:\Fake\chrome.exe", "https://www.codetantra.com"]]


def test_router_failure_falls_through_to_brain(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    popen_calls: list[list[str]] = []
    monkeypatch.setattr("automation.windows_control.shutil.which", lambda _n: None)
    monkeypatch.setattr(WindowsController, "_find_start_menu_shortcut", lambda _self, _q: None)
    monkeypatch.setattr(WindowsController, "_find_uwp_app_id", lambda _self, _q: None)
    monkeypatch.setattr(
        "automation.windows_control.webbrowser.open",
        lambda url: popen_calls.append([url]) or True,
    )

    class _FallbackGemini:
        model_name = "gemini-2.5-flash"

        def __init__(self) -> None:
            self.seen_prompts: list[str] = []

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            self.seen_prompts.append(messages[-1].content)
            return (
                "No local app by that name — opening the web platform instead.\n"
                '[ULTRON_ACTION]{"tool": "open_url", "args": {"url": "https://www.codetantra.com"}}[/ULTRON_ACTION]'
            )

    gemini = _FallbackGemini()
    service = _build_test_service(tmp_path, gemini_provider=gemini)

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        # "open nonexistent_web_tool" matches _OPEN_RE in router, fails open_app, then falls through to Brain
        res = client.post("/api/chat", json={"message": "open nonexistent_web_tool"})
        assert res.status_code == 200
        body = res.json()["assistant"]
        assert "Could not locate an installed Windows app" not in body["content"]
        assert "opening the web platform" in body["content"]

    assert len(gemini.seen_prompts) == 1
    assert "A direct OS shortcut could not find a local match" in gemini.seen_prompts[0]
    assert popen_calls == [["https://www.codetantra.com"]]


def test_offline_compound_fallback_opens_platform_in_chrome(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(
        WindowsController,
        "_resolve_browser_executable",
        staticmethod(lambda b: ("Google Chrome", r"C:\Fake\chrome.exe") if "chrome" in b.lower() else None),
    )
    monkeypatch.setattr(
        "automation.windows_control.subprocess.Popen",
        lambda cmd, **kwargs: popen_calls.append(list(cmd)),
    )

    class _DownGemini:
        model_name = "gemini-2.5-flash"

        def is_configured(self) -> bool:
            return False

        def is_available(self) -> bool:
            return False

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            raise RuntimeError("offline")

    service = _build_test_service(
        tmp_path,
        gemini_provider=_DownGemini(),
        ollama_provider=_OfflineOllama(),
        gemini_key="",
    )

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        res = client.post("/api/chat", json={"message": "open chrome and start doing code tantra"})
        assert res.status_code == 200
        body = res.json()["assistant"]
        assert body["badge"] == "OS ACTION · OFFLINE PLANNER"
        assert "https://www.codetantra.com" in body["content"]
        assert "Google Chrome" in body["content"]
        assert "GEMINI_API_KEY" in body["content"]

    assert popen_calls == [[r"C:\Fake\chrome.exe", "https://www.codetantra.com"]]
