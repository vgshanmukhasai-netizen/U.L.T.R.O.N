"""ULTRON Call Guardian & Cloud Receptionist Engine.

Implements:
- VIP / Family / Friend / Colleague / Unknown caller recognition & personalized greetings
- Smart Receptionist call screening & message summarization
- Emergency / urgency keyword detection with elevated alert priority
- Callback Assistant reminders & resolution workflow
- Valid Twilio TwiML XML generators for forwarded / busy calls
- Honest 3-approach comparison (iOS Live Voicemail, Carrier Voicemail, ULTRON Cloud Receptionist)
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import threading
from typing import Any
import uuid
from xml.sax.saxutils import escape as xml_escape

logger = logging.getLogger(__name__)

CALL_APPROACHES: list[dict[str, Any]] = [
    {
        "id": "ios_live_voicemail",
        "name": "iOS Live Voicemail",
        "can_do": "Caller leaves a message; you see live transcription on iPhone.",
        "limitation": "ULTRON cannot take over or interactively speak on the call.",
        "recommended": False,
    },
    {
        "id": "carrier_voicemail",
        "name": "Carrier Voicemail",
        "can_do": "Plays a custom recorded ULTRON greeting when busy or unanswered.",
        "limitation": "No interactive AI conversation, emergency escalation, or dynamic VIP greetings.",
        "recommended": False,
    },
    {
        "id": "cloud_receptionist",
        "name": "ULTRON Cloud Receptionist",
        "can_do": "Answers forwarded busy calls via cloud telephony, speaks as ULTRON, asks why they called, records & summarizes, detects emergencies, and alerts your iPhone.",
        "limitation": "Requires conditional call forwarding (*67*<Number>#) to a separate telephony number; iOS does not let apps directly intercept cellular SIM calls.",
        "recommended": True,
    },
]

DEFAULT_TIER_GREETINGS: dict[str, str] = {
    "vip": "Hello {caller}! This is ULTRON, {owner}'s personal assistant. You're marked VIP — {owner} is momentarily tied up, so tell me what's up and I'll push it to him immediately.",
    "family": "Hi {caller}! It's ULTRON helping {owner} right now. He can't pick up this second — please leave a quick note or tell me if it's urgent and I'll notify him straight away.",
    "friend": "Hey {caller}! ULTRON here — {owner}'s busy at the moment. Drop your message or why you're calling and I'll make sure he calls you back.",
    "colleague": "Hello {caller}, this is ULTRON, {owner}'s assistant. He is currently unavailable. Please state the reason for your call and leave a message for a prompt callback.",
    "unknown": "Hello! This is ULTRON, the personal assistant. {owner} is currently busy and cannot attend your call. Why are you calling, and would you like to leave a message?",
}

_EMERGENCY_KEYWORDS: tuple[str, ...] = (
    "emergency",
    "hospital",
    "accident",
    "ambulance",
    "police",
    "fire",
    "bleeding",
    "fell down",
    "injured",
    "911",
    "112",
    "108",
    "call me right now",
)

_HIGH_URGENCY_KEYWORDS: tuple[str, ...] = (
    "urgent",
    "asap",
    "critical",
    "stuck",
    "immediately",
    "deadline",
    "important",
    "need you now",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _normalize_phone(phone: str) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit())


def detect_emergency(transcript: str) -> dict[str, Any]:
    """Detect emergency or high-urgency intent in a caller's spoken message."""
    low = (transcript or "").lower()
    emerg_hits = [kw for kw in _EMERGENCY_KEYWORDS if kw in low]
    if emerg_hits:
        return {"is_emergency": True, "urgency": "emergency", "matched_keywords": emerg_hits}
    high_hits = [kw for kw in _HIGH_URGENCY_KEYWORDS if kw in low]
    if high_hits:
        return {"is_emergency": False, "urgency": "high", "matched_keywords": high_hits}
    return {"is_emergency": False, "urgency": "normal", "matched_keywords": []}


