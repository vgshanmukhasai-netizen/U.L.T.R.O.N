"""Phase 5 tests: JARVIS full suite (docs/PPTX, Vision AI, research, R&D sims, autonomous scheduler, multi-PC, multi-lang)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import zipfile

from fastapi.testclient import TestClient
import mongomock
import pytest

from automation.office_tools import create_presentation_pptx, read_document_text
from automation.windows_control import WindowsController
from config.settings import UltronSettings
from core.action_agent import ActionAgent
from core.api_server import UltronService, create_app
from core.autonomous_tasks import AutonomousManager, evaluate_health
from core.brain import ChatMessage, UltronBrain
from core.network_nodes import RemoteNode, RemoteNodeManager
from core.rnd_engine import calculate_circuit, calculate_mechanics, run_simulation, search_arxiv
from core.security import SecurityGate
from core.system_intel import SystemSnapshot
from core.web_research import extract_html_text, research_topic
from memory.mongo_store import MongoMemoryStore
from voice.tts import VoiceSynthesizer


def test_office_tools_pptx_docx_and_pdf_support(tmp_path: Path) -> None:
    pptx_path = tmp_path / "jarvis_deck.pptx"
    create_presentation_pptx(
        pptx_path,
        title="Mark 50 Architecture",
        slides=[
            {"title": "Core Propulsion", "bullets": ["Nanotech armor deployment", "Micro-repulsor stabilization"]},
            {"title": "Telemetry", "bullets": ["HUD latency < 16ms"]},
        ],
    )
    assert pptx_path.exists()
    extracted = read_document_text(pptx_path)
    assert "Core Propulsion" in extracted
    assert "Nanotech armor deployment" in extracted

    # Synthetic minimal .docx archive
    docx_path = tmp_path / "specs.docx"
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>Arc Reactor Design Spec</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(docx_path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)
    assert "Arc Reactor Design Spec" in read_document_text(docx_path)

    from PySide6.QtPdf import QPdfDocument

    assert callable(QPdfDocument)


def test_rnd_calculators_simulations_and_arxiv(monkeypatch: pytest.MonkeyPatch) -> None:
    rc = calculate_circuit("rc_filter", {"resistance": 1000, "capacitance": 1e-6})
    assert abs(rc["cutoff_hz"] - 159.15) < 0.5

    ohm = calculate_circuit("ohms_law", {"voltage": 12, "resistance": 4})
    assert ohm["current_a"] == 3.0
    assert ohm["power_w"] == 36.0

    beam = calculate_mechanics("cantilever_beam", {"force_n": 200, "length_m": 0.4, "width_m": 0.03, "height_m": 0.02})
    assert beam["deflection_mm"] > 0

    orbit = calculate_mechanics("orbital_velocity", {"altitude_km": 400})
    assert 7.0 < orbit["velocity_km_s"] < 8.0

    for sim_name in ("damped_oscillator", "rlc_step", "thermal_cooling", "projectile"):
        sim = run_simulation(sim_name)
        assert len(sim["points"]) >= 50

    sample_atom = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2501.00001</id>
        <published>2026-01-10T00:00:00Z</published>
        <title>Neural Holographic Interfaces</title>
        <summary>Real-time 3D gesture visualization.</summary>
      </entry>
    </feed>"""

    class _FakeHttpClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str):
            return SimpleNamespace(status_code=200, text=sample_atom, raise_for_status=lambda: None)

    monkeypatch.setattr("core.rnd_engine.httpx.Client", _FakeHttpClient)
    arxiv = search_arxiv("holographic")
    assert len(arxiv["papers"]) == 1
    assert arxiv["papers"][0]["title"] == "Neural Holographic Interfaces"


def test_web_research_and_remote_nodes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    clean = extract_html_text("<html><script>bad()</script><body><h1>ULTRON</h1><p>Autonomous assistant.</p></body></html>")
    assert "ULTRON" in clean
    assert "bad()" not in clean

    class _ResearchClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str):
            if "duckduckgo" in url:
                return SimpleNamespace(
                    status_code=200,
                    json=lambda: {"Heading": "RAG", "AbstractText": "Retrieval-Augmented Generation grounds LLMs.", "AbstractURL": "https://example.org", "RelatedTopics": []},
                )
            return SimpleNamespace(status_code=404, json=lambda: {})

    monkeypatch.setattr("core.web_research.httpx.Client", _ResearchClient)
    res = research_topic("RAG")
    assert "Retrieval-Augmented Generation" in res["summary"]

    mgr = RemoteNodeManager(store_path=tmp_path / "nodes.json")
    mgr.add_node(RemoteNode(name="workshop-pc", host="192.168.1.50", port=8765, protocol="ultron_http"))
    assert len(mgr.list_nodes()) == 1

    class _NodeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str):
            return SimpleNamespace(status_code=200, json=lambda: {"online": True}, raise_for_status=lambda: None)

        def post(self, url: str, json: dict):
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"success": True, "message": f"Ran {json['target']}"},
                raise_for_status=lambda: None,
            )

    monkeypatch.setattr("core.network_nodes.httpx.Client", _NodeClient)
    assert mgr.ping_node("workshop-pc")["online"] is True
    exec_out = mgr.execute_on_node("workshop-pc", "hostname")
    assert exec_out["success"] is True
    assert "hostname" in exec_out["message"]


