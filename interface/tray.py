"""Windows System Tray icon, native taskbar icon helpers, and background menu for ULTRON OS."""

from collections.abc import Callable
import ctypes
import os
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from interface.theme import BG_OBSIDIAN

_ROOT_DIR = Path(__file__).resolve().parent.parent


def get_ultron_icon_path() -> Path:
    """Return path to the primary multi-resolution ULTRON Windows icon."""
    ico = _ROOT_DIR / "assets" / "ultron.ico"
    if ico.exists():
        return ico
    return _ROOT_DIR / "assets" / "ultron.png"


def set_windows_app_id(app_id: str = "Shannu.Ultron.OS.7") -> None:
    """Register an explicit AppUserModelID before QApplication so Windows groups under ULTRON's icon."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def apply_native_window_icon(hwnd: int, icon_path: Path | None = None) -> None:
    """Send WM_SETICON directly to a Win32 HWND so frameless windows show ULTRON's .ico on the taskbar."""
    if os.name != "nt" or not hwnd:
        return
    target = icon_path or get_ultron_icon_path()
    if not target.exists() or target.suffix.lower() != ".ico":
        return
    try:
        user32 = ctypes.windll.user32
        image_icon = 1
        lr_loadfromfile = 0x0010
        wm_seticon = 0x0080
        icon_small = 0
        icon_big = 1

        hicon_big = user32.LoadImageW(0, str(target), image_icon, 48, 48, lr_loadfromfile)
        hicon_small = user32.LoadImageW(0, str(target), image_icon, 16, 16, lr_loadfromfile)
        if hicon_big:
            user32.SendMessageW(hwnd, wm_seticon, icon_big, hicon_big)
        if hicon_small:
            user32.SendMessageW(hwnd, wm_seticon, icon_small, hicon_small)
    except Exception:
        pass


def create_ultron_icon(size: int = 64) -> QIcon:
    """Load the custom multi-resolution ULTRON icon, with obsidian-gold-crimson fallback."""
    icon_path = get_ultron_icon_path()
    if icon_path.exists():
        icon = QIcon(str(icon_path))
        if not icon.isNull():
            return icon

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    c = size / 2.0
    r = size * 0.44
    painter.setBrush(QColor(BG_OBSIDIAN))
    painter.setPen(QPen(QColor("#FFB830"), max(2.0, size * 0.06)))
    painter.drawEllipse(QPointF(c, c), r, r)

    painter.setBrush(QColor("#E82A38"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(QPointF(c, c), size * 0.16, size * 0.16)

    painter.setBrush(QColor("#FFE08A"))
    painter.drawEllipse(QPointF(c, c), size * 0.09, size * 0.09)
    painter.end()
    return QIcon(pixmap)


class UltronSystemTray(QSystemTrayIcon):
    """Persistent Windows tray controller for background operation."""

    def __init__(
        self,
        on_toggle_hud: Callable[[], None],
        on_listen_now: Callable[[], None],
        on_toggle_wake: Callable[[bool], None],
        on_toggle_tts: Callable[[bool], None],
        on_quit: Callable[[], None],
        wake_initial: bool = False,
        tts_initial: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(create_ultron_icon(), parent)
        self.setToolTip("ULTRON OS v7.0 — Native Background AI (Ctrl+Alt+U)")

        self._on_toggle_hud = on_toggle_hud
        menu = QMenu()

        toggle_action = QAction("Show / Hide ULTRON HUD (Ctrl+Alt+U)", menu)
        toggle_action.triggered.connect(on_toggle_hud)
        menu.addAction(toggle_action)

        listen_action = QAction("Listen Now (Voice Command)", menu)
        listen_action.triggered.connect(on_listen_now)
        menu.addAction(listen_action)

        menu.addSeparator()

        self.wake_action = QAction("Wake Word ('Hey Ultron')", menu)
        self.wake_action.setCheckable(True)
        self.wake_action.setChecked(wake_initial)
        self.wake_action.toggled.connect(on_toggle_wake)
        menu.addAction(self.wake_action)

        self.tts_action = QAction("Voice Output (Edge TTS)", menu)
        self.tts_action.setCheckable(True)
        self.tts_action.setChecked(tts_initial)
        self.tts_action.toggled.connect(on_toggle_tts)
        menu.addAction(self.tts_action)

        menu.addSeparator()

        quit_action = QAction("Quit ULTRON", menu)
        quit_action.triggered.connect(on_quit)
        menu.addAction(quit_action)

        self.setContextMenu(menu)
        self.activated.connect(self._handle_activation)

    def _handle_activation(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in {
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        }:
            self._on_toggle_hud()
