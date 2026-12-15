"""Phase 19 tests: Bidirectional AnyDesk-style Remote Desktop & Screen Mirroring."""

import base64
import io
from pathlib import Path
import types
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient
import mongomock
from PIL import Image

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.events import EventBus
from core.instant_dataset import InstantDatasetEngine
from core.remote_desktop import RemoteDesktopEngine
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore


class _StubGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    def is_available(self) -> bool:
        return True

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        return "AnyDesk ready, Shannu."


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


class _RecordingController:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def _ok(self, msg: str):
        return types.SimpleNamespace(ok=True, message=msg)

    def click_at_percent(self, x_pct: float, y_pct: float, button: str = "left", clicks: int = 1):
        self.calls.append(("click", {"x_pct": x_pct, "y_pct": y_pct, "button": button, "clicks": clicks}))
        return self._ok("clicked")

    def mouse_move(self, x: int, y: int, duration: float = 0.25):
        self.calls.append(("move", {"x": x, "y": y, "duration": duration}))
        return self._ok("moved")

    def mouse_drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.35, button: str = "left"):
        self.calls.append(("drag", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "button": button}))
        return self._ok("dragged")

    def mouse_scroll(self, clicks: int):
        self.calls.append(("scroll", {"clicks": clicks}))
        return self._ok("scrolled")

    def type_text(self, text: str, press_enter: bool = False):
        self.calls.append(("type_text", {"text": text, "press_enter": press_enter}))
        return self._ok("typed")

    def press_key(self, key: str, presses: int = 1):
        self.calls.append(("key", {"key": key, "presses": presses}))
        return self._ok("key")

    def send_hotkey(self, combo: str):
        self.calls.append(("hotkey", {"combo": combo}))
        return self._ok("hotkey")


def _sample_jpeg_b64(width: int = 360, height: int = 720, color: tuple[int, int, int] = (20, 40, 90)) -> str:
    img = Image.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=60)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _make_service(tmp_path: Path, *, mobile_token: str = "") -> tuple[UltronService, _RecordingController]:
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
        ultron_mobile_lan_enabled=bool(mobile_token),
        ultron_mobile_token=mobile_token,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name="ultron_remotedesk_test",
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
    rec_ctrl = _RecordingController()
    svc.controller = rec_ctrl
    svc.remote_desktop = RemoteDesktopEngine(
        screen_capture_fn=lambda: Image.new("RGB", (1920, 1080), color=(15, 25, 45))
    )
    return svc, rec_ctrl


def test_remote_desktop_engine_unit():
    engine = RemoteDesktopEngine(
        screen_capture_fn=lambda: Image.new("RGB", (1920, 1080), color=(30, 10, 10))
    )
    frame = engine.capture_pc_frame(max_width=640, quality=55)
    assert frame["ok"] is True
    assert frame["width"] == 640
    assert frame["height"] == 360
    assert frame["screen_width"] == 1920
    assert frame["screen_height"] == 1080
    assert frame["jpeg_bytes"][:2] == b"\xff\xd8"
    assert engine.pc_frames_sent == 1

    ctrl = _RecordingController()
    assert engine.dispatch_pc_input({"action": "click", "x": 0.5, "y": 0.25, "button": "right", "clicks": 1}, ctrl)["ok"]
    assert engine.dispatch_pc_input({"action": "move", "x": 0.5, "y": 0.5}, ctrl)["ok"]
    assert engine.dispatch_pc_input({"action": "drag", "x1": 0.1, "y1": 0.1, "x2": 0.8, "y2": 0.8}, ctrl)["ok"]
    assert engine.dispatch_pc_input({"action": "scroll", "clicks": -3}, ctrl)["ok"]
    assert engine.dispatch_pc_input({"action": "type_text", "text": "hello ultron", "press_enter": True}, ctrl)["ok"]
    assert engine.dispatch_pc_input({"action": "key", "key": "enter", "presses": 1}, ctrl)["ok"]
    assert engine.dispatch_pc_input({"action": "hotkey", "combo": "alt+tab"}, ctrl)["ok"]

    assert [name for name, _ in ctrl.calls] == ["click", "move", "drag", "scroll", "type_text", "key", "hotkey"]
    assert ctrl.calls[0][1]["x_pct"] == 50.0
    assert ctrl.calls[0][1]["y_pct"] == 25.0

    # Security lock blocks input
    st = engine.configure_session(emergency_stop=True)
    assert st["allow_pc_control"] is False
    assert st["pc_stream_active"] is False
    blocked = engine.dispatch_pc_input({"action": "click", "x": 0.5, "y": 0.5}, ctrl)
    assert blocked["ok"] is False
    assert blocked["blocked"] is True

    # iPhone mirror frame update & readback
    b64 = _sample_jpeg_b64()
    up = engine.update_iphone_frame(image_b64=f"data:image/jpeg;base64,{b64}", width=360, height=720)
    assert up["ok"] is True
    got = engine.get_iphone_frame()
    assert got["has_frame"] is True
    assert got["width"] == 360
    assert got["height"] == 720


