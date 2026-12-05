"""Native Windows global hotkey registration (Ctrl+Alt+U) for summoning ULTRON HUD."""

import ctypes
from ctypes import wintypes
import logging
import os

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

_log = logging.getLogger("ultron.interface.hotkey")

_WM_HOTKEY = 0x0312
_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_NOREPEAT = 0x4000


class _HotkeySignalBridge(QObject):
    triggered = Signal()


class GlobalHotkeyFilter(QAbstractNativeEventFilter):
    """Registers a system-wide Windows hotkey and emits a Qt signal when pressed."""

    def __init__(self, hotkey_spec: str = "ctrl+alt+u", hotkey_id: int = 0x7001) -> None:
        super().__init__()
        self.signals = _HotkeySignalBridge()
        self.triggered = self.signals.triggered
        self._hotkey_spec = hotkey_spec
        self._hotkey_id = hotkey_id
        self._registered = False

    def register(self) -> bool:
        if os.name != "nt" or self._registered:
            return False

        mods, vk = self._parse_hotkey(self._hotkey_spec)
        try:
            ok = bool(ctypes.windll.user32.RegisterHotKey(None, self._hotkey_id, mods | _MOD_NOREPEAT, vk))
            self._registered = ok
            if ok:
                _log.info("Registered global hotkey '%s'", self._hotkey_spec)
            else:
                _log.warning("Failed to register global hotkey '%s' (may already be in use)", self._hotkey_spec)
            return ok
        except Exception as exc:
            _log.warning("Hotkey registration error: %s", exc)
            return False

    def unregister(self) -> None:
        if os.name == "nt" and self._registered:
            try:
                ctypes.windll.user32.UnregisterHotKey(None, self._hotkey_id)
            except Exception:
                pass
            self._registered = False

    @staticmethod
    def _parse_hotkey(spec: str) -> tuple[int, int]:
        parts = [part.strip().lower() for part in spec.split("+") if part.strip()]
        mods = 0
        key_char = "u"
        for part in parts:
            if part in {"ctrl", "control"}:
                mods |= _MOD_CONTROL
            elif part == "alt":
                mods |= _MOD_ALT
            elif len(part) == 1:
                key_char = part
        if mods == 0:
            mods = _MOD_CONTROL | _MOD_ALT
        return mods, ord(key_char.upper())

    def nativeEventFilter(self, eventType, message):  # noqa: N802, N803
        if not self._registered or os.name != "nt":
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == _WM_HOTKEY and msg.wParam == self._hotkey_id:
                self.signals.triggered.emit()
                return True, 0
        except Exception:
            pass
        return False, 0
