"""Background wake-word listener & hands-free continuous voice conversation manager."""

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
    "hi ultron",
    "ok ultron",
    "okay ultron",
    "hey altron",
    "hi altron",
    "hey ultra",
    "hey electron",
    "hey eltron",
    "hey old tron",
    "hey all tron",
    "hey all turn",
    "hey alton",
    "hey alter",
    "hey proton",
    "hey ultran",
    "hey alter on",
    "hey al tron",
    "a ultron",
    "ultron",
    "altron",
    "eltron",
)

_GREETING_PREFIXES = {"hey", "hay", "hi", "ok", "okay", "a"}
_SLEEP_COMMANDS = {
    "go to sleep",
    "go to sleep ultron",
    "stop listening",
    "sleep ultron",
    "that is all",
    "thats all",
    "bye ultron",
    "goodnight ultron",
    "cancel voice",
}

_DIRECT_WAKEUP_PHRASES = (
    "wake up ultron",
    "ultron wake up",
    "get up ultron",
)

_SLEEP_ONLY_WAKEUP_PHRASES = (
    "wake up",
    "get up",
    "i'm back",
    "im back",
    "i am back",
)


def extract_wake_command(
    transcript: str,
    wake_word: str = "hey ultron",
    allow_bare_wakeup: bool = False,
) -> tuple[bool, str]:
    """Check if transcript contains the wake phrase (or phonetic/fuzzy match) and return (triggered, command)."""
    text = transcript.strip()
    if not text:
        return False, ""

    candidates: list[str] = []
    if wake_word.strip():
        candidates.append(wake_word.strip().lower())
    for phrase in _DIRECT_WAKEUP_PHRASES:
        if phrase not in candidates:
            candidates.append(phrase)
    if allow_bare_wakeup:
        for phrase in _SLEEP_ONLY_WAKEUP_PHRASES:
            if phrase not in candidates:
                candidates.append(phrase)
    for variant in _PHONETIC_WAKE_VARIANTS:
        if variant not in candidates:
            candidates.append(variant)

    for phrase in candidates:
        pattern = re.compile(rf"\b{re.escape(phrase)}\b[,:\s]*", re.IGNORECASE)
        match = pattern.search(text)
        if match:
            remainder = text[match.end():].strip()
            return True, remainder

    tokens = list(re.finditer(r"[A-Za-z]+", text))
    for idx, tok in enumerate(tokens):
        word = tok.group(0).lower()
        if len(word) < 4:
            continue
        ratio = SequenceMatcher(None, word, "ultron").ratio()
        if ratio >= 0.72:
            remainder = text[tok.end():].lstrip(" ,:;.!?")
            return True, remainder
        if idx > 0 and tokens[idx - 1].group(0).lower() in _GREETING_PREFIXES and ratio >= 0.62:
            remainder = text[tok.end():].lstrip(" ,:;.!?")
            return True, remainder

    return False, ""


class WakeWordListener:
    """Continuously listens for wake phrase AND sustains active hands-free voice conversations."""

    def __init__(
        self,
        recognizer: SpeechRecognizer,
        wake_word: str = "hey ultron",
        on_wake: Callable[[], None] | None = None,
        on_command: Callable[[str], None] | None = None,
        on_sleep: Callable[[], None] | None = None,
        on_level: Callable[[float], None] | None = None,
        is_paused: Callable[[], bool] | None = None,
        is_echo: Callable[[str], bool] | None = None,
        is_sleeping: Callable[[], bool] | None = None,
    ) -> None:
        self._recognizer = recognizer
        self._wake_word = wake_word
        self._on_wake = on_wake
        self._on_command = on_command
        self._on_sleep = on_sleep
        self._on_level = on_level
        self._is_paused = is_paused
        self._is_echo = is_echo
        self._is_sleeping = is_sleeping

        self._stop_event = threading.Event()
        self._follow_up_active = threading.Event()
        self._conversation_until: float = 0.0
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    @property
    def in_conversation(self) -> bool:
        return time.monotonic() < self._conversation_until

    def extend_conversation(self, seconds: float = 18.0) -> None:
        """Keep hands-free follow-up conversation open so user doesn't need to repeat wake word."""
        self._conversation_until = max(self._conversation_until, time.monotonic() + max(1.0, float(seconds)))

    def exit_conversation(self) -> None:
        self._conversation_until = 0.0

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
        self._conversation_until = 0.0
        _log.info("WakeWordListener stop requested")

    def _handle_result(self, result: ListenResult) -> None:
        if self._stop_event.is_set() or not result.text:
            return
        if self._is_paused is not None and self._is_paused():
            return

        cleaned = result.text.strip()
        if self._is_echo is not None and self._is_echo(cleaned):
            _log.debug("Ignoring self-echo STT transcript: %r", cleaned)
            return
        lower = re.sub(r"[^\w\s']", "", cleaned.lower()).strip()

        if self.in_conversation and lower in _SLEEP_COMMANDS:
            self.exit_conversation()
            if self._on_sleep is not None:
                self._on_sleep()
            return

        sleeping_now = bool(self._is_sleeping is not None and self._is_sleeping())
        triggered, remainder = extract_wake_command(
            cleaned,
            self._wake_word,
            allow_bare_wakeup=sleeping_now,
        )
        if triggered:
            self.extend_conversation(18.0)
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
                deadline = time.monotonic() + 2.5
                while not self._stop_event.is_set() and time.monotonic() < deadline:
                    if self._is_paused is None or not self._is_paused():
                        break
                    time.sleep(0.05)

                follow_up = self._recognizer.listen_once(
                    listen_timeout=7.5,
                    phrase_time_limit=14.0,
                    silence_duration=1.0,
                    on_level=self._on_level,
                    stop_flag=self._stop_event.is_set,
                )
                if follow_up.text:
                    self.extend_conversation(18.0)
                    if self._on_command is not None:
                        self._on_command(follow_up.text)
            finally:
                self._follow_up_active.clear()
            return

        if sleeping_now:
            # Ignore unrelated ambient room chatter until Shannu says "wake up" or "hey ultron"
            return

        # Active JARVIS hands-free conversation window: treat follow-up speech directly as a command
        if self.in_conversation and len(cleaned) >= 2:
            self.extend_conversation(18.0)
            if self._on_command is not None:
                self._on_command(cleaned)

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
                is_low_power=self._is_sleeping,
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
