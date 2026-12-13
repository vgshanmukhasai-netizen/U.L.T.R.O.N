"""Intent router mapping natural voice/text commands to WindowsController and MemoryManager."""

import re
from typing import TYPE_CHECKING

from automation.windows_control import ActionResult, WindowsController
from config.persona import match_personality_switch_command
from core.autonomous_tasks import parse_alarm_or_reminder_time
from core.security import RiskLevel

if TYPE_CHECKING:
    from core.autonomous_tasks import AutonomousManager
    from memory.manager import MemoryManager

_WAKE_PREFIX_RE = re.compile(r"^\s*(?:hey\s+ultron|ultron)[,:\s]+", re.IGNORECASE)

_COMPOUND_OR_GOAL_RE = re.compile(
    r"(?:"
    r"\b(?:and|then|after\s+that|also|while|before|so\s+that|because|in\s+order\s+to)\b"
    r"|;"
    r"|,\s*(?:then|and|open|close|start|run|play|type|search|write|explain|help|check|go)\b"
    r"|\b(?:start\s+doing|work\s+on|help\s+me|can\s+you|how\s+to|how\s+do\s+i|why\s+is|what\s+is|tell\s+me|explain|summarize|write\s+me|guide\s+me|solve|prepare|practice|study|debug|fix|code\s+tantra|codetantra)\b"
    r")",
    re.IGNORECASE,
)

_NON_APP_OPEN_PREFIX_RE = re.compile(
    r"^(?:doing|working|making|writing|learning|practicing|solving|studying|building|creating|fixing|checking|debugging|talking|chatting)\s+",
    re.IGNORECASE,
)

_SCREENSHOT_CMD_RE = re.compile(
    r"^(?:please\s+)?(?:take\s+(?:a\s+)?screenshot|capture\s+(?:the\s+)?screen|screenshot)(?:\s+now)?$",
    re.IGNORECASE,
)

_SITE_URLS = {
    "youtube": "https://www.youtube.com",
    "youtube music": "https://music.youtube.com/",
    "yt music": "https://music.youtube.com/",
    "my yt music": "https://music.youtube.com/",
    "my youtube music": "https://music.youtube.com/",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
}

_OPEN_PLAY_YTM_RE = re.compile(
    r"^(?:open|launch)\s+(?:my\s+)?(?:youtube|yt)\s+music\s+(?:and\s+)?play\s+(.+)$",
    re.IGNORECASE,
)
_PLAY_SONG_RE = re.compile(
    r"^(?:play|put\s+on|stream)\s+(?:the\s+)?(?:song\s+|track\s+|music\s+)?(.+)$",
    re.IGNORECASE,
)
_YTM_SUFFIX_RE = re.compile(
    r"\s+(?:on|in|from|via)\s+(?:my\s+)?(?:youtube\s+music|yt\s+music|music\.youtube\.com|my\s+account)\s*$",
    re.IGNORECASE,
)

_FOLDER_KEYS = {"downloads", "desktop", "documents", "pictures", "music", "videos", "home", "ultron"}

