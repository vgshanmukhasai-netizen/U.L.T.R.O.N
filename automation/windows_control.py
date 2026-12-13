"""Native Windows OS automation actions gated by ULTRON SecurityGate."""

import ctypes
from datetime import datetime
from difflib import SequenceMatcher
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import TYPE_CHECKING, Any, Literal
import webbrowser

from PIL import ImageGrab
import httpx
import psutil
import pyautogui
import pygetwindow as gw
import pyperclip
from pydantic import BaseModel, Field

from automation.office_tools import create_presentation_pptx, read_document_text
from core.events import EventBus, EventType
from core.network_nodes import RemoteNodeManager
from core.security import ActionRequest, RiskLevel, SecurityGate
from core.system_intel import format_telemetry_context, get_system_snapshot

if TYPE_CHECKING:
    from memory.manager import MemoryManager

_log = logging.getLogger("ultron.automation")
_NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Windows virtual key codes for volume and media control
_VK_VOLUME_MUTE = 0xAD
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_UP = 0xAF
_VK_MEDIA_NEXT_TRACK = 0xB0
_VK_MEDIA_PREV_TRACK = 0xB1
_VK_MEDIA_PLAY_PAUSE = 0xB3
_KEYEVENTF_KEYUP = 0x0002

_APP_CATALOG: dict[str, tuple[str, list[str]]] = {
    "vscode": ("Visual Studio Code", ["code"]),
    "vs code": ("Visual Studio Code", ["code"]),
    "code": ("Visual Studio Code", ["code"]),
    "chrome": ("Google Chrome", ["chrome"]),
    "google chrome": ("Google Chrome", ["chrome"]),
    "edge": ("Microsoft Edge", ["msedge"]),
    "microsoft edge": ("Microsoft Edge", ["msedge"]),
    "notepad": ("Notepad", ["notepad.exe"]),
    "calculator": ("Calculator", ["calc.exe"]),
    "calc": ("Calculator", ["calc.exe"]),
    "explorer": ("File Explorer", ["explorer.exe"]),
    "file explorer": ("File Explorer", ["explorer.exe"]),
    "files": ("File Explorer", ["explorer.exe"]),
    "terminal": ("Windows Terminal", ["wt.exe"]),
    "windows terminal": ("Windows Terminal", ["wt.exe"]),
    "powershell": ("PowerShell", ["powershell.exe"]),
    "cmd": ("Command Prompt", ["cmd.exe"]),
    "command prompt": ("Command Prompt", ["cmd.exe"]),
    "settings": ("Windows Settings", ["uri:ms-settings:"]),
    "task manager": ("Task Manager", ["taskmgr.exe"]),
    "paint": ("Paint", ["mspaint.exe"]),
    "spotify": ("Spotify", ["spotify.exe"]),
    "discord": ("Discord", ["discord.exe"]),
    "ollama": ("Ollama", ["ollama", "app"]),
    "whatsapp": ("WhatsApp", ["uri:whatsapp:"]),
    "telegram": ("Telegram", ["telegram.exe"]),
    "brave": ("Brave Browser", ["brave.exe"]),
    "firefox": ("Mozilla Firefox", ["firefox.exe"]),
    "vlc": ("VLC Media Player", ["vlc.exe"]),
    "obs": ("OBS Studio", ["obs64.exe"]),
    "steam": ("Steam", ["steam.exe"]),
    "word": ("Microsoft Word", ["winword.exe"]),
    "excel": ("Microsoft Excel", ["excel.exe"]),
    "powerpoint": ("Microsoft PowerPoint", ["powerpnt.exe"]),
    "outlook": ("Microsoft Outlook", ["olk.exe"]),
    "teams": ("Microsoft Teams", ["ms-teams.exe"]),
    "zoom": ("Zoom", ["zoom.exe"]),
    "slack": ("Slack", ["slack.exe"]),
    "postman": ("Postman", ["postman.exe"]),
    "snipping tool": ("Snipping Tool", ["snippingtool.exe"]),
    "control panel": ("Control Panel", ["control.exe"]),
    "device manager": ("Device Manager", ["devmgmt.msc"]),
    "registry editor": ("Registry Editor", ["regedit.exe"]),
}

_SETTING_URIS: dict[str, tuple[str, str]] = {
    "wifi": ("Wi-Fi Settings", "ms-settings:network-wifi"),
    "wi-fi": ("Wi-Fi Settings", "ms-settings:network-wifi"),
    "bluetooth": ("Bluetooth Settings", "ms-settings:bluetooth"),
    "display": ("Display Settings", "ms-settings:display"),
    "screen": ("Display Settings", "ms-settings:display"),
    "sound": ("Sound Settings", "ms-settings:sound"),
    "audio": ("Sound Settings", "ms-settings:sound"),
    "battery": ("Battery & Power Settings", "ms-settings:batterysaver"),
    "power": ("Power & Sleep Settings", "ms-settings:powersleep"),
    "storage": ("Storage Settings", "ms-settings:storagesense"),
    "apps": ("Installed Apps Settings", "ms-settings:appsfeatures"),
    "updates": ("Windows Update", "ms-settings:windowsupdate"),
    "update": ("Windows Update", "ms-settings:windowsupdate"),
    "windows update": ("Windows Update", "ms-settings:windowsupdate"),
    "privacy": ("Privacy Settings", "ms-settings:privacy"),
    "network": ("Network & Internet Settings", "ms-settings:network-status"),
    "personalization": ("Personalization Settings", "ms-settings:personalization"),
    "theme": ("Themes Settings", "ms-settings:themes"),
    "startup": ("Startup Apps Settings", "ms-settings:startupapps"),
    "default apps": ("Default Apps Settings", "ms-settings:defaultapps"),
    "system": ("System Settings", "ms-settings:about"),
}

_PROTECTED_PROCESSES: frozenset[str] = frozenset(
    {
        "system",
        "system idle process",
        "csrss.exe",
        "wininit.exe",
        "winlogon.exe",
        "lsass.exe",
        "svchost.exe",
        "smss.exe",
        "services.exe",
        "explorer.exe",
        "dwm.exe",
    }
)

_HIGH_RISK_PS_RE = re.compile(
    r"(?:^|[;\s|&(])("
    r"remove-item|del|erase|rmdir|rd|rm|format-[a-z]+|clear-disk|stop-computer|restart-computer|"
    r"shutdown|reg|set-itemproperty|new-itemproperty|remove-itemproperty|net\s+user|net\s+localgroup|"
    r"bcdedit|diskpart|winget|choco|msiexec|sc\.exe|set-service|stop-service|disable-[a-z]+|"
    r"uninstall-[a-z]+|taskkill|stop-process|takeown|icacls"
    r")(?:\s|$)",
    re.IGNORECASE,
)

_LOW_RISK_PS_PREFIXES: tuple[str, ...] = (
    "get-",
    "dir",
    "ls",
    "gci",
    "whoami",
    "hostname",
    "ipconfig",
    "systeminfo",
    "netstat",
    "tasklist",
    "where",
    "pwd",
    "echo",
    "cat",
    "type",
    "test-path",
    "git status",
    "git log",
    "git diff",
    "git branch",
    "python --version",
    "node -v",
    "ollama list",
    "winget list",
)


def classify_powershell_risk(command: str) -> RiskLevel:
    """Classify a PowerShell command into LOW, MEDIUM, or HIGH risk."""
    normalized = re.sub(r"\s+", " ", command.strip()).lower()
    if not normalized:
        return RiskLevel.LOW
    if normalized.startswith("winget list"):
        return RiskLevel.LOW
    if _HIGH_RISK_PS_RE.search(normalized):
        return RiskLevel.HIGH
    # Multi-segment pipelines should only be LOW if no high-risk tokens exist and first cmd is read-only
    for prefix in _LOW_RISK_PS_PREFIXES:
        if prefix.endswith("-"):
            if normalized.startswith(prefix):
                return RiskLevel.LOW
        elif normalized == prefix or normalized.startswith(f"{prefix} ") or normalized.startswith(f"{prefix};"):
            return RiskLevel.LOW
    return RiskLevel.MEDIUM


