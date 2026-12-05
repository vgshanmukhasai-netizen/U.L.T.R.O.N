"""Custom QPainter futuristic ULTRON OS v7.0 widgets and modal dialogs."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from interface.theme import (
    BG_OBSIDIAN,
    BORDER_CRIMSON,
    BORDER_DIM,
    GLOW_RED,
    LED_ORANGE_RED,
    TEXT_MUTED,
    TEXT_PRIMARY,
    WARN_AMBER,
)

if TYPE_CHECKING:
    from core.security import ActionRequest
    from memory.manager import MemoryManager


class NeuralCircuitBackground(QWidget):
    """Paints subtle crimson neural circuit traces across the obsidian HUD canvas."""

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(BG_OBSIDIAN))

        w = float(self.width())
        h = float(self.height())

        # Ambient crimson core glow behind center column
        glow = QRadialGradient(w * 0.5, h * 0.34, max(w, h) * 0.36)
        glow.setColorAt(0.0, QColor(180, 18, 28, 42))
        glow.setColorAt(0.55, QColor(90, 8, 16, 16))
        glow.setColorAt(1.0, QColor(5, 5, 7, 0))
        painter.fillRect(self.rect(), glow)

        # Subtle neural circuit trace lines
        trace_pen = QPen(QColor(176, 18, 30, 32), 1.0)
        painter.setPen(trace_pen)
        cx, cy = w * 0.5, h * 0.34
        for idx in range(12):
            y_offset = (idx - 5.5) * (h * 0.065)
            path = QPainterPath()
            path.moveTo(0, h * 0.5 + y_offset * 1.4)
            path.cubicTo(w * 0.22, h * 0.5 + y_offset, w * 0.36, cy + y_offset * 0.35, cx, cy)
            painter.drawPath(path)

            path_r = QPainterPath()
            path_r.moveTo(w, h * 0.5 + y_offset * 1.4)
            path_r.cubicTo(w * 0.78, h * 0.5 + y_offset, w * 0.64, cy + y_offset * 0.35, cx, cy)
            painter.drawPath(path_r)

        # Grid ticks along top/bottom perimeter
        painter.setPen(QPen(QColor(255, 34, 34, 45), 1.0))
        for x in range(24, int(w) - 24, 36):
            painter.drawLine(x, 6, x + 8, 6)
            painter.drawLine(x, int(h) - 6, x + 8, int(h) - 6)


class RadarScannerWidget(QWidget):
    """Animated crimson tactical radar scanner."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(78, 78)
        self._angle = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(45)

    def _tick(self) -> None:
        self._angle = (self._angle + 4.0) % 360.0
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius = min(cx, cy) - 4.0

        painter.setPen(QPen(QColor(176, 18, 30, 140), 1.2))
        for scale in (1.0, 0.66, 0.33):
            r = radius * scale
            painter.drawEllipse(QPointF(cx, cy), r, r)

        painter.setPen(QPen(QColor(176, 18, 30, 75), 1.0))
        painter.drawLine(QPointF(cx - radius, cy), QPointF(cx + radius, cy))
        painter.drawLine(QPointF(cx, cy - radius), QPointF(cx, cy + radius))

        # Rotating sweep sector
        rad = math.radians(self._angle)
        ex = cx + radius * math.cos(rad)
        ey = cy + radius * math.sin(rad)
        painter.setPen(QPen(QColor(GLOW_RED), 1.8))
        painter.drawLine(QPointF(cx, cy), QPointF(ex, ey))

        painter.setBrush(QColor(GLOW_RED))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 2.5, 2.5)


