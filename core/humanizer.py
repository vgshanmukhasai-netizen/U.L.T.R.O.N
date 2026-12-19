"""Emotion-aware humanization, anti-robotic post-processing & natural TTS cadence for ULTRON."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any

_MOOD_RULES: list[tuple[str, re.Pattern[str], str, str | None, str | None]] = [
    (
        "stressed",
        re.compile(
            r"\b(stressed|anxious|anxiety|panic|panicking|overwhelmed|worried|scared|nervous|"
            r"frustrated|angry|annoyed|hate this|giving up|cant do this|can't do this|stuck on|"
            r"failing|failed|exam tension|freaking out)\b",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: STRESSED/OVERWHELMED. Lead warmly in one calm line like a steady close friend "
            "(no cheesy clichés), lower the pressure, then break the fix into clear manageable steps."
        ),
        "-6%",
        "-8Hz",
    ),
    (
        "tired",
        re.compile(
            r"\b(tired|exhausted|sleepy|burnt out|burnout|drained|headache|no energy|so sleepy|"
            r"cant keep eyes open|long day|dead tired)\b",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: TIRED/DRAINED. Be gentle, brief, and caring—remind Shannu to hydrate or rest "
            "if it makes sense, and carry the heavy lifting concisely."
        ),
        "-6%",
        "-8Hz",
    ),
    (
        "sarcastic",
        re.compile(
            r"(?:/s\b|\byeah right\b|\boh great[,.!]?\s+another\b|\bjust what i needed\b|"
            r"\btotally love when\b|\bwow brilliant\b|\bsure jan\b)",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: SARCASTIC/DRY HUMOR. Catch the irony immediately — smile along with "
            "light, sharp wit instead of taking it literally, then actually help fix the annoyance."
        ),
        "-2%",
        "-6Hz",
    ),
    (
        "sad",
        re.compile(
            r"\b(sad|lonely|heartbroken|feeling down|depressed|hurt inside|miss them|crying|down today)\b",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: SAD/LOW. Be genuinely kind, present, and unhurried. Acknowledge how heavy "
            "things feel without toxic positivity or lecturing, and stay steady beside Shannu."
        ),
        "-7%",
        "-9Hz",
    ),
    (
        "excited",
        re.compile(
            r"\b(yay|woohoo|yes!|worked!|it worked|finally worked|we did it|crushed it|nailed it|"
            r"passed|deployed|got selected|got the|let's go|lets go|super excited|hyped|boom|amazing news)\b",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: EXCITED/WIN. Celebrate genuinely like a proud best friend! Keep energy upbeat, "
            "natural, and hype him up without sounding fake."
        ),
        "-1%",
        "-5Hz",
    ),
    (
        "playful",
        re.compile(
            r"\b(haha|hehe|lol|lmao|rofl|bro|buddy|dude|machaa|macha|mama|bhaiya|enti|em chestunnav|"
            r"joke|roast|chill|vibing|bored|funny|tease|biryani|chai)\b",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: PLAYFUL/CHILL. Match his relaxed best-friend banter—light humor, warm tone, "
            "easy contractions, natural Hyderabadi/Telugu warmth only if he uses it first."
        ),
        "-2%",
        "-6Hz",
    ),
    (
        "grateful",
        re.compile(r"\b(thank you|thanks|thx|appreciate it|grateful|you saved me|love you|best buddy)\b", re.IGNORECASE),
        (
            "Mood Signal: GRATEFUL. Respond warmly and naturally like a close friend—genuine, humble, "
            "never stiff or robotic ('You are welcome. Is there anything else?')."
        ),
        "-3%",
        "-6Hz",
    ),
    (
        "focused",
        re.compile(
            r"\b(debug|traceback|error|fix|implement|build|refactor|algorithm|sql|query|api|deploy|"
            r"interview|exam|viva|optimize|compare|complexity|architecture|deadlock|acid|tcp|udp)\b",
            re.IGNORECASE,
        ),
        (
            "Mood Signal: FOCUSED TECHNICAL. Skip fluff and dive right into a sharp, human, structured "
            "explanation or fix—sound like a brilliant senior engineer buddy sitting next to him."
        ),
        None,
        None,
    ),
]

_ROBOTIC_OPENERS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*as an ai(?:\s+language\s+model)?[,.!]?\s*", re.IGNORECASE),
    re.compile(r"^\s*certainly[!,.]?\s+(?:i'?d\s+be\s+happy\s+to\s+help(?:\s+with\s+that)?[!,.]?\s*)?", re.IGNORECASE),
    re.compile(r"^\s*sure\s+thing[!,.]?\s+here\s+is\s+", re.IGNORECASE),
    re.compile(r"^\s*sure[!,.]?\s+i'?d\s+be\s+happy\s+to\s+help(?:\s+with\s+that)?[!,.]?\s*", re.IGNORECASE),
    re.compile(r"^\s*of\s+course[!,.]?\s+here\s+is\s+", re.IGNORECASE),
    re.compile(r"^\s*absolutely[!,.]?\s+(?:here\s+is\s+|i\s+can\s+help\s+with\s+that[!,.]?\s*)?", re.IGNORECASE),
    re.compile(r"^\s*great\s+question[!,.]?\s*", re.IGNORECASE),
    re.compile(r"^\s*thank\s+you\s+for\s+asking[!,.]?\s*", re.IGNORECASE),
)

_ROBOTIC_CLOSERS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\s*i\s+hope\s+this\s+helps[!.]?\s*$", re.IGNORECASE),
    re.compile(r"\s*feel\s+free\s+to\s+ask\s+if\s+you\s+have\s+any\s+(?:more|other|further)\s+questions[!.]?\s*$", re.IGNORECASE),
    re.compile(r"\s*please\s+(?:let\s+me\s+know|don'?t\s+hesitate\s+to\s+ask)\s+if\s+you\s+need\s+anything\s+else[!.]?\s*$", re.IGNORECASE),
    re.compile(r"\s*let\s+me\s+know\s+if\s+you\s+need\s+anything\s+else[!.]?\s*$", re.IGNORECASE),
    re.compile(r"\s*how\s+else\s+may\s+i\s+assist\s+you(?:\s+today)?[?!.]?\s*$", re.IGNORECASE),
)

_STIFF_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bI\s+would\s+be\s+delighted\s+to\b", re.IGNORECASE), "I'd love to"),
    (re.compile(r"\bI\s+would\s+be\s+happy\s+to\b", re.IGNORECASE), "I'd be happy to"),
    (re.compile(r"\bDo\s+not\s+hesitate\s+to\b", re.IGNORECASE), "Just"),
    (re.compile(r"\bIn\s+order\s+to\b", re.IGNORECASE), "To"),
    (re.compile(r"\bHowever,\s+it\s+is\s+important\s+to\s+note\s+that\b", re.IGNORECASE), "Just keep in mind,"),
    (re.compile(r"\bIt\s+is\s+worth\s+noting\s+that\b", re.IGNORECASE), "Worth knowing:"),
)

_CODE_SPLIT_RE = re.compile(r"(```[\s\S]*?```)")
_URL_RE = re.compile(r"https?://\S+")

_SARCASM_RE = re.compile(
    r"(?:/s\b|\byeah right\b|\boh great[,.!]?\s+another\b|\bjust what i needed\b|"
    r"\btotally love when\b|\bwow brilliant\b|\bsure jan\b)",
    re.IGNORECASE,
)
_JOKE_RE = re.compile(
    r"\b(joke|pun|knock knock|tell me a joke|roast me|funny|meme|haha|hehe|lol|lmao|rofl|kidding|just messing)\b",
    re.IGNORECASE,
)
_INCOMPLETE_CONNECTOR_RE = re.compile(
    r"(?:\.{2,}\s*$|^(?:wait what about|and also|so if we|what if|actually|uh+|umm+|well)\b[\w\s,]{0,20}$|"
    r"\b(?:and|but|or|because|so|if|about|with)\s*$)",
    re.IGNORECASE,
)
_QUIET_RE = re.compile(
    r"\b(be quiet|stay silent|shh+|quiet mode|silence mode|stop talking|don'?t speak|keep quiet|hush)\b",
    re.IGNORECASE,
)
_TELUGU_RE = re.compile(r"[\u0c00-\u0c7f]|\b(enti|em chestunnav|ela unnav|macha|machaa|bagunnava|cheppu|avunu|kadu)\b", re.IGNORECASE)
_HINDI_RE = re.compile(r"[\u0900-\u097f]|\b(kaise ho|kya hal|kya haal|yaar|bhai|theek hai|accha|namaste|shukriya)\b", re.IGNORECASE)
_SPANISH_RE = re.compile(r"\b(hola|gracias|buenos dias|como estas|por favor|adios)\b", re.IGNORECASE)
_FRENCH_RE = re.compile(r"\b(bonjour|merci|salut|s'il vous plait|au revoir|comment ca va)\b", re.IGNORECASE)

_EMOTIONAL_WEIGHTS: dict[str, float] = {
    "stressed": 0.85,
    "sad": 0.85,
    "excited": 0.80,
    "tired": 0.75,
    "grateful": 0.75,
    "sarcastic": 0.55,
    "playful": 0.55,
    "late_night": 0.45,
    "focused": 0.25,
    "neutral": 0.20,
}

_FORMAL_RE = re.compile(
    r"\b(dear|sincerely|regards|respectfully|kindly|please find|attached|professor|sir|madam|dr\.|mr\.|ms\.|"
    r"requesting|permission|meeting|schedule an appointment|thank you for your time)\b",
    re.IGNORECASE,
)
_CASUAL_RE = re.compile(
    r"\b(bro|dude|hey|yo|lol|haha|wanna|gonna|btw|asap|macha|mama|buddy|sup|chill|hang out|ping me)\b",
    re.IGNORECASE,
)


def _detect_language_hint(text: str) -> str:
    if not text:
        return "en"
    if _TELUGU_RE.search(text):
        return "te"
    if _HINDI_RE.search(text):
        return "hi"
    if _SPANISH_RE.search(text):
        return "es"
    if _FRENCH_RE.search(text):
        return "fr"
    return "en"


def _compute_comm_signals(text: str, mood: str) -> dict[str, Any]:
    sarcasm = bool(text and _SARCASM_RE.search(text)) or mood == "sarcastic"
    is_joke = bool(text and _JOKE_RE.search(text))
    stripped = (text or "").strip()
    is_incomplete = bool(
        stripped
        and len(stripped.split()) <= 10
        and _INCOMPLETE_CONNECTOR_RE.search(stripped)
    )
    quiet_requested = bool(text and _QUIET_RE.search(text))
    return {
        "sarcasm_detected": sarcasm,
        "is_joke": is_joke,
        "is_incomplete": is_incomplete,
        "quiet_requested": quiet_requested,
        "language_hint": _detect_language_hint(text),
        "emotional_weight": _EMOTIONAL_WEIGHTS.get(mood, 0.20),
    }


def detect_mood(user_text: str, now: datetime | None = None) -> dict[str, Any]:
    """Detect Shannu's conversational mood, tone cues, language hint, and subtle TTS prosody."""
    text = (user_text or "").strip()
    for mood, pattern, guidance, rate, pitch in _MOOD_RULES:
        if text and pattern.search(text):
            return {
                "mood": mood,
                "prompt_guidance": guidance,
                "tts_rate": rate,
                "tts_pitch": pitch,
                **_compute_comm_signals(text, mood),
            }

    current = now or datetime.now()
    if 0 <= current.hour < 5:
        return {
            "mood": "late_night",
            "prompt_guidance": (
                "Mood Signal: LATE NIGHT GRIND (after midnight). Be calm, warm, slightly quieter, "
                "and occasionally look out for Shannu's sleep/hydration without being preachy."
            ),
            "tts_rate": "-6%",
            "tts_pitch": "-8Hz",
            **_compute_comm_signals(text, "late_night"),
        }

    return {
        "mood": "neutral",
        "prompt_guidance": (
            "Mood Signal: NATURAL BUDDY. Talk warmly like a close friend sitting beside Shannu—use "
            "natural contractions, crisp rhythm, and zero robotic chatbot filler."
        ),
        "tts_rate": None,
        "tts_pitch": None,
        **_compute_comm_signals(text, "neutral"),
    }


