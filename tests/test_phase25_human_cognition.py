"""Phase 25 tests: Humanized Cognitive OS, 3 Operating Modes, 5-Type Memory & Social Intelligence."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.human_cognition import HumanCognitionEngine, match_operating_mode_command
from core.humanizer import build_proactive_opener, detect_formality, detect_mood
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
        db_name="ultron_phase25_test",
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


def test_enriched_humanizer_signals_and_helpers() -> None:
    sarc = detect_mood("Oh great, another bug right before demo")
    assert sarc["mood"] == "sarcastic"
    assert sarc["sarcasm_detected"] is True
    assert sarc["emotional_weight"] >= 0.5

    sad = detect_mood("I'm feeling down and lonely today")
    assert sad["mood"] == "sad"
    assert sad["emotional_weight"] >= 0.8
    assert sad["tts_rate"] == "-7%"

    joke = detect_mood("Tell me a joke bro")
    assert joke["is_joke"] is True

    inc = detect_mood("Wait what about...")
    assert inc["is_incomplete"] is True

    quiet = detect_mood("be quiet")
    assert quiet["quiet_requested"] is True

    te = detect_mood("macha enti scene?")
    assert te["language_hint"] == "te"
    hi = detect_mood("kaise ho yaar")
    assert hi["language_hint"] == "hi"

    assert detect_formality("Dear Professor, kindly schedule a meeting.") == "formal"
    assert detect_formality("yo bro wanna hang out btw?") == "casual"
    assert detect_formality("Checking status of the report.") == "semi_formal"

    opener = build_proactive_opener("professional", "morning", pending_tasks=2, admin_name="Shannu")
    assert "Shannu" in opener
    assert "2 tasks" in opener


def test_human_cognition_engine_all_pillars(tmp_path: Path) -> None:
    eng = HumanCognitionEngine(storage_path=tmp_path / "human_cognition.json")

    # Modes
    assert eng.get_mode()["id"] == "personal"
    assert match_operating_mode_command("switch to professional mode") == "professional"
    assert match_operating_mode_command("autonomous mode") == "autonomous"
    assert match_operating_mode_command("hello there") is None
    assert eng.set_mode("professional")["id"] == "professional"

    # Comm & speaking speed
    eng.update_comm_settings(speaking_speed="slow", language="te")
    assert eng.adjust_tts_rate("-4%") == "-14%"
    eng.update_comm_settings(speaking_speed="fast", language="auto")
    assert eng.adjust_tts_rate("-4%") == "+4%"

    # 5-type memory & auto episodic on high emotion
    eng.record_interaction("I am so stressed about this compiler error", "Take a breath, let's fix it.", active_window="VS Code")
    state = eng.get_state()
    assert state["memory"]["counts"]["short_term"] == 1
    assert any("stressed" in e["emotion"] for e in state["memory"]["episodic"])
    assert state["digital_twin"]["total_interactions"] == 1

    kg = eng.add_graph_triple("Shannu", "loves", "Systems Engineering")
    assert any(x["id"] == kg["id"] for x in eng.query_graph("systems"))
    assert eng.delete_memory_item("graph", kg["id"]) is True

    ep = eng.add_episodic_memory("Shipped Phase 25", emotion="excited", importance=0.95)
    assert eng.delete_memory_item("episodic", ep["id"]) is True

    pr = eng.add_procedural_skill("Deploy App", "deploy release ship", ["Build", "Test", "Verify"])
    assert pr["name"] == "Deploy App"

    # Social intelligence & privacy boundary isolation
    eng.add_contact("Rahul", relation="friend", style="casual", privacy_level="public")
    eng.set_active_speaker("Rahul")
    assert eng.get_active_privacy_level() == "public"
    guest_prompt = eng.format_prompt_context("Tell me about KL University")
    assert "PRIVACY BOUNDARY" in guest_prompt
    assert "KL University Hyderabad" not in guest_prompt

    eng.set_active_speaker("Shannu")
    assert eng.get_active_privacy_level() == "owner"
    owner_prompt = eng.format_prompt_context("Tell me about KL University")
    assert "KL University Hyderabad" in owner_prompt

    draft = eng.draft_message("Dr. Rao", "requesting lab extension until Friday", formality="formal")
    assert "Dear Dr. Rao" in draft["draft"]

    msum = eng.summarize_meeting("Shannu: We agreed to ship v2 Friday.\nRahul: Will update docs by tomorrow.")
    assert "Shannu" in msum["participants"]
    assert len(msum["decisions"]) >= 1
    assert len(msum["action_items"]) >= 1

    # Independent planning & self-reflection
    plan = eng.analyze_and_plan("Build secure IoT gateway")
    assert len(plan["subtasks"]) >= 3
    assert len(plan["options"]) >= 2
    assert len(plan["clarifying_questions"]) >= 1

    before_ok = next(p["success_count"] for p in eng.get_state()["memory"]["procedural"] if p["name"] == "Deploy App")
    eng.reflect_on_outcome("Deploy App release", "Passed all tests cleanly", success=True)
    after_ok = next(p["success_count"] for p in eng.get_state()["memory"]["procedural"] if p["name"] == "Deploy App")
    assert after_ok == before_ok + 1

    # Daily habits, diagnostics, dream mode, curiosity & consent-gated senses
    assert eng.get_current_habit(now=datetime(2026, 12, 19, 8, 30))["slot"] == "morning"
    hab = eng.run_daily_habit("evening")
    assert hab["slot"] == "evening"

    diag = eng.run_self_diagnostics()
    assert 0 <= diag["health_score"] <= 100

    dream = eng.run_dream_mode()
    assert "Dream consolidation" in dream["insight"]

    cur = eng.add_curiosity_topic("Zero-Knowledge Proofs", run_now=True)
    assert cur["authorized"] is True
    assert len(cur["finding"]) > 0

    blocked = eng.analyze_sense("familiar_person")
    assert blocked["ok"] is False and blocked["blocked"] is True


def test_phase25_api_endpoints_and_chat_shortcuts(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc)
    client = TestClient(app)

    assert client.get("/api/cognition/state").status_code == 200
    assert client.post("/api/cognition/mode", json={"mode": "autonomous"}).json()["mode"]["id"] == "autonomous"
    assert client.post("/api/cognition/quiet", json={"enabled": True}).json()["quiet_mode"] is True
    assert client.post("/api/cognition/quiet", json={"enabled": False}).json()["quiet_mode"] is False

    r_ep = client.post("/api/cognition/memory/episodic", json={"event": "Won hackathon", "emotion": "excited"})
    assert r_ep.status_code == 200
    r_kg = client.post("/api/cognition/memory/graph", json={"subject": "ULTRON", "relation": "runs_on", "object": "Windows 11"})
    assert r_kg.status_code == 200
    r_pr = client.post("/api/cognition/memory/procedural", json={"name": "Audit", "trigger": "audit", "steps": ["Scan", "Fix"]})
    assert r_pr.status_code == 200

    assert client.post("/api/cognition/contacts", json={"name": "Prof. Sharma", "relation": "professor", "style": "formal", "privacy_level": "public"}).status_code == 200
    assert client.post("/api/cognition/draft-message", json={"recipient": "Prof. Sharma", "intent": "submitting report"}).status_code == 200
    assert client.post("/api/cognition/summarize-meeting", json={"transcript": "Shannu: Agreed on architecture.\nBot: Will run tests."}).status_code == 200
    assert client.post("/api/cognition/plan", json={"goal": "Launch portfolio"}).status_code == 200
    assert client.post("/api/cognition/reflect", json={"title": "Launch portfolio", "outcome": "Live and fast", "success": True}).status_code == 200
    assert client.post("/api/cognition/habit/run", json={"slot": "morning"}).status_code == 200
    assert client.post("/api/cognition/diagnostics").status_code == 200
    assert client.post("/api/cognition/dream").status_code == 200
    assert client.post("/api/cognition/curiosity", json={"topic": "Quantum Cryptography"}).status_code == 200

    # Chat shortcuts
    r_mode_cmd = client.post("/api/chat", json={"message": "switch to professional mode"})
    assert r_mode_cmd.status_code == 200
    assert svc.cognition.get_mode()["id"] == "professional"

    r_dream_cmd = client.post("/api/chat", json={"message": "run dream mode"})
    assert r_dream_cmd.status_code == 200
    assert r_dream_cmd.json()["assistant"]["badge"] == "DREAM MODE"

    r_diag_cmd = client.post("/api/chat", json={"message": "run self diagnostics"})
    assert r_diag_cmd.status_code == 200
    assert r_diag_cmd.json()["assistant"]["badge"] == "SELF-DIAGNOSTICS"

    r_quiet_cmd = client.post("/api/chat", json={"message": "be quiet"})
    assert r_quiet_cmd.status_code == 200
    assert svc.cognition.quiet_mode is True

    svc.shutdown()


def test_phase25_ui_static_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    mind = (root / "ui" / "src" / "pages" / "HumanMindPage.jsx").read_text(encoding="utf-8")
    for token in ("PERSONAL MODE", "PROFESSIONAL MODE", "AUTONOMOUS MODE", "Dream Mode", "Curiosity", "Self-Diagnostics", "glass-card"):
        assert token in mind
    assert "bg-slate-" not in mind
    assert "text-slate-" not in mind

    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    assert "id: 'mind'" in sidebar
    assert "ULTRON Mind" in sidebar

    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "HumanMindPage" in app_jsx
    assert "cognition_update" in app_jsx
    assert "operatingMode" in app_jsx
