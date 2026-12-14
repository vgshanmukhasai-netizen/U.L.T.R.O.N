"""Phase 13 tests: Bidirectional Device Tracking (iPhone 15 <-> Windows PC) and 3-Tier iOS Neural Voice."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import httpx
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.device_tracker import DeviceTracker, haversine_meters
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
        return "Tracker operational, Shannu."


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
        return b"ID3-FAKE-MP3-" + cleaned.encode("utf-8") if cleaned else None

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
        db_name="ultron_tracker_test",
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


def test_device_tracker_engine_distance_persistence_and_commands(tmp_path: Path) -> None:
    storage = tmp_path / "device_tracker.json"
    tracker = DeviceTracker(storage_path=storage, allow_network_geo=False)

    # Known two points ~1113m apart
    dist = haversine_meters(17.4400, 78.3489, 17.4500, 78.3489)
    assert 1050.0 < dist < 1180.0

    # Set laptop coordinates manually to simulate Windows GPS/IP resolution
    with tracker._lock:
        tracker._devices["windows-laptop"]["lat"] = 17.4400
        tracker._devices["windows-laptop"]["lon"] = 78.3489
        tracker._devices["windows-laptop"]["address"] = "Hyderabad, Telangana"

    # Queue ring command for iPhone before it checks in
    queued = tracker.queue_command("iphone-15-shannu", "ring", "Desk ping!")
    assert queued["status"] == "pending"

    checkin = tracker.checkin_device(
        {
            "device_id": "iphone-15-shannu",
            "name": "Shannu's iPhone 15",
            "platform": "ios",
            "lat": 17.4500,
            "lon": 78.3489,
            "accuracy_m": 12.0,
            "address": "HITEC City, Hyderabad",
            "battery_percent": 82,
            "is_charging": False,
        }
    )
    assert checkin["ok"] is True
    assert 1050.0 < checkin["distance_meters"] < 1180.0
    assert len(checkin["pending_commands"]) == 1
    assert checkin["pending_commands"][0]["id"] == queued["id"]

    # Ack command and confirm persistence on disk reload
    assert tracker.ack_command(queued["id"]) is True
    reloaded = DeviceTracker(storage_path=storage, allow_network_geo=False)
    reg = reloaded.get_registry()
    assert reg["primary_mobile"]["name"] == "Shannu's iPhone 15"
    assert reg["primary_mobile"]["battery_percent"] == 82
    assert len(reg["pending_commands"]) == 0
    assert "HITEC City" in reloaded.format_tracking_reply("iphone")


def test_device_tracking_api_auth_commands_and_chat_routes(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    lock_calls: list[str] = []
    svc.controller.lock_screen = lambda: (
        lock_calls.append("locked") or SimpleNamespace(success=True, message="Workstation locked.")
    )

    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    paired = client.post("/api/mobile/pairing", json={"lan_enabled": True, "save_to_env": True}).json()
    token = paired["token"]

    # Check in iPhone via LAN client with X-ULTRON-Token; verify 401 without token
    async def _check_remote_device_api() -> tuple[int, dict, dict]:
        transport = httpx.ASGITransport(app=app, client=("192.168.1.42", 55111))
        async with httpx.AsyncClient(transport=transport, base_url="http://192.168.1.10:8765") as remote:
            unauth = await remote.get("/api/devices/registry")
            checkin_resp = await remote.post(
                "/api/devices/checkin",
                headers={"X-ULTRON-Token": token},
                json={
                    "device_id": "iphone-15-shannu",
                    "name": "Shannu's iPhone 15",
                    "lat": 17.4450,
                    "lon": 78.3500,
                    "address": "Madhapur, Hyderabad",
                    "battery_percent": 77,
                    "is_charging": True,
                },
            )
            lock_resp = await remote.post(
                "/api/devices/command",
                headers={"X-ULTRON-Token": token},
                json={"target_device_id": "windows-laptop", "action": "lock_laptop"},
            )
            return unauth.status_code, checkin_resp.json(), lock_resp.json()

    unauth_code, checkin_json, lock_json = asyncio.run(_check_remote_device_api())
    assert unauth_code == 401
    assert checkin_json["ok"] is True
    assert checkin_json["device"]["address"] == "Madhapur, Hyderabad"
    assert lock_json["ok"] is True
    assert lock_calls == ["locked"]

    # Ring laptop beacon via REST endpoint
    svc.tts.enabled = True
    ring_laptop_resp = client.post("/api/devices/ring", json={"target_device_id": "windows-laptop"})
    assert ring_laptop_resp.status_code == 200
    assert ring_laptop_resp.json()["ok"] is True
    assert any("Locator beacon activated" in t for t in svc.tts.spoken_texts)

    # Chat commands on PC: "where is my phone" and "ring my iphone"
    track_chat = client.post("/api/chat", json={"message": "where is my phone", "source": "ui"})
    assert track_chat.status_code == 200
    assert "Madhapur, Hyderabad" in track_chat.json()["assistant"]["content"]

    ping_chat = client.post("/api/chat", json={"message": "ring my iphone", "source": "ui"})
    assert ping_chat.status_code == 200
    assert "Locator ping queued" in ping_chat.json()["assistant"]["content"]

    # Ack queued command cleanly
    pending_id = ping_chat.json()["command"]["id"]
    ack_resp = client.post(f"/api/devices/commands/{pending_id}/ack")
    assert ack_resp.status_code == 200
    assert ack_resp.json()["ok"] is True

    # Verify zero token leakage in registry & telemetry
    reg_dump = json.dumps(client.get("/api/devices/registry").json())
    tel_dump = json.dumps(client.get("/api/telemetry").json())
    assert token not in reg_dump
    assert token not in tel_dump
    svc.shutdown()


def test_ios_neural_voice_and_tracker_swift_integrity() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    tracker_mgr = ios_root / "UltronIOS" / "Services" / "DeviceTrackerManager.swift"
    assert tracker_mgr.exists()
    tracker_src = tracker_mgr.read_text(encoding="utf-8")
    assert "CLLocationManager" in tracker_src and "CLGeocoder" in tracker_src and "syncNow" in tracker_src

    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    assert "DeviceTrackerManager.swift" in pbx_src

    plist_src = (ios_root / "UltronIOS" / "Info.plist").read_text(encoding="utf-8")
    ET.fromstring(plist_src)
    assert "NSLocationWhenInUseUsageDescription" in plist_src

    client_src = (ios_root / "UltronIOS" / "Services" / "UltronClient.swift").read_text(encoding="utf-8")
    assert "gemini-2.5-flash-preview-tts" in client_src
    assert "wrapPcmAsWav" in client_src
    assert "/api/devices/checkin" in client_src and "/api/devices/ring" in client_src

    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "AVFileType.mp3" in voice_src
    assert "AVFileType.wav" in voice_src
    assert "isSiriOrDefaultFemaleVoice" in voice_src
    assert "activeVoiceSource" in voice_src

    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "import MapKit" in hud_src
    assert "DeviceTrackerSheetView" in hud_src
    assert "Test ULTRON Voice" in hud_src

    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        src = path.read_text(encoding="utf-8")
        assert src.count("{") == src.count("}"), f"Unbalanced braces in {path.name}"
