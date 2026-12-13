"""Phase 12 tests: Native SwiftUI iOS project integrity, Mobile LAN pairing bridge, token auth, and privacy."""

import asyncio
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import httpx
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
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
        return "iPhone link operational, Shannu."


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

    def speak_prepared_async(self, mp3_path, text: str, **kwargs) -> None:
        pass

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
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_ios_test",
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
    return UltronService(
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


def test_native_ios_project_structure_syntax_and_features() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    required_files = [
        ios_root / "UltronIOS" / "UltronIOSApp.swift",
        ios_root / "UltronIOS" / "Theme" / "UltronTheme.swift",
        ios_root / "UltronIOS" / "Models" / "UltronModels.swift",
        ios_root / "UltronIOS" / "Services" / "UltronClient.swift",
        ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift",
        ios_root / "UltronIOS" / "Services" / "PhoneActionRouter.swift",
        ios_root / "UltronIOS" / "Views" / "UltronCoreDialView.swift",
        ios_root / "UltronIOS" / "Views" / "MainHUDView.swift",
        ios_root / "UltronIOS" / "Intents" / "UltronAppIntents.swift",
        ios_root / "UltronIOS" / "Info.plist",
        ios_root / "UltronIOS" / "Assets.xcassets" / "Contents.json",
        ios_root / "UltronIOS" / "Assets.xcassets" / "AppIcon.appiconset" / "Contents.json",
        ios_root / "UltronIOS" / "Assets.xcassets" / "AccentColor.colorset" / "Contents.json",
        ios_root / "UltronWidget" / "UltronWidget.swift",
        ios_root / "UltronWidget" / "Info.plist",
        ios_root / "project.yml",
        ios_root / "UltronIOS.xcodeproj" / "project.pbxproj",
        ios_root / "generate_xcode_project.sh",
        ios_root / "README.md",
        root / ".github" / "workflows" / "build-ios.yml",
    ]
    for path in required_files:
        assert path.exists(), f"Missing iOS artifact: {path}"
        assert path.read_text(encoding="utf-8").strip(), f"Empty iOS artifact: {path}"

    # Verify balanced braces on all Swift files and Xcode project.pbxproj
    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        text = path.read_text(encoding="utf-8")
        assert text.count("{") == text.count("}"), f"Unbalanced braces in {path.name}"

    # Verify valid XML on Info.plist files
    for plist_path in [ios_root / "UltronIOS" / "Info.plist", ios_root / "UltronWidget" / "Info.plist"]:
        ET.fromstring(plist_path.read_text(encoding="utf-8"))

    # Verify valid JSON on asset catalogs
    for json_path in (ios_root / "UltronIOS" / "Assets.xcassets").rglob("*.json"):
        json.loads(json_path.read_text(encoding="utf-8"))

    # Verify core iOS capabilities are wired
    app_src = (ios_root / "UltronIOS" / "UltronIOSApp.swift").read_text(encoding="utf-8")
    assert "isIdleTimerDisabled" in app_src
    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "SFSpeechRecognizer" in voice_src and "AVSpeechSynthesizer" in voice_src
    intent_src = (ios_root / "UltronIOS" / "Intents" / "UltronAppIntents.swift").read_text(encoding="utf-8")
    assert "AppIntents" in intent_src and "ultron://assist" in intent_src
    widget_src = (ios_root / "UltronWidget" / "UltronWidget.swift").read_text(encoding="utf-8")
    assert "WidgetConfiguration" in widget_src and "accessoryCircular" in widget_src
    wf_src = (root / ".github" / "workflows" / "build-ios.yml").read_text(encoding="utf-8")
    assert "xcodegen generate" in wf_src and "ULTRON-iOS.ipa" in wf_src


def test_mobile_lan_pairing_auth_and_privacy(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    svc._env_path = tmp_path / ".env"
    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    # 1. Default pairing is localhost-only
    initial = client.get("/api/mobile/pairing")
    assert initial.status_code == 200
    assert initial.json()["lan_enabled"] is False
    assert initial.json()["token_configured"] is False

    # 2. Enable LAN bridge -> generates secure token and persists to .env in tmp_path
    paired = client.post("/api/mobile/pairing", json={"lan_enabled": True, "save_to_env": True})
    assert paired.status_code == 200
    pair_data = paired.json()
    assert pair_data["ok"] is True
    assert pair_data["lan_enabled"] is True
    assert pair_data["token_configured"] is True
    token = pair_data["token"]
    assert len(token) >= 16

    env_text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "ULTRON_MOBILE_LAN_ENABLED=true" in env_text
    assert f"ULTRON_MOBILE_TOKEN={token}" in env_text

    # 3. Non-loopback LAN clients are blocked without X-ULTRON-Token and allowed with it
    async def _check_remote_auth() -> tuple[int, int]:
        transport = httpx.ASGITransport(app=app, client=("192.168.1.55", 54321))
        async with httpx.AsyncClient(transport=transport, base_url="http://192.168.1.10:8765") as remote:
            unauth = await remote.get("/api/status")
            auth = await remote.get("/api/status", headers={"X-ULTRON-Token": token})
            return unauth.status_code, auth.status_code

    unauth_code, auth_code = asyncio.run(_check_remote_auth())
    assert unauth_code == 401
    assert auth_code == 200

    # 4. Mobile pairing token never leaks into neural schema or telemetry
    schema_str = json.dumps(client.get("/api/neural/schema").json())
    telemetry_str = json.dumps(client.get("/api/telemetry").json())
    assert token not in schema_str
    assert token not in telemetry_str

    svc.shutdown()
