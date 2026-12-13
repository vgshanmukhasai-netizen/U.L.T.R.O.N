"""Centralized Pydantic settings loader for ULTRON."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = BASE_DIR / "logs"
DATA_DIR = BASE_DIR / "data"


class UltronSettings(BaseSettings):
    """Runtime configuration loaded from `.env` and environment variables."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: float = 60.0

    ultron_primary_provider: Literal["gemini", "ollama", "auto"] = "gemini"
    ultron_mode: Literal["hybrid", "hud", "legacy-hud", "cli", "background"] = "hybrid"
    ultron_log_level: str = "INFO"
    ultron_user_name: str = "Shannu"

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "ultron_os"

    ultron_voice_enabled: bool = True
    ultron_tts_voice: str = "en-US-ChristopherNeural"
    ultron_tts_rate: str = "-4%"
    ultron_tts_pitch: str = "-7Hz"
    ultron_wake_word: str = "hey ultron"
    ultron_wake_enabled: bool = True
    ultron_stt_language: str = "en-IN"
    ultron_hotkey: str = "ctrl+alt+u"
    ultron_api_port: int = 8765
    ultron_idle_sleep_seconds: int = 180
    ultron_screen_watch_enabled: bool = True
    ultron_screen_watch_interval_seconds: float = 2.5
    ultron_screen_pause_seconds: float = 8.0
    ultron_predictive_enabled: bool = True
    ultron_auto_execute_confidence: float = 0.88
    ultron_full_control_auto_complete: bool = False
    ultron_mobile_lan_enabled: bool = False
    ultron_mobile_token: str = ""

    gmail_address: str = ""
    gmail_app_password: str = ""
    google_calendar_ics_url: str = ""
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_credentials_path: str = "data/google_credentials.json"
    google_oauth_token_path: str = "data/google_token.json"
    ultron_greet_on_boot: bool = True
    ultron_welcome_back_on_resume: bool = True

    max_history_turns: int = 20
    require_approval_for_medium: bool = False
    require_approval_for_high: bool = True

    @property
    def base_dir(self) -> Path:
        return BASE_DIR

    @property
    def logs_dir(self) -> Path:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        return LOGS_DIR

    @property
    def data_dir(self) -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return DATA_DIR


@lru_cache(maxsize=1)
def get_settings() -> UltronSettings:
    """Return cached UltronSettings instance and ensure runtime directories exist."""
    instance = UltronSettings()
    _ = instance.logs_dir
    _ = instance.data_dir
    return instance


settings = get_settings()
