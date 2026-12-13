"""Continuous, privacy-safe live screen observation and permission-gated action proposals."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import logging
import os
import re
import threading
import time
from typing import Any, Literal
import uuid

from PIL import Image, ImageGrab
from pydantic import BaseModel, Field

_log = logging.getLogger("ultron.vision.watcher")

_SENSITIVE_WINDOW_KEYWORDS: tuple[str, ...] = (
    "password",
    "bitwarden",
    "1password",
    "keepass",
    "lastpass",
    "dashlane",
    "credential",
    "incognito",
    "inprivate",
    "private browsing",
    "bank",
    "netbanking",
    "upi",
    "payment",
    "checkout",
    "otp",
    "authenticator",
)

_SELF_WINDOW_KEYWORDS: tuple[str, ...] = (
    "ultron os",
    "shannu command center",
)

_COPILOT_SCREEN_PROMPT = """
You are ULTRON's Live Screen Copilot observing Shannu's Windows 11 desktop.
Active window: {active_window}
Behavioral & recent context: {behavior_context}
Shannu has paused on this screen. Inspect the screenshot carefully and decide if Shannu stopped mid-task where you can help complete an action (for example: an unfinished coding problem/exercise on CodeTantra/LeetCode/VS Code, a compiler or runtime error on screen, a form or dialog waiting to be filled/submitted, an unanswered terminal error, or a command waiting to be typed/run).

Only suggest actions when there is a genuinely helpful, concrete next step. If Shannu is just reading a static article, watching video, or nothing actionable is needed, set "needs_help" to false.
Never invent destructive actions (no deleting files, shutting down, or purchasing anything).

Allowed action tools you may propose in "actions":
- type_text: {{"text": "...", "press_enter": false}}
- press_key: {{"key": "enter|tab|escape|...", "presses": 1}}
- press_hotkey: {{"keys": "ctrl+s"}}
- click_at_percent: {{"x_pct": 50.0, "y_pct": 50.0, "button": "left", "clicks": 1}}
- mouse_drag: {{"x1": 200, "y1": 200, "x2": 500, "y2": 400}}
- open_url: {{"url": "https://...", "browser": "chrome"}}
- web_search: {{"query": "...", "browser": "chrome"}}
- run_powershell: {{"command": "..."}}
- write_file: {{"path_str": "...", "content": "..."}}
- browser_control: {{"command": "refresh|back|new_tab|navigate", "url": "..."}}
- analyze_screen: {{"question": "..."}}

