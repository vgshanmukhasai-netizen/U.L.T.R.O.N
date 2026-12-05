"""High-level memory extraction, recall, and event notification manager."""

import re

from core.events import EventBus, EventType
from memory.mongo_store import MemoryStatus, MongoMemoryStore, UserProfile

_NAME_PATTERNS = [
    re.compile(r"\bmy name is\s+([A-Za-z][A-Za-z0-9 _'-]{1,35})", re.IGNORECASE),
    re.compile(r"\bcall me\s+([A-Za-z][A-Za-z0-9 _'-]{1,35})", re.IGNORECASE),
]

_FACT_PATTERNS = [
    re.compile(r"\bremember(?: that)?\s+(.+)", re.IGNORECASE),
    re.compile(r"\bdon'?t forget(?: that)?\s+(.+)", re.IGNORECASE),
]

_PREF_PATTERNS = [
    re.compile(r"\bmy favorite\s+([a-z0-9 _-]{2,25})\s+is\s+(.+)", re.IGNORECASE),
    re.compile(r"\bi prefer\s+(.+)", re.IGNORECASE),
]

_FORGET_PATTERN = re.compile(r"\bforget(?: about)?\s+(.+)", re.IGNORECASE)


def _trim_clause(text: str) -> str:
    cleaned = text.strip().rstrip(".!?")
    return " ".join(cleaned.split())


class MemoryManager:
    """Extracts personal facts/preferences from speech and queries MongoDB memory."""

    def __init__(
        self,
        store: MongoMemoryStore,
        event_bus: EventBus | None = None,
    ) -> None:
        self.store = store
        self._event_bus = event_bus

    def _emit_update(self, summary: str) -> None:
        if self._event_bus is not None:
            status = self.store.get_status()
            self._event_bus.emit(
                EventType.MEMORY_UPDATE,
                "memory",
                {
                    "summary": summary,
                    "backend": status.backend,
                    "facts_count": status.facts_count,
                },
            )

    def extract_and_store(self, user_text: str) -> list[str]:
        """Inspect user input for personal cues and persist them automatically."""
        text = user_text.strip()
        if not text:
            return []

        updates: list[str] = []

        forget_match = _FORGET_PATTERN.search(text)
        if forget_match:
            keyword = _trim_clause(forget_match.group(1))
            removed = self.store.remove_fact(keyword)
            if removed > 0:
                msg = f"Removed {removed} memory item(s) matching '{keyword}'."
                updates.append(msg)
                self._emit_update(msg)
            return updates

        for pattern in _NAME_PATTERNS:
            match = pattern.search(text)
            if match:
                raw_name = _trim_clause(match.group(1))
                # Stop at common conjunctions like "and ..."
                name = re.split(r"\s+(?:and|i'm|i am)\b", raw_name, maxsplit=1, flags=re.IGNORECASE)[0].strip()
                if name:
                    self.store.set_operator_name(name)
                    msg = f"Operator identity recorded: {name}."
                    updates.append(msg)
                    self._emit_update(msg)
                    break

        pref_matched = False
        for pattern in _PREF_PATTERNS:
            match = pattern.search(text)
            if match:
                pref_matched = True
                if match.lastindex == 2:
                    key = _trim_clause(match.group(1))
                    val = _trim_clause(match.group(2))
                    self.store.set_preference(key, val)
                    fact = f"Favorite {key} is {val}"
                    self.store.add_fact(fact)
                    msg = f"Preference stored: {key} = {val}."
                    updates.append(msg)
                    self._emit_update(msg)
                else:
                    pref = _trim_clause(match.group(1))
                    self.store.set_preference("preference", pref)
                    self.store.add_fact(f"Prefers {pref}")
                    msg = f"Preference stored: {pref}."
                    updates.append(msg)
                    self._emit_update(msg)
                break

        if not pref_matched:
            for pattern in _FACT_PATTERNS:
                match = pattern.search(text)
                if match:
                    fact = _trim_clause(match.group(1))
                    if fact:
                        self.store.add_fact(fact)
                        msg = f"Memory stored: {fact}."
                        updates.append(msg)
                        self._emit_update(msg)
                    break

        return updates

    def get_profile(self) -> UserProfile:
        return self.store.get_profile()

    def get_status(self) -> MemoryStatus:
        return self.store.get_status()

    def describe_memories(self) -> str:
        profile = self.store.get_profile()
        status = self.store.get_status()
        lines = [
            f"Operator: {profile.operator_name}",
            f"Storage: {status.backend.upper()} ({status.database})",
        ]
        if profile.preferences:
            lines.append("Preferences:")
            for key, val in profile.preferences.items():
                lines.append(f"- {key}: {val}")
        if profile.facts:
            lines.append("Remembered Facts:")
            for fact in profile.facts:
                lines.append(f"- {fact}")
        else:
            lines.append("Remembered Facts: None recorded yet.")
        return "\n".join(lines)
