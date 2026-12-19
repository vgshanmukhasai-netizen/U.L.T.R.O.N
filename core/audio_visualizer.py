"""Live audio spectrum analyzer for ULTRON's music-reactive neural core.

Uses sounddevice + numpy FFT with graceful fallback when no audio capture
device is present (headless servers, CI, or muted environments).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import numpy as np

logger = logging.getLogger(__name__)

NUM_BANDS = 12


def _empty_spectrum(active: bool = False) -> dict[str, Any]:
    return {
        "active": active,
        "level": 0.0,
        "bass": 0.0,
        "mid": 0.0,
        "treble": 0.0,
        "bands": [0.0] * NUM_BANDS,
        "beat": False,
    }


def compute_spectrum(
    samples: np.ndarray,
    sample_rate: int = 44100,
    num_bands: int = NUM_BANDS,
    prev_bass: float = 0.0,
) -> dict[str, Any]:
    """Compute normalized RMS level, bass/mid/treble energy, log bands, and beat flag."""
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)

    n = int(arr.size)
    if n < 16 or sample_rate <= 0:
        return {
            "level": 0.0,
            "bass": 0.0,
            "mid": 0.0,
            "treble": 0.0,
            "bands": [0.0] * num_bands,
            "beat": False,
        }

    # Remove DC offset before FFT
    arr = arr - float(np.mean(arr))
    rms = float(np.sqrt(np.mean(arr * arr)))
    level = float(np.clip(rms * 2.2, 0.0, 1.0))

    window = np.hanning(n).astype(np.float32)
    win_sum = float(np.sum(window)) or 1.0
    fft_vals = np.fft.rfft(arr * window)
    # Single-sided amplitude spectrum scaled so a 1.0 amplitude sine ~= 1.0 peak
    mag = np.abs(fft_vals) * (2.0 / win_sum)
    freqs = np.fft.rfftfreq(n, d=1.0 / float(sample_rate))

    def _band_energy(f_lo: float, f_hi: float) -> float:
        mask = (freqs >= f_lo) & (freqs < f_hi)
        if not np.any(mask):
            return 0.0
        seg = mag[mask]
        # Blend peak and RMS so narrowband tones and broad music both respond well
        peak = float(np.max(seg))
        energy = float(np.sqrt(np.mean(seg * seg)))
        val = 0.72 * peak + 0.28 * energy * 1.5
        return float(np.clip(val * 1.15, 0.0, 1.0))

    bass = _band_energy(20.0, 250.0)
    mid = _band_energy(250.0, 2000.0)
    treble = _band_energy(2000.0, min(12000.0, sample_rate * 0.49))

    f_min = 30.0
    f_max = max(f_min * 2.0, min(14000.0, float(sample_rate) * 0.49))
    edges = np.geomspace(f_min, f_max, num_bands + 1)
    bands: list[float] = []
    for i in range(num_bands):
        bands.append(round(_band_energy(float(edges[i]), float(edges[i + 1])), 4))

    beat = bool(bass > 0.42 or (bass - float(prev_bass) > 0.16 and bass > 0.25))

    return {
        "level": round(level, 4),
        "bass": round(bass, 4),
        "mid": round(mid, 4),
        "treble": round(treble, 4),
        "bands": bands,
        "beat": beat,
    }


def _select_input_device(sd_mod: Any, source: str = "auto") -> tuple[int | None, str, int, int]:
    """Select an appropriate input/loopback device for live audio analysis."""
    devices = sd_mod.query_devices()
    preferred_keywords = ("stereo mix", "loopback", "what u hear", "cable output", "wave out")

    def _info(idx: int) -> tuple[int, str, int, int]:
        dev = devices[idx]
        sr = int(round(float(dev.get("default_samplerate") or 44100)))
        ch = min(2, max(1, int(dev.get("max_input_channels") or 1)))
        return idx, str(dev.get("name") or f"Device {idx}"), sr, ch

    # Specific numeric index
    if source and source.isdigit():
        idx = int(source)
        if 0 <= idx < len(devices) and int(devices[idx].get("max_input_channels") or 0) > 0:
            return _info(idx)

    # Prefer loopback/stereo mix when auto or loopback requested
    if source in ("auto", "loopback", "system"):
        for idx, dev in enumerate(devices):
            if int(dev.get("max_input_channels") or 0) <= 0:
                continue
            name_low = str(dev.get("name") or "").lower()
            if any(k in name_low for k in preferred_keywords):
                return _info(idx)

    # Fallback to default input device
    try:
        default_in = sd_mod.default.device[0]
        if default_in is not None and int(default_in) >= 0:
            idx = int(default_in)
            if idx < len(devices) and int(devices[idx].get("max_input_channels") or 0) > 0:
                return _info(idx)
    except Exception:
        pass

    # Final fallback: first device with input channels
    for idx, dev in enumerate(devices):
        if int(dev.get("max_input_channels") or 0) > 0:
            return _info(idx)

    return None, "", 44100, 1


class AudioVisualizerEngine:
    """Thread-safe live audio spectrum streamer for ULTRON HUD."""

    def __init__(
        self,
        on_spectrum: Callable[[dict[str, Any]], None] | None = None,
        sample_rate: int = 44100,
        block_size: int = 2048,
        target_hz: float = 18.0,
    ) -> None:
        self._on_spectrum = on_spectrum
        self._default_sr = sample_rate
        self._block_size = block_size
        self._min_interval = 1.0 / max(1.0, float(target_hz))

        self._lock = threading.RLock()
        self._stream: Any = None
        self._active = False
        self._source = "auto"
        self._device_name = ""
        self._sample_rate = sample_rate
        self._last_error = ""
        self._last_emit = 0.0
        self._prev_bass = 0.0
        self._latest = _empty_spectrum(active=False)

    def start(self, source: str = "auto") -> dict[str, Any]:
        """Start streaming FFT audio spectrum events."""
        with self._lock:
            if self._active and self._stream is not None and self._source == source:
                return {"ok": True, **self.get_status()}
            self._stop_locked(emit_reset=False)

            try:
                import sounddevice as sd
            except Exception as exc:
                self._last_error = f"sounddevice unavailable: {exc}"
                return {"ok": False, "error": self._last_error, **self.get_status()}

            try:
                dev_idx, dev_name, dev_sr, channels = _select_input_device(sd, source=source)
                if dev_idx is None:
                    self._last_error = "No audio input or loopback device available."
                    return {"ok": False, "error": self._last_error, **self.get_status()}

                self._source = source
                self._device_name = dev_name
                self._sample_rate = dev_sr or self._default_sr
                self._prev_bass = 0.0
                self._last_emit = 0.0
                self._last_error = ""

                def _callback(indata: np.ndarray, _frames: int, _time_info: Any, status: Any) -> None:
                    if status:
                        logger.debug("AudioVisualizer status: %s", status)
                    now = time.monotonic()
                    if now - self._last_emit < self._min_interval:
                        return
                    self._last_emit = now
                    spec = compute_spectrum(
                        indata,
                        sample_rate=self._sample_rate,
                        num_bands=NUM_BANDS,
                        prev_bass=self._prev_bass,
                    )
                    self._prev_bass = float(spec["bass"])
                    payload = {"type": "audio_spectrum", "active": True, **spec}
                    with self._lock:
                        self._latest = {"active": True, **spec}
                    if self._on_spectrum is not None:
                        try:
                            self._on_spectrum(payload)
                        except Exception:
                            pass

                stream = sd.InputStream(
                    device=dev_idx,
                    channels=channels,
                    samplerate=self._sample_rate,
                    blocksize=self._block_size,
                    dtype="float32",
                    callback=_callback,
                )
                stream.start()
                self._stream = stream
                self._active = True
                self._latest = _empty_spectrum(active=True)
                logger.info("AudioVisualizer started on '%s' (%d Hz)", dev_name, self._sample_rate)
                return {"ok": True, **self.get_status()}
            except Exception as exc:
                self._last_error = f"Audio capture failed: {exc}"
                self._active = False
                self._stream = None
                logger.warning("AudioVisualizer failed to start: %s", exc)
                return {"ok": False, "error": self._last_error, **self.get_status()}

    def _stop_locked(self, emit_reset: bool = True) -> None:
        stream = self._stream
        self._stream = None
        self._active = False
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        self._latest = _empty_spectrum(active=False)
        if emit_reset and self._on_spectrum is not None:
            try:
                self._on_spectrum({"type": "audio_spectrum", **_empty_spectrum(active=False)})
            except Exception:
                pass

    def stop(self) -> dict[str, Any]:
        """Stop streaming FFT audio spectrum events."""
        with self._lock:
            self._stop_locked(emit_reset=True)
            return {"ok": True, **self.get_status()}

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self._active,
                "source": self._source,
                "device": self._device_name,
                "sample_rate": self._sample_rate,
                "error": self._last_error,
                "latest": dict(self._latest),
            }
