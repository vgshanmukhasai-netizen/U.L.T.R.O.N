"""Phase 20 tests: ULTRON Dev Studio, Autonomous Project Builder & Ollama Launch Deck."""

import json
from pathlib import Path
import time

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.dev_studio import DevStudioEngine, OLLAMA_LAUNCH_TOOLS
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _StubGemini:
    model_name = "gemini-2.5-pro"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return "Verified answer from StubGemini grounded in workspace files."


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


def _make_service(tmp_path: Path) -> tuple[UltronService, list[tuple[list[str], str]]]:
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
        db_name="ultron_devstudio_test",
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
    launched: list[tuple[list[str], str]] = []

    def _stub_launch(argv: list[str], cwd: str) -> dict:
        launched.append((list(argv), cwd))
        return {"pid": 4242}

    svc.dev_studio = DevStudioEngine(
        storage_path=data_dir / "dev_studio.json",
        workspaces_root=tmp_path / "projects",
        on_event=svc.broadcast,
        launch_fn=_stub_launch,
    )
    return svc, launched


def test_dev_studio_all_ollama_tools_and_safety(tmp_path: Path):
    launched: list[tuple[list[str], str]] = []
    engine = DevStudioEngine(
        storage_path=tmp_path / "dev_studio.json",
        workspaces_root=tmp_path / "projects",
        launch_fn=lambda argv, cwd: launched.append((argv, cwd)) or {"pid": 9001},
    )

    expected_ids = [
        "ollama",
        "dsh",
        "omp",
        "qwen",
        "cline",
        "pi",
        "droid",
        "hermes-desktop",
        "hermes",
        "openclaw",
        "opencode",
        "claude",
        "codex",
    ]
    catalog_ids = [t["id"] for t in OLLAMA_LAUNCH_TOOLS]
    for tid in expected_ids:
        assert tid in catalog_ids

    # Create FastAPI starter workspace
    ws = engine.create_workspace("my-api", template="python-fastapi")
    assert ws["ok"] is True
    assert "app.py" in ws["created_files"]

    # Launch every single requested Ollama tool inside that workspace
    for tid in expected_ids:
        res = engine.launch_ollama_tool(tid, model="qwen2.5-coder:7b")
        assert res["ok"] is True
        expected_prefix = ["ollama", "launch"] if tid == "ollama" else ["ollama", "launch", tid]
        assert launched[-1][0] == [*expected_prefix, "--model", "qwen2.5-coder:7b"]
        assert launched[-1][1] == ws["workspace"]

    # Guard against unknown tool
    bad_tool = engine.launch_ollama_tool("rm-rf-unknown")
    assert bad_tool["ok"] is False

    # Guard against Windows system directory & path traversal
    sys_guard = engine.create_workspace("bad", custom_path="C:\\Windows\\System32")
    assert sys_guard["ok"] is False
    trav = engine.write_workspace_file("../../outside.txt", "nope")
    assert trav["ok"] is False

    # File write/read/delete + terminal execution
    wr = engine.write_workspace_file("hello.py", "print('hello dev studio')\n")
    assert wr["ok"] is True
    rd = engine.read_workspace_file("hello.py")
    assert rd["ok"] is True and "hello dev studio" in rd["content"]
    term = engine.run_workspace_command("python hello.py")
    assert term["ok"] is True
    assert "hello dev studio" in term["stdout"]
    dl = engine.delete_workspace_file("hello.py")
    assert dl["ok"] is True


