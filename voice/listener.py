"""Background wake-word listener with phonetic/fuzzy matching and continuous mic stream."""

from collections.abc import Callable
from difflib import SequenceMatcher
import logging
import re
import threading
import time

from voice.stt import ListenResult, SpeechRecognizer

_log = logging.getLogger("ultron.voice.listener")

_PHONETIC_WAKE_VARIANTS = (
    "hey ultron",
    "hey altron",
    "hey ultra",
    "hey electron",
    "hey eltron",
    "hey old tron",
    "hey all tron",
    "hey ultran",
    "hey alter on",
    "hey al tron",
    "a ultron",
    "ultron",
    "altron",
)

_GREETING_PREFIXES = {"hey", "hay", "hi", "ok", "okay", "a"}


def extract_wake_command(transcript: str, wake_word: str = "hey ultron") -> tuple[bool, str]:
    """Check if transcript contains the wake phrase (or phonetic/fuzzy match) and return (triggered, command)."""
    text = transcript.strip()
    if not text:
        return False, ""

    candidates: list[str] = []
    if wake_word.strip():
        candidates.append(wake_word.strip().lower())
    for variant in _PHONETIC_WAKE_VARIANTS:
        if variant not in candidates:
            candidates.append(variant)

    for phrase in candidates:
        pattern = re.compile(rf"\b{re.escape(phrase)}\b[,:\s]*", re.IGNORECASE)
        match = pattern.search(text)
        if match:
            remainder = text[match.end():].strip()
            return True, remainder

    # Word-level fuzzy match against "ultron" for slight accent/STT drift
    tokens = list(re.finditer(r"[A-Za-z]+", text))
    for idx, tok in enumerate(tokens):
        word = tok.group(0).lower()
        if len(word) < 4:
            continue
        ratio = SequenceMatcher(None, word, "ultron").ratio()
        if ratio >= 0.74:
            remainder = text[tok.end():].lstrip(" ,:;.!?")
            return True, remainder
        if idx > 0 and tokens[idx - 1].group(0).lower() in _GREETING_PREFIXES and ratio >= 0.66:
            remainder = text[tok.end():].lstrip(" ,:;.!?")
            return True, remainder

    return False, ""


class WakeWordListener:
    """Continuously listens in a background thread for the configured wake phrase."""

    def __init__(
        self,
        recognizer: SpeechRecognizer,
        wake_word: str = "hey ultron",
        on_wake: Callable[[], None] | None = None,
        on_command: Callable[[str], None] | None = None,
        on_level: Callable[[float], None] | None = None,
        is_paused: Callable[[], bool] | None = None,
    ) -> None:
        self._recognizer = recognizer
        self._wake_word = wake_word
        self._on_wake = on_wake
        self._on_command = on_command
        self._on_level = on_level
        self._is_paused = is_paused

        self._stop_event = threading.Event()
        self._follow_up_active = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def set_wake_word(self, wake_word: str) -> None:
        if wake_word.strip():
            self._wake_word = wake_word.strip()
            if hasattr(self._recognizer, "set_wake_word"):
                self._recognizer.set_wake_word(self._wake_word)

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ultron-wake-listener")
        self._thread.start()
        _log.info("WakeWordListener started (wake_word='%s')", self._wake_word)

    def stop(self) -> None:
        self._stop_event.set()
        _log.info("WakeWordListener stop requested")

    def _handle_result(self, result: ListenResult) -> None:
        if self._stop_event.is_set() or not result.text:
            return

        triggered, remainder = extract_wake_command(result.text, self._wake_word)
        if not triggered:
            return

        if remainder:
            if self._on_command is not None:
                self._on_command(remainder)
            return

        if self._follow_up_active.is_set():
            return

        self._follow_up_active.set()
        try:
            if self._on_wake is not None:
                self._on_wake()
            # Brief pause so TTS greeting finishes before follow-up mic capture
            deadline = time.monotonic() + 2.5
            while not self._stop_event.is_set() and time.monotonic() < deadline:
                if self._is_paused is None or not self._is_paused():
                    break
                time.sleep(0.05)

            follow_up = self._recognizer.listen_once(
                listen_timeout=6.0,
                phrase_time_limit=12.0,
                silence_duration=1.0,
                on_level=self._on_level,
                stop_flag=self._stop_event.is_set,
            )
            if follow_up.text and self._on_command is not None:
                self._on_command(follow_up.text)
        finally:
            self._follow_up_active.clear()

    def _loop(self) -> None:
        def _paused() -> bool:
            if self._follow_up_active.is_set():
                return True
            if self._is_paused is not None and self._is_paused():
                return True
            return False

        if hasattr(self._recognizer, "listen_stream_continuous"):
            self._recognizer.listen_stream_continuous(
                stop_event=self._stop_event,
                is_paused=_paused,
                on_phrase=self._handle_result,
                on_level=self._on_level,
                on_error=lambda err: (
                    _log.warning("Stopping wake listener due to stream error: %s", err),
                    self._stop_event.set(),
                ),
            )
            return

        while not self._stop_event.is_set():
            if _paused():
                time.sleep(0.2)
                continue

            result = self._recognizer.listen_once(
                listen_timeout=3.5,
                phrase_time_limit=6.0,
                silence_duration=0.8,
                on_level=self._on_level,
                stop_flag=self._stop_event.is_set,
            )
            if self._stop_event.is_set():
                break
            if result.error and "unavailable" in result.error.lower():
                _log.warning("Stopping wake listener due to microphone unavailability: %s", result.error)
                self._stop_event.set()
                break
            self._handle_result(result)
