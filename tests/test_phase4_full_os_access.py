"""Phase 4 tests: Full Windows OS control, universal app discovery, ActionAgent, and Admin Override."""

import json
import logging
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import mongomock
import pytest

from automation.command_router import CommandRouter
from automation.windows_control import WindowsController, classify_powershell_risk
from config.settings import UltronSettings
from core.action_agent import ActionAgent
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.security import ActionRequest, RiskLevel, SecurityGate
from memory.mongo_store import MongoMemoryStore


def test_security_gate_runtime_policy_and_audit(tmp_path: Path) -> None:
    log_path = tmp_path / "audit.log"
    audit_logger = logging.getLogger("ultron.test.audit")
    audit_logger.handlers.clear()
    audit_logger.setLevel(logging.INFO)
    audit_logger.addHandler(logging.FileHandler(log_path, encoding="utf-8"))

    gate = SecurityGate(
        approval_handler=lambda _req: False,
        require_medium_approval=False,
        require_high_approval=True,
        audit_logger=audit_logger,
    )
    assert gate.get_policy()["full_autonomous"] is False

    high_req = ActionRequest(
        action_name="run_powershell",
        description="Remove item",
        risk_level=RiskLevel.HIGH,
        target="Remove-Item foo.txt",
    )
    denied = gate.authorize(high_req)
    assert denied.approved is False

    gate.set_policy(require_medium_approval=False, require_high_approval=False)
    assert gate.get_policy()["full_autonomous"] is True

    allowed = gate.authorize(high_req)
    assert allowed.approved is True

    for h in list(audit_logger.handlers):
        h.close()
        audit_logger.removeHandler(h)

    audit_text = log_path.read_text(encoding="utf-8")
    assert "DENIED | risk=HIGH | action=run_powershell" in audit_text
    assert "APPROVED | risk=HIGH | action=run_powershell" in audit_text


def test_powershell_risk_classification() -> None:
    assert classify_powershell_risk("Get-Process") == RiskLevel.LOW
    assert classify_powershell_risk("ipconfig /all") == RiskLevel.LOW
    assert classify_powershell_risk("winget list") == RiskLevel.LOW
    assert classify_powershell_risk("New-Item -Path test.txt -ItemType File") == RiskLevel.MEDIUM
    assert classify_powershell_risk("python script.py") == RiskLevel.MEDIUM
    assert classify_powershell_risk("Remove-Item C:\\temp\\foo.txt") == RiskLevel.HIGH
    assert classify_powershell_risk("winget install Git.Git") == RiskLevel.HIGH
    assert classify_powershell_risk("Stop-Service Spooler") == RiskLevel.HIGH


def test_universal_app_discovery_shortcut_and_uwp(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    gate = SecurityGate(require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)

    # 1. Start Menu .lnk fallback
    fake_shortcut = tmp_path / "Blender 4.2.lnk"
    fake_shortcut.write_text("stub", encoding="utf-8")
    started: list[str] = []
    monkeypatch.setattr("automation.windows_control.shutil.which", lambda _name: None)
    monkeypatch.setattr(controller, "_find_start_menu_shortcut", lambda q: fake_shortcut if "blender" in q.lower() else None)
    monkeypatch.setattr("automation.windows_control.os.startfile", lambda target: started.append(str(target)), raising=False)

    res_lnk = controller.open_app("Blender")
    assert res_lnk.success is True
    assert str(fake_shortcut) in started

    # 2. Get-StartApps UWP fallback
    popen_calls: list[list[str]] = []
    monkeypatch.setattr(
        "automation.windows_control.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps([{"Name": "Microsoft Store", "AppID": "Microsoft.WindowsStore_8wekyb3d8bbwe!App"}]),
            stderr="",
        ),
    )
    monkeypatch.setattr(
        "automation.windows_control.subprocess.Popen",
        lambda cmd, **kwargs: popen_calls.append(list(cmd)),
    )

    res_uwp = controller.open_app("Microsoft Store")
    assert res_uwp.success is True
    assert popen_calls[-1] == ["explorer.exe", "shell:AppsFolder\\Microsoft.WindowsStore_8wekyb3d8bbwe!App"]


