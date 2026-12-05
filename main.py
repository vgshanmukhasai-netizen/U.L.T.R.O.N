"""ULTRON OS v7.0 — Native Windows Background AI, HUD, Voice, Control & CLI Entrypoint."""

import argparse
import importlib.util
import os
import sys

from rich import box
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from automation.command_router import CommandRouter
from automation.windows_control import WindowsController
from config.persona import build_greeting
from config.settings import UltronSettings, get_settings
from core.brain import BrainResponse, ProviderPreference, UltronBrain
from core.events import EventBus, EventType
from core.logger import get_audit_logger, setup_logging
from core.security import ActionRequest, RiskLevel, SecurityGate
from core.system_intel import SystemSnapshot, get_system_snapshot
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

console = Console()


def _prompt_approval(request: ActionRequest) -> bool:
    """Interactive terminal confirmation prompt for MEDIUM/HIGH-risk actions."""
    details = (
        f"[bold red]ACTION:[/bold red] {request.action_name}\n"
        f"[bold red]RISK:[/bold red]   {request.risk_level.value.upper()}\n"
        f"[bold red]TARGET:[/bold red] {request.target or '-'}\n"
        f"[white]{request.description}[/white]"
    )
    console.print(
        Panel(
            details,
            title="[bold bright_red]ULTRON SECURITY GATE // APPROVAL REQUIRED[/bold bright_red]",
            border_style="bright_red",
            box=box.HEAVY,
        )
    )
    return Confirm.ask("[bold red]Authorize execution?[/bold red]", default=False, console=console)


def _render_status_panel(
    brain: UltronBrain,
    snapshot: SystemSnapshot,
    memory_manager: MemoryManager,
    settings: UltronSettings,
) -> None:
    """Render ULTRON OS telemetry, LLM, MongoDB, Voice, and HUD readiness."""
    status = brain.get_status()
    mem_status = memory_manager.get_status()

    grid = Table(box=box.SIMPLE, show_header=False, expand=True, padding=(0, 1))
    grid.add_column("Subsystem", style="bold red", width=22)
    grid.add_column("State", style="white")

    battery_text = (
        f"{snapshot.battery_percent:.0f}% ({'AC' if snapshot.battery_plugged else 'Battery'})"
        if snapshot.battery_percent is not None
        else "AC / Desktop"
    )
    gemini_state = (
        f"[bold green]READY[/bold green] ({status.gemini_model})"
        if status.gemini_configured
        else "[yellow]UNKEYED[/yellow] (set GEMINI_API_KEY in .env)"
    )
    ollama_state = (
        f"[bold green]ONLINE[/bold green] ({status.ollama_model})"
        if status.ollama_reachable
        else f"[yellow]OFFLINE[/yellow] (target: {status.ollama_model})"
    )
    if status.ollama_models:
        ollama_state += f" [dim]| models: {', '.join(status.ollama_models[:4])}[/dim]"

    mongo_state = (
        f"[bold green]ONLINE[/bold green] ({mem_status.database} · {mem_status.facts_count} facts)"
        if mem_status.connected
        else f"[yellow]LOCAL CACHE[/yellow] ({mem_status.facts_count} facts · start mongod for live MongoDB)"
    )

    tts_ready = importlib.util.find_spec("edge_tts") is not None
    stt_ready = (
        importlib.util.find_spec("sounddevice") is not None
        and importlib.util.find_spec("speech_recognition") is not None
    )
    hud_ready = importlib.util.find_spec("PySide6") is not None

    voice_state = (
        f"[bold green]READY[/bold green] (TTS: {settings.ultron_tts_voice} · Wake: '{settings.ultron_wake_word}' · STT: {settings.ultron_stt_language})"
        if (tts_ready and stt_ready)
        else "[yellow]PARTIAL[/yellow]"
    )
    ui_built = (settings.base_dir / "ui" / "dist" / "index.html").exists()
    hud_state = (
        f"[bold green]READY[/bold green] (React UI + WebEngine Tray · Hotkey: {settings.ultron_hotkey.upper()})"
        if (hud_ready and ui_built)
        else (
            f"[bold green]READY[/bold green] (PySide6 HUD + Tray · Hotkey: {settings.ultron_hotkey.upper()})"
            if hud_ready
            else "[yellow]UNAVAILABLE[/yellow]"
        )
    )
    react_state = (
        "[bold green]BUILT[/bold green] (ui/dist)"
        if ui_built
        else "[yellow]NOT BUILT[/yellow] (run npm run build in ui/)"
    )

    grid.add_row("HOST", f"{snapshot.hostname} // {snapshot.os_name} {snapshot.os_release}")
    grid.add_row("CPU LOAD", f"{snapshot.cpu_percent:.1f}% ({snapshot.cpu_cores} logical cores)")
    grid.add_row("MEMORY", f"{snapshot.ram_used_gb:.2f} / {snapshot.ram_total_gb:.2f} GB ({snapshot.ram_percent:.1f}%)")
    grid.add_row("STORAGE", f"{snapshot.disk_free_gb:.1f} / {snapshot.disk_total_gb:.1f} GB free ({snapshot.disk_percent:.1f}% used)")
    grid.add_row("POWER / UPTIME", f"{battery_text}  |  Uptime: {snapshot.uptime_human}")
    grid.add_row("PRIMARY ROUTE", f"[bold bright_red]{status.active_preference.upper()}[/bold bright_red]")
    grid.add_row("GEMINI CLOUD", gemini_state)
    grid.add_row("OLLAMA LOCAL", ollama_state)
    grid.add_row("MONGODB MEMORY", mongo_state)
    grid.add_row("VOICE ENGINE", voice_state)
    grid.add_row("REACT UI", react_state)
    grid.add_row("DESKTOP HUD", hud_state)

    console.print(
        Panel(
            grid,
            title="[bold bright_red]ULTRON OS v7.0 — SYSTEM INTELLIGENCE[/bold bright_red]",
            subtitle="[dim red]NATIVE WINDOWS BACKGROUND AI · HUD · VOICE · MONGODB[/dim red]",
            border_style="red",
            box=box.DOUBLE_EDGE,
        )
    )