Return STRICT JSON only (no markdown fences, no extra prose):
{{
  "needs_help": true,
  "confidence": 0.92,
  "action_key": "short_snake_case_id",
  "screen_summary": "1-sentence summary of what is currently on screen",
  "detected_situation": "Short label of where Shannu paused",
  "suggestion_title": "Short 4-8 word action title",
  "explanation": "1-2 sentence explanation of how you will complete it for Shannu",
  "actions": [
    {{"tool": "<tool_name>", "args": {{}}}}
  ]
}}
""".strip()


class ScreenProposal(BaseModel):
    """Permission-gated action proposal generated when Shannu pauses on screen."""

    proposal_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    active_window: str = ""
    screen_summary: str = ""
    detected_situation: str = ""
    suggestion_title: str = ""
    explanation: str = ""
    actions: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float = 0.78
    action_key: str = ""
    status: Literal["pending", "approved", "dismissed", "executed", "failed"] = "pending"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    frame_signature: str = ""


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def get_active_window_title() -> str:
    """Return the active foreground Windows window title, or '' if unavailable."""
    if os.name != "nt":
        return ""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.strip()
    except Exception:
        return ""


def get_user_idle_seconds() -> float:
    """Return seconds since last keyboard or mouse input on Windows, or 0.0."""
    if os.name != "nt":
        return 0.0
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        tick_ms = int(kernel32.GetTickCount64()) & 0xFFFFFFFF
        elapsed_ms = (tick_ms - int(lii.dwTime)) & 0xFFFFFFFF
        return max(0.0, elapsed_ms / 1000.0)
    except Exception:
        return 0.0


def _is_sensitive_window(title: str) -> bool:
    lower = (title or "").strip().lower()
    if not lower:
        return False
    return any(kw in lower for kw in _SENSITIVE_WINDOW_KEYWORDS)


def _is_self_window(title: str) -> bool:
    lower = (title or "").strip().lower()
    if not lower:
        return False
    return any(kw in lower for kw in _SELF_WINDOW_KEYWORDS)


def _default_capture_frame() -> tuple[bytes, bytes, str]:
    """Capture live screen into RAM as JPEG bytes, 64x36 grayscale thumb bytes, and signature."""
    image = ImageGrab.grab()
    if image.mode != "RGB":
        image = image.convert("RGB")
    if image.width > 1280:
        new_h = max(1, int(round(image.height * (1280.0 / float(image.width)))))
        image = image.resize((1280, new_h), Image.Resampling.LANCZOS)

    buf = BytesIO()
    image.save(buf, format="JPEG", quality=72, optimize=False)
    jpeg_bytes = buf.getvalue()

    thumb = image.convert("L").resize((64, 36), Image.Resampling.BILINEAR)
    thumb_bytes = thumb.tobytes()
    signature = hashlib.sha1(thumb_bytes).hexdigest()[:16]
    return jpeg_bytes, thumb_bytes, signature


def _thumbnail_diff(prev_thumb: bytes | None, curr_thumb: bytes) -> float:
    """Compute normalized mean absolute difference (0.0..1.0) between equal-sized thumbnails."""
    if not prev_thumb or len(prev_thumb) != len(curr_thumb):
        return 1.0
    total = sum(abs(a - b) for a, b in zip(prev_thumb, curr_thumb))
    return total / (len(curr_thumb) * 255.0)


def _parse_copilot_json(raw_text: str) -> dict[str, Any] | None:
    """Parse JSON returned by the Vision LLM, tolerating markdown fences or surrounding text."""
    text = (raw_text or "").strip()
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return None
    return None


class ScreenWatcher:
    """Continuously samples the live desktop in RAM and proposes permission-gated actions on pause."""

    def __init__(
        self,
        analyze_frame: Callable[[str, bytes, str], Any],
        on_proposal: Callable[[ScreenProposal], None],
        is_paused: Callable[[], bool] | None = None,
        sample_interval_seconds: float = 2.5,
        pause_threshold_seconds: float = 8.0,
        cooldown_seconds: float = 35.0,
        capture_fn: Callable[[], tuple[bytes, bytes, str]] | None = None,
        window_fn: Callable[[], str] | None = None,
        idle_fn: Callable[[], float] | None = None,
        time_fn: Callable[[], float] | None = None,
        on_window_change: Callable[[str], None] | None = None,
        context_provider: Callable[[str], str] | None = None,
    ) -> None:
        self._analyze_frame = analyze_frame
        self._on_proposal = on_proposal
        self._is_paused = is_paused or (lambda: False)
        self._sample_interval = max(0.5, float(sample_interval_seconds))
        self._pause_threshold = max(1.0, float(pause_threshold_seconds))
        self._cooldown_seconds = max(5.0, float(cooldown_seconds))
        self._capture_fn = capture_fn or _default_capture_frame
        self._window_fn = window_fn or get_active_window_title
        self._idle_fn = idle_fn or get_user_idle_seconds
        self._time_fn = time_fn or time.monotonic
        self._on_window_change = on_window_change
        self._context_provider = context_provider

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False

        self._latest_frame_jpeg: bytes | None = None
        self._prev_thumb: bytes | None = None
        self._active_window = ""
        self._idle_seconds = 0.0
        self._screen_static_seconds = 0.0
        self._last_step_at: float | None = None
        self._last_proposal_at: float = -1e9
        self._last_analyzed_signature = ""
        self._dismissed_signatures: set[str] = set()
        self._pending_proposal: ScreenProposal | None = None
        self._last_summary = ""
        self._paused_reason = ""
        self._frame_count = 0

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._stop_event.clear()
            self._running = True
            self._paused_reason = ""
            self._thread = threading.Thread(target=self._loop, daemon=True, name="ultron-screen-watcher")
            self._thread.start()
            _log.info(
                "ScreenWatcher started (interval=%.1fs, pause_threshold=%.1fs)",
                self._sample_interval,
                self._pause_threshold,
            )

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            self._stop_event.set()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        _log.info("ScreenWatcher stopped.")

    def set_config(
        self,
        enabled: bool | None = None,
        pause_threshold_seconds: float | None = None,
        sample_interval_seconds: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if pause_threshold_seconds is not None:
                self._pause_threshold = max(2.0, float(pause_threshold_seconds))
            if sample_interval_seconds is not None:
                self._sample_interval = max(0.5, float(sample_interval_seconds))
        if enabled is True:
            self.start()
        elif enabled is False:
            self.stop()
        return self.get_status()

    def get_latest_frame(self) -> bytes | None:
        with self._lock:
            return self._latest_frame_jpeg

    def get_pending_proposal(self) -> ScreenProposal | None:
        with self._lock:
            if self._pending_proposal is not None and self._pending_proposal.status == "pending":
                return self._pending_proposal
            return None

    def resolve_proposal(self, proposal_id: str, approved: bool) -> ScreenProposal | None:
        with self._lock:
            prop = self._pending_proposal
            if prop is None or prop.proposal_id != proposal_id:
                return None
            prop.status = "approved" if approved else "dismissed"
            if not approved and prop.frame_signature:
                self._dismissed_signatures.add(prop.frame_signature)
                if len(self._dismissed_signatures) > 50:
                    self._dismissed_signatures = set(list(self._dismissed_signatures)[-25:])
            self._pending_proposal = None
            return prop

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            pending = (
                self._pending_proposal.model_dump(mode="json")
                if self._pending_proposal is not None and self._pending_proposal.status == "pending"
                else None
            )
            return {
                "enabled": self._running,
                "sample_interval_seconds": self._sample_interval,
                "pause_threshold_seconds": self._pause_threshold,
                "active_window": self._active_window,
                "idle_seconds": round(self._idle_seconds, 1),
                "screen_static_seconds": round(self._screen_static_seconds, 1),
                "last_summary": self._last_summary,
                "paused_reason": self._paused_reason,
                "frame_count": self._frame_count,
                "has_live_frame": self._latest_frame_jpeg is not None,
                "pending_proposal": pending,
            }

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.step_once(force_analyze=False)
            except Exception as exc:
                _log.debug("ScreenWatcher cycle skipped: %s", exc)
            self._stop_event.wait(self._sample_interval)

    def step_once(self, force_analyze: bool = False) -> ScreenProposal | None:
        """Sample one screen frame, track user pause state, and inspect if warranted."""
        now = self._time_fn()
        if not force_analyze and self._is_paused():
            with self._lock:
                self._paused_reason = "busy_or_sleeping"
            return None

        active_window = self._window_fn()
        idle_sec = float(self._idle_fn() or 0.0)

        if _is_sensitive_window(active_window):
            with self._lock:
                self._active_window = active_window
                self._idle_seconds = idle_sec
                self._latest_frame_jpeg = None
                self._paused_reason = "sensitive_window"
            return None

        jpeg_bytes, thumb_bytes, frame_sig = self._capture_fn()

        with self._lock:
            prev_window = self._active_window
            elapsed = (now - self._last_step_at) if self._last_step_at is not None else 0.0
            self._last_step_at = now
            diff = _thumbnail_diff(self._prev_thumb, thumb_bytes)
            self._prev_thumb = thumb_bytes
            self._latest_frame_jpeg = jpeg_bytes
            self._frame_count += 1
            self._active_window = active_window
            self._idle_seconds = idle_sec

            if diff < 0.018:
                self._screen_static_seconds += max(0.0, elapsed)
            else:
                self._screen_static_seconds = 0.0

            if _is_self_window(active_window) and not force_analyze:
                self._paused_reason = "ultron_window"
                return None

            window_changed = bool(active_window and active_window != prev_window and not _is_self_window(active_window))

            self._paused_reason = ""
            effective_idle = idle_sec if idle_sec > 0 else self._screen_static_seconds

            skip_analysis = False
            if not force_analyze:
                if self._pending_proposal is not None and self._pending_proposal.status == "pending":
                    skip_analysis = True
                elif effective_idle < self._pause_threshold:
                    skip_analysis = True
                elif frame_sig in self._dismissed_signatures or frame_sig == self._last_analyzed_signature:
                    skip_analysis = True
                elif (now - self._last_proposal_at) < self._cooldown_seconds:
                    skip_analysis = True

        if window_changed and self._on_window_change is not None:
            try:
                self._on_window_change(active_window)
            except Exception as exc:
                _log.debug("on_window_change callback failed: %s", exc)

        if skip_analysis:
            return None

        behavior_ctx = "none"
        if self._context_provider is not None:
            try:
                behavior_ctx = self._context_provider(active_window) or "none"
            except Exception:
                behavior_ctx = "none"

        prompt = _COPILOT_SCREEN_PROMPT.format(
            active_window=active_window or "Desktop",
            behavior_context=behavior_ctx,
        )
        resp = self._analyze_frame(prompt, jpeg_bytes, "image/jpeg")
        raw_text = getattr(resp, "text", resp)
        provider = getattr(resp, "provider", "vision")
        if provider == "offline":
            return None

        parsed = _parse_copilot_json(str(raw_text or ""))
        if parsed is None:
            with self._lock:
                self._last_analyzed_signature = frame_sig
            return None

        summary = str(parsed.get("screen_summary") or "").strip()
        with self._lock:
            if summary:
                self._last_summary = summary
            self._last_analyzed_signature = frame_sig

        if not parsed.get("needs_help"):
            return None

        raw_actions = parsed.get("actions") or []
        valid_actions: list[dict[str, Any]] = []
        if isinstance(raw_actions, list):
            for item in raw_actions:
                if isinstance(item, dict) and item.get("tool"):
                    valid_actions.append(
                        {
                            "tool": str(item["tool"]).strip(),
                            "args": item.get("args") if isinstance(item.get("args"), dict) else {},
                        }
                    )
        if not valid_actions:
            return None

        try:
            raw_conf = float(parsed.get("confidence", 0.78))
        except (TypeError, ValueError):
            raw_conf = 0.78
        confidence = round(max(0.0, min(1.0, raw_conf)), 3)
        raw_action_key = str(parsed.get("action_key") or "").strip().lower()
        action_key = re.sub(r"[^a-z0-9_]+", "_", raw_action_key).strip("_") or (
            re.sub(r"[^a-z0-9_]+", "_", str(parsed.get("suggestion_title") or "screen_action").lower()).strip("_")
        )

        proposal = ScreenProposal(
            active_window=active_window or "Desktop",
            screen_summary=summary or "Paused mid-task on screen.",
            detected_situation=str(parsed.get("detected_situation") or "Paused task detected").strip(),
            suggestion_title=str(parsed.get("suggestion_title") or "Complete current task").strip(),
            explanation=str(parsed.get("explanation") or summary or "Ready to complete the next step.").strip(),
            actions=valid_actions,
            confidence=confidence,
            action_key=action_key,
            frame_signature=frame_sig,
        )

        with self._lock:
            self._pending_proposal = proposal
            self._last_proposal_at = now

        try:
            self._on_proposal(proposal)
        except Exception as exc:
            _log.warning("on_proposal callback error: %s", exc)
        return proposal
