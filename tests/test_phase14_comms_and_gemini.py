"""Phase 14 tests: Gemini verification probe, CommsHub (WhatsApp & Call Logs), and On-Command Busy Screening."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, GeminiProvider, UltronBrain
from core.comms_hub import CommsHub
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
        return "Comms Hub ready, Shannu."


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
        db_name="ultron_comms_test",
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


def test_comms_hub_persistence_counts_busy_callback_and_delete(tmp_path: Path) -> None:
    storage = tmp_path / "comms_hub.json"
    hub = CommsHub(storage_path=storage)

    wa = hub.log_whatsapp("Rahul", "Hey bro reach by 9?", phone="+919876543210")
    call = hub.log_call("Mom", phone="+919988776655", status="missed", note="Rang twice")

    snap = hub.get_activity()
    assert snap["summary"]["unread_whatsapp"] == 1
    assert snap["summary"]["missed_calls"] == 1
    assert snap["summary"]["total_unread"] == 2
    assert len(snap["activities"]) == 2
    assert snap["activities"][0]["id"] == call["id"]

    # On-command busy callback (assisted mode without Twilio creds)
    cb = hub.trigger_busy_callback(caller="Mom", phone="+919988776655", operator_name="Shannu", send_twilio=False)
    assert cb["ok"] is True
    assert cb["mode"] == "iphone_assisted"
    assert "Shannu is busy right now" in cb["spoken_message"]
    assert cb["actions"]["tel_url"].startswith("tel://+919988776655")
    assert "wa.me/919988776655" in cb["actions"]["whatsapp_url"]
    assert cb["actions"]["sms_url"].startswith("sms:+919988776655")

    # Reload from disk and verify persistence + mark_read + delete
    reloaded = CommsHub(storage_path=storage)
    assert len(reloaded.get_activity()["activities"]) == 3
    after_read = reloaded.mark_read()
    assert after_read["summary"]["total_unread"] == 0
    assert reloaded.delete_entry(wa["id"]) is True
    assert len(reloaded.get_activity()["whatsapp_messages"]) == 0


def test_comms_api_routes_auth_whatsapp_bridge_and_chat(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    token = client.post("/api/mobile/pairing", json={"lan_enabled": True, "save_to_env": True}).json()["token"]

    # Relay endpoint also populates CommsHub
    relay_res = client.post(
        "/api/mobile/messages/ingest",
        json={"app": "whatsapp", "sender": "Karthik", "text": "Meeting moved to 10 AM"},
    )
    assert relay_res.status_code == 200

    async def _check_remote_comms() -> tuple[int, dict, dict]:
        transport = httpx.ASGITransport(app=app, client=("192.168.1.50", 51234))
        async with httpx.AsyncClient(transport=transport, base_url="http://192.168.1.10:8765") as remote:
            denied = await remote.get("/api/comms/activity")
            call_resp = await remote.post(
                "/api/comms/calls",
                headers={"X-ULTRON-Token": token},
                json={"caller": "Aditya", "phone": "+919000112233", "status": "missed", "note": "Urgent"},
            )
            cb_resp = await remote.post(
                "/api/comms/busy-callback",
                headers={"X-ULTRON-Token": token},
                json={"caller": "Aditya", "phone": "+919000112233", "send_twilio": False},
            )
            return denied.status_code, call_resp.json(), cb_resp.json()

    denied_code, call_json, cb_json = asyncio.run(_check_remote_comms())
    assert denied_code == 401
    assert call_json["ok"] is True
    assert cb_json["ok"] is True

    # Natural chat command: "show call logs"
    chat = client.post("/api/chat", json={"message": "show call logs", "source": "ui"})
    assert chat.status_code == 200
    assert "Aditya" in chat.json()["assistant"]["content"]
    assert "Karthik" in chat.json()["assistant"]["content"]

    # Zero token leakage
    act_dump = json.dumps(client.get("/api/comms/activity").json())
    tel_dump = json.dumps(client.get("/api/telemetry").json())
    assert token not in act_dump
    assert token not in tel_dump
    svc.shutdown()


def test_gemini_provider_verify_uses_generate_content_fallback() -> None:
    provider = GeminiProvider(api_key="AIza-test-key", model_name="gemini-2.5-flash")
    tried: list[str] = []

    class _FakeModels:
        def generate_content(self, model: str, contents, config=None):
            tried.append(model)
            if model == "gemini-2.5-flash":
                raise RuntimeError("404 NOT_FOUND: model not found")
            return SimpleNamespace(text="OK")

    provider._client = SimpleNamespace(models=_FakeModels())
    ok, selected, err = provider.verify_and_select_model()
    assert ok is True
    assert selected == "gemini-2.0-flash"
    assert err == ""
    assert tried == ["gemini-2.5-flash", "gemini-2.0-flash"]


def test_ios_comms_and_gemini_5g_fixes_integrity() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    comms_mgr = ios_root / "UltronIOS" / "Services" / "CommsActivityManager.swift"
    assert comms_mgr.exists()
    comms_src = comms_mgr.read_text(encoding="utf-8")
    assert "addCallLog" in comms_src and "buildBusyGreeting" in comms_src

    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    assert "CommsActivityManager.swift" in pbx_src

    client_src = (ios_root / "UltronIOS" / "Services" / "UltronClient.swift").read_text(encoding="utf-8")
    assert '"systemInstruction"' in client_src
    assert ":generateContent" in client_src
    assert "isPrivateLanUrl" in client_src
    assert "/api/comms/activity" in client_src

    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "pcOnline: Bool = false" in voice_src
    assert "if pcOnline && settings.usePcNeuralVoice" in voice_src
    assert "playBusyTone" in voice_src

    app_src = (ios_root / "UltronIOS" / "UltronIOSApp.swift").read_text(encoding="utf-8")
    assert "runOnCommandBusyScreening" in app_src
    assert "if pcOnline, let pcReply = await client.sendViaPC" in app_src

    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "CommsActivitySheetView" in hud_src
    assert "MANUAL ONLY" in hud_src

    intents_src = (ios_root / "UltronIOS" / "Intents" / "UltronAppIntents.swift").read_text(encoding="utf-8")
    assert "BusyCallScreenIntent" in intents_src and "LogCallToUltronIntent" in intents_src

    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        src = path.read_text(encoding="utf-8")
        assert src.count("{") == src.count("}"), f"Unbalanced braces in {path.name}"
