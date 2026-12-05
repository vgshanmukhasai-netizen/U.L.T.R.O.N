"""Intent router mapping natural voice/text commands to WindowsController and MemoryManager."""

import re
from typing import TYPE_CHECKING

from automation.windows_control import ActionResult, WindowsController
from config.persona import match_personality_switch_command
from core.security import RiskLevel

if TYPE_CHECKING:
    from memory.manager import MemoryManager

_WAKE_PREFIX_RE = re.compile(r"^\s*(?:hey\s+ultron|ultron)[,:\s]+", re.IGNORECASE)

_SITE_URLS = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
}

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


def strip_wake_prefix(text: str) -> str:
    return _WAKE_PREFIX_RE.sub("", text.strip()).strip()


class CommandRouter:
    """Dispatches deterministic Windows control and memory commands before LLM fallback."""

    def __init__(
        self,
        controller: WindowsController,
        memory_manager: "MemoryManager | None" = None,
    ) -> None:
        self._controller = controller
        self._memory_manager = memory_manager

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

        if lower in {"system status", "status report", "check system", "check cpu", "check ram", "check battery"} or (
            any(word in lower for word in ("cpu", "ram", "memory usage", "battery", "system telemetry"))
            and any(verb in lower for verb in ("check", "show", "report", "status", "what is", "how much"))
        ):
            return self._controller.get_system_report()

        if lower in {"what apps are running", "list running apps", "running apps", "open windows", "show running apps"}:
            return self._controller.list_running_apps()

        if any(phrase in lower for phrase in ("take a screenshot", "take screenshot", "capture screen", "screenshot")):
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

        search_pc_match = _SEARCH_PC_RE.match(text)
        if search_pc_match:
            return self._controller.search_pc(search_pc_match.group(1).strip().rstrip(".!?"))

        read_doc_match = _READ_DOC_RE.match(text)
        if read_doc_match:
            return self._controller.read_document(read_doc_match.group(1).strip().rstrip(".!?"))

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
            return self._controller.open_app(target_lower)

        return None