def test_autonomous_scheduler_watchdog_and_daily_report(tmp_path: Path) -> None:
    notified: list[tuple[str, str, str]] = []
    executed: list[str] = []
    mgr = AutonomousManager(
        store_path=tmp_path / "tasks.json",
        on_notify=lambda t, m, c: notified.append((t, m, c)),
        on_execute_command=lambda cmd: executed.append(cmd) or "OK",
        start_monitor=False,
    )

    due_task = mgr.add_task("Morning Check", delay_minutes=0, command="check cpu", interval_minutes=60)
    triggered = mgr.tick(now=datetime.now(timezone.utc) + timedelta(minutes=1), check_health=False)
    assert len(triggered) == 1
    assert triggered[0].id == due_task.id
    assert any("Morning Check" in item[1] for item in notified)

    # Watchdog detects high CPU / low battery
    hot_snap = SystemSnapshot(
        os_name="Windows",
        os_release="11",
        hostname="SHANNU-PC",
        cpu_percent=96.0,
        cpu_cores=14,
        ram_percent=93.0,
        ram_used_gb=14.8,
        ram_total_gb=16.0,
        disk_percent=50.0,
        disk_free_gb=100.0,
        disk_total_gb=200.0,
        battery_percent=12,
        battery_plugged=False,
        uptime_seconds=7200,
        uptime_human="2h",
        network_online=True,
        internet_connected=True,
        net_sent_mb=1.0,
        net_recv_mb=2.0,
    )
    alerts = evaluate_health(hot_snap)
    assert {a.metric for a in alerts} == {"cpu", "ram", "battery"}

    report = mgr.generate_daily_report(admin_name="Shannu", facts_count=4)
    assert "SHANNU" in report
    assert "4 remembered facts" in report


def test_multimodal_vision_tts_multilang_and_api_phase5(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Multi-language + interrupt/resume TTS checks
    tts = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    assert tts.set_language_voice("hi-IN") == "hi-IN-MadhurNeural"
    assert tts.set_language_voice("en-IN") == "en-IN-PrabhatNeural"
    tts._is_speaking = True
    tts._last_spoken_text = "Detailed neural diagnostics complete."
    tts.stop()
    assert tts.has_interrupted_speech() is True
    assert tts.pop_resumable_speech() == "Detailed neural diagnostics complete."

    # Multimodal Vision & Phase 5 APIs
    class _VisionGemini:
        model_name = "gemini-2.5-flash"

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            return "Confirmed."

        def generate_with_image(self, prompt: str, image_bytes: bytes, mime_type: str = "image/png", system_prompt: str = "") -> str:
            return f"Vision observed {len(image_bytes)} bytes for prompt: {prompt}"

    class _DownOllama:
        model_name = "llama3.2"

        def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
            return False, []

        def list_models(self, timeout: float = 0.6) -> list[str]:
            return []

        def is_available(self) -> bool:
            return False

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            raise RuntimeError("offline")

    settings = UltronSettings(gemini_api_key="test-key", ultron_voice_enabled=False, ultron_wake_enabled=False)
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_phase5_test",
        fallback_path=tmp_path / "mem.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(settings=settings, gemini_provider=_VisionGemini(), ollama_provider=_DownOllama())
    service = UltronService(settings=settings, memory_store=store, brain=brain, start_wake_listener=False, start_warmup=False)
    service.tts.enabled = False

    monkeypatch.setattr(service.controller, "capture_screen_bytes", lambda: (b"PNG_FAKE_BYTES", tmp_path / "shot.png"))
    monkeypatch.setattr("automation.windows_control.pyautogui.scroll", lambda _n: None)
    assert service.controller.mouse_scroll(-300).success is True

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        r_vis = client.post("/api/vision/analyze", json={"prompt": "What window is open?"})
        assert r_vis.status_code == 200
        assert "Vision observed" in r_vis.json()["text"]

        r_calc = client.post("/api/rnd/calculate", json={"domain": "circuit", "formula": "voltage_divider", "params": {"vin": 10, "r1": 1000, "r2": 1000}})
        assert r_calc.status_code == 200
        assert r_calc.json()["vout_v"] == 5.0

        r_sim = client.post("/api/rnd/simulate", json={"kind": "projectile", "params": {"velocity_mps": 40, "angle_deg": 45}})
        assert r_sim.status_code == 200
        assert len(r_sim.json()["points"]) > 50

        r_task = client.post("/api/tasks", json={"title": "Check GPU temps", "delay_minutes": 30})
        assert r_task.status_code == 200
        assert r_task.json()["task"]["title"] == "Check GPU temps"

        r_rep = client.get("/api/tasks/report")
        assert r_rep.status_code == 200
        assert "DAILY INTELLIGENCE BRIEFING" in r_rep.json()["report"]
