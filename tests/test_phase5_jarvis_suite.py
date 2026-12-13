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


def test_faster_whisper_stt_and_handsfree_conversation_window(tmp_path: Path) -> None:
    import numpy as np
    from voice.listener import ListenResult, WakeWordListener, extract_wake_command
    from voice.stt import SpeechRecognizer

    # 1. Expanded wake-word phonetic robustness
    for phrase in ("hey all turn", "hey alton open notepad", "hey proton check cpu"):
        matched, _ = extract_wake_command(phrase, "hey ultron")
        assert matched is True, f"Missed phonetic match for {phrase!r}"

    # 2. faster-whisper transcription integration
    stt = SpeechRecognizer(whisper_cache_dir=tmp_path)

    class _FakeWhisper:
        def transcribe(self, audio_f32, **kwargs):
            seg = SimpleNamespace(text="Hey Ultron open Chrome")
            return [seg], SimpleNamespace(language="en")

    stt._whisper_model = _FakeWhisper()
    assert stt.is_whisper_ready is True
    assert "faster-whisper" in stt.engine_name
    res = stt._transcribe_frames([np.ones(1600, dtype=np.int16) * 500])
    assert res.text == "Hey Ultron open Chrome"

    # 3. Hands-free continuous conversation window in WakeWordListener
    commands: list[str] = []
    sleeps: list[bool] = []
    listener = WakeWordListener(
        recognizer=stt,
        wake_word="hey ultron",
        on_command=commands.append,
        on_sleep=lambda: sleeps.append(True),
    )

    listener._handle_result(ListenResult(text="Hey Ultron open Chrome", heard_speech=True))
    assert commands == ["open Chrome"]
    assert listener.in_conversation is True

    # Next spoken turn does NOT need "Hey Ultron" repeated
    listener._handle_result(ListenResult(text="search for RAG tutorials", heard_speech=True))
    assert commands == ["open Chrome", "search for RAG tutorials"]

    # Saying go to sleep cleanly exits conversation window
    listener._handle_result(ListenResult(text="go to sleep", heard_speech=True))
    assert listener.in_conversation is False
    assert sleeps == [True]


def test_friend_dataset_birthday_midnight_and_alarms(tmp_path: Path) -> None:
    from automation.command_router import CommandRouter
    from core.autonomous_tasks import AutonomousManager
    from core.instant_dataset import InstantDatasetEngine
    from memory.manager import MemoryManager, parse_birthday

    # 1. Birthday parsing & MongoDB/JSON extraction
    assert parse_birthday("14 May") == ("05-14", "May 14")
    assert parse_birthday("2004-12-05") == ("12-05", "December 5")
    assert parse_birthday("21/08/2003") == ("08-21", "August 21")

    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_bday_test",
        fallback_path=tmp_path / "bday_mem.json",
        client=mongomock.MongoClient(),
    )
    mem = MemoryManager(store=store)
    updates = mem.extract_and_store("Hey remember my birthday is May 14")
    assert any("May 14" in u for u in updates)
    assert mem.get_birthday() == ("05-14", "May 14")

    # 2. Exact 12:00 AM midnight birthday wish (fires once at 00:00, not 23:59 or twice)
    spoken: list[str] = []
    notified: list[tuple[str, str, str]] = []
    mgr = AutonomousManager(
        store_path=tmp_path / "sched.json",
        on_notify=lambda t, m, c: notified.append((t, m, c)),
        on_speak=spoken.append,
        birthday_provider=lambda: ("05-14", "May 14", "Shannu"),
        start_monitor=False,
    )

    assert mgr.check_birthday_midnight(now_local=datetime(2026, 5, 13, 23, 59, 59)) is None
    wish = mgr.check_birthday_midnight(now_local=datetime(2026, 5, 14, 0, 0, 0))
    assert wish is not None
    assert "12:00 AM" in wish
    assert "Shannu" in wish
    assert len(spoken) == 1
    assert any(item[2] == "birthday" for item in notified)
    # Does not double-wish later in the same minute
    assert mgr.check_birthday_midnight(now_local=datetime(2026, 5, 14, 0, 0, 30)) is None

    # 3. Natural alarms & reminders via CommandRouter even offline
    gate = SecurityGate(require_high_approval=True)
    controller = WindowsController(security_gate=gate, data_dir=tmp_path)
    router = CommandRouter(controller=controller, memory_manager=mem, autonomous_manager=mgr)

    r_alarm = router.try_execute("set an alarm for 6:30 am wake up")
    assert r_alarm is not None and r_alarm.action_name == "set_alarm"
    assert "6:30 AM" in r_alarm.message

    r_rem = router.try_execute("remind me in 15 minutes to drink water")
    assert r_rem is not None and r_rem.action_name == "set_reminder"
    assert "drink water" in r_rem.message

    r_list = router.try_execute("show my alarms")
    assert r_list is not None and "ALARM" in r_list.message

    # 4. Informal best-friend dataset handles casual chat, time/date, bday recall, serious help, non-repeat
    ds = InstantDatasetEngine(cache_path=tmp_path / "cache.json")
    ctx = {"admin_name": "Shannu", "birthday": "May 14", "cpu": 12, "ram": 40, "personality_name": "ULTRON PRIME"}

    bday_q = ds.try_reply("when is my birthday", warmup_state="dataset_only", context=ctx)
    assert bday_q is not None and "May 14" in bday_q.reply and "12:00 AM" in bday_q.reply

    time_q = ds.try_reply("what time is it", warmup_state="dataset_only", context=ctx)
    assert time_q is not None and "Shannu" in time_q.reply or "bro" in time_q.reply

    serious_q = ds.try_reply("i feel stressed guide me", warmup_state="dataset_only", context=ctx)
    assert serious_q is not None and "step" in serious_q.reply.lower()

    # Non-repeating variation across repeated casual greetings
    replies = {
        ds.try_reply("hey", warmup_state="dataset_only", context=ctx).reply
        for _ in range(4)
    }
    assert len(replies) >= 2