def test_remote_desktop_rest_endpoints_and_chat_shortcut(tmp_path: Path):
    svc, rec_ctrl = _make_service(tmp_path)
    app = create_app(svc)
    with TestClient(app) as client:
        st = client.get("/api/remotedesk/status").json()
        assert st["allow_pc_control"] is True
        assert st["has_iphone_frame"] is False

        # JPEG frame & JSON frame
        jpg = client.get("/api/remotedesk/pc-frame?max_width=800&quality=50")
        assert jpg.status_code == 200
        assert jpg.headers["content-type"].startswith("image/jpeg")
        assert jpg.headers["x-screen-width"] == "1920"
        assert jpg.content[:2] == b"\xff\xd8"

        js = client.get("/api/remotedesk/pc-frame?format=json&max_width=640").json()
        assert js["ok"] is True
        assert js["width"] == 640

        # Dispatch input
        inp = client.post(
            "/api/remotedesk/pc-input",
            json={"action": "click", "x": 0.25, "y": 0.75, "button": "left", "clicks": 2},
        ).json()
        assert inp["ok"] is True
        assert rec_ctrl.calls[-1][0] == "click"
        assert rec_ctrl.calls[-1][1]["clicks"] == 2

        # Upload & readback iPhone mirror frame
        b64 = _sample_jpeg_b64()
        up = client.post(
            "/api/remotedesk/iphone-frame",
            json={"image_b64": b64, "width": 360, "height": 720},
        ).json()
        assert up["ok"] is True
        got = client.get("/api/remotedesk/iphone-frame?format=json").json()
        assert got["has_frame"] is True
        assert got["width"] == 360

        raw_iphone = client.get("/api/remotedesk/iphone-frame?format=jpeg")
        assert raw_iphone.status_code == 200
        assert raw_iphone.content[:2] == b"\xff\xd8"

        # Emergency stop disables control
        emg = client.post("/api/remotedesk/session", json={"emergency_stop": True}).json()
        assert emg["status"]["allow_pc_control"] is False
        denied = client.post("/api/remotedesk/pc-input", json={"action": "key", "key": "enter"}).json()
        assert denied["blocked"] is True

        # Remote iPhone action
        act = client.post("/api/remotedesk/iphone-action", json={"action": "ring_iphone"}).json()
        assert act["ok"] is True
        assert act["action"] == "ring_iphone"

        # Chat shortcut
        chat = client.post("/api/chat", json={"message": "open anydesk", "source": "text"}).json()
        assert chat["ok"] is True
        assert chat["assistant"]["badge"] == "ANYDESK · REMOTE"
        assert chat["assistant"]["provider"] == "remote_desktop"

    svc.shutdown()


def test_remote_desktop_auth_and_direct_ws(tmp_path: Path):
    svc, rec_ctrl = _make_service(tmp_path, mobile_token="ultra-secret-19")
    app = create_app(svc)
    with TestClient(app) as client:
        # Non-loopback client requires X-ULTRON-Token
        with TestClient(app, client=("192.168.1.55", 50000)) as lan_client:
            r_unauth = lan_client.get("/api/remotedesk/status")
            assert r_unauth.status_code == 401
            r_auth = lan_client.get(
                "/api/remotedesk/status",
                headers={"X-ULTRON-Token": "ultra-secret-19"},
            )
            assert r_auth.status_code == 200

        with client.websocket_connect("/ws/direct") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "direct_hello"

            ws.send_json({"type": "pc_frame_request", "max_width": 640, "quality": 50})
            pf = ws.receive_json()
            assert pf["type"] == "pc_frame"
            assert pf["ok"] is True
            assert pf["width"] == 640

            ws.send_json({"type": "pc_input", "action": "hotkey", "combo": "win+d"})
            ack = ws.receive_json()
            assert ack["type"] == "pc_input_ack"
            assert ack["ok"] is True
            assert rec_ctrl.calls[-1] == ("hotkey", {"combo": "win+d"})

            ws.send_json({"type": "iphone_frame", "image_b64": _sample_jpeg_b64(), "width": 360, "height": 720})
            if_ack = ws.receive_json()
            assert if_ack["type"] == "iphone_frame_ack"
            assert if_ack["ok"] is True

    svc.shutdown()


