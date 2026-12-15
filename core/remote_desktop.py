"""Bidirectional AnyDesk-style Remote Desktop & Screen Mirroring engine for ULTRON."""

from __future__ import annotations

import base64
import io
import threading
import time
from typing import Any, Callable


def _clamp01(value: Any, default: float = 0.5) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num > 1.0 and num <= 100.0:
        # Support 0-100 percentage callers transparently by normalizing to 0..1
        num = num / 100.0
    return max(0.0, min(1.0, num))


class RemoteDesktopEngine:
    """Thread-safe coordinator for PC->iPhone screen streaming, remote input, and iPhone->PC mirroring."""

    def __init__(self, screen_capture_fn: Callable[[], Any] | None = None) -> None:
        self._lock = threading.RLock()
        self._screen_capture_fn = screen_capture_fn

        self.pc_stream_active: bool = False
        self.allow_pc_control: bool = True
        self.iphone_mirror_active: bool = False
        self.target_fps: int = 4

        self.pc_frames_sent: int = 0
        self.pc_inputs_dispatched: int = 0
        self.iphone_frames_received: int = 0
        self.last_pc_frame_ts: float = 0.0
        self.last_iphone_frame_ts: float = 0.0
        self.last_input_action: str = ""
        self.last_error: str = ""

        self._last_screen_size: tuple[int, int] = (1920, 1080)
        self._iphone_frame_bytes: bytes | None = None
        self._iphone_frame_b64: str = ""
        self._iphone_frame_width: int = 0
        self._iphone_frame_height: int = 0

    def _default_capture(self) -> Any:
        try:
            from PIL import ImageGrab

            return ImageGrab.grab(all_screens=False)
        except Exception:
            import pyautogui

            return pyautogui.screenshot()

    def _get_screen_size(self) -> tuple[int, int]:
        try:
            import pyautogui

            w, h = pyautogui.size()
            if w > 0 and h > 0:
                return (int(w), int(h))
        except Exception:
            pass
        with self._lock:
            return self._last_screen_size

    def configure_session(
        self,
        *,
        pc_stream_active: bool | None = None,
        allow_pc_control: bool | None = None,
        iphone_mirror_active: bool | None = None,
        target_fps: int | None = None,
        emergency_stop: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if emergency_stop:
                self.pc_stream_active = False
                self.allow_pc_control = False
                self.iphone_mirror_active = False
                self.last_input_action = "emergency_stop"
            else:
                if pc_stream_active is not None:
                    self.pc_stream_active = bool(pc_stream_active)
                if allow_pc_control is not None:
                    self.allow_pc_control = bool(allow_pc_control)
                if iphone_mirror_active is not None:
                    self.iphone_mirror_active = bool(iphone_mirror_active)
                if target_fps is not None:
                    self.target_fps = max(1, min(15, int(target_fps)))
            return self.get_status()

    def capture_pc_frame(self, max_width: int = 1080, quality: int = 58) -> dict[str, Any]:
        try:
            capture_fn = self._screen_capture_fn or self._default_capture
            img = capture_fn()
            if img is None:
                raise RuntimeError("Screen capture returned None.")

            orig_w, orig_h = img.size
            if img.mode != "RGB":
                img = img.convert("RGB")

            max_w = max(160, min(2560, int(max_width)))
            q = max(20, min(95, int(quality)))
            if orig_w > max_w and orig_w > 0:
                new_h = max(1, int(round(orig_h * (max_w / float(orig_w)))))
                from PIL import Image

                resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR", Image.BILINEAR)
                img = img.resize((max_w, new_h), resample=resample)

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=q, optimize=False)
            jpeg_bytes = buf.getvalue()
            b64 = base64.b64encode(jpeg_bytes).decode("ascii")
            now = time.time()

            with self._lock:
                self._last_screen_size = (int(orig_w), int(orig_h))
                self.pc_frames_sent += 1
                self.last_pc_frame_ts = now
                self.last_error = ""
                frame_count = self.pc_frames_sent

            return {
                "ok": True,
                "jpeg_bytes": jpeg_bytes,
                "image_b64": b64,
                "width": img.size[0],
                "height": img.size[1],
                "screen_width": orig_w,
                "screen_height": orig_h,
                "timestamp": now,
                "frame_count": frame_count,
            }
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            return {
                "ok": False,
                "error": str(exc),
            }

    def dispatch_pc_input(self, event: dict[str, Any], controller: Any) -> dict[str, Any]:
        with self._lock:
            if not self.allow_pc_control:
                return {
                    "ok": False,
                    "blocked": True,
                    "error": "Remote PC input control is disabled on laptop.",
                }

        if controller is None:
            return {"ok": False, "error": "WindowsController unavailable."}

        action = str(event.get("action") or "").strip().lower()
        screen_w, screen_h = self._get_screen_size()

        try:
            if action == "click":
                x_norm = _clamp01(event.get("x"), 0.5)
                y_norm = _clamp01(event.get("y"), 0.5)
                button = str(event.get("button") or "left").strip().lower()
                if button not in ("left", "right", "middle"):
                    button = "left"
                clicks = max(1, min(3, int(event.get("clicks") or 1)))
                res = controller.click_at_percent(
                    x_norm * 100.0,
                    y_norm * 100.0,
                    button=button,
                    clicks=clicks,
                )
            elif action == "move":
                x_norm = _clamp01(event.get("x"), 0.5)
                y_norm = _clamp01(event.get("y"), 0.5)
                px = int(round(x_norm * max(1, screen_w - 1)))
                py = int(round(y_norm * max(1, screen_h - 1)))
                res = controller.mouse_move(px, py, duration=0.05)
            elif action == "drag":
                x1_norm = _clamp01(event.get("x1"), _clamp01(event.get("x"), 0.5))
                y1_norm = _clamp01(event.get("y1"), _clamp01(event.get("y"), 0.5))
                x2_norm = _clamp01(event.get("x2"), x1_norm)
                y2_norm = _clamp01(event.get("y2"), y1_norm)
                x1 = int(round(x1_norm * max(1, screen_w - 1)))
                y1 = int(round(y1_norm * max(1, screen_h - 1)))
                x2 = int(round(x2_norm * max(1, screen_w - 1)))
                y2 = int(round(y2_norm * max(1, screen_h - 1)))
                button = str(event.get("button") or "left").strip().lower()
                res = controller.mouse_drag(x1, y1, x2, y2, duration=0.18, button=button)
            elif action == "scroll":
                clicks = int(event.get("clicks") or 0)
                if clicks == 0:
                    dy = float(event.get("dy") or 0)
                    clicks = int(round(dy))
                res = controller.mouse_scroll(clicks=clicks)
            elif action == "type_text":
                text = str(event.get("text") or "")
                press_enter = bool(event.get("press_enter", False))
                res = controller.type_text(text=text, press_enter=press_enter)
            elif action == "key":
                key = str(event.get("key") or "").strip()
                if not key:
                    return {"ok": False, "error": "Missing key parameter."}
                presses = max(1, min(10, int(event.get("presses") or 1)))
                res = controller.press_key(key=key, presses=presses)
            elif action == "hotkey":
                combo = str(event.get("combo") or "").strip()
                if not combo:
                    return {"ok": False, "error": "Missing combo parameter."}
                res = controller.send_hotkey(combo=combo)
            else:
                return {"ok": False, "error": f"Unsupported remote input action: {action!r}"}

            ok = bool(getattr(res, "ok", True))
            msg = str(getattr(res, "message", f"Dispatched {action}"))
            with self._lock:
                if ok:
                    self.pc_inputs_dispatched += 1
                    self.last_input_action = action
                    self.last_error = ""
                else:
                    self.last_error = msg
            return {
                "ok": ok,
                "action": action,
                "message": msg,
                "pc_inputs_dispatched": self.pc_inputs_dispatched,
            }
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            return {"ok": False, "action": action, "error": str(exc)}

    def update_iphone_frame(
        self,
        *,
        image_b64: str,
        width: int = 0,
        height: int = 0,
        source: str = "iphone_15",
    ) -> dict[str, Any]:
        clean_b64 = (image_b64 or "").strip()
        if clean_b64.startswith("data:") and "," in clean_b64:
            clean_b64 = clean_b64.split(",", 1)[1].strip()
        if not clean_b64:
            return {"ok": False, "error": "Empty iPhone frame payload."}
        try:
            raw = base64.b64decode(clean_b64, validate=True)
        except Exception as exc:
            return {"ok": False, "error": f"Invalid base64 frame: {exc}"}

        now = time.time()
        with self._lock:
            self._iphone_frame_bytes = raw
            self._iphone_frame_b64 = clean_b64
            self._iphone_frame_width = max(0, int(width))
            self._iphone_frame_height = max(0, int(height))
            self.iphone_mirror_active = True
            self.iphone_frames_received += 1
            self.last_iphone_frame_ts = now
            self.last_error = ""
            count = self.iphone_frames_received

        return {
            "ok": True,
            "source": source,
            "width": self._iphone_frame_width,
            "height": self._iphone_frame_height,
            "bytes": len(raw),
            "timestamp": now,
            "frame_count": count,
        }

    def get_iphone_frame(self) -> dict[str, Any]:
        with self._lock:
            if not self._iphone_frame_b64:
                return {
                    "ok": False,
                    "has_frame": False,
                    "image_b64": "",
                    "width": 0,
                    "height": 0,
                    "timestamp": 0.0,
                    "frame_count": self.iphone_frames_received,
                }
            return {
                "ok": True,
                "has_frame": True,
                "image_b64": self._iphone_frame_b64,
                "jpeg_bytes": self._iphone_frame_bytes,
                "width": self._iphone_frame_width,
                "height": self._iphone_frame_height,
                "timestamp": self.last_iphone_frame_ts,
                "frame_count": self.iphone_frames_received,
            }

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "pc_stream_active": self.pc_stream_active,
                "allow_pc_control": self.allow_pc_control,
                "iphone_mirror_active": self.iphone_mirror_active,
                "target_fps": self.target_fps,
                "pc_frames_sent": self.pc_frames_sent,
                "pc_inputs_dispatched": self.pc_inputs_dispatched,
                "iphone_frames_received": self.iphone_frames_received,
                "last_pc_frame_ts": self.last_pc_frame_ts,
                "last_iphone_frame_ts": self.last_iphone_frame_ts,
                "last_input_action": self.last_input_action,
                "last_error": self.last_error,
                "has_iphone_frame": bool(self._iphone_frame_b64),
                "screen_width": self._last_screen_size[0],
                "screen_height": self._last_screen_size[1],
            }