def test_windows_controller_extended_os_actions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    gate = SecurityGate(approval_handler=lambda _req: False, require_medium_approval=False, require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)

    # Protected process cannot be closed
    prot_res = controller.close_app("explorer")
    assert prot_res.success is False
    assert prot_res.approved is False

    # User process close
    terminated: list[int] = []

    class _FakeProc:
        def __init__(self, pid: int, name: str) -> None:
            self.info = {"pid": pid, "name": name}

        def terminate(self) -> None:
            terminated.append(self.info["pid"])

    monkeypatch.setattr("automation.windows_control.psutil.process_iter", lambda _attrs: [_FakeProc(4321, "notepad.exe")])
    close_res = controller.close_app("notepad")
    assert close_res.success is True
    assert terminated == [4321]

    # File operations in tmp_path
    sample_file = tmp_path / "notes" / "jarvis.txt"
    write_res = controller.write_file(str(sample_file), "Hello Shannu")
    assert write_res.success is True
    read_res = controller.read_file(str(sample_file))
    assert read_res.success is True
    assert "Hello Shannu" in read_res.message
    list_res = controller.list_files(str(sample_file.parent))
    assert list_res.success is True
    assert "jarvis.txt" in list_res.message
    find_res = controller.find_files("jarvis", str(tmp_path))
    assert find_res.success is True
    assert str(sample_file) in find_res.message

    # Brightness + Windows settings
    ps_cmds: list[list[str]] = []

    def _fake_ps_run(cmd, **kwargs):
        ps_cmds.append(list(cmd))
        return SimpleNamespace(returncode=0, stdout="OK", stderr="")

    monkeypatch.setattr("automation.windows_control.subprocess.run", _fake_ps_run)
    bright_res = controller.set_brightness(75)
    assert bright_res.success is True
    assert "WmiSetBrightness(1, 75)" in ps_cmds[-1][-1]

    opened_uris: list[str] = []
    monkeypatch.setattr("automation.windows_control.os.startfile", lambda uri: opened_uris.append(uri), raising=False)
    setting_res = controller.open_setting("wifi")
    assert setting_res.success is True
    assert opened_uris[-1] == "ms-settings:network-wifi"

    # High-risk PowerShell denied in Supervised, allowed in Full Autonomous
    denied_ps = controller.run_powershell("Remove-Item C:\\temp\\secret.txt")
    assert denied_ps.approved is False
    assert denied_ps.success is False

    gate.set_policy(require_medium_approval=False, require_high_approval=False)
    allowed_ps = controller.run_powershell("Remove-Item C:\\temp\\secret.txt")
    assert allowed_ps.approved is True
    assert allowed_ps.success is True


def test_command_router_new_routes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    gate = SecurityGate(require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)
    router = CommandRouter(controller=controller)

    monkeypatch.setattr(controller, "close_app", lambda app: controller.get_system_report() if False else SimpleNamespace(action_name="close_app", target=app))
    monkeypatch.setattr(controller, "set_brightness", lambda pct: SimpleNamespace(action_name="set_brightness", target=pct))
    monkeypatch.setattr(controller, "open_setting", lambda sec: SimpleNamespace(action_name="open_setting", target=sec))
    monkeypatch.setattr(controller, "run_powershell", lambda cmd: SimpleNamespace(action_name="run_powershell", target=cmd))
    monkeypatch.setattr(controller, "list_running_apps", lambda: SimpleNamespace(action_name="list_running_apps", target="windows"))

    assert router.try_execute("close notepad").action_name == "close_app"
    assert router.try_execute("set brightness to 70%").target == 70
    assert router.try_execute("open wifi settings").target == "wifi"
    assert router.try_execute("run powershell ipconfig").target == "ipconfig"
    assert router.try_execute("what apps are running").action_name == "list_running_apps"
    assert router.try_execute("Explain quantum computing in simple terms") is None


