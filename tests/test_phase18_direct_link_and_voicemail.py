"""Phase 18 tests: Direct P2P LAN discovery, /ws/direct instant link, 0-reload live location & Voicemail Notes DB."""

import json
from pathlib import Path
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.comms_hub import CommsHub
from core.direct_link import DirectDiscoveryBeacon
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
        return "Direct link ready, Shannu."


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
        db_name="ultron_direct_test",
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


def test_direct_discovery_beacon_and_voicemail_db(tmp_path: Path) -> None:
    beacon = DirectDiscoveryBeacon(
        http_port=8765,
        discovery_port=8766,
        hostname_provider=lambda: "SHANNU-PC",
        lan_ip_provider=lambda: "192.168.1.44",
    )
    payload = beacon.build_announcement_payload()
    assert payload["service"] == "ultron-direct"
    assert payload["ip"] == "192.168.1.44"
    assert payload["port"] == 8765
    assert payload["ws_path"] == "/ws/direct"
    assert payload["ws_url"] == "ws://192.168.1.44:8765/ws/direct"
    assert "token" not in payload

    status = beacon.get_status(connected_peers=2)
    assert status["discovery_port"] == 8766
    assert status["connected_peers"] == 2

    # CommsHub persistent Voicemail Notes DB
    hub_path = tmp_path / "comms_hub.json"
    hub = CommsHub(storage_path=hub_path)
    vm = hub.save_voicemail_note(
        caller="Rohan",
        phone="+919811223344",
        note="Please call me back about the PCB prototype before 6 PM.",
        duration_seconds=12,
    )
    assert vm["kind"] == "voicemail"
    assert vm["status"] == "voicemail_note"

    reloaded = CommsHub(storage_path=hub_path)
    notes = reloaded.list_voicemail_notes()
    assert len(notes) == 1
    assert notes[0]["title"] == "Rohan"
    assert "PCB prototype" in notes[0]["body"]
    assert reloaded.get_activity(kind="voicemail")["summary"]["voicemail_count"] == 1
    assert reloaded.mark_read("voicemail")["summary"]["unread_voicemails"] == 0
    assert reloaded.delete_entry(vm["id"]) is True
    assert len(reloaded.list_voicemail_notes()) == 0


def test_direct_websocket_live_location_and_voicemail_rest(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    # /api/direct/info never leaks tokens
    token = client.post("/api/mobile/pairing", json={"lan_enabled": True, "save_to_env": True}).json()["token"]
    info = client.get("/api/direct/info").json()
    assert info["discovery_port"] == 8766
    assert token not in json.dumps(info)

    # REST voicemail save + MongoDB/Memory persistence
    vm_resp = client.post(
        "/api/comms/voicemails",
        json={
            "caller": "Ananya",
            "phone": "+919900112233",
            "note": "Running 15 minutes late for lab review.",
        },
    )
    assert vm_resp.status_code == 200
    assert vm_resp.json()["ok"] is True
    assert len(client.get("/api/comms/voicemails").json()["voicemails"]) == 1
    assert any("Ananya" in f for f in svc.memory_manager.get_profile().facts)

    # Chat command: "show voicemails"
    chat_vm = client.post("/api/chat", json={"message": "show voicemails", "source": "ui"})
    assert chat_vm.status_code == 200
    assert "Ananya" in chat_vm.json()["assistant"]["content"]
    assert "lab review" in chat_vm.json()["assistant"]["content"]

    # Direct persistent WebSocket /ws/direct
    with client.websocket_connect("/ws/direct") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "direct_hello"
        assert len(hello["voicemails"]) >= 1

        ws.send_json({"type": "ping", "ts": 12345.0})
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert pong["ts"] == 12345.0

        # Instant 0-reload live GPS push
        ws.send_json(
            {
                "type": "location_push",
                "device_id": "iphone-15-shannu",
                "name": "Shannu's iPhone 15",
                "lat": 17.4488,
                "lon": 78.3741,
                "accuracy_m": 8.0,
                "address": "HITEC City, Hyderabad",
                "battery_percent": 91,
                "is_charging": False,
            }
        )
        live = ws.receive_json()
        assert live["type"] == "device_live_update"
        assert live["registry"]["primary_mobile"]["address"] == "HITEC City, Hyderabad"
        assert live["registry"]["primary_mobile"]["battery_percent"] == 91

        # Instant caller voicemail note pushed straight over /ws/direct -> DB
        ws.send_json(
            {
                "type": "voicemail_note",
                "caller": "Vikram",
                "phone": "+919123456789",
                "note": "Urgent deployment question, ping me back.",
            }
        )
        saved_msg = ws.receive_json()
        assert saved_msg["type"] == "voicemail_saved"
        assert saved_msg["entry"]["title"] == "Vikram"

        ws.send_json({"type": "clipboard_push", "text": "Direct clipboard test"})
        clip_ack = ws.receive_json()
        assert clip_ack["type"] == "clipboard_ack"
        assert clip_ack["entry"]["text"] == "Direct clipboard test"

        ws.send_json({"type": "chat", "text": "show voicemails"})
        chat_reply = ws.receive_json()
        assert chat_reply["type"] == "chat_reply"
        assert "Vikram" in chat_reply["assistant"]["content"]

    assert len(svc.comms_hub.list_voicemail_notes()) == 2
    svc.shutdown()


def test_ios_phase18_direct_link_and_volume_voicemail_integrity() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    for path in [
        root / "core" / "direct_link.py",
        ios_root / "UltronIOS" / "Services" / "DirectLinkManager.swift",
        ios_root / "UltronIOS" / "Services" / "HardwareButtonTrigger.swift",
    ]:
        assert path.exists(), f"Missing Phase 18 file: {path}"
        assert path.read_text(encoding="utf-8").strip()

    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    assert "DirectLinkManager.swift" in pbx_src
    assert "HardwareButtonTrigger.swift" in pbx_src

    plist_src = (ios_root / "UltronIOS" / "Info.plist").read_text(encoding="utf-8")
    ET.fromstring(plist_src)
    assert "NSFaceIDUsageDescription" in plist_src
    assert "NSCameraUsageDescription" not in plist_src

    dl_src = (ios_root / "UltronIOS" / "Services" / "DirectLinkManager.swift").read_text(encoding="utf-8")
    assert "ULTRON_DISCOVER_V1" in dl_src
    assert "/ws/direct" in dl_src
    assert "sendLocationLive" in dl_src
    assert "sendVoicemailNote" in dl_src

    hw_src = (ios_root / "UltronIOS" / "Services" / "HardwareButtonTrigger.swift").read_text(encoding="utf-8")
    assert "outputVolume" in hw_src

    tracker_src = (ios_root / "UltronIOS" / "Services" / "DeviceTrackerManager.swift").read_text(encoding="utf-8")
    assert "startLiveTracking" in tracker_src and "applyDirectSnapshot" in tracker_src

    app_src = (ios_root / "UltronIOS" / "UltronIOSApp.swift").read_text(encoding="utf-8")
    assert "connectDirectLinkAndLiveLocation" in app_src
    assert "HardwareButtonTrigger" in app_src
    assert "addVoicemailNote" in app_src
    assert "saveVoicemailNoteToPC" in app_src

    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "PhotosPicker" not in hud_src
    assert "Auto-Discover PC" in hud_src
    assert "Volume Button Instant Voicemail Greeting" in hud_src
    assert 'tag("voicemail")' in hud_src

    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        src = path.read_text(encoding="utf-8")
        assert src.count("{") == src.count("}"), f"Unbalanced braces in {path.name}"
