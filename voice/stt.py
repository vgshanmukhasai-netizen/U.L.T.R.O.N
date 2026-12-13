"""Microphone capture and high-accuracy speech recognition via local faster-whisper + Google STT."""

from collections import deque
from collections.abc import Callable
import logging
from pathlib import Path
import queue
import threading
import time
from typing import Any

import numpy as np
from pydantic import BaseModel
import sounddevice as sd
import speech_recognition as sr

from core.events import EventBus, EventType

_log = logging.getLogger("ultron.voice.stt")

_DEFAULT_WHISPER_PROMPT = (
    "Hey Ultron, Ultron, Shannu, open Chrome, VS Code, Notepad, Terminal, WhatsApp, "
    "YouTube, Settings, Wi-Fi, Bluetooth, brightness, volume, PowerShell, take screenshot."
)


class ListenResult(BaseModel):
    """Result of a single microphone capture and transcription attempt."""

    text: str | None = None
    heard_speech: bool = False
    error: str | None = None


def normalize_pcm(pcm: np.ndarray) -> np.ndarray:
    """Remove DC offset and gently boost quiet laptop mic audio without clipping."""
    if pcm.size == 0:
        return pcm.astype(np.int16)
    arr = pcm.astype(np.float32)
    arr = arr - float(np.mean(arr))
    peak = float(np.max(np.abs(arr)))
    if peak > 1.0:
        gain = min(6.0, 22000.0 / peak)
        if gain > 1.05:
            arr = arr * gain
    return np.clip(arr, -32768.0, 32767.0).astype(np.int16)


def select_best_transcript(raw_result: Any, wake_word: str = "hey ultron") -> str | None:
    """Pick the best transcript from Google SpeechRecognition output (`show_all=True` or str)."""
    if isinstance(raw_result, str):
        cleaned = raw_result.strip()
        return cleaned or None
    if not isinstance(raw_result, dict):
        return None

    alternatives = raw_result.get("alternative")
    if not isinstance(alternatives, list) or not alternatives:
        return None

    from voice.listener import extract_wake_command

    top_alts = [alt for alt in alternatives[:5] if isinstance(alt, dict) and alt.get("transcript")]
    if not top_alts:
        return None

    for alt in top_alts:
        candidate = str(alt["transcript"]).strip()
        matched, _ = extract_wake_command(candidate, wake_word)
        if matched:
            return candidate

    best = max(top_alts, key=lambda item: float(item.get("confidence", 0.0)))
    return str(best["transcript"]).strip() or None


