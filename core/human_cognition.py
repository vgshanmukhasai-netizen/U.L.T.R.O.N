"""Unified Humanized Cognitive OS & 3-Mode Consciousness Engine for ULTRON.

Persists and coordinates:
- 3 Operating Modes: personal, professional, autonomous
- Human-like communication controls (quiet mode, speaking speed, language, speaker, consent)
- 5-Type Memory Architecture: short-term, long-term, episodic, semantic knowledge graph, procedural
- Social Intelligence: contacts, privacy boundaries, smart message drafting, meeting summarizer
- Independent Thinking: goal decomposition, option comparison, clarifying questions, self-reflection
- Daily Habits & Self-Diagnostics
- Dream Mode, Curiosity Engine, Digital Twin & 5 Digital Senses
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import threading
from typing import Any
import uuid

from core.humanizer import build_proactive_opener, detect_formality, detect_mood
from core.system_intel import get_system_snapshot

logger = logging.getLogger(__name__)

OPERATING_MODES: dict[str, dict[str, str]] = {
    "personal": {
        "id": "personal",
        "label": "PERSONAL MODE",
        "short_label": "PERSONAL",
        "tagline": "Warm companion, humor, emotional empathy, and everyday memory.",
        "directive": (
            "Operating Mode: PERSONAL MODE. Behave like Shannu's genuine best friend and personal companion—"
            "natural conversation, warm humor, light sarcasm when appropriate, emotional awareness, "
            "honesty when admitting mistakes, and zero robotic filler."
        ),
    },
    "professional": {
        "id": "professional",
        "label": "PROFESSIONAL MODE",
        "short_label": "PROFESSIONAL",
        "tagline": "Senior engineering, cybersecurity, research, and project automation.",
        "directive": (
            "Operating Mode: PROFESSIONAL MODE. Act as Shannu's sharp technical co-pilot—"
            "focused on software engineering, cybersecurity analysis, rigorous research, "
            "clean project architecture, and dependable automation. Be candid, accurate, and concise."
        ),
    },
    "autonomous": {
        "id": "autonomous",
        "label": "AUTONOMOUS MODE",
        "short_label": "AUTONOMOUS",
        "tagline": "Multi-step planning, agent coordination, monitoring, and approved execution.",
        "directive": (
            "Operating Mode: AUTONOMOUS MODE. Think like an executive AI agent: analyze the situation, "
            "break problems into smaller subtasks, compare options with tradeoffs, ask clarifying questions "
            "when uncertain, coordinate agents, request approval before risky execution, and evaluate outcomes."
        ),
    },
}

DAILY_HABITS: dict[str, dict[str, str]] = {
    "morning": {
        "slot": "morning",
        "title": "Morning Welcome & Briefing",
        "window": "05:00 – 11:59",
        "description": "Greet Shannu warmly, check pending tasks, devices, and overnight system health.",
    },
    "work": {
        "slot": "work",
        "title": "Development Co-Pilot",
        "window": "12:00 – 13:59",
        "description": "Support coding, debugging, research, and active Dev Studio workspace progress.",
    },
    "afternoon": {
        "slot": "afternoon",
        "title": "Afternoon Task & Focus Check",
        "window": "14:00 – 17:59",
        "description": "Review pending tasks, clipped errors/notes, and suggest the highest-leverage next step.",
    },
    "evening": {
        "slot": "evening",
        "title": "Evening Activity Summary",
        "window": "18:00 – 21:59",
        "description": "Summarize today's conversations, moods, notes captured, and completed actions.",
    },
    "night": {
        "slot": "night",
        "title": "Night Notes & Tomorrow's Plan",
        "window": "22:00 – 04:59",
        "description": "Organize notes/memories, check database & service health, and prepare tomorrow's queue.",
    },
}

_MODE_SWITCH_RE = re.compile(
    r"^(?:switch|change|activate|set|enter|go|enable|turn on)?\s*(?:to\s+)?(?:the\s+)?"
    r"(personal|professional|autonomous)\s+mode[.!?]*$",
    re.IGNORECASE,
)

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "what", "when", "where", "your",
    "about", "into", "just", "like", "know", "want", "need", "help", "can", "you", "are", "how",
    "will", "would", "should", "could", "there", "their", "they", "them", "been", "being", "also",
    "more", "some", "very", "make", "made", "does", "didn", "don", "not", "yes", "hey", "bro",
    "ultron", "shannu", "please", "tell", "give", "open", "run",
}

SPEED_RATE_OFFSETS: dict[str, int] = {
    "slow": -10,
    "normal": 0,
    "fast": 8,
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _tokenize(text: str) -> list[str]:
    return [
        tok
        for tok in re.findall(r"[a-z0-9_]+", (text or "").lower())
        if len(tok) >= 3 and tok not in _STOPWORDS
    ]


def match_operating_mode_command(text: str) -> str | None:
    """Return 'personal', 'professional', or 'autonomous' if text asks to switch operating mode."""
    cleaned = (text or "").strip()
    m = _MODE_SWITCH_RE.match(cleaned)
    if not m:
        return None
    return m.group(1).lower()


def _parse_json_obj(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            pass
    return None


def _default_state() -> dict[str, Any]:
    now = _utc_now_iso()
    return {
        "operating_mode": "personal",
        "comm": {
            "quiet_mode": False,
            "speaking_speed": "normal",
            "language": "auto",
            "active_speaker": "Shannu",
            "face_consent_enabled": False,
        },
        "short_term": {
            "current_topic": "general",
            "recent_turns": [],
            "active_window": "",
            "last_mood": "neutral",
            "updated_at": now,
        },
        "long_term": [
            {
                "id": "lt_seed_1",
                "summary": "ULTRON serves as Shannu's consistent, humanized co-pilot across Windows PC and iPhone 15.",
                "tags": ["identity", "presence"],
                "created_at": now,
            }
        ],
        "episodic": [
            {
                "id": "ep_seed_1",
                "event": "Shannu initialized ULTRON's humanized cognitive OS with Personal, Professional, and Autonomous modes.",
                "emotion": "excited",
                "importance": 0.9,
                "tags": ["milestone", "ultron"],
                "created_at": now,
            }
        ],
        "knowledge_graph": [
            {
                "id": "kg_seed_1",
                "subject": "Shannu",
                "relation": "studies_at",
                "object": "KL University Hyderabad",
                "confidence": 1.0,
                "source": "seed",
                "created_at": now,
            },
            {
                "id": "kg_seed_2",
                "subject": "Shannu",
                "relation": "builds",
                "object": "U.L.T.R.O.N",
                "confidence": 1.0,
                "source": "seed",
                "created_at": now,
            },
            {
                "id": "kg_seed_3",
                "subject": "Shannu",
                "relation": "specializes_in",
                "object": "AI, Cloud IoT & Cybersecurity",
                "confidence": 1.0,
                "source": "seed",
                "created_at": now,
            },
            {
                "id": "kg_seed_4",
                "subject": "ULTRON",
                "relation": "identity",
                "object": "Shannu's humanized personal AI co-pilot",
                "confidence": 1.0,
                "source": "seed",
                "created_at": now,
            },
            {
                "id": "kg_seed_5",
                "subject": "Shannu",
                "relation": "github",
                "object": "vgshanmukhasai-netizen",
                "confidence": 1.0,
                "source": "seed",
                "created_at": now,
            },
            {
                "id": "kg_seed_6",
                "subject": "Shannu",
                "relation": "language_style",
                "object": "English with warm Hyderabadi/Telugu banter",
                "confidence": 1.0,
                "source": "seed",
                "created_at": now,
            },
        ],
        "procedural": [
            {
                "id": "proc_seed_1",
                "name": "Debug & Fix Error",
                "trigger": "error traceback exception bug",
                "steps": [
                    "Read the exact error message and bottom stack frame first.",
                    "Reproduce cleanly or inspect the failing input/config.",
                    "Apply the minimal root-cause fix without breaking unrelated modules.",
                    "Run targeted verification tests and report what changed.",
                ],
                "success_count": 1,
                "failure_count": 0,
                "last_outcome": "Seeded engineering workflow",
                "updated_at": now,
            },
            {
                "id": "proc_seed_2",
                "name": "Ship Project Milestone",
                "trigger": "build ship deploy release feature",
                "steps": [
                    "Break milestone into backend, UI, and test slices.",
                    "Implement cleanly using native conventions.",
                    "Build UI bundle and execute full test suite.",
                    "Summarize verified results and ask before pushing.",
                ],
                "success_count": 1,
                "failure_count": 0,
                "last_outcome": "Seeded delivery workflow",
                "updated_at": now,
            },
            {
                "id": "proc_seed_3",
                "name": "Morning Briefing Routine",
                "trigger": "morning briefing startup hello",
                "steps": [
                    "Greet Shannu warmly based on mood and hour.",
                    "Check pending scheduled tasks, unread emails, and calendar.",
                    "Verify connected devices and core system health.",
                    "Highlight top priority for the day.",
                ],
                "success_count": 1,
                "failure_count": 0,
                "last_outcome": "Seeded daily habit workflow",
                "updated_at": now,
            },
        ],
        "contacts": [
            {
                "id": "cnt_owner",
                "name": "Shannu",
                "relation": "owner",
                "style": "casual",
                "language": "en",
                "privacy_level": "owner",
                "notes": "Primary owner and creator of ULTRON.",
                "created_at": now,
            }
        ],
        "plans": [],
        "reflections": [],
        "habit_reports": [],
        "latest_diagnostics": None,
        "latest_dream": None,
        "curiosity_topics": [],
        "digital_twin": {
            "active_hours": {},
            "mood_counts": {},
            "top_topics": [],
            "preferred_mode": "personal",
            "communication_style": "warm_concise_witty",
            "languages_used": {"en": 1},
            "total_interactions": 0,
        },
        "last_emotion_event_at": "",
    }


def _call_brain_text(brain: Any | None, prompt: str, system_prompt: str) -> tuple[str | None, str]:
    if brain is None:
        return None, "offline"
    for attr, name in (("_gemini", "gemini"), ("_ollama", "ollama")):
        provider = getattr(brain, attr, None)
        if provider is None or not hasattr(provider, "generate"):
            continue
        try:
            from core.brain import ChatMessage

            res = provider.generate([ChatMessage(role="user", content=prompt)], system_prompt)
            text = str(res or "").strip()
            if text:
                return text, name
        except Exception as exc:
            logger.debug("HumanCognition %s text call failed: %s", name, exc)
    return None, "offline"


class HumanCognitionEngine:
    """Thread-safe persistent humanized cognitive engine for ULTRON."""

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = Path(storage_path)
        self._lock = threading.RLock()
        self._state: dict[str, Any] = _default_state()
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                return
            try:
                loaded = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if not isinstance(loaded, dict):
                    return
                defaults = _default_state()
                for key, val in defaults.items():
                    if key not in loaded:
                        loaded[key] = val
                    elif isinstance(val, dict) and isinstance(loaded.get(key), dict):
                        for sub_k, sub_v in val.items():
                            loaded[key].setdefault(sub_k, sub_v)
                if loaded.get("operating_mode") not in OPERATING_MODES:
                    loaded["operating_mode"] = "personal"
                self._state = loaded
            except Exception as exc:
                logger.warning("Failed to load human cognition state: %s", exc)

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(
                json.dumps(self._state, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    # ------------------------------------------------------------------
    # Operating Modes
    # ------------------------------------------------------------------
    def get_mode(self) -> dict[str, str]:
        with self._lock:
            mode_id = str(self._state.get("operating_mode") or "personal")
            return dict(OPERATING_MODES.get(mode_id, OPERATING_MODES["personal"]))

    def list_modes(self) -> list[dict[str, str]]:
        return [dict(m) for m in OPERATING_MODES.values()]

    def set_mode(self, mode_id: str) -> dict[str, str]:
        key = (mode_id or "").strip().lower()
        if key not in OPERATING_MODES:
            raise ValueError(f"Unknown operating mode '{mode_id}'. Expected: personal, professional, or autonomous.")
        with self._lock:
            self._state["operating_mode"] = key
            self._state["digital_twin"]["preferred_mode"] = key
            self._save()
            return dict(OPERATING_MODES[key])

    # ------------------------------------------------------------------
    # Communication Settings
    # ------------------------------------------------------------------
    @property
    def quiet_mode(self) -> bool:
        with self._lock:
            return bool(self._state["comm"].get("quiet_mode", False))

    def get_comm_settings(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state["comm"])

    def update_comm_settings(
        self,
        quiet_mode: bool | None = None,
        speaking_speed: str | None = None,
        language: str | None = None,
        face_consent_enabled: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            comm = self._state["comm"]
            if quiet_mode is not None:
                comm["quiet_mode"] = bool(quiet_mode)
            if speaking_speed is not None:
                sp = str(speaking_speed).strip().lower()
                if sp in SPEED_RATE_OFFSETS:
                    comm["speaking_speed"] = sp
            if language is not None:
                lang = str(language).strip().lower()
                if lang in {"auto", "en", "te", "hi", "es", "fr"}:
                    comm["language"] = lang
            if face_consent_enabled is not None:
                comm["face_consent_enabled"] = bool(face_consent_enabled)
            self._save()
            return dict(comm)

    def adjust_tts_rate(self, base_rate: str | None) -> str:
        """Apply speaking_speed preference on top of a percentage TTS rate like '-4%'."""
        with self._lock:
            speed = str(self._state["comm"].get("speaking_speed") or "normal")
        offset = SPEED_RATE_OFFSETS.get(speed, 0)
        raw = (base_rate or "0%").strip().replace("%", "")
        try:
            pct = int(raw)
        except ValueError:
            pct = 0
        final_pct = max(-35, min(35, pct + offset))
        return f"{final_pct:+d}%"

    # ------------------------------------------------------------------
    # 5-Type Memory & Digital Twin Tracking
    # ------------------------------------------------------------------
    def record_interaction(
        self,
        user_text: str,
        reply_text: str,
        mood_info: dict[str, Any] | None = None,
        active_window: str = "",
    ) -> dict[str, Any]:
        """Update short-term context, auto-log high-emotion episodic events, and update Digital Twin."""
        info = mood_info or detect_mood(user_text)
        mood = str(info.get("mood") or "neutral")
        lang = str(info.get("language_hint") or "en")
        weight = float(info.get("emotional_weight") or 0.2)
        now = _utc_now_iso()
        hour_key = f"{datetime.now().hour:02d}"
        tokens = _tokenize(user_text)
        topic = tokens[0] if tokens else "general"

        with self._lock:
            st = self._state["short_term"]
            st["current_topic"] = topic
            st["active_window"] = active_window or st.get("active_window", "")
            st["last_mood"] = mood
            st["updated_at"] = now
            turns = list(st.get("recent_turns") or [])
            turns.append(
                {
                    "speaker": self._state["comm"].get("active_speaker", "Shannu"),
                    "user": (user_text or "")[:240],
                    "assistant": (reply_text or "")[:240],
                    "mood": mood,
                    "language": lang,
                    "timestamp": now,
                }
            )
            st["recent_turns"] = turns[-8:]

            # Auto-record emotionally significant moments into episodic memory
            if weight >= 0.75 and len((user_text or "").strip()) >= 8:
                clean_event = f"[{mood.upper()}] {user_text.strip()[:160]}"
                existing = self._state["episodic"]
                already_seen = any(clean_event[:60].lower() in str(e.get("event") or "").lower() for e in existing[:6])
                if not already_seen:
                    existing.insert(
                        0,
                        {
                            "id": _new_id("ep"),
                            "event": clean_event,
                            "emotion": mood,
                            "importance": round(weight, 2),
                            "tags": [mood, topic] if topic != "general" else [mood],
                            "created_at": now,
                        },
                    )
                    self._state["episodic"] = existing[:40]
                    self._state["last_emotion_event_at"] = now

            # Update Digital Twin analytics
            twin = self._state["digital_twin"]
            twin["total_interactions"] = int(twin.get("total_interactions") or 0) + 1
            hours = dict(twin.get("active_hours") or {})
            hours[hour_key] = int(hours.get(hour_key) or 0) + 1
            twin["active_hours"] = hours

            moods = dict(twin.get("mood_counts") or {})
            moods[mood] = int(moods.get(mood) or 0) + 1
            twin["mood_counts"] = moods

            langs = dict(twin.get("languages_used") or {})
            langs[lang] = int(langs.get(lang) or 0) + 1
            twin["languages_used"] = langs

            top_counter: Counter[str] = Counter(twin.get("top_topics") or [])
            for tok in tokens[:4]:
                top_counter[tok] += 1
            # Keep compact ordered list of unique top topics (stored as dict? Keep list of strings for clean UI)
            stored_topics = list(twin.get("top_topics") or [])
            merged = Counter({t: 1 for t in stored_topics})
            for tok in tokens[:3]:
                merged[tok] += 2
            twin["top_topics"] = [t for t, _ in merged.most_common(8)]
            twin["preferred_mode"] = self._state["operating_mode"]

            self._save()
            return dict(st)

    def add_episodic_memory(
        self,
        event: str,
        emotion: str = "neutral",
        importance: float = 0.7,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        body = (event or "").strip()
        if not body:
            raise ValueError("Episodic event cannot be empty.")
        item = {
            "id": _new_id("ep"),
            "event": body,
            "emotion": (emotion or "neutral").strip().lower(),
            "importance": round(max(0.1, min(1.0, float(importance))), 2),
            "tags": [str(t).strip().lower() for t in (tags or []) if str(t).strip()],
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["episodic"].insert(0, item)
            self._state["episodic"] = self._state["episodic"][:50]
            self._save()
        return dict(item)

    def add_graph_triple(
        self,
        subject: str,
        relation: str,
        obj: str,
        confidence: float = 0.9,
        source: str = "user",
    ) -> dict[str, Any]:
        s = (subject or "").strip()
        r = (relation or "").strip().lower().replace(" ", "_")
        o = (obj or "").strip()
        if not (s and r and o):
            raise ValueError("Subject, relation, and object are all required.")
        with self._lock:
            for existing in self._state["knowledge_graph"]:
                if (
                    existing.get("subject", "").lower() == s.lower()
                    and existing.get("relation", "").lower() == r
                    and existing.get("object", "").lower() == o.lower()
                ):
                    return dict(existing)
            item = {
                "id": _new_id("kg"),
                "subject": s,
                "relation": r,
                "object": o,
                "confidence": round(max(0.1, min(1.0, float(confidence))), 2),
                "source": source,
                "created_at": _utc_now_iso(),
            }
            self._state["knowledge_graph"].insert(0, item)
            self._state["knowledge_graph"] = self._state["knowledge_graph"][:120]
            self._save()
        return dict(item)

    def query_graph(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        tokens = set(_tokenize(query))
        with self._lock:
            triples = list(self._state["knowledge_graph"])
        if not tokens:
            return triples[:top_k]
        scored: list[tuple[int, dict[str, Any]]] = []
        for tr in triples:
            hay = f"{tr.get('subject', '')} {tr.get('relation', '')} {tr.get('object', '')}".lower()
            score = sum(1 for tok in tokens if tok in hay)
            if score > 0:
                scored.append((score, tr))
        scored.sort(key=lambda pair: (pair[0], float(pair[1].get("confidence") or 0)), reverse=True)
        return [dict(tr) for _, tr in scored[:top_k]]

    def add_procedural_skill(
        self,
        name: str,
        trigger: str,
        steps: list[str],
    ) -> dict[str, Any]:
        clean_name = (name or "").strip()
        clean_steps = [str(s).strip() for s in (steps or []) if str(s).strip()]
        if not clean_name or not clean_steps:
            raise ValueError("Playbook name and at least one step are required.")
        item = {
            "id": _new_id("proc"),
            "name": clean_name,
            "trigger": (trigger or clean_name).strip().lower(),
            "steps": clean_steps[:12],
            "success_count": 0,
            "failure_count": 0,
            "last_outcome": "",
            "updated_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["procedural"].insert(0, item)
            self._state["procedural"] = self._state["procedural"][:40]
            self._save()
        return dict(item)

    def delete_memory_item(self, memory_type: str, item_id: str) -> bool:
        key_map = {
            "episodic": "episodic",
            "long_term": "long_term",
            "graph": "knowledge_graph",
            "knowledge_graph": "knowledge_graph",
            "procedural": "procedural",
        }
        target_key = key_map.get((memory_type or "").strip().lower())
        if not target_key:
            return False
        with self._lock:
            items = self._state[target_key]
            before = len(items)
            self._state[target_key] = [it for it in items if it.get("id") != item_id]
            changed = len(self._state[target_key]) != before
            if changed:
                self._save()
            return changed

    # ------------------------------------------------------------------
    # Social Intelligence
    # ------------------------------------------------------------------
    def add_contact(
        self,
        name: str,
        relation: str = "friend",
        style: str = "casual",
        language: str = "en",
        privacy_level: str = "close",
        notes: str = "",
    ) -> dict[str, Any]:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Contact name is required.")
        level = (privacy_level or "close").strip().lower()
        if level not in {"owner", "close", "public"}:
            level = "close"
        item = {
            "id": _new_id("cnt"),
            "name": clean_name,
            "relation": (relation or "friend").strip().lower(),
            "style": (style or "casual").strip().lower(),
            "language": (language or "en").strip().lower(),
            "privacy_level": level,
            "notes": (notes or "").strip(),
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["contacts"] = [
                c for c in self._state["contacts"] if c.get("name", "").lower() != clean_name.lower()
            ] + [item]
            self._save()
        return dict(item)

    def delete_contact(self, contact_id: str) -> bool:
        if contact_id == "cnt_owner":
            return False
        with self._lock:
            before = len(self._state["contacts"])
            self._state["contacts"] = [c for c in self._state["contacts"] if c.get("id") != contact_id]
            changed = len(self._state["contacts"]) != before
            if changed:
                active = self._state["comm"].get("active_speaker", "Shannu")
                if not any(c.get("name") == active for c in self._state["contacts"]):
                    self._state["comm"]["active_speaker"] = "Shannu"
                self._save()
            return changed

    def set_active_speaker(self, name: str) -> dict[str, Any]:
        clean = (name or "Shannu").strip() or "Shannu"
        with self._lock:
            self._state["comm"]["active_speaker"] = clean
            self._save()
            level = self.get_active_privacy_level()
            return {"active_speaker": clean, "privacy_level": level}

    def get_active_privacy_level(self) -> str:
        with self._lock:
            active = str(self._state["comm"].get("active_speaker") or "Shannu").strip().lower()
            for cnt in self._state["contacts"]:
                if str(cnt.get("name") or "").strip().lower() == active:
                    return str(cnt.get("privacy_level") or "public")
            return "owner" if active == "shannu" else "public"

    def _find_contact(self, recipient: str) -> dict[str, Any] | None:
        key = (recipient or "").strip().lower()
        with self._lock:
            for cnt in self._state["contacts"]:
                if str(cnt.get("name") or "").strip().lower() == key:
                    return dict(cnt)
        return None

    def draft_message(
        self,
        recipient: str,
        intent: str,
        formality: str = "auto",
        language: str = "en",
        brain: Any | None = None,
    ) -> dict[str, Any]:
        rec = (recipient or "there").strip()
        goal = (intent or "").strip()
        if not goal:
            raise ValueError("Message intent cannot be empty.")
        contact = self._find_contact(rec)
        rel = str(contact.get("relation") if contact else "contact")
        style_hint = str(contact.get("style") if contact else "")
        resolved_formality = (
            formality.strip().lower()
            if formality and formality.strip().lower() in {"formal", "semi_formal", "casual"}
            else (style_hint if style_hint in {"formal", "semi_formal", "casual"} else detect_formality(f"{rel} {goal}"))
        )
        lang = (language or (contact.get("language") if contact else "en") or "en").strip().lower()

        prompt = (
            f"Draft a short, natural {resolved_formality} message in language '{lang}' to {rec} ({rel}).\n"
            f"Intent: {goal}\n"
            "Write only the message body with no meta commentary."
        )
        llm_text, provider = _call_brain_text(brain, prompt, "You write authentic, human messages with the exact requested formality.")
        if llm_text:
            draft = llm_text
        elif resolved_formality == "formal":
            draft = (
                f"Dear {rec},\n\n"
                f"I hope you are doing well. I'm writing to let you know that {goal.rstrip('.')}. "
                "Please let me know if you need any further details or a convenient time to connect.\n\n"
                "Best regards,\nShannu"
            )
        elif resolved_formality == "casual":
            draft = f"Hey {rec}! Just wanted to ping you — {goal.rstrip('.')}. Let me know what you think!"
        else:
            draft = f"Hi {rec}, hope your day is going well. Quick note: {goal.rstrip('.')}. Looking forward to hearing back!"

        return {
            "recipient": rec,
            "relation": rel,
            "formality": resolved_formality,
            "language": lang,
            "draft": draft,
            "provider": provider,
        }

    def summarize_meeting(self, transcript: str, brain: Any | None = None) -> dict[str, Any]:
        body = (transcript or "").strip()
        if not body:
            raise ValueError("Meeting transcript cannot be empty.")

        prompt = (
            "Summarize this meeting transcript. Return ONLY strict JSON with keys: "
            '"summary" (2 crisp sentences), "participants" (list of names), '
            '"decisions" (list of strings), "action_items" (list of strings).\n'
            f"Transcript:\n{body[:5000]}"
        )
        llm_text, provider = _call_brain_text(brain, prompt, "You output ONLY strict JSON meeting summaries.")
        parsed = _parse_json_obj(llm_text or "") if llm_text else None
        if parsed:
            return {
                "summary": str(parsed.get("summary") or "").strip(),
                "participants": [str(p) for p in (parsed.get("participants") or [])][:12],
                "decisions": [str(d) for d in (parsed.get("decisions") or [])][:10],
                "action_items": [str(a) for a in (parsed.get("action_items") or [])][:10],
                "provider": provider,
            }

        lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        participants: list[str] = []
        decisions: list[str] = []
        actions: list[str] = []
        for ln in lines:
            spk = re.match(r"^([A-Z][A-Za-z0-9_ ]{1,24}):\s+", ln)
            if spk:
                nm = spk.group(1).strip()
                if nm not in participants:
                    participants.append(nm)
            low = ln.lower()
            if any(k in low for k in ("decided", "agreed", "approved", "confirmed", "let's go with")):
                decisions.append(ln)
            if any(k in low for k in ("todo", "will ", "action", "follow up", "send ", "deadline", "by tomorrow")):
                actions.append(ln)
        summary = " ".join(lines[:2])[:260]
        return {
            "summary": summary,
            "participants": participants or ["Shannu"],
            "decisions": decisions[:6] or ["No explicit decisions detected."],
            "action_items": actions[:6] or ["Review transcript and confirm follow-up owners."],
            "provider": "offline",
        }

    # ------------------------------------------------------------------
    # Independent Thinking, Planning & Self-Reflection
    # ------------------------------------------------------------------
    def analyze_and_plan(
        self,
        goal: str,
        context: str = "",
        brain: Any | None = None,
    ) -> dict[str, Any]:
        clean_goal = (goal or "").strip()
        if not clean_goal:
            raise ValueError("Goal cannot be empty.")

        prompt = (
            "Act as ULTRON's independent reasoning planner. Analyze this goal and respond ONLY with strict JSON:\n"
            '{"analysis": str, "subtasks": [{"step": str, "agent": str, "status": "pending"}], '
            '"options": [{"approach": str, "pros": str, "cons": str, "recommended": bool}], '
            '"clarifying_questions": [str], "requires_approval": bool}\n'
            f"Goal: {clean_goal}\nContext: {context or 'None provided.'}"
        )
        llm_text, provider = _call_brain_text(brain, prompt, "You output ONLY strict JSON strategic plans.")
        parsed = _parse_json_obj(llm_text or "") if llm_text else None

        if parsed:
            subtasks = [
                {
                    "step": str(st.get("step") or "").strip(),
                    "agent": str(st.get("agent") or "ultron_core"),
                    "status": "pending",
                }
                for st in (parsed.get("subtasks") or [])[:8]
                if isinstance(st, dict) and str(st.get("step") or "").strip()
            ]
            options = [
                {
                    "approach": str(op.get("approach") or "").strip(),
                    "pros": str(op.get("pros") or "").strip(),
                    "cons": str(op.get("cons") or "").strip(),
                    "recommended": bool(op.get("recommended", False)),
                }
                for op in (parsed.get("options") or [])[:4]
                if isinstance(op, dict) and str(op.get("approach") or "").strip()
            ]
            questions = [str(q).strip() for q in (parsed.get("clarifying_questions") or []) if str(q).strip()][:4]
            analysis = str(parsed.get("analysis") or "").strip() or f"Structured plan for: {clean_goal}"
            requires_approval = bool(parsed.get("requires_approval", True))
        else:
            provider = "offline"
            low = clean_goal.lower()
            is_tech = any(k in low for k in ("build", "code", "api", "bug", "deploy", "app", "security", "test", "script"))
            analysis = (
                f"Situation analysis: '{clean_goal}' benefits from staged execution with verification checkpoints "
                f"({'engineering' if is_tech else 'personal/operational'} scope)."
            )
            subtasks = [
                {"step": "Clarify success criteria, constraints, and target files/resources.", "agent": "ultron_core", "status": "pending"},
                {"step": f"Research & gather required context for: {clean_goal[:60]}", "agent": "research_agent", "status": "pending"},
                {"step": "Execute the chosen approach in small, reversible steps.", "agent": "coding_agent" if is_tech else "execution_agent", "status": "pending"},
                {"step": "Verify outcome against goal criteria and log lessons learned.", "agent": "sentinel_analyst", "status": "pending"},
            ]
            options = [
                {
                    "approach": "Incremental MVP first",
                    "pros": "Fast feedback, low risk, easy to test and roll back.",
                    "cons": "May need a follow-up polish pass.",
                    "recommended": True,
                },
                {
                    "approach": "Full end-to-end build in one pass",
                    "pros": "Delivers complete scope immediately.",
                    "cons": "Higher complexity and debugging effort if assumptions shift.",
                    "recommended": False,
                },
            ]
            questions = [
                "Do you want the fast minimal version first or the full-featured architecture?",
                "Are there any hard deadlines, security boundaries, or files I should not touch?",
            ]
            requires_approval = True

        plan = {
            "id": _new_id("plan"),
            "goal": clean_goal,
            "context": (context or "").strip(),
            "analysis": analysis,
            "subtasks": subtasks,
            "options": options,
            "clarifying_questions": questions,
            "requires_approval": requires_approval,
            "status": "proposed",
            "provider": provider,
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["plans"].insert(0, plan)
            self._state["plans"] = self._state["plans"][:20]
            self._save()
        return dict(plan)

    def reflect_on_outcome(
        self,
        title: str,
        outcome: str,
        success: bool = True,
        lesson: str = "",
    ) -> dict[str, Any]:
        clean_title = (title or "").strip()
        clean_outcome = (outcome or "").strip()
        if not clean_title or not clean_outcome:
            raise ValueError("Reflection title and outcome are required.")

        rule = (lesson or "").strip() or (
            f"Repeat the verified approach used for '{clean_title}'."
            if success
            else f"Verify assumptions earlier and add a pre-check before repeating '{clean_title}'."
        )
        reflection = {
            "id": _new_id("ref"),
            "title": clean_title,
            "outcome": clean_outcome,
            "success": bool(success),
            "lesson": (lesson or "").strip(),
            "improvement_rule": rule,
            "created_at": _utc_now_iso(),
        }

        with self._lock:
            self._state["reflections"].insert(0, reflection)
            self._state["reflections"] = self._state["reflections"][:30]

            # Reinforce matching procedural playbook counters
            query_tokens = set(_tokenize(f"{clean_title} {clean_outcome}"))
            for proc in self._state["procedural"]:
                proc_tokens = set(_tokenize(f"{proc.get('name', '')} {proc.get('trigger', '')}"))
                if query_tokens and (query_tokens & proc_tokens):
                    if success:
                        proc["success_count"] = int(proc.get("success_count") or 0) + 1
                    else:
                        proc["failure_count"] = int(proc.get("failure_count") or 0) + 1
                    proc["last_outcome"] = clean_outcome[:140]
                    proc["updated_at"] = _utc_now_iso()
            self._save()
        return dict(reflection)

    # ------------------------------------------------------------------
    # Daily Habits & Self-Diagnostics
    # ------------------------------------------------------------------
    def get_current_habit(self, now: datetime | None = None) -> dict[str, str]:
        hour = (now or datetime.now()).hour
        if 5 <= hour < 12:
            slot = "morning"
        elif 12 <= hour < 14:
            slot = "work"
        elif 14 <= hour < 18:
            slot = "afternoon"
        elif 18 <= hour < 22:
            slot = "evening"
        else:
            slot = "night"
        return dict(DAILY_HABITS[slot])

    def run_daily_habit(self, slot: str = "auto", service: Any | None = None) -> dict[str, Any]:
        chosen = (slot or "auto").strip().lower()
        habit = self.get_current_habit() if chosen in {"", "auto"} else DAILY_HABITS.get(chosen, self.get_current_habit())

        pending_tasks = 0
        notes_total = 0
        devices_count = 1
        if service is not None:
            try:
                am = getattr(service, "autonomous_manager", None)
                if am is not None:
                    pending_tasks = len([t for t in am.list_tasks() if getattr(t, "enabled", True)])
            except Exception:
                pass
            try:
                sc = getattr(service, "screen_clipper", None)
                if sc is not None:
                    notes_total = int(sc.get_summary().get("total") or 0)
            except Exception:
                pass
            try:
                dt = getattr(service, "device_tracker", None)
                if dt is not None:
                    reg = dt.get_registry(refresh_laptop=False)
                    devices_count = len(reg.get("devices") or []) or 1
            except Exception:
                pass

        with self._lock:
            mode = self._state["operating_mode"]
            last_mood = str(self._state["short_term"].get("last_mood") or "neutral")
            recent_count = len(self._state["short_term"].get("recent_turns") or [])
            ep_count = len(self._state["episodic"])

        opener = build_proactive_opener(
            mode=mode,
            habit_slot=habit["slot"],
            mood=last_mood,
            pending_tasks=pending_tasks,
            admin_name="Shannu",
        )
        report = (
            f"{habit['title']}: {pending_tasks} pending task(s), {notes_total} note(s) in vault, "
            f"{devices_count} tracked device(s), {recent_count} recent turn(s), {ep_count} episodic memory item(s)."
        )
        entry = {
            "id": _new_id("hab"),
            "slot": habit["slot"],
            "title": habit["title"],
            "window": habit["window"],
            "report": report,
            "proactive_opener": opener,
            "metrics": {
                "pending_tasks": pending_tasks,
                "notes_total": notes_total,
                "devices_count": devices_count,
                "recent_turns": recent_count,
                "episodic_count": ep_count,
            },
            "ran_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["habit_reports"].insert(0, entry)
            self._state["habit_reports"] = self._state["habit_reports"][:15]
            self._save()
        return dict(entry)

    def run_self_diagnostics(self, service: Any | None = None) -> dict[str, Any]:
        checks: list[dict[str, str]] = []
        failed_processes: list[str] = []
        suggestions: list[str] = []
        score = 100

        try:
            snap = get_system_snapshot()
            cpu = float(snap.cpu_percent)
            ram = float(snap.ram_percent)
            disk = float(snap.disk_percent)
            checks.append({"name": "Host CPU", "status": "warn" if cpu > 88 else "ok", "detail": f"{cpu:.1f}%"})
            checks.append({"name": "Host RAM", "status": "warn" if ram > 90 else "ok", "detail": f"{ram:.1f}%"})
            checks.append({"name": "Host Disk", "status": "warn" if disk > 92 else "ok", "detail": f"{disk:.1f}%"})
            if cpu > 88:
                score -= 10
                suggestions.append("CPU is running hot — pause non-essential background workers.")
            if ram > 90:
                score -= 10
                suggestions.append("RAM utilization is above 90% — consider unloading idle local models.")
        except Exception as exc:
            score -= 15
            checks.append({"name": "System Telemetry", "status": "error", "detail": str(exc)})
            failed_processes.append("telemetry_snapshot")

        if service is not None:
            try:
                ms = service.memory_store.get_status()
                checks.append(
                    {
                        "name": "Memory Database",
                        "status": "ok",
                        "detail": f"{ms.backend} ({ms.facts_count} facts)",
                    }
                )
            except Exception as exc:
                score -= 15
                checks.append({"name": "Memory Database", "status": "error", "detail": str(exc)})
                failed_processes.append("memory_store")

            try:
                bs = service.brain.get_status()
                online = bool(bs.gemini_available or bs.ollama_available)
                checks.append(
                    {
                        "name": "LLM Providers",
                        "status": "ok" if online else "warn",
                        "detail": f"gemini={bs.gemini_available}, ollama={bs.ollama_available}",
                    }
                )
                if not online:
                    score -= 12
                    suggestions.append("No live LLM online — configure GEMINI_API_KEY or start Ollama for full reasoning.")
            except Exception as exc:
                score -= 10
                checks.append({"name": "LLM Providers", "status": "error", "detail": str(exc)})

            try:
                jobs = service.autonomous_manager.list_jobs()
                bad_jobs = [j.name for j in jobs if str(getattr(j, "status", "")).lower() == "failed"]
                if bad_jobs:
                    score -= min(15, 5 * len(bad_jobs))
                    failed_processes.extend(bad_jobs)
                    checks.append({"name": "Background Jobs", "status": "warn", "detail": f"{len(bad_jobs)} failed"})
                else:
                    checks.append({"name": "Background Jobs", "status": "ok", "detail": f"{len(jobs)} tracked, 0 failed"})
            except Exception:
                pass
        else:
            checks.append({"name": "Cognitive Store", "status": "ok", "detail": str(self.storage_path.name)})

        if not suggestions:
            suggestions.append("All core systems healthy — consider running Dream Mode nightly to consolidate knowledge.")
        with self._lock:
            if len(self._state["reflections"]) == 0:
                suggestions.append("Log a few task reflections so ULTRON learns which playbooks work best for you.")

        diag = {
            "health_score": max(0, min(100, score)),
            "status": "optimal" if score >= 85 else "degraded" if score >= 65 else "attention",
            "checks": checks,
            "failed_processes": failed_processes,
            "architecture_suggestions": suggestions,
            "ran_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["latest_diagnostics"] = diag
            self._save()
        return dict(diag)

    # ------------------------------------------------------------------
    # Dream Mode, Curiosity Engine & Digital Senses
    # ------------------------------------------------------------------
    def run_dream_mode(self, service: Any | None = None) -> dict[str, Any]:
        with self._lock:
            turns = list(self._state["short_term"].get("recent_turns") or [])
            episodics = list(self._state["episodic"])
            twin = dict(self._state["digital_twin"])

        corpus_texts = [t.get("user", "") for t in turns] + [e.get("event", "") for e in episodics[:10]]
        notes_count = 0
        if service is not None:
            sc = getattr(service, "screen_clipper", None)
            if sc is not None:
                try:
                    notes = sc.list_notes()
                    notes_count = len(notes)
                    for n in notes[:8]:
                        corpus_texts.append(f"{n.get('title', '')} {n.get('summary', '')}")
                except Exception:
                    pass

        tok_counts: Counter[str] = Counter()
        for txt in corpus_texts:
            tok_counts.update(_tokenize(txt))
        top_themes = [tok for tok, _ in tok_counts.most_common(5)]

        mood_counts = dict(twin.get("mood_counts") or {})
        dominant_mood = max(mood_counts, key=mood_counts.get) if mood_counts else "neutral"

        insight_text = (
            f"Dream consolidation: focused on {', '.join(top_themes) if top_themes else 'general setup'}; "
            f"dominant mood '{dominant_mood}' across {len(turns)} recent turn(s), {len(episodics)} episodic memory(ies), "
            f"and {notes_count} clipped note(s)."
        )
        lt_entry = {
            "id": _new_id("lt"),
            "summary": insight_text,
            "tags": ["dream_mode", dominant_mood] + top_themes[:3],
            "created_at": _utc_now_iso(),
        }
        new_edges: list[dict[str, Any]] = []
        if top_themes:
            new_edges.append(
                self.add_graph_triple("Shannu", "recently_focused_on", top_themes[0], confidence=0.82, source="dream_mode")
            )

        dream = {
            "id": _new_id("drm"),
            "insight": insight_text,
            "themes": top_themes,
            "dominant_mood": dominant_mood,
            "new_graph_edges": len(new_edges),
            "consolidated_turns": len(turns),
            "consolidated_notes": notes_count,
            "ran_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["long_term"].insert(0, lt_entry)
            self._state["long_term"] = self._state["long_term"][:40]
            self._state["latest_dream"] = dream
            if top_themes:
                self._state["digital_twin"]["top_topics"] = top_themes[:8]
            self._save()
        return dict(dream)

    def add_curiosity_topic(
        self,
        topic: str,
        run_now: bool = True,
        brain: Any | None = None,
    ) -> dict[str, Any]:
        clean = (topic or "").strip()
        if not clean:
            raise ValueError("Curiosity topic cannot be empty.")

        finding = ""
        provider = "queued"
        if run_now:
            prompt = (
                f"Give Shannu a crisp, genuinely interesting 2-3 sentence briefing on: {clean}. "
                "Include one practical takeaway he can apply."
            )
            llm_text, provider = _call_brain_text(brain, prompt, "You are ULTRON's curiosity research engine.")
            if llm_text:
                finding = llm_text
            else:
                provider = "offline"
                finding = (
                    f"Authorized curiosity topic '{clean}' is queued for deep synthesis. "
                    "Connect Gemini or Ollama for live web-level explanations, or use the Research tab."
                )
            self.add_graph_triple("Shannu", "curious_about", clean[:64], confidence=0.85, source="curiosity")

        item = {
            "id": _new_id("cur"),
            "topic": clean,
            "finding": finding,
            "provider": provider,
            "authorized": True,
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["curiosity_topics"].insert(0, item)
            self._state["curiosity_topics"] = self._state["curiosity_topics"][:30]
            self._save()
        return dict(item)

    def get_senses_status(self, service: Any | None = None) -> list[dict[str, str]]:
        with self._lock:
            comm = dict(self._state["comm"])
        vis_active = False
        tts_enabled = False
        devices_count = 1
        if service is not None:
            try:
                vis_active = bool(service.audio_visualizer.get_status().get("active"))
            except Exception:
                pass
            try:
                tts_enabled = bool(service.tts.enabled)
            except Exception:
                pass
            try:
                reg = service.device_tracker.get_registry(refresh_laptop=False)
                devices_count = len(reg.get("devices") or []) or 1
            except Exception:
                pass

        consent = "consent ON" if comm.get("face_consent_enabled") else "consent OFF (private)"
        return [
            {
                "sense": "Eyes",
                "capability": "Screen vision, handwriting OCR, objects & scene awareness",
                "status": "active",
                "detail": f"Vision clipper ready · familiar people: {consent}",
            },
            {
                "sense": "Ears",
                "capability": "Speech recognition, sound spectrum & mood cues",
                "status": "live" if vis_active else "ready",
                "detail": f"Spectrum {'LIVE' if vis_active else 'standby'} · language: {comm.get('language', 'auto').upper()}",
            },
            {
                "sense": "Voice",
                "capability": "Humanized Edge TTS with speed, pauses & quiet mode",
                "status": "muted" if comm.get("quiet_mode") else ("active" if tts_enabled else "standby"),
                "detail": f"Speed: {comm.get('speaking_speed', 'normal')} · quiet: {comm.get('quiet_mode', False)}",
            },
            {
                "sense": "Touch",
                "capability": "iPhone 15 haptics, touchscreen HUD & remote pointer",
                "status": "ready",
                "detail": "Synced with iOS neural haptics & AnyDesk remote controls",
            },
            {
                "sense": "Environment",
                "capability": "Device sensors, host telemetry & context awareness",
                "status": "active",
                "detail": f"{devices_count} connected device(s) monitored",
            },
        ]

    def analyze_sense(self, task: str = "scene", service: Any | None = None) -> dict[str, Any]:
        kind = (task or "scene").strip().lower()
        with self._lock:
            face_consent = bool(self._state["comm"].get("face_consent_enabled", False))
        if kind == "familiar_person" and not face_consent:
            return {
                "ok": False,
                "task": kind,
                "blocked": True,
                "summary": "Consent required: enable 'Face Recognition Consent' before identifying familiar people.",
            }
        prompt_map = {
            "handwriting": "Transcribe any handwritten notes visible and summarize them cleanly.",
            "objects": "List the main objects visible on screen or camera and what they suggest the user is doing.",
            "expression": "Cautiously describe any visible emotional cue without making absolute claims; state uncertainty clearly.",
            "familiar_person": "With explicit owner consent, describe visible context cautiously without inventing identities.",
            "scene": "Identify what is currently happening on screen/environment and suggest one helpful next step.",
        }
        prompt = prompt_map.get(kind, prompt_map["scene"])
        if service is not None and getattr(service, "screen_clipper", None) is not None:
            try:
                note = service.screen_clipper.capture_and_clip(
                    mode="notes",
                    prompt=prompt,
                    brain=getattr(service, "brain", None),
                )
                return {
                    "ok": True,
                    "task": kind,
                    "summary": note.get("summary", ""),
                    "explanation": note.get("explanation", ""),
                    "provider": note.get("provider", "offline"),
                    "note_id": note.get("id", ""),
                }
            except Exception as exc:
                return {"ok": False, "task": kind, "summary": f"Sense capture unavailable: {exc}", "provider": "offline"}
        return {
            "ok": True,
            "task": kind,
            "summary": f"Sense check '{kind}' completed offline — attach live camera/screen capture for visual analysis.",
            "provider": "offline",
        }

    # ------------------------------------------------------------------
    # Prompt Injection & Full State Snapshot
    # ------------------------------------------------------------------
    def format_prompt_context(self, user_query: str = "", mood_info: dict[str, Any] | None = None) -> str:
        mode = self.get_mode()
        privacy = self.get_active_privacy_level()
        with self._lock:
            comm = dict(self._state["comm"])
            speaker = str(comm.get("active_speaker") or "Shannu")
            st = dict(self._state["short_term"])
            episodics = list(self._state["episodic"][:3])
            procs = list(self._state["procedural"])

        lines = [mode["directive"]]
        if privacy == "owner":
            lines.append(f"Active Speaker: {speaker} (OWNER — full personal memory access enabled).")
        else:
            lines.append(
                f"Active Speaker: {speaker} (PRIVACY BOUNDARY: {privacy.upper()} — "
                "do NOT reveal Shannu's private personal memories, secrets, or owner-only logs)."
            )

        info = mood_info or (detect_mood(user_query) if user_query else {})
        comm_rules = [
            "Admit mistakes plainly if you were wrong or uncertain; never bluff.",
            "Keep natural human rhythm with varied sentence lengths and warmth.",
        ]
        if info.get("sarcasm_detected"):
            comm_rules.append("The user sounds sarcastic — pick up on the irony smoothly.")
        if info.get("is_joke"):
            comm_rules.append("Play along warmly with the joke/humor before moving on.")
        if info.get("is_incomplete"):
            comm_rules.append("The message looks incomplete — invite them gently to finish their thought.")
        lang_hint = comm.get("language") if comm.get("language") != "auto" else info.get("language_hint", "en")
        if lang_hint and lang_hint != "en":
            comm_rules.append(f"Language cue detected: '{lang_hint}' — match naturally where helpful.")
        if comm.get("quiet_mode"):
            comm_rules.append("QUIET MODE is ON — keep replies ultra-brief and text-only.")
        lines.append("Communication Guidance: " + " ".join(comm_rules))

        if privacy == "owner":
            if st.get("current_topic") and st["current_topic"] != "general":
                lines.append(f"Current Conversation Topic: {st['current_topic']}")
            graph_hits = self.query_graph(user_query, top_k=4)
            if graph_hits:
                kg_str = "; ".join(f"{g['subject']} {g['relation']} {g['object']}" for g in graph_hits)
                lines.append(f"Knowledge Graph: {kg_str}")
            if episodics:
                ep_str = "; ".join(e["event"][:80] for e in episodics[:2])
                lines.append(f"Recent Important Moments: {ep_str}")

        if user_query and procs:
            q_toks = set(_tokenize(user_query))
            for pr in procs:
                if q_toks & set(_tokenize(pr.get("trigger", ""))):
                    lines.append(f"Procedural Playbook '{pr['name']}': " + " -> ".join(pr["steps"][:4]))
                    break

        return "\n".join(lines)

    def get_state(self, service: Any | None = None) -> dict[str, Any]:
        with self._lock:
            state_copy = json.loads(json.dumps(self._state))
        mode = OPERATING_MODES.get(state_copy["operating_mode"], OPERATING_MODES["personal"])
        habit = self.get_current_habit()
        return {
            "operating_mode": state_copy["operating_mode"],
            "mode_info": dict(mode),
            "modes": self.list_modes(),
            "comm": state_copy["comm"],
            "privacy_level": self.get_active_privacy_level(),
            "senses": self.get_senses_status(service=service),
            "memory": {
                "short_term": state_copy["short_term"],
                "long_term": state_copy["long_term"],
                "episodic": state_copy["episodic"],
                "knowledge_graph": state_copy["knowledge_graph"],
                "procedural": state_copy["procedural"],
                "counts": {
                    "short_term": len(state_copy["short_term"].get("recent_turns") or []),
                    "long_term": len(state_copy["long_term"]),
                    "episodic": len(state_copy["episodic"]),
                    "knowledge_graph": len(state_copy["knowledge_graph"]),
                    "procedural": len(state_copy["procedural"]),
                },
            },
            "contacts": state_copy["contacts"],
            "plans": state_copy["plans"],
            "reflections": state_copy["reflections"],
            "habits": list(DAILY_HABITS.values()),
            "current_habit": habit,
            "habit_reports": state_copy["habit_reports"],
            "latest_diagnostics": state_copy["latest_diagnostics"],
            "latest_dream": state_copy["latest_dream"],
            "curiosity_topics": state_copy["curiosity_topics"],
            "digital_twin": state_copy["digital_twin"],
            "proactive_opener": build_proactive_opener(
                mode=state_copy["operating_mode"],
                habit_slot=habit["slot"],
                mood=str(state_copy["short_term"].get("last_mood") or "neutral"),
                admin_name="Shannu",
            ),
        }
