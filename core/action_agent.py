"""Autonomous LLM tool-execution bridge for ULTRON across Gemini and Ollama."""

from __future__ import annotations

from collections.abc import Callable
import json
import logging
import re
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from automation.windows_control import ActionResult, WindowsController
from core.rnd_engine import calculate_circuit, calculate_mechanics, run_simulation, search_arxiv
from core.security import RiskLevel
from core.web_research import fetch_url_text, research_topic

if TYPE_CHECKING:
    from core.autonomous_tasks import AutonomousManager
    from core.brain import UltronBrain
    from core.google_workspace import GoogleWorkspaceService

_log = logging.getLogger("ultron.action_agent")

_OPEN_TAG_RE = r"[\[【]\s*ULTRON_ACTION\s*[\]】]"
_CLOSE_TAG_RE = r"[\[【]\s*/\s*ULTRON_ACTION\s*[\]】]"
_ACTION_TAG_RE = re.compile(
    rf"{_OPEN_TAG_RE}\s*(.*?)\s*{_CLOSE_TAG_RE}",
    re.DOTALL | re.IGNORECASE,
)
_UNCLOSED_ACTION_TAG_RE = re.compile(
    rf"{_OPEN_TAG_RE}.*$",
    re.DOTALL | re.IGNORECASE,
)
_STRAY_ACTION_TAG_RE = re.compile(
    rf"(?:{_OPEN_TAG_RE}|{_CLOSE_TAG_RE})",
    re.IGNORECASE,
)