_OPEN_RE = re.compile(r"^(?:open|launch|start|run)\s+(.+)$", re.IGNORECASE)
_OPEN_SETTINGS_RE = re.compile(
    r"^(?:open|show|go\s+to)\s+(?:the\s+)?(.+?)\s+settings?$",
    re.IGNORECASE,
)
_SEARCH_RE = re.compile(r"^(?:search(?:\s+google)?\s+for|google)\s+(.+)$", re.IGNORECASE)
_CREATE_DIR_RE = re.compile(r"^(?:create|make)\s+(?:a\s+)?(?:folder|directory)\s+(?:at\s+)?(.+)$", re.IGNORECASE)
_DELETE_RE = re.compile(r"^(?:delete|remove)\s+(?:the\s+)?(?:file|folder|directory)?\s*(.+)$", re.IGNORECASE)
_CLOSE_RE = re.compile(r"^(?:close|kill|quit|exit|terminate)\s+(?:the\s+)?(?:app\s+)?(.+)$", re.IGNORECASE)
_FOCUS_RE = re.compile(r"^(?:switch\s+to|focus(?:\s+on)?|bring\s+up)\s+(?:the\s+)?(.+)$", re.IGNORECASE)
_MINIMIZE_WIN_RE = re.compile(r"^minimize\s+(?:the\s+)?(.+)$", re.IGNORECASE)
_MAXIMIZE_WIN_RE = re.compile(r"^maximize\s+(?:the\s+)?(.+)$", re.IGNORECASE)
_BRIGHTNESS_RE = re.compile(
    r"^(?:(?:set|change|adjust)\s+(?:screen\s+|display\s+)?)?brightness(?:\s+to)?\s+(\d{1,3})\s*%?$",
    re.IGNORECASE,
)
_COPY_CLIP_RE = re.compile(r"^copy\s+(.+?)\s+to\s+clipboard$", re.IGNORECASE)
_TYPE_RE = re.compile(r"^type\s+(.+)$", re.IGNORECASE)
_HOTKEY_RE = re.compile(r"^(?:press|hotkey|shortcut)\s+(.+)$", re.IGNORECASE)
_FIND_FILE_RE = re.compile(r"^(?:find|search\s+for|locate)\s+files?\s+(?:named\s+)?(.+)$", re.IGNORECASE)
_SEARCH_PC_RE = re.compile(
    r"^(?:search\s+(?:the\s+)?(?:entire\s+)?(?:pc|computer|system|drives?)\s+for|find\s+anywhere)\s+(.+)$",
    re.IGNORECASE,
)
_READ_DOC_RE = re.compile(r"^(?:read|open|extract)\s+(?:the\s+)?(?:pdf|document|doc|pptx|slides)\s+(.+)$", re.IGNORECASE)
_DOWNLOAD_RE = re.compile(r"^download\s+(https?://\S+)(?:\s+to\s+(.+))?$", re.IGNORECASE)
_LIST_FILES_RE = re.compile(r"^(?:list|show)\s+files\s+(?:in|under|at)\s+(.+)$", re.IGNORECASE)
_POWERSHELL_RE = re.compile(r"^(?:run\s+powershell|powershell|run\s+command)\s+(.+)$", re.IGNORECASE)

_MEMORY_QUERY_RE = re.compile(
    r"^(?:what do you remember(?: about me)?|who am i|show(?: my)? memor(?:y|ies)|what is my name)\??$",
    re.IGNORECASE,
)
_ALARM_SET_RE = re.compile(
    r"^(?:set\s+(?:an?\s+)?alarm|wake\s+me\s+up|alarm)\b(.*)$",
    re.IGNORECASE,
)
_REMINDER_SET_RE = re.compile(
    r"^(?:remind\s+me|set\s+(?:a\s+)?reminder)\b(.*)$",
    re.IGNORECASE,
)
_LIST_ALARMS_RE = re.compile(
    r"^(?:show|list|check|what\s+are)\s+(?:my\s+)?(?:alarms?|reminders?|schedules?)\??$",
    re.IGNORECASE,
)
_CLEAR_ALARMS_RE = re.compile(
    r"^(?:cancel|delete|clear|remove)\s+(?:all\s+)?(?:my\s+)?(?:alarms?|reminders?)\s*(.*)$",
    re.IGNORECASE,
)


def strip_wake_prefix(text: str) -> str:
    return _WAKE_PREFIX_RE.sub("", text.strip()).strip()


def _is_compound_or_conversational(text: str) -> bool:
    """Return True when input describes a multi-step goal, compound clause, or conversational prompt."""
    return bool(_COMPOUND_OR_GOAL_RE.search(text or ""))


