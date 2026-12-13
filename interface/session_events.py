"""Native Windows power (sleep/resume) and session (lock/unlock) event monitor."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
from ctypes import wintypes
import logging
import os
import time

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

_log = logging.getLogger("ultron.interface.session")

WM_POWERBROADCAST = 0x0218
PBT_APMSUSPEND = 0x0004
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012

WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
NOTIFY_FOR_THIS_SESSION = 0


class _SessionSignalBridge(QObject):
    resumed = Signal(str)  # reason: "power_resume" | "session_unlock"


class WindowsSessionMonitor(QAbstractNativeEventFilter):
    """Detects Windows sleep/resume and lock/unlock events with resume debouncing."""

    def __init__(
        self,
        debounce_seconds: float = 15.0,
        time_fn: Callable[[], float] | None = None,
    ) -> None:
        super().__init__()
        self.signals = _SessionSignalBridge()
        self.resumed = self.signals.resumed
        self._debounce_seconds = max(1.0, float(debounce_seconds))
        self._time_fn = time_fn or time.monotonic
        self._was_away = False
        self._last_resume_at = -1e9
        self._registered_hwnd: int | None = None

    def register_window(self, hwnd: int) -> bool:
        if os.name != "nt" or not hwnd or self._registered_hwnd is not None:
            return False
        try:
            ok = bool(ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION))
            if ok:
                self._registered_hwnd = int(hwnd)
                _log.info("Registered Windows session lock/unlock monitor.")
            return ok
        except Exception as exc:
            _log.warning("Could not register Windows session notification: %s", exc)
            return False

    def unregister_window(self) -> None:
        if os.name != "nt" or self._registered_hwnd is None:
            return
        try:
            ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(self._registered_hwnd)
        except Exception:
            pass
        self._registered_hwnd = None

    def handle_win_message(self, message: int, wparam: int) -> str | None:
        """Process a Win32 message code/wParam; returns 'away', 'resumed', or None."""
        msg_id = int(message)
        wp = int(wparam)

        if (msg_id == WM_POWERBROADCAST and wp == PBT_APMSUSPEND) or (
            msg_id == WM_WTSSESSION_CHANGE and wp == WTS_SESSION_LOCK
        ):
            self._was_away = True
            return "away"

        reason = ""
        if msg_id == WM_POWERBROADCAST and wp in {PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC}:
            reason = "power_resume"
        elif msg_id == WM_WTSSESSION_CHANGE and wp == WTS_SESSION_UNLOCK:
            reason = "session_unlock"

        if not reason:
            return None

        now = self._time_fn()
        if (now - self._last_resume_at) < self._debounce_seconds:
            return None

        self._last_resume_at = now
        self._was_away = False
        self.resumed.emit(reason)
        return "resumed"

    def nativeEventFilter(self, eventType, message):  # noqa: N802, N803
        if os.name != "nt":
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
            self.handle_win_message(msg.message, msg.wParam)
        except Exception:
            pass
        return False, 0
