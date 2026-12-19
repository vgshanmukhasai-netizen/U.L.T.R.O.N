"""Phase 28 tests: Standalone ULTRON Cloud Core, Option C Hybrid Intelligence, Continuity & Swift Client."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import mongomock

from cloud_core.server import create_cloud_app
from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.cloud_sync import CloudCoreBridge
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
        db_name="ultron_phase28_test",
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


def test_standalone_cloud_core_auth_chat_memory_continuity_and_apns(tmp_path: Path) -> None:
    cloud_app = create_cloud_app(storage_path=tmp_path / "cloud_core.json")
    client = TestClient(cloud_app)

    r_health = client.get("/cloud/health")
    assert r_health.status_code == 200
    assert r_health.json()["service"] == "ultron_cloud_core"
    assert len(r_health.json()["roadmap"]) == 10

    # Short-lived bearer token auth
    r_tok = client.post("/cloud/auth/token", json={"device_id": "iphone-15", "role": "mobile", "ttl_seconds": 3600})
    assert r_tok.status_code == 200
    token = r_tok.json()["token"]
    assert "mobile_actions" in r_tok.json()["scopes"]

    # Invalid bearer rejected
    r_bad = client.post("/cloud/chat", json={"message": "hi"}, headers={"Authorization": "Bearer invalid.token"})
    assert r_bad.status_code == 401

    # Shared memory CRUD
    r_mem = client.post(
        "/cloud/memory",
        json={"content": "Shannu is building ULTRON Cloud Core", "category": "project", "source_device": "iphone-15"},
    )
    assert r_mem.status_code == 200
    mem_id = r_mem.json()["item"]["id"]
    assert len(client.get("/cloud/memory?q=Cloud").json()["items"]) == 1

    # Independent iPhone chat (no laptop required, zero API keys on phone)
    r_chat = client.post(
        "/cloud/chat",
        json={"device_id": "iphone-15", "role": "mobile", "message": "What am I building?"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_chat.status_code == 200
    assert r_chat.json()["pc_required"] is False
    assert "Cloud Core" in r_chat.json()["reply"]

    assert client.delete(f"/cloud/memory/{mem_id}").status_code == 200

    # Continuity handoff iPhone -> Windows PC
    r_hof = client.post(
        "/cloud/continuity/handoff",
        json={
            "from_device": "iphone-15",
            "to_device": "windows-pc",
            "topic": "new AI project",
            "summary": "Discussed vLLM deployment and Qdrant memory.",
        },
    )
    assert r_hof.status_code == 200
    hof_id = r_hof.json()["handoff"]["id"]

    r_pend = client.get("/cloud/continuity/pending?device_id=windows-pc")
    assert r_pend.status_code == 200
    assert "Welcome back" in r_pend.json()["welcome_banner"]
    assert "new AI project" in r_pend.json()["welcome_banner"]

    r_ack = client.post(f"/cloud/continuity/handoff/{hof_id}/ack")
    assert r_ack.status_code == 200
    assert r_ack.json()["handoff"]["status"] == "acknowledged"

    # Device heartbeat & APNs push queue
    assert client.post("/cloud/devices/heartbeat", json={"device_id": "iphone-15", "role": "mobile", "battery_percent": 82}).status_code == 200
    assert len(client.get("/cloud/devices").json()["devices"]) == 1
    assert client.post("/cloud/notifications/register", json={"device_id": "iphone-15", "apns_token": "abc123"}).status_code == 200
    r_push = client.post("/cloud/notifications/send", json={"device_id": "iphone-15", "title": "Summary Ready", "body": "Your research brief is synced."})
    assert r_push.status_code == 200
    assert r_push.json()["notification"]["apns_token_present"] is True


def test_option_c_hybrid_router_and_desktop_api(tmp_path: Path) -> None:
    bridge = CloudCoreBridge(storage_path=tmp_path / "bridge.json")
    assert bridge.decide_hybrid_route(internet_available=False, laptop_online=False)["target"] == "local_coreml"
    assert bridge.decide_hybrid_route(internet_available=True, laptop_online=False, task_type="general")["target"] == "cloud_mobile"
    assert bridge.decide_hybrid_route(internet_available=True, laptop_online=True, task_type="coding")["target"] == "desktop_local"
    assert bridge.decide_hybrid_route(internet_available=True, laptop_online=False, task_type="heavy_research")["target"] == "cloud_agents"
    assert bridge.decide_hybrid_route(internet_available=True, laptop_online=True, task_type="camera_vision")["target"] == "hybrid_vision"

    svc = _make_service(tmp_path)
    app = create_app(service=svc)
    client = TestClient(app)

    assert client.get("/api/cloud/state").status_code == 200
    assert client.post("/api/cloud/config", json={"vllm_model": "meta-llama/Llama-3.1-8B-Instruct"}).status_code == 200
    assert client.post("/api/cloud/health").status_code == 200
    assert client.post("/api/cloud/route-preview", json={"internet_available": True, "laptop_online": False, "task_type": "general"}).json()["target"] == "cloud_mobile"
    assert client.post("/api/cloud/memory/sync", json={"content": "Shared insight", "category": "research"}).status_code == 200
    assert client.post("/api/cloud/notify-mobile", json={"title": "Brief Done", "body": "Open ULTRON"}).status_code == 200

    # Chat shortcuts
    assert client.post("/api/chat", json={"message": "open cloud"}).json()["assistant"]["provider"] == "cloud_core"
    r_hof_cmd = client.post("/api/chat", json={"message": "remember this conversation and continue on my laptop"})
    assert r_hof_cmd.status_code == 200
    assert r_hof_cmd.json()["assistant"]["badge"] == "CONTINUITY · SYNCED"

    r_chk = client.post("/api/chat", json={"message": "check handoffs"})
    assert r_chk.status_code == 200
    assert "Welcome back" in r_chk.json()["assistant"]["content"]

    svc.shutdown()


def test_phase28_deploy_swift_and_ui_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    for rel in ("cloud_core/Dockerfile", "cloud_core/docker-compose.yml", "cloud_core/requirements.txt"):
        assert (root / rel).exists(), f"Missing {rel}"

    swift_client = (root / "ios" / "UltronIOS" / "Services" / "CloudCoreClient.swift").read_text(encoding="utf-8")
    assert swift_client.count("{") == swift_client.count("}")
    assert "CoreML" in swift_client
    assert "sendContinuityHandoff" in swift_client
    assert "x-goog-api-key" not in swift_client

    page = (root / "ui" / "src" / "pages" / "CloudCorePage.tsx").read_text(encoding="utf-8")
    for token in ("ULTRON CLOUD CORE", "vLLM", "Core ML", "Continuity", "PostgreSQL", "Qdrant", "glass-card"):
        assert token in page
    assert "bg-slate-" not in page
    assert "text-slate-" not in page

    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    assert "id: 'cloud'" in sidebar

    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "CloudCorePage.tsx" in app_jsx
    assert "cloud_update" in app_jsx