class CommandRouter:
    """Dispatches deterministic Windows control and memory commands before LLM fallback."""

    def __init__(
        self,
        controller: WindowsController,
        memory_manager: "MemoryManager | None" = None,
        autonomous_manager: "AutonomousManager | None" = None,
    ) -> None:
        self._controller = controller
        self._memory_manager = memory_manager
        self._autonomous_manager = autonomous_manager

    def try_execute(self, raw_text: str) -> ActionResult | None:
        text = strip_wake_prefix(raw_text)
        if not text:
            return None
        if match_personality_switch_command(text) is not None:
            return None
        lower = text.lower().rstrip(".!?")

        if self._memory_manager is not None and _MEMORY_QUERY_RE.match(lower):
            return ActionResult(
                handled=True,
                success=True,
                action_name="memory_recall",
                message=self._memory_manager.describe_memories(),
                risk_level=RiskLevel.LOW,
            )

        if self._autonomous_manager is not None:
            if _LIST_ALARMS_RE.match(lower):
                pending = [t for t in self._autonomous_manager.list_tasks() if not t.completed]
                if not pending:
                    msg = "No active alarms or reminders right now, Shannu."
                else:
                    lines = [f"- [{t.kind.upper()}] {t.title} @ {t.local_time_str or t.run_at.isoformat()}" for t in pending]
                    msg = "Here's what you've got scheduled:\n" + "\n".join(lines)
                return ActionResult(handled=True, success=True, action_name="list_alarms", message=msg, risk_level=RiskLevel.LOW)

            clear_m = _CLEAR_ALARMS_RE.match(lower)
            if clear_m:
                kw = clear_m.group(1).strip() or "all"
                removed = self._autonomous_manager.clear_tasks_by_keyword(kw)
                msg = f"Cleared {removed} alarm/reminder(s)." if removed else "Didn't find any matching alarms or reminders to clear."
                return ActionResult(handled=True, success=True, action_name="clear_alarms", message=msg, risk_level=RiskLevel.LOW)

            # Timed Birthday Wish + YouTube Music Celebration (100% DB/dataset-backed, no LLM required)
            if ("birthday" in lower or "bday" in lower) and any(w in lower for w in ("wish", "celebrate", "play")):
                parsed_bday_time = parse_alarm_or_reminder_time(text)
                if parsed_bday_time is not None:
                    utc_dt, label_time = parsed_bday_time
                    song_query = "Happy Birthday song"
                    song_m = re.search(
                        r"\b(?:playing|play|put\s+on)\s+(?:a\s+|the\s+)?(?:song\s+(?:like\s+|named\s+)?)?(.+?)(?:\s+(?:from|on|in|and|by)\s+(?:my\s+)?(?:youtube\s+music|yt\s+music|wishing|wish).*|$)",
                        text,
                        re.IGNORECASE,
                    )
                    if song_m:
                        candidate = song_m.group(1).strip(" .!?,\"'")
                        generic_song_words = {
                            "",
                            "song",
                            "a song",
                            "music",
                            "some music",
                            "my song",
                            "from my youtube music",
                            "from youtube music",
                            "youtube music",
                            "yt music",
                        }
                        if candidate.lower() not in generic_song_words and not candidate.lower().startswith("a song from"):
                            song_query = _YTM_SUFFIX_RE.sub("", candidate).strip(" .!?,\"'") or "Happy Birthday song"

                    wants_music = any(
                        kw in lower for kw in ("song", "music", "yt music", "youtube music", "play")
                    )
                    if wants_music and self._memory_manager is not None:
                        self._memory_manager.store.set_preference("birthday_song", song_query)
                    cmd_str = f"play {song_query} on yt music" if wants_music else ""
                    task = self._autonomous_manager.add_task(
                        title="Happy Birthday! 🎂",
                        kind="birthday",
                        command=cmd_str,
                        run_at_utc=utc_dt,
                        local_time_str=label_time,
                    )
                    music_note = (
                        f" and kick off '{song_query}' on your YouTube Music!"
                        if wants_music
                        else "!"
                    )
                    return ActionResult(
                        handled=True,
                        success=True,
                        action_name="schedule_birthday_wish",
                        message=(
                            f"Locked into my database, Shannu! At {task.local_time_str} sharp, "
                            f"I'll wish you Happy Birthday personally{music_note}"
                        ),
                        risk_level=RiskLevel.LOW,
                        data=task.model_dump(mode="json"),
                    )

            # General Scheduled YouTube Music / Song Playback ("at 7:30 am play Starboy", "in 5 mins play Believer")
            if re.search(r"\b(?:play|put\s+on|stream)\b", lower):
                parsed_play_time = parse_alarm_or_reminder_time(text)
                if parsed_play_time is not None:
                    utc_dt, label_time = parsed_play_time
                    stripped = re.sub(
                        r"\b(?:in\s+\d+(?:\.\d+)?\s*(?:seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)|(?:at|for)\s+\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?|at\s+midnight|midnight|at\s+noon|noon)(?!\w)",
                        "",
                        text,
                        flags=re.IGNORECASE,
                    )
                    stripped = _YTM_SUFFIX_RE.sub("", stripped)
                    play_m = _PLAY_SONG_RE.search(stripped.strip(" ,.-"))
                    song_query = (play_m.group(1) if play_m else stripped).strip(" .!?,\"'")
                    song_query = _YTM_SUFFIX_RE.sub("", song_query).strip(" .!?,\"'")
                    if not song_query or song_query.lower() in {"music", "a song", "song", "some music"}:
                        song_query = "liked songs"
                    task = self._autonomous_manager.add_task(
                        title=f"Play {song_query} on YouTube Music",
                        kind="workflow",
                        command=f"play {song_query} on yt music",
                        run_at_utc=utc_dt,
                        local_time_str=label_time,
                    )
                    return ActionResult(
                        handled=True,
                        success=True,
                        action_name="schedule_music",
                        message=f"Saved to database! At {task.local_time_str}, I'll play '{song_query}' on your YouTube Music.",
                        risk_level=RiskLevel.LOW,
                        data=task.model_dump(mode="json"),
                    )

            alarm_m = _ALARM_SET_RE.match(text)
            if alarm_m:
                parsed = parse_alarm_or_reminder_time(text)
                if parsed is not None:
                    utc_dt, label_time = parsed
                    title = re.sub(r"\b(?:for|at|in)\s+[\d:]+\s*(?:am|pm|mins?|minutes?|hrs?|hours?|secs?|seconds?)?\b", "", alarm_m.group(1), flags=re.IGNORECASE).strip(" to-") or f"Alarm ({label_time})"
                    task = self._autonomous_manager.add_task(
                        title=title,
                        kind="alarm",
                        run_at_utc=utc_dt,
                        local_time_str=label_time,
                    )
                    return ActionResult(
                        handled=True,
                        success=True,
                        action_name="set_alarm",
                        message=f"Done! Alarm set for {task.local_time_str} ({task.title}). I'll wake you right on time.",
                        risk_level=RiskLevel.LOW,
                        data=task.model_dump(mode="json"),
                    )

            rem_m = _REMINDER_SET_RE.match(text)
            if rem_m:
                parsed = parse_alarm_or_reminder_time(text)
                if parsed is not None:
                    utc_dt, label_time = parsed
                    rest = rem_m.group(1)
                    title = re.sub(r"\b(?:for|at|in)\s+[\d:]+\s*(?:am|pm|mins?|minutes?|hrs?|hours?|secs?|seconds?)?\b", "", rest, flags=re.IGNORECASE).strip()
                    title = re.sub(r"^(?:to|about)\s+", "", title, flags=re.IGNORECASE).strip() or "Reminder"
                    task = self._autonomous_manager.add_task(
                        title=title,
                        kind="reminder",
                        run_at_utc=utc_dt,
                        local_time_str=label_time,
                    )
                    return ActionResult(
                        handled=True,
                        success=True,
                        action_name="set_reminder",
                        message=f"Got it! I'll remind you at {task.local_time_str} to {task.title}.",
                        risk_level=RiskLevel.LOW,
                        data=task.model_dump(mode="json"),
                    )

        if lower in {"system status", "status report", "check system", "check cpu", "check ram", "check battery"} or (
            any(word in lower for word in ("cpu", "ram", "memory usage", "battery", "system telemetry"))
            and any(verb in lower for verb in ("check", "show", "report", "status", "what is", "how much"))
        ):
            return self._controller.get_system_report()

        if lower in {"what apps are running", "list running apps", "running apps", "open windows", "show running apps"}:
            return self._controller.list_running_apps()

        if _SCREENSHOT_CMD_RE.match(lower):
            return self._controller.take_screenshot()

        if lower in {"minimize all", "minimize all windows", "show desktop", "clear desktop"}:
            return self._controller.minimize_all()

        if lower in {"lock screen", "lock computer", "lock pc", "lock workstation"}:
            return self._controller.lock_screen()

        if lower in {"sleep pc", "sleep computer", "put computer to sleep", "put pc to sleep"}:
            return self._controller.sleep_pc()

        if lower in {"shutdown computer", "shut down computer", "shutdown pc", "shut down pc", "power off"}:
            return self._controller.shutdown_pc()

        if lower in {"restart computer", "restart pc", "reboot computer", "reboot pc"}:
            return self._controller.restart_pc()

        if lower in {"volume up", "increase volume", "turn up volume", "louder"}:
            return self._controller.adjust_volume("up")
        if lower in {"volume down", "decrease volume", "turn down volume", "quieter"}:
            return self._controller.adjust_volume("down")
        if lower in {"mute", "mute volume", "unmute", "unmute volume"}:
            return self._controller.adjust_volume("mute")

        if lower in {"play music", "pause music", "play pause", "play/pause", "resume music"}:
            return self._controller.media_control("play_pause")
        if lower in {"next track", "next song", "skip song", "skip track"}:
            return self._controller.media_control("next")
        if lower in {"previous track", "previous song", "last song"}:
            return self._controller.media_control("previous")

        open_play_ytm = _OPEN_PLAY_YTM_RE.match(text)
        if open_play_ytm:
            song_query = _YTM_SUFFIX_RE.sub("", open_play_ytm.group(1)).strip().rstrip(".!?")
            return self._controller.play_yt_music(song_query)

        if lower in {
            "open yt music",
            "open my yt music",
            "open youtube music",
            "open my youtube music",
            "yt music",
            "youtube music",
            "play yt music",
            "play youtube music",
            "play my yt music",
            "play my youtube music",
        }:
            return self._controller.play_yt_music("")

        play_song_match = _PLAY_SONG_RE.match(text)
        if (
            play_song_match
            and not _is_compound_or_conversational(text)
            and not lower.startswith(("play game", "play a game"))
        ):
            raw_song = play_song_match.group(1).strip().rstrip(".!?")
            raw_song = _YTM_SUFFIX_RE.sub("", raw_song).strip()
            if raw_song.lower() not in {"pause", "game"}:
                return self._controller.play_yt_music(raw_song)

        if lower in {"read clipboard", "what is in my clipboard", "show clipboard"}:
            return self._controller.read_clipboard()

        if lower in {"new tab", "open new tab", "new browser tab"}:
            return self._controller.browser_control("new_tab")
        if lower in {"close tab", "close browser tab"}:
            return self._controller.browser_control("close_tab")
        if lower in {"next tab", "switch tab"}:
            return self._controller.browser_control("next_tab")
        if lower in {"previous tab", "prev tab"}:
            return self._controller.browser_control("prev_tab")
        if lower in {"refresh page", "reload page", "refresh browser"}:
            return self._controller.browser_control("refresh")
        if lower in {"scroll down", "page down"}:
            return self._controller.mouse_scroll(-500)
        if lower in {"scroll up", "page up"}:
            return self._controller.mouse_scroll(500)

        dl_match = _DOWNLOAD_RE.match(text)
        if dl_match:
            return self._controller.download_file(dl_match.group(1), dl_match.group(2) or "")

        ps_match = _POWERSHELL_RE.match(text)
        if ps_match:
            return self._controller.run_powershell(ps_match.group(1).strip())

        bright_match = _BRIGHTNESS_RE.match(lower)
        if bright_match:
            return self._controller.set_brightness(int(bright_match.group(1)))

        settings_match = _OPEN_SETTINGS_RE.match(lower)
        if settings_match:
            return self._controller.open_setting(settings_match.group(1).strip())

        copy_match = _COPY_CLIP_RE.match(text)
        if copy_match:
            return self._controller.write_clipboard(copy_match.group(1).strip())

        if _is_compound_or_conversational(text):
            return None

        search_pc_match = _SEARCH_PC_RE.match(text)
        if search_pc_match:
            return self._controller.search_pc(search_pc_match.group(1).strip().rstrip(".!?"))

        read_doc_match = _READ_DOC_RE.match(text)
        if read_doc_match:
            return self._controller.read_document(read_doc_match.group(1).strip().rstrip(".!?"))

        type_match = _TYPE_RE.match(text)
        if type_match:
            return self._controller.type_text(type_match.group(1))

        hotkey_match = _HOTKEY_RE.match(text)
        if hotkey_match:
            return self._controller.press_hotkey(hotkey_match.group(1).strip())

        find_match = _FIND_FILE_RE.match(text)
        if find_match:
            return self._controller.find_files(find_match.group(1).strip().rstrip(".!?"))

        list_match = _LIST_FILES_RE.match(text)
        if list_match:
            return self._controller.list_files(list_match.group(1).strip().rstrip(".!?"))

        close_match = _CLOSE_RE.match(text)
        if close_match:
            return self._controller.close_app(close_match.group(1).strip().rstrip(".!?"))

        focus_match = _FOCUS_RE.match(text)
        if focus_match:
            return self._controller.focus_window(focus_match.group(1).strip().rstrip(".!?"))

        min_match = _MINIMIZE_WIN_RE.match(text)
        if min_match:
            return self._controller.minimize_window(min_match.group(1).strip().rstrip(".!?"))

        max_match = _MAXIMIZE_WIN_RE.match(text)
        if max_match:
            return self._controller.maximize_window(max_match.group(1).strip().rstrip(".!?"))

        search_match = _SEARCH_RE.match(text)
        if search_match:
            return self._controller.web_search(search_match.group(1))

        create_match = _CREATE_DIR_RE.match(text)
        if create_match:
            return self._controller.create_folder(create_match.group(1))

        delete_match = _DELETE_RE.match(text)
        if delete_match:
            target = delete_match.group(1).strip()
            if target and (":" in target or "\\" in target or "/" in target or "." in target):
                return self._controller.delete_path(target)

        open_match = _OPEN_RE.match(text)
        if open_match:
            target = open_match.group(1).strip().rstrip(".!?")
            target_lower = target.lower()
            clean_folder = re.sub(r"\s+folder$", "", target_lower).strip()
            if clean_folder in _FOLDER_KEYS:
                return self._controller.open_folder(clean_folder)
            if target_lower in _SITE_URLS:
                return self._controller.open_url(_SITE_URLS[target_lower])
            if re.match(r"^(?:https?://|[a-z0-9-]+\.[a-z]{2,})", target_lower):
                return self._controller.open_url(target)
            if _NON_APP_OPEN_PREFIX_RE.match(target_lower) or len(target.split()) > 4:
                return None
            return self._controller.open_app(target_lower)

        return None