def _summarize_offline(caller: str, transcript: str, urgency: str) -> tuple[str, str]:
    body = " ".join((transcript or "").strip().split())
    if not body:
        return f"{caller} hung up without leaving a message.", "No message left"
    short = body[:180] + ("..." if len(body) > 180 else "")
    prefix = "[EMERGENCY] " if urgency == "emergency" else "[URGENT] " if urgency == "high" else ""
    reason = short.split(".", 1)[0][:90]
    return f"{prefix}{caller} called: {short}", reason


def _summarize_with_brain(caller: str, transcript: str, urgency: str, brain: Any | None) -> tuple[str, str, str]:
    if brain is not None and (transcript or "").strip():
        prompt = (
            f"Summarize this phone voicemail from '{caller}' for Shannu in 1 concise sentence "
            "starting with the caller's main reason for calling.\n"
            f"Transcript: {transcript[:2000]}"
        )
        for attr, prov in (("_gemini", "gemini"), ("_ollama", "ollama")):
            provider = getattr(brain, attr, None)
            if provider is None or not hasattr(provider, "generate"):
                continue
            try:
                from core.brain import ChatMessage

                res = provider.generate(
                    [ChatMessage(role="user", content=prompt)],
                    "You are ULTRON Call Guardian summarizing voicemails clearly and briefly.",
                )
                txt = str(res or "").strip()
                if txt:
                    prefix = "[EMERGENCY] " if urgency == "emergency" else ""
                    return f"{prefix}{txt}", txt[:90], prov
            except Exception:
                continue
    summary, reason = _summarize_offline(caller, transcript, urgency)
    return summary, reason, "offline"


def _default_state() -> dict[str, Any]:
    now = _utc_now_iso()
    return {
        "enabled": True,
        "owner_name": "Shannu",
        "forwarding_number": "",
        "voice_name": "Polly.Matthew",
        "tier_greetings": dict(DEFAULT_TIER_GREETINGS),
        "contacts": [
            {
                "id": "cg_seed_mom",
                "name": "Mom",
                "phone": "",
                "tier": "family",
                "custom_greeting": "",
                "notes": "Immediate family — always prioritize callback.",
                "created_at": now,
            },
            {
                "id": "cg_seed_hod",
                "name": "KLH Advisor",
                "phone": "",
                "tier": "vip",
                "custom_greeting": "",
                "notes": "VIP academic contact.",
                "created_at": now,
            },
        ],
        "sessions": [],
    }


