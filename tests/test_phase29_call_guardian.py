"""Phase 29 tests: ULTRON Call Guardian, Cloud Receptionist TwiML Webhooks, VIP & Emergency Detection."""

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import mongomock

from cloud_core.server import create_cloud_app
from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.call_guardian import CallGuardianEngine, detect_emergency
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _OfflineGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return False

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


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
    event_bus = EventBus()
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_phase29_test",
        fallback_path=data_dir / "memory_fallback.json",
        client=mongomock.MongoClient(),
    )
    store.ensure_admin_profile("Shannu")
    mem_mgr = MemoryManager(store=store, event_bus=event_bus)
    brain = UltronBrain(
        settings=settings,
        event_bus=event_bus,
        gemini_provider=_OfflineGemini(),
        ollama_provider=_OfflineOllama(),
        memory_manager=mem_mgr,
    )
    dataset = InstantDatasetEngine(cache_path=data_dir / "learned_cache.json")
    return UltronService(
        settings=settings,
        brain=brain,
        memory_store=store,
        event_bus=event_bus,
        tts=_SilentTts(),
        instant_dataset=dataset,
        start_wake_listener=False,
        start_warmup=False,
    )


def test_call_guardian_engine_vip_emergency_and_twiml(tmp_path: Path) -> None:
    cg = CallGuardianEngine(storage_path=tmp_path / "cg.json")

    assert len(cg.get_state()["approaches"]) == 3

    # Emergency detection
    em = detect_emergency("There was an accident, heading to the hospital!")
    assert em["is_emergency"] is True
    assert em["urgency"] == "emergency"
    norm = detect_emergency("Just wanted to ask about tomorrow's notes.")
    assert norm["is_emergency"] is False
    assert norm["urgency"] == "normal"

    # VIP & custom greeting
    vip = cg.add_contact("Dr. Rao", phone="+919876543210", tier="vip", custom_greeting="Priority hello {caller}, alerting {owner} now!")
    g = cg.build_greeting(caller_name="Unknown", phone="+919876543210")
    assert g["tier"] == "vip"
    assert "Priority hello Dr. Rao" in g["greeting"]
    assert "Shannu" in g["greeting"]

    # Incoming call handling & callback resolution
    s_norm = cg.handle_incoming_call("Courier", "+15550001111", "Package arriving at 4pm.")
    assert s_norm["is_emergency"] is False
    assert s_norm["callback_status"] == "pending"
    assert s_norm["tier"] == "unknown"

    s_emerg = cg.handle_incoming_call("Rahul", "+15550002222", "Emergency! Stuck after a bike accident.")
    assert s_emerg["is_emergency"] is True
    assert s_emerg["callback_due"] == "Immediately"

    resolved = cg.resolve_callback(s_norm["id"], status="completed")
    assert resolved is not None and resolved["callback_status"] == "completed"
    assert cg.delete_contact(vip["id"]) is True

    # TwiML XML validity with special characters
    xml_in = cg.build_twiml_incoming(caller_name="A&B <Test>", phone="")
    root_in = ET.fromstring(xml_in)
    assert root_in.tag == "Response"
    assert root_in.find("Gather") is not None

    xml_ok = cg.build_twiml_confirmation(is_emergency=True)
    root_ok = ET.fromstring(xml_ok)
    assert root_ok.tag == "Response"
    assert "emergency alert" in (root_ok.find("Say").text or "").lower()


def test_desktop_call_guardian_api_webhooks_and_shortcuts(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc)
    client = TestClient(app)

    assert client.get("/api/call-guardian/state").status_code == 200
    assert client.post("/api/call-guardian/config", json={"forwarding_number": "+15551234567"}).status_code == 200

    r_cnt = client.post("/api/call-guardian/contacts", json={"name": "Priya", "phone": "+919999900001", "tier": "friend"})
    assert r_cnt.status_code == 200
    cnt_id = r_cnt.json()["contact"]["id"]

    r_sim = client.post(
        "/api/call-guardian/simulate",
        json={"caller_name": "Priya", "phone": "+919999900001", "transcript": "Hey, call me back when free!"},
    )
    assert r_sim.status_code == 200
    sess_id = r_sim.json()["session"]["id"]
    assert r_sim.json()["session"]["tier"] == "friend"

    # Desktop TwiML webhooks (form-urlencoded without python-multipart)
    r_in = client.post(
        "/api/call-guardian/webhook/incoming",
        content="From=%2B15551112222&CallerName=Alex",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r_in.status_code == 200
    assert "application/xml" in r_in.headers["content-type"]
    assert ET.fromstring(r_in.text).tag == "Response"

    r_ga = client.post(
        "/api/call-guardian/webhook/gather",
        content="From=%2B15551112222&CallerName=Alex&SpeechResult=Emergency+need+help+hospital",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r_ga.status_code == 200
    assert "emergency alert" in r_ga.text.lower()

    # Chat shortcuts
    assert client.post("/api/chat", json={"message": "open call guardian"}).json()["assistant"]["provider"] == "call_guardian"
    r_who = client.post("/api/chat", json={"message": "who called me"})
    assert r_who.status_code == 200
    assert "pending callback" in r_who.json()["assistant"]["content"].lower()

    assert client.post(f"/api/call-guardian/callbacks/{sess_id}/resolve", json={"status": "completed"}).status_code == 200
    assert client.delete(f"/api/call-guardian/contacts/{cnt_id}").status_code == 200

    svc.shutdown()


def test_cloud_core_telephony_webhooks(tmp_path: Path) -> None:
    cloud_app = create_cloud_app(storage_path=tmp_path / "cloud.json")
    client = TestClient(cloud_app)

    r_in = client.post(
        "/cloud/telephony/incoming",
        content="From=%2B15559998888&CallerName=Sam",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r_in.status_code == 200
    assert ET.fromstring(r_in.text).tag == "Response"

    r_ga = client.post(
        "/cloud/telephony/gather",
        json={"From": "+15559998888", "CallerName": "Sam", "SpeechResult": "Accident at main road, emergency!"},
    )
    assert r_ga.status_code == 200
    assert ET.fromstring(r_ga.text).tag == "Response"
    assert "emergency alert" in r_ga.text.lower()
    # Verify voicemail saved to shared memory
    mems = client.get("/cloud/memory?q=Sam").json()["items"]
    assert len(mems) >= 1 and "EMERGENCY" in mems[0]["content"]


def test_phase29_ui_static_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    page = (root / "ui" / "src" / "pages" / "CallGuardianPage.tsx").read_text(encoding="utf-8")
    for token in ("Call Guardian", "Cloud Receptionist", "VIP", "Emergency", "Callback", "glass-card"):
        assert token in page
    assert "bg-slate-" not in page
    assert "text-slate-" not in page

    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    assert "id: 'guardian'" in sidebar

    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "CallGuardianPage.tsx" in app_jsx
    assert "guardian_update" in app_jsx