def strip_action_markup(text: str) -> str:
    """Remove all [ULTRON_ACTION] / 【ULTRON_ACTION】 tool tags before showing or speaking."""
    cleaned = _ACTION_TAG_RE.sub("", text or "")
    cleaned = _UNCLOSED_ACTION_TAG_RE.sub("", cleaned)
    cleaned = _STRAY_ACTION_TAG_RE.sub("", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()

_INSPECTION_TOOLS: frozenset[str] = frozenset(
    {
        "run_powershell",
        "read_file",
        "read_document",
        "list_files",
        "find_files",
        "search_pc",
        "list_running_apps",
        "read_clipboard",
        "get_system_report",
        "web_research",
        "fetch_url",
        "analyze_screen",
        "rnd_calculate",
        "rnd_simulate",
        "rnd_arxiv",
        "daily_report",
        "control_remote_system",
        "check_gmail",
        "read_email_titles",
        "check_calendar",
    }
)

TOOLS_SYSTEM_INSTRUCTIONS = """
Live Windows 11 & JARVIS System Control Tools:
You have FULL real control over Shannu's Windows 11 PC, documents, browser, screen vision, R&D simulations, holographic lab, remote nodes, and autonomous scheduler via SecurityGate-protected actions.
Think and understand intent like ChatGPT / Gemini, then act on Windows whenever helpful:
- Understand Shannu's real goal even with casual phrasing, typos, or multi-step requests (e.g. "open chrome and start doing code tantra" -> open https://www.codetantra.com directly in Chrome via open_url with browser="chrome", wait ~2.5s, and optionally analyze_screen to inspect what loaded so you can help right away!).
- For pure conversation, coding help, explanations, or brainstorming that do not need PC actions, answer naturally like ChatGPT/Gemini with zero tags.
- For action or hybrid requests, emit one or more action tags in order using this exact format:
[ULTRON_ACTION]{"tool": "<tool_name>", "args": {<json_args>}}[/ULTRON_ACTION]
- You may chain multiple tags in sequence (e.g. open_url -> wait -> analyze_screen, or open_app -> wait -> type_text). Add "continue": true at the top level of an action JSON if you want to observe its result before choosing your next step.
- If a tool fails (e.g., open_app cannot find a web platform installed locally), self-correct automatically on your next step by pivoting to open_url or web_search.

Available tools:
- open_app: {"app_key": "<any installed Windows app, Start Menu shortcut, or Store app>"}
- close_app: {"app_name": "<app or process name>"}
- list_running_apps: {}
- focus_window: {"title": "<window title substring>"}
- minimize_window: {"title": "<window title substring>"}
- maximize_window: {"title": "<window title substring>"}
- open_folder: {"folder_key": "<desktop|downloads|documents|pictures|ultron|full path>"}
- open_url: {"url": "<https://...>", "browser": "<optional: chrome|edge|firefox|brave>"}
- web_search: {"query": "<search query>", "browser": "<optional: chrome|edge|firefox|brave>"}
- wait: {"seconds": 2.0}
- play_yt_music: {"query": "<song, artist, playlist, 'liked songs', or '' for Shannu's signed-in https://music.youtube.com/ account>"}
- web_research: {"query": "<topic to research live on Wikipedia/DDG>"}
- fetch_url: {"url": "<https://...>"}
- browser_control: {"command": "new_tab|close_tab|next_tab|prev_tab|refresh|back|forward|navigate", "url": "<optional>"}
- download_file: {"url": "<https://...>", "dest_str": "<optional path>"}
- list_files: {"path_str": "<path or alias like desktop/downloads>"}
- read_file: {"path_str": "<file path>"}
- read_document: {"path_str": "<pdf, docx, pptx, txt path>"}
- write_file: {"path_str": "<file path>", "content": "<text>", "append": false}
- create_folder: {"path_str": "<folder path>"}
- create_presentation: {"out_path_str": "<file path>", "title": "<deck title>", "slides": [{"title": "...", "bullets": ["..."]}]}
- move_path: {"src_str": "<source path>", "dst_str": "<destination path>"}
- delete_path: {"path_str": "<path to delete>"}
- find_files: {"query": "<filename substring>", "root_str": "<optional root or home>"}
- search_pc: {"query": "<filename substring across entire PC drives>"}
- type_text: {"text": "<text to type>", "press_enter": false}
- press_key: {"key": "<enter|tab|escape|space|up|down|left|right|f5|...>", "presses": 1}
- press_hotkey: {"keys": "ctrl+c"}
- mouse_move: {"x": 500, "y": 400}
- mouse_click: {"x": 500, "y": 400, "button": "left", "clicks": 1}
- click_at_percent: {"x_pct": 50.0, "y_pct": 50.0, "button": "left", "clicks": 1}
- mouse_drag: {"x1": 200, "y1": 200, "x2": 500, "y2": 400, "duration": 0.35, "button": "left"}
- mouse_scroll: {"clicks": -400}
- read_clipboard: {}
- write_clipboard: {"text": "<text>"}
- adjust_volume: {"direction": "up|down|mute", "steps": 5}
- media_control: {"command": "play_pause|next|previous"}
- set_brightness: {"percent": 70}
- open_setting: {"section": "<wifi|bluetooth|display|sound|battery|storage|apps|updates|privacy|network|personalization|system>"}
- take_screenshot: {}
- analyze_screen: {"question": "<what to inspect or answer about what is currently on Shannu's screen>"}
- minimize_all: {}
- lock_screen: {}
- sleep_pc: {}
- restart_pc: {}
- shutdown_pc: {}
- get_system_report: {}
- run_powershell: {"command": "<PowerShell command or script for any advanced Windows operation>"}
- control_remote_system: {"node_name": "<registered node>", "command": "<command>", "action": "run_powershell"}
- schedule_task: {"title": "<reminder or task>", "delay_minutes": 10, "command": "<optional action/prompt>", "interval_minutes": null}
- daily_report: {}
- rnd_calculate: {"domain": "circuit|mechanics", "formula": "<ohms_law|rc_filter|rlc_resonance|voltage_divider|led_resistor|cantilever_beam|torque_power|heatsink|orbital_velocity>", "params": {}}
- rnd_simulate: {"kind": "<damped_oscillator|rlc_step|thermal_cooling|projectile>", "params": {}}
- rnd_arxiv: {"query": "<scientific or engineering paper query>"}
- holo_control: {"model": "reactor|helix|lattice|chassis|pcb", "action": "rotate|zoom_in|zoom_out|reset|switch"}
- check_gmail: {"limit": 5}
- read_email_titles: {"limit": 6}
- check_calendar: {"hours_ahead": 24}

Rules:
1. For plain conversation or questions not requiring tools, respond normally with zero tags.
2. When executing actions, keep your spoken/displayed line crisp, loyal, and natural (JARVIS-style), and place [ULTRON_ACTION]...[/ULTRON_ACTION] block(s) at the end.
3. Never say you cannot access Windows, PDFs, presentations, screen vision, research, R&D math, or scheduling when a tool above can do it. Never fake results before running tools.
""".strip()

FEW_SHOT_TUTOR_EXAMPLES = """
High-Precision Execution Examples (Follow These Exact Patterns):
1) Multi-step web workflow ("open chrome and start doing code tantra"):
   Opening CodeTantra in Chrome now, Shannu — give me a second to inspect what's loaded.
   [ULTRON_ACTION]{"tool": "open_url", "args": {"url": "https://www.codetantra.com", "browser": "chrome"}}[/ULTRON_ACTION]
   [ULTRON_ACTION]{"tool": "wait", "args": {"seconds": 2.5}, "continue": true}[/ULTRON_ACTION]
2) Music ("play a song" or "play Starboy on yt music"):
   On it, Shannu — firing up YouTube Music.
   [ULTRON_ACTION]{"tool": "play_yt_music", "args": {"query": "Starboy"}}[/ULTRON_ACTION]
   (Never roleplay singing lyrics instead of calling play_yt_music.)
3) Gmail / Calendar ("any events today?" or "how many unread emails?"):
   Let me check your live schedule, Shannu.
   [ULTRON_ACTION]{"tool": "check_calendar", "args": {"hours_ahead": 24}}[/ULTRON_ACTION]
   (Never invent fake events or emails before checking the tool.)
4) Technical explanation ("explain RAG"):
   Answer directly with real technical accuracy (e.g., RAG = Retrieval-Augmented Generation, fetching relevant context chunks before LLM generation) and ZERO [ULTRON_ACTION] tags.
""".strip()

_PLACEHOLDER_VAL_RE = re.compile(r"^\s*<[^<>]{2,60}>\s*$")


def _has_placeholder_arg(value: Any) -> str | None:
    """Recursively detect unreplaced template placeholder strings like '<reminder title>'."""
    if isinstance(value, str):
        if _PLACEHOLDER_VAL_RE.match(value):
            return value.strip()
        return None
    if isinstance(value, dict):
        for v in value.values():
            found = _has_placeholder_arg(v)
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _has_placeholder_arg(item)
            if found:
                return found
    return None


_KNOWN_WEB_PLATFORMS: dict[str, str] = {
    "code tantra": "https://www.codetantra.com",
    "codetantra": "https://www.codetantra.com",
    "leetcode": "https://leetcode.com",
    "hackerrank": "https://www.hackerrank.com",
    "geeksforgeeks": "https://www.geeksforgeeks.org",
    "gfg": "https://www.geeksforgeeks.org",
    "github": "https://github.com",
    "youtube music": "https://music.youtube.com/",
    "yt music": "https://music.youtube.com/",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "gemini": "https://gemini.google.com",
    "claude": "https://claude.ai",
    "linkedin": "https://www.linkedin.com",
    "whatsapp web": "https://web.whatsapp.com",
    "notion": "https://www.notion.so",
    "google colab": "https://colab.research.google.com",
    "colab": "https://colab.research.google.com",
    "stackoverflow": "https://stackoverflow.com",
}

_OFFLINE_BROWSER_GOAL_RE = re.compile(
    r"^\s*(?:please\s+)?(?:open|launch|start|use)\s+(google\s+chrome|chrome|microsoft\s+edge|edge|firefox|brave)\s+(?:and|then)\s+(.+)$",
    re.IGNORECASE,
)

_OFFLINE_GOAL_FILLER_RE = re.compile(
    r"^(?:start\s+doing|start\s+working\s+on|start|begin|do|work\s+on|go\s+to|open|launch|search(?:\s+for)?|look\s+up|find)\s+",
    re.IGNORECASE,
)


class ActionExecutionSummary(BaseModel):
    """Result bundle from parsing and executing LLM-requested actions."""

    clean_text: str
    results: list[ActionResult] = Field(default_factory=list)
    needs_followup: bool = False


class ActionAgent:
    """Parses [ULTRON_ACTION] blocks from LLM replies and executes them safely via ULTRON subsystems."""

    def __init__(
        self,
        controller: WindowsController,
        brain: "UltronBrain | None" = None,
        autonomous_manager: "AutonomousManager | None" = None,
        on_holo_control: Callable[[dict[str, Any]], None] | None = None,
        google_workspace: "GoogleWorkspaceService | None" = None,
    ) -> None:
        self._controller = controller
        self._brain = brain
        self._autonomous_manager = autonomous_manager
        self._on_holo_control = on_holo_control
        self._google_workspace = google_workspace

    @staticmethod
    def _parse_action_body(raw_body: str) -> dict[str, Any] | None:
        body = (raw_body or "").strip()
        if not body:
            return None

        # Strip optional markdown code fences and normalize curly quotes from local models
        body = re.sub(r"^```(?:json)?\s*|\s*```$", "", body, flags=re.IGNORECASE | re.DOTALL).strip()
        body = body.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")

        # Format 1: {"tool": "...", "args": {...}} or {"name": "...", "arguments": {...}}
        if body.startswith("{"):
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    tool = parsed.get("tool") or parsed.get("name") or parsed.get("action")
                    args = parsed.get("args")
                    if args is None:
                        args = parsed.get("arguments")
                    if args is None:
                        args = {
                            k: v
                            for k, v in parsed.items()
                            if k not in {"tool", "name", "action", "args", "arguments", "continue"}
                        }
                    if tool:
                        out: dict[str, Any] = {
                            "tool": str(tool).strip(),
                            "args": args if isinstance(args, dict) else {},
                        }
                        if parsed.get("continue"):
                            out["continue"] = True
                        return out
            except json.JSONDecodeError:
                pass

        # Format 2: <tool_name> {<json_args>} (e.g. open_app {"app_key": "Airtel Mobile App"})
        head_match = re.match(r"^([A-Za-z0-9_.-]+)(?:\s+(\{.*\}))?$", body, re.DOTALL)
        if head_match:
            tool_name = head_match.group(1).strip()
            json_part = (head_match.group(2) or "").strip()
            args_dict: dict[str, Any] = {}
            cont = False
            if json_part:
                try:
                    loaded = json.loads(json_part)
                    if isinstance(loaded, dict):
                        cont = bool(loaded.get("continue", False))
                        args_dict = loaded
                except json.JSONDecodeError as exc:
                    _log.warning("Ignoring malformed shorthand [ULTRON_ACTION] JSON (%s): %s", exc, body[:120])
                    return None
            out = {"tool": tool_name, "args": args_dict}
            if cont:
                out["continue"] = True
            return out

        _log.warning("Ignoring unrecognized [ULTRON_ACTION] body: %s", body[:120])
        return None

    def extract_actions(self, text: str) -> tuple[str, list[dict[str, Any]]]:
        actions: list[dict[str, Any]] = []
        matched_spans: list[tuple[int, int]] = []
        for match in _ACTION_TAG_RE.finditer(text):
            matched_spans.append((match.start(), match.end()))
            parsed = self._parse_action_body(match.group(1))
            if parsed is not None:
                actions.append(parsed)

        # Also catch an unclosed trailing [ULTRON_ACTION] tag if not already matched
        unclosed = _UNCLOSED_ACTION_TAG_RE.search(text)
        if unclosed and not any(s <= unclosed.start() < e for s, e in matched_spans):
            body = _STRAY_ACTION_TAG_RE.sub("", unclosed.group(0)).strip()
            parsed = self._parse_action_body(body)
            if parsed is not None:
                actions.append(parsed)

        clean_text = strip_action_markup(text)
        return clean_text, actions

    def execute_tool(self, tool_name: str, args: dict[str, Any] | None = None) -> ActionResult:
        name = str(tool_name).strip().lower()
        params = args if isinstance(args, dict) else {}

        bad_placeholder = _has_placeholder_arg(params)
        if bad_placeholder is not None:
            return ActionResult(
                handled=True,
                action_name=name,
                success=False,
                message=(
                    f"Refused template placeholder argument '{bad_placeholder}' for tool '{name}'. "
                    "Ask Shannu for the real value or supply concrete arguments."
                ),
                risk_level=RiskLevel.LOW,
            )

        if name == "open_app":
            return self._controller.open_app(str(params.get("app_key") or params.get("app") or ""))
        if name == "close_app":
            return self._controller.close_app(str(params.get("app_name") or params.get("app") or ""))
        if name == "list_running_apps":
            return self._controller.list_running_apps()
        if name == "focus_window":
            return self._controller.focus_window(str(params.get("title") or ""))
        if name == "minimize_window":
            return self._controller.minimize_window(str(params.get("title") or ""))
        if name == "maximize_window":
            return self._controller.maximize_window(str(params.get("title") or ""))
        if name == "open_folder":
            return self._controller.open_folder(str(params.get("folder_key") or params.get("path") or ""))
        if name == "open_url":
            url = str(params.get("url") or "")
            browser = str(params.get("browser") or "").strip()
            if browser:
                return self._controller.open_url(url, browser=browser)
            return self._controller.open_url(url)
        if name == "web_search":
            query = str(params.get("query") or "")
            browser = str(params.get("browser") or "").strip()
            if browser:
                return self._controller.web_search(query, browser=browser)
            return self._controller.web_search(query)
        if name in {"wait", "sleep"}:
            return self._controller.wait_seconds(float(params.get("seconds", 1.5)))
        if name == "play_yt_music":
            return self._controller.play_yt_music(str(params.get("query") or params.get("song") or ""))
        if name == "browser_control":
            return self._controller.browser_control(str(params.get("command") or ""), str(params.get("url") or ""))
        if name == "download_file":
            return self._controller.download_file(str(params.get("url") or ""), str(params.get("dest_str") or ""))
        if name == "list_files":
            return self._controller.list_files(str(params.get("path_str") or params.get("path") or ""))
        if name == "read_file":
            return self._controller.read_file(str(params.get("path_str") or params.get("path") or ""))
        if name == "read_document":
            return self._controller.read_document(str(params.get("path_str") or params.get("path") or ""))
        if name == "write_file":
            return self._controller.write_file(
                str(params.get("path_str") or params.get("path") or ""),
                str(params.get("content") or ""),
                append=bool(params.get("append", False)),
            )
        if name == "create_folder":
            return self._controller.create_folder(str(params.get("path_str") or params.get("path") or ""))
        if name == "create_presentation":
            return self._controller.create_presentation(
                str(params.get("out_path_str") or params.get("path") or ""),
                str(params.get("title") or "ULTRON Briefing"),
                params.get("slides") or [],
            )
        if name == "move_path":
            return self._controller.move_path(
                str(params.get("src_str") or params.get("src") or ""),
                str(params.get("dst_str") or params.get("dst") or ""),
            )
        if name == "delete_path":
            return self._controller.delete_path(str(params.get("path_str") or params.get("path") or ""))
        if name == "find_files":
            return self._controller.find_files(
                str(params.get("query") or ""),
                str(params.get("root_str") or params.get("root") or ""),
            )
        if name == "search_pc":
            return self._controller.search_pc(str(params.get("query") or ""))
        if name == "type_text":
            return self._controller.type_text(
                str(params.get("text") or ""),
                press_enter=bool(params.get("press_enter", False)),
            )
        if name == "press_key":
            return self._controller.press_key(
                str(params.get("key") or ""),
                presses=int(params.get("presses", 1)),
            )
        if name == "press_hotkey":
            return self._controller.press_hotkey(params.get("keys") or "")
        if name == "mouse_move":
            return self._controller.mouse_move(int(params.get("x", 0)), int(params.get("y", 0)))
        if name == "mouse_click":
            x_val = int(params["x"]) if params.get("x") is not None else None
            y_val = int(params["y"]) if params.get("y") is not None else None
            return self._controller.mouse_click(
                x=x_val,
                y=y_val,
                button=str(params.get("button") or "left"),
                clicks=int(params.get("clicks", 1)),
            )
        if name == "click_at_percent":
            return self._controller.click_at_percent(
                x_pct=float(params.get("x_pct", 50.0)),
                y_pct=float(params.get("y_pct", 50.0)),
                button=str(params.get("button") or "left"),
                clicks=int(params.get("clicks", 1)),
            )
        if name == "mouse_drag":
            return self._controller.mouse_drag(
                x1=int(params.get("x1", 0)),
                y1=int(params.get("y1", 0)),
                x2=int(params.get("x2", 0)),
                y2=int(params.get("y2", 0)),
                duration=float(params.get("duration", 0.35)),
                button=str(params.get("button") or "left"),
            )
        if name == "mouse_scroll":
            return self._controller.mouse_scroll(int(params.get("clicks", -300)))
        if name == "read_clipboard":
            return self._controller.read_clipboard()
        if name == "write_clipboard":
            return self._controller.write_clipboard(str(params.get("text") or ""))
        if name == "adjust_volume":
            direction = str(params.get("direction") or "up").lower()
            if direction not in {"up", "down", "mute"}:
                direction = "up"
            return self._controller.adjust_volume(direction, steps=int(params.get("steps", 5)))  # type: ignore[arg-type]
        if name == "media_control":
            command = str(params.get("command") or "play_pause").lower()
            if command not in {"play_pause", "next", "previous"}:
                command = "play_pause"
            return self._controller.media_control(command)  # type: ignore[arg-type]
        if name == "set_brightness":
            return self._controller.set_brightness(int(params.get("percent", 70)))
        if name == "open_setting":
            return self._controller.open_setting(str(params.get("section") or ""))
        if name == "take_screenshot":
            return self._controller.take_screenshot()
        if name == "minimize_all":
            return self._controller.minimize_all()
        if name == "lock_screen":
            return self._controller.lock_screen()
        if name == "sleep_pc":
            return self._controller.sleep_pc()
        if name == "restart_pc":
            return self._controller.restart_pc()
        if name == "shutdown_pc":
            return self._controller.shutdown_pc()
        if name == "get_system_report":
            return self._controller.get_system_report()
        if name == "run_powershell":
            return self._controller.run_powershell(str(params.get("command") or ""))
        if name == "control_remote_system":
            return self._controller.control_remote_system(
                str(params.get("node_name") or ""),
                str(params.get("command") or ""),
                action=str(params.get("action") or "run_powershell"),
            )

        if name == "web_research":
            data = research_topic(str(params.get("query") or ""))
            return ActionResult(
                handled=True,
                success=bool(data.get("summary")),
                action_name="web_research",
                message=str(data.get("summary") or "No research summary found."),
                risk_level=RiskLevel.LOW,
                data=data,
            )

        if name == "fetch_url":
            try:
                data = fetch_url_text(str(params.get("url") or ""))
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="fetch_url",
                    message=data["text"],
                    risk_level=RiskLevel.LOW,
                    data=data,
                )
            except Exception as exc:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="fetch_url",
                    message=f"Could not fetch URL: {exc}",
                    risk_level=RiskLevel.LOW,
                )

        if name == "analyze_screen":
            if self._brain is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="analyze_screen",
                    message="Vision brain reference unavailable.",
                    risk_level=RiskLevel.LOW,
                )
            try:
                img_bytes, img_path = self._controller.capture_screen_bytes()
                v_resp = self._brain.analyze_image(
                    str(params.get("question") or "Describe what is currently visible on Shannu's screen."),
                    image_bytes=img_bytes,
                )
                return ActionResult(
                    handled=True,
                    success=v_resp.provider != "offline",
                    action_name="analyze_screen",
                    message=v_resp.text,
                    risk_level=RiskLevel.LOW,
                    data={"screenshot": str(img_path), "provider": v_resp.provider},
                )
            except Exception as exc:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="analyze_screen",
                    message=f"Screen analysis failed: {exc}",
                    risk_level=RiskLevel.LOW,
                )

        if name == "schedule_task":
            if self._autonomous_manager is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="schedule_task",
                    message="Autonomous task manager is not attached.",
                    risk_level=RiskLevel.LOW,
                )
            from core.autonomous_tasks import parse_alarm_or_reminder_time

            interval = params.get("interval_minutes")
            time_hint = str(params.get("time") or params.get("at") or "").strip()
            run_at_utc = None
            local_str = ""
            if time_hint:
                parsed_time = parse_alarm_or_reminder_time(f"at {time_hint}" if not time_hint.lower().startswith(("at ", "in ", "for ")) else time_hint)
                if parsed_time is not None:
                    run_at_utc, local_str = parsed_time
            raw_kind = str(params.get("kind") or ("workflow" if params.get("command") else "reminder")).lower()
            kind = raw_kind if raw_kind in {"reminder", "alarm", "workflow"} else "reminder"
            task = self._autonomous_manager.add_task(
                title=str(params.get("title") or "ULTRON Reminder"),
                delay_minutes=float(params.get("delay_minutes", 10)),
                command=str(params.get("command") or ""),
                kind=kind,  # type: ignore[arg-type]
                interval_minutes=int(interval) if interval is not None else None,
                run_at_utc=run_at_utc,
                local_time_str=local_str,
            )
            return ActionResult(
                handled=True,
                success=True,
                action_name="schedule_task",
                message=f"Scheduled '{task.title}' (ID {task.id}).",
                risk_level=RiskLevel.LOW,
                data=task.model_dump(mode="json"),
            )

        if name == "daily_report":
            if self._autonomous_manager is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="daily_report",
                    message="Autonomous task manager is not attached.",
                    risk_level=RiskLevel.LOW,
                )
            report = self._autonomous_manager.generate_daily_report()
            return ActionResult(
                handled=True,
                success=True,
                action_name="daily_report",
                message=report,
                risk_level=RiskLevel.LOW,
            )

        if name == "rnd_calculate":
            domain = str(params.get("domain") or "circuit").lower()
            formula = str(params.get("formula") or "")
            p = params.get("params") or {}
            try:
                res = calculate_mechanics(formula, p) if domain == "mechanics" else calculate_circuit(formula, p)
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="rnd_calculate",
                    message=res["summary"],
                    risk_level=RiskLevel.LOW,
                    data=res,
                )
            except Exception as exc:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="rnd_calculate",
                    message=f"Engineering calculation error: {exc}",
                    risk_level=RiskLevel.LOW,
                )

        if name == "rnd_simulate":
            try:
                res = run_simulation(str(params.get("kind") or "damped_oscillator"), params.get("params") or {})
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="rnd_simulate",
                    message=res["summary"],
                    risk_level=RiskLevel.LOW,
                    data=res,
                )
            except Exception as exc:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="rnd_simulate",
                    message=f"Simulation error: {exc}",
                    risk_level=RiskLevel.LOW,
                )

        if name == "rnd_arxiv":
            try:
                res = search_arxiv(str(params.get("query") or ""))
                papers = res.get("papers", [])
                summary = "\n".join(f"- {p['title']} ({p['published']}) {p['url']}" for p in papers) or "No arXiv papers found."
                return ActionResult(
                    handled=True,
                    success=True,
                    action_name="rnd_arxiv",
                    message=summary,
                    risk_level=RiskLevel.LOW,
                    data=res,
                )
            except Exception as exc:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="rnd_arxiv",
                    message=f"arXiv search error: {exc}",
                    risk_level=RiskLevel.LOW,
                )

        if name == "holo_control":
            if self._on_holo_control is not None:
                self._on_holo_control(params)
            return ActionResult(
                handled=True,
                success=True,
                action_name="holo_control",
                message=f"Updated Holographic Lab ({params}).",
                risk_level=RiskLevel.LOW,
                data=params,
            )

        if name in {"check_gmail", "read_email_titles"}:
            if self._google_workspace is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name=name,
                    message="Google Workspace service is not attached.",
                    risk_level=RiskLevel.LOW,
                )
            limit = int(params.get("limit", 6))
            count, emails, err = self._google_workspace.fetch_unread_emails(limit=limit, force_refresh=True)
            if err:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name=name,
                    message=err,
                    risk_level=RiskLevel.LOW,
                )
            if name == "read_email_titles":
                msg = self._google_workspace.format_email_titles(emails=emails, total_count=count, limit=limit)
            else:
                if count > 0:
                    titles = self._google_workspace.format_email_titles(emails=emails, total_count=count, limit=limit)
                    msg = f"You have {count} new unread email{'s' if count != 1 else ''}.\n{titles}"
                else:
                    msg = "Your Gmail inbox is clear — no unread emails."
            return ActionResult(
                handled=True,
                success=True,
                action_name=name,
                message=msg,
                risk_level=RiskLevel.LOW,
                data={"unread_count": count, "emails": [e.model_dump() for e in emails]},
            )

        if name == "check_calendar":
            if self._google_workspace is None:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="check_calendar",
                    message="Google Workspace service is not attached.",
                    risk_level=RiskLevel.LOW,
                )
            hours_ahead = int(params.get("hours_ahead", 24))
            events, err = self._google_workspace.fetch_calendar_events(hours_ahead=hours_ahead, force_refresh=True)
            if err:
                return ActionResult(
                    handled=True,
                    success=False,
                    action_name="check_calendar",
                    message=err,
                    risk_level=RiskLevel.LOW,
                )
            msg = self._google_workspace.format_calendar_summary(events=events)
            return ActionResult(
                handled=True,
                success=True,
                action_name="check_calendar",
                message=msg,
                risk_level=RiskLevel.LOW,
                data={"events": [e.model_dump() for e in events]},
            )

        return ActionResult(
            handled=True,
            success=False,
            action_name=name or "unknown",
            message=f"Unsupported action tool: '{tool_name}'.",
            risk_level=RiskLevel.LOW,
        )

    def run_response_actions(self, raw_text: str) -> ActionExecutionSummary:
        clean_text, actions = self.extract_actions(raw_text)
        if not actions:
            return ActionExecutionSummary(clean_text=clean_text, results=[], needs_followup=False)

        results: list[ActionResult] = []
        needs_followup = False
        for action in actions:
            tool_name = str(action.get("tool", "")).strip()
            args = action.get("args") or {}
            res = self.execute_tool(tool_name, args)
            results.append(res)
            if (
                (tool_name.lower() in _INSPECTION_TOOLS and res.success)
                or ((not res.success) and res.approved)
                or bool(action.get("continue"))
                or bool(args.get("continue"))
            ):
                needs_followup = True

        return ActionExecutionSummary(
            clean_text=clean_text,
            results=results,
            needs_followup=needs_followup,
        )

    def try_offline_plan(self, user_text: str, router: Any = None) -> list[ActionResult]:
        """Execute common compound or web-goal requests cleanly when Gemini & Ollama are offline."""
        text = (user_text or "").strip()
        if not text:
            return []
        lower = text.lower()

        browser = ""
        for alias in ("google chrome", "chrome", "microsoft edge", "edge", "firefox", "brave"):
            if re.search(rf"\b{re.escape(alias)}\b", lower):
                browser = alias
                break

        for name, url in _KNOWN_WEB_PLATFORMS.items():
            if re.search(rf"\b{re.escape(name)}\b", lower):
                res = (
                    self._controller.open_url(url, browser=browser)
                    if browser
                    else self._controller.open_url(url)
                )
                return [res]

        goal_match = _OFFLINE_BROWSER_GOAL_RE.match(text)
        if goal_match:
            target_browser = goal_match.group(1).strip().lower()
            raw_goal = goal_match.group(2).strip().rstrip(".!?")
            cleaned_goal = _OFFLINE_GOAL_FILLER_RE.sub("", raw_goal).strip() or raw_goal
            if re.match(r"^(?:https?://|[a-z0-9-]+\.[a-z]{2,})", cleaned_goal.lower()):
                return [self._controller.open_url(cleaned_goal, browser=target_browser)]
            return [self._controller.web_search(cleaned_goal, browser=target_browser)]

        if router is not None and re.search(r"\b(?:and|then)\b|;", lower):
            parts = [
                p.strip(" ,.")
                for p in re.split(r"\s*(?:;|\b(?:and|then)\b)\s*", text, flags=re.IGNORECASE)
                if p.strip(" ,.")
            ]
            if len(parts) > 1:
                results: list[ActionResult] = []
                for part in parts[:4]:
                    res = router.try_execute(part)
                    if res is not None:
                        results.append(res)
                if results:
                    return results

        return []

    @staticmethod
    def format_results_for_brain(results: list[ActionResult]) -> str:
        lines: list[str] = []
        for idx, res in enumerate(results, start=1):
            status = "SUCCESS" if res.success else ("DENIED" if not res.approved else "FAILED")
            lines.append(f"{idx}. [{status}] {res.action_name}: {res.message}")
        return "\n".join(lines)

    @staticmethod
    def format_results_for_user(results: list[ActionResult]) -> str:
        lines: list[str] = []
        for res in results:
            if res.success:
                lines.append(res.message)
            elif not res.approved:
                lines.append(f"Blocked: {res.message}")
            else:
                lines.append(f"Couldn't complete that: {res.message}")
        return "\n".join(lines)