class CallGuardianEngine:
    """Thread-safe smart receptionist, VIP recognizer, emergency detector & TwiML generator."""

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
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    return
                defaults = _default_state()
                for k, v in defaults.items():
                    if k not in raw:
                        raw[k] = v
                if isinstance(raw.get("tier_greetings"), dict):
                    for tk, tv in DEFAULT_TIER_GREETINGS.items():
                        raw["tier_greetings"].setdefault(tk, tv)
                self._state = raw
            except Exception as exc:
                logger.warning("Failed to load call_guardian state: %s", exc)

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(
                json.dumps(self._state, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def update_config(
        self,
        enabled: bool | None = None,
        owner_name: str | None = None,
        forwarding_number: str | None = None,
        voice_name: str | None = None,
        tier_greetings: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if enabled is not None:
                self._state["enabled"] = bool(enabled)
            if owner_name is not None and owner_name.strip():
                self._state["owner_name"] = owner_name.strip()
            if forwarding_number is not None:
                self._state["forwarding_number"] = forwarding_number.strip()
            if voice_name is not None and voice_name.strip():
                self._state["voice_name"] = voice_name.strip()
            if isinstance(tier_greetings, dict):
                for tk, tv in tier_greetings.items():
                    if tk in DEFAULT_TIER_GREETINGS and str(tv).strip():
                        self._state["tier_greetings"][tk] = str(tv).strip()
            self._save()
            return self.get_config()

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            return {
                "enabled": bool(self._state["enabled"]),
                "owner_name": str(self._state["owner_name"]),
                "forwarding_number": str(self._state["forwarding_number"]),
                "voice_name": str(self._state["voice_name"]),
                "tier_greetings": dict(self._state["tier_greetings"]),
            }

    def add_contact(
        self,
        name: str,
        phone: str = "",
        tier: str = "vip",
        custom_greeting: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Contact name is required.")
        clean_tier = (tier or "vip").strip().lower()
        if clean_tier not in DEFAULT_TIER_GREETINGS:
            clean_tier = "vip"
        item = {
            "id": _new_id("cg"),
            "name": clean_name,
            "phone": (phone or "").strip(),
            "tier": clean_tier,
            "custom_greeting": (custom_greeting or "").strip(),
            "notes": (notes or "").strip(),
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["contacts"].insert(0, item)
            self._save()
        return dict(item)

    def delete_contact(self, contact_id: str) -> bool:
        with self._lock:
            before = len(self._state["contacts"])
            self._state["contacts"] = [c for c in self._state["contacts"] if c.get("id") != contact_id]
            changed = len(self._state["contacts"]) != before
            if changed:
                self._save()
            return changed

    def identify_caller(self, caller_name: str = "", phone: str = "") -> dict[str, Any]:
        norm_phone = _normalize_phone(phone)
        low_name = (caller_name or "").strip().lower()
        with self._lock:
            for cnt in self._state["contacts"]:
                c_phone = _normalize_phone(str(cnt.get("phone") or ""))
                if norm_phone and c_phone and (norm_phone.endswith(c_phone[-10:]) or c_phone.endswith(norm_phone[-10:])):
                    return {"tier": cnt["tier"], "matched_contact": dict(cnt)}
            for cnt in self._state["contacts"]:
                c_name = str(cnt.get("name") or "").strip().lower()
                if low_name and c_name and (low_name == c_name or c_name in low_name):
                    return {"tier": cnt["tier"], "matched_contact": dict(cnt)}
        return {"tier": "unknown", "matched_contact": None}

    def build_greeting(self, caller_name: str = "", phone: str = "") -> dict[str, Any]:
        ident = self.identify_caller(caller_name=caller_name, phone=phone)
        tier = ident["tier"]
        matched = ident["matched_contact"]
        with self._lock:
            owner = str(self._state.get("owner_name") or "Shannu")
            tmpl = str(self._state["tier_greetings"].get(tier) or DEFAULT_TIER_GREETINGS["unknown"])
        display_caller = (matched.get("name") if matched else caller_name) or "there"
        if matched and matched.get("custom_greeting"):
            greeting = str(matched["custom_greeting"]).replace("{caller}", display_caller).replace("{owner}", owner)
        else:
            greeting = tmpl.replace("{caller}", display_caller).replace("{owner}", owner)
        return {"tier": tier, "caller_display": display_caller, "matched_contact": matched, "greeting": greeting}

    def handle_incoming_call(
        self,
        caller_name: str = "Unknown Caller",
        phone: str = "",
        transcript: str = "",
        trigger: str = "cloud_forwarding",
        brain: Any | None = None,
        service: Any | None = None,
    ) -> dict[str, Any]:
        greet_info = self.build_greeting(caller_name=caller_name, phone=phone)
        tier = greet_info["tier"]
        display_caller = greet_info["caller_display"] if greet_info["caller_display"] != "there" else (caller_name or "Unknown Caller")
        emerg = detect_emergency(transcript)
        summary, reason, provider = _summarize_with_brain(display_caller, transcript, emerg["urgency"], brain)

        if emerg["is_emergency"] or tier == "vip":
            callback_due = "Immediately"
        elif emerg["urgency"] == "high" or tier == "family":
            callback_due = "Within 1 hour"
        else:
            callback_due = "Today"

        session = {
            "id": _new_id("cgs"),
            "caller_name": display_caller,
            "phone": (phone or "").strip(),
            "tier": tier,
            "trigger": trigger,
            "greeting_spoken": greet_info["greeting"],
            "transcript": (transcript or "").strip(),
            "summary": summary,
            "call_reason": reason,
            "is_emergency": emerg["is_emergency"],
            "urgency": emerg["urgency"],
            "emergency_keywords": emerg["matched_keywords"],
            "callback_due": callback_due,
            "callback_status": "pending",
            "provider": provider,
            "created_at": _utc_now_iso(),
        }

        with self._lock:
            self._state["sessions"].insert(0, session)
            self._state["sessions"] = self._state["sessions"][:80]
            self._save()

        # Fan out cleanly to CommsHub and Cloud Core iPhone push queue if service provided
        if service is not None:
            comms = getattr(service, "comms_hub", None)
            if comms is not None:
                try:
                    if hasattr(comms, "log_call"):
                        comms.log_call(
                            caller=display_caller,
                            phone=phone,
                            direction="incoming",
                            status="screened",
                            note=summary,
                            source="call_guardian",
                        )
                    if hasattr(comms, "log_voicemail_note"):
                        comms.log_voicemail_note(
                            caller=display_caller,
                            phone=phone,
                            note=transcript or summary,
                            source="call_guardian",
                        )
                except Exception:
                    pass
            cloud = getattr(service, "cloud_bridge", None)
            if cloud is not None and hasattr(cloud, "send_mobile_notification"):
                try:
                    prio = "critical" if (emerg["is_emergency"] or tier == "vip") else "normal"
                    title = (
                        f"EMERGENCY Call: {display_caller}"
                        if emerg["is_emergency"]
                        else f"ULTRON Screened Call: {display_caller}"
                    )
                    cloud.send_mobile_notification(title=title, body=summary, priority=prio)
                except Exception:
                    pass

        return dict(session)

    def resolve_callback(self, session_id: str, status: str = "completed") -> dict[str, Any] | None:
        final_status = "completed" if status not in {"completed", "dismissed"} else status
        with self._lock:
            for s in self._state["sessions"]:
                if s.get("id") == session_id:
                    s["callback_status"] = final_status
                    s["resolved_at"] = _utc_now_iso()
                    self._save()
                    return dict(s)
        return None

    def build_twiml_incoming(
        self,
        caller_name: str = "",
        phone: str = "",
        gather_action_url: str = "/api/call-guardian/webhook/gather",
    ) -> str:
        greet_info = self.build_greeting(caller_name=caller_name, phone=phone)
        with self._lock:
            voice = str(self._state.get("voice_name") or "Polly.Matthew")
        g_esc = xml_escape(greet_info["greeting"])
        a_esc = xml_escape(gather_action_url, {'"': "&quot;"})
        v_esc = xml_escape(voice, {'"': "&quot;"})
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            f'<Gather input="speech" action="{a_esc}" method="POST" speechTimeout="auto">'
            f'<Say voice="{v_esc}">{g_esc}</Say>'
            "</Gather>"
            f'<Say voice="{v_esc}">I did not catch a message. I will still let the owner know you called. Goodbye.</Say>'
            "</Response>"
        )

    def build_twiml_confirmation(self, is_emergency: bool = False) -> str:
        with self._lock:
            owner = str(self._state.get("owner_name") or "Shannu")
            voice = str(self._state.get("voice_name") or "Polly.Matthew")
        msg = (
            f"Understood — this sounds urgent. I am sending an immediate emergency alert to {owner} right now. Goodbye."
            if is_emergency
            else f"Thank you! I have recorded your message and summarized it for {owner}. He will get back to you soon. Goodbye."
        )
        v_esc = xml_escape(voice, {'"': "&quot;"})
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            f'<Say voice="{v_esc}">{xml_escape(msg)}</Say>'
            "</Response>"
        )

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            snap = json.loads(json.dumps(self._state))
        pending_cb = len([s for s in snap["sessions"] if s.get("callback_status") == "pending"])
        emerg_cnt = len([s for s in snap["sessions"] if s.get("is_emergency")])
        return {
            "config": self.get_config(),
            "approaches": CALL_APPROACHES,
            "contacts": snap["contacts"],
            "sessions": snap["sessions"][:40],
            "pending_callbacks_count": pending_cb,
            "emergency_count": emerg_cnt,
            "webhooks": {
                "cloud_incoming": "/cloud/telephony/incoming",
                "cloud_gather": "/cloud/telephony/gather",
                "desktop_incoming": "/api/call-guardian/webhook/incoming",
                "desktop_gather": "/api/call-guardian/webhook/gather",
            },
        }
