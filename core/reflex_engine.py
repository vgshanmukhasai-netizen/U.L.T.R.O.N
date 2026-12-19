"""Layer 1 ULTRON Reflex Engine — sub-5ms local commands & instant replies.

Separates fast, deterministic local tasks (time, date, battery, CPU/RAM, volume,
brightness, media, allowlisted apps) from Layer 2 Intelligence (LLM reasoning,
coding, planning, research, compound commands).
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
import re
import threading
import time
from typing import Any

from core.system_intel import get_system_snapshot

_WAKE_PREFIX_RE = re.compile(r"^\s*(?:hey\s+ultron|hi\s+ultron|ultron)[,:\s]+", re.IGNORECASE)

_COMPOUND_OR_INTEL_RE = re.compile(
    r"(?:"
    r"\b(?:and|then|after\s+that|also|while|because|start\s+doing|explain|debug|write|summarize|plan|research|compare|analyze|fix|why|how)\b"
    r"|;"
    r")",
    re.IGNORECASE,
)

_TIME_CMDS = {"what time is it", "current time", "time now", "tell me the time", "what is the time", "time"}
_DATE_CMDS = {"what date is it", "today's date", "todays date", "what day is today", "what is the date", "date"}
_PING_CMDS = {"ping", "are you there", "you awake", "hey", "hi"}
_BATTERY_CMDS = {"check battery", "battery status", "battery level", "battery", "how much battery"}
_CPU_CMDS = {"cpu usage", "check cpu", "cpu status", "ram usage", "check ram", "memory usage"}

_VOL_SET_RE = re.compile(r"^(?:set\s+)?volume(?:\s+to)?\s+(\d{1,3})\s*%?$", re.IGNORECASE)
_BRI_SET_RE = re.compile(r"^(?:set\s+)?(?:screen\s+|display\s+)?brightness(?:\s+to)?\s+(\d{1,3})\s*%?$", re.IGNORECASE)
_OPEN_APP_RE = re.compile(r"^(?:open|launch)\s+([a-z0-9 ._-]{2,24})$", re.IGNORECASE)

_INSTANT_APPS: dict[str, str] = {
    "notepad": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "chrome": "chrome",
    "vs code": "vscode",
    "vscode": "vscode",
    "terminal": "terminal",
    "powershell": "powershell",
    "settings": "settings",
    "explorer": "explorer",
    "file explorer": "explorer",
}


def _normalize(text: str) -> str:
    stripped = _WAKE_PREFIX_RE.sub("", (text or "").strip())
    return re.sub(r"\s+", " ", stripped.lower().rstrip(".!?")).strip()


class ReflexEngine:
    """Thread-safe Layer 1 local reflex router with real latency & API-savings counters."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._reflex_hits = 0
        self._intel_escalations = 0
        self._api_calls_saved = 0
        self._reflex_latencies_ms: deque[float] = deque(maxlen=50)
        self._recent_events: deque[dict[str, Any]] = deque(maxlen=25)

    def classify_layer(self, text: str) -> dict[str, Any]:
        norm = _normalize(text)
        if not norm:
            return {
                "layer": "layer_2_intelligence",
                "intent": "empty",
                "reason": "Empty input",
                "saves_api_call": False,
            }

        if _COMPOUND_OR_INTEL_RE.search(norm):
            return {
                "layer": "layer_2_intelligence",
                "intent": "complex_or_compound",
                "reason": "Compound or reasoning keywords detected — escalated to Layer 2 AI.",
                "saves_api_call": False,
            }

        if norm in _TIME_CMDS:
            return {"layer": "layer_1_reflex", "intent": "time", "reason": "Instant local clock readout.", "saves_api_call": True}
        if norm in _DATE_CMDS:
            return {"layer": "layer_1_reflex", "intent": "date", "reason": "Instant local calendar date.", "saves_api_call": True}
        if norm in _PING_CMDS:
            return {"layer": "layer_1_reflex", "intent": "ping", "reason": "Instant local presence check.", "saves_api_call": True}
        if norm in _BATTERY_CMDS:
            return {"layer": "layer_1_reflex", "intent": "battery", "reason": "Instant local battery telemetry.", "saves_api_call": True}
        if norm in _CPU_CMDS:
            return {"layer": "layer_1_reflex", "intent": "system_stat", "reason": "Instant local CPU/RAM telemetry.", "saves_api_call": True}
        if norm in {"volume up", "turn up volume", "increase volume"}:
            return {"layer": "layer_1_reflex", "intent": "volume_up", "reason": "Direct OS volume control.", "saves_api_call": True}
        if norm in {"volume down", "turn down volume", "decrease volume"}:
            return {"layer": "layer_1_reflex", "intent": "volume_down", "reason": "Direct OS volume control.", "saves_api_call": True}
        if norm in {"mute volume", "mute"}:
            return {"layer": "layer_1_reflex", "intent": "volume_mute", "reason": "Direct OS mute toggle.", "saves_api_call": True}
        if norm in {"unmute volume", "unmute"}:
            return {"layer": "layer_1_reflex", "intent": "volume_unmute", "reason": "Direct OS unmute.", "saves_api_call": True}
        if _VOL_SET_RE.match(norm):
            return {"layer": "layer_1_reflex", "intent": "volume_set", "reason": "Direct OS volume set.", "saves_api_call": True}
        if norm in {"brightness up", "increase brightness"}:
            return {"layer": "layer_1_reflex", "intent": "brightness_up", "reason": "Direct display brightness.", "saves_api_call": True}
        if norm in {"brightness down", "decrease brightness"}:
            return {"layer": "layer_1_reflex", "intent": "brightness_down", "reason": "Direct display brightness.", "saves_api_call": True}
        if _BRI_SET_RE.match(norm):
            return {"layer": "layer_1_reflex", "intent": "brightness_set", "reason": "Direct display brightness set.", "saves_api_call": True}
        if norm in {"pause music", "resume music", "play pause", "pause", "next track", "next song", "previous track", "previous song"}:
            return {"layer": "layer_1_reflex", "intent": "media", "reason": "Direct media control.", "saves_api_call": True}

        m_app = _OPEN_APP_RE.match(norm)
        if m_app and m_app.group(1).strip().lower() in _INSTANT_APPS:
            return {"layer": "layer_1_reflex", "intent": "open_app", "reason": "Allowlisted local app launch.", "saves_api_call": True}

        return {
            "layer": "layer_2_intelligence",
            "intent": "general_ai",
            "reason": "Requires Layer 2 reasoning, memory, or agentic planning.",
            "saves_api_call": False,
        }

    def try_handle(
        self,
        text: str,
        controller: Any | None = None,
        now: datetime | None = None,
        execute_actions: bool = True,
    ) -> dict[str, Any] | None:
        t0 = time.perf_counter()
        info = self.classify_layer(text)
        if info["layer"] != "layer_1_reflex":
            return None

        norm = _normalize(text)
        intent = info["intent"]
        current = now or datetime.now()
        reply = ""

        if intent == "time":
            reply = f"It's {current.strftime('%I:%M %p').lstrip('0')} right now, Shannu."
        elif intent == "date":
            reply = f"Today is {current.strftime('%A, %B %d, %Y')}."
        elif intent == "ping":
            reply = "Right here, Shannu — Reflex Engine is instant and ready."
        elif intent == "battery":
            try:
                snap = get_system_snapshot()
                if snap.battery_percent is None:
                    reply = "Running on AC power — no battery percentage reported."
                else:
                    plug = "charging" if snap.battery_plugged else "on battery"
                    reply = f"Battery is at {snap.battery_percent:.0f}% ({plug})."
            except Exception:
                reply = "Couldn't read battery telemetry right now."
        elif intent == "system_stat":
            try:
                snap = get_system_snapshot()
                reply = f"CPU is at {snap.cpu_percent:.0f}% and RAM is at {snap.ram_percent:.0f}%."
            except Exception:
                reply = "Couldn't read CPU/RAM telemetry right now."
        elif intent in {"volume_up", "volume_down", "volume_mute", "volume_unmute", "volume_set"}:
            if not execute_actions or controller is None:
                reply = f"Reflex ready for {intent.replace('_', ' ')}."
            else:
                try:
                    if intent == "volume_up":
                        controller.change_volume(10)
                        reply = "Turned volume up."
                    elif intent == "volume_down":
                        controller.change_volume(-10)
                        reply = "Turned volume down."
                    elif intent == "volume_mute":
                        controller.mute_volume(True)
                        reply = "Volume muted."
                    elif intent == "volume_unmute":
                        controller.mute_volume(False)
                        reply = "Volume unmuted."
                    else:
                        pct = max(0, min(100, int(_VOL_SET_RE.match(norm).group(1))))  # type: ignore[union-attr]
                        controller.set_volume(pct)
                        reply = f"Volume set to {pct}%."
                except Exception as exc:
                    return None
        elif intent in {"brightness_up", "brightness_down", "brightness_set"}:
            if not execute_actions or controller is None:
                reply = f"Reflex ready for {intent.replace('_', ' ')}."
            else:
                try:
                    if intent == "brightness_set":
                        pct = max(5, min(100, int(_BRI_SET_RE.match(norm).group(1))))  # type: ignore[union-attr]
                        controller.set_brightness(pct)
                        reply = f"Brightness set to {pct}%."
                    elif intent == "brightness_up":
                        controller.set_brightness(85)
                        reply = "Brightness turned up."
                    else:
                        controller.set_brightness(35)
                        reply = "Brightness turned down."
                except Exception:
                    return None
        elif intent == "media":
            if not execute_actions or controller is None:
                reply = f"Reflex ready for media command '{norm}'."
            else:
                try:
                    action = "next" if "next" in norm else "prev" if "previous" in norm else "play_pause"
                    controller.media_control(action)
                    reply = "Done — media updated."
                except Exception:
                    return None
        elif intent == "open_app":
            m_app = _OPEN_APP_RE.match(norm)
            app_key = _INSTANT_APPS[m_app.group(1).strip().lower()]  # type: ignore[union-attr]
            if not execute_actions or controller is None:
                reply = f"Reflex ready to open {app_key}."
            else:
                try:
                    res = controller.open_app(app_key)
                    if getattr(res, "success", True):
                        reply = f"Opening {app_key}."
                    else:
                        return None
                except Exception:
                    return None
        else:
            return None

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        with self._lock:
            self._reflex_hits += 1
            self._api_calls_saved += 1
            self._reflex_latencies_ms.append(elapsed_ms)
            self._recent_events.appendleft(
                {
                    "text": (text or "")[:80],
                    "layer": "layer_1_reflex",
                    "intent": intent,
                    "latency_ms": elapsed_ms,
                }
            )
        return {
            "reply": reply,
            "intent": intent,
            "layer": "layer_1_reflex",
            "latency_ms": elapsed_ms,
            "saves_api_call": True,
        }

    def record_intelligence_escalation(self, text: str) -> None:
        with self._lock:
            self._intel_escalations += 1
            self._recent_events.appendleft(
                {
                    "text": (text or "")[:80],
                    "layer": "layer_2_intelligence",
                    "intent": "escalated",
                    "latency_ms": 0.0,
                }
            )

    def get_metrics(self) -> dict[str, Any]:
        with self._lock:
            lats = list(self._reflex_latencies_ms)
            avg_ms = round(sum(lats) / len(lats), 2) if lats else 0.0
            return {
                "reflex_hits": self._reflex_hits,
                "intelligence_escalations": self._intel_escalations,
                "api_calls_saved": self._api_calls_saved,
                "avg_reflex_ms": avg_ms,
                "recent_events": list(self._recent_events),
            }