def test_action_markup_stripped_and_tts_echo_suppressed(tmp_path: Path) -> None:
    import time
    from core.action_agent import ActionAgent, strip_action_markup
    from core.security import SecurityGate
    from automation.windows_control import WindowsController
    from voice.listener import WakeWordListener
    from voice.stt import ListenResult
    from voice.tts import VoiceSynthesizer, clean_text_for_speech

    raw = (
        '【ULTRON_ACTION】open_app {"app_key": "Airtel Mobile App"}[/ULTRON_ACTION]\n\n'
        '【ULTRON_ACTION】open_url {"url": "https://www.airtel.com/"}[/ULTRON_ACTION]'
    )
    agent = ActionAgent(controller=WindowsController(security_gate=SecurityGate(), data_dir=tmp_path))
    clean, actions = agent.extract_actions(raw)
    assert clean == ""
    assert len(actions) == 2
    assert actions[0] == {"tool": "open_app", "args": {"app_key": "Airtel Mobile App"}}
    assert actions[1] == {"tool": "open_url", "args": {"url": "https://www.airtel.com/"}}

    # Even broken/unclosed action tags must never leak into chat or speech
    broken = 'Got you! [ULTRON_ACTION]open_app {"app_key": "Notepad"'
    assert strip_action_markup(broken) == "Got you!"
    assert "ULTRON_ACTION" not in clean_text_for_speech(raw)
    assert clean_text_for_speech(broken) == "Got you!"

    # Speaker-bleed TTS echo suppression
    tts = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    tts._last_spoken_text = "Got you, Shannu! Opening Airtel for you right now."
    tts._last_spoken_at = time.monotonic()
    tts._last_finished_at = time.monotonic()
    assert tts.in_echo_cooldown(0.9) is True
    assert tts.is_echo_of_tts("Opening Airtel for you right now") is True
    assert tts.is_echo_of_tts("open YouTube and play music") is False

    heard_cmds: list[str] = []

    class _DummyRecognizer:
        pass

    listener = WakeWordListener(
        recognizer=_DummyRecognizer(),  # type: ignore[arg-type]
        on_command=heard_cmds.append,
        is_echo=tts.is_echo_of_tts,
    )
    listener.extend_conversation(18.0)
    listener._handle_result(ListenResult(text="Opening Airtel for you right now", heard_speech=True))
    assert heard_cmds == []
    listener._handle_result(ListenResult(text="open notepad bro", heard_speech=True))
    assert heard_cmds == ["open notepad bro"]