class SpeechRecognizer:
    """Records voice with a 0.45s pre-roll, sensitive laptop noise floor, and faster-whisper STT."""

    def __init__(
        self,
        sample_rate: int = 16000,
        energy_threshold: float = 180.0,
        language: str = "en-IN",
        wake_word: str = "hey ultron",
        event_bus: EventBus | None = None,
        whisper_model_size: str = "tiny.en",
        whisper_cache_dir: Path | None = None,
    ) -> None:
        self._sample_rate = sample_rate
        self._energy_threshold = energy_threshold
        self._language = language
        self._wake_word = wake_word
        self._event_bus = event_bus
        self._whisper_model_size = whisper_model_size
        self._whisper_cache_dir = whisper_cache_dir or (
            Path(__file__).resolve().parent.parent / "data" / "whisper_models"
        )
        self._whisper_model: Any = None
        self._whisper_lock = threading.Lock()
        self._recognizer = sr.Recognizer()

    @property
    def language(self) -> str:
        return self._language

    @property
    def is_whisper_ready(self) -> bool:
        return self._whisper_model is not None

    @property
    def engine_name(self) -> str:
        if self._whisper_model is not None:
            return f"faster-whisper ({self._whisper_model_size})"
        return "google-stt"

    def set_language(self, language: str) -> None:
        if language.strip():
            self._language = language.strip()

    def set_wake_word(self, wake_word: str) -> None:
        if wake_word.strip():
            self._wake_word = wake_word.strip()

    def load_whisper_model(self) -> bool:
        """Load faster-whisper model cleanly for local offline low-latency STT."""
        with self._whisper_lock:
            if self._whisper_model is not None:
                return True
            try:
                from faster_whisper import WhisperModel

                self._whisper_cache_dir.mkdir(parents=True, exist_ok=True)
                self._whisper_model = WhisperModel(
                    self._whisper_model_size,
                    device="cpu",
                    compute_type="int8",
                    download_root=str(self._whisper_cache_dir),
                )
                _log.info("Loaded local faster-whisper model '%s' (int8 CPU)", self._whisper_model_size)
                return True
            except Exception as exc:
                _log.warning("Could not load faster-whisper (%s); keeping Google STT fallback.", exc)
                return False

    def warm_up_whisper_async(self, on_ready: Callable[[bool], None] | None = None) -> None:
        def _worker() -> None:
            ok = self.load_whisper_model()
            if on_ready is not None:
                on_ready(ok)

        threading.Thread(target=_worker, daemon=True, name="ultron-whisper-load").start()

    def _emit_level(self, level: float, callback: Callable[[float], None] | None) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        if callback is not None:
            callback(clamped)
        if self._event_bus is not None:
            self._event_bus.emit(EventType.VOICE_LEVEL, "stt", {"level": clamped})

    def _transcribe_with_whisper(self, normalized_pcm: np.ndarray) -> str | None:
        model = self._whisper_model
        if model is None:
            return None
        lang_prefix = self._language.split("-")[0].lower() if self._language else "en"
        # .en Whisper checkpoints only support English; defer non-English to Google STT
        if self._whisper_model_size.endswith(".en") and lang_prefix != "en":
            return None

        audio_f32 = normalized_pcm.astype(np.float32) / 32768.0
        prompt = f"{self._wake_word}, {_DEFAULT_WHISPER_PROMPT}"
        try:
            with self._whisper_lock:
                segments, _info = model.transcribe(
                    audio_f32,
                    language=lang_prefix,
                    beam_size=1,
                    best_of=1,
                    vad_filter=True,
                    condition_on_previous_text=False,
                    initial_prompt=prompt,
                )
                text = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
            return text or None
        except Exception as exc:
            _log.warning("faster-whisper inference error: %s", exc)
            return None

    def _transcribe_frames(self, frames: list[np.ndarray]) -> ListenResult:
        if not frames:
            return ListenResult(text=None, heard_speech=False, error=None)
        normalized = normalize_pcm(np.concatenate(frames))

        if self._whisper_model is not None:
            whisper_text = self._transcribe_with_whisper(normalized)
            if whisper_text:
                _log.info("STT [faster-whisper] heard: %r", whisper_text)
                return ListenResult(text=whisper_text, heard_speech=True, error=None)

        audio_data = sr.AudioData(normalized.tobytes(), self._sample_rate, 2)
        try:
            raw = self._recognizer.recognize_google(
                audio_data,
                language=self._language,
                show_all=True,
            )
            transcript = select_best_transcript(raw, wake_word=self._wake_word)
            if transcript:
                _log.info("STT [google] heard: %r", transcript)
            return ListenResult(text=transcript, heard_speech=True, error=None)
        except sr.UnknownValueError:
            return ListenResult(text=None, heard_speech=True, error=None)
        except sr.RequestError as exc:
            _log.warning("Speech recognition service error: %s", exc)
            return ListenResult(text=None, heard_speech=True, error=f"Speech recognition offline: {exc}")
        except Exception as exc:
            _log.warning("Unexpected STT error: %s", exc)
            return ListenResult(text=None, heard_speech=True, error=str(exc))

    def listen_once(
        self,
        listen_timeout: float = 6.0,
        phrase_time_limit: float = 12.0,
        silence_duration: float = 0.95,
        on_level: Callable[[float], None] | None = None,
        stop_flag: Callable[[], bool] | None = None,
    ) -> ListenResult:
        """Capture one spoken phrase with a 0.45s pre-roll buffer and transcribe it."""
        block_duration = 0.05
        block_size = int(self._sample_rate * block_duration)
        pre_roll: deque[np.ndarray] = deque(maxlen=9)
        frames: list[np.ndarray] = []
        heard_speech = False
        speech_started_at: float | None = None
        last_voice_at: float | None = None
        started_at = time.monotonic()
        noise_floor = min(55.0, self._energy_threshold * 0.3)

        if self._event_bus is not None:
            self._event_bus.emit(EventType.VOICE_STATE, "stt", {"state": "listening"})

        try:
            with sd.InputStream(
                samplerate=self._sample_rate,
                channels=1,
                dtype="int16",
                blocksize=block_size,
            ) as stream:
                while True:
                    if stop_flag is not None and stop_flag():
                        break
                    chunk, _overflowed = stream.read(block_size)
                    pcm = chunk.reshape(-1)
                    rms = float(np.sqrt(np.mean(pcm.astype(np.float32) ** 2))) if pcm.size else 0.0
                    self._emit_level(min(1.0, rms / 1800.0), on_level)

                    dynamic_threshold = max(70.0, min(self._energy_threshold * 1.4, noise_floor * 2.15))
                    now = time.monotonic()

                    if rms >= dynamic_threshold:
                        if not heard_speech:
                            heard_speech = True
                            speech_started_at = now
                            frames.extend(pre_roll)
                        last_voice_at = now
                        frames.append(pcm.copy())
                    elif heard_speech:
                        frames.append(pcm.copy())
                        if last_voice_at is not None and (now - last_voice_at) >= silence_duration:
                            break
                        if speech_started_at is not None and (now - speech_started_at) >= phrase_time_limit:
                            break
                    else:
                        pre_roll.append(pcm.copy())
                        noise_floor = 0.85 * noise_floor + 0.15 * rms
                        if (now - started_at) >= listen_timeout:
                            break
        except Exception as exc:
            _log.warning("Microphone capture error: %s", exc)
            return ListenResult(text=None, heard_speech=False, error=f"Microphone unavailable: {exc}")
        finally:
            self._emit_level(0.0, on_level)
            if self._event_bus is not None:
                self._event_bus.emit(EventType.VOICE_STATE, "stt", {"state": "idle"})

        if not heard_speech or not frames:
            return ListenResult(text=None, heard_speech=False, error=None)

        return self._transcribe_frames(frames)

    def listen_stream_continuous(
        self,
        stop_event: threading.Event,
        is_paused: Callable[[], bool],
        on_phrase: Callable[[ListenResult], None],
        on_level: Callable[[float], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        is_low_power: Callable[[], bool] | None = None,
    ) -> None:
        """Keep a single microphone stream open continuously with low-power scaling during sleep."""
        block_duration = 0.05
        block_size = int(self._sample_rate * block_duration)
        pre_roll: deque[np.ndarray] = deque(maxlen=9)
        frames: list[np.ndarray] = []
        heard_speech = False
        speech_started_at: float | None = None
        last_voice_at: float | None = None
        noise_floor = min(55.0, self._energy_threshold * 0.3)
        idle_batch: list[np.ndarray] = []
        phrase_queue: queue.Queue[list[np.ndarray] | None] = queue.Queue(maxsize=4)

        def _worker() -> None:
            while True:
                buf = phrase_queue.get()
                try:
                    if buf is None:
                        return
                    if not stop_event.is_set() and not is_paused():
                        result = self._transcribe_frames(buf)
                        on_phrase(result)
                except Exception as exc:
                    _log.warning("STT dispatch worker error: %s", exc)
                finally:
                    phrase_queue.task_done()

        worker_thread = threading.Thread(target=_worker, daemon=True, name="ultron-stt-worker")
        worker_thread.start()

        try:
            with sd.InputStream(
                samplerate=self._sample_rate,
                channels=1,
                dtype="int16",
                blocksize=block_size,
            ) as stream:
                while not stop_event.is_set():
                    chunk, _overflowed = stream.read(block_size)
                    if is_paused():
                        idle_batch.clear()
                        pre_roll.clear()
                        frames.clear()
                        heard_speech = False
                        speech_started_at = None
                        last_voice_at = None
                        self._emit_level(0.0, on_level)
                        continue

                    low_power = bool(is_low_power is not None and is_low_power())
                    pcm = chunk.reshape(-1)
                    if low_power and not heard_speech:
                        idle_batch.append(pcm.copy())
                        if len(idle_batch) < 3:
                            continue
                        eval_pcm = np.concatenate(idle_batch)
                        idle_batch.clear()
                    else:
                        eval_pcm = pcm

                    rms = float(np.sqrt(np.mean(eval_pcm.astype(np.float32) ** 2))) if eval_pcm.size else 0.0
                    if heard_speech and not low_power:
                        self._emit_level(min(1.0, rms / 1800.0), on_level)

                    dynamic_threshold = max(70.0, min(self._energy_threshold * 1.4, noise_floor * 2.15))
                    if low_power and not heard_speech:
                        dynamic_threshold = max(85.0, dynamic_threshold * 1.25)
                    now = time.monotonic()

                    if rms >= dynamic_threshold:
                        if not heard_speech:
                            heard_speech = True
                            speech_started_at = now
                            frames.extend(pre_roll)
                        last_voice_at = now
                        frames.append(eval_pcm.copy() if eval_pcm is pcm else eval_pcm)
                    elif heard_speech:
                        frames.append(pcm.copy())
                        phrase_done = (
                            (last_voice_at is not None and (now - last_voice_at) >= 0.85)
                            or (speech_started_at is not None and (now - speech_started_at) >= 10.0)
                        )
                        if phrase_done:
                            captured = list(frames)
                            frames.clear()
                            pre_roll.clear()
                            heard_speech = False
                            speech_started_at = None
                            last_voice_at = None
                            self._emit_level(0.0, on_level)

                            try:
                                phrase_queue.put_nowait(captured)
                            except queue.Full:
                                try:
                                    phrase_queue.get_nowait()
                                    phrase_queue.task_done()
                                except queue.Empty:
                                    pass
                                phrase_queue.put_nowait(captured)
                    else:
                        if eval_pcm is pcm:
                            pre_roll.append(pcm.copy())
                        else:
                            pre_roll.append(eval_pcm)
                        noise_floor = 0.85 * noise_floor + 0.15 * rms
        except Exception as exc:
            _log.warning("Continuous microphone stream error: %s", exc)
            if on_error is not None:
                on_error(str(exc))
        finally:
            try:
                phrase_queue.put_nowait(None)
            except queue.Full:
                pass
            self._emit_level(0.0, on_level)
