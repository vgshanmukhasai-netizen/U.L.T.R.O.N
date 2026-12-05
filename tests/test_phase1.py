"""Phase 1 verification suite for ULTRON Core Brain, SecurityGate, EventBus, and System Intel."""

from datetime import datetime
from pathlib import Path

from config.persona import build_greeting
from config.settings import UltronSettings
from core.brain import ChatMessage, UltronBrain
from core.events import Event, EventBus, EventType
from core.logger import get_audit_logger
from core.security import ActionRequest, RiskLevel, SecurityGate
from core.system_intel import format_telemetry_context, get_system_snapshot


class FakeGeminiProvider:
    def __init__(self, available: bool = True, reply: str = "Gemini online.", error: Exception | None = None) -> None:
        self.model_name = "gemini-2.5-flash"
        self._available = available
        self._reply = reply
        self._error = error
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def is_configured(self) -> bool:
        return self._available

    def is_available(self) -> bool:
        return self._available

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        self.calls.append((list(messages), system_prompt))
        if self._error is not None:
            raise self._error
        return self._reply


class FakeOllamaProvider:
    def __init__(
        self,
        available: bool = True,
        reply: str = "Ollama local response.",
        error: Exception | None = None,
    ) -> None:
        self.model_name = "llama3.2"
        self._available = available
        self._reply = reply
        self._error = error
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def list_models(self, timeout: float = 2.0) -> list[str]:
        return [self.model_name] if self._available else []

    def is_available(self) -> bool:
        return self._available

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        self.calls.append((list(messages), system_prompt))
        if self._error is not None:
            raise self._error
        return self._reply


def test_persona_greeting_times() -> None:
    morning = build_greeting(now=datetime(2026, 12, 4, 8, 30))
    afternoon = build_greeting(now=datetime(2026, 12, 4, 14, 15))
    evening = build_greeting(user_name="Shanmukh", now=datetime(2026, 12, 4, 20, 0))

    assert morning == "Online. Good morning. All systems operational. How may I assist you?"
    assert afternoon == "Online. Good afternoon. All systems operational. How may I assist you?"
    assert evening == "Online. Good evening, Shanmukh. All systems operational. How may I assist you?"


def test_event_bus_pub_sub_and_ring_buffer() -> None:
    bus = EventBus(max_history=3)
    received: list[Event] = []

    bus.subscribe(EventType.LOG, received.append)
    bus.emit(EventType.LOG, "test", {"msg": "first"})
    bus.emit(EventType.SYSTEM_STATUS, "test", {"state": "ok"})
    bus.emit(EventType.LOG, "test", {"msg": "second"})
    bus.emit(EventType.LOG, "test", {"msg": "third"})

    assert len(received) == 3
    assert [e.payload["msg"] for e in received] == ["first", "second", "third"]

    recent = bus.recent_events(limit=2)
    assert len(recent) == 2
    assert recent[0].payload["msg"] == "second"
    assert recent[1].payload["msg"] == "third"

    bus.unsubscribe(EventType.LOG, received.append)
    bus.emit(EventType.LOG, "test", {"msg": "fourth"})
    assert len(received) == 3


def test_security_gate_low_auto_approves() -> None:
    bus = EventBus()
    gate = SecurityGate(event_bus=bus)

    decision = gate.authorize(
        ActionRequest(
            action_name="read_stats",
            description="Read CPU telemetry",
            risk_level=RiskLevel.LOW,
            target="localhost",
        )
    )

    assert decision.approved is True
    assert "LOW risk" in decision.reason
    events = bus.recent_events(limit=5)
    assert [e.type for e in events] == [EventType.SECURITY_REQUEST, EventType.SECURITY_DECISION]


def test_security_gate_high_fails_closed_without_handler() -> None:
    gate = SecurityGate(approval_handler=None, require_high_approval=True)

    decision = gate.authorize(
        ActionRequest(
            action_name="wipe_folder",
            description="Delete directory",
            risk_level=RiskLevel.HIGH,
            target="D:\\temp",
        )
    )

    assert decision.approved is False
    assert "no approval handler" in decision.reason.lower()