def test_auto_sleep_wake_up_and_power_scaling(tmp_path: Path) -> None:
    import time
    from fastapi.testclient import TestClient
    import mongomock

    from config.settings import UltronSettings
    from core.api_server import UltronService, create_app
    from memory.mongo_store import MongoMemoryStore
    from voice.listener import extract_wake_command
    from voice.stt import ListenResult

    # Bare "wake up" triggers only when sleeping (or explicit "wake up ultron"), never inside alarm phrases
    assert extract_wake_command("set an alarm for 6:30 am wake up", allow_bare_wakeup=False)[0] is False
    assert extract_wake_command("wake up", allow_bare_wakeup=True) == (True, "")
    assert extract_wake_command("wake up open notepad", allow_bare_wakeup=True) == (True, "open notepad")

    settings = UltronSettings(
        gemini_api_key="",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_idle_sleep_seconds=60,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_power_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        start_wake_listener=False,
        start_warmup=False,
    )
    service.tts.enabled = False
    power_events: list[bool] = []
    summoned: list[bool] = []
    service.attach_shell_callbacks(
        on_summon=lambda: summoned.append(True),
        on_power_state=lambda sleeping: power_events.append(sleeping),
    )

    # Simulate user being away / idle past idle_sleep_seconds
    service._last_activity_at = time.monotonic() - 120.0
    assert service.check_idle_sleep() is True
    assert service.is_sleeping is True
    assert power_events[-1] is True

    # Unrelated ambient chatter while sleeping is ignored cleanly
    woke_calls: list[str] = []
    service.wake_listener._on_wake = lambda: (service.wake_from_sleep(source="wake_word"), woke_calls.append("wake"))
    service.wake_listener._handle_result(ListenResult(text="pass me the charger", heard_speech=True))
    assert service.is_sleeping is True
    assert woke_calls == []

    # Saying "wake up" while sleeping wakes ULTRON and summons the HUD
    service.wake_listener._recognizer.listen_once = lambda **kw: ListenResult(text=None, heard_speech=False)  # type: ignore[method-assign]
    service.wake_listener._handle_result(ListenResult(text="wake up", heard_speech=True))
    assert service.is_sleeping is False
    assert woke_calls == ["wake"]
    assert power_events[-1] is False

    # Chat & REST power sleep/wake endpoints work end-to-end
    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        r_sleep = client.post("/api/power/sleep")
        assert r_sleep.status_code == 200 and r_sleep.json()["sleeping"] is True

        r_wake_chat = client.post("/api/chat", json={"message": "wake up"})
        assert r_wake_chat.status_code == 200
        assert service.is_sleeping is False
        assert "awake" in r_wake_chat.json()["assistant"]["content"].lower()

        r_cmd_sleep = client.post("/api/chat", json={"message": "go to sleep"})
        assert r_cmd_sleep.status_code == 200
        assert service.is_sleeping is True


def test_youtube_music_playback_and_routing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from types import SimpleNamespace
    from automation.command_router import CommandRouter
    from automation.windows_control import WindowsController
    from core.action_agent import ActionAgent
    from core.security import SecurityGate

    opened_urls: list[str] = []
    monkeypatch.setattr("automation.windows_control.webbrowser.open", lambda url: opened_urls.append(url) or True)

    controller = WindowsController(security_gate=SecurityGate(require_high_approval=True), data_dir=tmp_path)
    monkeypatch.setattr(controller, "_find_window", lambda title: None)
    router = CommandRouter(controller=controller)
    agent = ActionAgent(controller=controller)

    # 1. Opening signed-in YT Music home & Liked Songs playlist
    res_home = router.try_execute("open my yt music")
    assert res_home is not None and res_home.success is True
    assert opened_urls[-1] == "https://music.youtube.com/"

    res_liked = router.try_execute("play my liked songs on youtube music")
    assert res_liked is not None and res_liked.success is True
    assert opened_urls[-1] == "https://music.youtube.com/playlist?list=LM"

    # 2. Track lookup -> direct https://music.youtube.com/watch?v=...&autoplay=1
    monkeypatch.setattr(
        "automation.windows_control.httpx.get",
        lambda *args, **kwargs: SimpleNamespace(status_code=200, text='..."videoId":"dQw4w9WgXcQ"...'),
    )
    res_song = router.try_execute("play Starboy on yt music")
    assert res_song is not None and res_song.action_name == "play_yt_music"
    assert opened_urls[-1] == "https://music.youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1"

    res_open_play = router.try_execute("open yt music and play Kesariya")
    assert res_open_play is not None and res_open_play.action_name == "play_yt_music"
    assert opened_urls[-1] == "https://music.youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1"

    # 3. ActionAgent tool invocation
    tool_res = agent.execute_tool("play_yt_music", {"query": "Believer"})
    assert tool_res.success is True
    assert opened_urls[-1] == "https://music.youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1"

    # 4. Graceful offline/lookup fallback -> music.youtube.com/search?q=...
    monkeypatch.setattr(
        "automation.windows_control.httpx.get",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline")),
    )
    res_fallback = controller.play_yt_music("Blinding Lights")
    assert res_fallback.success is True
    assert opened_urls[-1] == "https://music.youtube.com/search?q=Blinding+Lights"


