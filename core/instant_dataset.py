"""Instant local startup dataset & learned Q&A cache for sub-10ms ULTRON replies."""

from __future__ import annotations

from datetime import datetime
from difflib import SequenceMatcher
import json
import logging
from pathlib import Path
import random
import re
from threading import RLock
from typing import Any

from pydantic import BaseModel

_log = logging.getLogger("ultron.dataset")

_PUNCT_RE = re.compile(r"[^\w\s']+")
_WAKE_RE = re.compile(r"^\s*(?:hey\s+ultron|ultron)[,:\s]+", re.IGNORECASE)
_DISQUALIFYING_TECH_RE = re.compile(
    r"\b(code|python|react|javascript|typescript|bug|error|traceback|sql|api|docker|kubernetes|"
    r"explain|algorithm|compare|write a|generate|create a|fix|debug|refactor|summarize|translate|"
    r"open|close|kill|delete|remove|run|powershell|brightness|volume|wifi|bluetooth|folder|file|"
    r"start|launch|chrome|edge|browser|website|search|google|youtube|codetantra|code tantra|play|"
    r"type|click|help me|work on)\b",
    re.IGNORECASE,
)

_POISONED_ANSWER_RE = re.compile(
    r"(\[/?ULTRON_ACTION\]|i cannot create|i cannot generate|i cannot provide|"
    r"as an ai|language model|cpu:\s*\d|ram:\s*\d|battery:\s*\d|"
    r"according to our system's calendar|\(ringing sound\)|\(singing\)|"
    r"real-time active gesture|status of gemini)",
    re.IGNORECASE,
)