class SegmentedBarWidget(QWidget):
    """Glowing crimson-orange segmented LED block bar inspired by Image 2."""

    def __init__(self, segments: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._segments = max(4, segments)
        self._percent = 0.0
        self.setFixedHeight(14)
        self.setMinimumWidth(95)

    def set_value(self, percent: float) -> None:
        self._percent = max(0.0, min(100.0, float(percent)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        gap = 3.0
        seg_w = max(4.0, (w - gap * (self._segments - 1)) / self._segments)
        lit = round((self._percent / 100.0) * self._segments)

        for idx in range(self._segments):
            x = idx * (seg_w + gap)
            rect = QRectF(x, 2.0, seg_w, h - 4.0)
            if idx < lit:
                color = QColor(LED_ORANGE_RED) if idx < self._segments - 2 else QColor(GLOW_RED)
                painter.setBrush(color)
                painter.setPen(Qt.PenStyle.NoPen)
            else:
                painter.setBrush(QColor(38, 14, 18, 170))
                painter.setPen(QPen(QColor(95, 16, 22, 130), 0.7))
            painter.drawRoundedRect(rect, 1.5, 1.5)


class UltronCoreWidget(QWidget):
    """Interactive animated J.A.R.V.I.S.-style U.L.T.R.O.N circular HUD core."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(256, 244)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._phase = 0.0
        self._state = "idle"
        self._level = 0.0
        self._label = "U.L.T.R.O.N"

        available_families = set(QFontDatabase.families())
        self._font_family = "Consolas"
        for candidate in ("Orbitron", "Eurostile", "Bahnschrift", "Segoe UI", "Consolas"):
            if candidate in available_families:
                self._font_family = candidate
                break

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_state(self, state: str) -> None:
        self._state = state.lower()
        self.update()

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))
        self.update()

    def _tick(self) -> None:
        speed = {"idle": 0.9, "listening": 2.8, "thinking": 3.8, "speaking": 3.2}.get(self._state, 1.0)
        self._phase = (self._phase + speed) % 360.0
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        base_r = min(w, h) * 0.45

        pulse = 0.5 + 0.5 * math.sin(math.radians(self._phase * 2.0))
        energy = min(1.0, 0.25 + self._level * 0.75 + (0.35 if self._state != "idle" else 0.0))

        # Layer 1: Ambient radial crimson aura
        aura = QRadialGradient(cx, cy, base_r * 1.12)
        aura.setColorAt(0.0, QColor(255, 42, 34, int(90 + 70 * energy)))
        aura.setColorAt(0.55, QColor(176, 18, 30, int(45 + 45 * pulse)))
        aura.setColorAt(1.0, QColor(5, 5, 7, 0))
        painter.setBrush(aura)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), base_r * 1.12, base_r * 1.12)

        # Layer 2: Outer mechanical segmented shroud ring
        painter.setBrush(Qt.BrushStyle.NoBrush)
        track_r = base_r * 0.99
        painter.setPen(QPen(QColor(176, 18, 30, 110), 1.2))
        painter.drawEllipse(QPointF(cx, cy), track_r, track_r)

        shroud_r = base_r * 0.98
        shroud_rect = QRectF(cx - shroud_r, cy - shroud_r, shroud_r * 2.0, shroud_r * 2.0)
        shroud_spans = ((10, 88), (118, 78), (214, 92), (322, 26))
        for start_deg, span_deg in shroud_spans:
            start_angle = int((self._phase * 0.35 + start_deg) * 16)
            span_angle = int(span_deg * 16)
            painter.setPen(QPen(QColor(255, 34, 34, 70), 7.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(shroud_rect, start_angle, span_angle)
            painter.setPen(QPen(QColor("#FF2A2A"), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(shroud_rect, start_angle, span_angle)

        # Short radial vent ticks clustered along one outer arc section
        vent_r_in = base_r * 0.945
        vent_r_out = base_r * 1.005
        painter.setPen(QPen(QColor(255, 95, 75, 190), 1.3))
        for idx in range(11):
            deg = -18.0 + idx * 3.2 - self._phase * 0.35
            rad = math.radians(deg)
            p1 = QPointF(cx + vent_r_in * math.cos(rad), cy + vent_r_in * math.sin(rad))
            p2 = QPointF(cx + vent_r_out * math.cos(rad), cy + vent_r_out * math.sin(rad))
            painter.drawLine(p1, p2)

        # Layer 3: Radial compass tick ring (48 ticks, every 7.5 deg)
        tick_in = base_r * 0.86
        tick_out_std = base_r * 0.915
        tick_out_maj = base_r * 0.935
        for idx in range(48):
            is_major = idx % 6 == 0
            rad = math.radians(idx * 7.5 + self._phase * 0.25)
            r_out = tick_out_maj if is_major else tick_out_std
            pen_color = QColor(255, 120, 100, 185) if is_major else QColor(255, 55, 45, 115)
            painter.setPen(QPen(pen_color, 1.4 if is_major else 0.95))
            p1 = QPointF(cx + tick_in * math.cos(rad), cy + tick_in * math.sin(rad))
            p2 = QPointF(cx + r_out * math.cos(rad), cy + r_out * math.sin(rad))
            painter.drawLine(p1, p2)

        # Layer 4: Broad translucent glowing energy band & counter-rotating sweep arcs
        band_r = base_r * 0.78
        band_rect = QRectF(cx - band_r, cy - band_r, band_r * 2.0, band_r * 2.0)
        painter.setPen(QPen(QColor(200, 20, 32, 65), base_r * 0.11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        painter.drawEllipse(QPointF(cx, cy), band_r, band_r)

        sweep_pen = QPen(
            QColor(255, 48, 38, int(95 + 50 * energy)),
            base_r * 0.09,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.FlatCap,
        )
        painter.setPen(sweep_pen)
        for offset in (0.0, 180.0):
            start_angle = int((-self._phase * 0.7 + offset) * 16)
            painter.drawArc(band_rect, start_angle, int(115 * 16))

        # Layer 5: Precision micro-scale & amber accent arc
        micro_r_in = base_r * 0.655
        micro_r_out = base_r * 0.680
        painter.setPen(QPen(QColor(255, 105, 85, 140), 0.9))
        for idx in range(41):
            deg = 25.0 + idx * 3.5 + self._phase * 0.45
            rad = math.radians(deg)
            p1 = QPointF(cx + micro_r_in * math.cos(rad), cy + micro_r_in * math.sin(rad))
            p2 = QPointF(cx + micro_r_out * math.cos(rad), cy + micro_r_out * math.sin(rad))
            painter.drawLine(p1, p2)

        amber_r = base_r * 0.698
        amber_rect = QRectF(cx - amber_r, cy - amber_r, amber_r * 2.0, amber_r * 2.0)
        amber_osc = 6.0 * math.sin(math.radians(self._phase * 1.2))
        amber_color = QColor(WARN_AMBER)
        amber_color.setAlpha(215)
        painter.setPen(QPen(amber_color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        painter.drawArc(amber_rect, int((152.0 + amber_osc) * 16), int(55 * 16))

        # 4 glowing amber indicator dots near upper arc
        dot_r = base_r * 0.695
        painter.setBrush(QColor(WARN_AMBER))
        painter.setPen(Qt.PenStyle.NoPen)
        for idx in range(4):
            deg = -112.0 + idx * 14.0 - self._phase * 0.2
            rad = math.radians(deg)
            pt = QPointF(cx + dot_r * math.cos(rad), cy + dot_r * math.sin(rad))
            painter.drawEllipse(pt, 2.1, 2.1)

        # Layer 6: Inner dark core disc, subtle reticle, & luminous frame ring
        core_r = base_r * 0.62
        core_grad = QRadialGradient(cx, cy, core_r)
        core_grad.setColorAt(0.0, QColor("#180609"))
        core_grad.setColorAt(0.75, QColor("#0B0508"))
        core_grad.setColorAt(1.0, QColor("#060609"))
        painter.setBrush(core_grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)

        # Subtle geometric reticle behind text
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 50, 45, 38), 1.0))
        painter.drawEllipse(QPointF(cx, cy), core_r * 0.72, core_r * 0.72)
        painter.drawEllipse(QPointF(cx, cy), core_r * 0.48, core_r * 0.48)

        ret_in = core_r * 0.66
        ret_out = core_r * 0.72
        for idx in range(24):
            rad = math.radians(idx * 15.0)
            p1 = QPointF(cx + ret_in * math.cos(rad), cy + ret_in * math.sin(rad))
            p2 = QPointF(cx + ret_out * math.cos(rad), cy + ret_out * math.sin(rad))
            painter.drawLine(p1, p2)

        painter.setPen(QPen(QColor(255, 50, 45, 35), 1.0))
        painter.drawLine(QPointF(cx - core_r * 0.88, cy), QPointF(cx + core_r * 0.88, cy))

        # Luminous core frame ring
        painter.setPen(QPen(QColor(255, 34, 34, int(75 + 50 * energy)), 5.5))
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)
        painter.setPen(QPen(QColor(255, 115, 100, 225), 1.8))
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)

        core_rect = QRectF(cx - core_r, cy - core_r, core_r * 2.0, core_r * 2.0)
        painter.setPen(
            QPen(
                QColor(255, 225, 215, int(190 + 55 * pulse)),
                2.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
        )
        painter.drawArc(core_rect, int((-self._phase * 0.55 + 28.0) * 16), int(85 * 16))

        # Layer 7: Centered glowing "U.L.T.R.O.N" typography
        font = QFont(self._font_family)
        font.setWeight(QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        px = max(10, int(core_r * 0.34))
        max_text_w = core_r * 1.72
        while px > 10:
            font.setPixelSize(px)
            if QFontMetricsF(font).horizontalAdvance(self._label) <= max_text_w:
                break
            px -= 1
        font.setPixelSize(px)
        painter.setFont(font)

        text_rect = QRectF(cx - core_r, cy - core_r * 0.45, core_r * 2.0, core_r * 0.90)
        glow_outer = QColor(255, 34, 34, int(55 + 45 * energy))
        painter.setPen(glow_outer)
        for dx, dy in ((-1.6, 0.0), (1.6, 0.0), (0.0, -1.6), (0.0, 1.6), (-1.1, -1.1), (1.1, -1.1), (-1.1, 1.1), (1.1, 1.1)):
            painter.drawText(text_rect.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, self._label)

        glow_inner = QColor(255, 85, 65, int(110 + 55 * energy))
        painter.setPen(glow_inner)
        for dx, dy in ((-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)):
            painter.drawText(text_rect.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, self._label)

        painter.setPen(QColor("#FFF4F2"))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self._label)


class PowerCoreGaugeWidget(QWidget):
    """Circular segmented crimson Power Core gauge with embedded equalizer bars (Image 1)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(145, 145)
        self._percent = 100.0
        self._level = 0.15

    def set_values(self, percent: float, level: float | None = None) -> None:
        self._percent = max(0.0, min(100.0, float(percent)))
        if level is not None:
            self._level = max(0.05, min(1.0, float(level)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        radius = min(w, h) * 0.42

        segments = 16
        lit = round((self._percent / 100.0) * segments)
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)

        for idx in range(segments):
            angle_deg = 90 - (idx * (360.0 / segments))
            pen_color = QColor(GLOW_RED) if idx < lit else QColor(65, 14, 18, 170)
            painter.setPen(QPen(pen_color, 7.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(rect, int((angle_deg - 15) * 16), int(15 * 16))

        # Inner thin ring
        inner_r = radius * 0.76
        painter.setPen(QPen(QColor(BORDER_CRIMSON), 1.2))
        painter.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

        # Center percentage text
        painter.setPen(QColor(TEXT_PRIMARY))
        painter.setFont(QFont("Consolas", 16, QFont.Weight.Bold))
        painter.drawText(
            QRectF(cx - inner_r, cy - 22, inner_r * 2, 26),
            Qt.AlignmentFlag.AlignCenter,
            f"{int(round(self._percent))}%",
        )

        # Mini equalizer bars right beneath percentage
        bars = 9
        bar_w = 3.0
        gap = 2.5
        total_w = bars * bar_w + (bars - 1) * gap
        start_x = cx - total_w / 2.0
        base_y = cy + 20.0
        for b in range(bars):
            dist = abs(b - (bars - 1) / 2.0) / ((bars - 1) / 2.0)
            bh = max(4.0, (1.0 - 0.55 * dist) * (8.0 + 14.0 * self._level))
            bx = start_x + b * (bar_w + gap)
            painter.fillRect(QRectF(bx, base_y - bh, bar_w, bh), QColor(LED_ORANGE_RED))


class GlobalNetworkWidget(QWidget):
    """Dot-matrix crimson world network map with active telemetry nodes (Image 1)."""

    _NODES = (
        (0.18, 0.36), (0.26, 0.42), (0.31, 0.68),
        (0.49, 0.33), (0.54, 0.48), (0.64, 0.42),
        (0.73, 0.46), (0.81, 0.38), (0.83, 0.72),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(92)
        self._pulse = 0.0
        self._online = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(80)

    def set_online(self, online: bool) -> None:
        self._online = online
        self.update()

    def _tick(self) -> None:
        self._pulse = (self._pulse + 0.15) % (math.pi * 2)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())

        # Subtle world dot matrix background
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(130, 18, 28, 70))
        for gx in range(8, int(w) - 6, 8):
            for gy in range(8, int(h) - 6, 7):
                nx, ny = gx / w, gy / h
                in_americas = 0.12 < nx < 0.35 and 0.22 < ny < 0.80
                in_eurasia = 0.44 < nx < 0.88 and 0.20 < ny < 0.62
                in_africa = 0.46 < nx < 0.60 and 0.45 < ny < 0.80
                in_oceania = 0.76 < nx < 0.90 and 0.64 < ny < 0.84
                if in_americas or in_eurasia or in_africa or in_oceania:
                    painter.drawEllipse(QPointF(gx, gy), 1.1, 1.1)

        # Connection arcs
        line_color = QColor(GLOW_RED if self._online else "#664444")
        line_color.setAlpha(115)
        painter.setPen(QPen(line_color, 1.0))
        pts = [QPointF(nx * w, ny * h) for nx, ny in self._NODES]
        for idx in range(len(pts) - 1):
            painter.drawLine(pts[idx], pts[idx + 1])

        # Glowing nodes
        for idx, pt in enumerate(pts):
            r = 2.4 + 1.1 * math.sin(self._pulse + idx * 0.7)
            painter.setBrush(QColor(GLOW_RED if self._online else TEXT_MUTED))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(pt, r, r)


class SecurityApprovalDialog(QDialog):
    """Crimson modal authorization gate for MEDIUM/HIGH risk Windows actions."""

    def __init__(self, request: ActionRequest, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ULTRON SECURITY GATE")
        self.setModal(True)
        self.setMinimumWidth(440)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        header = QLabel("SECURITY GATE // AUTHORIZATION REQUIRED")
        header.setObjectName("PanelHeader")
        layout.addWidget(header)

        details = QLabel(
            f"ACTION : {request.action_name}\n"
            f"RISK   : {request.risk_level.value.upper()}\n"
            f"TARGET : {request.target or '-'}\n\n"
            f"{request.description}"
        )
        details.setWordWrap(True)
        details.setStyleSheet(
            f"background-color: #0D0D13; border: 1px solid {BORDER_CRIMSON}; "
            f"border-radius: 6px; padding: 10px; font-family: Consolas, monospace; font-size: 11px;"
        )
        layout.addWidget(details)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        deny_btn = QPushButton("DENY")
        deny_btn.clicked.connect(self.reject)
        deny_btn.setDefault(True)

        allow_btn = QPushButton("AUTHORIZE")
        allow_btn.setStyleSheet(
            f"background-color: rgba(200, 18, 30, 170); border: 1px solid {GLOW_RED}; color: #FFFFFF;"
        )
        allow_btn.clicked.connect(self.accept)

        btn_row.addWidget(deny_btn)
        btn_row.addWidget(allow_btn)
        layout.addLayout(btn_row)


class MemoryDialog(QDialog):
    """Interactive MongoDB operator memory viewer and editor."""

    def __init__(
        self,
        memory_manager: MemoryManager,
        on_changed=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._memory = memory_manager
        self._on_changed = on_changed
        self.setWindowTitle("ULTRON // MONGODB OPERATOR MEMORY")
        self.setMinimumSize(500, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self._status_label = QLabel()
        self._status_label.setObjectName("PanelHeader")
        layout.addWidget(self._status_label)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Operator Name:"))
        self._name_input = QLineEdit()
        save_name_btn = QPushButton("SAVE NAME")
        save_name_btn.clicked.connect(self._save_name)
        name_row.addWidget(self._name_input, 1)
        name_row.addWidget(save_name_btn)
        layout.addLayout(name_row)

        self._facts_list = QListWidget()
        layout.addWidget(self._facts_list, 1)

        add_row = QHBoxLayout()
        self._fact_input = QLineEdit()
        self._fact_input.setPlaceholderText("Add a new fact for ULTRON to remember...")
        add_btn = QPushButton("ADD FACT")
        add_btn.clicked.connect(self._add_fact)
        del_btn = QPushButton("DELETE SELECTED")
        del_btn.clicked.connect(self._delete_selected)
        add_row.addWidget(self._fact_input, 1)
        add_row.addWidget(add_btn)
        add_row.addWidget(del_btn)
        layout.addLayout(add_row)

        close_row = QHBoxLayout()
        close_row.addStretch(1)
        close_btn = QPushButton("CLOSE")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

        self._refresh()

    def _refresh(self) -> None:
        status = self._memory.get_status()
        profile = self._memory.get_profile()
        conn = "CONNECTED" if status.connected else "LOCAL JSON FALLBACK"
        self._status_label.setText(
            f"MEMORY CORE // {status.backend.upper()} ({conn}) · DB: {status.database} · MSG LOGS: {status.messages_count}"
        )
        self._name_input.setText(profile.operator_name)
        self._facts_list.clear()
        for fact in profile.facts:
            self._facts_list.addItem(fact)

    def _notify(self) -> None:
        self._refresh()
        if self._on_changed is not None:
            self._on_changed()

    def _save_name(self) -> None:
        if self._name_input.text().strip():
            self._memory.store.set_operator_name(self._name_input.text().strip())
            self._notify()

    def _add_fact(self) -> None:
        text = self._fact_input.text().strip()
        if text:
            self._memory.store.add_fact(text)
            self._fact_input.clear()
            self._notify()

    def _delete_selected(self) -> None:
        item = self._facts_list.currentItem()
        if item is not None:
            self._memory.store.remove_fact(item.text())
            self._notify()
