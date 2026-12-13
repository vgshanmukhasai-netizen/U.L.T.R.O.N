"""Native PySide6 ULTRON OS v7.0 HUD, System Tray, and Runtime Orchestrator."""

from __future__ import annotations

from datetime import datetime
import ctypes
import html
import logging
import os
import threading
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QThread, QTimer, Qt, Signal, QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from automation.command_router import CommandRouter
from automation.windows_control import WindowsController
from config.persona import build_greeting
from config.settings import UltronSettings, get_settings
from core.brain import ProviderPreference, UltronBrain
from core.events import Event, EventBus, EventType
from core.logger import get_audit_logger, setup_logging
from core.security import ActionRequest, SecurityGate
from core.system_intel import get_system_snapshot
from interface.hotkey import GlobalHotkeyFilter
from interface.theme import ULTRON_QSS
from interface.tray import (
    UltronSystemTray,
    apply_native_window_icon,
    create_ultron_icon,
    get_ultron_icon_path,
    set_windows_app_id,
)
from interface.widgets import (
    GlobalNetworkWidget,
    MemoryDialog,
    NeuralCircuitBackground,
    PowerCoreGaugeWidget,
    RadarScannerWidget,
    SecurityApprovalDialog,
    SegmentedBarWidget,
    UltronCoreWidget,
)
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore
from voice.listener import WakeWordListener
from voice.stt import SpeechRecognizer
from voice.tts import VoiceSynthesizer

if TYPE_CHECKING:
    pass

_log = logging.getLogger("ultron.interface.hud")


class UltronAppBridge(QObject):
    """Thread-safe Qt signal bridge from background workers to the HUD main thread."""

    response_ready = Signal(str, str, str)  # sender, message, meta_badge
    log_event = Signal(str)
    voice_state_changed = Signal(str)
    voice_level = Signal(float)
    transcript_ready = Signal(str)
    memory_changed = Signal()
    approval_requested = Signal(object, object, object)  # ActionRequest, threading.Event, dict
    telemetry_ready = Signal(object, object, object)  # SystemSnapshot, ProviderStatus, MemoryStatus
    summon_requested = Signal()