def _render_help() -> None:
    table = Table(
        title="[bold bright_red]ULTRON COMMAND INTERFACE[/bold bright_red]",
        box=box.MINIMAL_DOUBLE_HEAD,
        border_style="red",
    )
    table.add_column("Command", style="bold bright_red", no_wrap=True)
    table.add_column("Description", style="white")
    table.add_row("/status", "Display live hardware telemetry, MongoDB, Voice, and AI status")
    table.add_row("/memory", "Show everything ULTRON currently remembers about you")
    table.add_row("/provider <gemini|ollama|auto>", "Switch active AI routing preference")
    table.add_row("/clear", "Clear current short-term conversation memory")
    table.add_row("/security-demo", "Test LOW auto-approval and HIGH interactive SecurityGate")
    table.add_row("/help", "Show this command reference")
    table.add_row("/exit, /quit", "Shut down ULTRON CLI session")
    console.print(table)


def _render_brain_response(response: BrainResponse) -> None:
    tags = [response.provider.upper(), response.model, f"{response.latency_ms}ms"]
    if response.fallback_used:
        tags.append("FALLBACK")
    footer = " · ".join(tags)

    border = "red" if response.provider != "offline" else "yellow"
    title = (
        "[bold bright_red]ULTRON[/bold bright_red]"
        if response.provider != "offline"
        else "[bold yellow]ULTRON // DIAGNOSTIC[/bold yellow]"
    )

    console.print(
        Panel(
            Markdown(response.text),
            title=title,
            subtitle=f"[dim red]{footer}[/dim red]",
            border_style=border,
            box=box.ROUNDED,
            padding=(0, 1),
        )
    )