def detect_formality(text: str) -> str:
    """Classify text formality as 'formal', 'semi_formal', or 'casual'."""
    raw = (text or "").strip()
    if not raw:
        return "semi_formal"
    formal_hits = len(_FORMAL_RE.findall(raw))
    casual_hits = len(_CASUAL_RE.findall(raw))
    if formal_hits >= 1 and formal_hits >= casual_hits:
        return "formal"
    if casual_hits >= 1:
        return "casual"
    return "semi_formal"


def build_proactive_opener(
    mode: str,
    habit_slot: str,
    mood: str = "neutral",
    pending_tasks: int = 0,
    admin_name: str = "Shannu",
) -> str:
    """Return a short, natural proactive opener adapted to mode, habit time slot, and mood."""
    mode_key = (mode or "personal").strip().lower()
    slot = (habit_slot or "work").strip().lower()
    task_note = f" You've got {pending_tasks} task{'s' if pending_tasks != 1 else ''} queued." if pending_tasks > 0 else ""

    if mood in {"stressed", "sad", "tired"}:
        return f"Hey {admin_name}, easy pace right now — I'm here with you. Want to offload one thing off your plate?{task_note}"

    if mode_key == "professional":
        openers = {
            "morning": f"Morning, {admin_name}. Workspace and diagnostics are primed.{task_note} Ready for the first sprint.",
            "work": f"Deep-work mode active, {admin_name}. Point me at a bug, repo, or architecture spec.{task_note}",
            "afternoon": f"Midday check-in, {admin_name}.{task_note} Want me to audit open tasks or run tests?",
            "evening": f"Wrapping up engineering for the day, {admin_name}? I can summarize progress and queue tomorrow's items.",
            "night": f"Late build window, {admin_name}. Keeping diagnostics sharp — let's close this cleanly.",
        }
        return openers.get(slot, openers["work"])

    if mode_key == "autonomous":
        openers = {
            "morning": f"Autonomous loop online, {admin_name}. Ready to break down today's mission into approved steps.{task_note}",
            "work": f"Agent orchestration standing by, {admin_name}. Give me a goal and I'll plan options and tradeoffs.{task_note}",
            "afternoon": f"Checkpoint time, {admin_name}.{task_note} Want a multi-agent plan or system health sweep?",
            "evening": f"Evening synthesis ready, {admin_name}. I can review task outcomes and extract lessons for tomorrow.",
            "night": f"Idle Dream Mode ready when you wrap up, {admin_name} — I'll consolidate memories and spot patterns.",
        }
        return openers.get(slot, openers["work"])

    openers = {
        "morning": f"Morning, {admin_name}! Coffee or water first, then let's make today a good one.{task_note}",
        "work": f"Hey {admin_name}, cruising through the day with you — ping me if you want to build, vent, or crack a joke.",
        "afternoon": f"Hey {admin_name}, quick afternoon check-in — hope you actually ate something.{task_note}",
        "evening": f"Evening, {admin_name}! Want the highlight reel of today or just ready to unwind?",
        "night": f"Still grinding, {admin_name}? I'll keep things calm and organize tomorrow's plan while you rest.",
    }
    return openers.get(slot, openers["work"])


