"""Unified WhatsApp Messages, Call Logs, and On-Command Busy Call Screening for ULTRON OS."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import threading
import urllib.parse
import urllib.request
import uuid
from typing import Any
from xml.sax.saxutils import escape as xml_escape

_log = logging.getLogger("ultron.comms_hub")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _digits_or_clean(phone: str) -> str:
    raw = (phone or "").strip()
    cleaned = "".join(ch for ch in raw if ch in "+0123456789")
    return cleaned


class CommsHub:
    """Stores recent WhatsApp messages, phone call logs, caller notes, and on-command busy callbacks."""

    def __init__(self, storage_path: Path) -> None:
        self._storage_path = storage_path
        self._storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._whatsapp: list[dict[str, Any]] = []
        self._calls: list[dict[str, Any]] = []
        self._voicemails: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self._storage_path.exists():
            return
        try:
            raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                if isinstance(raw.get("whatsapp_messages"), list):
                    self._whatsapp = raw["whatsapp_messages"][:150]
                if isinstance(raw.get("call_logs"), list):
                    self._calls = raw["call_logs"][:150]
                if isinstance(raw.get("voicemail_notes"), list):
                    self._voicemails = raw["voicemail_notes"][:150]
        except Exception as exc:
            _log.warning("Failed to load comms_hub storage: %s", exc)

    def _save(self) -> None:
        try:
            payload = {
                "whatsapp_messages": self._whatsapp[:150],
                "call_logs": self._calls[:150],
                "voicemail_notes": self._voicemails[:150],
                "updated_at": _utc_now_iso(),
            }
            self._storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as exc:
            _log.warning("Failed to save comms_hub storage: %s", exc)

    def log_whatsapp(
        self,
        sender: str,
        text: str,
        phone: str = "",
        direction: str = "incoming",
        source: str = "iphone",
    ) -> dict[str, Any]:
        with self._lock:
            entry = {
                "id": f"wa_{uuid.uuid4().hex[:8]}",
                "kind": "whatsapp",
                "title": (sender or "Unknown").strip()[:80],
                "sender": (sender or "Unknown").strip()[:80],
                "phone": _digits_or_clean(phone),
                "body": (text or "").strip()[:1000],
                "direction": (direction or "incoming").strip().lower(),
                "status": "sent" if direction == "outgoing" else "received",
                "source": (source or "iphone").strip()[:32],
                "read": direction == "outgoing",
                "timestamp": _utc_now_iso(),
            }
            self._whatsapp.insert(0, entry)
            self._whatsapp = self._whatsapp[:150]
            self._save()
            return dict(entry)

    def log_call(
        self,
        caller: str,
        phone: str = "",
        direction: str = "incoming",
        status: str = "missed",
        note: str = "",
        duration_seconds: int = 0,
        source: str = "iphone",
    ) -> dict[str, Any]:
        with self._lock:
            norm_status = (status or "missed").strip().lower()
            entry = {
                "id": f"call_{uuid.uuid4().hex[:8]}",
                "kind": "call",
                "title": (caller or phone or "Unknown Caller").strip()[:80],
                "caller": (caller or phone or "Unknown Caller").strip()[:80],
                "phone": _digits_or_clean(phone),
                "body": (note or "").strip()[:1000],
                "direction": (direction or "incoming").strip().lower(),
                "status": norm_status,
                "duration_seconds": max(0, int(duration_seconds or 0)),
                "source": (source or "iphone").strip()[:32],
                "read": norm_status not in {"missed", "screened"},
                "timestamp": _utc_now_iso(),
            }
            self._calls.insert(0, entry)
            self._calls = self._calls[:150]
            self._save()
            return dict(entry)

    def save_voicemail_note(
        self,
        caller: str,
        phone: str = "",
        note: str = "",
        duration_seconds: int = 0,
        source: str = "iphone_voicemail",
    ) -> dict[str, Any]:
        with self._lock:
            clean_note = (note or "").strip()[:1000]
            entry = {
                "id": f"vm_{uuid.uuid4().hex[:8]}",
                "kind": "voicemail",
                "title": (caller or phone or "Caller").strip()[:80],
                "caller": (caller or phone or "Caller").strip()[:80],
                "phone": _digits_or_clean(phone),
                "body": clean_note,
                "direction": "incoming",
                "status": "voicemail_note",
                "duration_seconds": max(0, int(duration_seconds or 0)),
                "source": (source or "iphone_voicemail").strip()[:32],
                "read": False,
                "timestamp": _utc_now_iso(),
            }
            self._voicemails.insert(0, entry)
            self._voicemails = self._voicemails[:150]
            self._save()
            return dict(entry)

    def list_voicemail_notes(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(150, int(limit)))
        with self._lock:
            return [dict(x) for x in self._voicemails[:safe_limit]]

    def get_activity(self, kind: str | None = None, limit: int = 40) -> dict[str, Any]:
        with self._lock:
            lim = max(1, min(150, int(limit)))
            target_kind = (kind or "").strip().lower()
            wa_list = [dict(x) for x in self._whatsapp]
            call_list = [dict(x) for x in self._calls]
            vm_list = [dict(x) for x in self._voicemails]

            if target_kind == "whatsapp":
                merged = wa_list
            elif target_kind == "call":
                merged = call_list
            elif target_kind == "voicemail":
                merged = vm_list
            else:
                merged = wa_list + call_list + vm_list
                merged.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)

            unread_wa = sum(1 for x in wa_list if not x.get("read"))
            missed_calls = sum(1 for x in call_list if x.get("status") == "missed" and not x.get("read"))
            screened_calls = sum(1 for x in call_list if x.get("status") in {"screened", "busy_replied"})
            unread_vm = sum(1 for x in vm_list if not x.get("read"))

            return {
                "activities": merged[:lim],
                "whatsapp_messages": wa_list[:lim],
                "call_logs": call_list[:lim],
                "voicemail_notes": vm_list[:lim],
                "summary": {
                    "unread_whatsapp": unread_wa,
                    "missed_calls": missed_calls,
                    "screened_calls": screened_calls,
                    "total_whatsapp": len(wa_list),
                    "total_calls": len(call_list),
                    "voicemail_count": len(vm_list),
                    "unread_voicemails": unread_vm,
                    "total_unread": unread_wa + missed_calls + unread_vm,
                },
                "updated_at": _utc_now_iso(),
            }

    def get_summary(self) -> dict[str, int]:
        """Lightweight O(1)-copy summary for WebSocket telemetry heartbeats."""
        with self._lock:
            unread_wa = sum(1 for x in self._whatsapp if not x.get("read"))
            missed_calls = sum(1 for x in self._calls if x.get("status") == "missed" and not x.get("read"))
            screened_calls = sum(1 for x in self._calls if x.get("status") in {"screened", "busy_replied"})
            unread_vm = sum(1 for x in self._voicemails if not x.get("read"))
            return {
                "unread_whatsapp": unread_wa,
                "missed_calls": missed_calls,
                "screened_calls": screened_calls,
                "total_whatsapp": len(self._whatsapp),
                "total_calls": len(self._calls),
                "voicemail_count": len(self._voicemails),
                "unread_voicemails": unread_vm,
                "total_unread": unread_wa + missed_calls + unread_vm,
            }

    def mark_read(self, kind: str | None = None) -> dict[str, Any]:
        with self._lock:
            target = (kind or "").strip().lower()
            if not target or target == "whatsapp":
                for item in self._whatsapp:
                    item["read"] = True
            if not target or target == "call":
                for item in self._calls:
                    item["read"] = True
            if not target or target == "voicemail":
                for item in self._voicemails:
                    item["read"] = True
            self._save()
            return self.get_activity(kind=kind)

    def delete_entry(self, entry_id: str) -> bool:
        with self._lock:
            before_wa = len(self._whatsapp)
            self._whatsapp = [x for x in self._whatsapp if x.get("id") != entry_id]
            if len(self._whatsapp) < before_wa:
                self._save()
                return True
            before_calls = len(self._calls)
            self._calls = [x for x in self._calls if x.get("id") != entry_id]
            if len(self._calls) < before_calls:
                self._save()
                return True
            before_vm = len(self._voicemails)
            self._voicemails = [x for x in self._voicemails if x.get("id") != entry_id]
            if len(self._voicemails) < before_vm:
                self._save()
                return True
            return False

    @staticmethod
    def build_busy_greeting(caller: str = "", operator_name: str = "Shannu") -> str:
        op = (operator_name or "Shannu").strip() or "Shannu"
        who = f" {caller.strip()}" if caller and caller.strip() else ""
        return (
            f"Hello{who}, this is ULTRON, {op}'s AI assistant. "
            f"{op} is busy right now — please leave a message after the tone and I will deliver it to him right away."
        )

    def trigger_busy_callback(
        self,
        caller: str = "",
        phone: str = "",
        operator_name: str = "Shannu",
        custom_message: str = "",
        send_twilio: bool = False,
    ) -> dict[str, Any]:
        """On explicit user command ONLY: prepare busy callback & optionally place a Twilio AI voice call."""
        spoken = (custom_message or "").strip() or self.build_busy_greeting(caller=caller, operator_name=operator_name)
        digits = _digits_or_clean(phone)
        encoded = urllib.parse.quote(spoken)

        entry = self.log_call(
            caller=caller or digits or "Caller",
            phone=digits,
            direction="outgoing",
            status="busy_replied",
            note=spoken,
            source="busy_callback",
        )

        actions = {
            "tel_url": f"tel://{digits}" if digits else "tel://",
            "sms_url": f"sms:{digits}&body={encoded}" if digits else "",
            "whatsapp_url": f"https://wa.me/{digits.lstrip('+')}?text={encoded}" if digits else "",
        }

        twilio_sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
        twilio_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
        twilio_from = os.getenv("TWILIO_FROM_NUMBER", "").strip()

        if send_twilio and digits and twilio_sid and twilio_token and twilio_from:
            try:
                twiml = f"<Response><Say voice='Polly.Matthew'>{xml_escape(spoken)}</Say></Response>"
                form = urllib.parse.urlencode(
                    {
                        "To": digits,
                        "From": twilio_from,
                        "Twiml": twiml,
                    }
                ).encode("utf-8")
                auth_b64 = base64.b64encode(f"{twilio_sid}:{twilio_token}".encode("utf-8")).decode("ascii")
                req = urllib.request.Request(
                    f"https://api.twilio.com/2010-04-01/Accounts/{twilio_sid}/Calls.json",
                    data=form,
                    method="POST",
                    headers={
                        "Authorization": f"Basic {auth_b64}",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    tw_res = json.loads(resp.read().decode("utf-8"))
                return {
                    "ok": True,
                    "mode": "twilio_voice_call",
                    "call_sid": tw_res.get("sid", ""),
                    "spoken_message": spoken,
                    "entry": entry,
                    "actions": actions,
                    "activity": self.get_activity(),
                }
            except Exception as exc:
                _log.warning("Twilio busy callback failed (%s); falling back to iPhone assisted links", exc)

        return {
            "ok": True,
            "mode": "iphone_assisted",
            "spoken_message": spoken,
            "entry": entry,
            "actions": actions,
            "activity": self.get_activity(),
        }

    def format_activity_summary(self) -> str:
        snap = self.get_activity(limit=5)
        s = snap["summary"]
        lines = [
            f"Recent Comms Activity: {s['total_whatsapp']} WhatsApp ({s['unread_whatsapp']} unread) and {s['total_calls']} calls ({s['missed_calls']} missed)."
        ]
        for item in snap["activities"][:4]:
            kind_lbl = "WhatsApp" if item["kind"] == "whatsapp" else f"Call ({item.get('status', 'logged')})"
            body = f": {item['body'][:90]}" if item.get("body") else ""
            lines.append(f"• {kind_lbl} — {item['title']}{body}")
        return "\n".join(lines)

    def format_voicemail_summary(self, limit: int = 6) -> str:
        notes = self.list_voicemail_notes(limit=limit)
        if not notes:
            return "No caller voicemail notes stored in the database yet, Shannu."
        lines = [f"Caller Voicemail Notes in Database ({len(notes)}):"]
        for item in notes:
            phone = f" ({item['phone']})" if item.get("phone") else ""
            lines.append(f"• {item['title']}{phone}: {item.get('body') or '(no transcript)'}")
        return "\n".join(lines)