def _run_security_demo(security_gate: SecurityGate) -> None:
    low_req = ActionRequest(
        action_name="read_system_telemetry",
        description="Read CPU, RAM, and disk utilization metrics.",
        risk_level=RiskLevel.LOW,
        target="localhost",
    )
    low_decision = security_gate.authorize(low_req)
    console.print(
        f"[green]LOW-RISK RESULT:[/green] approved={low_decision.approved} ({low_decision.reason})"
    )

    high_req = ActionRequest(
        action_name="delete_system_directory",
        description="Simulated destructive operation: remove a critical workspace folder.",
        risk_level=RiskLevel.HIGH,
        target="D:\\ultron\\data\\simulated_target",
    )
    high_decision = security_gate.authorize(high_req)
    color = "green" if high_decision.approved else "bright_red"
    console.print(
        f"[{color}]HIGH-RISK RESULT:[/{color}] approved={high_decision.approved} ({high_decision.reason})"
    )


def _handle_slash_command(
    raw_command: str,
    brain: UltronBrain,
    security_gate: SecurityGate,
    memory_manager: MemoryManager,
    settings: UltronSettings,
) -> bool:
    """Process slash commands. Returns False when the session should terminate."""
    parts = raw_command.strip().split()
    cmd = parts[0].lower()

    if cmd in {"/exit", "/quit"}:
        console.print("[bold red]ULTRON standing by.[/bold red]")
        return False

    if cmd == "/help":
        _render_help()
        return True

    if cmd == "/status":
        _render_status_panel(brain, get_system_snapshot(), memory_manager, settings)
        return True

    if cmd == "/memory":
        console.print(
            Panel(
                memory_manager.describe_memories(),
                title="[bold bright_red]ULTRON // OPERATOR MEMORY[/bold bright_red]",
                border_style="red",
            )
        )
        return True

    if cmd == "/clear":
        brain.clear_history()
        console.print("[dim red]Short-term neural context purged.[/dim red]")
        return True

    if cmd == "/security-demo":
        _run_security_demo(security_gate)
        return True

    if cmd == "/provider":
        if len(parts) < 2 or parts[1].lower() not in {"gemini", "ollama", "auto"}:
            console.print("[yellow]Usage: /provider <gemini|ollama|auto>[/yellow]")
            return True
        choice: ProviderPreference = parts[1].lower()  # type: ignore[assignment]
        brain.set_provider(choice)
        console.print(f"[bold red]Routing updated:[/bold red] primary preference -> [white]{choice.upper()}[/white]")
        return True

    console.print(f"[yellow]Unknown command '{cmd}'. Type /help for available commands.[/yellow]")
    return True


def build_runtime(
    settings: UltronSettings | None = None,
    provider_override: ProviderPreference | None = None,
) -> tuple[UltronSettings, EventBus, SecurityGate, UltronBrain, MemoryManager, CommandRouter]:
    """Initialize logging, event bus, MongoDB memory, security gate, Windows control, and AI brain."""
    active_settings = settings or get_settings()
    logger = setup_logging(active_settings.logs_dir, active_settings.ultron_log_level)
    audit_logger = get_audit_logger(active_settings.logs_dir)

    event_bus = EventBus()
    event_bus.emit(
        EventType.SYSTEM_STATUS,
        "main",
        {"status": "online", "mode": active_settings.ultron_mode},
    )

    memory_store = MongoMemoryStore(
        uri=active_settings.mongodb_uri,
        db_name=active_settings.mongodb_db_name,
        fallback_path=active_settings.data_dir / "memory_fallback.json",
    )
    memory_manager = MemoryManager(store=memory_store, event_bus=event_bus)

    security_gate = SecurityGate(
        event_bus=event_bus,
        approval_handler=_prompt_approval,
        require_medium_approval=active_settings.require_approval_for_medium,
        require_high_approval=active_settings.require_approval_for_high,
        audit_logger=audit_logger,
    )

    brain = UltronBrain(
        settings=active_settings,
        event_bus=event_bus,
        memory_manager=memory_manager,
    )
    if provider_override is not None:
        brain.set_provider(provider_override)

    controller = WindowsController(
        security_gate=security_gate,
        data_dir=active_settings.data_dir,
        memory_manager=memory_manager,
        event_bus=event_bus,
    )
    router = CommandRouter(controller=controller, memory_manager=memory_manager)

    logger.info(
        "ULTRON runtime initialized (mode=%s, provider=%s, memory=%s)",
        active_settings.ultron_mode,
        brain.active_preference,
        memory_manager.get_status().backend,
    )
    return active_settings, event_bus, security_gate, brain, memory_manager, router


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ULTRON OS v7.0 — Native Windows AI Assistant")
    parser.add_argument(
        "--mode",
        choices=["hud", "background", "legacy-hud", "cli"],
        default="hud",
        help="Launch mode: 'hud' (React Command Center + tray), 'background' (tray only), 'legacy-hud', or 'cli'.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print live ULTRON system intelligence, MongoDB, Voice, and HUD status and exit.",
    )
    parser.add_argument(
        "--provider",
        choices=["gemini", "ollama", "auto"],
        default=None,
        help="Override primary LLM backend for this session.",
    )
    return parser.parse_args(argv)