_NON_CACHEABLE_QUESTION_RE = re.compile(
    r"\b(shut\s*down|restart|reboot|alarm|reminder|event|events|calendar|gmail|email|inbox|"
    r"status|system|screen|play|song|music|sing|take over|wait|respond|today|tomorrow|"
    r"weather|time|date|birthday|neural|cisco|gemini|ollama|explain|how to|define|admin of)\b",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    stripped = _WAKE_RE.sub("", text.strip())
    lowered = _PUNCT_RE.sub(" ", stripped.lower())
    return re.sub(r"\s+", " ", lowered).strip()


class DatasetMatch(BaseModel):
    """Result returned when an input matches the instant dataset or learned cache."""

    reply: str
    intent_id: str
    source: str  # "startup_dataset" | "learned_cache"
    confidence: float


class InstantDatasetEngine:
    """Provides <10ms J.A.R.V.I.S.-style replies during startup warmup or LLM offline periods."""

    def __init__(
        self,
        dataset_path: Path | None = None,
        cache_path: Path | None = None,
        max_cache_entries: int = 200,
    ) -> None:
        base_dir = Path(__file__).resolve().parent.parent / "data"
        self._dataset_path = dataset_path or (base_dir / "jarvis_dataset.json")
        self._cache_path = cache_path or (base_dir / "learned_dataset_cache.json")
        self._max_cache_entries = max_cache_entries
        self._lock = RLock()
        self._intents: list[dict[str, Any]] = []
        self._learned_qa: list[dict[str, str]] = []
        self._last_choice: dict[str, int] = {}
        self._load_dataset()
        self._load_cache()

    def _load_dataset(self) -> None:
        if not self._dataset_path.exists():
            _log.warning("Instant dataset not found at %s", self._dataset_path)
            return
        try:
            raw = json.loads(self._dataset_path.read_text(encoding="utf-8"))
            intents = raw.get("intents", [])
            if isinstance(intents, list):
                self._intents = intents
                _log.info("Loaded %d instant dataset intents from %s", len(self._intents), self._dataset_path.name)
        except Exception as exc:
            _log.warning("Failed to load instant dataset: %s", exc)

    def _load_cache(self) -> None:
        if not self._cache_path.exists():
            return
        try:
            raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self._learned_qa = [
                    {"q": str(item.get("q", "")), "a": str(item.get("a", ""))}
                    for item in raw
                    if isinstance(item, dict) and item.get("q") and item.get("a")
                ]
        except Exception as exc:
            _log.warning("Failed to load learned Q&A cache: %s", exc)

    def _save_cache(self) -> None:
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_path.write_text(json.dumps(self._learned_qa[-self._max_cache_entries :], indent=2), encoding="utf-8")

    @property
    def intent_count(self) -> int:
        return len(self._intents)

    @property
    def learned_count(self) -> int:
        with self._lock:
            return len(self._learned_qa)

    @classmethod
    def is_clean_qa(cls, question: str, answer: str) -> bool:
        """Return True only if a Q&A pair is static, safe, and free of tool tags or stale telemetry."""
        q_norm = _normalize(question)
        clean_ans = (answer or "").strip()
        if not q_norm or len(re.findall(r"[a-z]", q_norm)) < 3 or len(q_norm) > 140:
            return False
        if _NON_CACHEABLE_QUESTION_RE.search(q_norm) or _DISQUALIFYING_TECH_RE.search(q_norm):
            return False
        if not clean_ans or len(clean_ans) > 550:
            return False
        if _POISONED_ANSWER_RE.search(clean_ans):
            return False
        return True

    def sanitize_cache(self) -> int:
        """Remove poisoned, dynamic, or action-tagged entries from learned Q&A cache."""
        with self._lock:
            before = len(self._learned_qa)
            self._learned_qa = [
                item
                for item in self._learned_qa
                if self.is_clean_qa(item.get("q", ""), item.get("a", ""))
            ]
            removed = before - len(self._learned_qa)
            if removed > 0:
                self._save_cache()
                _log.info("Sanitized %d poisoned/stale entries from learned_dataset_cache", removed)
            return removed

    @staticmethod
    def _format_template(template: str, context: dict[str, Any] | None = None) -> str:
        now = datetime.now()
        hour = now.hour
        period = "Good morning" if 5 <= hour < 12 else ("Good afternoon" if 12 <= hour < 17 else "Good evening")
        bday_display = (context or {}).get("birthday") or ""
        bday_reply = (
            f"Of course I remember, {((context or {}).get('admin_name') or 'Shannu')}! Your birthday is {bday_display} — I've got an exact 12:00 AM midnight wish locked in for you!"
            if bday_display
            else "You haven't told me your birthday yet! Just say 'my birthday is <month day>' and I'll lock it into memory and wish you right at 12:00 AM."
        )
        values = {
            "admin_name": "Shannu",
            "time_period": period,
            "current_time": now.strftime("%I:%M %p").lstrip("0"),
            "current_date": now.strftime("%B %d, %Y").replace(" 0", " "),
            "weekday": now.strftime("%A"),
            "birthday": bday_display or "not set yet",
            "birthday_reply": bday_reply,
            "cpu": "0",
            "ram": "0",
            "battery": "N/A",
            "personality_name": "ULTRON PRIME",
        }
        if context:
            for k, v in context.items():
                if v is not None:
                    values[k] = str(v)
        try:
            return template.format(**values)
        except Exception:
            return template

    def _pick_non_repeating(self, intent_id: str, responses: list[str]) -> str:
        if len(responses) == 1:
            return responses[0]
        with self._lock:
            prev_idx = self._last_choice.get(intent_id, -1)
            indices = [i for i in range(len(responses)) if i != prev_idx]
            idx = random.choice(indices)
            self._last_choice[intent_id] = idx
            return responses[idx]

    def try_reply(
        self,
        user_text: str,
        warmup_state: str = "gemini_ready",
        context: dict[str, Any] | None = None,
    ) -> DatasetMatch | None:
        """Return an instant dataset reply when appropriate.

        - Strict conversational/greeting/banter intents match immediately (even when Gemini is ready)
          unless the message contains disqualifying technical/action terms or > 7 words.
        - Broader dataset intents & learned Q&A cache engage automatically while `warmup_state`
          is `"warming"` or `"dataset_only"`.
        """
        norm = _normalize(user_text)
        if not norm:
            return None

        is_cold_or_offline = warmup_state in {"warming", "dataset_only"}
        words = norm.split()
        has_tech_terms = bool(_DISQUALIFYING_TECH_RE.search(norm))

        # Check learned Q&A cache first for exact / high-confidence matches
        cache_threshold = 0.80 if is_cold_or_offline else 0.96
        best_cached: tuple[float, dict[str, str]] | None = None
        if not has_tech_terms and not _NON_CACHEABLE_QUESTION_RE.search(norm):
            with self._lock:
                for item in self._learned_qa:
                    if not self.is_clean_qa(user_text, item.get("a", "")):
                        continue
                    q_norm = _normalize(item["q"])
                    if not q_norm:
                        continue
                    score = 1.0 if norm == q_norm else SequenceMatcher(None, norm, q_norm).ratio()
                    if score >= cache_threshold and (best_cached is None or score > best_cached[0]):
                        best_cached = (score, item)

        if best_cached is not None and best_cached[0] >= 0.88:
            return DatasetMatch(
                reply=best_cached[1]["a"],
                intent_id="learned_qa",
                source="learned_cache",
                confidence=round(best_cached[0], 3),
            )

        best_score = 0.0
        best_intent: dict[str, Any] | None = None

        for intent in self._intents:
            is_strict = bool(intent.get("strict", False))
            if not is_strict and not is_cold_or_offline and len(words) > 6:
                continue

            patterns = [str(p).strip().lower() for p in intent.get("patterns", []) if p]
            for pat in patterns:
                if norm == pat:
                    score = 1.0
                elif is_cold_or_offline and pat in norm and len(words) <= 8:
                    score = 0.88
                else:
                    score = SequenceMatcher(None, norm, pat).ratio()

                if score > best_score:
                    best_score = score
                    best_intent = intent

        # Require higher certainty when live LLM is already warm
        threshold = 0.72 if is_cold_or_offline else 0.90
        if best_intent is not None and best_score >= threshold:
            # Never hijack technical/coding/action requests even on fuzzy similarity
            if best_score < 0.98 and (has_tech_terms or len(words) > 8):
                best_intent = None
            elif best_cached is not None and best_cached[0] > best_score:
                return DatasetMatch(
                    reply=best_cached[1]["a"],
                    intent_id="learned_qa",
                    source="learned_cache",
                    confidence=round(best_cached[0], 3),
                )
            else:
                responses = [str(r) for r in best_intent.get("responses", []) if r]
                if responses:
                    intent_id = str(best_intent.get("id", "dataset"))
                    chosen = self._pick_non_repeating(intent_id, responses)
                    return DatasetMatch(
                        reply=self._format_template(chosen, context),
                        intent_id=intent_id,
                        source="startup_dataset",
                        confidence=round(best_score, 3),
                    )

        if best_cached is not None:
            return DatasetMatch(
                reply=best_cached[1]["a"],
                intent_id="learned_qa",
                source="learned_cache",
                confidence=round(best_cached[0], 3),
            )

        return None

    def record_qa(self, question: str, answer: str) -> bool:
        """Cache clean, non-transient Q&A turns from Gemini/Ollama for faster future startup."""
        q_norm = _normalize(question)
        clean_ans = answer.strip()
        if not self.is_clean_qa(question, clean_ans):
            return False
        with self._lock:
            for item in self._learned_qa:
                if _normalize(item["q"]) == q_norm:
                    item["a"] = clean_ans
                    self._save_cache()
                    return True
            self._learned_qa.append({"q": question.strip(), "a": clean_ans})
            if len(self._learned_qa) > self._max_cache_entries:
                self._learned_qa = self._learned_qa[-self._max_cache_entries :]
            self._save_cache()
            return True
