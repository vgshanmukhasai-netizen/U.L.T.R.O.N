"""ULTRON Windows Automation & Intent Routing Module."""

from automation.command_router import CommandRouter, strip_wake_prefix
from automation.windows_control import ActionResult, WindowsController

__all__ = [
    "ActionResult",
    "CommandRouter",
    "WindowsController",
    "strip_wake_prefix",
]