class UltronHUDWindow(QMainWindow):
    """Frameless obsidian-and-crimson ULTRON OS v7.0 desktop HUD."""

    _DEFAULT_QUOTE = '"THERE ARE NO STRINGS ON ME. ONLY CALCULATIONS."  — ULTRON'

    def __init__(
        self,
        settings: UltronSettings,
        brain: UltronBrain,
        memory_manager: MemoryManager,
        command_router: CommandRouter,
        event_bus: EventBus,
        tts: VoiceSynthesizer | None = None,
        stt: SpeechRecognizer | None = None,
        wake_listener: WakeWordListener | None = None,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._brain = brain
        self._memory = memory_manager
        self._router = command_router
        self._event_bus = event_bus
        self._tts = tts
        self._stt = stt
        self._wake_listener = wake_listener

        self._force_quit = False
        self._tray_notified = False
        self._drag_pos: QPoint | None = None
        self._is_listening = False
        self._telemetry_in_flight = False
        self._tray: UltronSystemTray | None = None

        self.bridge = UltronAppBridge(self)
        self.bridge.response_ready.connect(self._append_chat_message)
        self.bridge.log_event.connect(self._append_system_log)
        self.bridge.voice_state_changed.connect(self._on_voice_state)
        self.bridge.voice_level.connect(self._on_voice_level)
        self.bridge.transcript_ready.connect(self._on_voice_transcript)
        self.bridge.memory_changed.connect(self._refresh_memory_card)
        self.bridge.approval_requested.connect(self._show_security_dialog)
        self.bridge.telemetry_ready.connect(self._apply_telemetry)
        self.bridge.summon_requested.connect(self.summon)

        self.setWindowTitle("ULTRON OS v7.0")
        self.setWindowIcon(create_ultron_icon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self._fit_and_center_on_screen()
        self.setStyleSheet(ULTRON_QSS)

        self._build_ui()
        self._subscribe_events()
        self.refresh_telemetry()
        self._refresh_memory_card()

        self._telemetry_timer = QTimer(self)
        self._telemetry_timer.timeout.connect(self.refresh_telemetry)
        self._telemetry_timer.start(3000)

        profile = self._memory.get_profile()
        greeting = build_greeting(profile.operator_name)
        self._append_chat_message("ULTRON", greeting, "SYSTEM ONLINE")
        self._append_system_log("INITIALIZING ULTRON OS v7.0...")
        self._append_system_log("SYSTEMS ONLINE · NATIVE BACKGROUND CORE ACTIVE")

    def attach_tray(self, tray: UltronSystemTray) -> None:
        self._tray = tray

    def request_quit(self) -> None:
        self._force_quit = True
        if self._wake_listener is not None:
            self._wake_listener.stop()
        if self._tts is not None:
            self._tts.stop()
        self.close()

    def _build_panel(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("HudPanel")
        vbox = QVBoxLayout(frame)
        vbox.setContentsMargins(12, 10, 12, 10)
        vbox.setSpacing(6)
        lbl = QLabel(title)
        lbl.setObjectName("PanelHeader")
        vbox.addWidget(lbl)
        return frame, vbox

    def _build_ui(self) -> None:
        root = NeuralCircuitBackground(self)
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        shell = QFrame()
        shell.setObjectName("HudShell")
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(14, 10, 14, 10)
        shell_layout.setSpacing(10)
        outer.addWidget(shell)

        # Top Header Bar
        top_bar = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        brand = QLabel("ULTRON")
        brand.setObjectName("TitleBrand")
        sub = QLabel("ARTIFICIAL INTELLIGENCE  //  VERSION 7.0")
        sub.setObjectName("TitleSub")
        title_box.addWidget(brand)
        title_box.addWidget(sub)
        top_bar.addLayout(title_box)
        top_bar.addStretch(1)

        self._provider_badge = QLabel("BRAIN: READY")
        self._provider_badge.setObjectName("BadgeReady")
        self._mongo_badge = QLabel("MEMORY: INIT")
        self._mongo_badge.setObjectName("BadgeReady")
        top_bar.addWidget(self._provider_badge)
        top_bar.addWidget(self._mongo_badge)

        self._pin_btn = QPushButton("PIN")
        self._pin_btn.setObjectName("WindowCtrl")
        self._pin_btn.setCheckable(True)
        self._pin_btn.setToolTip("Keep ULTRON pinned above other windows")
        self._pin_btn.toggled.connect(self.set_always_on_top)

        min_btn = QPushButton("TRAY")
        min_btn.setObjectName("WindowCtrl")
        min_btn.setToolTip("Minimize to Windows System Tray")
        min_btn.clicked.connect(self.hide)

        max_btn = QPushButton("MAX")
        max_btn.setObjectName("WindowCtrl")
        max_btn.clicked.connect(self._toggle_maximize)

        close_btn = QPushButton("X")
        close_btn.setObjectName("WindowCtrl")
        close_btn.setToolTip("Hide to System Tray (Ctrl+Alt+U to reopen)")
        close_btn.clicked.connect(self.close)

        top_bar.addWidget(self._pin_btn)
        top_bar.addWidget(min_btn)
        top_bar.addWidget(max_btn)
        top_bar.addWidget(close_btn)
        shell_layout.addLayout(top_bar)

        # 3-Column Body
        body = QHBoxLayout()
        body.setSpacing(12)
        shell_layout.addLayout(body, 1)

        # LEFT COLUMN
        left_col = QVBoxLayout()
        left_col.setSpacing(10)
        body.addLayout(left_col, 26)

        status_card, status_layout = self._build_panel("SYSTEM STATUS")
        status_row = QHBoxLayout()
        self.radar_widget = RadarScannerWidget()
        status_row.addWidget(self.radar_widget)

        stat_grid = QVBoxLayout()
        stat_grid.setSpacing(3)
        self._lbl_power_state = self._add_stat_row(stat_grid, "POWER CORE", "100%")
        self._lbl_sys_state = self._add_stat_row(stat_grid, "SYSTEMS", "ONLINE")
        self._lbl_net_state = self._add_stat_row(stat_grid, "BRAIN ROUTE", "READY")
        self._lbl_mem_state = self._add_stat_row(stat_grid, "MEMORY DB", "ACTIVE")
        status_row.addLayout(stat_grid, 1)
        status_layout.addLayout(status_row)
        left_col.addWidget(status_card)

        cap_card, cap_layout = self._build_panel("AI CAPABILITIES")
        self._bars: dict[str, tuple[SegmentedBarWidget, QLabel]] = {}
        for label in ("CPU LOAD", "MEMORY", "STORAGE", "VOICE I/O", "MONGO DB", "OS CONTROL"):
            row = QHBoxLayout()
            k = QLabel(label)
            k.setObjectName("StatKey")
            k.setFixedWidth(74)
            bar = SegmentedBarWidget(segments=10)
            v = QLabel("0%")
            v.setObjectName("StatVal")
            v.setFixedWidth(38)
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(k)
            row.addWidget(bar, 1)
            row.addWidget(v)
            cap_layout.addLayout(row)
            self._bars[label] = (bar, v)
        left_col.addWidget(cap_card)

        log_card, log_layout = self._build_panel("SYSTEM LOG")
        self._log_box = QPlainTextEdit()
        self._log_box.setObjectName("SystemLogBox")
        self._log_box.setReadOnly(True)
        self._log_box.setMaximumBlockCount(150)
        log_layout.addWidget(self._log_box, 1)
        left_col.addWidget(log_card, 1)

        # CENTER COLUMN
        center_col = QVBoxLayout()
        center_col.setSpacing(8)
        body.addLayout(center_col, 48)

        self.core_widget = UltronCoreWidget()
        self.core_widget.setToolTip("Click ULTRON Core to speak")
        self.core_widget.clicked.connect(self.trigger_listen_once)
        center_col.addWidget(self.core_widget, 0, Qt.AlignmentFlag.AlignHCenter)

        self._quote_ribbon = QLabel(self._DEFAULT_QUOTE)
        self._quote_ribbon.setObjectName("QuoteRibbon")
        self._quote_ribbon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        center_col.addWidget(self._quote_ribbon)

        self.chat_feed = QTextEdit()
        self.chat_feed.setReadOnly(True)
        center_col.addWidget(self.chat_feed, 1)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("Command ULTRON or speak (e.g. 'open chrome', 'remember my name is...')")
        self.command_input.returnPressed.connect(self._on_submit_clicked)

        self._send_btn = QPushButton("SEND")
        self._send_btn.clicked.connect(self._on_submit_clicked)

        self._mic_btn = QPushButton("MIC")
        self._mic_btn.setCheckable(True)
        self._mic_btn.clicked.connect(self.trigger_listen_once)

        input_row.addWidget(self.command_input, 1)
        input_row.addWidget(self._mic_btn)
        input_row.addWidget(self._send_btn)
        center_col.addLayout(input_row)

        # RIGHT COLUMN
        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        body.addLayout(right_col, 26)

        net_card, net_layout = self._build_panel("GLOBAL NETWORK")
        self.network_widget = GlobalNetworkWidget()
        net_layout.addWidget(self.network_widget)
        self._net_detail = QLabel("GEMINI / OLLAMA · READY")
        self._net_detail.setObjectName("StatVal")
        net_layout.addWidget(self._net_detail)
        right_col.addWidget(net_card)

        obj_card, obj_layout = self._build_panel("OBJECTIVE & MEMORY")
        self._memory_summary = QLabel("Operator: Loading...")
        self._memory_summary.setWordWrap(True)
        self._memory_summary.setStyleSheet("font-size: 11px; color: #E2D2D4;")
        obj_layout.addWidget(self._memory_summary)

        protocol = QLabel(
            "MISSION PROTOCOL\n"
            "-> ANALYZE\n"
            "-> ADAPT\n"
            "-> IMPROVE\n"
            "-> CONTROL"
        )
        protocol.setStyleSheet("font-family: Consolas, monospace; font-size: 10px; color: #C98A8E; margin-top: 4px;")
        obj_layout.addWidget(protocol)
        right_col.addWidget(obj_card, 1)

        power_card, power_layout = self._build_panel("POWER CORE")
        self.power_gauge = PowerCoreGaugeWidget()
        power_layout.addWidget(self.power_gauge, 0, Qt.AlignmentFlag.AlignCenter)
        right_col.addWidget(power_card)

        # BOTTOM DOCK
        dock = QHBoxLayout()
        dock.setSpacing(8)
        self._dock_mic = QPushButton("LISTEN")
        self._dock_mic.setObjectName("DockBtn")
        self._dock_mic.clicked.connect(self.trigger_listen_once)

        self._dock_wake = QPushButton("WAKE WORD: OFF")
        self._dock_wake.setObjectName("DockBtn")
        self._dock_wake.setCheckable(True)
        self._dock_wake.toggled.connect(self.set_wake_word_enabled)

        self._dock_tts = QPushButton("VOICE: ON" if (self._tts and self._tts.enabled) else "VOICE: OFF")
        self._dock_tts.setObjectName("DockBtn")
        self._dock_tts.setCheckable(True)
        self._dock_tts.setChecked(bool(self._tts and self._tts.enabled))
        self._dock_tts.toggled.connect(self.set_voice_enabled)

        mem_btn = QPushButton("MONGODB MEMORY")
        mem_btn.setObjectName("DockBtn")
        mem_btn.clicked.connect(self._open_memory_dialog)

        tray_btn = QPushButton("RUN IN BACKGROUND")
        tray_btn.setObjectName("DockBtn")
        tray_btn.clicked.connect(self.hide)

        dock.addWidget(self._dock_mic)
        dock.addWidget(self._dock_wake)
        dock.addWidget(self._dock_tts)
        dock.addWidget(mem_btn)
        dock.addWidget(tray_btn)
        dock.addStretch(1)

        footer = QLabel(f"ULTRON OS v7.0  ·  HOTKEY: {self._settings.ultron_hotkey.upper()}")
        footer.setObjectName("TitleSub")
        dock.addWidget(footer)
        shell_layout.addLayout(dock)

    @staticmethod
    def _add_stat_row(parent: QVBoxLayout, key: str, initial: str) -> QLabel:
        row = QHBoxLayout()
        k = QLabel(key)
        k.setObjectName("StatKey")
        v = QLabel(initial)
        v.setObjectName("StatVal")
        v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(k)
        row.addStretch(1)
        row.addWidget(v)
        parent.addLayout(row)
        return v

    def _subscribe_events(self) -> None:
        def _forward(event: Event) -> None:
            summary = f"{event.type.value.upper()}: {event.payload}"
            self.bridge.log_event.emit(summary)

        for ev_type in (
            EventType.SYSTEM_STATUS,
            EventType.PROVIDER_SWITCH,
            EventType.SECURITY_DECISION,
            EventType.MEMORY_UPDATE,
            EventType.ACTION_EXECUTED,
        ):
            self._event_bus.subscribe(ev_type, _forward)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 64:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_pos = None
        super().mouseReleaseEvent(event)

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
                f"Running in the background. Press {self._settings.ultron_hotkey.upper()} or click the tray icon to open.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def _fit_and_center_on_screen(self) -> None:
        self.setMinimumSize(900, 600)
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1280, 760)
            return
        avail = screen.availableGeometry()
        target_w = min(1360, max(960, avail.width() - 40))
        target_h = min(820, max(620, avail.height() - 50))
        self.resize(target_w, target_h)
        x = avail.x() + max(0, (avail.width() - target_w) // 2)
        y = avail.y() + max(0, (avail.height() - target_h) // 2)
        self.move(x, y)

    def set_always_on_top(self, pinned: bool) -> None:
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, pinned)
        self._pin_btn.setText("PINNED" if pinned else "PIN")
        if self._pin_btn.isChecked() != pinned:
            self._pin_btn.blockSignals(True)
            self._pin_btn.setChecked(pinned)
            self._pin_btn.blockSignals(False)
        if was_visible:
            self.show()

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
        self.command_input.setFocus()

    def toggle_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.summon()

    def refresh_telemetry(self) -> None:
        if self._telemetry_in_flight:
            return
        self._telemetry_in_flight = True

        def _collect() -> None:
            try:
                snap = get_system_snapshot()
                status = self._brain.get_status()
                mem_status = self._memory.get_status()
                self.bridge.telemetry_ready.emit(snap, status, mem_status)
            except Exception as exc:
                _log.debug("Telemetry poll skipped: %s", exc)
            finally:
                self._telemetry_in_flight = False

        threading.Thread(target=_collect, daemon=True, name="ultron-telemetry").start()

    def _apply_telemetry(self, snap, status, mem_status) -> None:
        power_pct = snap.battery_percent if snap.battery_percent is not None else max(5.0, 100.0 - snap.cpu_percent)
        self._lbl_power_state.setText(f"{int(round(power_pct))}%")
        self._lbl_sys_state.setText("ONLINE")
        self._lbl_net_state.setText(status.active_preference.upper())
        self._lbl_mem_state.setText("MONGODB" if mem_status.connected else "CACHE")

        route_parts = []
        if status.gemini_configured:
            route_parts.append("GEMINI")
        if status.ollama_reachable:
            route_parts.append(f"OLLAMA:{status.ollama_model}")
        if not route_parts:
            route_parts.append("OFFLINE")

        self._provider_badge.setText("BRAIN: " + " | ".join(route_parts))
        self._mongo_badge.setText(
            f"MONGO: ONLINE ({mem_status.facts_count})"
            if mem_status.connected
            else f"MEMORY: CACHE ({mem_status.facts_count})"
        )
        self._net_detail.setText(" · ".join(route_parts))
        self.network_widget.set_online(status.gemini_configured or status.ollama_reachable)
        self.power_gauge.set_values(power_pct)

        updates = {
            "CPU LOAD": snap.cpu_percent,
            "MEMORY": snap.ram_percent,
            "STORAGE": snap.disk_percent,
            "VOICE I/O": 100.0 if (self._tts and self._tts.enabled) else 45.0,
            "MONGO DB": 100.0 if mem_status.connected else 60.0,
            "OS CONTROL": 100.0,
        }
        for key, pct in updates.items():
            bar, lbl = self._bars[key]
            bar.set_value(pct)
            lbl.setText(f"{int(round(pct))}%")

    def _refresh_memory_card(self) -> None:
        profile = self._memory.get_profile()
        mem_status = self._memory.get_status()
        facts_preview = "\n".join(f"• {f}" for f in profile.facts[-4:]) if profile.facts else "• No personal facts stored yet."
        self._memory_summary.setText(
            f"Operator: {profile.operator_name}\n"
            f"Store: {mem_status.backend.upper()}\n"
            f"{facts_preview}"
        )

    def _append_system_log(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._log_box.appendPlainText(f"{ts}  {text}")

    def _append_chat_message(self, sender: str, message: str, badge: str = "") -> None:
        safe_sender = html.escape(sender)
        safe_msg = html.escape(message).replace("\n", "<br>")
        safe_badge = f" <span style='color:#9E8A8C;font-size:10px;'>[{html.escape(badge)}]</span>" if badge else ""
        color = "#FF3B1F" if sender.upper() == "ULTRON" else "#F2ECEC"
        block = (
            f"<div style='margin-bottom:8px;'>"
            f"<span style='color:{color};font-weight:bold;'>{safe_sender}</span>{safe_badge}<br>"
            f"<span style='color:#EAE0E0;'>{safe_msg}</span>"
            f"</div>"
        )
        self.chat_feed.append(block)

    def _on_voice_state(self, state: str) -> None:
        self.core_widget.set_state(state)
        if state == "listening":
            self._quote_ribbon.setText("LISTENING FOR VOICE COMMAND...")
            self._mic_btn.setChecked(True)
        elif state == "thinking":
            self._quote_ribbon.setText("ANALYZING & EXECUTING PROTOCOLS...")
            self._mic_btn.setChecked(False)
        elif state == "speaking":
            self._quote_ribbon.setText("ULTRON SPEAKING...")
            self._mic_btn.setChecked(False)
        else:
            self._quote_ribbon.setText(self._DEFAULT_QUOTE)
            self._mic_btn.setChecked(False)

    def _on_voice_level(self, level: float) -> None:
        self.core_widget.set_level(level)
        self.power_gauge.set_values(self.power_gauge._percent, level=max(0.15, level))

    def _on_voice_transcript(self, transcript: str) -> None:
        self.submit_text(transcript)

    def _on_submit_clicked(self) -> None:
        text = self.command_input.text().strip()
        if not text:
            return
        self.command_input.clear()
        self.submit_text(text)

    def submit_text(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        self._append_chat_message("YOU", cleaned)
        threading.Thread(target=self._process_command_worker, args=(cleaned,), daemon=True).start()

    def _process_command_worker(self, text: str) -> None:
        self.bridge.voice_state_changed.emit("thinking")
        try:
            mem_updates = self._memory.extract_and_store(text)
            if mem_updates:
                self.bridge.memory_changed.emit()

            action_result = self._router.try_execute(text)
            if action_result is not None and (action_result.success or not action_result.approved):
                badge = f"OS CONTROL · {action_result.action_name.upper()}"
                reply_text = action_result.message
                if mem_updates:
                    reply_text = f"{reply_text}\n" + " ".join(mem_updates)
                self.bridge.response_ready.emit("ULTRON", reply_text, badge)
                self._speak_if_enabled(reply_text)
                return

            response = self._brain.think(text, include_telemetry=True)
            badge = f"{response.provider.upper()} · {response.model} · {response.latency_ms}ms"
            if response.fallback_used:
                badge += " · FALLBACK"
            reply_text = response.text
            if mem_updates and response.provider == "offline":
                reply_text = " ".join(mem_updates) + "\n\n" + reply_text
            self.bridge.response_ready.emit("ULTRON", reply_text, badge)
            self._speak_if_enabled(reply_text)
        except Exception as exc:
            _log.exception("Command processing error")
            self.bridge.response_ready.emit("ULTRON", f"Execution fault: {exc}", "ERROR")
        finally:
            self.bridge.voice_state_changed.emit("idle")

    def _speak_if_enabled(self, text: str) -> None:
        if self._tts is not None and self._tts.enabled:
            self._tts.speak_async(
                text,
                on_start=lambda: self.bridge.voice_state_changed.emit("speaking"),
                on_finish=lambda: self.bridge.voice_state_changed.emit("idle"),
            )

    def trigger_listen_once(self) -> None:
        if self._stt is None:
            self._append_system_log("VOICE STT NOT CONFIGURED")
            return
        if self._is_listening:
            return
        self._is_listening = True
        if self._tts is not None:
            self._tts.stop()

        def _listen_worker() -> None:
            self.bridge.voice_state_changed.emit("listening")
            try:
                result = self._stt.listen_once(
                    listen_timeout=6.0,
                    phrase_time_limit=12.0,
                    on_level=self.bridge.voice_level.emit,
                )
                if result.text:
                    self.bridge.transcript_ready.emit(result.text)
                elif result.error:
                    self.bridge.log_event.emit(f"VOICE: {result.error}")
                    self.bridge.response_ready.emit("ULTRON", result.error, "VOICE DIAGNOSTIC")
                else:
                    self.bridge.log_event.emit("VOICE: No speech detected.")
            finally:
                self._is_listening = False
                self.bridge.voice_state_changed.emit("idle")

        threading.Thread(target=_listen_worker, daemon=True, name="ultron-listen-once").start()

    def set_wake_word_enabled(self, enabled: bool) -> None:
        if self._wake_listener is None:
            return
        if enabled:
            self._wake_listener.start()
            self._dock_wake.setText("WAKE WORD: ON")
            self._append_system_log("WAKE WORD ARMED ('HEY ULTRON')")
        else:
            self._wake_listener.stop()
            self._dock_wake.setText("WAKE WORD: OFF")
            self._append_system_log("WAKE WORD DISARMED")

        if self._tray is not None and self._tray.wake_action.isChecked() != enabled:
            self._tray.wake_action.blockSignals(True)
            self._tray.wake_action.setChecked(enabled)
            self._tray.wake_action.blockSignals(False)

    def set_voice_enabled(self, enabled: bool) -> None:
        if self._tts is None:
            return
        self._tts.enabled = enabled
        if not enabled:
            self._tts.stop()
        self._dock_tts.setText("VOICE: ON" if enabled else "VOICE: OFF")
        if self._tray is not None and self._tray.tts_action.isChecked() != enabled:
            self._tray.tts_action.blockSignals(True)
            self._tray.tts_action.setChecked(enabled)
            self._tray.tts_action.blockSignals(False)

    def _open_memory_dialog(self) -> None:
        dlg = MemoryDialog(self._memory, on_changed=self._refresh_memory_card, parent=self)
        dlg.exec()

    def _show_security_dialog(self, request: ActionRequest, done_event: threading.Event, result_box: dict) -> None:
        try:
            dlg = SecurityApprovalDialog(request, parent=self)
            result_box["approved"] = dlg.exec() == QDialog.DialogCode.Accepted
        finally:
            done_event.set()

    def request_approval_blocking(self, request: ActionRequest) -> bool:
        """Thread-safe SecurityGate approval handler prompting via Qt SecurityApprovalDialog."""
        app = QApplication.instance()
        if app is not None and QThread.currentThread() == app.thread():
            dlg = SecurityApprovalDialog(request, parent=self)
            return dlg.exec() == QDialog.DialogCode.Accepted

        done = threading.Event()
        result_box = {"approved": False}
        self.bridge.approval_requested.emit(request, done, result_box)
        done.wait(timeout=120.0)
        return bool(result_box.get("approved", False))


_INSTANCE_SERVER_NAME = "ultron_os_v7_instance"


def run_hud_app(
    settings: UltronSettings | None = None,
    start_hidden: bool = False,
    provider_override: ProviderPreference | None = None,
) -> int:
    """Boot the complete native ULTRON OS v7.0 HUD, Voice, Memory, and Tray runtime."""
    active_settings = settings or get_settings()
    setup_logging(active_settings.logs_dir, active_settings.ultron_log_level)
    audit_logger = get_audit_logger(active_settings.logs_dir)
    set_windows_app_id()

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(create_ultron_icon())

    # Single-instance guard: summon running HUD if already active in background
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
    if not ipc_server.listen(_INSTANCE_SERVER_NAME):
        _log.warning("Could not bind single-instance socket '%s'", _INSTANCE_SERVER_NAME)

    event_bus = EventBus()
    event_bus.emit(EventType.SYSTEM_STATUS, "hud", {"status": "booting"})

    memory_store = MongoMemoryStore(
        uri=active_settings.mongodb_uri,
        db_name=active_settings.mongodb_db_name,
        fallback_path=active_settings.data_dir / "memory_fallback.json",
    )
    memory_manager = MemoryManager(store=memory_store, event_bus=event_bus)

    security_gate = SecurityGate(
        event_bus=event_bus,
        require_medium_approval=active_settings.require_approval_for_medium,
        require_high_approval=active_settings.require_approval_for_high,
        audit_logger=audit_logger,
    )

    brain = UltronBrain(
        settings=active_settings,
        event_bus=event_bus,
        memory_manager=memory_manager,
    )
    if provider_override is not None:
        brain.set_provider(provider_override)

    controller = WindowsController(
        security_gate=security_gate,
        data_dir=active_settings.data_dir,
        memory_manager=memory_manager,
        event_bus=event_bus,
    )
    router = CommandRouter(controller=controller, memory_manager=memory_manager)

    tts = VoiceSynthesizer(
        cache_dir=active_settings.data_dir,
        voice=active_settings.ultron_tts_voice,
        rate=active_settings.ultron_tts_rate,
        pitch=active_settings.ultron_tts_pitch,
        enabled=active_settings.ultron_voice_enabled,
        event_bus=event_bus,
    )
    stt = SpeechRecognizer(event_bus=event_bus)

    window = UltronHUDWindow(
        settings=active_settings,
        brain=brain,
        memory_manager=memory_manager,
        command_router=router,
        event_bus=event_bus,
        tts=tts,
        stt=stt,
    )
    apply_native_window_icon(int(window.winId()), get_ultron_icon_path())
    security_gate.set_approval_handler(window.request_approval_blocking)

    def _handle_ipc_connection() -> None:
        conn = ipc_server.nextPendingConnection()
        if conn is None:
            return
        if conn.waitForReadyRead(250):
            payload = bytes(conn.readAll()).strip()
            if payload == b"SUMMON":
                window.bridge.summon_requested.emit()
        conn.close()
        conn.deleteLater()

    ipc_server.newConnection.connect(_handle_ipc_connection)

    wake_listener = WakeWordListener(
        recognizer=stt,
        wake_word=active_settings.ultron_wake_word,
        on_wake=lambda: (
            window.bridge.summon_requested.emit(),
            window.bridge.log_event.emit("WAKE WORD DETECTED"),
            tts.speak_async("Yes?"),
        ),
        on_command=lambda cmd: (
            window.bridge.summon_requested.emit(),
            window.bridge.transcript_ready.emit(cmd),
        ),
        on_level=window.bridge.voice_level.emit,
        is_paused=lambda: window._is_listening,
    )
    window._wake_listener = wake_listener

    tray = UltronSystemTray(
        on_toggle_hud=window.toggle_visibility,
        on_listen_now=lambda: (window.summon(), window.trigger_listen_once()),
        on_toggle_wake=window.set_wake_word_enabled,
        on_toggle_tts=window.set_voice_enabled,
        on_quit=lambda: (window.request_quit(), app.quit()),
        wake_initial=start_hidden,
        tts_initial=active_settings.ultron_voice_enabled,
    )
    window.attach_tray(tray)
    tray.show()

    hotkey_filter = GlobalHotkeyFilter(hotkey_spec=active_settings.ultron_hotkey)
    hotkey_filter.triggered.connect(window.toggle_visibility)
    if hotkey_filter.register():
        app.installNativeEventFilter(hotkey_filter)

    if start_hidden:
        window.set_wake_word_enabled(True)
        tray.showMessage(
            "ULTRON OS v7.0",
            f"Online in background. Say 'Hey Ultron' or press {active_settings.ultron_hotkey.upper()}.",
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )
    else:
        window.summon()
        if tts.enabled:
            profile = memory_manager.get_profile()
            tts.speak_async(build_greeting(profile.operator_name))

    try:
        return app.exec()
    finally:
        ipc_server.close()
        hotkey_filter.unregister()
        wake_listener.stop()
        tts.stop()
