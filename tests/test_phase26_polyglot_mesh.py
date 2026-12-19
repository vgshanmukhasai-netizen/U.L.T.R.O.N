"""Phase 26 tests: 7-Language Polyglot Architecture (Rust, C++, TypeScript, Go, Swift, C#, Python)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.polyglot_mesh import PolyglotMeshEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _OfflineGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return False

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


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
    event_bus = EventBus()
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_phase26_test",
        fallback_path=data_dir / "memory_fallback.json",
        client=mongomock.MongoClient(),
    )
    store.ensure_admin_profile("Shannu")
    mem_mgr = MemoryManager(store=store, event_bus=event_bus)
    brain = UltronBrain(
        settings=settings,
        event_bus=event_bus,
        gemini_provider=_OfflineGemini(),
        ollama_provider=_OfflineOllama(),
        memory_manager=mem_mgr,
    )
    dataset = InstantDatasetEngine(cache_path=data_dir / "learned_cache.json")
    return UltronService(
        settings=settings,
        brain=brain,
        memory_store=store,
        event_bus=event_bus,
        tts=_SilentTts(),
        instant_dataset=dataset,
        start_wake_listener=False,
        start_warmup=False,
    )


def test_polyglot_source_files_and_ci_exist() -> None:
    root = Path(__file__).resolve().parent.parent
    expected = [
        root / "native" / "rust_security" / "Cargo.toml",
        root / "native" / "rust_security" / "src" / "main.rs",
        root / "native" / "cpp_realtime" / "CMakeLists.txt",
        root / "native" / "cpp_realtime" / "src" / "main.cpp",
        root / "native" / "go_device_hub" / "go.mod",
        root / "native" / "go_device_hub" / "main.go",
        root / "native" / "csharp_wincontrol" / "UltronWinControl.csproj",
        root / "native" / "csharp_wincontrol" / "Program.cs",
        root / "ui" / "tsconfig.json",
        root / "ui" / "src" / "api" / "polyglotTypes.ts",
        root / "ui" / "src" / "api" / "polyglotClient.ts",
        root / "ui" / "src" / "pages" / "PolyglotMeshPage.tsx",
        root / "ios" / "project.yml",
        root / "core" / "polyglot_mesh.py",
        root / ".github" / "workflows" / "build-polyglot.yml",
    ]
    for path in expected:
        assert path.exists(), f"Missing expected polyglot file: {path}"


def test_polyglot_mesh_engine_all_7_languages() -> None:
    root = Path(__file__).resolve().parent.parent
    mesh = PolyglotMeshEngine(project_root=root)

    status = mesh.get_status()
    ids = {item["id"] for item in status["languages"]}
    assert ids == {"rust", "cpp", "typescript", "go", "swift", "csharp", "python"}
    assert status["summary"]["total"] == 7

    # Rust security auditor
    bad = mesh.run_rust_security_audit("rm -rf /")
    assert bad["verdict"] == "BLOCK"
    assert bad["risk_score"] >= 80
    good = mesh.run_rust_security_audit("echo hello world")
    assert good["verdict"] == "ALLOW"
    assert good["risk_score"] == 0

    # C++ 2-DOF IK & Kalman filter
    ik_ok = mesh.run_cpp_robotics_ik(10.0, 10.0, 10.0, 10.0)
    assert ik_ok["reachable"] is True
    assert ik_ok["error"] < 0.01
    ik_far = mesh.run_cpp_robotics_ik(50.0, 50.0, 10.0, 10.0)
    assert ik_far["reachable"] is False

    kalman = mesh.run_cpp_kalman([1.0, 3.0, 1.5, 2.2, 2.0])
    assert kalman["ok"] is True
    assert len(kalman["filtered"]) == 5

    # Go concurrent device probe
    probe = mesh.run_go_device_probe(["127.0.0.1:1"])
    assert len(probe["results"]) == 1
    assert "rtt_ms" in probe["results"][0]

    # C# Win32 inspect (native binary if runnable, honest python_bridge otherwise)
    for act in ("health", "active-window", "list-windows", "processes"):
        res = mesh.run_csharp_windows_inspect(act)
        assert res["language"] == "csharp"
        assert res["execution_mode"] in {"native_binary", "python_bridge"}
        assert res["native_win32"] is True
    health = mesh.run_csharp_windows_inspect("health")
    assert "os_version" in health
    procs = mesh.run_csharp_windows_inspect("processes")
    assert isinstance(procs.get("processes"), list)


def test_phase26_api_endpoints_and_chat_shortcut(tmp_path: Path) -> None:
    svc = _make_service(tmp_path)
    app = create_app(service=svc)
    client = TestClient(app)

    r_status = client.get("/api/polyglot/status")
    assert r_status.status_code == 200
    assert r_status.json()["summary"]["total"] == 7

    r_audit = client.post("/api/polyglot/rust/audit", json={"command": "del /s /q C:\\temp"})
    assert r_audit.status_code == 200
    assert r_audit.json()["verdict"] == "BLOCK"

    r_ik = client.post("/api/polyglot/cpp/ik", json={"x": 10, "y": 10, "l1": 10, "l2": 10})
    assert r_ik.status_code == 200
    assert r_ik.json()["reachable"] is True

    r_k = client.post("/api/polyglot/cpp/kalman", json={"readings": [1.0, 2.0, 2.5, 2.1]})
    assert r_k.status_code == 200
    assert r_k.json()["ok"] is True

    r_p = client.post("/api/polyglot/go/probe", json={"targets": ["127.0.0.1:1"]})
    assert r_p.status_code == 200
    assert len(r_p.json()["results"]) == 1

    r_w = client.post("/api/polyglot/csharp/inspect", json={"action": "health"})
    assert r_w.status_code == 200
    assert r_w.json()["native_win32"] is True

    r_chat = client.post("/api/chat", json={"message": "open polyglot"})
    assert r_chat.status_code == 200
    assert r_chat.json()["assistant"]["provider"] == "polyglot_mesh"

    svc.shutdown()


def test_phase26_ui_static_contracts() -> None:
    root = Path(__file__).resolve().parent.parent
    page = (root / "ui" / "src" / "pages" / "PolyglotMeshPage.tsx").read_text(encoding="utf-8")
    for token in ("Rust", "C++", "Go", "C#", "glass-card", "polyglotClient.ts"):
        assert token in page
    assert "bg-slate-" not in page
    assert "text-slate-" not in page

    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    assert "id: 'polyglot'" in sidebar
    assert "Polyglot Stack" in sidebar

    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "PolyglotMeshPage.tsx" in app_jsx
    assert "activePage === 'polyglot'" in app_jsx
