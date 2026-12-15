"""Phase 12 tests: Native SwiftUI iOS project integrity, Mobile LAN pairing bridge, token auth, and privacy."""

import asyncio
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import httpx
import mongomock
from PIL import Image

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

    def __init__(self) -> None:
        self.spoken_texts: list[str] = []

    def set_style(self, rate: str, pitch: str) -> None:
        pass

    def stop(self) -> None:
        pass

    def prepare_audio(self, text: str, cache_only: bool = False):
        return None, text

    def synthesize_mp3_bytes(self, text: str) -> bytes | None:
        cleaned = (text or "").strip()
        return b"ID3-FAKE-ULTRON-MP3-" + cleaned.encode("utf-8") if cleaned else None

    def speak_prepared_async(self, mp3_path, text: str, **kwargs) -> None:
        self.spoken_texts.append(text)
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
        ios_root / "Shared" / "UltronLiveActivityAttributes.swift",
        ios_root / "UltronIOS" / "UltronIOSApp.swift",
        ios_root / "UltronIOS" / "Theme" / "UltronTheme.swift",
        ios_root / "UltronIOS" / "Models" / "UltronModels.swift",
        ios_root / "UltronIOS" / "Services" / "InstantDatasetEngine.swift",
        ios_root / "UltronIOS" / "Services" / "LiveActivityManager.swift",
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

    # Verify valid JSON on asset catalogs + exact 1024x1024 opaque RGB AppIcon
    for json_path in (ios_root / "UltronIOS" / "Assets.xcassets").rglob("*.json"):
        json.loads(json_path.read_text(encoding="utf-8"))

    icon_dir = ios_root / "UltronIOS" / "Assets.xcassets" / "AppIcon.appiconset"
    icon_file = icon_dir / "AppIcon.png"
    assert icon_file.exists()
    with Image.open(icon_file) as im:
        assert im.size == (1024, 1024)
        assert im.mode == "RGB"
    icon_cfg = json.loads((icon_dir / "Contents.json").read_text(encoding="utf-8"))
    assert icon_cfg["images"][0]["filename"] == "AppIcon.png"

    # Verify core iOS capabilities are wired
    app_src = (ios_root / "UltronIOS" / "UltronIOSApp.swift").read_text(encoding="utf-8")
    assert (
        "isIdleTimerDisabled" in app_src
        and "isBatteryMonitoringEnabled" in app_src
        and "UIScreen.main.brightness" in app_src
    )
    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "SFSpeechRecognizer" in voice_src and "AVSpeechSynthesizer" in voice_src and "AVAudioPlayer" in voice_src
    client_src = (ios_root / "UltronIOS" / "Services" / "UltronClient.swift").read_text(encoding="utf-8")
    assert (
        "synthesizeUltronVoice" in client_src
        and "fetchWhatsAppMessages" in client_src
        and "verifyGeminiKey" in client_src
        and "x-goog-api-key" in client_src
        and "sanitizedGeminiContents" in client_src
    )
    dataset_src = (ios_root / "UltronIOS" / "Services" / "InstantDatasetEngine.swift").read_text(encoding="utf-8")
    assert "InstantDatasetEngine" in dataset_src and "recordLearnedQA" in dataset_src
    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    for fn in (
        "InstantDatasetEngine.swift",
        "UltronLiveActivityAttributes.swift",
        "LiveActivityManager.swift",
    ):
        assert fn in pbx_src
    for removed_fn in ("BackdropStorage.swift", "CameraARBackdropView.swift"):
        assert not (ios_root / "UltronIOS" / "Services" / removed_fn).exists()
        assert not (ios_root / "UltronIOS" / "Views" / removed_fn).exists()
        assert removed_fn not in pbx_src
    proj_yml = (ios_root / "project.yml").read_text(encoding="utf-8")
    assert proj_yml.count("path: Shared") >= 2

    models_src = (ios_root / "UltronIOS" / "Models" / "UltronModels.swift").read_text(encoding="utf-8")
    assert "BackdropMode" not in models_src
    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "allowsHitTesting(false)" in hud_src
    assert "PhotosPicker" not in hud_src
    assert "CameraARBackdropView" not in hud_src
    assert "Timer.publish" not in hud_src
    dial_src = (ios_root / "UltronIOS" / "Views" / "UltronCoreDialView.swift").read_text(encoding="utf-8")
    assert '"U.L.T.R.O.N"' in dial_src
    assert "by: 60.0" in dial_src
    assert "allowsHitTesting(false)" in dial_src
    assert "contentShape(Circle())" in dial_src
    assert "repeatForever" not in dial_src

    intent_src = (ios_root / "UltronIOS" / "Intents" / "UltronAppIntents.swift").read_text(encoding="utf-8")
    assert (
        "AppIntents" in intent_src
        and "ultron://assist" in intent_src
        and "StartUltronHUDIntent" in intent_src
        and "ReadWhatsAppMessageIntent" in intent_src
    )
    plist_src = (ios_root / "UltronIOS" / "Info.plist").read_text(encoding="utf-8")
    assert "whatsapp" in plist_src and "NSSupportsLiveActivities" in plist_src
    assert "NSCameraUsageDescription" not in plist_src
    widget_src = (ios_root / "UltronWidget" / "UltronWidget.swift").read_text(encoding="utf-8")
    assert (
        "WidgetConfiguration" in widget_src
        and "accessoryCircular" in widget_src
        and "ActivityConfiguration" in widget_src
        and "UltronWidgetBundle" in widget_src
    )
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

    # 5. Remote ULTRON Voice Synthesis endpoint & silent-on-laptop rule for source="iphone"
    svc.tts.enabled = True
    synth_resp = client.post("/api/voice/synthesize", json={"text": "Always at your side, Shannu."})
    assert synth_resp.status_code == 200
    assert synth_resp.headers["content-type"].startswith("audio/mpeg")
    assert b"Always at your side, Shannu." in synth_resp.content

    chat_iphone = client.post("/api/chat", json={"message": "hello ultron check core", "source": "iphone"})
    assert chat_iphone.status_code == 200
    assert svc.tts.spoken_texts == []

    # 6. WhatsApp / mobile message relay + non-loopback token check
    async def _check_relay_auth() -> tuple[int, int, list[dict]]:
        transport = httpx.ASGITransport(app=app, client=("192.168.1.55", 54321))
        async with httpx.AsyncClient(transport=transport, base_url="http://192.168.1.10:8765") as remote:
            denied = await remote.post(
                "/api/mobile/messages/ingest",
                json={"app": "whatsapp", "sender": "Mom", "text": "Call me when free"},
            )
            allowed = await remote.post(
                "/api/mobile/messages/ingest",
                headers={"X-ULTRON-Token": token},
                json={"app": "whatsapp", "sender": "Mom", "text": "Call me when free"},
            )
            latest = await remote.get(
                "/api/mobile/messages/latest?app=whatsapp&limit=5",
                headers={"X-ULTRON-Token": token},
            )
            return denied.status_code, allowed.status_code, latest.json()["messages"]

    denied_code, allowed_code, relayed_msgs = asyncio.run(_check_relay_auth())
    assert denied_code == 401
    assert allowed_code == 200
    assert len(relayed_msgs) == 1
    assert relayed_msgs[0]["sender"] == "Mom"
    assert relayed_msgs[0]["text"] == "Call me when free"

    svc.shutdown()