def _install_crash_hook(settings: UltronSettings) -> None:
    """Ensure unhandled exceptions under pythonw.exe are logged to ultron.log."""
    logger = setup_logging(settings.logs_dir, settings.ultron_log_level)

    def _excepthook(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Unhandled exception in ULTRON", exc_info=(exc_type, exc_value, exc_tb))
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    active_settings = get_settings()
    _install_crash_hook(active_settings)

    if not args.status and args.mode == "legacy-hud":
        from interface.hud import run_hud_app

        return run_hud_app(
            settings=active_settings,
            start_hidden=False,
            provider_override=args.provider,
        )

    if not args.status and args.mode in {"hud", "background"}:
        ui_index = active_settings.base_dir / "ui" / "dist" / "index.html"
        if ui_index.exists():
            from interface.desktop_shell import run_desktop_app

            return run_desktop_app(
                settings=active_settings,
                start_hidden=(args.mode == "background"),
                provider_override=args.provider,
            )

        from interface.hud import run_hud_app

        return run_hud_app(
            settings=active_settings,
            start_hidden=(args.mode == "background"),
            provider_override=args.provider,
        )

    active_settings, _event_bus, security_gate, brain, memory_manager, router = build_runtime(
        settings=active_settings,
        provider_override=args.provider,
    )

    if args.status:
        snapshot = get_system_snapshot()
        _render_status_panel(brain, snapshot, memory_manager, active_settings)
        return 0

    snapshot = get_system_snapshot()
    _render_status_panel(brain, snapshot, memory_manager, active_settings)

    profile = memory_manager.get_profile()
    greeting = Text(build_greeting(profile.operator_name), style="bold bright_red")
    console.print(greeting)
    console.print("[dim]Type a message, or /help for commands.[/dim]\n")

    while True:
        try:
            user_input = Prompt.ask("[bold red]YOU[/bold red]", console=console).strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[bold red]ULTRON standing by.[/bold red]")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            if not _handle_slash_command(user_input, brain, security_gate, memory_manager, active_settings):
                break
            continue

        memory_manager.extract_and_store(user_input)
        action_result = router.try_execute(user_input)
        if action_result is not None:
            console.print(
                Panel(
                    action_result.message,
                    title=f"[bold bright_red]ULTRON // {action_result.action_name.upper()}[/bold bright_red]",
                    border_style="red" if action_result.success else "yellow",
                    box=box.ROUNDED,
                )
            )
            continue

        with console.status("[bold red]ULTRON processing...[/bold red]", spinner="dots", spinner_style="red"):
            response = brain.think(user_input, include_telemetry=True)
        _render_brain_response(response)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