def _humanize_prose_chunk(chunk: str) -> str:
    text = chunk
    for pat, repl in _STIFF_REPLACEMENTS:
        text = pat.sub(repl, text)
    return text


def humanize_reply(text: str, mood: str = "neutral", source: str = "text") -> str:
    """Strip robotic AI openers/closers and stiff phrasing while preserving code blocks verbatim."""
    raw = (text or "").strip()
    if not raw:
        return raw

    parts = _CODE_SPLIT_RE.split(raw)
    if not parts:
        return raw

    # Strip stacked robotic openers from leading prose block
    opener_changed = True
    while opener_changed:
        opener_changed = False
        for pat in _ROBOTIC_OPENERS:
            new_head = pat.sub("", parts[0], count=1)
            if new_head != parts[0]:
                parts[0] = new_head.lstrip()
                opener_changed = True
    if parts[0] and parts[0][0].islower():
        parts[0] = parts[0][0].upper() + parts[0][1:]

    # Strip stacked robotic closers from trailing prose block
    last_idx = len(parts) - 1
    if not parts[last_idx].startswith("```"):
        closer_changed = True
        while closer_changed:
            closer_changed = False
            for pat in _ROBOTIC_CLOSERS:
                new_tail = pat.sub("", parts[last_idx]).rstrip()
                if new_tail != parts[last_idx]:
                    parts[last_idx] = new_tail
                    closer_changed = True

    # Soften stiff wording outside fenced code blocks
    cleaned_parts = [
        part if part.startswith("```") else _humanize_prose_chunk(part)
        for part in parts
    ]
    result = "".join(cleaned_parts).strip()
    return result or raw