def test_action_agent_and_api_full_autonomous_flow(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class _ToolEmittingGemini:
        model_name = "gemini-2.5-flash"

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            last = messages[-1].content
            if "Live Windows execution results:" in last:
                return "All checked, Shannu — IP check returned Ethernet OK."
            return (
                'On it, Shannu.\n'
                '[ULTRON_ACTION]{"tool": "run_powershell", "args": {"command": "ipconfig"}}[/ULTRON_ACTION]'
            )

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

    monkeypatch.setattr(
        "automation.windows_control.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="Ethernet adapter: 192.168.1.5", stderr=""),
    )

    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_phase4_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(
        settings=settings,
        gemini_provider=_ToolEmittingGemini(),
        ollama_provider=_OfflineOllama(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
    )
    service.tts.enabled = False

    # Unit check ActionAgent directly
    agent = ActionAgent(controller=service.controller)
    summary = agent.run_response_actions(
        'Checking now. [ULTRON_ACTION]{"tool": "run_powershell", "args": {"command": "ipconfig"}}[/ULTRON_ACTION]'
    )
    assert summary.clean_text == "Checking now."
    assert len(summary.results) == 1
    assert summary.results[0].success is True
    assert summary.needs_followup is True

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        # Toggle Full Autonomous via /api/settings
        r_set = client.post("/api/settings", json={"full_autonomous": True})
        assert r_set.status_code == 200
        assert r_set.json()["security"]["full_autonomous"] is True

        r_back = client.post("/api/settings", json={"full_autonomous": False})
        assert r_back.status_code == 200
        assert r_back.json()["security"]["full_autonomous"] is False

        # Chat executes ActionAgent + follow-up synthesis
        r_chat = client.post("/api/chat", json={"message": "Hey, check my network IP address for me"})
        assert r_chat.status_code == 200
        assistant = r_chat.json()["assistant"]
        assert "OS ACTION" in assistant["badge"]
        assert "Ethernet OK" in assistant["content"]


def test_custom_ultron_icon_and_app_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from interface.tray import create_ultron_icon, get_ultron_icon_path, set_windows_app_id

    app = QApplication.instance() or QApplication([])
    assert app is not None

    icon_path = get_ultron_icon_path()
    assert icon_path.exists()
    assert icon_path.suffix.lower() == ".ico"

    icon = create_ultron_icon()
    assert not icon.isNull()

    # Should not raise on any platform
    set_windows_app_id()


def test_instant_dataset_and_warmup_shift_to_gemini(tmp_path: Path) -> None:
    from core.instant_dataset import InstantDatasetEngine
    from voice.tts import VoiceSynthesizer

    engine = InstantDatasetEngine(cache_path=tmp_path / "learned_cache.json")
    assert engine.intent_count >= 10

    # 1. Instant greeting works during warming state with dynamic admin + telemetry injection
    greet = engine.try_reply(
        "Hey Ultron, good morning",
        warmup_state="warming",
        context={"admin_name": "Shannu", "cpu": 18, "ram": 42, "personality_name": "ULTRON PRIME"},
    )
    assert greet is not None
    assert "Shannu" in greet.reply or "boss" in greet.reply.lower()

    # 2. Never hijacks technical or coding questions
    assert engine.try_reply("Explain Python async await with examples", warmup_state="warming") is None
    assert engine.try_reply("Fix this traceback in React", warmup_state="dataset_only") is None

    # 3. Record Q&A from Gemini and verify cached instant recall while offline/warming
    assert engine.record_qa("What is your mission?", "To keep Shannu's OS sharp and unstoppable.") is True
    cached = engine.try_reply("What is your mission?", warmup_state="dataset_only")
    assert cached is not None
    assert "Shannu" in cached.reply
    assert cached.source == "learned_cache"

    # 4. Brain warm_up transitions cleanly and Service shifts from dataset -> Gemini
    class _WarmupGemini:
        model_name = "gemini-2.5-flash"

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            return f"Gemini live answer: {messages[-1].content}"

    class _DownOllama:
        model_name = "llama3.2"

        def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
            return False, []

        def list_models(self, timeout: float = 0.6) -> list[str]:
            return []

        def is_available(self) -> bool:
            return False

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            raise RuntimeError("offline")

    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_warmup_test",
        fallback_path=tmp_path / "mem.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(settings=settings, gemini_provider=_WarmupGemini(), ollama_provider=_DownOllama())
    assert brain.warmup_state == "warming"

    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
        start_warmup=False,
        instant_dataset=engine,
    )
    service.tts.enabled = False

    # While warming: cached/dataset prompt returns in 0ms without invoking Gemini
    r_cold = service.process_command("What is your mission?")
    assert r_cold["assistant"]["provider"] == "learned_cache"
    assert "WARMING BRAIN" in r_cold["assistant"]["badge"]

    # After warmup finishes: shifts to gemini_ready and uses Gemini for general questions
    state = brain.warm_up()
    assert state == "gemini_ready"
    assert brain.warmup_state == "gemini_ready"

    r_live = service.process_command("Summarize SOLID principles in OOP")
    assert r_live["assistant"]["provider"] == "gemini"
    assert "Gemini live answer" in r_live["assistant"]["content"]

    # VoiceSynthesizer cache_only returns None mp3 without hitting cloud TTS
    tts = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    mp3_path, spoken = tts.prepare_audio("Instant reply for Shannu", cache_only=True)
    assert mp3_path is None
    assert spoken == "Instant reply for Shannu"


