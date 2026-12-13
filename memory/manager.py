"""High-level memory extraction, recall, birthday parsing, and event notification manager."""

from datetime import datetime
import re

from core.events import EventBus, EventType
from memory.mongo_store import MemoryStatus, MongoMemoryStore, UserProfile

_NAME_PATTERNS = [
    re.compile(r"\bmy name is\s+([A-Za-z][A-Za-z0-9 _'-]{1,35})", re.IGNORECASE),
    re.compile(r"\bcall me\s+([A-Za-z][A-Za-z0-9 _'-]{1,35})", re.IGNORECASE),
]

_BDAY_PATTERNS = [
    re.compile(r"\bmy\s+(?:birthday|bday|b'day|date of birth|dob)\s+is(?:\s+on)?\s+(.+)", re.IGNORECASE),
    re.compile(r"\bi\s+was\s+born\s+on\s+(.+)", re.IGNORECASE),
    re.compile(r"\bremember\s+my\s+(?:birthday|bday|b'day)(?:\s+is)?(?:\s+on)?\s+(.+)", re.IGNORECASE),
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

_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def parse_birthday(raw: str) -> tuple[str, str] | None:
    """Parse flexible birthday string into ('MM-DD', 'Month Day') e.g. ('05-14', 'May 14')."""
    cleaned = re.sub(r"(\d+)(?:st|nd|rd|th)\b", r"\1", raw.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\band\s+wish\b.*$", "", cleaned, flags=re.IGNORECASE).strip(" .!?,")

    # YYYY-MM-DD
    iso_m = re.search(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b", cleaned)
    if iso_m:
        m, d = int(iso_m.group(2)), int(iso_m.group(3))
        if 1 <= m <= 12 and 1 <= d <= 31:
            dt = datetime(2000, m, d)
            return dt.strftime("%m-%d"), dt.strftime("%B %d").replace(" 0", " ")

    # DD-MM-YYYY or DD/MM/YYYY or MM/DD
    slash_m = re.search(r"\b(\d{1,2})[-/](\d{1,2})(?:[-/](\d{2,4}))?\b", cleaned)
    if slash_m:
        a, b = int(slash_m.group(1)), int(slash_m.group(2))
        m, d = (b, a) if a > 12 else (a, b)
        if 1 <= m <= 12 and 1 <= d <= 31:
            dt = datetime(2000, m, d)
            return dt.strftime("%m-%d"), dt.strftime("%B %d").replace(" 0", " ")

    # "14 May" or "May 14"
    d_mon = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)\b", cleaned)
    if d_mon and d_mon.group(2).lower() in _MONTH_MAP:
        d, m = int(d_mon.group(1)), _MONTH_MAP[d_mon.group(2).lower()]
        if 1 <= d <= 31:
            dt = datetime(2000, m, d)
            return dt.strftime("%m-%d"), dt.strftime("%B %d").replace(" 0", " ")

    mon_d = re.search(r"\b([A-Za-z]+)\s+(\d{1,2})\b", cleaned)
    if mon_d and mon_d.group(1).lower() in _MONTH_MAP:
        m, d = _MONTH_MAP[mon_d.group(1).lower()], int(mon_d.group(2))
        if 1 <= d <= 31:
            dt = datetime(2000, m, d)
            return dt.strftime("%m-%d"), dt.strftime("%B %d").replace(" 0", " ")

    return None


def _trim_clause(text: str) -> str:
    cleaned = text.strip().rstrip(".!?")
    return " ".join(cleaned.split())


class MemoryManager:
    """Extracts personal facts/preferences/birthday from speech and queries MongoDB memory."""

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

    def get_birthday(self) -> tuple[str, str] | None:
        profile = self.store.get_profile()
        mm_dd = profile.preferences.get("birthday", "").strip()
        if not mm_dd:
            return None
        display = profile.preferences.get("birthday_display", "").strip() or mm_dd
        return mm_dd, display

    def extract_and_store(self, user_text: str) -> list[str]:
        """Inspect user input for personal cues, birthday, and preferences and persist them."""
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
                name = re.split(r"\s+(?:and|i'm|i am)\b", raw_name, maxsplit=1, flags=re.IGNORECASE)[0].strip()
                if name:
                    self.store.set_operator_name(name)
                    msg = f"Operator identity recorded: {name}."
                    updates.append(msg)
                    self._emit_update(msg)
                    break

        bday_matched = False
        for pattern in _BDAY_PATTERNS:
            match = pattern.search(text)
            if match:
                parsed = parse_birthday(match.group(1))
                if parsed is not None:
                    mm_dd, pretty = parsed
                    bday_matched = True
                    profile = self.store.get_profile()
                    self.store.set_preference("birthday", mm_dd)
                    self.store.set_preference("birthday_display", pretty)
                    self.store.add_fact(f"{profile.operator_name}'s birthday is {pretty} ({mm_dd}).")
                    msg = f"Birthday locked in: {pretty} ({mm_dd}). I'll wish you right at 12:00 AM!"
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

        if not pref_matched and not bday_matched:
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
            f"Admin: {profile.operator_name}",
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
