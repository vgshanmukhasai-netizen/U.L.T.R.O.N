"""Phase 10 tests: Live Neural Schema API, dynamic satellites, pulse broadcasting, privacy, and HUD navigation."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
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
        return "Neural circuits aligned, Shannu."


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
        cb_start = kwargs.get("on_playback_start")
        cb_done = kwargs.get("on_finish")
        if cb_start:
            cb_start()
        if cb_done:
            cb_done()

    def is_echo_of_tts(self, text: str) -> bool:
        return False

    def in_echo_cooldown(self, seconds: float = 0.9) -> bool:
        return False

    def has_interrupted_speech(self) -> bool:
        return False


def _make_service(tmp_path: Path, **setting_overrides) -> UltronService:
    settings = UltronSettings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        logs_dir=tmp_path / "logs",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_greet_on_boot=False,
        ultron_welcome_back_on_resume=False,
        **setting_overrides,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_test",
        fallback_path=tmp_path / "memory_fallback.json",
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
        instant_dataset=InstantDatasetEngine(cache_path=tmp_path / "learned_cache.json"),
        start_screen_watcher=False,
    )


def test_neural_schema_nodes_satellites_and_privacy(tmp_path: Path) -> None:
    secret_app_pw = "super_secret_gmail_pw_xyz"
    secret_ics_url = "https://calendar.google.com/calendar/ical/private_secret_987/basic.ics"
    secret_oauth_client = "GOCSPX-topsecret-oauth-client-999"

    svc = _make_service(
        tmp_path,
        gmail_address="shannu@example.com",
        gmail_app_password=secret_app_pw,
        google_calendar_ics_url=secret_ics_url,
        google_oauth_client_id="public-client-id.apps.googleusercontent.com",
        google_oauth_client_secret=secret_oauth_client,
    )
    svc.memory_store.add_fact("Prefers dark obsidian HUD themes")
    svc.action_predictor.record_action(
        action_key="open_vscode_workspace",
        title="Open VS Code Workspace",
        actions=[{"tool": "open_app", "args": {"target": "Visual Studio Code"}}],
        context_window="Windows Terminal",
    )
    svc.action_predictor.record_action(
        action_key="check_gmail_inbox",
        title="Check Gmail Inbox",
        actions=[{"tool": "check_gmail", "args": {}}],
        context_window="Visual Studio Code",
    )

    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    resp = client.get("/api/neural/schema")
    assert resp.status_code == 200
    payload = resp.json()

    node_ids = {n["id"] for n in payload["nodes"]}
    assert {
        "ultron_core",
        "voice_io",
        "screen_copilot",
        "google_workspace",
        "instant_dataset",
        "llm_brain",
        "memory_graph",
        "predictor",
        "action_agent",
        "security_gate",
        "os_control",
        "autonomous_tasks",
    }.issubset(node_ids)

    # Dynamic memory fact satellite linked to memory_graph
    mem_facts = [n for n in payload["nodes"] if n["layer"] == "memory_fact"]
    assert any("Prefers dark obsidian HUD themes" in n["metrics"]["fact"] for n in mem_facts)
    assert any(
        e["source"] == mem_facts[0]["id"] and e["target"] == "memory_graph"
        for e in payload["edges"]
    )

    # Dynamic prediction satellite linked from predictor
    pred_nodes = [n for n in payload["nodes"] if n["layer"] == "prediction"]
    assert len(pred_nodes) >= 1
    assert any(
        e["source"] == "predictor" and e["target"] == pred_nodes[0]["id"]
        for e in payload["edges"]
    )

    assert payload["summary"]["total_nodes"] == len(payload["nodes"])
    assert payload["summary"]["total_edges"] == len(payload["edges"])
    assert payload["summary"]["facts_count"] >= 1
    assert payload["summary"]["predictions_count"] >= 1

    # Strict secret redaction check across entire serialized JSON payload
    serialized = json.dumps(payload)
    assert secret_app_pw not in serialized
    assert secret_ics_url not in serialized
    assert secret_oauth_client not in serialized

    svc.shutdown()


def test_neural_pulse_endpoint_and_navigation_command(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    # 1. Explicit pulse emission via REST API
    pulse_resp = client.post(
        "/api/neural/pulse",
        json={
            "source": "memory_graph",
            "target": "llm_brain",
            "label": "Associative recall burst",
            "kind": "memory",
            "intensity": 1.3,
        },
    )
    assert pulse_resp.status_code == 200
    pulse_body = pulse_resp.json()
    assert pulse_body["ok"] is True
    assert pulse_body["pulse"]["source"] == "memory_graph"
    assert pulse_body["pulse"]["target"] == "llm_brain"

    schema_resp = client.get("/api/neural/schema")
    assert schema_resp.status_code == 200
    pulses = schema_resp.json()["pulses"]
    assert any(p["id"] == pulse_body["pulse"]["id"] for p in pulses)

    # 2. Brain command emits live neural pulses
    chat_res = svc.process_command("explain quantum computing briefly", source="chat")
    assert chat_res["ok"] is True
    schema_after_chat = svc.get_neural_schema_payload()
    assert any(
        p["source"] == "ultron_core" and p["target"] == "llm_brain"
        for p in schema_after_chat["pulses"]
    )

    # 3. Direct voice/chat HUD navigation command
    nav_res = svc.process_command("open neural schema", source="chat")
    assert nav_res["ok"] is True
    assert nav_res["assistant"]["content"] == "Opening the live Neural Schema map, Shannu."
    assert nav_res["assistant"]["badge"] == "HUD · NEURAL SCHEMA"

    svc.shutdown()
