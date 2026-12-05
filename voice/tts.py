"""Text-to-speech engine for ULTRON with pre-synthesis sync and native Windows playback."""

import asyncio
from collections.abc import Callable
import ctypes
import logging
import os
from pathlib import Path
import re
import subprocess
import threading
import uuid

import edge_tts

from core.events import EventBus, EventType

_log = logging.getLogger("ultron.voice.tts")

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")


def clean_text_for_speech(text: str) -> str:
    """Strip markdown syntax so ULTRON speaks naturally."""
    cleaned = _CODE_BLOCK_RE.sub("Code block omitted.", text)
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)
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
        pitch: str = "-6Hz",
        enabled: bool = True,
        event_bus: EventBus | None = None,
    ) -> None:
        self._cache_dir = cache_dir / "tts_cache"
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._voice = voice
        self._rate = rate
        self._pitch = pitch
        self.enabled = enabled
        self._event_bus = event_bus

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._active_alias: str | None = None
        self._worker: threading.Thread | None = None
        self._is_speaking = False
        self._phrase_cache: dict[str, Path] = {}
        self._last_spoken_text: str = ""
        self._interrupted_text: str = ""

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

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
        if os.name != "nt":
            return
        env = dict(os.environ)
        env["ULTRON_SAY_TEXT"] = text[:1500]
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = -1; "
            "$s.Speak($env:ULTRON_SAY_TEXT)"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
            env=env,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def stop(self) -> None:
        """Stop any currently playing speech immediately and bookmark interrupted speech."""
        if self._is_speaking and self._last_spoken_text:
            self._interrupted_text = self._last_spoken_text
        self._stop_event.set()
        with self._lock:
            alias = self._active_alias
        if alias:
            _mci_send(f"stop {alias}")
            _mci_send(f"close {alias}")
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

    def speak_prepared_async(
        self,
        mp3_path: Path | None,
        text: str,
        on_playback_start: Callable[[], None] | None = None,
        on_finish: Callable[[], None] | None = None,
    ) -> None:
        """Play pre-synthesized audio in a worker thread, firing on_playback_start right as audio begins."""
        if not self.enabled or not text:
            if on_playback_start is not None:
                on_playback_start()
            if on_finish is not None:
                on_finish()
            return

        self.stop()
        self._last_spoken_text = text
        self._interrupted_text = ""

        def _runner() -> None:
            self._stop_event.clear()
            self._is_speaking = True
            self._emit_state("speaking")
            try:
                if mp3_path is not None and mp3_path.exists() and not self._stop_event.is_set():
                    self._play_mp3_blocking(mp3_path, on_playback_start=on_playback_start)
                elif not self._stop_event.is_set():
                    self._speak_sapi_fallback(text, on_playback_start=on_playback_start)
                elif on_playback_start is not None:
                    on_playback_start()
            finally:
                self._is_speaking = False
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

        self._stop_event.clear()
        self._is_speaking = True
        self._emit_state("speaking")
        try:
            if mp3_path is not None and mp3_path.exists():
                self._play_mp3_blocking(mp3_path)
            elif not self._stop_event.is_set():
                self._speak_sapi_fallback(spoken)
        finally:
            self._is_speaking = False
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
        self.stop()
        self._last_spoken_text = text
        self._interrupted_text = ""

        def _runner() -> None:
            if on_start is not None:
                on_start()
            try:
                self.speak_blocking(text)
            finally:
                if on_finish is not None:
                    on_finish()

        self._worker = threading.Thread(target=_runner, daemon=True, name="ultron-tts")
        self._worker.start()