def test_security_gate_high_approves_and_denies_with_handler_and_audits(tmp_path: Path) -> None:
    audit_logger = get_audit_logger(tmp_path)
    gate_allow = SecurityGate(approval_handler=lambda _req: True, audit_logger=audit_logger)
    gate_deny = SecurityGate(approval_handler=lambda _req: False, audit_logger=audit_logger)

    req = ActionRequest(
        action_name="install_package",
        description="Install new system package",
        risk_level=RiskLevel.HIGH,
        target="winget",
    )

    allowed = gate_allow.authorize(req)
    denied = gate_deny.authorize(req)

    assert allowed.approved is True
    assert denied.approved is False

    for handler in list(audit_logger.handlers):
        handler.flush()
        handler.close()
        audit_logger.removeHandler(handler)

    audit_log = (tmp_path / "security_audit.log").read_text(encoding="utf-8")
    assert "APPROVED | risk=HIGH | action=install_package" in audit_log
    assert "DENIED | risk=HIGH | action=install_package" in audit_log


def test_system_intel_snapshot() -> None:
    snapshot = get_system_snapshot()
    assert snapshot.cpu_cores >= 1
    assert 0.0 <= snapshot.cpu_percent <= 100.0
    assert snapshot.ram_total_gb > 0
    assert snapshot.disk_total_gb > 0

    summary = format_telemetry_context(snapshot)
    assert "CPU:" in summary
    assert "RAM:" in summary
    assert "Disk:" in summary


def test_brain_gemini_primary_success() -> None:
    settings = UltronSettings(gemini_api_key="test-key", ultron_primary_provider="gemini")
    gemini = FakeGeminiProvider(available=True, reply="All systems optimal.")
    ollama = FakeOllamaProvider(available=True, reply="Fallback reply.")
    brain = UltronBrain(settings=settings, gemini_provider=gemini, ollama_provider=ollama)

    response = brain.think("Report status.")

    assert response.provider == "gemini"
    assert response.model == "gemini-2.5-flash"
    assert response.text == "All systems optimal."
    assert response.fallback_used is False
    assert len(gemini.calls) == 1
    assert len(ollama.calls) == 0


def test_brain_gemini_error_falls_back_to_ollama() -> None:
    bus = EventBus()
    settings = UltronSettings(gemini_api_key="test-key", ultron_primary_provider="gemini")
    gemini = FakeGeminiProvider(available=True, error=RuntimeError("429 quota exceeded"))
    ollama = FakeOllamaProvider(available=True, reply="Local intelligence engaged.")
    brain = UltronBrain(
        settings=settings,
        event_bus=bus,
        gemini_provider=gemini,
        ollama_provider=ollama,
    )

    response = brain.think("Run diagnostic.")

    assert response.provider == "ollama"
    assert response.model == "llama3.2"
    assert response.text == "Local intelligence engaged."
    assert response.fallback_used is True

    switch_events = [e for e in bus.recent_events(10) if e.type == EventType.PROVIDER_SWITCH]
    assert len(switch_events) == 1
    assert switch_events[0].payload["from"] == "gemini"
    assert switch_events[0].payload["to"] == "ollama"


def test_brain_both_unavailable_graceful_offline_response() -> None:
    settings = UltronSettings(gemini_api_key="", ultron_primary_provider="gemini")
    gemini = FakeGeminiProvider(available=False)
    ollama = FakeOllamaProvider(available=False)
    brain = UltronBrain(settings=settings, gemini_provider=gemini, ollama_provider=ollama)

    response = brain.think("Hello Ultron")

    assert response.provider == "offline"
    assert response.model == "none"
    assert "GEMINI_API_KEY" in response.text
    assert "ollama serve" in response.text
    assert response.error is not None
    assert len(brain.history) == 0


def test_brain_history_tracking_and_clear() -> None:
    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_primary_provider="gemini",
        max_history_turns=2,
    )
    gemini = FakeGeminiProvider(available=True, reply="Acknowledged.")
    ollama = FakeOllamaProvider(available=False)
    brain = UltronBrain(settings=settings, gemini_provider=gemini, ollama_provider=ollama)

    brain.think("Turn 1")
    brain.think("Turn 2")
    brain.think("Turn 3")

    assert len(brain.history) == 4  # 2 turns * 2 messages
    assert brain.history[0].content == "Turn 2"
    assert len(gemini.calls[-1][0]) == 5  # 4 prior + 1 current user turn

    brain.clear_history()
    assert brain.history == []
