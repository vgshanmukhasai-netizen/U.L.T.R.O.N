"""Low-latency Voice Pipeline: Sentence Chunking, Adaptive VAD, Mic Selection & Calibration."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import importlib.util
import json
import logging
from pathlib import Path
import re
import threading
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def split_into_speech_chunks(text: str, max_chars: int = 220) -> list[str]:
    """Split a response into natural spoken sentence chunks so Sentence 1 plays immediately."""
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return []
    raw_sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: list[str] = []
    for sent in raw_sentences:
        s = sent.strip()
        if not s:
            continue
        while len(s) > max_chars:
            cut = s.rfind(",", 0, max_chars)
            if cut < max_chars // 3:
                cut = s.rfind(" ", 0, max_chars)
            if cut <= 0:
                cut = max_chars
            chunks.append(s[:cut].strip())
            s = s[cut:].lstrip(" ,")
        if s:
            chunks.append(s)
    return chunks


class AdaptiveVAD:
    """Lightweight numpy RMS + Zero-Crossing-Rate Voice Activity Detector (no heavy deps)."""

    def __init__(self, initial_noise_floor: float = 0.008, sensitivity: float = 0.65) -> None:
        self.noise_floor = max(0.001, float(initial_noise_floor))
        self.sensitivity = max(0.1, min(1.0, float(sensitivity)))
        self._silence_ms = 0.0

    def analyze_frame(self, pcm: np.ndarray, sample_rate: int = 16000) -> dict[str, Any]:
        arr = np.asarray(pcm, dtype=np.float32)
        if arr.ndim > 1:
            arr = np.mean(arr, axis=1)
        if arr.size == 0:
            return {"is_speech": False, "rms": 0.0, "zcr": 0.0, "noise_floor": round(self.noise_floor, 5), "silence_ms": round(self._silence_ms, 1)}

        # Normalize int16-scale PCM automatically
        if float(np.max(np.abs(arr))) > 2.0:
            arr = arr / 32768.0
        arr = arr - float(np.mean(arr))
        rms = float(np.sqrt(np.mean(arr * arr)))
        signs = np.signbit(arr)
        zcr = float(np.mean(signs[1:] != signs[:-1])) if arr.size > 1 else 0.0

        # Higher sensitivity lowers the threshold multiplier
        multiplier = 3.8 - (self.sensitivity * 2.0)  # 1.8x at 1.0 -> 3.6x at 0.1
        threshold = max(0.012, self.noise_floor * multiplier)
        is_speech = bool(rms > threshold and 0.005 <= zcr <= 0.62)

        frame_ms = (arr.size / max(1, sample_rate)) * 1000.0
        if is_speech:
            self._silence_ms = 0.0
        else:
            self._silence_ms += frame_ms
            # Slowly adapt ambient noise floor during quiet frames
            self.noise_floor = max(0.001, min(0.2, self.noise_floor * 0.94 + rms * 0.06))

        return {
            "is_speech": is_speech,
            "rms": round(rms, 5),
            "zcr": round(zcr, 4),
            "noise_floor": round(self.noise_floor, 5),
            "silence_ms": round(self._silence_ms, 1),
        }


def detect_wake_engines() -> dict[str, bool]:
    """Check which local wake-word / VAD / STT packages are genuinely installed."""
    return {
        "openwakeword": bool(importlib.util.find_spec("openwakeword")),
        "pvporcupine": bool(importlib.util.find_spec("pvporcupine")),
        "silero_vad": bool(importlib.util.find_spec("silero_vad")),
        "faster_whisper": bool(importlib.util.find_spec("faster_whisper")),
        "adaptive_vad": True,
    }


def list_microphones() -> list[dict[str, Any]]:
    """Query real host input microphones via sounddevice (graceful empty list if headless)."""
    try:
        import sounddevice as sd

        devs = sd.query_devices()
        default_in = None
        try:
            default_in = sd.default.device[0]
        except Exception:
            pass
        mics: list[dict[str, Any]] = []
        for idx, dev in enumerate(devs):
            ch = int(dev.get("max_input_channels") or 0)
            if ch > 0:
                mics.append(
                    {
                        "index": idx,
                        "name": str(dev.get("name") or f"Input {idx}"),
                        "channels": ch,
                        "sample_rate": int(round(float(dev.get("default_samplerate") or 16000))),
                        "is_default": idx == default_in,
                    }
                )
        return mics
    except Exception:
        return []


class VoicePipelineManager:
    """Thread-safe wake-word, microphone calibration & streaming TTS config store."""

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = Path(storage_path)
        self._lock = threading.RLock()
        self._wake_logs: deque[dict[str, Any]] = deque(maxlen=40)
        self._config: dict[str, Any] = {
            "mic_device_index": None,
            "mic_device_name": "Default Input",
            "sensitivity": 0.65,
            "frame_size": 512,
            "silence_timeout_ms": 750,
            "streaming_tts_enabled": True,
            "noise_suppression": True,
            "noise_floor": 0.008,
        }
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                return
            try:
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k in self._config:
                        if k in raw:
                            self._config[k] = raw[k]
            except Exception as exc:
                logger.warning("Failed to load voice pipeline config: %s", exc)

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(json.dumps(self._config, indent=2), encoding="utf-8")

    @property
    def streaming_tts_enabled(self) -> bool:
        with self._lock:
            return bool(self._config.get("streaming_tts_enabled", True))

    def update_config(
        self,
        mic_device_index: int | None = None,
        mic_device_name: str | None = None,
        sensitivity: float | None = None,
        frame_size: int | None = None,
        silence_timeout_ms: int | None = None,
        streaming_tts_enabled: bool | None = None,
        noise_suppression: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if mic_device_index is not None:
                self._config["mic_device_index"] = int(mic_device_index)
            if mic_device_name is not None:
                self._config["mic_device_name"] = mic_device_name.strip()
            if sensitivity is not None:
                self._config["sensitivity"] = round(max(0.1, min(1.0, float(sensitivity))), 2)
            if frame_size is not None and int(frame_size) in {320, 512, 1280}:
                self._config["frame_size"] = int(frame_size)
            if silence_timeout_ms is not None:
                self._config["silence_timeout_ms"] = max(400, min(1500, int(silence_timeout_ms)))
            if streaming_tts_enabled is not None:
                self._config["streaming_tts_enabled"] = bool(streaming_tts_enabled)
            if noise_suppression is not None:
                self._config["noise_suppression"] = bool(noise_suppression)
            self._save()
            return dict(self._config)

    def calibrate_noise_floor(self, duration_s: float = 0.35) -> dict[str, Any]:
        try:
            import sounddevice as sd

            sr = 16000
            frames = max(1600, int(sr * max(0.15, min(1.5, duration_s))))
            with self._lock:
                dev_idx = self._config.get("mic_device_index")
            rec = sd.rec(frames, samplerate=sr, channels=1, dtype="float32", device=dev_idx)
            sd.wait()
            arr = np.asarray(rec, dtype=np.float32).reshape(-1)
            arr = arr - float(np.mean(arr))
            rms = float(np.sqrt(np.mean(arr * arr))) if arr.size else 0.008
            floor = round(max(0.002, min(0.15, rms)), 5)
            with self._lock:
                self._config["noise_floor"] = floor
                self._save()
            return {"ok": True, "noise_floor": floor, "calibrated": True, "detail": f"Measured ambient RMS {floor}."}
        except Exception as exc:
            return {"ok": False, "noise_floor": self._config["noise_floor"], "calibrated": False, "detail": f"Calibration skipped: {exc}"}

    def recover_microphone(self) -> dict[str, Any]:
        mics = list_microphones()
        if not mics:
            return {"ok": False, "device_name": "", "device_index": None, "detail": "No input microphone detected."}
        default_mic = next((m for m in mics if m.get("is_default")), mics[0])
        with self._lock:
            self._config["mic_device_index"] = default_mic["index"]
            self._config["mic_device_name"] = default_mic["name"]
            self._save()
        return {
            "ok": True,
            "device_index": default_mic["index"],
            "device_name": default_mic["name"],
            "detail": f"Active microphone verified: {default_mic['name']}",
        }

    def log_wake_event(self, transcript: str, matched: bool, confidence: float = 0.0, latency_ms: float = 0.0) -> None:
        with self._lock:
            self._wake_logs.appendleft(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "transcript": (transcript or "")[:80],
                    "matched": bool(matched),
                    "confidence": round(float(confidence), 2),
                    "latency_ms": round(float(latency_ms), 1),
                }
            )

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            cfg = dict(self._config)
            logs = list(self._wake_logs)
        return {
            "config": cfg,
            "microphones": list_microphones(),
            "engines": detect_wake_engines(),
            "wake_logs": logs,
        }