def test_database_backed_birthday_wish_and_yt_music_scheduling(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    import mongomock

    from config.settings import UltronSettings
    from core.api_server import UltronService, create_app
    from core.autonomous_tasks import AutonomousManager
    from memory.mongo_store import MongoMemoryStore

    opened_urls: list[str] = []
    monkeypatch.setattr("automation.windows_control.webbrowser.open", lambda url: opened_urls.append(url) or True)
    monkeypatch.setattr(
        "automation.windows_control.httpx.get",
        lambda *args, **kwargs: SimpleNamespace(status_code=200, text='..."videoId":"bday1234567"...'),
    )

    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_db_birthday_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    settings = UltronSettings(
        gemini_api_key="",
        ollama_base_url="http://127.0.0.1:1",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        start_wake_listener=False,
        start_warmup=False,
    )
    service.tts.enabled = False

    # 1. Exact compound screenshot prompt MUST succeed purely from DB/router with ZERO LLM backend
    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        res = client.post(
            "/api/chat",
            json={
                "message": (
                    "now wish me at 12:00 a.m. a birthday wishes by playing a song "
                    "from my YouTube music and wishing me Happy Birthday"
                )
            },
        )
        assert res.status_code == 200
        body = res.json()["assistant"]
        assert body["provider"] == "os_control"
        assert "12:00 AM" in body["content"]
        assert "Happy Birthday" in body["content"]

        # Verify task & preference were persisted inside MongoDB/store (not just in memory!)
        profile = store.get_profile()
        assert profile.preferences.get("birthday_song") == "Happy Birthday song"
        assert profile.preferences.get("youtube_music") == "https://music.youtube.com/"

        persisted_state = store.get_autonomous_state()
        bday_tasks = [t for t in persisted_state.get("tasks", []) if t.get("kind") == "birthday"]
        assert len(bday_tasks) >= 1
        assert bday_tasks[-1]["local_time_str"] == "12:00 AM"
        assert "yt music" in bday_tasks[-1]["command"].lower()

        # Rehydrating a fresh AutonomousManager from the same DB preserves the birthday task
        rehydrated = AutonomousManager(store_path=tmp_path / "other.json", memory_store=store)
        rehydrated_bday = [t for t in rehydrated.list_tasks() if t.kind == "birthday"]
        assert len(rehydrated_bday) == len(bday_tasks)

    # 2. Firing the due birthday task wishes Shannu & executes YouTube Music playback
    due_task = [t for t in service.autonomous_manager.list_tasks() if t.kind == "birthday"][-1]
    due_task.run_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    spoken: list[str] = []
    service.autonomous_manager._on_speak = spoken.append
    triggered = service.autonomous_manager.tick(check_health=False)
    assert len(triggered) == 1
    assert any("Happy Birthday" in msg for msg in spoken)

    # Give submit_job thread a moment to launch play_yt_music and cache track in DB
    import time
    for _ in range(30):
        if opened_urls:
            break
        time.sleep(0.05)
    assert opened_urls[-1] == "https://music.youtube.com/watch?v=bday1234567&autoplay=1"
    cached_track = store.get_yt_track("Happy Birthday song")
    assert cached_track is not None and cached_track["video_id"] == "bday1234567"


def test_concurrent_requests_serialize_and_tts_never_overlaps(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import threading
    import time
    import mongomock

    from config.settings import UltronSettings
    from core.api_server import UltronService
    from core.brain import ChatMessage, UltronBrain
    from core.instant_dataset import InstantDatasetEngine
    from memory.mongo_store import MongoMemoryStore
    from voice.tts import VoiceSynthesizer

    # 1. VoiceSynthesizer playback never overlaps when interrupted by a second speech call
    tts = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    mp3_1 = tmp_path / "one.mp3"
    mp3_2 = tmp_path / "two.mp3"
    mp3_1.write_bytes(b"ID3ONE")
    mp3_2.write_bytes(b"ID3TWO")

    active_count = 0
    max_active = 0
    finished_labels: list[str] = []
    state_lock = threading.Lock()
    first_started = threading.Event()

    def _fake_play(mp3_path: Path, on_playback_start=None) -> None:
        nonlocal active_count, max_active
        if on_playback_start is not None:
            on_playback_start()
        with state_lock:
            active_count += 1
            max_active = max(max_active, active_count)
        try:
            if mp3_path == mp3_1:
                first_started.set()
            deadline = time.monotonic() + 0.4
            while time.monotonic() < deadline and not tts._stop_event.is_set():
                time.sleep(0.01)
        finally:
            with state_lock:
                active_count -= 1

    monkeypatch.setattr(tts, "_play_mp3_blocking", _fake_play)

    second_done = threading.Event()
    tts.speak_prepared_async(mp3_1, "First response", on_finish=lambda: finished_labels.append("first"))
    assert first_started.wait(timeout=1.0)
    tts.speak_prepared_async(
        mp3_2,
        "Second response",
        on_finish=lambda: (finished_labels.append("second"), second_done.set()),
    )
    assert second_done.wait(timeout=2.0)
    assert max_active == 1
    assert finished_labels == ["second"]
    assert tts.is_speaking is False

    # 2. UltronService serializes rapid concurrent commands and only speaks the latest reply
    brain_active = 0
    brain_max = 0
    brain_lock = threading.Lock()
    first_in_brain = threading.Event()

    class _SlowGemini:
        model_name = "gemini-2.5-flash"

        def is_configured(self) -> bool:
            return True

        def is_available(self) -> bool:
            return True

        def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
            nonlocal brain_active, brain_max
            with brain_lock:
                brain_active += 1
                brain_max = max(brain_max, brain_active)
            try:
                msg = messages[-1].content
                if "first slow" in msg:
                    first_in_brain.set()
                    time.sleep(0.15)
                    return "Reply 1 complete."
                return "Reply 2 complete."
            finally:
                with brain_lock:
                    brain_active -= 1

    class _DeadOllama:
        model_name = "llama3.2"

        def probe(self, timeout: float = 0.6):
            return False, []

        def list_models(self, timeout: float = 0.6):
            return []

        def is_available(self) -> bool:
            return False

        def generate(self, messages, system_prompt: str) -> str:
            raise RuntimeError("offline")

    settings = UltronSettings(
        gemini_api_key="test-key",
        ultron_voice_enabled=True,
        ultron_wake_enabled=False,
        ultron_screen_watch_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_serial_test",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(settings=settings, gemini_provider=_SlowGemini(), ollama_provider=_DeadOllama())
    spoken_texts: list[str] = []
    svc_tts = VoiceSynthesizer(cache_dir=tmp_path, enabled=True)
    monkeypatch.setattr(svc_tts, "prepare_audio", lambda text, cache_only=False: (None, spoken_texts.append(text) or text))
    monkeypatch.setattr(svc_tts, "speak_prepared_async", lambda mp3, txt, on_playback_start=None, on_finish=None: (on_playback_start and on_playback_start(), on_finish and on_finish()))

    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        tts=svc_tts,
        start_wake_listener=False,
        start_screen_watcher=False,
        start_warmup=False,
        instant_dataset=InstantDatasetEngine(cache_path=tmp_path / "learned_cache.json"),
    )

    results: list[dict] = []
    t1 = threading.Thread(target=lambda: results.append(service.process_command("first slow question", source="chat")))
    t1.start()
    assert first_in_brain.wait(timeout=1.0)
    t2 = threading.Thread(target=lambda: results.append(service.process_command("second quick question", source="chat")))
    t2.start()
    t1.join(timeout=3.0)
    t2.join(timeout=3.0)

    assert len(results) == 2
    assert brain_max == 1
    assert spoken_texts == ["Reply 2 complete."]







