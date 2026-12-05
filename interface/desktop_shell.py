"""Native PySide6 QWebEngineView desktop shell hosting the React ULTRON OS UI."""

from __future__ import annotations

import ctypes
import logging
import os
import socket
import threading
import time

import httpx
from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QColor
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QSystemTrayIcon
import uvicorn

from config.persona import build_greeting
from config.settings import UltronSettings, get_settings
from core.api_server import UltronService, create_app
from core.brain import ProviderPreference
from core.logger import setup_logging
from interface.hotkey import GlobalHotkeyFilter
from interface.tray import (
    UltronSystemTray,
    apply_native_window_icon,
    create_ultron_icon,
    get_ultron_icon_path,
    set_windows_app_id,
)

_log = logging.getLogger("ultron.interface.shell")
_INSTANCE_SERVER_NAME = "ultron_os_v7_instance"


class _ShellBridge(QObject):
    summon_requested = Signal()
    window_action_requested = Signal(str)


def _find_available_port(preferred: int) -> int:
    for candidate in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", candidate)) != 0:
                return candidate
    return preferred


class UltronDesktopWindow(QMainWindow):
    """Frameless native Windows desktop container hosting the ULTRON React UI."""

    def __init__(self, url: str, service: UltronService) -> None:
        super().__init__()
        self._service = service
        self._force_quit = False
        self._tray_notified = False
        self._tray: UltronSystemTray | None = None
        self._pinned = False

        self.bridge = _ShellBridge(self)
        self.bridge.summon_requested.connect(self.summon)
        self.bridge.window_action_requested.connect(self._handle_window_action)

        self.setWindowTitle("ULTRON OS — Shannu Command Center")
        self.setWindowIcon(create_ultron_icon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("background: transparent;")
        self._fit_and_center_on_screen()
        apply_native_window_icon(int(self.winId()), get_ultron_icon_path())

        self.web_view = QWebEngineView(self)
        self.web_view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.web_view.setStyleSheet("background: transparent;")
        self.web_view.page().setBackgroundColor(Qt.GlobalColor.transparent)
        self.web_view.page().featurePermissionRequested.connect(self._grant_local_media_permission)
        self.web_view.setUrl(QUrl(url))
        self.setCentralWidget(self.web_view)
        self._enable_windows_liquid_glass()

    def _grant_local_media_permission(self, security_origin: QUrl, feature) -> None:
        from PySide6.QtWebEngineCore import QWebEnginePage

        host = (security_origin.host() or "").lower()
        allowed_features = {
            QWebEnginePage.Feature.MediaAudioCapture,
            QWebEnginePage.Feature.MediaVideoCapture,
            QWebEnginePage.Feature.MediaAudioVideoCapture,
            QWebEnginePage.Feature.Notifications,
        }
        policy = (
            QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
            if host in {"127.0.0.1", "localhost", ""} and feature in allowed_features
            else QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
        )
        self.web_view.page().setFeaturePermission(security_origin, feature, policy)

    def _enable_windows_liquid_glass(self) -> None:
        """Configure smooth rounded Win32 alpha compositing without DWM Acrylic dirty-rect flicker."""
        if os.name != "nt":
            return
        try:
            hwnd = int(self.winId())
            dwmapi = ctypes.windll.dwmapi
            dark_mode = ctypes.c_int(1)
            dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode))
            # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
            corner_pref = ctypes.c_int(2)
            dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))
        except Exception:
            pass

    def attach_tray(self, tray: UltronSystemTray) -> None:
        self._tray = tray

    def _fit_and_center_on_screen(self) -> None:
        self.setMinimumSize(960, 620)
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1360, 820)
            return
        avail = screen.availableGeometry()
        target_w = min(1420, max(980, avail.width() - 36))
        target_h = min(860, max(640, avail.height() - 46))
        self.resize(target_w, target_h)
        x = avail.x() + max(0, (avail.width() - target_w) // 2)
        y = avail.y() + max(0, (avail.height() - target_h) // 2)
        self.move(x, y)

    def set_always_on_top(self, pinned: bool) -> bool:
        self._pinned = pinned
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, pinned)
        if was_visible:
            self.show()
        return self._pinned

    def _handle_window_action(self, action: str) -> None:
        act = action.strip().lower()
        if act == "minimize":
            self.hide()
        elif act == "maximize":
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
        elif act == "close":
            self.close()
        elif act == "pin":
            self.set_always_on_top(not self._pinned)
        elif act == "drag":
            try:
                handle = self.windowHandle()
                if handle is not None:
                    handle.startSystemMove()
            except Exception:
                pass

    def handle_api_window_action(self, action: str) -> bool:
        act = action.strip().lower()
        if act == "pin":
            next_pin = not self._pinned
            self.bridge.window_action_requested.emit("pin")
            return next_pin
        self.bridge.window_action_requested.emit(act)
        return True

    def summon(self) -> None:
        self.showNormal()
        self.setWindowState(
            (self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive
        )
        if os.name == "nt":
            try:
                ctypes.windll.user32.SetForegroundWindow(int(self.winId()))
            except Exception:
                pass
        self.raise_()
        self.activateWindow()

    def toggle_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.summon()

    def request_quit(self) -> None:
        self._force_quit = True
        self._service.shutdown()
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._force_quit or self._tray is None:
            super().closeEvent(event)
            return

        event.ignore()
        self.hide()
        if not self._tray_notified:
            self._tray_notified = True
            self._tray.showMessage(
                "ULTRON OS v7.0",
                f"Running in the background. Say 'Hey Ultron' or press {self._service.settings.ultron_hotkey.upper()}.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )


def run_desktop_app(
    settings: UltronSettings | None = None,
    start_hidden: bool = False,
    provider_override: ProviderPreference | None = None,
) -> int:
    """Start the FastAPI backend + native PySide6 QWebEngineView ULTRON Command Center."""
    active_settings = settings or get_settings()
    setup_logging(active_settings.logs_dir, active_settings.ultron_log_level)
    set_windows_app_id()

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(create_ultron_icon())

    # Single-instance summon
    probe_socket = QLocalSocket()
    probe_socket.connectToServer(_INSTANCE_SERVER_NAME)
    if probe_socket.waitForConnected(250):
        if not start_hidden:
            probe_socket.write(b"SUMMON")
            probe_socket.waitForBytesWritten(250)
        probe_socket.disconnectFromServer()
        _log.info("Existing ULTRON instance detected; sent summon signal.")
        return 0

    QLocalServer.removeServer(_INSTANCE_SERVER_NAME)
    ipc_server = QLocalServer(app)
    ipc_server.listen(_INSTANCE_SERVER_NAME)

    service = UltronService(settings=active_settings, start_wake_listener=False)
    if provider_override is not None:
        service.brain.set_provider(provider_override)

    port = _find_available_port(active_settings.ultron_api_port)
    fastapi_app = create_app(service=service)
    config = uvicorn.Config(
        fastapi_app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, daemon=True, name="ultron-api-server")
    server_thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 6.0
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base_url}/api/status", timeout=0.4)
            if r.status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.08)

    window = UltronDesktopWindow(url=base_url, service=service)
    service.attach_shell_callbacks(
        on_summon=lambda: window.bridge.summon_requested.emit(),
        on_window_action=window.handle_api_window_action,
    )

    def _handle_ipc_connection() -> None:
        conn = ipc_server.nextPendingConnection()
        if conn is None:
            return
        if conn.waitForReadyRead(250):
            if bytes(conn.readAll()).strip() == b"SUMMON":
                window.bridge.summon_requested.emit()
        conn.close()
        conn.deleteLater()

    ipc_server.newConnection.connect(_handle_ipc_connection)

    if active_settings.ultron_wake_enabled:
        service.wake_listener.start()

    tray = UltronSystemTray(
        on_toggle_hud=window.toggle_visibility,
        on_listen_now=lambda: (window.summon(), service.trigger_listen_once()),
        on_toggle_wake=lambda enabled: (service.wake_listener.start() if enabled else service.wake_listener.stop()),
        on_toggle_tts=lambda enabled: setattr(service.tts, "enabled", enabled),
        on_quit=lambda: (setattr(server, "should_exit", True), window.request_quit(), app.quit()),
        wake_initial=active_settings.ultron_wake_enabled,
        tts_initial=active_settings.ultron_voice_enabled,
    )
    window.attach_tray(tray)
    tray.show()

    hotkey_filter = GlobalHotkeyFilter(hotkey_spec=active_settings.ultron_hotkey)
    hotkey_filter.triggered.connect(window.toggle_visibility)
    if hotkey_filter.register():
        app.installNativeEventFilter(hotkey_filter)

    if start_hidden:
        tray.showMessage(
            "ULTRON OS v7.0",
            f"Online in background. Say 'Hey Ultron' or press {active_settings.ultron_hotkey.upper()}.",
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )
    else:
        window.summon()
        if service.tts.enabled:
            profile = service.memory_manager.get_profile()
            mp3_path, spoken = service.tts.prepare_audio(build_greeting(profile.operator_name))
            service.tts.speak_prepared_async(mp3_path, spoken)

    try:
        return app.exec()
    finally:
        server.should_exit = True
        ipc_server.close()
        hotkey_filter.unregister()
        service.shutdown()
