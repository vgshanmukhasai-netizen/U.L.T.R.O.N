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

_log = logging.getLogger("ultron.action_agent")

_ACTION_TAG_RE = re.compile(r"\[ULTRON_ACTION\]\s*(\{.*?\})\s*\[/ULTRON_ACTION\]", re.DOTALL | re.IGNORECASE)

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
    }
)

TOOLS_SYSTEM_INSTRUCTIONS = """
Live Windows 11 & JARVIS System Control Tools:
You have FULL real control over Shannu's Windows 11 PC, documents, browser, screen vision, R&D simulations, holographic lab, remote nodes, and autonomous scheduler via SecurityGate-protected actions.
Whenever Shannu asks you to perform an action, inspect his system/screen, research online, calculate/simulate engineering designs, schedule reminders, or run commands, emit one or more action tags in this exact format:
[ULTRON_ACTION]{"tool": "<tool_name>", "args": {<json_args>}}[/ULTRON_ACTION]

Available tools:
- open_app: {"app_key": "<any installed Windows app, Start Menu shortcut, or Store app>"}
- close_app: {"app_name": "<app or process name>"}
- list_running_apps: {}
- focus_window: {"title": "<window title substring>"}
- minimize_window: {"title": "<window title substring>"}
- maximize_window: {"title": "<window title substring>"}
- open_folder: {"folder_key": "<desktop|downloads|documents|pictures|ultron|full path>"}
- open_url: {"url": "<https://...>"}
- web_search: {"query": "<search query>"}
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
- press_hotkey: {"keys": "ctrl+c"}
- mouse_move: {"x": 500, "y": 400}
- mouse_click: {"x": 500, "y": 400, "button": "left", "clicks": 1}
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

Rules:
1. For plain conversation or questions not requiring tools, respond normally with zero tags.
2. When executing actions, keep your spoken/displayed line crisp, loyal, and natural (JARVIS-style), and place [ULTRON_ACTION]...[/ULTRON_ACTION] block(s) at the end.
3. Never say you cannot access Windows, PDFs, presentations, screen vision, research, R&D math, or scheduling when a tool above can do it. Never fake results before running tools.
""".strip()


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
    ) -> None:
        self._controller = controller
        self._brain = brain
        self._autonomous_manager = autonomous_manager
        self._on_holo_control = on_holo_control

    def extract_actions(self, text: str) -> tuple[str, list[dict[str, Any]]]:
        actions: list[dict[str, Any]] = []
        for match in _ACTION_TAG_RE.finditer(text):
            raw_json = match.group(1).strip()
            try:
                parsed = json.loads(raw_json)
                if isinstance(parsed, dict) and parsed.get("tool"):
                    actions.append(parsed)
            except json.JSONDecodeError as exc:
                _log.warning("Ignoring malformed [ULTRON_ACTION] JSON (%s): %s", exc, raw_json[:120])

        clean_text = _ACTION_TAG_RE.sub("", text).strip()
        clean_text = re.sub(r"\n{3,}", "\n\n", clean_text).strip()
        return clean_text, actions

    def execute_tool(self, tool_name: str, args: dict[str, Any] | None = None) -> ActionResult:
        name = str(tool_name).strip().lower()
        params = args if isinstance(args, dict) else {}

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
            return self._controller.open_url(str(params.get("url") or ""))
        if name == "web_search":
            return self._controller.web_search(str(params.get("query") or ""))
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
            interval = params.get("interval_minutes")
            task = self._autonomous_manager.add_task(
                title=str(params.get("title") or "ULTRON Reminder"),
                delay_minutes=float(params.get("delay_minutes", 10)),
                command=str(params.get("command") or ""),
                kind="workflow" if params.get("command") else "reminder",
                interval_minutes=int(interval) if interval is not None else None,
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
            if tool_name.lower() in _INSPECTION_TOOLS and res.success:
                needs_followup = True

        return ActionExecutionSummary(
            clean_text=clean_text,
            results=results,
            needs_followup=needs_followup,
        )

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
            prefix = "Done" if res.success else ("Blocked" if not res.approved else "Issue")
            lines.append(f"{prefix} ({res.action_name}): {res.message}")
        return "\n".join(lines)
