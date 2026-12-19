"""Phase 23 tests: ULTRON Humanizer, Mood-Adaptive Prosody, Natural Speech & Emotional Intelligence."""

from datetime import datetime
import json
from pathlib import Path

from config.persona import build_human_greeting
from config.settings import UltronSettings
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.humanizer import detect_mood, humanize_for_speech, humanize_kb_answer, humanize_reply
from core.personal_kb import PersonalKnowledgeBase
from core.tutor_engine import TutorEngine
from voice.tts import clean_text_for_speech


class _StiffGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return (
            "Certainly! As an AI language model, in order to prevent deadlock you break Circular Wait. "
            "```python\nprint('keep_me')\n```\n"
            "I hope this helps! Feel free to ask if you have any more questions!"
        )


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


def test_detect_mood_and_human_greeting():
    assert detect_mood("I am so stressed about my exam tomorrow")["mood"] == "stressed"
    assert detect_mood("I am exhausted and sleepy")["mood"] == "tired"
    assert detect_mood("Yes! It finally worked!")["mood"] == "excited"
    assert detect_mood("haha bro enti scene?")["mood"] == "playful"
    assert detect_mood("Debug this SQL query")["mood"] == "focused"
    assert detect_mood("hello", now=datetime(2026, 12, 19, 2, 0))["mood"] == "late_night"
    assert detect_mood("hello", now=datetime(2026, 12, 19, 14, 0))["mood"] == "neutral"

    assert detect_mood("I feel stressed")["tts_rate"] == "-6%"
    assert detect_mood("It worked!")["tts_rate"] == "-1%"

    late_greet = build_human_greeting("Shannu", now=datetime(2026, 12, 19, 1, 30))
    assert "Shannu" in late_greet
    assert "Still up" in late_greet


def test_humanize_reply_and_natural_tts_speech():
    raw = (
        "Certainly! As an AI language model, in order to avoid bugs, "
        "do not hesitate to test:\n```python\nx = 1\n```\n"
        "I hope this helps!"
    )
    out = humanize_reply(raw)
    assert "As an AI" not in out
    assert "Certainly" not in out
    assert "I hope this helps" not in out
    assert "To avoid bugs" in out or "to avoid bugs" in out.lower()
    assert "```python\nx = 1\n```" in out

    lead = humanize_kb_answer("Take it step by step.", mood="stressed", admin_name="Shannu")
    assert "breath" in lead.lower()
    assert "Shannu" in lead

    spoken = clean_text_for_speech("Binary Search is O(log n) vs MergeSort O(n log n), e.g. A -> B. See https://example.com")
    assert "order log n" in spoken
    assert "order n log n" in spoken
    assert "versus" in spoken
    assert "for example" in spoken
    assert " to " in spoken
    assert "https://" not in spoken
    assert "the link on screen" in spoken

    # Preserve existing humanize_for_speech direct behavior
    assert "order 1" in humanize_for_speech("Lookup is O(1)")


def test_brain_injects_mood_and_humanizes_output(tmp_path: Path):
    settings = UltronSettings(base_dir=tmp_path, data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
    brain = UltronBrain(
        settings=settings,
        event_bus=EventBus(),
        gemini_provider=_StiffGemini(),
        ollama_provider=_OfflineOllama(),
    )
    prompt = brain._build_system_prompt(include_telemetry=False, include_tools=False, user_query="I'm stressed about deadlock")
    assert "STRESSED/OVERWHELMED" in prompt

    resp = brain.think("I'm stressed about deadlock", record_history=False)
    assert resp.provider == "gemini"
    assert "Certainly!" not in resp.text
    assert "As an AI language model" not in resp.text
    assert "I hope this helps" not in resp.text
    assert "print('keep_me')" in resp.text


def test_humanized_kb_curriculum_and_dataset(tmp_path: Path):
    root = Path(__file__).resolve().parent.parent
    kb = PersonalKnowledgeBase(storage_path=tmp_path / "kb.json")
    summary = kb.get_summary()
    assert summary["total"] >= 72
    assert summary["categories"].get("human", 0) >= 10
    assert "Em ledhu" in (kb.match_best("Enti scene ultron?") or {}).get("answer", "")

    te = TutorEngine(curriculum_path=tmp_path / "curriculum.json")
    lessons = te.list_lessons()
    assert len(lessons) >= 11
    assert any(l.id == "antigravity-humanize-11" for l in lessons)

    ds = json.loads((root / "data" / "jarvis_dataset.json").read_text(encoding="utf-8"))
    intent_ids = {item["id"] for item in ds["intents"]}
    assert len(ds["intents"]) >= 30
    for expected in ("celebrate_win", "late_night_grind", "exam_nerves", "telugu_banter", "wish_me_luck", "coding_frustration"):
        assert expected in intent_ids
