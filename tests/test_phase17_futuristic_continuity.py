"""Phase 17 tests: ContinuityEngine (5G tunnel, clipboard, proximity, protocols, missions) & iOS Phase 17 integrity."""

import asyncio
import json
from pathlib import Path
import time
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import httpx
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.continuity_engine import ContinuityEngine
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _StubGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return "Continuity online, Shannu."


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
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_continuity_test",
        fallback_path=data_dir / "memory_fallback.json",
        client=mongomock.MongoClient(),
    )
    store.ensure_admin_profile("Shannu")
    bus = EventBus()
    mem_mgr = MemoryManager(store=store, event_bus=bus)
    brain = UltronBrain(
        settings=settings,
        event_bus=bus,
        memory_manager=mem_mgr,
        gemini_provider=_StubGemini(),
        ollama_provider=_OfflineOllama(),
    )
    svc = UltronService(
        settings=settings,
        event_bus=bus,
        memory_store=store,
        brain=brain,
        tts=_SilentTts(),
        start_wake_listener=False,
        seed_admin=True,
        start_warmup=False,
        instant_dataset=InstantDatasetEngine(cache_path=data_dir / "learned_cache.json"),
        start_screen_watcher=False,
    )
    svc._env_path = tmp_path / ".env"
    return svc


def test_continuity_engine_clipboard_proximity_protocols_and_missions(tmp_path: Path) -> None:
    events: list[str] = []
    missions_seen: list[int] = []

    engine = ContinuityEngine(
        storage_path=tmp_path / "continuity_state.json",
        on_lock_pc=lambda: events.append("locked"),
        on_pause_media=lambda: events.append("paused"),
        on_switch_personality=lambda pid: events.append(f"persona:{pid}"),
        on_mission_update=lambda m: missions_seen.append(int(m["progress_percent"])),
        allow_os_clipboard=False,
    )

    # 1. Universal Clipboard
    entry = engine.push_clipboard("https://arxiv.org/abs/1706.03762", source="iphone", kind="link")
    assert entry["source"] == "iphone"
    assert engine.get_latest_clipboard()["text"] == "https://arxiv.org/abs/1706.03762"

    # 2. Tunnel Config
    tunnel = engine.configure_tunnel(remote_url="ultron-pc.tailnet.ts.net", provider="tailscale")
    assert tunnel["enabled"] is True
    assert tunnel["remote_url"] == "https://ultron-pc.tailnet.ts.net"
    assert "tailscale funnel" in tunnel["setup_commands"]["tailscale"]

    # 3. Follow-Me Proximity Auto-Lock
    engine.configure_proximity(enabled=True, away_distance_meters=50.0)
    away = engine.evaluate_proximity(120.0, device_name="Shannu's iPhone 15")
    assert away["last_state"] == "away"
    assert away["triggered_action"] == "auto_locked_away"
    assert "locked" in events and "paused" in events

    back = engine.evaluate_proximity(12.0, device_name="Shannu's iPhone 15")
    assert back["last_state"] == "near"
    assert back["triggered_action"] == "welcome_back_near"

    # 4. Smart Protocol Mode
    proto = engine.activate_protocol("deep_work", source="iphone")
    assert proto["id"] == "deep_work"
    assert "persona:architect" in events

    # 5. Autonomous Background Mission Runner
    mission = engine.start_mission(
        goal="Run diagnostics",
        preset="system_health",
        source="iphone",
        step_delay_sec=0.01,
    )
    deadline = time.monotonic() + 2.5
    final_mission = mission
    while time.monotonic() < deadline:
        listed = engine.list_missions(limit=5)
        if listed and listed[0]["status"] == "completed":
            final_mission = listed[0]
            break
        time.sleep(0.02)

    assert final_mission["status"] == "completed"
    assert final_mission["progress_percent"] == 100
    assert 100 in missions_seen

    # 6. Persistence across reload
    reloaded = ContinuityEngine(storage_path=tmp_path / "continuity_state.json", allow_os_clipboard=False)
    assert reloaded.get_active_protocol()["id"] == "deep_work"
    assert reloaded.get_latest_clipboard()["text"] == "https://arxiv.org/abs/1706.03762"


