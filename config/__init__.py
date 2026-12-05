"""ULTRON Configuration Package."""

from config.persona import (
    PERSONALITIES,
    ULTRON_SYSTEM_PROMPT,
    build_greeting,
    get_personality,
    list_personalities,
    match_personality_switch_command,
)
from config.settings import UltronSettings, get_settings, settings

__all__ = [
    "PERSONALITIES",
    "ULTRON_SYSTEM_PROMPT",
    "UltronSettings",
    "build_greeting",
    "get_personality",
    "get_settings",
    "list_personalities",
    "match_personality_switch_command",
    "settings",
]
