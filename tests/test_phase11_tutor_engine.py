"""Phase 11 tests: Cache hygiene, ActionAgent placeholder guard, TutorEngine curriculum, skills, and Mastery Audit."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import mongomock
import pytest

from automation.windows_control import ActionResult
from config.settings import UltronSettings
from core.action_agent import ActionAgent
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.security import RiskLevel, SecurityGate
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _StubGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return "Curriculum absorbed cleanly, Shannu."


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


def _make_service(tmp_path: Path, cache_entries: list[dict[str, str]] | None = None) -> UltronService:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cache_path = data_dir / "learned_cache.json"
    if cache_entries is not None:
        cache_path.write_text(json.dumps(cache_entries, indent=2), encoding="utf-8")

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
        db_name="ultron_tutor_test",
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
        instant_dataset=InstantDatasetEngine(cache_path=cache_path),
        start_screen_watcher=False,
    )


def test_cache_hygiene_and_placeholder_guard(tmp_path: Path) -> None:
    cache_path = tmp_path / "learned_cache.json"
    poisoned = [
        {"q": "explain me about RAG", "a": "You're referring to Real-time Active Gesture!"},
        {"q": "play a song", "a": "(singing) Happy Birthday to you!"},
        {"q": "set a reminder today", "a": '[ULTRON_ACTION]schedule_task {"title": "<reminder title>"}[/ULTRON_ACTION]'},
        {"q": "system", "a": "CPU: 86.2% RAM: 87.0% Battery: 54.0%"},
        {"q": "tell me some gorgeous", "a": "I cannot create content that sexualizes children."},
        {"q": "heyy", "a": "Heyy back at ya, Shannu!"},
    ]
    cache_path.write_text(json.dumps(poisoned), encoding="utf-8")

    ds = InstantDatasetEngine(cache_path=cache_path)
    removed = ds.sanitize_cache()
    assert removed == 5
    assert ds.learned_count == 1
    assert ds.try_reply("explain me about RAG", warmup_state="dataset_only") is None
    assert ds.try_reply("play a song", warmup_state="dataset_only") is None
    assert ds.record_qa("what events today?", "According to our system's calendar, fake event.") is False

    # Placeholder rejection inside ActionAgent
    from automation.windows_control import WindowsController

    controller = WindowsController(security_gate=SecurityGate(require_high_approval=True), data_dir=tmp_path)
    agent = ActionAgent(controller=controller)
    bad_res = agent.execute_tool("schedule_task", {"title": "<reminder title>", "delay_minutes": 10})
    assert bad_res.success is False
    assert "placeholder" in bad_res.message.lower()


def test_tutor_curriculum_teaching_skills_and_audit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    svc = _make_service(
        tmp_path,
        cache_entries=[
            {"q": "explain me about RAG", "a": "Real-time Active Gesture!"},
            {"q": "heyy", "a": "Yo Shannu!"},
        ],
    )
    # 1. Poisoned entry sanitized on service startup & curriculum seeded into prompt
    assert svc.instant_dataset.learned_count == 1
    prompt_text = svc.brain._build_system_prompt(include_telemetry=False, include_tools=True)
    assert "Antigravity Master Curriculum" in prompt_text
    assert "High-Precision Execution Examples" in prompt_text

    # 2. Voice/chat direct tutoring persists new rule
    teach_res = svc.process_command("teach: Always open LeetCode in Chrome cleanly", source="chat")
    assert teach_res["ok"] is True
    assert teach_res["assistant"]["badge"] == "TUTOR · LESSON LEARNED"
    assert any("LeetCode" in l.rule for l in svc.tutor_engine.list_lessons())

    # 3. Taught skill execution ('study mode' -> open_url + open_app)
    monkeypatch.setattr(
        svc.controller,
        "open_url",
        lambda url, browser=None: ActionResult(
            handled=True,
            action_name="open_url",
            success=True,
            message=f"Opened {url} in {browser}",
            risk_level=RiskLevel.LOW,
        ),
    )
    monkeypatch.setattr(
        svc.controller,
        "open_app",
        lambda app_key: ActionResult(
            handled=True,
            action_name="open_app",
            success=True,
            message=f"Launched {app_key}",
            risk_level=RiskLevel.LOW,
        ),
    )
    skill_res = svc.process_command("study mode", source="chat")
    assert skill_res["ok"] is True
    assert "STUDY MODE" in skill_res["assistant"]["badge"]
    assert "codetantra.com" in skill_res["assistant"]["content"]
    assert "Visual Studio Code" in skill_res["assistant"]["content"]

    # 4. REST API & Mastery Audit
    app = create_app(service=svc, static_dir=tmp_path / "missing_dist")
    client = TestClient(app)

    status_resp = client.get("/api/tutor/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["summary"]["active_lessons"] >= 8
    assert status_data["summary"]["active_skills"] >= 4

    audit_resp = client.post("/api/tutor/audit")
    assert audit_resp.status_code == 200
    audit = audit_resp.json()["audit"]
    assert audit["score"] >= 85
    assert audit["grade"] in {"S", "A+", "A"}
    assert len(audit["domains"]) == 6

    add_skill_resp = client.post(
        "/api/tutor/skills",
        json={
            "name": "GitHub Focus",
            "triggers": ["open github focus"],
            "actions": [{"tool": "open_url", "args": {"url": "https://github.com", "browser": "chrome"}}],
            "spoken_reply": "GitHub Focus ready, Shannu.",
        },
    )
    assert add_skill_resp.status_code == 200
    new_skill_id = add_skill_resp.json()["skill"]["id"]

    run_resp = client.post(f"/api/tutor/skills/{new_skill_id}/run")
    assert run_resp.status_code == 200
    assert run_resp.json()["ok"] is True

    svc.shutdown()