def test_continuity_api_auth_proximity_checkin_and_chat_routes(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    locks: list[str] = []
    svc.controller.lock_screen = lambda: (
        locks.append("locked") or SimpleNamespace(success=True, message="Locked.")
    )

    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    token = client.post("/api/mobile/pairing", json={"lan_enabled": True, "save_to_env": True}).json()["token"]

    async def _check_remote_continuity() -> tuple[int, dict, dict, dict]:
        transport = httpx.ASGITransport(app=app, client=("100.64.0.12", 55222))
        async with httpx.AsyncClient(transport=transport, base_url="https://ultron.ts.net") as remote:
            denied = await remote.get("/api/continuity/status")
            clip = await remote.post(
                "/api/continuity/clipboard",
                headers={"X-ULTRON-Token": token},
                json={"text": "Copied snippet from iPhone 15", "source": "iphone"},
            )
            proto = await remote.post(
                "/api/protocols/activate",
                headers={"X-ULTRON-Token": token},
                json={"protocol_id": "overdrive", "source": "iphone"},
            )
            msn = await remote.post(
                "/api/missions/start",
                headers={"X-ULTRON-Token": token},
                json={"goal": "Verify 5G continuity", "preset": "custom", "source": "iphone", "step_delay_sec": 0.01},
            )
            return denied.status_code, clip.json(), proto.json(), msn.json()

    denied_code, clip_json, proto_json, msn_json = asyncio.run(_check_remote_continuity())
    assert denied_code == 401
    assert clip_json["ok"] is True
    assert proto_json["protocol"]["id"] == "overdrive"
    assert svc.brain.active_personality["id"] == "overdrive"
    assert msn_json["ok"] is True

    # Chat shortcuts
    chat_proto = client.post("/api/chat", json={"message": "activate deep work protocol", "source": "ui"})
    assert chat_proto.status_code == 200
    assert "Deep Work Protocol" in chat_proto.json()["assistant"]["content"]

    chat_clip = client.post("/api/chat", json={"message": "show clipboard", "source": "ui"})
    assert chat_clip.status_code == 200
    assert "Copied snippet from iPhone 15" in chat_clip.json()["assistant"]["content"]

    chat_msn = client.post("/api/chat", json={"message": "start mission check thermal state", "source": "ui"})
    assert chat_msn.status_code == 200
    assert "mission started" in chat_msn.json()["assistant"]["content"].lower()

    # Zero token leakage
    status_dump = json.dumps(client.get("/api/continuity/status").json())
    tel_dump = json.dumps(client.get("/api/telemetry").json())
    assert token not in status_dump
    assert token not in tel_dump
    svc.shutdown()


def test_ios_phase17_futuristic_swift_and_react_integrity() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    for new_file in [
        ios_root / "UltronIOS" / "Services" / "BiometricGuard.swift",
        ios_root / "UltronIOS" / "Services" / "NeuralHapticsEngine.swift",
        ios_root / "UltronIOS" / "Views" / "DeskConsoleView.swift",
        root / "ui" / "src" / "pages" / "ContinuityHubPage.jsx",
        root / "core" / "continuity_engine.py",
    ]:
        assert new_file.exists(), f"Missing Phase 17 file: {new_file}"
        assert new_file.read_text(encoding="utf-8").strip()

    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    for fn in ("BiometricGuard.swift", "NeuralHapticsEngine.swift", "DeskConsoleView.swift"):
        assert fn in pbx_src, f"Missing {fn} in Xcode project.pbxproj"

    plist_src = (ios_root / "UltronIOS" / "Info.plist").read_text(encoding="utf-8")
    ET.fromstring(plist_src)
    assert "NSFaceIDUsageDescription" in plist_src
    assert "NSCameraUsageDescription" not in plist_src

    client_src = (ios_root / "UltronIOS" / "Services" / "UltronClient.swift").read_text(encoding="utf-8")
    assert "sendPcRequest" in client_src
    assert "pcRemoteUrl" in client_src
    assert "activateProtocolOnPC" in client_src
    assert "startMissionOnPC" in client_src

    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "liveVoiceActive" in voice_src and "interruptSpeaking" in voice_src

    dataset_src = (ios_root / "UltronIOS" / "Services" / "InstantDatasetEngine.swift").read_text(encoding="utf-8")
    assert "tryOfflineReasoning" in dataset_src and "evaluateSafeArithmetic" in dataset_src

    live_attrs_src = (ios_root / "Shared" / "UltronLiveActivityAttributes.swift").read_text(encoding="utf-8")
    widget_src = (ios_root / "UltronWidget" / "UltronWidget.swift").read_text(encoding="utf-8")
    assert "missionProgress" in live_attrs_src and "missionProgress" in widget_src

    cmd_src = (ios_root / "UltronIOS" / "Views" / "UltronCommandCenterView.swift").read_text(encoding="utf-8")
    assert "ContinuityMissionsParityPanel" in cmd_src
    assert "DeskConsoleView()" in cmd_src
    assert "TACTICAL HUD SCANNER" in cmd_src

    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "PhotosPicker" not in hud_src
    assert "toggleLiveVoiceMode" in hud_src
    assert "lockLaptopSecurely" in hud_src

    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        src = path.read_text(encoding="utf-8")
        assert src.count("{") == src.count("}"), f"Unbalanced braces in {path.name}"
