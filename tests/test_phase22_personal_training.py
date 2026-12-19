"""Phase 22 tests: PersonalKnowledgeBase (62+ probable Q&A), Brain RAG injection, offline Q&A & Tutor Studio trainer."""

from pathlib import Path

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.personal_kb import PersonalKnowledgeBase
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


def _make_offline_service(tmp_path: Path) -> UltronService:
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
        db_name="ultron_personal_training_test",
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
        gemini_provider=_OfflineGemini(),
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


def test_personal_kb_volume_categories_and_retrieval(tmp_path: Path):
    kb = PersonalKnowledgeBase(storage_path=tmp_path / "shannu_personal_kb.json")
    summary = kb.get_summary()
    assert summary["total"] >= 60
    for cat in ("personal", "projects", "cse_core", "ai_cloud_sec", "ultron_mastery", "general"):
        assert summary["categories"].get(cat, 0) >= 6

    # Probable personal / project / CSE / AI / Security queries
    assert "KL University Hyderabad" in (kb.match_best("Tell me about Shanmukh Varanasi's qualifications") or {}).get("answer", "")
    assert "33 public repositories" in (kb.match_best("What is on Shannu's GitHub?") or {}).get("answer", "")
    assert "Coffman" in (kb.match_best("What is deadlock and coffman conditions?") or {}).get("answer", "")
    assert "Atomicity" in (kb.match_best("Explain ACID properties in DBMS") or {}).get("answer", "")
    assert "Retrieval-Augmented Generation" in (kb.match_best("What is RAG?") or {}).get("answer", "")
    assert "parameterized queries" in (kb.match_best("How do you prevent SQL injection?") or {}).get("answer", "")
    assert "ReplayKit" in (kb.match_best("How do I mirror my iPhone screen in ULTRON?") or {}).get("answer", "")

    rag = kb.format_rag_context("Explain TCP vs UDP", top_k=2)
    assert "Verified Personal & Technical Knowledge Base" in rag
    assert "SYN/SYN-ACK/ACK" in rag


def test_offline_probable_qa_brain_rag_and_rest_api(tmp_path: Path):
    svc = _make_offline_service(tmp_path)

    # 1. Curriculum auto-upgraded to 10 master lessons including Shannu personal profile
    lessons = svc.tutor_engine.list_lessons()
    assert len(lessons) >= 10
    assert any(l.id == "antigravity-personal-8" for l in lessons)

    # 2. Brain system prompt injects Personal KB RAG context dynamically
    prompt_text = svc.brain._build_system_prompt(
        include_telemetry=False,
        include_tools=False,
        user_query="Explain ACID properties in DBMS",
    )
    assert "Verified Personal & Technical Knowledge Base for Shannu" in prompt_text
    assert "Atomicity" in prompt_text

    # 3. Offline ULTRON still answers probable technical/personal questions accurately
    res = svc.process_command("What is Deadlock in OS?", source="text")
    assert res["ok"] is True
    assert res["assistant"]["provider"] == "personal_kb"
    assert "Coffman" in res["assistant"]["content"]

    # 4. Direct chat training command adds persistent Q&A
    trained = svc.process_command(
        "train ultron: Q: What is Shannu's favorite IDE? | A: Antigravity IDE and VS Code",
        source="text",
    )
    assert trained["ok"] is True
    assert trained["assistant"]["badge"] == "TRAINED · PERSONAL KB"

    recalled = svc.process_command("What is Shannu's favorite IDE?", source="text")
    assert "Antigravity IDE" in recalled["assistant"]["content"]

    # 5. REST endpoints for Tutor Personal Q&A
    app = create_app(svc, static_dir=tmp_path / "missing_dist")
    with TestClient(app) as client:
        kb_list = client.get("/api/tutor/kb?category=personal").json()
        assert kb_list["summary"]["total"] >= 63
        assert len(kb_list["entries"]) >= 10

        added = client.post(
            "/api/tutor/kb",
            json={
                "question": "What hackathon theme am I targeting?",
                "answer": "Autonomous Multi-Agent Cloud Systems.",
                "category": "custom",
            },
        ).json()
        assert added["ok"] is True
        entry_id = added["entry"]["id"]

        tested = client.post(
            "/api/tutor/kb/test",
            json={"question": "What hackathon theme am I targeting?"},
        ).json()
        assert tested["ok"] is True
        assert "Autonomous Multi-Agent" in tested["best"]["answer"]

        deleted = client.delete(f"/api/tutor/kb/{entry_id}").json()
        assert deleted["ok"] is True

    svc.shutdown()


def test_phase22_tutor_ui_integrates_personal_kb():
    root = Path(__file__).resolve().parent.parent
    tutor_jsx = (root / "ui" / "src" / "pages" / "TutorPage.jsx").read_text(encoding="utf-8")
    assert "Personal Q&amp;A Mastery Trainer" in tutor_jsx
    assert "/api/tutor/kb/test" in tutor_jsx
    assert "glass-card" in tutor_jsx
    assert "bg-slate-" not in tutor_jsx