def test_dev_studio_autonomous_builder_and_qa(tmp_path: Path):
    events: list[dict] = []
    step_actions = iter([
        json.dumps({"thought": "Create greeting module", "action": "write_file", "path": "greeter.py", "content": "def greet(n):\n    return f'Hi {n}'\nprint(greet('Shannu'))\n"}),
        json.dumps({"thought": "Verify script runs", "action": "run_command", "command": "python greeter.py"}),
        json.dumps({"thought": "All verified", "action": "finish", "summary": "Built and ran greeter.py cleanly."}),
    ])
    engine = DevStudioEngine(
        storage_path=tmp_path / "dev_studio.json",
        workspaces_root=tmp_path / "projects",
        on_event=events.append,
        llm_fn=lambda prompt, sys_prompt: next(step_actions, json.dumps({"action": "finish", "summary": "Done."})),
    )
    res = engine.start_build_task("Build greeter.py and run it", effort="high", max_steps=5)
    assert res["ok"] is True
    task_id = res["task"]["id"]

    deadline = time.time() + 5.0
    while time.time() < deadline:
        st = engine.get_state()
        task = next((t for t in st["tasks"] if t["id"] == task_id), None)
        if task and task["status"] != "running":
            break
        time.sleep(0.05)

    final_state = engine.get_state()
    final_task = next(t for t in final_state["tasks"] if t["id"] == task_id)
    assert final_task["status"] == "completed"
    assert len(final_task["steps"]) == 3
    assert engine.read_workspace_file("greeter.py")["ok"] is True
    assert any(e.get("kind") == "build_done" for e in events)

    # Test Ask Accurate AI using a dedicated Q&A engine
    qa_engine = DevStudioEngine(
        storage_path=tmp_path / "dev_studio_qa.json",
        workspaces_root=tmp_path / "projects",
        llm_fn=lambda prompt, sys_prompt: f"Grounded in {sys_prompt.splitlines()[-1]}",
    )
    qa_engine.write_workspace_file("notes.txt", "Phase 20 active")
    ans = qa_engine.ask_accurate_ai("What is in notes.txt?", active_file="notes.txt", effort="high")
    assert ans["ok"] is True
    assert "Grounded" in ans["answer"]


def test_dev_studio_rest_endpoints_and_chat_shortcut(tmp_path: Path):
    svc, launched = _make_service(tmp_path)
    app = create_app(svc)
    with TestClient(app) as client:
        st = client.get("/api/devstudio/state").json()
        assert len(st["tools"]) >= 13
        assert "orchestrator" in {m["id"] for m in st["models"]["models"]}

        # Create workspace
        cr = client.post(
            "/api/devstudio/workspace/create",
            json={"name": "calc-app", "template": "html-js"},
        ).json()
        assert cr["ok"] is True

        # File write + read + list
        assert client.post("/api/devstudio/file", json={"path": "notes.md", "content": "# Hello\n"}).json()["ok"] is True
        rd = client.get("/api/devstudio/file?path=notes.md").json()
        assert rd["ok"] is True and "# Hello" in rd["content"]

        # Switch AI model + effort
        mod = client.post(
            "/api/devstudio/model",
            json={"provider": "gemini", "model_id": "gemini-2.5-pro", "effort": "high"},
        ).json()
        assert mod["ok"] is True
        assert mod["active_model"] == "gemini-2.5-pro"

        # Accurate Ask endpoint using stub Gemini
        ask = client.post(
            "/api/devstudio/ask",
            json={"question": "Summarize notes.md", "active_file": "notes.md", "effort": "high"},
        ).json()
        assert ask["ok"] is True
        assert ask["model"] == "gemini-2.5-pro"

        # Ollama Launch endpoint
        ln = client.post(
            "/api/devstudio/ollama/launch",
            json={"tool_id": "hermes-desktop"},
        ).json()
        assert ln["ok"] is True
        assert launched[-1][0] == ["ollama", "launch", "hermes-desktop"]

        # Terminal endpoint
        tr = client.post(
            "/api/devstudio/terminal",
            json={"command": "python -c \"print('ok-term')\""},
        ).json()
        assert tr["ok"] is True
        assert "ok-term" in tr["stdout"]

        # Chat shortcuts
        ch1 = client.post("/api/chat", json={"message": "open dev studio", "source": "text"}).json()
        assert ch1["ok"] is True
        assert ch1["assistant"]["badge"] == "DEV STUDIO · READY"

        ch2 = client.post("/api/chat", json={"message": "ollama launch claude", "source": "text"}).json()
        assert ch2["ok"] is True
        assert ch2["assistant"]["badge"] == "OLLAMA · CLAUDE"
        assert launched[-1][0] == ["ollama", "launch", "claude"]

    svc.shutdown()


def test_phase20_react_ui_uses_native_css():
    root = Path(__file__).resolve().parent.parent
    coding_jsx = (root / "ui" / "src" / "pages" / "CodingPage.jsx").read_text(encoding="utf-8")
    sidebar_jsx = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    css = (root / "ui" / "src" / "styles" / "ultron.css").read_text(encoding="utf-8")

    assert "devstudio-grid" in coding_jsx
    assert "glass-card" in coding_jsx
    assert "Ollama Launch Deck" in coding_jsx
    assert "/api/devstudio/ollama/launch" in coding_jsx
    assert "bg-slate-" not in coding_jsx
    assert "Dev Studio & Ollama" in sidebar_jsx
    assert ".devstudio-grid" in css
    assert ".model-popover" in css