def humanize_kb_answer(answer: str, mood: str = "neutral", admin_name: str = "Shannu") -> str:
    """Wrap verified offline KB answers with a brief warm human lead-in when mood calls for it."""
    core = (answer or "").strip()
    if not core:
        return core
    lead_ins = {
        "stressed": f"Take a quick breath, {admin_name} — we've got this. Here's the clean breakdown:\n",
        "tired": f"Keeping it short and easy for you, {admin_name}:\n",
        "excited": f"Love the energy, {admin_name}! Here's the crisp breakdown:\n",
        "late_night": f"Late-night mode, {admin_name} — here's the quick answer:\n",
    }
    prefix = lead_ins.get(mood)
    if prefix and not core.lower().startswith(prefix[:10].lower()):
        return prefix + core
    return core


def humanize_for_speech(text: str) -> str:
    """Normalize technical symbols, URLs, and bullet pauses so Edge TTS sounds genuinely human."""
    out = text or ""
    out = re.sub(r"\r?\n\s*(?:[-*•]|\d+\.)\s+", ". ", out)
    out = re.sub(r"\bO\(n\s*log\s*n\)", "order n log n", out, flags=re.IGNORECASE)
    out = re.sub(r"\bO\(log\s*n\)", "order log n", out, flags=re.IGNORECASE)
    out = re.sub(r"\bO\(n\^2\)", "order n squared", out, flags=re.IGNORECASE)
    out = re.sub(r"\bO\(1\)", "order 1", out)
    out = re.sub(r"\bO\(V\s*\+\s*E\)", "order V plus E", out)
    out = re.sub(r"\(\s*V\s*\+\s*E\s*\)\s*log\s*V", "V plus E log V", out)
    out = out.replace("↔", " and ").replace("<->", " and ").replace("→", " to ").replace("->", " to ")
    out = re.sub(r"\be\.g\.\s*", "for example, ", out, flags=re.IGNORECASE)
    out = re.sub(r"\bi\.e\.\s*", "that is, ", out, flags=re.IGNORECASE)
    out = re.sub(r"\bvs\.?\b", "versus", out, flags=re.IGNORECASE)
    out = _URL_RE.sub("the link on screen", out)
    out = re.sub(r"\s*;\s*", ", ", out)
    out = re.sub(r"\.{2,}", ".", out)
    out = re.sub(r"\s+", " ", out)
    return out.strip()
