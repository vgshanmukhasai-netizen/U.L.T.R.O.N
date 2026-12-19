"""Phase 21 tests: saailab.org-style Portfolio inside ULTRON Desktop."""

from pathlib import Path

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.portfolio_engine import PortfolioEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _StubGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return "Portfolio ready."


class _OfflineOllama:
    model_name = "llama3.2"

    def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
        return False, []

    def list_models(self, timeout: float = 0.6) -> list[str]:
        return []

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


class _SilentTts:
    enabled = False
    voice_name = "en-US-ChristopherNeural"
    is_speaking = False

    def set_style(self, rate: str, pitch: str) -> None:
        pass

    def stop(self) -> None:
        pass

    def prepare_audio(self, text: str, cache_only: bool = False):
        return None, text

    def synthesize_mp3_bytes(self, text: str) -> bytes | None:
        return b"ID3"

    def speak_prepared_async(self, mp3_path, text: str, **kwargs) -> None:
        if kwargs.get("on_playback_start"):
            kwargs["on_playback_start"]()
        if kwargs.get("on_finish"):
            kwargs["on_finish"]()

    def is_echo_of_tts(self, text: str) -> bool:
        return False

    def in_echo_cooldown(self, seconds: float = 0.9) -> bool:
        return False

    def has_interrupted_speech(self) -> bool:
        return False


def _make_service(tmp_path: Path) -> UltronService:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    settings = UltronSettings(
        base_dir=tmp_path,
        data_dir=data_dir,
        logs_dir=tmp_path / "logs",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_greet_on_boot=False,
        ultron_welcome_back_on_resume=False,
        ultron_mobile_lan_enabled=False,
        ultron_mobile_token="",
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_portfolio_test",
        fallback_path=data_dir / "memory_fallback.json",
        client=mongomock.MongoClient(),
    )
    store.ensure_admin_profile("Shannu")
    bus = EventBus()
    mem_mgr = MemoryManager(store=store, event_bus=bus)
    brain = UltronBrain(
        settings=settings,
        event_bus=bus,
        memory_manager=mem_mgr,
        gemini_provider=_StubGemini(),
        ollama_provider=_OfflineOllama(),
    )
    svc = UltronService(
        settings=settings,
        event_bus=bus,
        memory_store=store,
        brain=brain,
        tts=_SilentTts(),
        start_wake_listener=False,
        seed_admin=True,
        start_warmup=False,
        instant_dataset=InstantDatasetEngine(cache_path=data_dir / "learned_cache.json"),
        start_screen_watcher=False,
    )
    svc._env_path = tmp_path / ".env"
    return svc


def test_portfolio_engine_seed_update_sync_and_dispatch(tmp_path: Path):
    storage = tmp_path / "portfolio.json"
    eng = PortfolioEngine(storage_path=storage)

    initial = eng.get_portfolio()
    assert initial["handle"] == "vgshanmukhasai-netizen"
    assert initial["display_name"] == "SHANMUKH VARANASI"
    assert len(initial["flagships"]) >= 4
    assert any(f["name"] == "U.L.T.R.O.N OS" for f in initial["flagships"])
    assert any(q["id"] == "cyber-intern" for q in initial["qualifications"])

    # Update persists across reload
    updated = eng.update_portfolio({"email": "shannu@example.com", "theme": "mono"})
    assert updated["email"] == "shannu@example.com"
    assert updated["theme"] == "mono"
    reloaded = PortfolioEngine(storage_path=storage).get_portfolio()
    assert reloaded["email"] == "shannu@example.com"
    assert reloaded["theme"] == "mono"

    # Stubbed GitHub sync
    def _stub_get(url: str):
        if url.endswith("/repos?per_page=100&sort=updated"):
            return [
                {
                    "name": "U.L.T.R.O.N",
                    "description": "AI OS",
                    "language": "Python",
                    "stargazers_count": 5,
                    "fork": False,
                    "homepage": "https://ultron.local",
                    "html_url": "https://github.com/vgshanmukhasai-netizen/U.L.T.R.O.N",
                    "updated_at": "2026-12-16T00:00:00Z",
                }
            ]
        return {
            "login": "vgshanmukhasai-netizen",
            "html_url": "https://github.com/vgshanmukhasai-netizen",
            "public_repos": 34,
        }

    synced = eng.sync_github(http_get_fn=_stub_get)
    assert synced["ok"] is True
    assert synced["synced_repos"] == 1
    assert synced["portfolio"]["metrics"][0]["value"] == "34"

    # Submit dispatch
    disp = eng.submit_dispatch("Recruiter", "hr@tech.io", "Impressive architecture!")
    assert disp["ok"] is True
    assert disp["portfolio"]["dispatches"][0]["sender"] == "Recruiter"


def test_portfolio_rest_endpoints_and_chat_shortcut(tmp_path: Path):
    svc = _make_service(tmp_path)
    app = create_app(svc)
    with TestClient(app) as client:
        got = client.get("/api/portfolio").json()
        assert got["handle"] == "vgshanmukhasai-netizen"

        up = client.post("/api/portfolio", json={"theme": "mono", "location": "Hyderabad"}).json()
        assert up["ok"] is True
        assert up["portfolio"]["theme"] == "mono"

        dp = client.post(
            "/api/portfolio/dispatch",
            json={"sender": "Shannu", "contact": "github", "message": "Portfolio check"},
        ).json()
        assert dp["ok"] is True
        assert dp["entry"]["message"] == "Portfolio check"

        chat = client.post("/api/chat", json={"message": "open portfolio", "source": "text"}).json()
        assert chat["ok"] is True
        assert chat["assistant"]["badge"] == "PORTFOLIO · SV"

    svc.shutdown()


def test_phase21_portfolio_ui_uses_native_css():
    root = Path(__file__).resolve().parent.parent
    pf_jsx = (root / "ui" / "src" / "pages" / "PortfolioPage.jsx").read_text(encoding="utf-8")
    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    css = (root / "ui" / "src" / "styles" / "ultron.css").read_text(encoding="utf-8")

    assert "portfolio-shell" in pf_jsx
    assert "vgshanmukhasai-netizen" in pf_jsx
    assert "SEC_FLAGSHIPS" in pf_jsx
    assert "SEC_MATRIX" in pf_jsx
    assert "SEC_DISPATCH" in pf_jsx
    assert "bg-slate-" not in pf_jsx
    assert "id: 'portfolio'" in sidebar
    assert "PortfolioPage" in app_jsx
    assert ".portfolio-shell" in css
    assert ".portfolio-shell.mono-theme" in css
