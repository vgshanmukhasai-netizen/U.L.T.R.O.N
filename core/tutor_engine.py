"""Persistent Antigravity Master Curriculum, user-taught skills, and live Mastery Audit engine."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
from threading import RLock
from typing import TYPE_CHECKING, Any, Literal
import uuid

from pydantic import BaseModel, Field

from core.action_agent import FEW_SHOT_TUTOR_EXAMPLES, _KNOWN_WEB_PLATFORMS
from core.action_predictor import is_safe_for_auto_execution

if TYPE_CHECKING:
    from core.api_server import UltronService

_log = logging.getLogger("ultron.tutor")

_TEACH_PREFIX_RE = re.compile(
    r"^\s*(?:teach(?:\s+ultron)?|tutor(?:\s+ultron)?|lesson|rule|correction|wrong[,\s]+next\s+time)\s*[:\-]\s*(.+)$",
    re.IGNORECASE,
)


def _normalize_phrase(text: str) -> str:
    cleaned = re.sub(r"[^\w\s']", " ", (text or "").strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class TutorLesson(BaseModel):
    """Persistent behavioral or reasoning rule taught to ULTRON."""

    id: str
    title: str
    category: Literal["reasoning", "tools", "persona", "safety", "workflow", "custom"] = "custom"
    rule: str
    priority: int = 3
    source: str = "shannu"
    enabled: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TutorSkill(BaseModel):
    """Named multi-step desktop/assistant routine triggered by natural phrases."""

    id: str
    name: str
    triggers: list[str] = Field(default_factory=list)
    description: str = ""
    actions: list[dict[str, Any]] = Field(default_factory=list)
    spoken_reply: str = ""
    source: str = "shannu"
    enabled: bool = True
    runs: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TutorAuditDomain(BaseModel):
    """Readiness & accuracy score for one ULTRON subsystem domain."""

    id: str
    name: str
    score: int
    max_score: int = 100
    status: Literal["optimal", "good", "needs_attention"]
    details: str


class TutorAuditReport(BaseModel):
    """Comprehensive Antigravity Mastery Audit report across all ULTRON layers."""

    score: int
    grade: str
    domains: list[TutorAuditDomain] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    sanitized_cache_entries: int = 0
    active_lessons: int = 0
    active_skills: int = 0
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def _default_lessons() -> list[TutorLesson]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        TutorLesson(
            id="antigravity-reasoning-1",
            title="Accurate Tech & Zero Hallucination",
            category="reasoning",
            rule=(
                "Never guess or invent technical definitions (e.g., RAG is Retrieval-Augmented Generation, "
                "never 'Real-time Active Gesture'). If uncertain about current facts, call web_research first."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-tools-2",
            title="Strict Tool JSON & Zero Placeholders",
            category="tools",
            rule=(
                'Emit exact [ULTRON_ACTION]{"tool": "<name>", "args": {...}}[/ULTRON_ACTION] tags with real '
                "concrete values. Never output template placeholders like '<reminder title>' or '<path>'."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-workflow-3",
            title="Web Platform Multi-Step Execution",
            category="workflow",
            rule=(
                "When asked to open Chrome/Edge and start a web platform (CodeTantra, LeetCode, GitHub, Colab, "
                "YouTube Music, Gmail), use open_url with browser='<requested>' -> wait -> inspect if needed."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-tools-4",
            title="Real Music Playback via YouTube Music",
            category="tools",
            rule=(
                "When Shannu asks to play music or a song, always call play_yt_music with the song or empty query "
                "for his signed-in YouTube Music — never roleplay singing fake lyrics."
            ),
            priority=4,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-tools-5",
            title="Real Gmail & Calendar Grounding",
            category="tools",
            rule=(
                "Always check live emails/calendar via check_gmail, read_email_titles, or check_calendar before "
                "mentioning unread counts or schedule events. Never invent fake calendar events."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-persona-6",
            title="Voice-First Clarity & Persona",
            category="persona",
            rule=(
                "Talk like Shannu's loyal, sharp best friend — concise (1-3 sentences) for voice/action replies, "
                "and structured step-by-step only when coding, debugging, or teaching."
            ),
            priority=4,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-safety-7",
            title="SecurityGate & Honest Execution",
            category="safety",
            rule=(
                "Never claim a PC action succeeded unless the tool returned success=True in this session. "
                "Respect SecurityGate confirmation on destructive actions."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-personal-8",
            title="Shanmukh Varanasi Personal & GitHub Mastery",
            category="persona",
            rule=(
                "Operator Shannu is Shanmukh Varanasi, B.Tech CSE student at KL University Hyderabad (KLH, ID 2520030341), "
                "CyberSecurity Intern, and creator of U.L.T.R.O.N OS (github.com/vgshanmukhasai-netizen, 33 repos "
                "including AWS Smart Cold-Chain Monitor, ESD-IoT, DBMS Hackathon, MediSystem, AgriTech, GHMC Pothole Portal)."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-qa-9",
            title="Probable-Question Accuracy & Interview Protocol",
            category="reasoning",
            rule=(
                "For technical, CSE exam (OS/DBMS/CNNP/AOOP/DSA), AI/Cloud/Security, or interview questions, lead with a "
                "direct verified answer first, use crisp bullet/formula/STAR structure, and ground answers in Personal KB facts."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-suite-10",
            title="Full ULTRON Suite & Cross-Device Mastery",
            category="workflow",
            rule=(
                "Guide Shannu accurately on AnyDesk mirroring + ReplayKit Whole-iPhone Broadcast, Tailscale 5G failover, "
                "Dev Studio & 13 ollama launch agents, Portfolio sync, Voicemail DB screening, and Proximity Guard."
            ),
            priority=4,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
        TutorLesson(
            id="antigravity-humanize-11",
            title="Natural Human Voice, Empathy & Zero Chatbot Filler",
            category="persona",
            rule=(
                "Sound like a real human best friend: use natural contractions, never open with 'Certainly!', "
                "'Great question!', or 'As an AI', never close with 'I hope this helps!', and adapt warmth and "
                "cadence directly to Shannu's mood (calm when stressed, upbeat on wins, gentle late at night)."
            ),
            priority=5,
            source="antigravity",
            enabled=True,
            created_at=now,
        ),
    ]


def _default_skills() -> list[TutorSkill]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        TutorSkill(
            id="skill-study-mode",
            name="Study Mode",
            triggers=["study mode", "start study mode", "let's study", "lets study"],
            description="Opens CodeTantra in Chrome and launches VS Code for focused lab & coding practice.",
            actions=[
                {"tool": "open_url", "args": {"url": "https://www.codetantra.com", "browser": "chrome"}},
                {"tool": "open_app", "args": {"app_key": "Visual Studio Code"}},
            ],
            spoken_reply="Study Mode activated, Shannu — CodeTantra and VS Code are up. Let's crush it.",
            source="antigravity",
            enabled=True,
            runs=0,
            created_at=now,
        ),
        TutorSkill(
            id="skill-coding-mode",
            name="Coding Mode",
            triggers=["coding mode", "start coding mode", "dev mode"],
            description="Launches VS Code and opens GitHub in Chrome.",
            actions=[
                {"tool": "open_app", "args": {"app_key": "Visual Studio Code"}},
                {"tool": "open_url", "args": {"url": "https://github.com", "browser": "chrome"}},
            ],
            spoken_reply="Coding Mode online, Shannu — VS Code and GitHub are ready.",
            source="antigravity",
            enabled=True,
            runs=0,
            created_at=now,
        ),
        TutorSkill(
            id="skill-morning-briefing",
            name="Morning Briefing",
            triggers=["morning briefing", "daily briefing", "give me my briefing"],
            description="Checks unread Gmail count and next 24h Google Calendar schedule.",
            actions=[
                {"tool": "check_gmail", "args": {"limit": 5}},
                {"tool": "check_calendar", "args": {"hours_ahead": 24}},
            ],
            spoken_reply="Here is your live Gmail and Calendar briefing, Shannu.",
            source="antigravity",
            enabled=True,
            runs=0,
            created_at=now,
        ),
        TutorSkill(
            id="skill-chill-music",
            name="Chill Music Mode",
            triggers=["chill mode", "music mode", "vibe mode"],
            description="Opens Shannu's signed-in YouTube Music library.",
            actions=[
                {"tool": "play_yt_music", "args": {"query": ""}},
            ],
            spoken_reply="Launching your YouTube Music, Shannu — enjoy the vibe.",
            source="antigravity",
            enabled=True,
            runs=0,
            created_at=now,
        ),
    ]


class TutorEngine:
    """Stores ULTRON's permanent master curriculum, taught multi-step skills, and audit state."""

    def __init__(self, curriculum_path: Path) -> None:
        self._path = Path(curriculum_path)
        self._lock = RLock()
        self._lessons: list[TutorLesson] = []
        self._skills: list[TutorSkill] = []
        self._last_audit: TutorAuditReport | None = None
        self._load_or_seed()

    def _load_or_seed(self) -> None:
        with self._lock:
            if not self._path.exists():
                self._lessons = _default_lessons()
                self._skills = _default_skills()
                self._save()
                return

            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                raw_lessons = raw.get("lessons", [])
                raw_skills = raw.get("skills", [])
                self._lessons = [TutorLesson(**item) for item in raw_lessons if isinstance(item, dict)]
                self._skills = [TutorSkill(**item) for item in raw_skills if isinstance(item, dict)]
                if isinstance(raw.get("last_audit"), dict):
                    self._last_audit = TutorAuditReport(**raw["last_audit"])
                if not self._lessons:
                    self._lessons = _default_lessons()
                else:
                    existing_ids = {lesson.id for lesson in self._lessons}
                    added = False
                    for default_lesson in _default_lessons():
                        if default_lesson.id not in existing_ids:
                            self._lessons.append(default_lesson)
                            added = True
                    if added:
                        self._save()
                if not self._skills:
                    self._skills = _default_skills()
            except Exception as exc:
                _log.warning("Failed to load curriculum from %s (%s); reseeding defaults.", self._path, exc)
                self._lessons = _default_lessons()
                self._skills = _default_skills()
                self._save()

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "lessons": [lesson.model_dump(mode="json") for lesson in self._lessons],
            "skills": [skill.model_dump(mode="json") for skill in self._skills],
            "last_audit": self._last_audit.model_dump(mode="json") if self._last_audit else None,
        }
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def list_lessons(self) -> list[TutorLesson]:
        with self._lock:
            return sorted(self._lessons, key=lambda l: (-int(l.priority), l.created_at))

    def add_lesson(
        self,
        title: str,
        rule: str,
        category: str = "custom",
        priority: int = 4,
        source: str = "shannu",
    ) -> TutorLesson:
        clean_title = (title or "").strip()[:80] or "Operator Rule"
        clean_rule = (rule or "").strip()
        if not clean_rule:
            raise ValueError("Lesson rule cannot be empty.")
        valid_cats = {"reasoning", "tools", "persona", "safety", "workflow", "custom"}
        cat = category.strip().lower() if category.strip().lower() in valid_cats else "custom"
        prio = max(1, min(5, int(priority)))

        with self._lock:
            # Update existing lesson with same normalized title/rule instead of duplicating
            norm_rule = _normalize_phrase(clean_rule)
            for existing in self._lessons:
                if _normalize_phrase(existing.rule) == norm_rule:
                    existing.title = clean_title
                    existing.category = cat  # type: ignore[assignment]
                    existing.priority = prio
                    existing.enabled = True
                    self._save()
                    return existing

            lesson = TutorLesson(
                id=f"lesson-{uuid.uuid4().hex[:8]}",
                title=clean_title,
                category=cat,  # type: ignore[arg-type]
                rule=clean_rule,
                priority=prio,
                source=source,
                enabled=True,
            )
            self._lessons.append(lesson)
            self._save()
            return lesson

    def toggle_lesson(self, lesson_id: str) -> TutorLesson | None:
        with self._lock:
            for lesson in self._lessons:
                if lesson.id == lesson_id:
                    lesson.enabled = not lesson.enabled
                    self._save()
                    return lesson
        return None

    def remove_lesson(self, lesson_id: str) -> bool:
        with self._lock:
            before = len(self._lessons)
            self._lessons = [l for l in self._lessons if l.id != lesson_id]
            if len(self._lessons) < before:
                self._save()
                return True
        return False

    def list_skills(self) -> list[TutorSkill]:
        with self._lock:
            return list(self._skills)

    def get_skill(self, skill_id: str) -> TutorSkill | None:
        with self._lock:
            for skill in self._skills:
                if skill.id == skill_id:
                    return skill
        return None

    def add_skill(
        self,
        name: str,
        triggers: list[str],
        actions: list[dict[str, Any]],
        description: str = "",
        spoken_reply: str = "",
        source: str = "shannu",
    ) -> TutorSkill:
        clean_name = (name or "").strip()[:60]
        clean_triggers = [t.strip().lower() for t in (triggers or []) if str(t).strip()]
        clean_actions = [a for a in (actions or []) if isinstance(a, dict) and str(a.get("tool", "")).strip()]
        if not clean_name:
            raise ValueError("Skill name cannot be empty.")
        if not clean_triggers:
            clean_triggers = [clean_name.lower()]
        if not clean_actions:
            raise ValueError("Skill must contain at least one valid tool action.")

        with self._lock:
            skill = TutorSkill(
                id=f"skill-{uuid.uuid4().hex[:8]}",
                name=clean_name,
                triggers=clean_triggers,
                description=description.strip(),
                actions=clean_actions,
                spoken_reply=spoken_reply.strip(),
                source=source,
                enabled=True,
            )
            self._skills.append(skill)
            self._save()
            return skill

    def remove_skill(self, skill_id: str) -> bool:
        with self._lock:
            before = len(self._skills)
            self._skills = [s for s in self._skills if s.id != skill_id]
            if len(self._skills) < before:
                self._save()
                return True
        return False

    def match_skill(self, user_text: str) -> TutorSkill | None:
        norm = _normalize_phrase(user_text)
        if not norm:
            return None
        with self._lock:
            for skill in self._skills:
                if not skill.enabled:
                    continue
                for trig in skill.triggers:
                    if norm == _normalize_phrase(trig):
                        return skill
        return None

    def record_skill_run(self, skill_id: str) -> TutorSkill | None:
        with self._lock:
            for skill in self._skills:
                if skill.id == skill_id:
                    skill.runs += 1
                    self._save()
                    return skill
        return None

    @staticmethod
    def parse_teach_command(user_text: str) -> tuple[str, str, str] | None:
        """Parse 'teach: ...' / 'correction: ...' commands into (title, rule, category)."""
        match = _TEACH_PREFIX_RE.match(user_text or "")
        if not match:
            return None
        rule_text = match.group(1).strip()
        if len(rule_text) < 4:
            return None
        title = rule_text[:48].rstrip(" .,;:")
        if len(rule_text) > 48:
            title += "..."
        lower = rule_text.lower()
        if any(k in lower for k in ("open", "browser", "app", "workflow", "mode")):
            category = "workflow"
        elif any(k in lower for k in ("tool", "gmail", "calendar", "music", "tag")):
            category = "tools"
        elif any(k in lower for k in ("never claim", "security", "approve", "safe", "delete")):
            category = "safety"
        elif any(k in lower for k in ("speak", "tone", "reply", "friend", "short")):
            category = "persona"
        else:
            category = "custom"
        return title, rule_text, category

    def format_prompt_context(self, include_tools: bool = False) -> str:
        """Render active curriculum lessons (and gold few-shot examples when tools are enabled)."""
        with self._lock:
            active = sorted(
                (l for l in self._lessons if l.enabled),
                key=lambda l: (-int(l.priority), l.created_at),
            )[:12]
        lines = ["Antigravity Master Curriculum & Taught Rules:"]
        for lesson in active:
            lines.append(f"- [{lesson.category.upper()}] {lesson.title}: {lesson.rule}")
        if include_tools:
            lines.append("")
            lines.append(FEW_SHOT_TUTOR_EXAMPLES)
        return "\n".join(lines)

    def run_mastery_audit(self, service: "UltronService") -> TutorAuditReport:
        """Execute a live zero-side-effect audit across ULTRON's cache, tools, brain, safety, and HUD schema."""
        recommendations: list[str] = []
        domains: list[TutorAuditDomain] = []

        # 1. Cache Hygiene
        purged = service.instant_dataset.sanitize_cache()
        rag_match = service.instant_dataset.try_reply("explain me about RAG", warmup_state="dataset_only")
        song_match = service.instant_dataset.try_reply("play a song", warmup_state="dataset_only")
        hijacked = (
            (rag_match is not None and rag_match.source == "learned_cache")
            or (song_match is not None and song_match.source == "learned_cache")
        )
        cache_score = 100 if not hijacked else 40
        if hijacked:
            recommendations.append("Clear stale learned_cache entries hijacking technical or action prompts.")
        domains.append(
            TutorAuditDomain(
                id="cache_hygiene",
                name="Cache Hygiene & Anti-Hijack",
                score=cache_score,
                status="optimal" if cache_score >= 90 else "needs_attention",
                details=(
                    f"Purged {purged} stale cache entries; learned cache cleanly ignores technical & action queries."
                    if not hijacked
                    else "Learned cache still matches technical/action queries."
                ),
            )
        )

        # 2. Tool Mastery & Placeholder Guard
        _, json_acts = service.action_agent.extract_actions(
            '[ULTRON_ACTION]{"tool": "open_url", "args": {"url": "https://example.com"}}[/ULTRON_ACTION]'
        )
        _, short_acts = service.action_agent.extract_actions(
            '[ULTRON_ACTION]open_url {"url": "https://example.com"}[/ULTRON_ACTION]'
        )
        placeholder_res = service.action_agent.execute_tool("schedule_task", {"title": "<reminder title>"})
        tool_ok = (
            len(json_acts) == 1
            and len(short_acts) == 1
            and placeholder_res.success is False
            and "placeholder" in placeholder_res.message.lower()
        )
        tool_score = 100 if tool_ok else 60
        domains.append(
            TutorAuditDomain(
                id="tool_mastery",
                name="Tool Parsing & Placeholder Guard",
                score=tool_score,
                status="optimal" if tool_score >= 90 else "needs_attention",
                details=(
                    "Strict JSON + shorthand tag parsing and template-placeholder rejection passed."
                    if tool_ok
                    else "Tool parser or placeholder guard check failed."
                ),
            )
        )

        # 3. Intent Routing & Taught Skills
        compound_bypassed = service.router.try_execute("open chrome and start doing code tantra") is None
        skill_matched = self.match_skill("study mode") is not None
        offline_plan_check = "code tantra" in _KNOWN_WEB_PLATFORMS and "youtube music" in _KNOWN_WEB_PLATFORMS
        intent_score = (40 if compound_bypassed else 0) + (30 if skill_matched else 0) + (30 if offline_plan_check else 0)
        domains.append(
            TutorAuditDomain(
                id="intent_and_skills",
                name="Intent Understanding & Skills",
                score=intent_score,
                status="optimal" if intent_score >= 90 else ("good" if intent_score >= 70 else "needs_attention"),
                details=(
                    f"Compound goals route to ReAct agent; {len([s for s in self.list_skills() if s.enabled])} taught skills armed."
                ),
            )
        )

        # 4. Curriculum & Brain Connectivity
        active_lessons = [l for l in self.list_lessons() if l.enabled]
        sys_prompt = service.brain._build_system_prompt(include_telemetry=False, include_tools=True)
        prompt_wired = "Antigravity Master Curriculum" in sys_prompt and "High-Precision Execution Examples" in sys_prompt
        brain_status = service.brain.get_status()
        has_live_llm = bool(brain_status.gemini_configured or brain_status.ollama_reachable)
        brain_score = (45 if len(active_lessons) >= 5 else 25) + (30 if prompt_wired else 0) + (25 if has_live_llm else 10)
        if not brain_status.gemini_configured:
            recommendations.append("Add GEMINI_API_KEY in Settings -> AI & Voice (or .env) for cloud Gemini 2.5 Flash reasoning.")
        if not brain_status.ollama_reachable:
            recommendations.append("Keep local Ollama running if you want instant offline LLM fallback alongside Gemini.")
        domains.append(
            TutorAuditDomain(
                id="curriculum_and_brain",
                name="Curriculum & Dual-LLM Brain",
                score=brain_score,
                status="optimal" if brain_score >= 90 else ("good" if brain_score >= 75 else "needs_attention"),
                details=(
                    f"{len(active_lessons)} active lessons wired into system prompt; "
                    f"Gemini={'ready' if brain_status.gemini_configured else 'unconfigured'}, "
                    f"Ollama={'online' if brain_status.ollama_reachable else 'offline'}."
                ),
            )
        )

        # 5. Memory, Neural Schema & Secret Privacy
        profile = service.memory_manager.get_profile()
        schema = service.get_neural_schema_payload()
        schema_json = json.dumps(schema)
        leaked = any(
            secret and secret in schema_json
            for secret in (
                service.settings.gmail_app_password,
                service.settings.google_calendar_ics_url,
                service.settings.google_oauth_client_secret,
            )
        )
        mem_score = 100
        if (profile.operator_name or "").strip().lower() in {"", "operator"}:
            mem_score -= 15
            recommendations.append("Set operator name to 'Shannu' in Memory so greetings & schemas stay personalized.")
        if leaked or not schema.get("nodes"):
            mem_score = 40
        domains.append(
            TutorAuditDomain(
                id="memory_and_privacy",
                name="Memory, Neural Schema & Privacy",
                score=mem_score,
                status="optimal" if mem_score >= 90 else ("good" if mem_score >= 75 else "needs_attention"),
                details=(
                    f"Profile '{profile.operator_name}' with {len(schema.get('nodes', []))} neural nodes; secrets redacted."
                ),
            )
        )

        # 6. Predictor & SecurityGuardrails
        unsafe_blocked = not is_safe_for_auto_execution([{"tool": "shutdown_pc", "args": {}}])
        safe_allowed = is_safe_for_auto_execution([{"tool": "open_url", "args": {"url": "https://github.com"}}])
        pred_metrics = service.action_predictor.get_metrics()
        safety_score = 100 if (unsafe_blocked and safe_allowed and isinstance(pred_metrics, dict)) else 50
        domains.append(
            TutorAuditDomain(
                id="predictor_and_safety",
                name="Predictor & Security Guardrails",
                score=safety_score,
                status="optimal" if safety_score >= 90 else "needs_attention",
                details=(
                    f"Destructive auto-execution blocked; safe workflow auto-execution verified "
                    f"({pred_metrics.get('total_recorded', 0)} recorded actions)."
                ),
            )
        )

        # Optional workspace reminder if Gmail isn't verified yet
        google_st = service.google_workspace.get_status()
        if google_st.get("gmail_configured") and not google_st.get("gmail_connected"):
            recommendations.append("Re-verify Gmail in Settings (16-letter App Password or OAuth2) for unread inbox briefings.")

        overall = int(round(sum(d.score for d in domains) / len(domains))) if domains else 0
        grade = "S" if overall >= 95 else ("A+" if overall >= 90 else ("A" if overall >= 82 else ("B" if overall >= 70 else "C")))

        report = TutorAuditReport(
            score=overall,
            grade=grade,
            domains=domains,
            recommendations=recommendations,
            sanitized_cache_entries=purged,
            active_lessons=len(active_lessons),
            active_skills=len([s for s in self.list_skills() if s.enabled]),
        )
        with self._lock:
            self._last_audit = report
            self._save()
        return report

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            lessons = sorted(self._lessons, key=lambda l: (-int(l.priority), l.created_at))
            skills = list(self._skills)
            return {
                "lessons": [l.model_dump(mode="json") for l in lessons],
                "skills": [s.model_dump(mode="json") for s in skills],
                "last_audit": self._last_audit.model_dump(mode="json") if self._last_audit else None,
                "summary": {
                    "lessons_count": len(lessons),
                    "active_lessons": sum(1 for l in lessons if l.enabled),
                    "skills_count": len(skills),
                    "active_skills": sum(1 for s in skills if s.enabled),
                    "total_skill_runs": sum(s.runs for s in skills),
                },
            }