class ActionResult(BaseModel):
    """Outcome of a Windows control or memory command."""

    handled: bool
    success: bool
    action_name: str
    message: str
    risk_level: RiskLevel
    approved: bool = True
    data: dict[str, Any] = Field(default_factory=dict)


class WindowsController:
    """Executes Windows desktop, application, window, file, hardware, and PowerShell commands."""

    def __init__(
        self,
        security_gate: SecurityGate,
        data_dir: Path,
        memory_manager: "MemoryManager | None" = None,
        event_bus: EventBus | None = None,
        node_manager: RemoteNodeManager | None = None,
    ) -> None:
        self._security_gate = security_gate
        self._data_dir = data_dir
        self._memory_manager = memory_manager
        self._event_bus = event_bus
        self._node_manager = node_manager or RemoteNodeManager(store_path=data_dir / "remote_nodes.json")
        self._uwp_cache: list[dict[str, str]] = []
        self._uwp_cache_ts: float = 0.0

    def _authorize_and_record(
        self,
        request: ActionRequest,
        executor: Any,
    ) -> ActionResult:
        decision = self._security_gate.authorize(request)
        if not decision.approved:
            result = ActionResult(
                handled=True,
                success=False,
                action_name=request.action_name,
                message=f"Action denied: {decision.reason}",
                risk_level=request.risk_level,
                approved=False,
            )
            self._log_outcome(request, result)
            return result

        try:
            result = executor()
        except Exception as exc:
            _log.exception("Action %s failed", request.action_name)
            result = ActionResult(
                handled=True,
                success=False,
                action_name=request.action_name,
                message=f"Failed to execute {request.action_name}: {exc}",
                risk_level=request.risk_level,
                approved=True,
            )

        self._log_outcome(request, result)
        return result

    def _log_outcome(self, request: ActionRequest, result: ActionResult) -> None:
        if self._memory_manager is not None:
            self._memory_manager.store.log_action(
                action_name=request.action_name,
                risk_level=request.risk_level.value,
                approved=result.approved,
                target=request.target,
                result=result.message,
            )
        if self._event_bus is not None:
            self._event_bus.emit(
                EventType.ACTION_EXECUTED,
                "automation",
                {
                    "action_name": result.action_name,
                    "success": result.success,
                    "approved": result.approved,
                    "risk_level": result.risk_level.value,
                    "message": result.message,
                },
            )

    @staticmethod
    def _tap_vk(vk_code: int, times: int = 1) -> None:
        user32 = ctypes.windll.user32
        for _ in range(max(1, times)):
            user32.keybd_event(vk_code, 0, 0, 0)
            user32.keybd_event(vk_code, 0, _KEYEVENTF_KEYUP, 0)

    @staticmethod
    def known_apps() -> list[str]:
        return sorted(_APP_CATALOG.keys())

    @staticmethod
    def _resolve_path(path_str: str) -> Path:
        raw = path_str.strip().strip('"')
        home = Path.home()
        aliases = {
            "desktop": home / "Desktop",
            "downloads": home / "Downloads",
            "documents": home / "Documents",
            "pictures": home / "Pictures",
            "music": home / "Music",
            "videos": home / "Videos",
            "home": home,
            "ultron": Path(__file__).resolve().parent.parent,
        }
        if not raw:
            return home
        lower = raw.lower()
        if lower in aliases:
            return aliases[lower]
        expanded = os.path.expandvars(os.path.expanduser(raw))
        return Path(expanded)

    def _find_start_menu_shortcut(self, query: str) -> Path | None:
        roots = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.environ.get("PROGRAMDATA", "C:\\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path.home() / "Desktop",
        ]
        target = query.strip().lower()
        if not target:
            return None

        best_match: tuple[float, Path] | None = None
        for root in roots:
            if not root.exists():
                continue
            for lnk in root.rglob("*.lnk"):
                stem = lnk.stem.lower()
                if stem == target:
                    return lnk
                if target in stem:
                    score = 0.92 - (len(stem) - len(target)) * 0.005
                else:
                    score = SequenceMatcher(None, target, stem).ratio()
                if score >= 0.72 and (best_match is None or score > best_match[0]):
                    best_match = (score, lnk)
        return best_match[1] if best_match is not None else None

    def _get_start_apps(self) -> list[dict[str, str]]:
        now = time.monotonic()
        if self._uwp_cache and (now - self._uwp_cache_ts) < 60.0:
            return self._uwp_cache
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=_NO_WINDOW_FLAGS,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return []
            parsed = json.loads(proc.stdout)
            items = [parsed] if isinstance(parsed, dict) else list(parsed)
            cleaned = [
                {"Name": str(item.get("Name", "")), "AppID": str(item.get("AppID", ""))}
                for item in items
                if isinstance(item, dict) and item.get("Name") and item.get("AppID")
            ]
            self._uwp_cache = cleaned
            self._uwp_cache_ts = now
            return cleaned
        except Exception:
            return []

    def _find_uwp_app_id(self, query: str) -> tuple[str, str] | None:
        target = query.strip().lower()
        if not target:
            return None
        best: tuple[float, str, str] | None = None
        for item in self._get_start_apps():
            name = item["Name"]
            app_id = item["AppID"]
            lower_name = name.lower()
            if lower_name == target:
                return (name, app_id)
            if target in lower_name:
                score = 0.92 - (len(lower_name) - len(target)) * 0.004
            else:
                score = SequenceMatcher(None, target, lower_name).ratio()
            if score >= 0.72 and (best is None or score > best[0]):
                best = (score, name, app_id)
        return (best[1], best[2]) if best is not None else None

    def open_app(self, app_key: str) -> ActionResult:
        raw = app_key.strip()
        normalized = raw.lower()
        entry = _APP_CATALOG.get(normalized)

        if entry is not None:
            display_name, command = entry
            req = ActionRequest(
                action_name="open_app",
                description=f"Launch {display_name}",
                risk_level=RiskLevel.LOW,
                target=display_name,
            )

            def _run_catalog() -> ActionResult:
                if command[0].startswith("uri:"):
                    os.startfile(command[0][4:])
                else:
                    exe = shutil.which(command[0])
                    if exe:
                        subprocess.Popen([exe, *command[1:]])
                    else:
                        os.startfile(command[0])
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="open_app",
                    message=f"Launching {display_name}.",
                    risk_level=RiskLevel.LOW,
                    data={"app": display_name},
                )

            return self._authorize_and_record(req, _run_catalog)

        req = ActionRequest(
            action_name="open_app",
            description=f"Discover and launch Windows application '{raw}'",
            risk_level=RiskLevel.LOW,
            target=raw,
        )

        def _run_dynamic() -> ActionResult:
            exe = shutil.which(raw) or shutil.which(f"{raw}.exe")
            if exe:
                subprocess.Popen([exe])
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="open_app",
                    message=f"Launching {Path(exe).stem} ({exe}).",
                    risk_level=RiskLevel.LOW,
                    data={"app": raw, "method": "path", "target": exe},
                )

            shortcut = self._find_start_menu_shortcut(raw)
            if shortcut is not None:
                os.startfile(str(shortcut))
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="open_app",
                    message=f"Launching {shortcut.stem} from Start Menu shortcut.",
                    risk_level=RiskLevel.LOW,
                    data={"app": shortcut.stem, "method": "shortcut", "target": str(shortcut)},
                )

            uwp = self._find_uwp_app_id(raw)
            if uwp is not None:
                app_name, app_id = uwp
                subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="open_app",
                    message=f"Launching {app_name}.",
                    risk_level=RiskLevel.LOW,
                    data={"app": app_name, "method": "uwp", "target": app_id},
                )

            return ActionResult(
                handled=True,
                success=False,
                action_name="open_app",
                message=f"Could not locate an installed Windows app matching '{raw}'.",
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run_dynamic)

    @staticmethod
    def _resolve_browser_executable(browser: str) -> tuple[str, str] | None:
        """Resolve a friendly browser name ('chrome', 'edge', 'firefox', 'brave') to (label, exe_path)."""
        key = (browser or "").strip().lower()
        if not key:
            return None
        candidates: dict[str, tuple[str, list[str]]] = {
            "chrome": (
                "Google Chrome",
                [
                    "chrome",
                    "chrome.exe",
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                    r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
                ],
            ),
            "google chrome": (
                "Google Chrome",
                [
                    "chrome",
                    "chrome.exe",
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                    r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
                ],
            ),
            "edge": (
                "Microsoft Edge",
                [
                    "msedge",
                    "msedge.exe",
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                ],
            ),
            "microsoft edge": (
                "Microsoft Edge",
                [
                    "msedge",
                    "msedge.exe",
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                ],
            ),
            "firefox": (
                "Mozilla Firefox",
                [
                    "firefox",
                    "firefox.exe",
                    r"C:\Program Files\Mozilla Firefox\firefox.exe",
                    r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
                ],
            ),
            "brave": (
                "Brave Browser",
                [
                    "brave",
                    "brave.exe",
                    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                    r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe",
                ],
            ),
        }
        entry = candidates.get(key)
        if entry is None:
            return None
        label, paths = entry
        for candidate in paths:
            found = shutil.which(candidate)
            if found:
                return label, found
            expanded = os.path.expandvars(candidate)
            if os.path.isabs(expanded) and Path(expanded).exists():
                return label, expanded
        return None

    def open_url(self, url: str, browser: str = "") -> ActionResult:
        target = url.strip()
        if not target.startswith(("http://", "https://")):
            target = f"https://{target}"
        resolved_browser = self._resolve_browser_executable(browser) if browser.strip() else None
        desc = (
            f"Open URL in {resolved_browser[0]}: {target}"
            if resolved_browser is not None
            else f"Open URL in default browser: {target}"
        )
        req = ActionRequest(
            action_name="open_url",
            description=desc,
            risk_level=RiskLevel.LOW,
            target=target,
        )

        def _run() -> ActionResult:
            if resolved_browser is not None:
                label, exe = resolved_browser
                subprocess.Popen([exe, target])
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="open_url",
                    message=f"Opened {target} in {label}.",
                    risk_level=RiskLevel.LOW,
                    data={"url": target, "browser": label},
                )
            webbrowser.open(target)
            return ActionResult(
                handled=True,
                success=True,
                action_name="open_url",
                message=f"Opened {target}.",
                risk_level=RiskLevel.LOW,
                data={"url": target},
            )

        return self._authorize_and_record(req, _run)

    def web_search(self, query: str, browser: str = "") -> ActionResult:
        clean_query = query.strip()
        from urllib.parse import quote_plus

        url = f"https://www.google.com/search?q={quote_plus(clean_query)}"
        resolved_browser = self._resolve_browser_executable(browser) if browser.strip() else None
        desc = (
            f"Search web in {resolved_browser[0]} for: {clean_query}"
            if resolved_browser is not None
            else f"Search web for: {clean_query}"
        )
        req = ActionRequest(
            action_name="web_search",
            description=desc,
            risk_level=RiskLevel.LOW,
            target=clean_query,
        )

        def _run() -> ActionResult:
            if resolved_browser is not None:
                label, exe = resolved_browser
                subprocess.Popen([exe, url])
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="web_search",
                    message=f"Searching Google in {label} for '{clean_query}'.",
                    risk_level=RiskLevel.LOW,
                    data={"query": clean_query, "url": url, "browser": label},
                )
            webbrowser.open(url)
            return ActionResult(
                handled=True,
                success=True,
                action_name="web_search",
                message=f"Searching Google for '{clean_query}'.",
                risk_level=RiskLevel.LOW,
                data={"query": clean_query, "url": url},
            )

        return self._authorize_and_record(req, _run)

    def wait_seconds(self, seconds: float = 1.5) -> ActionResult:
        clamped = max(0.1, min(10.0, float(seconds)))
        req = ActionRequest(
            action_name="wait",
            description=f"Pause {clamped:.1f}s for UI/page load",
            risk_level=RiskLevel.LOW,
            target=f"{clamped:.1f}s",
        )

        def _run() -> ActionResult:
            time.sleep(clamped)
            return ActionResult(
                handled=True,
                success=True,
                action_name="wait",
                message=f"Waited {clamped:.1f}s.",
                risk_level=RiskLevel.LOW,
                data={"seconds": clamped},
            )

        return self._authorize_and_record(req, _run)

    @staticmethod
    def resolve_yt_music_target(query: str) -> tuple[str, str]:
        """Resolve a natural YouTube Music request to a playable https://music.youtube.com URL."""
        from urllib.parse import quote_plus

        cleaned = re.sub(r"\s+", " ", (query or "").strip()).strip("\"' ")
        lower = cleaned.lower()

        if not lower or lower in {"yt music", "youtube music", "my yt music", "my youtube music", "home", "music"}:
            return "https://music.youtube.com/", "YouTube Music"
        if any(kw in lower for kw in ("liked songs", "liked music", "my likes", "favorites", "favourites")):
            return "https://music.youtube.com/playlist?list=LM", "your Liked Songs on YouTube Music"
        if lower in {"library", "my library", "playlists", "my playlists"}:
            return "https://music.youtube.com/library", "your YouTube Music library"
        if lower in {"history", "recent", "recently played"}:
            return "https://music.youtube.com/history", "your YouTube Music history"

        search_url = f"https://music.youtube.com/search?q={quote_plus(cleaned)}"
        try:
            resp = httpx.get(
                "https://www.youtube.com/results",
                params={"search_query": f"{cleaned} song"},
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                    ),
                    "Accept-Language": "en-US,en;q=0.9",
                },
                timeout=4.5,
                follow_redirects=True,
            )
            if resp.status_code == 200 and resp.text:
                match = re.search(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"', resp.text)
                if match:
                    vid = match.group(1)
                    return f"https://music.youtube.com/watch?v={vid}&autoplay=1", cleaned
        except Exception as exc:
            _log.info("YouTube Music track lookup fell back to search (%s)", exc)

        return search_url, cleaned

    def play_yt_music(self, query: str = "") -> ActionResult:
        """Open or play any song/playlist directly on Shannu's signed-in YouTube Music account."""
        cleaned = (query or "").strip()
        req = ActionRequest(
            action_name="play_yt_music",
            description=f"Play on YouTube Music: {cleaned or 'Home'}",
            risk_level=RiskLevel.LOW,
            target=cleaned or "https://music.youtube.com/",
        )

        def _run() -> ActionResult:
            store = self._memory_manager.store if self._memory_manager is not None else None
            cached = store.get_yt_track(cleaned) if (store is not None and cleaned) else None
            if cached and cached.get("url"):
                target_url = cached["url"]
                label = cached.get("label") or cleaned
            else:
                target_url, label = self.resolve_yt_music_target(cleaned)
                if store is not None and cleaned and "/watch?v=" in target_url:
                    vid_m = re.search(r"v=([A-Za-z0-9_-]{11})", target_url)
                    if vid_m:
                        store.save_yt_track(cleaned, vid_m.group(1), target_url, label)
            if target_url == "https://music.youtube.com/":
                existing = self._find_window("YouTube Music")
                if existing is not None:
                    try:
                        if getattr(existing, "isMinimized", False):
                            existing.restore()
                        existing.activate()
                        return ActionResult(
                            handled=True,
                            success=True,
                            action_name="play_yt_music",
                            message="Brought your YouTube Music window to focus.",
                            risk_level=RiskLevel.LOW,
                            data={"url": target_url, "query": cleaned},
                        )
                    except Exception:
                        pass

            webbrowser.open(target_url)
            if "/watch?v=" in target_url:
                msg = f"Playing '{label}' on your YouTube Music, Shannu."
            elif target_url.endswith("list=LM") or target_url.endswith("/library") or target_url.endswith("/history"):
                msg = f"Opening {label}."
            elif target_url == "https://music.youtube.com/":
                msg = "Opened your YouTube Music account."
            else:
                msg = f"Opened YouTube Music search for '{label}'."
            return ActionResult(
                handled=True,
                success=True,
                action_name="play_yt_music",
                message=msg,
                risk_level=RiskLevel.LOW,
                data={"url": target_url, "query": cleaned},
            )

        return self._authorize_and_record(req, _run)

    def open_folder(self, folder_key: str) -> ActionResult:
        target_path = self._resolve_path(folder_key)
        if not target_path.exists():
            return ActionResult(
                handled=True,
                success=False,
                action_name="open_folder",
                message=f"Folder '{folder_key}' was not found.",
                risk_level=RiskLevel.LOW,
            )

        req = ActionRequest(
            action_name="open_folder",
            description=f"Open folder in Explorer: {target_path}",
            risk_level=RiskLevel.LOW,
            target=str(target_path),
        )

        def _run() -> ActionResult:
            subprocess.Popen(["explorer.exe", str(target_path)])
            return ActionResult(
                handled=True,
                success=True,
                action_name="open_folder",
                message=f"Opened folder {target_path}.",
                risk_level=RiskLevel.LOW,
                data={"path": str(target_path)},
            )

        return self._authorize_and_record(req, _run)

    def list_running_apps(self) -> ActionResult:
        req = ActionRequest(
            action_name="list_running_apps",
            description="Inspect open desktop windows and active applications",
            risk_level=RiskLevel.LOW,
            target="windows",
        )

        def _run() -> ActionResult:
            windows = [title.strip() for title in gw.getAllTitles() if title and title.strip()]
            unique_windows = list(dict.fromkeys(windows))[:25]
            proc_names: list[str] = []
            seen: set[str] = set()
            for proc in psutil.process_iter(["name"]):
                name = str(proc.info.get("name") or "").strip()
                lower = name.lower()
                if not name or lower in _PROTECTED_PROCESSES or lower in seen:
                    continue
                seen.add(lower)
                proc_names.append(name)
                if len(proc_names) >= 25:
                    break
            summary = (
                f"Active windows ({len(unique_windows)}): {', '.join(unique_windows) or 'None'}.\n"
                f"Sample processes ({len(proc_names)}): {', '.join(proc_names) or 'None'}."
            )
            return ActionResult(
                handled=True,
                success=True,
                action_name="list_running_apps",
                message=summary,
                risk_level=RiskLevel.LOW,
                data={"windows": unique_windows, "processes": proc_names},
            )

        return self._authorize_and_record(req, _run)

    def close_app(self, app_name: str) -> ActionResult:
        target = app_name.strip()
        lower = target.lower()
        if not target:
            return ActionResult(
                handled=True,
                success=False,
                action_name="close_app",
                message="Please specify an application name to close.",
                risk_level=RiskLevel.MEDIUM,
            )

        catalog_entry = _APP_CATALOG.get(lower)
        match_tokens = {lower, lower.removesuffix(".exe")}
        if catalog_entry is not None and not catalog_entry[1][0].startswith("uri:"):
            exe_stem = Path(catalog_entry[1][0]).stem.lower()
            match_tokens.add(exe_stem)

        if any(tok in {p.removesuffix(".exe") for p in _PROTECTED_PROCESSES} for tok in match_tokens) or lower in _PROTECTED_PROCESSES:
            return ActionResult(
                handled=True,
                success=False,
                action_name="close_app",
                message=f"Refused to terminate protected Windows system process '{target}'.",
                risk_level=RiskLevel.MEDIUM,
                approved=False,
            )

        req = ActionRequest(
            action_name="close_app",
            description=f"Terminate running application matching '{target}'",
            risk_level=RiskLevel.MEDIUM,
            target=target,
        )

        def _run() -> ActionResult:
            terminated: list[str] = []
            for proc in psutil.process_iter(["pid", "name"]):
                pname = str(proc.info.get("name") or "")
                plower = pname.lower()
                if plower in _PROTECTED_PROCESSES:
                    continue
                pstem = plower.removesuffix(".exe")
                if any(tok and (tok == pstem or tok in pstem) for tok in match_tokens):
                    proc.terminate()
                    terminated.append(f"{pname} ({proc.info['pid']})")
            if not terminated:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="close_app",
                    message=f"No running application matching '{target}' was found.",
                    risk_level=RiskLevel.MEDIUM,
                )
            return ActionResult(
                handled=True,
                success=True,
                action_name="close_app",
                message=f"Closed {', '.join(terminated)}.",
                risk_level=RiskLevel.MEDIUM,
                data={"terminated": terminated},
            )

        return self._authorize_and_record(req, _run)

    def _find_window(self, title: str) -> Any | None:
        query = title.strip().lower()
        if not query:
            return None
        for win in gw.getAllWindows():
            wtitle = (win.title or "").strip()
            if wtitle and query in wtitle.lower():
                return win
        return None

    def focus_window(self, title: str) -> ActionResult:
        req = ActionRequest(
            action_name="focus_window",
            description=f"Focus window matching '{title}'",
            risk_level=RiskLevel.LOW,
            target=title,
        )

        def _run() -> ActionResult:
            win = self._find_window(title)
            if win is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="focus_window",
                    message=f"No open window matching '{title}' was found.",
                    risk_level=RiskLevel.LOW,
                )
            if getattr(win, "isMinimized", False):
                win.restore()
            win.activate()
            return ActionResult(
                handled=True,
                success=True,
                action_name="focus_window",
                message=f"Focused window '{win.title}'.",
                risk_level=RiskLevel.LOW,
                data={"title": win.title},
            )

        return self._authorize_and_record(req, _run)

    def minimize_window(self, title: str) -> ActionResult:
        req = ActionRequest(
            action_name="minimize_window",
            description=f"Minimize window matching '{title}'",
            risk_level=RiskLevel.LOW,
            target=title,
        )

        def _run() -> ActionResult:
            win = self._find_window(title)
            if win is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="minimize_window",
                    message=f"No open window matching '{title}' was found.",
                    risk_level=RiskLevel.LOW,
                )
            win.minimize()
            return ActionResult(
                handled=True,
                success=True,
                action_name="minimize_window",
                message=f"Minimized '{win.title}'.",
                risk_level=RiskLevel.LOW,
                data={"title": win.title},
            )

        return self._authorize_and_record(req, _run)

    def maximize_window(self, title: str) -> ActionResult:
        req = ActionRequest(
            action_name="maximize_window",
            description=f"Maximize window matching '{title}'",
            risk_level=RiskLevel.LOW,
            target=title,
        )

        def _run() -> ActionResult:
            win = self._find_window(title)
            if win is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="maximize_window",
                    message=f"No open window matching '{title}' was found.",
                    risk_level=RiskLevel.LOW,
                )
            win.maximize()
            return ActionResult(
                handled=True,
                success=True,
                action_name="maximize_window",
                message=f"Maximized '{win.title}'.",
                risk_level=RiskLevel.LOW,
                data={"title": win.title},
            )

        return self._authorize_and_record(req, _run)

    def type_text(self, text: str, press_enter: bool = False) -> ActionResult:
        req = ActionRequest(
            action_name="type_text",
            description=f"Type text into active window ({len(text)} chars)",
            risk_level=RiskLevel.MEDIUM,
            target="active_window",
        )

        def _run() -> ActionResult:
            if text.isascii():
                pyautogui.write(text, interval=0.012)
            else:
                pyperclip.copy(text)
                pyautogui.hotkey("ctrl", "v")
            if press_enter:
                pyautogui.press("enter")
            return ActionResult(
                handled=True,
                success=True,
                action_name="type_text",
                message="Typed text into active window.",
                risk_level=RiskLevel.MEDIUM,
            )

        return self._authorize_and_record(req, _run)

    def press_hotkey(self, keys: list[str] | str) -> ActionResult:
        if isinstance(keys, str):
            parsed = [k.strip().lower() for k in re.split(r"[+\s,]+", keys) if k.strip()]
        else:
            parsed = [str(k).strip().lower() for k in keys if str(k).strip()]

        if not parsed:
            return ActionResult(
                handled=True,
                success=False,
                action_name="press_hotkey",
                message="No hotkey keys were provided.",
                risk_level=RiskLevel.MEDIUM,
            )

        combo = "+".join(parsed)
        req = ActionRequest(
            action_name="press_hotkey",
            description=f"Send keyboard shortcut: {combo}",
            risk_level=RiskLevel.MEDIUM,
            target=combo,
        )

        def _run() -> ActionResult:
            pyautogui.hotkey(*parsed)
            return ActionResult(
                handled=True,
                success=True,
                action_name="press_hotkey",
                message=f"Pressed hotkey {combo}.",
                risk_level=RiskLevel.MEDIUM,
                data={"keys": parsed},
            )

        return self._authorize_and_record(req, _run)

    def read_clipboard(self) -> ActionResult:
        req = ActionRequest(
            action_name="read_clipboard",
            description="Read current Windows clipboard text",
            risk_level=RiskLevel.LOW,
            target="clipboard",
        )

        def _run() -> ActionResult:
            content = str(pyperclip.paste() or "")
            preview = content[:2000]
            if not content:
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="read_clipboard",
                    message="Clipboard is currently empty.",
                    risk_level=RiskLevel.LOW,
                    data={"text": ""},
                )
            return ActionResult(
                handled=True,
                success=True,
                action_name="read_clipboard",
                message=f"Clipboard contents:\n{preview}",
                risk_level=RiskLevel.LOW,
                data={"text": preview, "truncated": len(content) > 2000},
            )

        return self._authorize_and_record(req, _run)

    def write_clipboard(self, text: str) -> ActionResult:
        req = ActionRequest(
            action_name="write_clipboard",
            description="Copy text to Windows clipboard",
            risk_level=RiskLevel.LOW,
            target="clipboard",
        )

        def _run() -> ActionResult:
            pyperclip.copy(text)
            return ActionResult(
                handled=True,
                success=True,
                action_name="write_clipboard",
                message="Copied text to Windows clipboard.",
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run)

    def list_files(self, path_str: str = "") -> ActionResult:
        target = self._resolve_path(path_str or ".")
        req = ActionRequest(
            action_name="list_files",
            description=f"List directory entries at {target}",
            risk_level=RiskLevel.LOW,
            target=str(target),
        )

        def _run() -> ActionResult:
            if not target.exists() or not target.is_dir():
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="list_files",
                    message=f"Directory not found: {target}",
                    risk_level=RiskLevel.LOW,
                )
            entries: list[str] = []
            for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:50]:
                if item.is_dir():
                    entries.append(f"[DIR]  {item.name}")
                else:
                    entries.append(f"[FILE] {item.name} ({item.stat().st_size} B)")
            listing = "\n".join(entries) if entries else "(empty folder)"
            return ActionResult(
                handled=True,
                success=True,
                action_name="list_files",
                message=f"Contents of {target}:\n{listing}",
                risk_level=RiskLevel.LOW,
                data={"path": str(target), "entries": entries},
            )

        return self._authorize_and_record(req, _run)

    def read_file(self, path_str: str, max_chars: int = 4000) -> ActionResult:
        target = self._resolve_path(path_str)
        req = ActionRequest(
            action_name="read_file",
            description=f"Read text file {target}",
            risk_level=RiskLevel.LOW,
            target=str(target),
        )

        def _run() -> ActionResult:
            if not target.exists() or not target.is_file():
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="read_file",
                    message=f"File not found: {target}",
                    risk_level=RiskLevel.LOW,
                )
            content = target.read_text(encoding="utf-8", errors="replace")
            truncated = len(content) > max_chars
            snippet = content[:max_chars]
            msg = f"File {target}:\n{snippet}" + ("\n...[truncated]" if truncated else "")
            return ActionResult(
                handled=True,
                success=True,
                action_name="read_file",
                message=msg,
                risk_level=RiskLevel.LOW,
                data={"path": str(target), "content": snippet, "truncated": truncated},
            )

        return self._authorize_and_record(req, _run)

    def write_file(self, path_str: str, content: str, append: bool = False) -> ActionResult:
        target = self._resolve_path(path_str)
        mode = "Append to" if append else "Write"
        req = ActionRequest(
            action_name="write_file",
            description=f"{mode} file at {target}",
            risk_level=RiskLevel.MEDIUM,
            target=str(target),
        )

        def _run() -> ActionResult:
            target.parent.mkdir(parents=True, exist_ok=True)
            if append and target.exists():
                with target.open("a", encoding="utf-8") as fh:
                    fh.write(content)
            else:
                target.write_text(content, encoding="utf-8")
            return ActionResult(
                handled=True,
                success=True,
                action_name="write_file",
                message=f"Saved file at {target} ({len(content)} chars).",
                risk_level=RiskLevel.MEDIUM,
                data={"path": str(target)},
            )

        return self._authorize_and_record(req, _run)

    def move_path(self, src_str: str, dst_str: str) -> ActionResult:
        src = self._resolve_path(src_str)
        dst = self._resolve_path(dst_str)
        req = ActionRequest(
            action_name="move_path",
            description=f"Move/rename {src} -> {dst}",
            risk_level=RiskLevel.MEDIUM,
            target=f"{src} -> {dst}",
        )

        def _run() -> ActionResult:
            if not src.exists():
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="move_path",
                    message=f"Source path not found: {src}",
                    risk_level=RiskLevel.MEDIUM,
                )
            dst.parent.mkdir(parents=True, exist_ok=True)
            moved = shutil.move(str(src), str(dst))
            return ActionResult(
                handled=True,
                success=True,
                action_name="move_path",
                message=f"Moved {src} to {moved}.",
                risk_level=RiskLevel.MEDIUM,
                data={"src": str(src), "dst": str(moved)},
            )

        return self._authorize_and_record(req, _run)

    def find_files(self, query: str, root_str: str = "") -> ActionResult:
        root = self._resolve_path(root_str or "home")
        needle = query.strip().lower()
        req = ActionRequest(
            action_name="find_files",
            description=f"Search files matching '{query}' under {root}",
            risk_level=RiskLevel.LOW,
            target=str(root),
        )

        def _run() -> ActionResult:
            if not root.exists():
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="find_files",
                    message=f"Search root does not exist: {root}",
                    risk_level=RiskLevel.LOW,
                )
            skip_dirs = {".git", "node_modules", ".venv", "__pycache__", "appdata"}
            matches: list[str] = []
            base_depth = len(root.parts)
            for dirpath, dirnames, filenames in os.walk(root):
                current = Path(dirpath)
                if len(current.parts) - base_depth >= 4:
                    dirnames[:] = []
                else:
                    dirnames[:] = [d for d in dirnames if d.lower() not in skip_dirs]
                for fname in filenames:
                    if needle in fname.lower():
                        matches.append(str(current / fname))
                        if len(matches) >= 25:
                            break
                if len(matches) >= 25:
                    break
            summary = "\n".join(matches) if matches else f"No files matching '{query}' found under {root}."
            return ActionResult(
                handled=True,
                success=True,
                action_name="find_files",
                message=summary,
                risk_level=RiskLevel.LOW,
                data={"matches": matches},
            )

        return self._authorize_and_record(req, _run)

    def set_brightness(self, percent: int) -> ActionResult:
        clamped = max(0, min(100, int(percent)))
        req = ActionRequest(
            action_name="set_brightness",
            description=f"Set display brightness to {clamped}%",
            risk_level=RiskLevel.LOW,
            target=f"{clamped}%",
        )

        def _run() -> ActionResult:
            cmd = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {clamped})"
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=_NO_WINDOW_FLAGS,
            )
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "WMI brightness control unavailable on this display").strip()
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="set_brightness",
                    message=f"Could not adjust brightness: {err}",
                    risk_level=RiskLevel.LOW,
                )
            return ActionResult(
                handled=True,
                success=True,
                action_name="set_brightness",
                message=f"Display brightness set to {clamped}%.",
                risk_level=RiskLevel.LOW,
                data={"percent": clamped},
            )

        return self._authorize_and_record(req, _run)

    def open_setting(self, section: str) -> ActionResult:
        key = section.strip().lower()
        entry = _SETTING_URIS.get(key)
        if entry is None:
            for k, val in _SETTING_URIS.items():
                if k in key or key in k:
                    entry = val
                    break
        if entry is None:
            entry = ("Windows Settings", "ms-settings:")
        label, uri = entry
        req = ActionRequest(
            action_name="open_setting",
            description=f"Open {label}",
            risk_level=RiskLevel.LOW,
            target=uri,
        )

        def _run() -> ActionResult:
            os.startfile(uri)
            return ActionResult(
                handled=True,
                success=True,
                action_name="open_setting",
                message=f"Opened {label}.",
                risk_level=RiskLevel.LOW,
                data={"label": label, "uri": uri},
            )

        return self._authorize_and_record(req, _run)

    def adjust_volume(
        self,
        direction: Literal["up", "down", "mute"],
        steps: int = 5,
    ) -> ActionResult:
        vk_map = {
            "up": _VK_VOLUME_UP,
            "down": _VK_VOLUME_DOWN,
            "mute": _VK_VOLUME_MUTE,
        }
        req = ActionRequest(
            action_name="adjust_volume",
            description=f"Adjust Windows audio volume: {direction}",
            risk_level=RiskLevel.LOW,
            target=direction,
        )

        def _run() -> ActionResult:
            taps = 1 if direction == "mute" else max(1, steps)
            self._tap_vk(vk_map[direction], times=taps)
            label = "Toggled audio mute." if direction == "mute" else f"Volume {direction} adjusted."
            return ActionResult(
                handled=True,
                success=True,
                action_name="adjust_volume",
                message=label,
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run)

    def media_control(self, command: Literal["play_pause", "next", "previous"]) -> ActionResult:
        vk_map = {
            "play_pause": _VK_MEDIA_PLAY_PAUSE,
            "next": _VK_MEDIA_NEXT_TRACK,
            "previous": _VK_MEDIA_PREV_TRACK,
        }
        req = ActionRequest(
            action_name="media_control",
            description=f"Media playback command: {command}",
            risk_level=RiskLevel.LOW,
            target=command,
        )

        def _run() -> ActionResult:
            self._tap_vk(vk_map[command], times=1)
            return ActionResult(
                handled=True,
                success=True,
                action_name="media_control",
                message=f"Executed media command: {command.replace('_', ' ')}.",
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run)

    def take_screenshot(self) -> ActionResult:
        screenshots_dir = self._data_dir / "screenshots"
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        out_path = screenshots_dir / f"ultron_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        req = ActionRequest(
            action_name="take_screenshot",
            description=f"Capture desktop screenshot to {out_path}",
            risk_level=RiskLevel.LOW,
            target=str(out_path),
        )

        def _run() -> ActionResult:
            try:
                image = ImageGrab.grab()
            except Exception:
                image = pyautogui.screenshot()
            image.save(out_path)
            return ActionResult(
                handled=True,
                success=True,
                action_name="take_screenshot",
                message=f"Screenshot saved to {out_path}.",
                risk_level=RiskLevel.LOW,
                data={"path": str(out_path)},
            )

        return self._authorize_and_record(req, _run)

    def minimize_all(self) -> ActionResult:
        req = ActionRequest(
            action_name="minimize_all",
            description="Minimize all open windows (Show Desktop)",
            risk_level=RiskLevel.LOW,
            target="desktop",
        )

        def _run() -> ActionResult:
            pyautogui.hotkey("win", "d")
            return ActionResult(
                handled=True,
                success=True,
                action_name="minimize_all",
                message="Desktop cleared. All windows minimized.",
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run)

    def get_system_report(self) -> ActionResult:
        req = ActionRequest(
            action_name="get_system_report",
            description="Collect live CPU, RAM, storage, and battery telemetry",
            risk_level=RiskLevel.LOW,
            target="localhost",
        )

        def _run() -> ActionResult:
            snapshot = get_system_snapshot()
            return ActionResult(
                handled=True,
                success=True,
                action_name="get_system_report",
                message=format_telemetry_context(snapshot),
                risk_level=RiskLevel.LOW,
                data=snapshot.model_dump(),
            )

        return self._authorize_and_record(req, _run)

    def create_folder(self, path_str: str) -> ActionResult:
        target = self._resolve_path(path_str)
        req = ActionRequest(
            action_name="create_folder",
            description=f"Create directory at {target}",
            risk_level=RiskLevel.MEDIUM,
            target=str(target),
        )

        def _run() -> ActionResult:
            target.mkdir(parents=True, exist_ok=True)
            return ActionResult(
                handled=True,
                success=True,
                action_name="create_folder",
                message=f"Directory ready at {target}.",
                risk_level=RiskLevel.MEDIUM,
                data={"path": str(target)},
            )

        return self._authorize_and_record(req, _run)

    def lock_screen(self) -> ActionResult:
        req = ActionRequest(
            action_name="lock_screen",
            description="Lock Windows workstation",
            risk_level=RiskLevel.MEDIUM,
            target="workstation",
        )

        def _run() -> ActionResult:
            ctypes.windll.user32.LockWorkStation()
            return ActionResult(
                handled=True,
                success=True,
                action_name="lock_screen",
                message="Workstation locked.",
                risk_level=RiskLevel.MEDIUM,
            )

        return self._authorize_and_record(req, _run)

    def sleep_pc(self) -> ActionResult:
        req = ActionRequest(
            action_name="sleep_pc",
            description="Put this Windows PC into sleep mode.",
            risk_level=RiskLevel.HIGH,
            target="localhost",
        )

        def _run() -> ActionResult:
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return ActionResult(
                handled=True,
                success=True,
                action_name="sleep_pc",
                message="Putting workstation to sleep.",
                risk_level=RiskLevel.HIGH,
            )

        return self._authorize_and_record(req, _run)

    def shutdown_pc(self) -> ActionResult:
        req = ActionRequest(
            action_name="shutdown_pc",
            description="Shut down this Windows PC in 10 seconds.",
            risk_level=RiskLevel.HIGH,
            target="localhost",
        )

        def _run() -> ActionResult:
            subprocess.Popen(["shutdown", "/s", "/t", "10"])
            return ActionResult(
                handled=True,
                success=True,
                action_name="shutdown_pc",
                message="System shutdown initiated (10 seconds).",
                risk_level=RiskLevel.HIGH,
            )

        return self._authorize_and_record(req, _run)

    def restart_pc(self) -> ActionResult:
        req = ActionRequest(
            action_name="restart_pc",
            description="Restart this Windows PC in 10 seconds.",
            risk_level=RiskLevel.HIGH,
            target="localhost",
        )

        def _run() -> ActionResult:
            subprocess.Popen(["shutdown", "/r", "/t", "10"])
            return ActionResult(
                handled=True,
                success=True,
                action_name="restart_pc",
                message="System restart initiated (10 seconds).",
                risk_level=RiskLevel.HIGH,
            )

        return self._authorize_and_record(req, _run)

    def delete_path(self, path_str: str) -> ActionResult:
        target = self._resolve_path(path_str)
        req = ActionRequest(
            action_name="delete_path",
            description=f"Permanently delete target: {target}",
            risk_level=RiskLevel.HIGH,
            target=str(target),
        )

        def _run() -> ActionResult:
            if not target.exists():
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="delete_path",
                    message=f"Target does not exist: {target}",
                    risk_level=RiskLevel.HIGH,
                )
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            return ActionResult(
                handled=True,
                success=True,
                action_name="delete_path",
                message=f"Deleted {target}.",
                risk_level=RiskLevel.HIGH,
            )

        return self._authorize_and_record(req, _run)

    def run_powershell(self, command: str, timeout: int = 30) -> ActionResult:
        cleaned = command.strip()
        if not cleaned:
            return ActionResult(
                handled=True,
                success=False,
                action_name="run_powershell",
                message="Empty PowerShell command.",
                risk_level=RiskLevel.LOW,
            )
        risk = classify_powershell_risk(cleaned)
        req = ActionRequest(
            action_name="run_powershell",
            description=f"Execute PowerShell command: {cleaned}",
            risk_level=risk,
            target=cleaned[:200],
        )

        def _run() -> ActionResult:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cleaned],
                capture_output=True,
                text=True,
                timeout=max(5, int(timeout)),
                creationflags=_NO_WINDOW_FLAGS,
            )
            stdout = (proc.stdout or "").strip()
            stderr = (proc.stderr or "").strip()
            combined = stdout or stderr or "(command completed with no output)"
            return ActionResult(
                handled=True,
                success=proc.returncode == 0,
                action_name="run_powershell",
                message=combined[:3000],
                risk_level=risk,
                data={
                    "returncode": proc.returncode,
                    "stdout": stdout[:3000],
                    "stderr": stderr[:1500],
                },
            )

        return self._authorize_and_record(req, _run)

    def search_pc(self, query: str, max_results: int = 30) -> ActionResult:
        needle = query.strip().lower()
        req = ActionRequest(
            action_name="search_pc",
            description=f"Search entire PC drives for '{query}'",
            risk_level=RiskLevel.LOW,
            target=query,
        )

        def _run() -> ActionResult:
            if not needle:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="search_pc",
                    message="Empty PC search query.",
                    risk_level=RiskLevel.LOW,
                )
            skip_dirs = {
                "windows",
                "$recycle.bin",
                "system volume information",
                "programdata",
                "appdata",
                "node_modules",
                ".git",
                ".venv",
                "__pycache__",
            }
            roots = [Path(p.mountpoint) for p in psutil.disk_partitions(all=False) if p.mountpoint]
            if not roots:
                roots = [Path.home()]
            matches: list[str] = []
            for root in roots:
                if not root.exists():
                    continue
                base_depth = len(root.parts)
                for dirpath, dirnames, filenames in os.walk(root):
                    cur = Path(dirpath)
                    if len(cur.parts) - base_depth >= 5:
                        dirnames[:] = []
                    else:
                        dirnames[:] = [d for d in dirnames if d.lower() not in skip_dirs]
                    for fname in filenames:
                        if needle in fname.lower():
                            matches.append(str(cur / fname))
                            if len(matches) >= max_results:
                                break
                    if len(matches) >= max_results:
                        break
                if len(matches) >= max_results:
                    break
            summary = "\n".join(matches) if matches else f"No files matching '{query}' found across local drives."
            return ActionResult(
                handled=True,
                success=True,
                action_name="search_pc",
                message=summary,
                risk_level=RiskLevel.LOW,
                data={"matches": matches},
            )

        return self._authorize_and_record(req, _run)

    def mouse_move(self, x: int, y: int, duration: float = 0.25) -> ActionResult:
        req = ActionRequest(
            action_name="mouse_move",
            description=f"Move cursor to ({x}, {y})",
            risk_level=RiskLevel.LOW,
            target=f"{x},{y}",
        )

        def _run() -> ActionResult:
            pyautogui.moveTo(int(x), int(y), duration=max(0.0, float(duration)))
            return ActionResult(
                handled=True,
                success=True,
                action_name="mouse_move",
                message=f"Moved mouse to ({x}, {y}).",
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run)

    def mouse_click(
        self,
        x: int | None = None,
        y: int | None = None,
        button: str = "left",
        clicks: int = 1,
    ) -> ActionResult:
        btn = button.lower() if button.lower() in {"left", "right", "middle"} else "left"
        target_label = f"{x},{y}" if (x is not None and y is not None) else "cursor"
        req = ActionRequest(
            action_name="mouse_click",
            description=f"Click {btn} mouse button ({clicks}x) at {target_label}",
            risk_level=RiskLevel.MEDIUM,
            target=target_label,
        )

        def _run() -> ActionResult:
            if x is not None and y is not None:
                pyautogui.click(x=int(x), y=int(y), button=btn, clicks=max(1, int(clicks)))
            else:
                pyautogui.click(button=btn, clicks=max(1, int(clicks)))
            return ActionResult(
                handled=True,
                success=True,
                action_name="mouse_click",
                message=f"Clicked {btn} mouse button at {target_label}.",
                risk_level=RiskLevel.MEDIUM,
            )

        return self._authorize_and_record(req, _run)

    def mouse_scroll(self, clicks: int) -> ActionResult:
        req = ActionRequest(
            action_name="mouse_scroll",
            description=f"Scroll mouse wheel ({clicks})",
            risk_level=RiskLevel.LOW,
            target=str(clicks),
        )

        def _run() -> ActionResult:
            pyautogui.scroll(int(clicks))
            direction = "up" if int(clicks) >= 0 else "down"
            return ActionResult(
                handled=True,
                success=True,
                action_name="mouse_scroll",
                message=f"Scrolled {direction}.",
                risk_level=RiskLevel.LOW,
            )

        return self._authorize_and_record(req, _run)

    def press_key(self, key: str, presses: int = 1) -> ActionResult:
        clean_key = (key or "").strip().lower()
        count = max(1, min(10, int(presses)))
        if not clean_key:
            return ActionResult(
                handled=True,
                success=False,
                action_name="press_key",
                message="No key specified.",
                risk_level=RiskLevel.MEDIUM,
            )
        req = ActionRequest(
            action_name="press_key",
            description=f"Press key '{clean_key}' ({count}x)",
            risk_level=RiskLevel.MEDIUM,
            target=clean_key,
        )

        def _run() -> ActionResult:
            pyautogui.press(clean_key, presses=count)
            return ActionResult(
                handled=True,
                success=True,
                action_name="press_key",
                message=f"Pressed '{clean_key}' ({count}x).",
                risk_level=RiskLevel.MEDIUM,
                data={"key": clean_key, "presses": count},
            )

        return self._authorize_and_record(req, _run)

    def mouse_drag(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration: float = 0.35,
        button: str = "left",
    ) -> ActionResult:
        btn = button.lower() if button.lower() in {"left", "right", "middle"} else "left"
        clamped_dur = max(0.05, min(3.0, float(duration)))
        req = ActionRequest(
            action_name="mouse_drag",
            description=f"Drag {btn} mouse from ({x1},{y1}) to ({x2},{y2})",
            risk_level=RiskLevel.MEDIUM,
            target=f"{x1},{y1}->{x2},{y2}",
        )

        def _run() -> ActionResult:
            pyautogui.moveTo(int(x1), int(y1), duration=0.1)
            pyautogui.dragTo(int(x2), int(y2), duration=clamped_dur, button=btn)
            return ActionResult(
                handled=True,
                success=True,
                action_name="mouse_drag",
                message=f"Dragged {btn} mouse from ({x1},{y1}) to ({x2},{y2}).",
                risk_level=RiskLevel.MEDIUM,
                data={"from": [int(x1), int(y1)], "to": [int(x2), int(y2)]},
            )

        return self._authorize_and_record(req, _run)

    def click_at_percent(
        self,
        x_pct: float,
        y_pct: float,
        button: str = "left",
        clicks: int = 1,
    ) -> ActionResult:
        xp = max(0.0, min(100.0, float(x_pct)))
        yp = max(0.0, min(100.0, float(y_pct)))
        btn = button.lower() if button.lower() in {"left", "right", "middle"} else "left"
        count = max(1, min(3, int(clicks)))
        req = ActionRequest(
            action_name="click_at_percent",
            description=f"Click {btn} ({count}x) at screen ({xp:.1f}%, {yp:.1f}%)",
            risk_level=RiskLevel.MEDIUM,
            target=f"{xp:.1f}%,{yp:.1f}%",
        )

        def _run() -> ActionResult:
            sw, sh = pyautogui.size()
            px = int(round((xp / 100.0) * max(1, int(sw))))
            py = int(round((yp / 100.0) * max(1, int(sh))))
            pyautogui.click(x=px, y=py, button=btn, clicks=count)
            return ActionResult(
                handled=True,
                success=True,
                action_name="click_at_percent",
                message=f"Clicked {btn} at ({xp:.1f}%, {yp:.1f}%) -> ({px}, {py}).",
                risk_level=RiskLevel.MEDIUM,
                data={"x_pct": xp, "y_pct": yp, "x": px, "y": py, "button": btn, "clicks": count},
            )

        return self._authorize_and_record(req, _run)

    def browser_control(self, command: str, url: str = "") -> ActionResult:
        cmd = command.strip().lower().replace(" ", "_")
        req = ActionRequest(
            action_name="browser_control",
            description=f"Browser action '{cmd}'" + (f" -> {url}" if url else ""),
            risk_level=RiskLevel.MEDIUM if cmd in {"navigate", "address", "close_tab"} else RiskLevel.LOW,
            target=url or cmd,
        )

        def _run() -> ActionResult:
            for browser_title in ("Chrome", "Edge", "Firefox", "Brave"):
                win = self._find_window(browser_title)
                if win is not None:
                    try:
                        if getattr(win, "isMinimized", False):
                            win.restore()
                        win.activate()
                    except Exception:
                        pass
                    break

            shortcuts = {
                "new_tab": ("ctrl", "t"),
                "close_tab": ("ctrl", "w"),
                "next_tab": ("ctrl", "tab"),
                "prev_tab": ("ctrl", "shift", "tab"),
                "refresh": ("ctrl", "r"),
                "back": ("alt", "left"),
                "forward": ("alt", "right"),
            }
            if cmd in shortcuts:
                pyautogui.hotkey(*shortcuts[cmd])
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="browser_control",
                    message=f"Executed browser action: {cmd.replace('_', ' ')}.",
                    risk_level=req.risk_level,
                )
            if cmd in {"navigate", "address", "open"} and url.strip():
                target = url.strip()
                if not target.startswith(("http://", "https://")):
                    target = f"https://{target}"
                webbrowser.open(target)
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="browser_control",
                    message=f"Opened {target} in browser.",
                    risk_level=req.risk_level,
                    data={"url": target},
                )
            return ActionResult(
                handled=True,
                success=False,
                action_name="browser_control",
                message=f"Unsupported browser command '{command}'.",
                risk_level=req.risk_level,
            )

        return self._authorize_and_record(req, _run)

    def download_file(self, url: str, dest_str: str = "") -> ActionResult:
        clean_url = url.strip()
        filename = clean_url.split("?")[0].rstrip("/").split("/")[-1] or f"download_{int(time.time())}"
        dest = self._resolve_path(dest_str) if dest_str.strip() else (Path.home() / "Downloads" / filename)
        if dest.is_dir():
            dest = dest / filename

        req = ActionRequest(
            action_name="download_file",
            description=f"Download {clean_url} -> {dest}",
            risk_level=RiskLevel.MEDIUM,
            target=str(dest),
        )

        def _run() -> ActionResult:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                with client.stream("GET", clean_url) as resp:
                    resp.raise_for_status()
                    with dest.open("wb") as fh:
                        for chunk in resp.iter_bytes():
                            fh.write(chunk)
            size_kb = round(dest.stat().st_size / 1024, 1)
            return ActionResult(
                handled=True,
                success=True,
                action_name="download_file",
                message=f"Downloaded {filename} ({size_kb} KB) to {dest}.",
                risk_level=RiskLevel.MEDIUM,
                data={"path": str(dest), "size_kb": size_kb},
            )

        return self._authorize_and_record(req, _run)

    def read_document(self, path_str: str, max_chars: int = 8000) -> ActionResult:
        target = self._resolve_path(path_str)
        req = ActionRequest(
            action_name="read_document",
            description=f"Extract text from document {target}",
            risk_level=RiskLevel.LOW,
            target=str(target),
        )

        def _run() -> ActionResult:
            text = read_document_text(target, max_chars=max_chars)
            return ActionResult(
                handled=True,
                success=True,
                action_name="read_document",
                message=f"Document {target.name}:\n{text}",
                risk_level=RiskLevel.LOW,
                data={"path": str(target), "content": text},
            )

        return self._authorize_and_record(req, _run)

    def create_presentation(
        self,
        out_path_str: str,
        title: str,
        slides: list[dict[str, Any]] | str,
    ) -> ActionResult:
        raw_path = out_path_str.strip()
        if not raw_path:
            safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", title.strip() or "ultron_deck")[:40]
            target = Path.home() / "Documents" / f"{safe_slug}.pptx"
        else:
            target = self._resolve_path(raw_path)
            if target.suffix.lower() != ".pptx":
                target = target.with_suffix(".pptx")

        req = ActionRequest(
            action_name="create_presentation",
            description=f"Create PowerPoint presentation at {target}",
            risk_level=RiskLevel.MEDIUM,
            target=str(target),
        )

        def _run() -> ActionResult:
            created = create_presentation_pptx(target, title=title, slides=slides)
            return ActionResult(
                handled=True,
                success=True,
                action_name="create_presentation",
                message=f"Created presentation '{title}' at {created}.",
                risk_level=RiskLevel.MEDIUM,
                data={"path": str(created)},
            )

        return self._authorize_and_record(req, _run)

    def capture_screen_bytes(self) -> tuple[bytes, Path]:
        screenshots_dir = self._data_dir / "screenshots"
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        out_path = screenshots_dir / f"ultron_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        try:
            image = ImageGrab.grab()
        except Exception:
            image = pyautogui.screenshot()
        image.save(out_path)
        return out_path.read_bytes(), out_path

    def control_remote_system(
        self,
        node_name: str,
        command: str,
        action: str = "run_powershell",
    ) -> ActionResult:
        req = ActionRequest(
            action_name="control_remote_system",
            description=f"Execute '{action}: {command}' on remote system '{node_name}'",
            risk_level=RiskLevel.HIGH,
            target=f"{node_name}:{command[:100]}",
        )

        def _run() -> ActionResult:
            outcome = self._node_manager.execute_on_node(node_name, command=command, action=action)
            return ActionResult(
                handled=True,
                success=bool(outcome.get("success")),
                action_name="control_remote_system",
                message=str(outcome.get("message", "No output from remote host.")),
                risk_level=RiskLevel.HIGH,
                data=outcome,
            )

        return self._authorize_and_record(req, _run)