def test_phase19_react_and_ios_integrity():
    root = Path(__file__).resolve().parent.parent

    # React files
    rd_page = (root / "ui" / "src" / "pages" / "RemoteDesktopPage.jsx").read_text(encoding="utf-8")
    sidebar = (root / "ui" / "src" / "components" / "Sidebar.jsx").read_text(encoding="utf-8")
    app_jsx = (root / "ui" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "EMERGENCY STOP" in rd_page
    assert "/api/remotedesk/iphone-action" in rd_page
    assert "glass-card" in rd_page
    assert "btn-danger" in rd_page
    assert "bg-slate-" not in rd_page
    assert "id: 'remotedesk'" in sidebar
    assert "remotedesk_iphone_frame" in app_jsx
    assert "RemoteDesktopPage" in app_jsx

    # iOS files & Xcode 26 safety checks
    ios_root = root / "ios" / "UltronIOS"
    stream_mgr = (ios_root / "Services" / "ScreenStreamManager.swift").read_text(encoding="utf-8")
    remote_view = (ios_root / "Views" / "RemoteDesktopView.swift").read_text(encoding="utf-8")
    models = (ios_root / "Models" / "UltronModels.swift").read_text(encoding="utf-8")
    direct_mgr = (ios_root / "Services" / "DirectLinkManager.swift").read_text(encoding="utf-8")
    client_swift = (ios_root / "Services" / "UltronClient.swift").read_text(encoding="utf-8")
    cmd_center = (ios_root / "Views" / "UltronCommandCenterView.swift").read_text(encoding="utf-8")
    app_swift = (ios_root / "UltronIOSApp.swift").read_text(encoding="utf-8")
    pbxproj = (root / "ios" / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")

    for src in (stream_mgr, remote_view, models, direct_mgr, client_swift, cmd_center, app_swift):
        assert src.count("{") == src.count("}")
        assert "Timer.publish" not in src
        assert "cloudSession.data(for: url" not in src

    assert "UIGraphicsImageRenderer" in stream_mgr
    assert "SpatialTapGesture" in remote_view
    assert "RPSystemBroadcastPickerView" in remote_view
    assert "playHaptic(.tap)" not in remote_view
    assert "@ObservedObject var mirror: ScreenStreamManager" in remote_view
    assert "case remoteDesk = \"AnyDesk\"" in models
    assert "pc_frame_request" in direct_mgr
    assert "iphone_remote_action" in direct_mgr
    assert "probeReachable" in direct_mgr
    assert "5G TUNNEL LIVE" in direct_mgr
    assert "fetchPcRemoteFrame" in client_swift
    assert "case .remoteDesk:" in cmd_center
    assert "screenMirror = ScreenStreamManager()" in app_swift
    assert "syncBroadcastExtensionConfig" in app_swift
    assert "ScreenStreamManager.swift" in pbxproj
    assert "RemoteDesktopView.swift" in pbxproj
    assert "UltronBroadcastConfig.swift" in pbxproj

    # ReplayKit Whole-iPhone Broadcast Extension & Shared App Group
    shared_cfg = (root / "ios" / "Shared" / "UltronBroadcastConfig.swift").read_text(encoding="utf-8")
    sample_handler = (root / "ios" / "UltronBroadcast" / "SampleHandler.swift").read_text(encoding="utf-8")
    project_yml = (root / "ios" / "project.yml").read_text(encoding="utf-8")
    main_entitlements = ET.parse(ios_root / "UltronIOS.entitlements").getroot()
    ext_entitlements = ET.parse(root / "ios" / "UltronBroadcast" / "UltronBroadcast.entitlements").getroot()
    ext_plist = ET.parse(root / "ios" / "UltronBroadcast" / "Info.plist").getroot()

    for src in (shared_cfg, sample_handler):
        assert src.count("{") == src.count("}")
        assert "Timer.publish" not in src

    assert "group.com.shannu.ultron" in shared_cfg
    assert "RPBroadcastSampleHandler" in sample_handler
    assert "/api/remotedesk/iphone-frame" in sample_handler
    assert "UltronBroadcastExtension" in project_yml
    assert "group.com.shannu.ultron" in ET.tostring(main_entitlements, encoding="unicode")
    assert "group.com.shannu.ultron" in ET.tostring(ext_entitlements, encoding="unicode")
    ext_keys = [el.text for el in ext_plist.findall("./dict/key")]
    assert "NSExtension" in ext_keys
    assert "NSCameraUsageDescription" not in ext_keys

    # Preserve Privacy guard: Info.plist still has NO NSCameraUsageDescription
    plist_root = ET.parse(ios_root / "Info.plist").getroot()
    keys = [el.text for el in plist_root.findall("./dict/key")]
    assert "NSFaceIDUsageDescription" in keys
    assert "NSCameraUsageDescription" not in keys