def test_gemini_turn_sanitization_and_dataset_to_api_hot_shift(tmp_path: Path) -> None:
    from core.brain import GeminiProvider, _sanitize_gemini_turns

    # 1. Leading assistant greetings are dropped & consecutive user turns merged cleanly
    raw_msgs = [
        ChatMessage(role="assistant", content="Online, Shannu!"),
        ChatMessage(role="user", content="First question"),
        ChatMessage(role="user", content="Extra detail"),
        ChatMessage(role="assistant", content="First answer"),
        ChatMessage(role="user", content="Follow up"),
    ]
    sanitized = _sanitize_gemini_turns(raw_msgs)
    assert len(sanitized) == 3
    assert sanitized[0].role == "user"
    assert "First question" in sanitized[0].parts[0].text and "Extra detail" in sanitized[0].parts[0].text
    assert sanitized[1].role == "model"
    assert sanitized[2].role == "user"

    # 2. Backend starts on dataset_only and hot-shifts to gemini_ready on valid key via /api/brain/gemini
    svc = _make_service(tmp_path)
    svc._env_path = tmp_path / ".env"

    class _HotGemini(GeminiProvider):
        def verify_and_select_model(self, *args, **kwargs):
            if self._api_key == "AIza-invalid-test":
                return False, self.model_name, "HTTP 400: API key not valid"
            self.model_name = "gemini-2.0-flash"
            return True, "gemini-2.0-flash", ""

    svc.brain._gemini = _HotGemini(api_key="", model_name="gemini-2.5-flash")
    svc.brain._warmup_state = "dataset_only"

    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    # Invalid key keeps dataset_only and reports exact error without saving invalid key
    bad = client.post(
        "/api/brain/gemini",
        json={"api_key": "AIza-invalid-test", "save_to_env": True, "verify": True},
    )
    assert bad.status_code == 200
    bad_json = bad.json()
    assert bad_json["ok"] is False
    assert bad_json["connected"] is False
    assert bad_json["warmup_state"] == "dataset_only"
    assert "API key not valid" in bad_json["error"]

    # Valid key shifts warmup_state -> gemini_ready, persists to tmp_path .env, and never leaks key
    secret_key = "AIzaSy-test-valid-secret-key-999"
    good = client.post(
        "/api/brain/gemini",
        json={"api_key": f' "{secret_key}" ', "save_to_env": True, "verify": True},
    )
    assert good.status_code == 200
    good_json = good.json()
    assert good_json["ok"] is True
    assert good_json["connected"] is True
    assert good_json["model"] == "gemini-2.0-flash"
    assert good_json["warmup_state"] == "gemini_ready"
    assert secret_key not in json.dumps(good_json)

    env_text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert f"GEMINI_API_KEY={secret_key}" in env_text
    assert "GEMINI_MODEL=gemini-2.0-flash" in env_text

    svc.shutdown()

