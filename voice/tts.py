"""Text-to-speech engine for ULTRON with pre-synthesis sync and native Windows playback."""

import asyncio
from collections.abc import Callable
import ctypes
from difflib import SequenceMatcher
import logging
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Any
import uuid

import edge_tts

from core.events import EventBus, EventType

_log = logging.getLogger("ultron.voice.tts")

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_TTS_ACTION_TAG_RE = re.compile(
    r"[\[【]\s*ULTRON_ACTION\s*[\]】][\s\S]*?(?:[\[【]\s*/\s*ULTRON_ACTION\s*[\]】]|$)",
    re.IGNORECASE,
)
_TTS_STRAY_TAG_RE = re.compile(r"[\[【]\s*/?\s*ULTRON_ACTION\s*[\]】]", re.IGNORECASE)


def clean_text_for_speech(text: str) -> str:
    """Strip internal action markup and markdown syntax so ULTRON speaks naturally."""
    from core.humanizer import humanize_for_speech

    cleaned = _TTS_ACTION_TAG_RE.sub(" ", text or "")
    cleaned = _TTS_STRAY_TAG_RE.sub(" ", cleaned)
    cleaned = _CODE_BLOCK_RE.sub("Code block omitted.", cleaned)
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)
    cleaned = humanize_for_speech(cleaned)
    cleaned = re.sub(r"[*_~#>|]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _mci_send(command: str) -> int:
    if os.name != "nt":
        return 0
    buf = ctypes.create_unicode_buffer(256)
    return int(ctypes.windll.winmm.mciSendStringW(command, buf, 255, 0))


_LANGUAGE_VOICES: dict[str, str] = {
    "en-in": "en-IN-PrabhatNeural",
    "en-us": "en-US-ChristopherNeural",
    "en-gb": "en-GB-RyanNeural",
    "hi-in": "hi-IN-MadhurNeural",
    "te-in": "te-IN-MohanNeural",
    "es-es": "es-ES-AlvaroNeural",
    "fr-fr": "fr-FR-HenriNeural",
    "de-de": "de-DE-ConradNeural",
    "ja-jp": "ja-JP-KeitaNeural",
}


class VoiceSynthesizer:
    """Synthesizes deep calm male speech via Edge TTS with synchronized text+audio playback."""

    def __init__(
        self,
        cache_dir: Path,
        voice: str = "en-US-ChristopherNeural",
        rate: str = "-4%",
        pitch: str = "-7Hz",
        volume: str = "+10%",
        enabled: bool = True,
        event_bus: EventBus | None = None,
    ) -> None:
        self._cache_dir = cache_dir / "tts_cache"
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._voice = voice
        self._rate = rate
        self._pitch = pitch
        self._volume = volume
        self.enabled = enabled
        self._event_bus = event_bus

        self._lock = threading.Lock()
        self._play_lock = threading.RLock()
        self._stop_event = threading.Event()
        self._active_alias: str | None = None
        self._sapi_proc: subprocess.Popen[Any] | None = None
        self._worker: threading.Thread | None = None
        self._playback_seq = 0
        self._is_speaking = False
        self._phrase_cache: dict[str, Path] = {}
        self._last_spoken_text: str = ""
        self._last_spoken_at: float = 0.0
        self._last_finished_at: float = 0.0
        self._interrupted_text: str = ""

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def in_echo_cooldown(self, cooldown_seconds: float = 0.9) -> bool:
        """True while speaking or within speaker-bleed cooldown immediately after speech."""
        if self._is_speaking:
            return True
        if self._last_finished_at <= 0.0:
            return False
        return (time.monotonic() - self._last_finished_at) < max(0.0, float(cooldown_seconds))

    def is_echo_of_tts(self, transcript: str, window_seconds: float = 6.0) -> bool:
        """Detect whether STT accidentally transcribed ULTRON's own recent TTS output."""
        if not self._last_spoken_text or self._last_spoken_at <= 0.0:
            return False
        if not self._is_speaking and (time.monotonic() - self._last_finished_at) > window_seconds:
            return False
        heard = re.sub(r"[^\w\s]", "", transcript.lower()).strip()
        spoken = re.sub(r"[^\w\s]", "", self._last_spoken_text.lower()).strip()
        if len(heard) < 6 or not spoken:
            return False
        if heard in spoken:
            return True
        heard_words = set(heard.split())
        spoken_words = set(spoken.split())
        if len(heard_words) >= 3:
            overlap = len(heard_words & spoken_words) / len(heard_words)
            if overlap >= 0.85:
                return True
        return SequenceMatcher(None, heard, spoken).ratio() >= 0.78

    @property
    def voice_name(self) -> str:
        return self._voice

    def set_voice(self, voice: str) -> None:
        cleaned = voice.strip()
        if cleaned and cleaned != self._voice:
            self._voice = cleaned
            self._phrase_cache.clear()

    def set_style(self, rate: str, pitch: str) -> None:
        if rate.strip():
            self._rate = rate.strip()
        if pitch.strip():
            self._pitch = pitch.strip()
        self._phrase_cache.clear()

    def set_language_voice(self, language_code: str) -> str:
        """Select the matching neural TTS voice for a given BCP-47 language tag."""
        mapped = _LANGUAGE_VOICES.get(language_code.strip().lower())
        if mapped:
            self.set_voice(mapped)
        return self._voice

    def has_interrupted_speech(self) -> bool:
        return bool(self._interrupted_text.strip())

    def pop_resumable_speech(self) -> str:
        text = self._interrupted_text.strip()
        self._interrupted_text = ""
        return text

    def _emit_state(self, state: str) -> None:
        if self._event_bus is not None:
            self._event_bus.emit(EventType.VOICE_STATE, "tts", {"state": state})

    def _cleanup_old_cache(self, keep: int = 12) -> None:
        try:
            protected = set(self._phrase_cache.values())
            files = sorted(self._cache_dir.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old_file in files[keep:]:
                if old_file not in protected:
                    old_file.unlink(missing_ok=True)
        except OSError:
            pass

    async def _synthesize_edge_tts(self, text: str, out_path: Path) -> None:
        communicate = edge_tts.Communicate(
            text=text,
            voice=self._voice,
            rate=self._rate,
            pitch=self._pitch,
            volume=self._volume,
        )
        await communicate.save(str(out_path))

    def _play_mp3_blocking(self, mp3_path: Path, on_playback_start: Callable[[], None] | None = None) -> None:
        if os.name != "nt":
            if on_playback_start is not None:
                on_playback_start()
            return
        alias = f"ultron_{uuid.uuid4().hex[:8]}"
        with self._lock:
            self._active_alias = alias
        try:
            _mci_send(f'open "{mp3_path}" type mpegvideo alias {alias}')
            _mci_send(f"setaudio {alias} volume to 1000")
            if on_playback_start is not None:
                on_playback_start()
            _mci_send(f"play {alias} wait")
        finally:
            _mci_send(f"close {alias}")
            with self._lock:
                if self._active_alias == alias:
                    self._active_alias = None

    def _speak_sapi_fallback(self, text: str, on_playback_start: Callable[[], None] | None = None) -> None:
        if on_playback_start is not None:
            on_playback_start()
        if os.name != "nt" or self._stop_event.is_set():
            return
        env = dict(os.environ)
        env["ULTRON_SAY_TEXT"] = text[:1500]
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = -1; "
            "$s.Volume = 100; "
            "$esc = [System.Security.SecurityElement]::Escape($env:ULTRON_SAY_TEXT); "
            "$ssml = \"<speak version='1.0' xml:lang='en-US'><prosody pitch='-25%' rate='-6%' volume='100'>$esc</prosody></speak>\"; "
            "try { $s.SpeakSsml($ssml) } catch { $s.Speak($env:ULTRON_SAY_TEXT) }"
        )
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        with self._lock:
            self._sapi_proc = proc
        try:
            while proc.poll() is None:
                if self._stop_event.is_set():
                    try:
                        proc.terminate()
                        proc.wait(timeout=0.5)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                    break
                time.sleep(0.05)
        finally:
            with self._lock:
                if self._sapi_proc is proc:
                    self._sapi_proc = None

    def stop(self) -> None:
        """Stop any currently playing speech immediately and wait cleanly so voices never overlap."""
        with self._play_lock:
            self._playback_seq += 1
            if self._is_speaking and self._last_spoken_text:
                self._interrupted_text = self._last_spoken_text
            self._stop_event.set()
            with self._lock:
                alias = self._active_alias
                sapi_proc = self._sapi_proc
            if alias:
                _mci_send(f"stop {alias}")
                _mci_send(f"close {alias}")
            if sapi_proc is not None and sapi_proc.poll() is None:
                try:
                    sapi_proc.terminate()
                except Exception:
                    pass
            worker = self._worker
            if worker is not None and worker.is_alive() and worker is not threading.current_thread():
                worker.join(timeout=1.5)
            if self._is_speaking:
                self._last_finished_at = time.monotonic()
            self._is_speaking = False

    def prepare_audio(self, text: str, cache_only: bool = False) -> tuple[Path | None, str]:
        """Pre-synthesize speech MP3 before displaying text so UI text and voice stay synced."""
        spoken = clean_text_for_speech(text)
        if not spoken or not self.enabled:
            return None, spoken
        if len(spoken) > 900:
            spoken = spoken[:900].rsplit(" ", 1)[0] + "."

        cache_key = f"{self._voice}|{self._rate}|{self._pitch}|{spoken}"
        cached = self._phrase_cache.get(cache_key)
        if cached is not None and cached.exists():
            return cached, spoken
        if cache_only:
            return None, spoken

        mp3_path = self._cache_dir / f"{uuid.uuid4().hex}.mp3"
        try:
            asyncio.run(self._synthesize_edge_tts(spoken, mp3_path))
            if mp3_path.exists():
                if len(spoken) <= 120:
                    if len(self._phrase_cache) >= 24:
                        self._phrase_cache.pop(next(iter(self._phrase_cache)))
                    self._phrase_cache[cache_key] = mp3_path
                return mp3_path, spoken
        except Exception as exc:
            _log.warning("Edge TTS pre-synthesis failed (%s); will use SAPI fallback", exc)
        return None, spoken

    def synthesize_mp3_bytes(self, text: str) -> bytes | None:
        """Synthesize raw Edge TTS MP3 bytes (ignoring laptop mute state) for remote iPhone playback."""
        spoken = clean_text_for_speech(text)
        if not spoken:
            return None
        if len(spoken) > 900:
            spoken = spoken[:900].rsplit(" ", 1)[0] + "."

        cache_key = f"{self._voice}|{self._rate}|{self._pitch}|{spoken}"
        cached = self._phrase_cache.get(cache_key)
        if cached is not None and cached.exists():
            try:
                return cached.read_bytes()
            except OSError:
                pass

        mp3_path = self._cache_dir / f"{uuid.uuid4().hex}.mp3"
        try:
            asyncio.run(self._synthesize_edge_tts(spoken, mp3_path))
            if mp3_path.exists():
                data = mp3_path.read_bytes()
                if len(spoken) <= 120:
                    if len(self._phrase_cache) >= 24:
                        self._phrase_cache.pop(next(iter(self._phrase_cache)))
                    self._phrase_cache[cache_key] = mp3_path
                else:
                    mp3_path.unlink(missing_ok=True)
                return data
        except Exception as exc:
            _log.warning("Remote Edge TTS synthesis failed (%s)", exc)
        return None

    def speak_prepared_async(
        self,
        mp3_path: Path | None,
        text: str,
        on_playback_start: Callable[[], None] | None = None,
        on_finish: Callable[[], None] | None = None,
    ) -> None:
        """Play pre-synthesized audio serially, interrupting any prior voice so audio never overlaps."""
        if not self.enabled or not text:
            if on_playback_start is not None:
                on_playback_start()
            if on_finish is not None:
                on_finish()
            return

        with self._play_lock:
            self.stop()
            self._playback_seq += 1
            seq = self._playback_seq
            self._last_spoken_text = text
            self._last_spoken_at = time.monotonic()
            self._interrupted_text = ""
            self._stop_event.clear()
            self._is_speaking = True

            def _runner() -> None:
                started_notified = False

                def _notify_start() -> None:
                    nonlocal started_notified
                    if started_notified:
                        return
                    started_notified = True
                    if on_playback_start is not None:
                        on_playback_start()

                self._emit_state("speaking")
                try:
                    if seq == self._playback_seq and mp3_path is not None and mp3_path.exists() and not self._stop_event.is_set():
                        self._play_mp3_blocking(mp3_path, on_playback_start=_notify_start)
                    elif seq == self._playback_seq and not self._stop_event.is_set():
                        self._speak_sapi_fallback(text, on_playback_start=_notify_start)
                    else:
                        _notify_start()
                finally:
                    _notify_start()
                    if seq == self._playback_seq:
                        self._is_speaking = False
                        self._last_finished_at = time.monotonic()
                        self._emit_state("idle")
                        self._cleanup_old_cache()
                        if on_finish is not None:
                            on_finish()

            self._worker = threading.Thread(target=_runner, daemon=True, name="ultron-tts")
            self._worker.start()

    def speak_blocking(self, text: str) -> None:
        if not self.enabled:
            return
        mp3_path, spoken = self.prepare_audio(text)
        if not spoken:
            return

        with self._play_lock:
            self.stop()
            self._playback_seq += 1
            seq = self._playback_seq
            self._stop_event.clear()
            self._last_spoken_text = spoken
            self._last_spoken_at = time.monotonic()
            self._is_speaking = True
            self._emit_state("speaking")
            try:
                if mp3_path is not None and mp3_path.exists():
                    self._play_mp3_blocking(mp3_path)
                elif not self._stop_event.is_set():
                    self._speak_sapi_fallback(spoken)
            finally:
                if seq == self._playback_seq:
                    self._is_speaking = False
                    self._last_finished_at = time.monotonic()
                    self._emit_state("idle")
                    self._cleanup_old_cache()

    def speak_async(
        self,
        text: str,
        on_start: Callable[[], None] | None = None,
        on_finish: Callable[[], None] | None = None,
    ) -> None:
        if not self.enabled:
            return
        mp3_path, spoken = self.prepare_audio(text)
        if not spoken:
            if on_start is not None:
                on_start()
            if on_finish is not None:
                on_finish()
            return
        self.speak_prepared_async(
            mp3_path,
            spoken,
            on_playback_start=on_start,
            on_finish=on_finish,
        )

    def speak_streaming_async(
        self,
        text: str,
        on_first_sentence_start: Callable[[], None] | None = None,
        on_finish: Callable[[], None] | None = None,
        cache_only: bool = False,
    ) -> None:
        """Speak sentence-by-sentence: synthesize & play sentence 1 immediately while prefetching the rest."""
        from concurrent.futures import ThreadPoolExecutor
        from core.voice_pipeline import split_into_speech_chunks

        cleaned = clean_text_for_speech(text)
        chunks = split_into_speech_chunks(cleaned) if cleaned else []
        if not self.enabled or not chunks:
            if on_first_sentence_start is not None:
                on_first_sentence_start()
            if on_finish is not None:
                on_finish()
            return

        self.stop()
        with self._play_lock:
            self._playback_seq += 1
            seq = self._playback_seq
            self._stop_event.clear()

        def _stream_runner() -> None:
            started_cb_fired = False
            self._last_spoken_text = cleaned
            self._last_spoken_at = time.monotonic()
            self._is_speaking = True
            self._emit_state("speaking")

            def _notify_first() -> None:
                nonlocal started_cb_fired
                if not started_cb_fired:
                    started_cb_fired = True
                    if on_first_sentence_start is not None:
                        try:
                            on_first_sentence_start()
                        except Exception:
                            pass

            try:
                with ThreadPoolExecutor(max_workers=1) as prefetch_pool:
                    next_future = prefetch_pool.submit(self.prepare_audio, chunks[0], cache_only)
                    for idx in range(len(chunks)):
                        if self._stop_event.is_set() or seq != self._playback_seq:
                            break
                        mp3_path, spoken_chunk = next_future.result()
                        if idx + 1 < len(chunks) and not self._stop_event.is_set():
                            next_future = prefetch_pool.submit(self.prepare_audio, chunks[idx + 1], cache_only)
                        if self._stop_event.is_set() or seq != self._playback_seq:
                            break
                        if mp3_path is not None and mp3_path.exists():
                            self._play_mp3_blocking(mp3_path, on_playback_start=_notify_first if idx == 0 else None)
                        else:
                            _notify_first()
                            if not self._stop_event.is_set() and spoken_chunk:
                                self._speak_sapi_fallback(spoken_chunk)
            finally:
                _notify_first()
                if seq == self._playback_seq:
                    self._is_speaking = False
                    self._last_finished_at = time.monotonic()
                    self._emit_state("idle")
                    self._cleanup_old_cache()
                if on_finish is not None:
                    try:
                        on_finish()
                    except Exception:
                        pass

        threading.Thread(target=_stream_runner, daemon=True, name="ultron-tts-stream").start()
