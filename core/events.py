"""In-process pub/sub event bus for native ULTRON components and HUD updates."""

from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timezone
from enum import Enum
import logging
from threading import RLock
from typing import Any

from pydantic import BaseModel, Field

_log = logging.getLogger("ultron.events")


class EventType(str, Enum):
    SYSTEM_STATUS = "system_status"
    LOG = "log"
    BRAIN_THINKING = "brain_thinking"
    BRAIN_RESPONSE = "brain_response"
    PROVIDER_SWITCH = "provider_switch"
    SECURITY_REQUEST = "security_request"
    SECURITY_DECISION = "security_decision"
    TELEMETRY = "telemetry"
    VOICE_STATE = "voice_state"
    VOICE_LEVEL = "voice_level"
    MEMORY_UPDATE = "memory_update"
    ACTION_EXECUTED = "action_executed"


class Event(BaseModel):
    """Structured event emitted across ULTRON modules."""

    type: EventType
    source: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


EventCallback = Callable[[Event], None]


class EventBus:
    """Thread-safe in-process publish/subscribe bus with bounded event history."""

    def __init__(self, max_history: int = 200) -> None:
        self._lock = RLock()
        self._subscribers: dict[EventType, list[EventCallback]] = defaultdict(list)
        self._history: deque[Event] = deque(maxlen=max_history)

    def subscribe(self, event_type: EventType, callback: EventCallback) -> None:
        with self._lock:
            if callback not in self._subscribers[event_type]:
                self._subscribers[event_type].append(callback)

    def unsubscribe(self, event_type: EventType, callback: EventCallback) -> None:
        with self._lock:
            listeners = self._subscribers.get(event_type)
            if listeners and callback in listeners:
                listeners.remove(callback)

    def emit(
        self,
        event_type: EventType,
        source: str,
        payload: dict[str, Any] | None = None,
    ) -> Event:
        event = Event(type=event_type, source=source, payload=payload or {})
        with self._lock:
            self._history.append(event)
            callbacks = list(self._subscribers.get(event_type, ()))

        for callback in callbacks:
            try:
                callback(event)
            except Exception as exc:  # pragma: no cover - defensive isolation
                _log.warning("Event subscriber failed for %s: %s", event_type.value, exc)

        return event

    def recent_events(self, limit: int = 20) -> list[Event]:
        if limit <= 0:
            return []
        with self._lock:
            items = list(self._history)
        return items[-limit:]
