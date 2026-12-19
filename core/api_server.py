"""FastAPI + WebSocket backend connecting the ULTRON React UI to live Python subsystems."""

from __future__ import annotations

import asyncio
import base64
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
import ctypes
import ctypes.wintypes
from datetime import datetime, timezone
import gc
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import socket
import threading
import time
import uuid
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import psutil
from pydantic import BaseModel, Field

from automation.command_router import CommandRouter
from automation.windows_control import WindowsController
from config.persona import build_greeting, list_personalities, match_personality_switch_command
from config.settings import UltronSettings, get_settings
from core.action_agent import ActionAgent, strip_action_markup
from core.action_predictor import ActionPredictor, is_safe_for_auto_execution
from core.audio_visualizer import AudioVisualizerEngine
from core.autonomous_tasks import AutonomousManager
from core.brain import ChatMessage, ProviderPreference, UltronBrain
from core.call_guardian import CallGuardianEngine
from core.cloud_sync import CloudCoreBridge
from core.comms_hub import CommsHub
from core.continuity_engine import ContinuityEngine
from core.dev_studio import DevStudioEngine, OLLAMA_LAUNCH_TOOLS
from core.device_tracker import DeviceTracker
from core.direct_link import DirectDiscoveryBeacon
from core.events import Event, EventBus, EventType
from core.google_workspace import GoogleWorkspaceService, update_env_file
from core.human_cognition import HumanCognitionEngine, match_operating_mode_command
from core.humanizer import detect_mood, humanize_kb_answer, humanize_reply
from core.instant_dataset import InstantDatasetEngine
from core.logger import get_audit_logger, setup_logging
from core.network_nodes import RemoteNode
from core.personal_kb import PersonalKnowledgeBase
from core.polyglot_mesh import PolyglotMeshEngine
from core.portfolio_engine import PortfolioEngine
from core.reflex_engine import ReflexEngine
from core.remote_desktop import RemoteDesktopEngine
from core.rnd_engine import calculate_circuit, calculate_mechanics, run_simulation, search_arxiv
from core.screen_clipper import ScreenClipperEngine
from core.security import ActionRequest, SecurityGate
from core.self_heal import SelfHealEngine
from core.system_intel import get_system_snapshot
from core.tutor_engine import TutorEngine
from core.ultron_shield import UltronShieldEngine
from core.voice_pipeline import VoicePipelineManager
from core.web_research import research_topic
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore
from voice.listener import WakeWordListener
from voice.stt import SpeechRecognizer
from voice.tts import VoiceSynthesizer
from vision.screen_watcher import ScreenProposal, ScreenWatcher

_log = logging.getLogger("ultron.api")


def _get_local_lan_ip() -> str:
    """Best-effort detection of the active Wi-Fi/LAN IPv4 address for iPhone pairing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    try:
        host_ip = socket.gethostbyname(socket.gethostname())
        if host_ip and not host_ip.startswith("127."):
            return host_ip
    except Exception:
        pass
    return "127.0.0.1"


def _trim_process_memory() -> None:
    """Scale down working-set RAM for ULTRON and child QtWebEngine renderers during sleep."""
    gc.collect()
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [ctypes.wintypes.DWORD, ctypes.wintypes.BOOL, ctypes.wintypes.DWORD]
        kernel32.OpenProcess.restype = ctypes.wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
        psapi.EmptyWorkingSet.argtypes = [ctypes.wintypes.HANDLE]
        psapi.EmptyWorkingSet.restype = ctypes.wintypes.BOOL

        psapi.EmptyWorkingSet(kernel32.GetCurrentProcess())

        # Trim QtWebEngine / Chromium child processes so UI memory scales down too
        proc = psutil.Process()
        for child in proc.children(recursive=True):
            handle = kernel32.OpenProcess(0x0500, False, child.pid)  # PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION
            if handle:
                try:
                    psapi.EmptyWorkingSet(handle)
                finally:
                    kernel32.CloseHandle(handle)
    except Exception:
        pass


class ChatRequest(BaseModel):
    message: str
    attachment_name: str | None = None
    attachment_text: str | None = None
    agent: str | None = None
    source: str = "chat"


class MemoryFactRequest(BaseModel):
    fact: str


class MemoryNameRequest(BaseModel):
    name: str


class ToggleRequest(BaseModel):
    enabled: bool


class AgentRunRequest(BaseModel):
    task: str


class AutomationRequest(BaseModel):
    action: str
    target: str = ""


class SettingsUpdateRequest(BaseModel):
    provider: ProviderPreference | None = None
    stt_language: str | None = None
    wake_word: str | None = None
    tts_voice: str | None = None
    voice_enabled: bool | None = None
    wake_enabled: bool | None = None
    full_autonomous: bool | None = None
    idle_sleep_seconds: int | None = None


class SecurityDecisionRequest(BaseModel):
    approved: bool


class PersonalityRequest(BaseModel):
    personality_id: str


class VisionAnalyzeRequest(BaseModel):
    prompt: str = "Describe what is currently displayed on Shannu's screen."
    image_base64: str | None = None
    mime_type: str = "image/png"


class ScreenWatcherUpdateRequest(BaseModel):
    enabled: bool | None = None
    pause_threshold_seconds: float | None = None
    sample_interval_seconds: float | None = None
    check_now: bool = False


class PredictionExecuteRequest(BaseModel):
    prediction_id: str


class PredictionFeedbackRequest(BaseModel):
    action_key: str
    accepted: bool


class FullControlRequest(BaseModel):
    enabled: bool
    auto_execute_confidence: float | None = None


class GoogleConfigureRequest(BaseModel):
    gmail_address: str | None = None
    gmail_app_password: str | None = None
    calendar_ics_url: str | None = None
    save_to_env: bool = True
    oauth_client_id: str | None = None
    oauth_client_secret: str | None = None


class BriefingRequest(BaseModel):
    mode: Literal["boot", "welcome_back", "manual"] = "manual"


class ResearchRequest(BaseModel):
    query: str
    max_results: int = 5


class RndCalcRequest(BaseModel):
    domain: str = "circuit"
    formula: str
    params: dict[str, Any] = Field(default_factory=dict)


class RndSimRequest(BaseModel):
    kind: str = "damped_oscillator"
    params: dict[str, Any] = Field(default_factory=dict)


class TaskCreateRequest(BaseModel):
    title: str
    delay_minutes: float = 10.0
    command: str = ""
    interval_minutes: int | None = None


class RemoteNodeRequest(BaseModel):
    name: str
    host: str
    port: int = 8765
    protocol: str = "ultron_http"
    username: str = ""
    description: str = ""


class RemoteExecRequest(BaseModel):
    command: str
    action: str = "run_powershell"


class NeuralPulseRequest(BaseModel):
    source: str
    target: str
    label: str = ""
    kind: str = "signal"
    intensity: float = 1.0


class TutorLessonRequest(BaseModel):
    title: str
    rule: str
    category: str = "custom"
    priority: int = 4


class TutorSkillRequest(BaseModel):
    name: str
    triggers: list[str] = Field(default_factory=list)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    description: str = ""
    spoken_reply: str = ""


class MobilePairingRequest(BaseModel):
    lan_enabled: bool | None = None
    rotate_token: bool = False
    save_to_env: bool = True


class VoiceSynthesizeRequest(BaseModel):
    text: str


class MobileMessageIngestRequest(BaseModel):
    app: str = "whatsapp"
    sender: str
    text: str


class GeminiConfigureRequest(BaseModel):
    api_key: str
    model: str | None = None
    save_to_env: bool = True
    verify: bool = True


class DeviceCheckinRequest(BaseModel):
    device_id: str = "iphone-15-shannu"
    name: str = "Shannu's iPhone 15"
    platform: str = "ios"
    lat: float | None = None
    lon: float | None = None
    accuracy_m: float | None = None
    address: str = ""
    location_source: str = "CoreLocation GPS"
    battery_percent: int | None = None
    is_charging: bool | None = None
    network_name: str = ""
    local_ip: str = ""
    status: str = "online"


class DeviceRingRequest(BaseModel):
    target_device_id: str = "windows-laptop"
    message: str = ""


class DeviceCommandRequest(BaseModel):
    target_device_id: str
    action: str = "ring"
    message: str = ""


class CommsWhatsappRequest(BaseModel):
    sender: str
    text: str
    phone: str = ""
    direction: str = "incoming"
    source: str = "iphone"


class CommsCallRequest(BaseModel):
    caller: str
    phone: str = ""
    direction: str = "incoming"
    status: str = "missed"
    note: str = ""
    duration_seconds: int = 0
    source: str = "iphone"


class CommsBusyCallbackRequest(BaseModel):
    caller: str = ""
    phone: str = ""
    custom_message: str = ""
    send_twilio: bool = False


class CommsReadRequest(BaseModel):
    kind: str | None = None


class ClipboardPushRequest(BaseModel):
    text: str
    source: str = "pc"
    kind: str = "text"
    title: str = ""


class TunnelConfigRequest(BaseModel):
    remote_url: str | None = None
    provider: str | None = None
    enabled: bool | None = None


class ProximityConfigRequest(BaseModel):
    enabled: bool | None = None
    away_distance_meters: float | None = None


class ProtocolActivateRequest(BaseModel):
    protocol_id: str
    source: str = "pc"


class MissionStartRequest(BaseModel):
    goal: str
    preset: str = "custom"
    steps: list[str] = Field(default_factory=list)
    source: str = "iphone"
    step_delay_sec: float = 0.25


class VoicemailNoteRequest(BaseModel):
    caller: str = "Caller"
    phone: str = ""
    note: str
    duration_seconds: int = 0
    source: str = "iphone_voicemail"


class RemoteDeskSessionRequest(BaseModel):
    pc_stream_active: bool | None = None
    allow_pc_control: bool | None = None
    iphone_mirror_active: bool | None = None
    target_fps: int | None = None
    emergency_stop: bool = False


class RemotePcInputRequest(BaseModel):
    action: str
    x: float | None = None
    y: float | None = None
    x1: float | None = None
    y1: float | None = None
    x2: float | None = None
    y2: float | None = None
    button: str = "left"
    clicks: int = 1
    dy: float = 0.0
    text: str = ""
    press_enter: bool = False
    key: str = ""
    presses: int = 1
    combo: str = ""


class IphoneFrameUploadRequest(BaseModel):
    image_b64: str
    width: int = 0
    height: int = 0
    source: str = "iphone_15"


class IphoneRemoteActionRequest(BaseModel):
    action: str
    target: str = ""
    text: str = ""


class DevWorkspaceCreateRequest(BaseModel):
    name: str
    template: str = "blank"
    custom_path: str = ""


class DevWorkspaceSelectRequest(BaseModel):
    path: str


class DevFileWriteRequest(BaseModel):
    path: str
    content: str = ""
    workspace: str | None = None


class DevTerminalRequest(BaseModel):
    command: str
    workspace: str | None = None
    timeout: int = 60


class DevOllamaLaunchRequest(BaseModel):
    tool_id: str
    workspace: str | None = None
    model: str | None = None
    config_only: bool = False
    auto_yes: bool = False


class DevOllamaPullRequest(BaseModel):
    model: str


class DevModelSelectRequest(BaseModel):
    provider: str = "orchestrator"
    model_id: str = "orchestrator"
    effort: str = "high"


class DevBuildStartRequest(BaseModel):
    goal: str
    workspace: str | None = None
    effort: str = "high"
    max_steps: int = 8


class DevAskRequest(BaseModel):
    question: str
    workspace: str | None = None
    active_file: str | None = None
    effort: str = "high"


class PortfolioUpdateRequest(BaseModel):
    monogram: str | None = None
    display_name: str | None = None
    handle: str | None = None
    role: str | None = None
    tagline: str | None = None
    availability: str | None = None
    location: str | None = None
    education: str | None = None
    github_url: str | None = None
    email: str | None = None
    linkedin_url: str | None = None
    about_bio: str | None = None
    theme: str | None = None


class PortfolioSyncRequest(BaseModel):
    username: str | None = None


class PortfolioDispatchRequest(BaseModel):
    sender: str = "Visitor"
    contact: str = ""
    message: str


class TutorKbAddRequest(BaseModel):
    question: str
    answer: str
    category: str = "custom"
    tags: list[str] = Field(default_factory=list)


class TutorKbTestRequest(BaseModel):
    question: str
    category: str | None = None


class VisualizerToggleRequest(BaseModel):
    enabled: bool = True
    source: str = "auto"


class ScreenClipRequest(BaseModel):
    mode: str = "auto"
    prompt: str = ""
    active_window: str = ""


class TextClipRequest(BaseModel):
    title: str = ""
    text: str
    category: str = "notes"


class OperatingModeRequest(BaseModel):
    mode: str


class CommSettingsRequest(BaseModel):
    quiet_mode: bool | None = None
    speaking_speed: str | None = None
    language: str | None = None
    face_consent_enabled: bool | None = None


class EpisodicMemoryRequest(BaseModel):
    event: str
    emotion: str = "neutral"
    importance: float = 0.7
    tags: list[str] = Field(default_factory=list)


class GraphTripleRequest(BaseModel):
    subject: str
    relation: str
    object: str
    confidence: float = 0.9


class ProceduralSkillRequest(BaseModel):
    name: str
    trigger: str = ""
    steps: list[str]


class ContactAddRequest(BaseModel):
    name: str
    relation: str = "friend"
    style: str = "casual"
    language: str = "en"
    privacy_level: str = "close"
    notes: str = ""


class SpeakerSetRequest(BaseModel):
    name: str


class DraftMessageRequest(BaseModel):
    recipient: str
    intent: str
    formality: str = "auto"
    language: str = "en"


class MeetingSummaryRequest(BaseModel):
    transcript: str


class IndependentPlanRequest(BaseModel):
    goal: str
    context: str = ""


class ReflectionRequest(BaseModel):
    title: str
    outcome: str
    success: bool = True
    lesson: str = ""


class HabitRunRequest(BaseModel):
    slot: str = "auto"


class CuriosityRequest(BaseModel):
    topic: str
    run_now: bool = True


class SenseAnalyzeRequest(BaseModel):
    task: str = "scene"


class PolyglotAuditRequest(BaseModel):
    command: str


class PolyglotIkRequest(BaseModel):
    x: float = 10.0
    y: float = 10.0
    l1: float = 10.0
    l2: float = 10.0


class PolyglotKalmanRequest(BaseModel):
    readings: list[float]


class PolyglotProbeRequest(BaseModel):
    targets: list[str] = Field(default_factory=lambda: ["127.0.0.1:8765", "127.0.0.1:11434"])


class PolyglotWindowsInspectRequest(BaseModel):
    action: str = "active-window"


class ShieldPostureRequest(BaseModel):
    posture: str


class ShieldPermissionRequest(BaseModel):
    max_auto_level: int


class ShieldAiScanRequest(BaseModel):
    text: str
    source: str = "chat"


class ShieldFileScanRequest(BaseModel):
    filename: str = "upload.txt"
    content: str


class ShieldEventIngestRequest(BaseModel):
    source: str = "suricata"
    event_type: str = "suspicious_connection"
    device: str = "Windows Laptop"
    severity: str = "medium"
    details: str = ""
    indicator: str = ""


class ShieldProposalResolveRequest(BaseModel):
    approved: bool


class ShieldIntegrityRequest(BaseModel):
    reset_baseline: bool = False


class ShieldSelfProtectionRequest(BaseModel):
    enabled: bool
    reason: str = ""


class ShieldIocRequest(BaseModel):
    indicator: str
    kind: str = "ip"
    severity: str = "high"
    source: str = "owner"
    note: str = ""


class CloudConfigRequest(BaseModel):
    cloud_url: str | None = None
    device_token: str | None = None
    inference_backend: str | None = None
    vllm_model: str | None = None


class CloudHandoffRequest(BaseModel):
    from_device: str = "windows-pc"
    to_device: str = "iphone-15"
    topic: str
    summary: str = ""
    messages: list[dict[str, Any]] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)


class CloudMemorySyncRequest(BaseModel):
    content: str
    category: str = "personal"
    source_device: str = "windows-pc"


class CloudNotifyMobileRequest(BaseModel):
    title: str
    body: str
    priority: str = "normal"


class CloudRoutePreviewRequest(BaseModel):
    internet_available: bool = True
    laptop_online: bool = True
    task_type: str = "general"


class CallGuardianConfigRequest(BaseModel):
    enabled: bool | None = None
    owner_name: str | None = None
    forwarding_number: str | None = None
    voice_name: str | None = None
    tier_greetings: dict[str, str] | None = None


class CallGuardianContactRequest(BaseModel):
    name: str
    phone: str = ""
    tier: str = "vip"
    custom_greeting: str = ""
    notes: str = ""


class CallGuardianSimulateRequest(BaseModel):
    caller_name: str = "Unknown Caller"
    phone: str = ""
    transcript: str = ""
    trigger: str = "volume_button_silence"


class CallGuardianCallbackResolveRequest(BaseModel):
    status: str = "completed"


class ReflexTestRequest(BaseModel):
    text: str


class VoicePipelineConfigRequest(BaseModel):
    mic_device_index: int | None = None
    mic_device_name: str | None = None
    sensitivity: float | None = None
    frame_size: int | None = None
    silence_timeout_ms: int | None = None
    streaming_tts_enabled: bool | None = None
    noise_suppression: bool | None = None


def _default_agents() -> list[dict[str, Any]]:
    return [
        {
            "id": "research",
            "name": "Research Agent",
            "capability": "preview",
            "active": False,
            "status": "STANDBY",
            "description": "Synthesizes structured technical briefings and comparative analyses via ULTRON's neural core.",
            "tasks": [],
        },
        {
            "id": "coding",
            "name": "Coding Agent",
            "capability": "live",
            "active": True,
            "status": "READY",
            "description": "Architects, refactors, and debugs Python, React, and system automation code.",
            "tasks": [],
        },
        {
            "id": "computer_control",
            "name": "Computer Control Agent",
            "capability": "live",
            "active": True,
            "status": "READY",
            "description": "Launches Windows apps, manages volume/media, locks workstation, and executes SecurityGate-protected actions.",
            "tasks": [],
        },
        {
            "id": "vision",
            "name": "Vision Agent",
            "capability": "live",
            "active": False,
            "status": "STANDBY",
            "description": "Captures live desktop screenshots via WindowsController for visual inspection.",
            "tasks": [],
        },
        {
            "id": "automation",
            "name": "Automation Agent",
            "capability": "live",
            "active": True,
            "status": "READY",
            "description": "Routes natural commands into deterministic Windows workflows and file/folder actions.",
            "tasks": [],
        },
        {
            "id": "data_analysis",
            "name": "Data Analysis Agent",
            "capability": "preview",
            "active": False,
            "status": "STANDBY",
            "description": "Analyzes logs, telemetry trends, and structured datasets through ULTRON's reasoning engine.",
            "tasks": [],
        },
    ]


class UltronService:
    """Thread-safe coordinator bridging ULTRON Python subsystems with FastAPI & WebSockets."""

    def __init__(
        self,
        settings: UltronSettings | None = None,
        event_bus: EventBus | None = None,
        memory_store: MongoMemoryStore | None = None,
        brain: UltronBrain | None = None,
        tts: VoiceSynthesizer | None = None,
        stt: SpeechRecognizer | None = None,
        start_wake_listener: bool = True,
        seed_admin: bool = True,
        start_warmup: bool = True,
        instant_dataset: InstantDatasetEngine | None = None,
        start_screen_watcher: bool = False,
    ) -> None:
        self.settings = settings or get_settings()
        setup_logging(self.settings.logs_dir, self.settings.ultron_log_level)
        audit_logger = get_audit_logger(self.settings.logs_dir)

        self.event_bus = event_bus or EventBus()
        self.memory_store = memory_store or MongoMemoryStore(
            uri=self.settings.mongodb_uri,
            db_name=self.settings.mongodb_db_name,
            fallback_path=self.settings.data_dir / "memory_fallback.json",
        )
        if seed_admin:
            admin_name = (
                "Shannu"
                if self.settings.ultron_user_name.strip().lower() in {"", "operator"}
                else self.settings.ultron_user_name.strip()
            )
            self.memory_store.ensure_admin_profile(admin_name)
        self.memory_manager = MemoryManager(store=self.memory_store, event_bus=self.event_bus)

        self.security_gate = SecurityGate(
            event_bus=self.event_bus,
            approval_handler=self.request_approval_blocking,
            require_medium_approval=self.settings.require_approval_for_medium,
            require_high_approval=self.settings.require_approval_for_high,
            audit_logger=audit_logger,
        )

        self.brain = brain or UltronBrain(
            settings=self.settings,
            event_bus=self.event_bus,
            memory_manager=self.memory_manager,
        )
        self.controller = WindowsController(
            security_gate=self.security_gate,
            data_dir=self.settings.data_dir,
            memory_manager=self.memory_manager,
            event_bus=self.event_bus,
        )
        self.instant_dataset = instant_dataset or InstantDatasetEngine(
            cache_path=self.settings.data_dir / "learned_dataset_cache.json"
        )
        self.instant_dataset.sanitize_cache()
        data_root = (
            memory_store._fallback_path.parent
            if memory_store is not None and hasattr(memory_store, "_fallback_path")
            else self.settings.data_dir
        )
        tasks_path = data_root / "scheduled_tasks.json"
        self.device_tracker = DeviceTracker(
            storage_path=data_root / "device_tracker.json",
            allow_network_geo=start_warmup,
        )
        self.comms_hub = CommsHub(storage_path=data_root / "comms_hub.json")
        self.tutor_engine = TutorEngine(curriculum_path=data_root / "ultron_curriculum.json")
        if hasattr(self.brain, "set_tutor_engine"):
            self.brain.set_tutor_engine(self.tutor_engine)
        self.personal_kb = PersonalKnowledgeBase(storage_path=data_root / "shannu_personal_kb.json")
        if hasattr(self.brain, "set_personal_kb"):
            self.brain.set_personal_kb(self.personal_kb)
        if seed_admin:
            for core_fact in (
                "Shannu (Shanmukh Varanasi) studies B.Tech Computer Science & Engineering at KL University Hyderabad (KLH, ID 2520030341).",
                "GitHub profile is https://github.com/vgshanmukhasai-netizen with 33 repos including U.L.T.R.O.N, AWS Cold-Chain Monitor, ESD-IOT, and DBMS Hackathon.",
                "Completed a 4-task CyberSecurity Internship and builds full-stack AI, Cloud IoT, C Systems, and Java AOOP/DSA projects.",
            ):
                self.memory_store.add_fact(core_fact)
        self.continuity = ContinuityEngine(
            storage_path=data_root / "continuity_state.json",
            on_lock_pc=self.controller.lock_screen,
            on_pause_media=lambda: self.controller.media_control("play_pause"),
            on_switch_personality=self.set_personality,
            on_mission_update=lambda m: self.broadcast({"type": "mission_update", "mission": m}),
            on_protocol_activated=lambda p: self.broadcast({"type": "protocol_update", "protocol": p}),
            allow_os_clipboard=start_warmup,
        )
        self.remote_desktop = RemoteDesktopEngine()
        self.dev_studio = DevStudioEngine(
            storage_path=data_root / "dev_studio.json",
            workspaces_root=data_root.parent / "projects",
            on_event=self.broadcast,
            ollama_base_url=self.settings.ollama_base_url,
        )
        self.portfolio = PortfolioEngine(storage_path=data_root / "portfolio.json")
        self.audio_visualizer = AudioVisualizerEngine(on_spectrum=self.broadcast)
        self.screen_clipper = ScreenClipperEngine(
            storage_path=data_root / "screen_notes_vault.json",
            clips_dir=data_root / "clips",
        )
        self.cognition = HumanCognitionEngine(storage_path=data_root / "human_cognition.json")
        if hasattr(self.brain, "set_cognition_engine"):
            self.brain.set_cognition_engine(self.cognition)
        self.polyglot_mesh = PolyglotMeshEngine(project_root=Path(__file__).resolve().parent.parent)
        self.shield = UltronShieldEngine(
            storage_path=data_root / "ultron_shield.json",
            project_root=Path(__file__).resolve().parent.parent,
        )
        self.cloud_bridge = CloudCoreBridge(storage_path=data_root / "cloud_core_state.json")
        self.call_guardian = CallGuardianEngine(storage_path=data_root / "call_guardian.json")
        self.reflex_engine = ReflexEngine()
        self.voice_pipeline = VoicePipelineManager(storage_path=data_root / "voice_pipeline.json")
        self.self_heal = SelfHealEngine(storage_path=data_root / "self_heal.json")
        self.autonomous_manager = AutonomousManager(
            store_path=tasks_path,
            on_notify=self._handle_autonomous_notification,
            on_speak=self._speak_autonomous_alert,
            on_execute_command=lambda cmd: self.process_command(cmd, source="autonomous"),
            birthday_provider=self._get_birthday_info,
            start_monitor=start_warmup,
            memory_store=self.memory_store,
        )
        self.router = CommandRouter(
            controller=self.controller,
            memory_manager=self.memory_manager,
            autonomous_manager=self.autonomous_manager,
        )
        self.google_workspace = GoogleWorkspaceService(settings=self.settings)
        self.action_agent = ActionAgent(
            controller=self.controller,
            brain=self.brain,
            autonomous_manager=self.autonomous_manager,
            on_holo_control=lambda cmd: self.broadcast({"type": "holo_control", "data": cmd}),
            google_workspace=self.google_workspace,
        )

        self.tts = tts or VoiceSynthesizer(
            cache_dir=self.settings.data_dir,
            voice=self.settings.ultron_tts_voice,
            rate=self.settings.ultron_tts_rate,
            pitch=self.settings.ultron_tts_pitch,
            enabled=self.settings.ultron_voice_enabled,
            event_bus=self.event_bus,
        )
        self.stt = stt or SpeechRecognizer(
            language=self.settings.ultron_stt_language,
            wake_word=self.settings.ultron_wake_word,
            event_bus=self.event_bus,
        )

        self._is_listening = False
        self._is_processing = False
        self._is_sleeping = False
        self._last_activity_at = time.monotonic()
        self._email_read_offer_at = 0.0
        self._last_system_greeting_at = -1e9
        self._lock = threading.RLock()
        self._command_lock = threading.RLock()
        self._command_seq = 0
        self._pending_commands = 0
        self._agents = _default_agents()
        self._activities: deque[dict[str, Any]] = deque(maxlen=40)
        self._neural_pulses: deque[dict[str, Any]] = deque(maxlen=40)
        self._mobile_messages: deque[dict[str, Any]] = deque(maxlen=30)
        self._pending_approvals: dict[str, dict[str, Any]] = {}
        self._ws_clients: set[WebSocket] = set()
        self._direct_clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self.direct_beacon = DirectDiscoveryBeacon(
            http_port=int(getattr(self.settings, "ultron_api_port", 8765) or 8765),
            lan_ip_provider=_get_local_lan_ip,
        )
        if start_warmup and self.settings.ultron_mobile_lan_enabled:
            self.direct_beacon.start()

        self._on_summon: Callable[[], None] | None = None
        self._on_window_action: Callable[[str], Any] | None = None
        self._on_power_state: Callable[[bool], None] | None = None

        self.wake_listener = WakeWordListener(
            recognizer=self.stt,
            wake_word=self.settings.ultron_wake_word,
            on_wake=self._handle_wake_triggered,
            on_command=self._handle_wake_command,
            on_sleep=self._handle_wake_sleep,
            on_level=lambda lvl: self.broadcast({"type": "voice_level", "level": lvl}),
            is_paused=lambda: self._is_listening or self._is_processing or self.tts.in_echo_cooldown(0.9),
            is_echo=self.tts.is_echo_of_tts,
            is_sleeping=lambda: self._is_sleeping,
        )

        self.action_predictor = ActionPredictor(memory_store=self.memory_store)

        self.screen_watcher = ScreenWatcher(
            analyze_frame=lambda prompt, img, mime: self.brain.analyze_image(prompt, img, mime_type=mime),
            on_proposal=self._handle_screen_proposal,
            is_paused=lambda: (
                self._is_sleeping
                or self._is_listening
                or self._is_processing
                or self.tts.is_speaking
            ),
            sample_interval_seconds=self.settings.ultron_screen_watch_interval_seconds,
            pause_threshold_seconds=self.settings.ultron_screen_pause_seconds,
            on_window_change=self._handle_window_change,
            context_provider=self.action_predictor.format_context_for_vision,
        )

        self._subscribe_events()
        self.record_activity("ULTRON OS command core initialized", "system")

        if start_wake_listener and self.settings.ultron_wake_enabled:
            self.stt.warm_up_whisper_async(
                on_ready=lambda ok: self.record_activity(
                    f"Voice engine ready ({self.stt.engine_name})" if ok else "Voice engine using Google STT fallback",
                    "voice",
                )
            )
            if self.tts.enabled:
                threading.Thread(
                    target=lambda: self.tts.prepare_audio("Yes, Shannu?"),
                    daemon=True,
                    name="ultron-tts-prewarm",
                ).start()
            self.wake_listener.start()
        if start_screen_watcher and self.settings.ultron_screen_watch_enabled:
            self.screen_watcher.start()
        if start_warmup:
            self.brain.warm_up_async(on_ready=self._on_brain_warmup_complete)

    def _on_brain_warmup_complete(self, state: str) -> None:
        label = {
            "gemini_ready": "Neural uplink warm -> GEMINI linked",
            "ollama_ready": "Local neural weights loaded -> OLLAMA ready",
            "dataset_only": "Instant startup dataset active (offline mode)",
        }.get(state, f"Brain warmup -> {state}")
        self.record_activity(label, "brain")
        if self._ws_clients:
            self.broadcast({"type": "telemetry", "data": self.get_telemetry_payload()})

    def _handle_autonomous_notification(self, title: str, message: str, category: str) -> None:
        self.record_activity(f"{title}: {message}", category)
        self.broadcast(
            {
                "type": "notification",
                "data": {"title": title, "message": message, "category": category},
            }
        )
        if category in {"birthday", "alarm", "reminder"}:
            self.broadcast(
                {
                    "type": "assistant_message",
                    "message": {
                        "id": uuid.uuid4().hex[:8],
                        "role": "assistant",
                        "content": message,
                        "badge": f"ULTRON · {category.upper()}",
                        "provider": "autonomous",
                        "model": category,
                        "latency_ms": 0,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                }
            )

    def _speak_autonomous_alert(self, spoken_text: str) -> None:
        if not self.tts.enabled or not spoken_text.strip():
            return
        mp3_path, spoken = self.tts.prepare_audio(spoken_text)
        self.tts.speak_prepared_async(mp3_path, spoken)

    def _emit_and_speak_reply(
        self,
        assistant_msg: dict[str, Any],
        extend_convo: bool = False,
        speak: bool = True,
    ) -> None:
        reply_text = str(assistant_msg.get("content") or "")
        if speak and self.tts.enabled and reply_text.strip():
            mp3_path, spoken = self.tts.prepare_audio(reply_text)
            self.tts.speak_prepared_async(
                mp3_path,
                spoken,
                on_playback_start=lambda: self.broadcast({"type": "assistant_message", "message": assistant_msg}),
                on_finish=(
                    (lambda: self.wake_listener.extend_conversation(18.0))
                    if (extend_convo and self.wake_listener.is_running)
                    else None
                ),
            )
        else:
            self.broadcast({"type": "voice_state", "state": "idle"})
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            if extend_convo and self.wake_listener.is_running:
                self.wake_listener.extend_conversation(18.0)

    def trigger_system_greeting(
        self,
        mode: Literal["boot", "welcome_back", "manual"] = "boot",
        force: bool = False,
    ) -> dict[str, Any]:
        """Deliver a boot or welcome-back greeting with unread Gmail count and Calendar summary."""
        now = time.monotonic()
        with self._lock:
            if not force and mode == "welcome_back" and (now - self._last_system_greeting_at) < 15.0:
                return {"ok": True, "skipped": True, "reason": "debounced"}
            self._last_system_greeting_at = now

        self.touch_activity()
        profile = self.memory_manager.get_profile()
        briefing = self.google_workspace.build_briefing_summary(
            operator_name=profile.operator_name or "Shannu",
            mode=mode,
        )
        if briefing.get("has_unread_offer"):
            self._email_read_offer_at = time.monotonic()

        badge_map = {
            "boot": "ULTRON · STARTUP BRIEFING",
            "welcome_back": "ULTRON · WELCOME BACK",
            "manual": "ULTRON · BRIEFING",
        }
        assistant_msg = {
            "id": uuid.uuid4().hex[:8],
            "role": "assistant",
            "content": briefing["text"],
            "badge": badge_map.get(mode, "ULTRON · BRIEFING"),
            "provider": "google",
            "model": mode,
            "latency_ms": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.record_activity(f"Delivered {mode} briefing", "system")
        self._emit_and_speak_reply(assistant_msg, extend_convo=bool(briefing.get("has_unread_offer")))
        return {"ok": True, "briefing": briefing, "assistant": assistant_msg}

    def _broadcast_predictions(self, active_window: str = "") -> None:
        win = active_window or str(self.screen_watcher.get_status().get("active_window") or "")
        preds = [p.model_dump(mode="json") for p in self.action_predictor.predict_next(active_window=win, limit=3)]
        if preds:
            self.emit_neural_pulse(
                "ultron_core",
                "predictor",
                f"Next: {str(preds[0].get('title', 'action'))[:48]}",
                "cognition",
                0.75,
            )
        self.broadcast(
            {
                "type": "predictions_update",
                "predictions": preds,
                "metrics": self.action_predictor.get_metrics(),
            }
        )

    def _handle_window_change(self, window_title: str) -> None:
        self.action_predictor.record_window(window_title)
        self._broadcast_predictions(active_window=window_title)

    def set_full_control(
        self,
        enabled: bool,
        auto_execute_confidence: float | None = None,
    ) -> dict[str, Any]:
        flag = bool(enabled)
        self.settings.ultron_full_control_auto_complete = flag
        if auto_execute_confidence is not None:
            self.settings.ultron_auto_execute_confidence = max(0.5, min(0.99, float(auto_execute_confidence)))
        self.security_gate.set_policy(require_medium_approval=False, require_high_approval=not flag)
        if flag:
            self.settings.ultron_screen_watch_enabled = True
        self.record_activity(
            f"Full Control Mode -> {'ENABLED (Auto-Complete + Admin Override)' if flag else 'SUPERVISED (Permission Required)'}",
            "security",
        )
        telemetry = self.get_telemetry_payload()
        self.broadcast({"type": "telemetry", "data": telemetry})
        return {
            "ok": True,
            "full_control_auto": self.settings.ultron_full_control_auto_complete,
            "auto_execute_confidence": self.settings.ultron_auto_execute_confidence,
            "security": telemetry["security"],
            "predictor": telemetry["predictor"],
        }

    def _handle_screen_proposal(self, proposal: ScreenProposal) -> None:
        sec_policy = self.security_gate.get_policy()
        if (
            self.settings.ultron_full_control_auto_complete
            and sec_policy.get("full_autonomous")
            and proposal.confidence >= self.settings.ultron_auto_execute_confidence
            and is_safe_for_auto_execution(proposal.actions)
        ):
            self.record_activity(
                f"Full Control auto-executing ({int(round(proposal.confidence * 100))}%): {proposal.suggestion_title}",
                "vision",
            )
            self.resolve_screen_proposal(proposal.proposal_id, approved=True, auto_executed=True)
            return

        self.record_activity(
            f"Screen Copilot paused detection: {proposal.suggestion_title}",
            "vision",
        )
        self.broadcast({"type": "screen_proposal", "data": proposal.model_dump(mode="json")})
        conf_pct = int(round((proposal.confidence or 0.78) * 100))
        chat_text = (
            f"I noticed you paused on **{proposal.active_window}** ({conf_pct}% confidence) — {proposal.explanation}\n"
            f"Proposed: **{proposal.suggestion_title}**\n"
            "Click **Allow & Complete** or say/type `yes` to let me finish it, or `no` to dismiss."
        )
        self.broadcast(
            {
                "type": "assistant_message",
                "message": {
                    "id": f"prop-{proposal.proposal_id}",
                    "role": "assistant",
                    "content": chat_text,
                    "badge": "SCREEN COPILOT · PERMISSION REQUIRED",
                    "provider": "vision",
                    "model": "screen-copilot",
                    "latency_ms": 0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            }
        )
        if self.tts.enabled:
            spoken = f"Hey Shannu, noticed you paused on {proposal.active_window}. Want me to {proposal.suggestion_title}? Click Allow or say yes."
            mp3_path, clean_spoken = self.tts.prepare_audio(spoken)
            self.tts.speak_prepared_async(mp3_path, clean_spoken)

    def resolve_screen_proposal(
        self,
        proposal_id: str,
        approved: bool,
        auto_executed: bool = False,
    ) -> dict[str, Any]:
        proposal = self.screen_watcher.resolve_proposal(proposal_id, approved=approved)
        if proposal is None:
            return {"ok": False, "error": "Proposal not found or already resolved"}

        action_key = proposal.action_key or proposal.suggestion_title

        if not approved:
            self.action_predictor.record_feedback(action_key, accepted=False, auto_executed=False)
            self.broadcast(
                {
                    "type": "screen_proposal_resolved",
                    "proposal_id": proposal.proposal_id,
                    "status": "dismissed",
                }
            )
            self._broadcast_predictions(active_window=proposal.active_window)
            self.record_activity(f"Screen Copilot dismissed: {proposal.suggestion_title}", "vision")
            return {
                "ok": True,
                "status": "dismissed",
                "proposal": proposal.model_dump(mode="json"),
            }

        ui_tools = {
            "type_text",
            "press_key",
            "press_hotkey",
            "mouse_click",
            "click_at_percent",
            "mouse_drag",
            "mouse_move",
            "mouse_scroll",
            "browser_control",
        }
        if proposal.active_window and proposal.actions:
            first_tool = str(proposal.actions[0].get("tool", "")).strip().lower()
            if first_tool in ui_tools:
                try:
                    self.controller.focus_window(proposal.active_window)
                    time.sleep(0.35)
                except Exception:
                    pass

        results = []
        for item in proposal.actions:
            tool = str(item.get("tool", "")).strip()
            args = item.get("args") if isinstance(item.get("args"), dict) else {}
            if tool:
                results.append(self.action_agent.execute_tool(tool, args))

        all_ok = bool(results) and all(r.success for r in results)
        proposal.status = "executed" if all_ok else "failed"
        self.action_predictor.record_action(
            action_key=action_key,
            title=proposal.suggestion_title,
            actions=proposal.actions,
            context_window=proposal.active_window,
        )
        self.action_predictor.record_feedback(action_key, accepted=True, auto_executed=auto_executed)
        self.broadcast(
            {
                "type": "screen_proposal_resolved",
                "proposal_id": proposal.proposal_id,
                "status": proposal.status,
            }
        )
        self._broadcast_predictions(active_window=proposal.active_window)
        summary_lines = ActionAgent.format_results_for_user(results) or "Action completed."
        conf_pct = int(round((proposal.confidence or 0.78) * 100))
        if auto_executed:
            reply_text = f"Auto-completed **{proposal.suggestion_title}** ({conf_pct}% confidence):\n{summary_lines}"
            badge = "SCREEN COPILOT · AUTO-EXECUTED" if all_ok else "SCREEN COPILOT · PARTIAL"
        else:
            reply_text = f"Completed **{proposal.suggestion_title}**:\n{summary_lines}"
            badge = "SCREEN COPILOT · COMPLETED" if all_ok else "SCREEN COPILOT · PARTIAL"
        self.record_activity(f"Screen Copilot {proposal.status}: {proposal.suggestion_title}", "vision")
        assistant_msg = {
            "id": uuid.uuid4().hex[:8],
            "role": "assistant",
            "content": reply_text,
            "badge": badge,
            "provider": "vision",
            "model": "screen-copilot",
            "latency_ms": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.broadcast({"type": "assistant_message", "message": assistant_msg})
        if self.tts.enabled:
            mp3_path, clean_spoken = self.tts.prepare_audio(f"Done, Shannu. {proposal.suggestion_title}.")
            self.tts.speak_prepared_async(mp3_path, clean_spoken)
        return {
            "ok": True,
            "status": proposal.status,
            "auto_executed": auto_executed,
            "results": [r.model_dump() for r in results],
            "proposal": proposal.model_dump(mode="json"),
            "assistant": assistant_msg,
        }

    def execute_prediction(self, prediction_id: str) -> dict[str, Any]:
        pred = self.action_predictor.get_prediction(prediction_id)
        if pred is None:
            return {"ok": False, "error": "Prediction expired or not found"}

        results = []
        for item in pred.actions:
            tool = str(item.get("tool", "")).strip()
            args = item.get("args") if isinstance(item.get("args"), dict) else {}
            if tool:
                results.append(self.action_agent.execute_tool(tool, args))

        all_ok = bool(results) and all(r.success for r in results)
        win = str(self.screen_watcher.get_status().get("active_window") or "")
        self.action_predictor.record_action(
            action_key=pred.action_key,
            title=pred.title,
            actions=pred.actions,
            context_window=win,
        )
        self.action_predictor.record_feedback(pred.action_key, accepted=True, auto_executed=False)
        self.emit_neural_pulse("predictor", "action_agent", f"Executing {pred.title[:48]}", "execution", 1.15)
        self._broadcast_predictions(active_window=win)

        summary_lines = ActionAgent.format_results_for_user(results) or "Action completed."
        reply_text = f"Executed predicted action **{pred.title}**:\n{summary_lines}"
        assistant_msg = {
            "id": uuid.uuid4().hex[:8],
            "role": "assistant",
            "content": reply_text,
            "badge": "PREDICTOR · EXECUTED" if all_ok else "PREDICTOR · PARTIAL",
            "provider": "predictor",
            "model": pred.source,
            "latency_ms": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.broadcast({"type": "assistant_message", "message": assistant_msg})
        self.record_activity(f"Executed predicted action: {pred.title}", "automation")
        return {
            "ok": all_ok,
            "prediction": pred.model_dump(mode="json"),
            "results": [r.model_dump() for r in results],
            "assistant": assistant_msg,
        }

    def execute_tutor_skill(self, skill_id: str, speak: bool = True) -> dict[str, Any]:
        skill = self.tutor_engine.get_skill(skill_id)
        if skill is None:
            return {"ok": False, "error": "Skill not found"}

        self.emit_neural_pulse("ultron_core", "action_agent", f"Skill: {skill.name}", "execution", 1.2)
        results = []
        for item in skill.actions:
            tool = str(item.get("tool", "")).strip()
            args = item.get("args") if isinstance(item.get("args"), dict) else {}
            if tool:
                dst = "google_workspace" if ("gmail" in tool or "calendar" in tool) else "os_control"
                res = self.action_agent.execute_tool(tool, args)
                results.append(res)
                self.emit_neural_pulse("action_agent", dst, tool[:48], "execution", 1.0 if res.success else 0.7)

        all_ok = bool(results) and all(r.success for r in results)
        updated_skill = self.tutor_engine.record_skill_run(skill.id) or skill
        win = str(self.screen_watcher.get_status().get("active_window") or "")
        self.action_predictor.record_action(
            action_key=f"tutor_{skill.id}",
            title=skill.name,
            actions=skill.actions,
            context_window=win,
        )
        self._broadcast_predictions(active_window=win)

        outcomes = ActionAgent.format_results_for_user(results) or "Done, Shannu."
        reply_text = (
            f"{skill.spoken_reply}\n\n{outcomes}"
            if (skill.spoken_reply and outcomes)
            else (skill.spoken_reply or outcomes)
        )
        assistant_msg = {
            "id": uuid.uuid4().hex[:8],
            "role": "assistant",
            "content": reply_text,
            "badge": f"TUTOR SKILL · {skill.name.upper()}" if all_ok else f"TUTOR SKILL · PARTIAL",
            "provider": "tutor",
            "model": skill.id,
            "latency_ms": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.record_activity(f"Ran taught skill: {skill.name}", "automation")
        self._emit_and_speak_reply(assistant_msg, extend_convo=False, speak=speak)
        return {
            "ok": all_ok,
            "skill": updated_skill.model_dump(mode="json"),
            "results": [r.model_dump() for r in results],
            "assistant": assistant_msg,
        }

    def _get_birthday_info(self) -> tuple[str, str, str] | None:
        bday = self.memory_manager.get_birthday()
        if bday is None:
            return None
        mm_dd, pretty = bday
        profile = self.memory_manager.get_profile()
        return mm_dd, pretty, profile.operator_name or "Shannu"

    @property
    def is_sleeping(self) -> bool:
        return self._is_sleeping

    def touch_activity(self) -> None:
        self._last_activity_at = time.monotonic()

    def attach_shell_callbacks(
        self,
        on_summon: Callable[[], None] | None = None,
        on_window_action: Callable[[str], Any] | None = None,
        on_power_state: Callable[[bool], None] | None = None,
    ) -> None:
        self._on_summon = on_summon
        self._on_window_action = on_window_action
        self._on_power_state = on_power_state

    def enter_sleep_mode(self, reason: str = "manual", speak: bool = False) -> dict[str, Any]:
        """Scale down ULTRON CPU/GPU/RAM into low-power sleep while listening for 'wake up'."""
        with self._lock:
            already = self._is_sleeping
            self._is_sleeping = True

        self.wake_listener.exit_conversation()
        if not already:
            self.brain.unload_local_model_async()
            self.tts._phrase_cache.clear()
            self.record_activity(f"Scaled down into low-power sleep ({reason})", "system")

        self.broadcast({"type": "power_state", "sleeping": True, "reason": reason})
        self.broadcast({"type": "voice_state", "state": "sleeping"})

        def _finalize_sleep() -> None:
            if self._is_sleeping:
                if self._on_power_state is not None:
                    self._on_power_state(True)
                _trim_process_memory()

        if speak and self.tts.enabled and not already:
            mp3_path, spoken = self.tts.prepare_audio(
                "Going into low-power sleep, Shannu. Say wake up whenever you need me."
            )
            self.tts.speak_prepared_async(mp3_path, spoken, on_finish=_finalize_sleep)
        else:
            _finalize_sleep()

        return {"ok": True, "sleeping": True, "reason": reason}

    def wake_from_sleep(self, source: str = "wake_word", announce: bool = False) -> bool:
        """Resume active ULTRON HUD, animations, and voice interaction from sleep."""
        self.touch_activity()
        with self._lock:
            was_sleeping = self._is_sleeping
            self._is_sleeping = False

        if self._on_power_state is not None:
            self._on_power_state(False)
        if not was_sleeping:
            return False

        self.broadcast({"type": "power_state", "sleeping": False, "reason": source})
        self.broadcast({"type": "voice_state", "state": "idle"})
        self.record_activity(f"Woke up from low-power sleep ({source})", "system")

        if self.brain.active_preference != "ollama" and self.settings.gemini_api_key:
            self.brain.warm_up_async(on_ready=self._on_brain_warmup_complete)

        if announce and self.tts.enabled:
            mp3_path, spoken = self.tts.prepare_audio("I'm awake, Shannu! What's up?")
            self.tts.speak_prepared_async(mp3_path, spoken)
        return True

    def check_idle_sleep(self) -> bool:
        """Auto-sleep ULTRON after sustained inactivity so laptop CPU/RAM/charging stay light."""
        idle_limit = int(getattr(self.settings, "ultron_idle_sleep_seconds", 180) or 0)
        if idle_limit <= 0 or self._is_sleeping:
            return False
        if (
            self._is_listening
            or self._is_processing
            or self.tts.is_speaking
            or self.wake_listener.in_conversation
        ):
            return False
        if (time.monotonic() - self._last_activity_at) < idle_limit:
            return False
        self.enter_sleep_mode(reason="inactivity", speak=False)
        return True

    def set_event_loop(self, loop: asyncio.AbstractEventLoop | None) -> None:
        self._loop = loop

    def _subscribe_events(self) -> None:
        def _on_event(event: Event) -> None:
            if event.type == EventType.VOICE_STATE:
                self.broadcast({"type": "voice_state", "state": event.payload.get("state", "idle")})
            elif event.type == EventType.VOICE_LEVEL:
                self.broadcast({"type": "voice_level", "level": float(event.payload.get("level", 0.0))})
            elif event.type == EventType.MEMORY_UPDATE:
                self.record_activity(str(event.payload.get("summary", "Memory updated")), "memory")
                self.broadcast({"type": "memory_update", "memory": self.get_memory_payload()})
            elif event.type == EventType.ACTION_EXECUTED:
                self.record_activity(str(event.payload.get("message", "Action executed")), "automation")
            elif event.type == EventType.PROVIDER_SWITCH:
                self.record_activity(
                    f"Switched brain route -> {event.payload.get('to') or event.payload.get('preference')}",
                    "brain",
                )

        for ev_type in (
            EventType.VOICE_STATE,
            EventType.VOICE_LEVEL,
            EventType.MEMORY_UPDATE,
            EventType.ACTION_EXECUTED,
            EventType.PROVIDER_SWITCH,
        ):
            self.event_bus.subscribe(ev_type, _on_event)

    def emit_neural_pulse(
        self,
        source: str,
        target: str,
        label: str = "",
        kind: str = "signal",
        intensity: float = 1.0,
    ) -> dict[str, Any]:
        """Record and broadcast a live synaptic pulse between two neural schema nodes."""
        pulse = {
            "id": uuid.uuid4().hex[:8],
            "source": str(source),
            "target": str(target),
            "label": str(label)[:90],
            "kind": str(kind),
            "intensity": max(0.2, min(1.5, float(intensity))),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._neural_pulses.appendleft(pulse)
        self.broadcast({"type": "neural_pulse", "pulse": pulse})
        return pulse

    def record_activity(self, text: str, category: str = "system") -> dict[str, Any]:
        entry = {
            "id": uuid.uuid4().hex[:8],
            "text": text,
            "category": category,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._activities.appendleft(entry)
        self.broadcast({"type": "activity", "activity": entry})
        pathway_map = {
            "voice": ("voice_io", "ultron_core", "sensory"),
            "memory": ("ultron_core", "memory_graph", "memory"),
            "vision": ("screen_copilot", "ultron_core", "sensory"),
            "automation": ("action_agent", "os_control", "execution"),
            "brain": ("ultron_core", "llm_brain", "cognition"),
            "google": ("google_workspace", "ultron_core", "sensory"),
            "security": ("action_agent", "security_gate", "security"),
        }
        src, dst, kind = pathway_map.get(str(category).lower(), ("ultron_core", "autonomous_tasks", "signal"))
        self.emit_neural_pulse(src, dst, text[:72], kind, 0.85)
        return entry

    def broadcast(self, payload: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return

        async def _send_all() -> None:
            stale: list[WebSocket] = []
            for ws in list(self._ws_clients):
                try:
                    await ws.send_json(payload)
                except Exception:
                    stale.append(ws)
            for ws in stale:
                self._ws_clients.discard(ws)

        try:
            running = asyncio.get_running_loop()
            if running is loop:
                loop.create_task(_send_all())
                return
        except RuntimeError:
            pass

        asyncio.run_coroutine_threadsafe(_send_all(), loop)

    def request_approval_blocking(self, request: ActionRequest) -> bool:
        """Called by SecurityGate on worker threads; waits for UI modal authorization."""
        if not self._ws_clients:
            _log.warning("Denied %s: no active UI client connected to approve HIGH-risk action", request.action_name)
            return False

        request_id = uuid.uuid4().hex[:10]
        event = threading.Event()
        with self._lock:
            self._pending_approvals[request_id] = {"request": request, "event": event, "approved": False}

        self.emit_neural_pulse("action_agent", "security_gate", f"Verify {request.action_name}", "security", 1.25)
        self.broadcast(
            {
                "type": "security_request",
                "data": {
                    "request_id": request_id,
                    "action_name": request.action_name,
                    "risk_level": request.risk_level.value,
                    "target": request.target,
                    "description": request.description,
                },
            }
        )
        event.wait(timeout=120.0)
        with self._lock:
            record = self._pending_approvals.pop(request_id, None)
        return bool(record and record.get("approved"))

    def resolve_approval(self, request_id: str, approved: bool) -> bool:
        with self._lock:
            record = self._pending_approvals.get(request_id)
            if record is None:
                return False
            record["approved"] = approved
            record["event"].set()
            return True

    def _handle_wake_triggered(self) -> None:
        was_sleeping = self.wake_from_sleep(source="wake_word", announce=False)
        if self._on_summon is not None:
            self._on_summon()
        self.broadcast({"type": "summon", "reason": "wake_word"})
        self.record_activity(
            "Woke from sleep via voice" if was_sleeping else "Wake word detected ('Hey Ultron')",
            "voice",
        )
        if self.tts.enabled:
            greet_line = "I'm awake, Shannu! What's up?" if was_sleeping else "Yes, Shannu?"
            mp3_path, spoken = self.tts.prepare_audio(greet_line)
            self.tts.speak_prepared_async(mp3_path, spoken)

    def _handle_wake_sleep(self) -> None:
        self.enter_sleep_mode(reason="voice", speak=True)

    def _handle_wake_command(self, command_text: str) -> None:
        self.wake_from_sleep(source="wake_command", announce=False)
        if self._on_summon is not None:
            self._on_summon()
        self.broadcast({"type": "summon", "reason": "wake_command"})
        self.broadcast({"type": "transcript", "text": command_text})
        self.process_command(command_text, source="voice")

    def trigger_listen_once(self) -> None:
        if self._is_listening:
            return
        self.wake_from_sleep(source="mic", announce=False)
        self._is_listening = True
        self.tts.stop()

        def _worker() -> None:
            self.broadcast({"type": "voice_state", "state": "listening"})
            try:
                result = self.stt.listen_once(
                    listen_timeout=6.0,
                    phrase_time_limit=12.0,
                    silence_duration=1.0,
                    on_level=lambda lvl: self.broadcast({"type": "voice_level", "level": lvl}),
                )
                if result.text and not self.tts.is_echo_of_tts(result.text):
                    self.broadcast({"type": "transcript", "text": result.text})
                    self.wake_listener.extend_conversation(18.0)
                    self.process_command(result.text, source="voice")
                elif result.error:
                    self.broadcast(
                        {
                            "type": "assistant_message",
                            "message": {
                                "id": uuid.uuid4().hex[:8],
                                "role": "assistant",
                                "content": result.error,
                                "badge": "VOICE DIAGNOSTIC",
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            },
                        }
                    )
                else:
                    self.record_activity("Voice listen finished (no speech detected)", "voice")
            finally:
                self._is_listening = False
                self.broadcast({"type": "voice_state", "state": "idle"})

        threading.Thread(target=_worker, daemon=True, name="ultron-api-listen").start()

    def process_command(
        self,
        text: str,
        attachment_name: str | None = None,
        attachment_text: str | None = None,
        agent_id: str | None = None,
        source: str = "chat",
    ) -> dict[str, Any]:
        cleaned = text.strip()
        if not cleaned:
            return {"ok": False, "error": "Empty message"}

        with self._lock:
            self._command_seq += 1
            my_seq = self._command_seq
            self._pending_commands += 1
            self._is_processing = True

        # Cut off previous spoken response immediately when the user sends a new request
        if source in {"chat", "ui", "voice"}:
            self.tts.stop()

        t0_cmd = time.perf_counter()
        cmd_ok = False
        cmd_err = ""
        try:
            with self._command_lock:
                res = self._process_command_inner(
                    cleaned=cleaned,
                    attachment_name=attachment_name,
                    attachment_text=attachment_text,
                    agent_id=agent_id,
                    source=source,
                    command_seq=my_seq,
                )
                cmd_ok = bool(res.get("ok", True))
                if not cmd_ok:
                    cmd_err = str(res.get("error") or ("Blocked" if res.get("blocked") else "Failed"))
                return res
        except Exception as exc:
            cmd_err = str(exc)
            raise
        finally:
            try:
                elapsed_ms = (time.perf_counter() - t0_cmd) * 1000.0
                self.self_heal.record_command_metric(elapsed_ms, ok=cmd_ok, command=cleaned, error=cmd_err)
            except Exception:
                pass
            with self._lock:
                self._pending_commands = max(0, self._pending_commands - 1)
                self._is_processing = self._pending_commands > 0

    def _process_command_inner(
        self,
        cleaned: str,
        attachment_name: str | None = None,
        attachment_text: str | None = None,
        agent_id: str | None = None,
        source: str = "chat",
        command_seq: int | None = None,
    ) -> dict[str, Any]:
        self.touch_activity()
        lower_clean = cleaned.lower().rstrip(".!?")

        def _should_speak_current(extra_guard: bool = True) -> bool:
            if source == "iphone":
                return False
            if not extra_guard or not self.tts.enabled:
                return False
            if command_seq is None:
                return True
            with self._lock:
                return command_seq == self._command_seq

        if self._is_sleeping and lower_clean in {
            "wake up",
            "wake up ultron",
            "ultron wake up",
            "get up",
            "get up ultron",
            "i am back",
            "im back",
            "i'm back",
        }:
            self.wake_from_sleep(source=source, announce=False)
            if self._on_summon is not None:
                self._on_summon()
            reply_text = "I'm awake, Shannu! Ready whenever you are."
            user_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "user",
                "content": cleaned,
                "source": source,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "POWER · AWAKE",
                "provider": "power",
                "model": "eco-wake",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "user_message", "message": user_msg})
            if _should_speak_current():
                mp3_path, spoken = self.tts.prepare_audio(reply_text)
                self.tts.speak_prepared_async(
                    mp3_path,
                    spoken,
                    on_playback_start=lambda: self.broadcast({"type": "assistant_message", "message": assistant_msg}),
                )
            else:
                self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if self._is_sleeping:
            self.wake_from_sleep(source=source, announce=False)

        display_user = f"{cleaned}\n[Attachment: {attachment_name}]" if attachment_name else cleaned
        user_msg = {
            "id": uuid.uuid4().hex[:8],
            "role": "user",
            "content": display_user,
            "source": source,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.broadcast({"type": "user_message", "message": user_msg})
        self.broadcast({"type": "voice_state", "state": "thinking"})
        self.emit_neural_pulse(
            "voice_io" if source == "voice" else "ultron_core",
            "ultron_core" if source == "voice" else "llm_brain",
            cleaned[:64],
            "sensory" if source == "voice" else "cognition",
            0.95,
        )

        if lower_clean in {
            "go to sleep",
            "go to sleep ultron",
            "sleep ultron",
            "ultron sleep",
            "sleep mode",
            "eco mode",
            "take a nap",
            "take rest",
        }:
            reply_text = "Going into low-power sleep, Shannu. Say 'wake up' whenever you need me."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "POWER · ECO SLEEP",
                "provider": "power",
                "model": "eco-sleep",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            if _should_speak_current():
                mp3_path, spoken = self.tts.prepare_audio(reply_text)
                self.tts.speak_prepared_async(
                    mp3_path,
                    spoken,
                    on_playback_start=lambda: self.broadcast({"type": "assistant_message", "message": assistant_msg}),
                    on_finish=lambda: self.enter_sleep_mode(reason=source, speak=False),
                )
            else:
                self.broadcast({"type": "assistant_message", "message": assistant_msg})
                self.enter_sleep_mode(reason=source, speak=False)
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if lower_clean in {"stop talking", "silence", "pause speaking", "wait a second"}:
            self.tts.stop()
            reply_text = "Paused, Shannu. Say 'continue' whenever you want me to finish."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "VOICE · PAUSED",
                "provider": "voice",
                "model": "tts",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if lower_clean in {"continue", "resume", "resume speaking", "go on", "keep talking"} and self.tts.has_interrupted_speech():
            resumed = self.tts.pop_resumable_speech()
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": resumed,
                "badge": "VOICE · RESUMED",
                "provider": "voice",
                "model": "tts",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            if _should_speak_current():
                mp3_path, spoken = self.tts.prepare_audio(resumed)
                self.tts.speak_prepared_async(
                    mp3_path,
                    spoken,
                    on_playback_start=lambda: self.broadcast({"type": "assistant_message", "message": assistant_msg}),
                )
            else:
                self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        pending_prop = self.screen_watcher.get_pending_proposal()
        if pending_prop is not None:
            norm_reply = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", lower_clean)).strip()
            if norm_reply in {
                "yes",
                "yeah",
                "yep",
                "ok",
                "okay",
                "approve",
                "go ahead",
                "do it",
                "complete it",
                "yes do it",
                "yes go ahead",
                "yes please",
                "allow",
                "proceed",
            }:
                resolved = self.resolve_screen_proposal(pending_prop.proposal_id, approved=True)
                self.broadcast({"type": "voice_state", "state": "idle"})
                return {"ok": True, "user": user_msg, **resolved}
            if norm_reply in {
                "no",
                "nope",
                "cancel",
                "dismiss",
                "skip",
                "not now",
                "ignore",
                "deny",
                "no skip",
                "no thanks",
            }:
                resolved = self.resolve_screen_proposal(pending_prop.proposal_id, approved=False)
                reply_text = "Got it, Shannu — I've dismissed that suggestion and won't touch it."
                assistant_msg = {
                    "id": uuid.uuid4().hex[:8],
                    "role": "assistant",
                    "content": reply_text,
                    "badge": "SCREEN COPILOT · DISMISSED",
                    "provider": "vision",
                    "model": "screen-copilot",
                    "latency_ms": 0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                self.broadcast({"type": "voice_state", "state": "idle"})
                self.broadcast({"type": "assistant_message", "message": assistant_msg})
                return {"ok": True, "user": user_msg, "assistant": assistant_msg, **resolved}

        norm_cmd = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", lower_clean)).strip()
        mood_info = detect_mood(cleaned)
        try:
            self.broadcast({"type": "mood_state", "mood": mood_info["mood"]})
        except Exception:
            pass

        if (
            norm_cmd
            in {
                "read",
                "read them",
                "read it",
                "read titles",
                "read the titles",
                "yes read",
                "yes read them",
                "read email titles",
            }
            and (time.monotonic() - self._email_read_offer_at) <= 300.0
        ):
            cached_status = self.google_workspace.get_status()
            if cached_status.get("cached_emails_count", 0) > 0:
                reply_text = self.google_workspace.format_email_titles(limit=6)
            else:
                count, emails, err = self.google_workspace.fetch_unread_emails(limit=6, force_refresh=True)
                reply_text = err if err else self.google_workspace.format_email_titles(emails=emails, total_count=count, limit=6)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "GMAIL · UNREAD TITLES",
                "provider": "google",
                "model": "gmail-imap",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if norm_cmd in {
            "open neural schema",
            "show neural schema",
            "open neural map",
            "show neural map",
            "neural schema",
        }:
            self.broadcast({"type": "navigate", "page": "neural"})
            self.emit_neural_pulse("ultron_core", "llm_brain", "Neural Schema HUD opened", "cognition", 1.15)
            reply_text = "Opening the live Neural Schema map, Shannu."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "HUD · NEURAL SCHEMA",
                "provider": "hud",
                "model": "neural-schema",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        taught_rule = None if attachment_text else self.tutor_engine.parse_teach_command(cleaned)
        if taught_rule is not None:
            t_title, t_rule, t_cat = taught_rule
            lesson = self.tutor_engine.add_lesson(
                title=t_title,
                rule=t_rule,
                category=t_cat,
                priority=5,
                source="shannu",
            )
            self.emit_neural_pulse("ultron_core", "memory_graph", f"Learned lesson: {lesson.title}", "memory", 1.15)
            self.record_activity(f"Tutor lesson memorized: {lesson.title}", "memory")
            reply_text = f"Locked in, Shannu! I've permanently learned that rule ({lesson.category.upper()}): {lesson.rule}"
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "TUTOR · LESSON LEARNED",
                "provider": "tutor",
                "model": lesson.id,
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "lesson": lesson.model_dump(mode="json")}

        trained_qa = None if attachment_text else self.personal_kb.parse_train_command(cleaned)
        if trained_qa is not None:
            qa_q, qa_a = trained_qa
            entry = self.personal_kb.add_entry(question=qa_q, answer=qa_a, category="custom", source="shannu")
            self.emit_neural_pulse("ultron_core", "memory_graph", f"Trained Q&A: {qa_q[:40]}", "memory", 1.15)
            self.record_activity(f"Personal KB trained: {qa_q[:50]}", "memory")
            reply_text = f"Locked into your Personal Knowledge Base, Shannu!\n**Q:** {entry['question']}\n**A:** {entry['answer']}"
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "TRAINED · PERSONAL KB",
                "provider": "personal_kb",
                "model": entry["id"],
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "kb_entry": entry}

        if norm_cmd in {"open tutor", "open tutor studio", "show tutor", "tutor studio"}:
            self.broadcast({"type": "navigate", "page": "tutor"})
            self.emit_neural_pulse("ultron_core", "llm_brain", "Tutor Studio opened", "cognition", 1.1)
            reply_text = "Opening Tutor Studio, Shannu."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "HUD · TUTOR STUDIO",
                "provider": "hud",
                "model": "tutor-studio",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if norm_cmd in {
            "open device tracker",
            "device tracker",
            "track devices",
            "track my phone",
            "track my iphone",
            "where is my phone",
            "where is my iphone",
            "find my phone",
            "find my iphone",
        }:
            self.broadcast({"type": "navigate", "page": "tracker"})
            self.emit_neural_pulse("ultron_core", "os_control", "Device Tracker synced", "signal", 1.1)
            reply_text = self.device_tracker.format_tracking_reply("iphone")
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "TRACKER · IPHONE 15",
                "provider": "tracker",
                "model": "device-tracker",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "registry": self.device_tracker.get_registry()}

        if norm_cmd in {
            "ring my phone",
            "ring my iphone",
            "ping my phone",
            "ping my iphone",
            "beep my phone",
        }:
            mobile = self.device_tracker.get_primary_mobile()
            target_id = mobile["device_id"] if mobile else "iphone-15-shannu"
            cmd = self.execute_device_command(target_id, "ring", "Locator ping from Shannu's Windows PC")
            reply_text = (
                f"Locator ping queued for {mobile['name']}! Your iPhone will chime and speak as soon as ULTRON syncs."
                if mobile
                else "Locator ping queued for your iPhone 15! Open U.L.T.R.O.N on iPhone (or tap Track -> Sync Now) to receive the chime."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "TRACKER · PING SENT",
                "provider": "tracker",
                "model": "device-locator",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, **cmd}

        if norm_cmd in {
            "open activity hub",
            "recent activities",
            "show call logs",
            "my call logs",
            "recent calls",
            "missed calls",
            "whatsapp activity",
            "calls and whatsapp",
        }:
            self.broadcast({"type": "navigate", "page": "comms"})
            self.emit_neural_pulse("ultron_core", "os_control", "Comms Activity Hub opened", "signal", 1.0)
            reply_text = self.comms_hub.format_activity_summary()
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "COMMS · WHATSAPP & CALLS",
                "provider": "comms",
                "model": "comms-hub",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "activity": self.comms_hub.get_activity()}

        if norm_cmd in {"show voicemails", "voicemail notes", "caller notes", "read voicemails"}:
            self.broadcast({"type": "navigate", "page": "comms"})
            reply_text = self.comms_hub.format_voicemail_summary(limit=8)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "VOICEMAIL · DATABASE",
                "provider": "comms",
                "model": "voicemail-db",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {
                "ok": True,
                "user": user_msg,
                "assistant": assistant_msg,
                "voicemails": self.comms_hub.list_voicemail_notes(limit=20),
            }

        protocol_aliases = {
            "activate deep work protocol": "deep_work",
            "deep work protocol": "deep_work",
            "deep work mode": "deep_work",
            "activate study protocol": "exam_study",
            "activate exam protocol": "exam_study",
            "exam study protocol": "exam_study",
            "activate overdrive protocol": "overdrive",
            "overdrive protocol": "overdrive",
            "activate night standby": "night_standby",
            "night standby protocol": "night_standby",
        }
        if norm_cmd in protocol_aliases:
            proto = self.continuity.activate_protocol(protocol_aliases[norm_cmd], source=source)
            self.broadcast({"type": "navigate", "page": "continuity"})
            self.emit_neural_pulse("ultron_core", "os_control", f"Protocol: {proto['short_label']}", "execution", 1.2)
            reply_text = f"Activated **{proto['name']}**, Shannu. {proto['tagline']}"
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": f"PROTOCOL · {proto['short_label']}",
                "provider": "continuity",
                "model": proto["id"],
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "protocol": proto}

        if norm_cmd.startswith("start mission ") or norm_cmd.startswith("run mission "):
            goal_text = cleaned.split(" ", 2)[2].strip() if len(cleaned.split(" ", 2)) >= 3 else "System Diagnostics"
            mission = self.continuity.start_mission(goal=goal_text, preset="custom", source=source)
            self.broadcast({"type": "navigate", "page": "continuity"})
            self.emit_neural_pulse("action_agent", "autonomous_tasks", f"Mission started: {mission['goal'][:40]}", "execution", 1.2)
            reply_text = f"Autonomous background mission started, Shannu: **{mission['goal']}** ({mission['total_steps']} steps)."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "MISSION · RUNNING",
                "provider": "continuity",
                "model": mission["id"],
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "mission": mission}

        if norm_cmd in {"show clipboard", "shared clipboard", "neural clipboard", "universal clipboard"}:
            latest_clip = self.continuity.get_latest_clipboard()
            reply_text = (
                f"Latest Universal Neural Clipboard item ({latest_clip['source'].upper()}): {latest_clip['text']}"
                if latest_clip
                else "Universal Neural Clipboard is empty right now, Shannu."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "CLIPBOARD · SYNC",
                "provider": "continuity",
                "model": "neural-clipboard",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "clipboard": latest_clip}

        if norm_cmd in {
            "open remote desktop",
            "open anydesk",
            "remote desktop",
            "mirror iphone",
            "control laptop",
            "screen mirror",
        }:
            self.broadcast({"type": "navigate", "page": "remotedesk"})
            self.emit_neural_pulse("ultron_core", "os_control", "AnyDesk Remote Desktop opened", "execution", 1.2)
            reply_text = (
                "Opened **AnyDesk Remote Desktop**, Shannu. "
                "You can view and control this Windows PC from your iPhone, or mirror your iPhone screen here."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "ANYDESK · REMOTE",
                "provider": "remote_desktop",
                "model": "ultron-anydesk",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {
                "ok": True,
                "user": user_msg,
                "assistant": assistant_msg,
                "remote_desktop": self.remote_desktop.get_status(),
            }

        if norm_cmd in {"open dev studio", "open project builder", "open ollama launcher", "dev studio"}:
            self.broadcast({"type": "navigate", "page": "coding"})
            self.emit_neural_pulse("coding_agent", "os_control", "Dev Studio opened", "execution", 1.2)
            reply_text = (
                "Opened **ULTRON Dev Studio & Ollama Launcher**, Shannu. "
                "Create a project folder, pick Gemini / Ollama models, build autonomously, or launch any Ollama coding agent."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "DEV STUDIO · READY",
                "provider": "dev_studio",
                "model": "ultron-devstudio",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "devstudio": self.dev_studio.get_state(brain=self.brain)}

        if norm_cmd == "ollama launch" or norm_cmd.startswith("ollama launch "):
            tool_part = norm_cmd[len("ollama launch"):].strip().split(" ", 1)[0] if norm_cmd.startswith("ollama launch ") else "ollama"
            known_ids = {t["id"] for t in OLLAMA_LAUNCH_TOOLS}
            if tool_part in known_ids:
                launch_res = self.dev_studio.launch_ollama_tool(tool_part)
                self.broadcast({"type": "navigate", "page": "coding"})
                reply_text = (
                    f"Launched **{launch_res['name']}** (`{launch_res['command']}`) in `{launch_res['workspace']}`."
                    if launch_res.get("ok")
                    else f"Could not launch `{tool_part}`: {launch_res.get('error', 'Ollama unavailable')}"
                )
                assistant_msg = {
                    "id": uuid.uuid4().hex[:8],
                    "role": "assistant",
                    "content": reply_text,
                    "badge": f"OLLAMA · {tool_part.upper()}",
                    "provider": "dev_studio",
                    "model": tool_part,
                    "latency_ms": 0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
                return {"ok": bool(launch_res.get("ok")), "user": user_msg, "assistant": assistant_msg, "launch": launch_res}

        if norm_cmd in {"open portfolio", "show my portfolio", "show portfolio", "my portfolio"}:
            self.broadcast({"type": "navigate", "page": "portfolio"})
            self.emit_neural_pulse("ultron_core", "memory", "Portfolio opened", "execution", 1.1)
            snap = self.portfolio.get_portfolio()
            reply_text = f"Opened **{snap['display_name']}** Architecture Portfolio (`{snap['handle']}`)."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "PORTFOLIO · SV",
                "provider": "portfolio",
                "model": "sv-portfolio",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "portfolio": snap}

        if norm_cmd in {
            "clip screen",
            "capture screen note",
            "clip this screen",
            "save screen note",
            "explain my screen error",
            "clip error",
            "clip screen error",
            "explain screen error",
        }:
            is_err = "error" in norm_cmd
            mode = "error" if is_err else "auto"
            win_title = ""
            try:
                win_title = str(self.controller.get_active_window_title() or "")
            except Exception:
                pass
            try:
                note = self.screen_clipper.capture_and_clip(
                    mode=mode,
                    prompt=cleaned if is_err else "",
                    brain=self.brain,
                    active_window=win_title,
                )
                self.broadcast({"type": "navigate", "page": "notes"})
                self.broadcast({"type": "note_clipped", "note": note})
                self.emit_neural_pulse("vision_watcher", "memory_graph", f"Clipped: {note['title'][:36]}", "memory", 1.15)
                reply_text = (
                    f"Clipped **{note['title']}** (`{note['category']}`) to your Notes & Flashcards Vault.\n\n"
                    f"**Summary:** {note['summary']}"
                )
                ok_clip = True
            except Exception as exc:
                note = None
                reply_text = f"Couldn't capture the screen right now: {exc}"
                ok_clip = False
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "CLIPPER · ERROR" if is_err else "CLIPPER · NOTE",
                "provider": "screen_clipper",
                "model": "ultron-clipper",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": ok_clip, "user": user_msg, "assistant": assistant_msg, "note": note}

        if norm_cmd in {"open notes", "open notes vault", "show flashcards", "open clipper", "notes vault"}:
            self.broadcast({"type": "navigate", "page": "notes"})
            summary = self.screen_clipper.get_summary()
            reply_text = (
                f"Opened your **Notes & Flashcards Vault**, Shannu — "
                f"{summary['total']} notes and {summary['flashcards']} flashcards saved."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "NOTES VAULT",
                "provider": "screen_clipper",
                "model": "ultron-clipper",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "summary": summary}

        if norm_cmd in {
            "enable music visualizer",
            "music visualizer",
            "start music visualizer",
            "turn on music visualizer",
        }:
            vis = self.audio_visualizer.start(source="auto")
            reply_text = (
                f"Music-reactive core online on **{vis.get('device') or 'default audio'}**, Shannu."
                if vis.get("ok")
                else f"Music visualizer couldn't start: {vis.get('error') or 'no capture device found.'}"
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "VISUALIZER · LIVE" if vis.get("ok") else "VISUALIZER · STANDBY",
                "provider": "audio_visualizer",
                "model": "fft-12band",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": bool(vis.get("ok")), "user": user_msg, "assistant": assistant_msg, "visualizer": vis}

        if norm_cmd in {
            "disable music visualizer",
            "stop music visualizer",
            "turn off music visualizer",
        }:
            vis = self.audio_visualizer.stop()
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": "Music-reactive visualizer stopped. Neural core back to calm ambient mode.",
                "badge": "VISUALIZER · OFF",
                "provider": "audio_visualizer",
                "model": "fft-12band",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "visualizer": vis}

        if mood_info.get("quiet_requested") and len(norm_cmd.split()) <= 5:
            self.cognition.update_comm_settings(quiet_mode=True)
            self.tts.stop()
            self.broadcast({"type": "cognition_update", "state": self.cognition.get_state(service=self)})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": "Got you — quiet mode is ON. I'll stay silent and reply in text until you say 'you can talk'.",
                "badge": "QUIET MODE · ON",
                "provider": "human_cognition",
                "model": "ultron-mind",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=False, speak=False)
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "quiet_mode": True}

        if norm_cmd in {"you can talk", "unmute voice", "exit quiet mode", "disable quiet mode", "talk again"}:
            self.cognition.update_comm_settings(quiet_mode=False)
            self.broadcast({"type": "cognition_update", "state": self.cognition.get_state(service=self)})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": "Back on voice, Shannu! What's up?",
                "badge": "QUIET MODE · OFF",
                "provider": "human_cognition",
                "model": "ultron-mind",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "quiet_mode": False}

        op_mode = match_operating_mode_command(cleaned)
        if op_mode is not None:
            mode_info = self.cognition.set_mode(op_mode)
            cog_state = self.cognition.get_state(service=self)
            self.broadcast({"type": "cognition_update", "state": cog_state})
            self.emit_neural_pulse("ultron_core", "memory_graph", f"Mode: {mode_info['short_label']}", "execution", 1.2)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": f"Switched to **{mode_info['label']}**, Shannu. {mode_info['tagline']}",
                "badge": f"MODE · {mode_info['short_label']}",
                "provider": "human_cognition",
                "model": mode_info["id"],
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "mode": mode_info}

        if norm_cmd in {"open mind", "open consciousness", "open cognition", "open digital twin", "ultron mind"}:
            self.broadcast({"type": "navigate", "page": "mind"})
            cog_state = self.cognition.get_state(service=self)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Opened **ULTRON Mind**, Shannu — currently in **{cog_state['mode_info']['label']}** "
                    f"with {cog_state['memory']['counts']['episodic']} episodic memories and "
                    f"{cog_state['memory']['counts']['knowledge_graph']} knowledge graph edges."
                ),
                "badge": "ULTRON MIND",
                "provider": "human_cognition",
                "model": "ultron-mind",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "cognition": cog_state}

        if norm_cmd in {"run dream mode", "enter dream mode", "dream mode"}:
            dream = self.cognition.run_dream_mode(service=self)
            self.broadcast({"type": "cognition_update", "state": self.cognition.get_state(service=self)})
            self.emit_neural_pulse("memory_graph", "ultron_core", "Dream Mode consolidated", "memory", 1.2)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": dream["insight"],
                "badge": "DREAM MODE",
                "provider": "human_cognition",
                "model": "dream-engine",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "dream": dream}

        if norm_cmd in {"run self diagnostics", "self diagnostics", "check your health", "ultron diagnostics"}:
            diag = self.cognition.run_self_diagnostics(service=self)
            self.broadcast({"type": "cognition_update", "state": self.cognition.get_state(service=self)})
            top_tip = diag["architecture_suggestions"][0] if diag.get("architecture_suggestions") else "Systems look good."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Self-diagnostics complete, Shannu: **{diag['health_score']}/100 ({diag['status'].upper()})**. "
                    f"{len(diag['failed_processes'])} failed process(es). Tip: {top_tip}"
                ),
                "badge": "SELF-DIAGNOSTICS",
                "provider": "human_cognition",
                "model": "diagnostics",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "diagnostics": diag}

        habit_slot_map = {
            "run daily habit": "auto",
            "daily habit": "auto",
            "afternoon check": "afternoon",
            "evening summary": "evening",
            "night plan": "night",
        }
        if norm_cmd in habit_slot_map:
            hab = self.cognition.run_daily_habit(slot=habit_slot_map[norm_cmd], service=self)
            self.broadcast({"type": "cognition_update", "state": self.cognition.get_state(service=self)})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": f"{hab['proactive_opener']}\n\n{hab['report']}",
                "badge": f"HABIT · {hab['slot'].upper()}",
                "provider": "human_cognition",
                "model": "daily-habit",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "habit": hab}

        if norm_cmd in {
            "open polyglot",
            "polyglot architecture",
            "show language stack",
            "polyglot stack",
            "architecture mesh",
        }:
            poly_status = self.polyglot_mesh.get_status()
            self.broadcast({"type": "navigate", "page": "polyglot"})
            self.emit_neural_pulse("ultron_core", "coding_agent", "Polyglot Stack opened", "execution", 1.1)
            sm = poly_status["summary"]
            reply_text = (
                f"Opened **ULTRON 7-Language Polyglot Stack** (Rust, C++, TypeScript, Go, Swift, C#, Python) — "
                f"{sm['native_ready']}/{sm['total']} runtime-ready, {sm['compiled_binaries']} compiled native binary(ies)."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "POLYGLOT · 7 LANGS",
                "provider": "polyglot_mesh",
                "model": "ultron-polyglot",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "polyglot": poly_status}

        # ULTRON SHIELD AI Security Gate (prompt injection / command injection / secret exfiltration)
        shield_scan = self.shield.scan_ai_input(cleaned, source=source)
        if shield_scan["action"] == "BLOCK_REQUIRE_APPROVAL":
            evt_res = self.shield.ingest_security_event(
                source="ai_security",
                event_type="prompt_or_command_injection",
                device="Windows Laptop",
                severity="high",
                details=f"{shield_scan['explanation']} Threats: {', '.join(shield_scan['threats'])}",
            )
            self.broadcast({"type": "shield_update", "event": evt_res["event"]})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": evt_res["alert_banner"],
                "badge": "SHIELD · BLOCKED",
                "provider": "ultron_shield",
                "model": "shield-ai-guard",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=False,
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": False, "blocked": True, "user": user_msg, "assistant": assistant_msg, "shield_scan": shield_scan}

        if attachment_text:
            file_scan = self.shield.scan_file_payload(attachment_name or "attachment", attachment_text)
            if file_scan["verdict"] == "QUARANTINE":
                evt_res = self.shield.ingest_security_event(
                    source="ai_security",
                    event_type="malicious_file_payload",
                    device="Windows Laptop",
                    severity="high",
                    details=f"File '{file_scan['filename']}' flagged: {', '.join(file_scan['findings'])}",
                )
                self.broadcast({"type": "shield_update", "event": evt_res["event"]})
                assistant_msg = {
                    "id": uuid.uuid4().hex[:8],
                    "role": "assistant",
                    "content": evt_res["alert_banner"],
                    "badge": "SHIELD · QUARANTINED",
                    "provider": "ultron_shield",
                    "model": "shield-file-guard",
                    "latency_ms": 0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                self._emit_and_speak_reply(assistant_msg, extend_convo=False, speak=False)
                return {"ok": False, "blocked": True, "user": user_msg, "assistant": assistant_msg, "file_scan": file_scan}

        if norm_cmd in {"open shield", "ultron shield", "security dashboard", "open security", "shield dashboard"}:
            shield_state = self.shield.get_state(service=self)
            self.broadcast({"type": "navigate", "page": "shield"})
            g_score = (shield_state.get("latest_guardian") or {}).get("shield_score")
            score_txt = f" · Guardian Score {g_score}/100" if g_score is not None else ""
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Opened **ULTRON SHIELD**, Shannu — Posture **{shield_state['posture']} "
                    f"({shield_state['posture_info']['name']})**{score_txt}, "
                    f"{shield_state['pending_proposals_count']} pending approval(s)."
                ),
                "badge": f"SHIELD · POSTURE {shield_state['posture']}",
                "provider": "ultron_shield",
                "model": "ultron-shield",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "shield": shield_state}

        if norm_cmd in {"run security guardian", "security guardian", "security audit", "scan security"}:
            report = self.shield.run_guardian_audit(service=self)
            self.broadcast({"type": "shield_update", "guardian": report})
            top_rec = report["recommendations"][0] if report["recommendations"] else "All clear."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Security Guardian audit complete, Shannu: **{report['shield_score']}/100 (Grade {report['grade']})**. "
                    f"Top recommendation: {top_rec}"
                ),
                "badge": "SHIELD · GUARDIAN",
                "provider": "ultron_shield",
                "model": "shield-guardian",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "guardian": report}

        if norm_cmd in {"enable self protection", "self protection mode", "lockdown ultron", "activate lockdown"}:
            sp = self.shield.set_self_protection(True, reason="Activated by owner voice/chat command.", service=self)
            self.broadcast({"type": "shield_update", "self_protection": sp})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    "**Self-Protection Mode ACTIVATED**, Shannu. SecurityGate tightened (MEDIUM & HIGH actions "
                    "require explicit approval), security logs preserved, and iPhone alert queued."
                ),
                "badge": "SHIELD · LOCKDOWN",
                "provider": "ultron_shield",
                "model": "self-protection",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "self_protection": sp}

        if norm_cmd in {"disable self protection", "stand down lockdown", "exit lockdown"}:
            sp = self.shield.set_self_protection(False, service=self)
            self.broadcast({"type": "shield_update", "self_protection": sp})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": "Self-Protection Mode stood down. Standard ULTRON SHIELD monitoring resumed.",
                "badge": "SHIELD · ARMED",
                "provider": "ultron_shield",
                "model": "self-protection",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "self_protection": sp}

        if norm_cmd in {"open cloud", "ultron cloud", "cloud core", "open cloud core"}:
            cstate = self.cloud_bridge.get_state()
            self.broadcast({"type": "navigate", "page": "cloud"})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Opened **ULTRON Cloud Core**, Shannu — Hybrid Mode **Option C**, "
                    f"{len(cstate['pending_pc_handoffs'])} pending Continuity handoff(s), "
                    f"{len(cstate['shared_memory'])} shared memory item(s)."
                ),
                "badge": "CLOUD CORE",
                "provider": "cloud_core",
                "model": cstate["config"].get("vllm_model", "cloud"),
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "cloud": cstate}

        if any(
            phrase in norm_cmd
            for phrase in (
                "remember this conversation",
                "continue on my laptop",
                "continue on my iphone",
                "handoff to iphone",
                "handoff to laptop",
            )
        ):
            to_pc = "laptop" in norm_cmd
            from_dev = "iphone-15" if to_pc else "windows-pc"
            to_dev = "windows-pc" if to_pc else "iphone-15"
            topic = str(self.cognition.get_state()["memory"]["short_term"].get("current_topic") or "Active Session")
            handoff = self.cloud_bridge.create_handoff(
                from_device=from_dev,
                to_device=to_dev,
                topic=topic,
                summary=cleaned,
            )
            self.broadcast({"type": "cloud_update", "handoff": handoff})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Got it, Shannu — saved this conversation (`{topic}`) to **ULTRON Continuity** "
                    f"for **{to_dev}**. It'll be waiting for you as soon as you switch devices."
                ),
                "badge": "CONTINUITY · SYNCED",
                "provider": "cloud_core",
                "model": "continuity",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "handoff": handoff}

        if norm_cmd in {"check handoffs", "sync from iphone", "continue from iphone"}:
            pend = self.cloud_bridge.get_pending_handoffs("windows-pc")
            reply_text = (
                f"{pend['welcome_banner']}\n\nLatest summary: {pend['pending'][0]['summary']}"
                if pend["pending"]
                else "No pending Continuity handoffs from your iPhone right now, Shannu."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "CONTINUITY",
                "provider": "cloud_core",
                "model": "continuity",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, **pend}

        if norm_cmd in {"open call guardian", "call guardian", "cloud receptionist", "open receptionist"}:
            cg = self.call_guardian.get_state()
            self.broadcast({"type": "navigate", "page": "guardian"})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": (
                    f"Opened **ULTRON Call Guardian**, Shannu — "
                    f"{'ACTIVE' if cg['config']['enabled'] else 'STANDBY'}, "
                    f"{cg['pending_callbacks_count']} pending callback(s), {cg['emergency_count']} emergency alert(s)."
                ),
                "badge": "CALL GUARDIAN",
                "provider": "call_guardian",
                "model": "cloud-receptionist",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "call_guardian": cg}

        if norm_cmd in {"enable call guardian", "turn on call guardian"}:
            self.call_guardian.update_config(enabled=True)
            cg = self.call_guardian.get_state()
            self.broadcast({"type": "guardian_update", "state": cg})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": "Call Guardian is now ACTIVE and ready to screen forwarded calls.",
                "badge": "CALL GUARDIAN · ON",
                "provider": "call_guardian",
                "model": "cloud-receptionist",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "call_guardian": cg}

        if norm_cmd in {"disable call guardian", "turn off call guardian"}:
            self.call_guardian.update_config(enabled=False)
            cg = self.call_guardian.get_state()
            self.broadcast({"type": "guardian_update", "state": cg})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": "Call Guardian is now on STANDBY.",
                "badge": "CALL GUARDIAN · OFF",
                "provider": "call_guardian",
                "model": "cloud-receptionist",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "call_guardian": cg}

        if norm_cmd in {"check missed callbacks", "who called me", "pending callbacks", "call guardian summary"}:
            cg = self.call_guardian.get_state()
            pending = [s for s in cg["sessions"] if s.get("callback_status") == "pending"]
            if pending:
                lines = [f"- **{s['caller_name']}** ({s['tier'].upper()}{' · EMERGENCY' if s['is_emergency'] else ''}): {s['summary']}" for s in pending[:5]]
                reply_text = f"You have **{len(pending)}** pending callback(s), Shannu:\n" + "\n".join(lines)
            else:
                reply_text = "All clear, Shannu — no pending Call Guardian callbacks right now."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "CALL GUARDIAN",
                "provider": "call_guardian",
                "model": "cloud-receptionist",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "pending": pending}

        if norm_cmd in {"open self heal", "ultron status", "system health", "reflex engine", "voice pipeline", "open reflex"}:
            sh = self.self_heal.measure_status(service=self, check_network=False)
            self.broadcast({"type": "navigate", "page": "selfheal"})
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": sh["status_banner"],
                "badge": f"SELF-HEAL · {sh['system_health']}",
                "provider": "self_heal",
                "model": "ultron-self-heal",
                "latency_ms": int(round(sh["avg_latency_ms"])),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "self_heal": sh}

        if norm_cmd in {"run self heal", "heal ultron", "fix microphone", "recover voice", "self heal"}:
            res_heal = self.self_heal.run_self_heal(service=self, check_network=False)
            acts = "\n".join(f"- {a}" for a in res_heal["actions_taken"])
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": f"{res_heal['status_banner']}\n\nRecovery actions:\n{acts}",
                "badge": "SELF-HEAL · RECOVERED",
                "provider": "self_heal",
                "model": "ultron-self-heal",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(
                assistant_msg,
                extend_convo=(source == "voice"),
                speak=(source != "iphone" and not self.cognition.quiet_mode),
            )
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "self_heal": res_heal}

        if not attachment_text and not agent_id:
            reflex_hit = self.reflex_engine.try_handle(cleaned, controller=self.controller)
            if reflex_hit is not None:
                assistant_msg = {
                    "id": uuid.uuid4().hex[:8],
                    "role": "assistant",
                    "content": reflex_hit["reply"],
                    "badge": "REFLEX · LAYER 1",
                    "provider": "reflex_engine",
                    "model": reflex_hit["intent"],
                    "latency_ms": int(round(reflex_hit["latency_ms"])),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                self._emit_and_speak_reply(
                    assistant_msg,
                    extend_convo=(source == "voice"),
                    speak=(source != "iphone" and not self.cognition.quiet_mode),
                )
                return {"ok": True, "user": user_msg, "assistant": assistant_msg, "reflex": reflex_hit}

        if norm_cmd in {"run tutor audit", "tutor audit", "grade ultron", "check ultron mastery"}:
            audit = self.tutor_engine.run_mastery_audit(self)
            recs = "\n".join(f"- {r}" for r in audit.recommendations)
            reply_text = (
                f"Antigravity Mastery Audit complete, Shannu: **{audit.score}/100 (Grade {audit.grade})** — "
                f"{audit.active_lessons} lessons & {audit.active_skills} skills active"
                + (f", purged {audit.sanitized_cache_entries} stale cache entries." if audit.sanitized_cache_entries else ".")
            )
            if recs:
                reply_text += f"\n\nRecommendations:\n{recs}"
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "TUTOR · MASTERY AUDIT",
                "provider": "tutor",
                "model": f"grade-{audit.grade}",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, "audit": audit.model_dump(mode="json")}

        if norm_cmd in {
            "read my emails",
            "read my email",
            "read new emails",
            "read unread emails",
            "read email titles",
            "show my emails",
            "what are my new emails",
            "read my gmail",
        }:
            count, emails, err = self.google_workspace.fetch_unread_emails(limit=6, force_refresh=True)
            reply_text = err if err else self.google_workspace.format_email_titles(emails=emails, total_count=count, limit=6)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "GMAIL · UNREAD TITLES",
                "provider": "google",
                "model": "gmail-imap",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if norm_cmd in {
            "check my gmail",
            "check gmail",
            "check my email",
            "check my emails",
            "how many new emails",
            "how many new emails do i have",
            "how many unread emails",
            "any new emails",
            "do i have any new emails",
        }:
            count, emails, err = self.google_workspace.fetch_unread_emails(limit=6, force_refresh=True)
            if err:
                reply_text = err
            elif count > 0:
                self._email_read_offer_at = time.monotonic()
                noun = "email" if count == 1 else "emails"
                reply_text = (
                    f"You have {count} new unread {noun} in your Gmail, Shannu. "
                    "Say 'read' and I'll read out the titles."
                )
            else:
                reply_text = "Your Gmail inbox is clear — no new unread emails, Shannu."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "GMAIL · INBOX",
                "provider": "google",
                "model": "gmail-imap",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice" or count > 0), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if norm_cmd in {
            "check my calendar",
            "check calendar",
            "show my calendar",
            "my calendar",
            "what s on my calendar",
            "whats on my calendar",
            "what is on my calendar",
            "my schedule",
            "my schedule today",
            "upcoming events",
            "events today",
        }:
            events, err = self.google_workspace.fetch_calendar_events(hours_ahead=24, force_refresh=True)
            reply_text = err if err else self.google_workspace.format_calendar_summary(events=events)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "GOOGLE CALENDAR",
                "provider": "google",
                "model": "calendar",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self._emit_and_speak_reply(assistant_msg, extend_convo=(source == "voice"), speak=(source != "iphone"))
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if lower_clean in {
            "watch my screen",
            "start watching my screen",
            "enable screen watch",
            "turn on screen watch",
            "allow screen watch",
        }:
            self.settings.ultron_screen_watch_enabled = True
            self.screen_watcher.start()
            self.broadcast({"type": "telemetry", "data": self.get_telemetry_payload()})
            reply_text = (
                "Live Screen Copilot is now active, Shannu. I'll watch your screen and ask your "
                "permission whenever you pause mid-task so I can complete it for you."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "SCREEN COPILOT · ACTIVE",
                "provider": "vision",
                "model": "screen-copilot",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "voice_state", "state": "idle"})
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if lower_clean in {
            "stop watching my screen",
            "disable screen watch",
            "turn off screen watch",
            "pause screen watch",
        }:
            self.settings.ultron_screen_watch_enabled = False
            self.screen_watcher.stop()
            self.broadcast({"type": "telemetry", "data": self.get_telemetry_payload()})
            reply_text = "Live Screen Copilot paused, Shannu. Say 'watch my screen' anytime to re-enable it."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "SCREEN COPILOT · PAUSED",
                "provider": "vision",
                "model": "screen-copilot",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "voice_state", "state": "idle"})
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

        if lower_clean in {
            "take full control",
            "enable full control",
            "full control mode",
            "autonomous control",
        }:
            state = self.set_full_control(True)
            reply_text = (
                "Full Control Mode engaged, Shannu. I'll auto-complete high-confidence screen actions "
                f"(>={int(round(self.settings.ultron_auto_execute_confidence * 100))}%) and run Windows commands autonomously. "
                "Destructive operations and sensitive windows remain strictly protected."
            )
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "CONTROL · FULL AUTONOMOUS",
                "provider": "security",
                "model": "full-control",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "voice_state", "state": "idle"})
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, **state}

        if lower_clean in {
            "stop full control",
            "disable full control",
            "supervised mode",
            "pause full control",
            "stop taking control",
        }:
            state = self.set_full_control(False)
            reply_text = "Switched back to Supervised Mode, Shannu. I'll ask your permission before completing screen tasks or running high-risk actions."
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "CONTROL · SUPERVISED",
                "provider": "security",
                "model": "supervised",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "voice_state", "state": "idle"})
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg, **state}

        if lower_clean in {
            "predict my next action",
            "what will i do next",
            "what should i do next",
            "next action predictions",
        }:
            win = str(self.screen_watcher.get_status().get("active_window") or "")
            preds = self.action_predictor.predict_next(active_window=win, limit=3)
            lines = [
                f"{idx}. **{p.title}** ({int(round(p.confidence * 100))}%) — {p.reason}"
                for idx, p in enumerate(preds, start=1)
            ]
            reply_text = "Here are my top next-action predictions for you, Shannu:\n" + "\n".join(lines)
            assistant_msg = {
                "id": uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": reply_text,
                "badge": "PREDICTOR · LIVE",
                "provider": "predictor",
                "model": "markov-habit",
                "latency_ms": 0,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.broadcast({"type": "voice_state", "state": "idle"})
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {
                "ok": True,
                "user": user_msg,
                "assistant": assistant_msg,
                "predictions": [p.model_dump(mode="json") for p in preds],
            }

        mem_updates = self.memory_manager.extract_and_store(cleaned)
        if mem_updates:
            self.broadcast({"type": "memory_update", "memory": self.get_memory_payload()})

        prompt = cleaned
        if attachment_text:
            snippet = attachment_text[:6000]
            prompt = f"{cleaned}\n\nAttached file ({attachment_name or 'file'}):\n{snippet}"
        if agent_id:
            agent = self._get_agent(agent_id)
            if agent is not None:
                prompt = f"[Active Specialized Agent: {agent['name']}]\n{prompt}"

        matched_skill = None if (attachment_text or agent_id) else self.tutor_engine.match_skill(cleaned)
        if matched_skill is not None:
            skill_res = self.execute_tutor_skill(matched_skill.id, speak=(source != "iphone"))
            return {
                "ok": skill_res["ok"],
                "user": user_msg,
                "assistant": skill_res["assistant"],
                "skill": skill_res["skill"],
                "results": skill_res["results"],
            }

        failed_router_hint = ""
        action_result = None if attachment_text else self.router.try_execute(cleaned)
        if action_result is not None and not action_result.success and action_result.approved:
            failed_router_hint = action_result.message
            action_result = None
        switched_personality_id = None if (attachment_text or action_result is not None) else match_personality_switch_command(cleaned)
        dataset_match = None
        if switched_personality_id is None and action_result is None and not attachment_text and not agent_id:
            profile = self.memory_manager.get_profile()
            snap = get_system_snapshot()
            bday = self.memory_manager.get_birthday()
            ds_ctx = {
                "admin_name": profile.operator_name or "Shannu",
                "birthday": bday[1] if bday is not None else "",
                "cpu": int(round(snap.cpu_percent)),
                "ram": int(round(snap.ram_percent)),
                "battery": f"{snap.battery_percent}%" if snap.battery_percent is not None else "AC",
                "personality_name": self.brain.active_personality["name"],
            }
            dataset_match = self.instant_dataset.try_reply(
                cleaned,
                warmup_state=self.brain.warmup_state,
                context=ds_ctx,
            )

        bday_update = next((u for u in mem_updates if "Birthday locked in" in u), None)

        fast_tts_cache_only = False
        if switched_personality_id is not None:
            personality = self.set_personality(switched_personality_id)
            reply_text = f"{personality['name']} engaged. {personality['tagline']}"
            badge = f"PERSONALITY · {personality['short_label']}"
            provider = "personality"
            model = personality["id"]
            latency_ms = 0
        elif action_result is not None:
            reply_text = action_result.message
            if mem_updates:
                reply_text = f"{reply_text}\n" + " ".join(mem_updates)
            badge = f"OS CONTROL · {action_result.action_name.upper()}"
            provider = "os_control"
            model = "windows"
            latency_ms = 0
            if action_result.success:
                win = str(self.screen_watcher.get_status().get("active_window") or "")
                self.action_predictor.record_action(
                    action_key=f"cmd_{action_result.action_name}",
                    title=cleaned[:64],
                    actions=[{"tool": action_result.action_name, "args": dict(action_result.data or {})}],
                    context_window=win,
                )
                self._broadcast_predictions(active_window=win)
        elif bday_update is not None and not attachment_text:
            profile = self.memory_manager.get_profile()
            reply_text = (
                f"Done, {profile.operator_name or 'Shannu'}! {bday_update} "
                "I've saved it permanently—I won't miss wishing you first at midnight."
            )
            badge = "MEMORY · BIRTHDAY"
            provider = "memory"
            model = "birthday"
            latency_ms = 0
        elif dataset_match is not None:
            reply_text = dataset_match.reply
            if mem_updates:
                reply_text = f"{reply_text}\n" + " ".join(mem_updates)
            self.memory_store.save_message("user", cleaned)
            self.memory_store.save_message(
                "assistant",
                reply_text,
                provider=dataset_match.source,
                model=dataset_match.intent_id,
            )
            state_tag = "WARMING BRAIN" if self.brain.warmup_state == "warming" else "INSTANT"
            badge = f"DATASET · {state_tag}"
            provider = dataset_match.source
            model = dataset_match.intent_id
            latency_ms = 0
            # Keep ULTRON's neural bass voice active consistently rather than dropping to SAPI while warming
            fast_tts_cache_only = False
        else:
            llm_prompt = prompt
            if failed_router_hint:
                llm_prompt = (
                    f"{prompt}\n\n"
                    f"[System note: A direct OS shortcut could not find a local match ({failed_router_hint}). "
                    "Interpret Shannu's real intent and execute the appropriate tool(s).]"
                )
            if self.screen_watcher.is_running:
                watcher_state = self.screen_watcher.get_status()
                win = str(watcher_state.get("active_window") or "").strip()
                last_obs = str(watcher_state.get("last_summary") or "").strip()
                if win:
                    screen_ctx = f"[Live Screen Context: Active window='{win}'"
                    if last_obs:
                        screen_ctx += f", Last observed='{last_obs}'"
                    screen_ctx += "]"
                    llm_prompt = f"{llm_prompt}\n\n{screen_ctx}"

            self.emit_neural_pulse("memory_graph", "llm_brain", "Context & memory recall", "memory", 0.85)
            self.emit_neural_pulse("ultron_core", "llm_brain", cleaned[:60], "cognition", 1.0)
            response = self.brain.think(
                llm_prompt,
                include_telemetry=True,
                include_tools=True,
                record_history=False,
            )
            reply_text = response.text
            badge = f"{response.provider.upper()} · {response.model} · {response.latency_ms}ms"
            if response.fallback_used:
                badge += " · FALLBACK"
            provider = response.provider
            model = response.model
            latency_ms = response.latency_ms

            summary_has_actions = False
            last_action_results: list[Any] = []
            executed_tool_specs: list[dict[str, Any]] = []
            if response.provider != "offline":
                max_agent_steps = 5
                current_reply = response.text
                loop_messages: list[ChatMessage] = [ChatMessage(role="user", content=llm_prompt)]
                failed_signatures: set[str] = set()

                for step_idx in range(max_agent_steps):
                    _, step_actions = self.action_agent.extract_actions(current_reply)
                    step_sigs = [
                        f"{str(a.get('tool', '')).lower()}:{json.dumps(a.get('args') or {}, sort_keys=True)}"
                        for a in step_actions
                    ]
                    summary = self.action_agent.run_response_actions(current_reply)
                    if not summary.results:
                        reply_text = summary.clean_text or strip_action_markup(current_reply)
                        break

                    last_action_results.extend(summary.results)
                    self.emit_neural_pulse(
                        "llm_brain",
                        "action_agent",
                        f"{len(summary.results)} tool call(s)",
                        "execution",
                        1.1,
                    )
                    for spec, res in zip(step_actions, summary.results):
                        tool_name = str(spec.get("tool") or "")
                        dst_node = "google_workspace" if ("gmail" in tool_name or "calendar" in tool_name) else "os_control"
                        self.emit_neural_pulse("action_agent", dst_node, tool_name[:48], "execution", 1.0 if res.success else 0.7)
                        if res.success:
                            executed_tool_specs.append(
                                {"tool": tool_name, "args": spec.get("args") or {}}
                            )
                    summary_has_actions = True
                    if "OS ACTION" not in badge:
                        badge += " · OS ACTION"

                    repeated_failure = False
                    for res, sig in zip(summary.results, step_sigs):
                        if not res.success and res.approved:
                            if sig in failed_signatures:
                                repeated_failure = True
                            else:
                                failed_signatures.add(sig)

                    if summary.needs_followup and step_idx < max_agent_steps - 1 and not repeated_failure:
                        tool_report = ActionAgent.format_results_for_brain(summary.results)
                        loop_messages.append(ChatMessage(role="assistant", content=current_reply))
                        followup_prompt = (
                            f"Shannu asked: {cleaned}\n\n"
                            f"Live Windows execution results:\n{tool_report}\n\n"
                            f"(Execution step {step_idx + 1} of {max_agent_steps}.) "
                            "If more actions or self-correction are needed to finish Shannu's goal, emit the next "
                            "[ULTRON_ACTION] tag(s) (do not repeat an identical failed call). "
                            "Otherwise respond directly to Shannu in your crisp JARVIS-buddy tone using only these real observed outputs."
                        )
                        followup = self.brain.think(
                            followup_prompt,
                            include_telemetry=False,
                            include_tools=(step_idx < max_agent_steps - 2),
                            record_history=False,
                            extra_messages=loop_messages,
                        )
                        if followup.provider == "offline":
                            reply_text = summary.clean_text or ActionAgent.format_results_for_user(summary.results)
                            break
                        loop_messages.append(ChatMessage(role="user", content=followup_prompt))
                        latency_ms += followup.latency_ms
                        current_reply = followup.text
                        reply_text = followup.text
                    else:
                        if summary.needs_followup and step_idx == max_agent_steps - 1:
                            tool_report = ActionAgent.format_results_for_brain(summary.results)
                            loop_messages.append(ChatMessage(role="assistant", content=current_reply))
                            final_followup = self.brain.think(
                                f"Shannu asked: {cleaned}\n\nLive Windows execution results:\n{tool_report}\n\nRespond cleanly using only these outputs.",
                                include_telemetry=False,
                                include_tools=False,
                                record_history=False,
                                extra_messages=loop_messages,
                            )
                            if final_followup.provider != "offline":
                                reply_text = final_followup.text
                                latency_ms += final_followup.latency_ms
                                break
                        user_outcomes = ActionAgent.format_results_for_user(summary.results)
                        has_issue = any((not r.success) or (not r.approved) for r in summary.results)
                        if summary.clean_text and not has_issue:
                            reply_text = summary.clean_text
                        elif summary.clean_text:
                            reply_text = f"{summary.clean_text}\n\n{user_outcomes}"
                        else:
                            reply_text = user_outcomes
                        break

                reply_text = strip_action_markup(reply_text)
                if not reply_text:
                    reply_text = (
                        ActionAgent.format_results_for_user(last_action_results)
                        if last_action_results
                        else "Done, Shannu."
                    )
                self.brain.record_turn(cleaned, reply_text, provider=provider, model=model)
                if executed_tool_specs:
                    win = str(self.screen_watcher.get_status().get("active_window") or "")
                    first_tool = executed_tool_specs[0]["tool"]
                    action_key = re.sub(r"[^a-z0-9_]+", "_", f"agent_{first_tool}_{cleaned[:28].lower()}").strip("_")
                    self.action_predictor.record_action(
                        action_key=action_key,
                        title=cleaned[:64],
                        actions=executed_tool_specs,
                        context_window=win,
                    )
                    self._broadcast_predictions(active_window=win)
            else:
                offline_results = self.action_agent.try_offline_plan(cleaned, router=self.router)
                if offline_results:
                    summary_has_actions = True
                    outcomes = ActionAgent.format_results_for_user(offline_results)
                    reply_text = (
                        f"{outcomes}\n\n"
                        "(Full AI reasoning is currently offline — add GEMINI_API_KEY to D:\\ultron\\.env "
                        "or keep Ollama running for full ChatGPT/Gemini-level understanding.)"
                    )
                    badge = "OS ACTION · OFFLINE PLANNER"
                    provider = "os_control"
                    model = "offline_planner"
                else:
                    kb_hit = self.personal_kb.match_best(cleaned)
                    if kb_hit is not None:
                        mood_local = detect_mood(cleaned)
                        reply_text = humanize_kb_answer(kb_hit["answer"], mood=mood_local["mood"])
                        badge = f"PERSONAL KB · {str(kb_hit.get('category', 'trained')).upper()}"
                        provider = "personal_kb"
                        model = str(kb_hit.get("id") or "kb")
                        self.memory_store.save_message("user", cleaned)
                        self.memory_store.save_message("assistant", reply_text, provider=provider, model=model)

                reply_text = strip_action_markup(reply_text)
                if not reply_text:
                    reply_text = "Done, Shannu."

            if (
                not summary_has_actions
                and not attachment_text
                and not agent_id
                and response.provider in {"gemini", "ollama"}
            ):
                self.instant_dataset.record_qa(cleaned, reply_text)

            if mem_updates and response.provider == "offline":
                reply_text = " ".join(mem_updates) + "\n\n" + reply_text

        if agent_id:
            self._append_agent_task(agent_id, cleaned, reply_text[:160])

        assistant_msg = {
            "id": uuid.uuid4().hex[:8],
            "role": "assistant",
            "content": reply_text,
            "badge": badge,
            "provider": provider,
            "model": model,
            "latency_ms": latency_ms,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        def _emit_synced_reply() -> None:
            self.broadcast({"type": "assistant_message", "message": assistant_msg})
            self.record_activity(f"Responded via {provider.upper()}", "brain")

        def _after_tts() -> None:
            if source == "voice" and self.wake_listener.is_running:
                self.wake_listener.extend_conversation(18.0)

        should_speak = _should_speak_current(
            not (source == "autonomous" and action_result is not None and action_result.action_name == "play_yt_music")
            and not self.cognition.quiet_mode
        )
        try:
            active_win_now = ""
            try:
                active_win_now = str(self.controller.get_active_window_title() or "")
            except Exception:
                pass
            self.cognition.record_interaction(
                cleaned,
                reply_text,
                mood_info=mood_info,
                active_window=active_win_now,
            )
        except Exception:
            pass
        if should_speak:
            mood_voice = mood_info
            active_p = self.brain.active_personality
            base_rate = mood_voice.get("tts_rate") or active_p["tts_rate"]
            adjusted_rate = self.cognition.adjust_tts_rate(base_rate)
            target_pitch = mood_voice.get("tts_pitch") or active_p["tts_pitch"]
            override_style = (adjusted_rate != active_p["tts_rate"]) or (target_pitch != active_p["tts_pitch"])
            if override_style:
                self.tts.set_style(adjusted_rate, target_pitch)
            use_stream = (
                self.voice_pipeline.streaming_tts_enabled
                and hasattr(self.tts, "speak_streaming_async")
                and (len(reply_text) > 120 or ". " in reply_text)
            )
            if use_stream:
                if override_style:
                    self.tts.set_style(adjusted_rate, target_pitch)
                try:
                    self.tts.speak_streaming_async(
                        reply_text,
                        on_first_sentence_start=_emit_synced_reply,
                        on_finish=_after_tts,
                        cache_only=fast_tts_cache_only,
                    )
                finally:
                    if override_style:
                        self.tts.set_style(active_p["tts_rate"], active_p["tts_pitch"])
            else:
                try:
                    mp3_path, spoken = self.tts.prepare_audio(reply_text, cache_only=fast_tts_cache_only)
                finally:
                    if override_style:
                        self.tts.set_style(active_p["tts_rate"], active_p["tts_pitch"])
                self.tts.speak_prepared_async(
                    mp3_path,
                    spoken,
                    on_playback_start=_emit_synced_reply,
                    on_finish=_after_tts,
                )
        else:
            self.broadcast({"type": "voice_state", "state": "idle"})
            _emit_synced_reply()
            _after_tts()

        return {"ok": True, "user": user_msg, "assistant": assistant_msg}

    def _get_agent(self, agent_id: str) -> dict[str, Any] | None:
        for agent in self._agents:
            if agent["id"] == agent_id:
                return agent
        return None

    def _append_agent_task(self, agent_id: str, task: str, summary: str) -> None:
        with self._lock:
            agent = self._get_agent(agent_id)
            if agent is not None:
                agent["tasks"].insert(
                    0,
                    {
                        "id": uuid.uuid4().hex[:6],
                        "task": task,
                        "summary": summary,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
                agent["tasks"] = agent["tasks"][:8]

    def set_personality(self, personality_id: str) -> dict[str, str]:
        personality = self.brain.set_personality(personality_id)
        self.tts.set_style(personality["tts_rate"], personality["tts_pitch"])
        self.record_activity(f"Morphing core -> {personality['name']}", "system")
        self.broadcast({"type": "personality_change", "personality": personality})
        return personality

    def get_memory_payload(self) -> dict[str, Any]:
        profile = self.memory_manager.get_profile()
        status = self.memory_manager.get_status()
        return {
            "profile": profile.model_dump(mode="json"),
            "status": status.model_dump(mode="json"),
        }

    def get_telemetry_payload(self) -> dict[str, Any]:
        snap = get_system_snapshot()
        brain_status = self.brain.get_status()
        mem_status = self.memory_manager.get_status()
        active_model = (
            brain_status.gemini_model
            if (brain_status.active_preference != "ollama" and brain_status.gemini_configured)
            else (brain_status.ollama_model if brain_status.ollama_reachable else "offline")
        )
        with self._lock:
            active_agents = [a["name"] for a in self._agents if a["active"]]
            activities = list(self._activities)[:12]
        vision_status = self.screen_watcher.get_status()
        active_win = str(vision_status.get("active_window") or "")
        preds = [p.model_dump(mode="json") for p in self.action_predictor.predict_next(active_window=active_win, limit=3)]
        return {
            "system": snap.model_dump(),
            "brain": brain_status.model_dump(),
            "active_model": active_model,
            "memory": mem_status.model_dump(),
            "voice": {
                "tts_enabled": self.tts.enabled,
                "tts_voice": self.tts.voice_name,
                "is_speaking": self.tts.is_speaking,
                "is_listening": self._is_listening,
                "wake_enabled": self.wake_listener.is_running,
                "wake_word": self.settings.ultron_wake_word,
                "stt_language": self.stt.language,
                "stt_engine": self.stt.engine_name,
                "conversation_active": self.wake_listener.in_conversation,
            },
            "active_agents": active_agents,
            "activities": activities,
            "personality": self.brain.active_personality,
            "security": self.security_gate.get_policy(),
            "warmup_state": self.brain.warmup_state,
            "power": {
                "sleeping": self._is_sleeping,
                "idle_sleep_seconds": self.settings.ultron_idle_sleep_seconds,
            },
            "dataset": {
                "intents": self.instant_dataset.intent_count,
                "learned": self.instant_dataset.learned_count,
            },
            "vision": vision_status,
            "google": self.google_workspace.get_status(),
            "devices": self.device_tracker.get_summary(),
            "comms": self.comms_hub.get_summary(),
            "continuity": {
                "active_protocol": self.continuity.get_active_protocol(),
                "active_mission": self.continuity.get_active_mission(),
                "tunnel_enabled": bool(self.continuity.get_tunnel_status().get("enabled")),
                "clipboard_count": len(self.continuity.get_clipboard(limit=50)),
            },
            "predictor": {
                "predictions": preds,
                "metrics": self.action_predictor.get_metrics(),
                "full_control_auto": self.settings.ultron_full_control_auto_complete,
                "auto_execute_confidence": self.settings.ultron_auto_execute_confidence,
            },
        }

    def get_status_payload(self) -> dict[str, Any]:
        profile = self.memory_manager.get_profile()
        telemetry = self.get_telemetry_payload()
        return {
            "online": True,
            "version": "7.0",
            "greeting": build_greeting(profile.operator_name),
            "operator_name": profile.operator_name,
            "hotkey": self.settings.ultron_hotkey,
            "personalities": list_personalities(),
            **telemetry,
        }

    def get_neural_schema_payload(self) -> dict[str, Any]:
        """Build the live cognitive, sensory, memory, and execution neural topology for HUD visualization."""
        snap = get_system_snapshot()
        brain_status = self.brain.get_status()
        profile = self.memory_manager.get_profile()
        mem_status = self.memory_manager.get_status()
        vision_status = self.screen_watcher.get_status()
        google_status = self.google_workspace.get_status()
        active_win = str(vision_status.get("active_window") or "")
        preds = self.action_predictor.predict_next(active_window=active_win, limit=3)
        pred_metrics = self.action_predictor.get_metrics()
        sec_policy = self.security_gate.get_policy()
        tasks = self.autonomous_manager.list_tasks()
        jobs = self.autonomous_manager.list_jobs()

        active_model = (
            brain_status.gemini_model
            if (brain_status.active_preference != "ollama" and brain_status.gemini_configured)
            else (brain_status.ollama_model if brain_status.ollama_reachable else "offline")
        )
        with self._lock:
            active_agent_names = [a["name"] for a in self._agents if a["active"]]
            pulses = list(self._neural_pulses)[:25]

        with self.google_workspace._lock:
            next_event_title = (
                self.google_workspace._cached_events[0].summary
                if self.google_workspace._cached_events
                else "No cached event"
            )

        personality = self.brain.active_personality
        full_auto = bool(self.settings.ultron_full_control_auto_complete)
        sec_guarded = bool(sec_policy.get("require_high_approval", True)) and not full_auto

        nodes: list[dict[str, Any]] = [
            {
                "id": "ultron_core",
                "label": "U.L.T.R.O.N CORE",
                "subtitle": personality.get("name", "ULTRON PRIME"),
                "layer": "core",
                "status": "SLEEPING" if self._is_sleeping else "ACTIVE",
                "active": not self._is_sleeping,
                "metrics": {
                    "personality": personality.get("name", "ULTRON PRIME"),
                    "cpu_percent": round(float(snap.cpu_percent), 1),
                    "ram_percent": round(float(snap.ram_percent), 1),
                    "sleeping": self._is_sleeping,
                },
                "nav_page": "overview",
            },
            {
                "id": "voice_io",
                "label": "Voice & Wake",
                "subtitle": self.stt.engine_name,
                "layer": "sensory",
                "status": "ACTIVE" if (self.wake_listener.is_running or self.tts.enabled) else "STANDBY",
                "active": bool(self.wake_listener.is_running or self.tts.enabled),
                "metrics": {
                    "stt_engine": self.stt.engine_name,
                    "tts_enabled": self.tts.enabled,
                    "wake_enabled": self.wake_listener.is_running,
                    "tts_voice": self.tts.voice_name,
                },
                "nav_page": "overview",
            },
            {
                "id": "screen_copilot",
                "label": "Screen Copilot",
                "subtitle": active_win[:28] if active_win else ("Watching" if vision_status.get("enabled") else "Standby"),
                "layer": "sensory",
                "status": "ACTIVE" if vision_status.get("enabled") else "STANDBY",
                "active": bool(vision_status.get("enabled")),
                "metrics": {
                    "enabled": bool(vision_status.get("enabled")),
                    "paused": bool(vision_status.get("paused")),
                    "active_window": active_win or "Idle",
                    "has_pending_proposal": bool(vision_status.get("pending_proposal")),
                },
                "nav_page": "vision",
            },
            {
                "id": "google_workspace",
                "label": "Gmail & Calendar",
                "subtitle": f"{google_status.get('unread_count', 0)} unread · {google_status.get('upcoming_events_count', 0)} events",
                "layer": "sensory",
                "status": (
                    "ACTIVE"
                    if (google_status.get("gmail_connected") or google_status.get("calendar_connected"))
                    else "STANDBY"
                ),
                "active": bool(google_status.get("gmail_connected") or google_status.get("calendar_connected")),
                "metrics": {
                    "gmail_connected": bool(google_status.get("gmail_connected")),
                    "gmail_method": google_status.get("gmail_method", "none"),
                    "unread_count": int(google_status.get("unread_count", 0)),
                    "calendar_connected": bool(google_status.get("calendar_connected")),
                    "upcoming_events_count": int(google_status.get("upcoming_events_count", 0)),
                    "next_event": next_event_title,
                },
                "nav_page": "settings",
            },
            {
                "id": "instant_dataset",
                "label": "Instant Recall",
                "subtitle": f"{self.instant_dataset.intent_count} intents · {self.instant_dataset.learned_count} learned",
                "layer": "sensory",
                "status": "ACTIVE",
                "active": True,
                "metrics": {
                    "intents": self.instant_dataset.intent_count,
                    "learned": self.instant_dataset.learned_count,
                },
                "nav_page": "memory",
            },
            {
                "id": "llm_brain",
                "label": "Dual-LLM Brain",
                "subtitle": active_model,
                "layer": "cognition",
                "status": "ACTIVE" if (brain_status.gemini_configured or brain_status.ollama_reachable) else "STANDBY",
                "active": bool(brain_status.gemini_configured or brain_status.ollama_reachable),
                "metrics": {
                    "active_model": active_model,
                    "provider_preference": brain_status.active_preference,
                    "gemini_configured": brain_status.gemini_configured,
                    "ollama_reachable": brain_status.ollama_reachable,
                    "warmup_state": self.brain.warmup_state,
                    "tutor_lessons": len([l for l in self.tutor_engine.list_lessons() if l.enabled]),
                    "tutor_skills": len([s for s in self.tutor_engine.list_skills() if s.enabled]),
                },
                "nav_page": "settings",
            },
            {
                "id": "memory_graph",
                "label": "Memory Store",
                "subtitle": f"{mem_status.backend.upper()} · {len(profile.facts)} facts",
                "layer": "cognition",
                "status": "ACTIVE",
                "active": True,
                "metrics": {
                    "backend": mem_status.backend,
                    "connected": mem_status.connected,
                    "facts_count": len(profile.facts),
                    "messages_count": mem_status.messages_count,
                },
                "nav_page": "memory",
            },
            {
                "id": "predictor",
                "label": "Action Predictor",
                "subtitle": f"{pred_metrics.get('precision_percent', 0)}% precision · {len(preds)} queued",
                "layer": "cognition",
                "status": "ACTIVE" if (preds or pred_metrics.get("total_recorded", 0) > 0) else "STANDBY",
                "active": bool(preds or pred_metrics.get("total_recorded", 0) > 0),
                "metrics": {
                    "precision_percent": pred_metrics.get("precision_percent", 0),
                    "total_recorded": pred_metrics.get("total_recorded", 0),
                    "full_control_auto": full_auto,
                    "queued_predictions": len(preds),
                },
                "nav_page": "vision",
            },
            {
                "id": "action_agent",
                "label": "ReAct Action Agent",
                "subtitle": f"{len(active_agent_names)} active agents",
                "layer": "execution",
                "status": "ACTIVE" if active_agent_names else "STANDBY",
                "active": bool(active_agent_names),
                "metrics": {
                    "active_agents": active_agent_names,
                    "active_count": len(active_agent_names),
                },
                "nav_page": "agents",
            },
            {
                "id": "security_gate",
                "label": "SecurityGate",
                "subtitle": "FULL AUTO" if full_auto else ("GUARDED" if sec_guarded else "PERMISSIVE"),
                "layer": "execution",
                "status": "ACTIVE",
                "active": True,
                "metrics": {
                    "mode": "Full Auto" if full_auto else ("Guarded" if sec_guarded else "Permissive"),
                    "require_high_approval": bool(sec_policy.get("require_high_approval", True)),
                    "full_autonomous": bool(sec_policy.get("full_autonomous", False)),
                },
                "nav_page": "settings",
            },
            {
                "id": "os_control",
                "label": "Windows OS Control",
                "subtitle": "Apps · Browser · Input",
                "layer": "execution",
                "status": "ACTIVE",
                "active": True,
                "metrics": {
                    "os": f"{snap.os_name} {snap.os_release}",
                    "hostname": snap.hostname,
                    "capabilities": ["apps", "browser", "keyboard", "mouse", "powershell"],
                },
                "nav_page": "automation",
            },
            {
                "id": "autonomous_tasks",
                "label": "Autonomous Scheduler",
                "subtitle": f"{len(tasks)} tasks · {len(jobs)} jobs",
                "layer": "execution",
                "status": "ACTIVE" if (tasks or jobs) else "STANDBY",
                "active": bool(tasks or jobs),
                "metrics": {
                    "tasks_count": len(tasks),
                    "jobs_count": len(jobs),
                },
                "nav_page": "tasks",
            },
        ]

        edges: list[dict[str, Any]] = [
            {"id": "e-voice-core", "source": "voice_io", "target": "ultron_core", "label": "audio stream", "kind": "sensory", "weight": 0.9, "active": bool(self.wake_listener.is_running or self.tts.enabled)},
            {"id": "e-vision-core", "source": "screen_copilot", "target": "ultron_core", "label": "live frame", "kind": "sensory", "weight": 0.85, "active": bool(vision_status.get("enabled"))},
            {"id": "e-google-core", "source": "google_workspace", "target": "ultron_core", "label": "inbox & events", "kind": "sensory", "weight": 0.8, "active": bool(google_status.get("gmail_connected") or google_status.get("calendar_connected"))},
            {"id": "e-dataset-core", "source": "instant_dataset", "target": "ultron_core", "label": "fast recall", "kind": "sensory", "weight": 0.75, "active": True},
            {"id": "e-core-brain", "source": "ultron_core", "target": "llm_brain", "label": "intent routing", "kind": "cognition", "weight": 1.0, "active": bool(brain_status.gemini_configured or brain_status.ollama_reachable)},
            {"id": "e-core-memory", "source": "ultron_core", "target": "memory_graph", "label": "store/recall", "kind": "memory", "weight": 0.9, "active": True},
            {"id": "e-memory-brain", "source": "memory_graph", "target": "llm_brain", "label": "context fusion", "kind": "memory", "weight": 0.9, "active": True},
            {"id": "e-core-predictor", "source": "ultron_core", "target": "predictor", "label": "habit stream", "kind": "cognition", "weight": 0.85, "active": bool(preds or pred_metrics.get("total_recorded", 0) > 0)},
            {"id": "e-vision-predictor", "source": "screen_copilot", "target": "predictor", "label": "window context", "kind": "cognition", "weight": 0.8, "active": bool(vision_status.get("enabled"))},
            {"id": "e-brain-agent", "source": "llm_brain", "target": "action_agent", "label": "ReAct tool plan", "kind": "execution", "weight": 0.95, "active": True},
            {"id": "e-pred-agent", "source": "predictor", "target": "action_agent", "label": "next action", "kind": "execution", "weight": 0.8, "active": bool(preds)},
            {"id": "e-agent-sec", "source": "action_agent", "target": "security_gate", "label": "risk check", "kind": "security", "weight": 0.95, "active": True},
            {"id": "e-sec-os", "source": "security_gate", "target": "os_control", "label": "authorized exec", "kind": "execution", "weight": 0.95, "active": True},
            {"id": "e-agent-google", "source": "action_agent", "target": "google_workspace", "label": "mail/cal read", "kind": "execution", "weight": 0.7, "active": bool(google_status.get("gmail_connected") or google_status.get("calendar_connected"))},
            {"id": "e-core-tasks", "source": "ultron_core", "target": "autonomous_tasks", "label": "cron triggers", "kind": "signal", "weight": 0.7, "active": bool(tasks or jobs)},
            {"id": "e-tasks-os", "source": "autonomous_tasks", "target": "os_control", "label": "scheduled run", "kind": "execution", "weight": 0.7, "active": bool(tasks or jobs)},
        ]

        recent_facts = list(profile.facts)[-6:]
        for idx, fact in enumerate(recent_facts):
            fact_id = f"mem_fact_{idx}"
            short_fact = fact if len(fact) <= 34 else f"{fact[:31]}..."
            nodes.append(
                {
                    "id": fact_id,
                    "label": short_fact,
                    "subtitle": "Memory Fact",
                    "layer": "memory_fact",
                    "status": "STORED",
                    "active": True,
                    "metrics": {"fact": fact, "index": idx},
                    "nav_page": "memory",
                }
            )
            edges.append(
                {
                    "id": f"e-{fact_id}",
                    "source": fact_id,
                    "target": "memory_graph",
                    "label": "memory synapse",
                    "kind": "memory",
                    "weight": 0.65,
                    "active": True,
                }
            )

        for pred in preds[:3]:
            pred_id = f"pred_{pred.prediction_id}"
            short_title = pred.title if len(pred.title) <= 34 else f"{pred.title[:31]}..."
            nodes.append(
                {
                    "id": pred_id,
                    "label": short_title,
                    "subtitle": f"{int(round(pred.confidence * 100))}% confidence",
                    "layer": "prediction",
                    "status": "READY",
                    "active": True,
                    "metrics": {
                        "prediction_id": pred.prediction_id,
                        "confidence": pred.confidence,
                        "reason": pred.reason,
                        "source": pred.source,
                    },
                    "nav_page": "vision",
                }
            )
            edges.append(
                {
                    "id": f"e-{pred_id}",
                    "source": "predictor",
                    "target": pred_id,
                    "label": f"{int(round(pred.confidence * 100))}%",
                    "kind": "cognition",
                    "weight": max(0.45, float(pred.confidence)),
                    "active": True,
                }
            )

        return {
            "nodes": nodes,
            "edges": edges,
            "pulses": pulses,
            "summary": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "active_nodes": sum(1 for n in nodes if n["active"]),
                "personality": personality,
                "active_model": active_model,
                "facts_count": len(profile.facts),
                "predictions_count": len(preds),
            },
        }

    def execute_automation(self, action: str, target: str = "") -> dict[str, Any]:
        act = action.strip().lower()
        dispatch = {
            "open_app": lambda: self.controller.open_app(target),
            "close_app": lambda: self.controller.close_app(target),
            "list_running_apps": lambda: self.controller.list_running_apps(),
            "focus_window": lambda: self.controller.focus_window(target),
            "minimize_window": lambda: self.controller.minimize_window(target),
            "maximize_window": lambda: self.controller.maximize_window(target),
            "open_folder": lambda: self.controller.open_folder(target),
            "open_url": lambda: self.controller.open_url(target),
            "web_search": lambda: self.controller.web_search(target),
            "play_yt_music": lambda: self.controller.play_yt_music(target),
            "volume_up": lambda: self.controller.adjust_volume("up"),
            "volume_down": lambda: self.controller.adjust_volume("down"),
            "volume_mute": lambda: self.controller.adjust_volume("mute"),
            "set_brightness": lambda: self.controller.set_brightness(int(target or 70)),
            "open_setting": lambda: self.controller.open_setting(target),
            "read_clipboard": lambda: self.controller.read_clipboard(),
            "list_files": lambda: self.controller.list_files(target),
            "find_files": lambda: self.controller.find_files(target),
            "media_play_pause": lambda: self.controller.media_control("play_pause"),
            "media_next": lambda: self.controller.media_control("next"),
            "media_previous": lambda: self.controller.media_control("previous"),
            "screenshot": lambda: self.controller.take_screenshot(),
            "minimize_all": lambda: self.controller.minimize_all(),
            "lock_screen": lambda: self.controller.lock_screen(),
            "sleep_pc": lambda: self.controller.sleep_pc(),
            "shutdown_pc": lambda: self.controller.shutdown_pc(),
            "restart_pc": lambda: self.controller.restart_pc(),
            "system_report": lambda: self.controller.get_system_report(),
            "run_powershell": lambda: self.controller.run_powershell(target),
        }
        handler = dispatch.get(act)
        if handler is None:
            raise HTTPException(status_code=400, detail=f"Unsupported automation action: {action}")
        res = handler()
        return res.model_dump()

    def get_mobile_pairing_status(self, include_token: bool = False) -> dict[str, Any]:
        lan_ip = _get_local_lan_ip()
        port = int(self.settings.ultron_api_port or 8765)
        token = (self.settings.ultron_mobile_token or "").strip()
        payload: dict[str, Any] = {
            "lan_enabled": bool(self.settings.ultron_mobile_lan_enabled),
            "lan_ip": lan_ip,
            "port": port,
            "companion_url": f"http://{lan_ip}:{port}",
            "token_configured": bool(token),
        }
        if include_token:
            payload["token"] = token
        return payload

    def configure_mobile_pairing(
        self,
        lan_enabled: bool | None = None,
        rotate_token: bool = False,
        save_to_env: bool = True,
    ) -> dict[str, Any]:
        if lan_enabled is not None:
            self.settings.ultron_mobile_lan_enabled = bool(lan_enabled)
        if rotate_token or (self.settings.ultron_mobile_lan_enabled and not self.settings.ultron_mobile_token.strip()):
            self.settings.ultron_mobile_token = secrets.token_urlsafe(18)

        if save_to_env:
            env_path = getattr(self, "_env_path", None) or self.google_workspace._env_path
            update_env_file(
                env_path,
                {
                    "ULTRON_MOBILE_LAN_ENABLED": "true" if self.settings.ultron_mobile_lan_enabled else "false",
                    "ULTRON_MOBILE_TOKEN": self.settings.ultron_mobile_token,
                },
            )
        return {"ok": True, **self.get_mobile_pairing_status(include_token=True)}

    def ingest_mobile_message(self, app: str, sender: str, text: str) -> dict[str, Any]:
        """Store an incoming iPhone message relay item (e.g., WhatsApp) for ULTRON readout & Comms Hub."""
        entry = {
            "id": uuid.uuid4().hex[:8],
            "app": (app or "whatsapp").strip().lower(),
            "sender": (sender or "Unknown").strip()[:80],
            "text": (text or "").strip()[:800],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._mobile_messages.appendleft(entry)
        if entry["app"] == "whatsapp":
            self.comms_hub.log_whatsapp(
                sender=entry["sender"],
                text=entry["text"],
                direction="incoming",
                source="relay",
            )
            self.broadcast({"type": "comms_update", "activity": self.comms_hub.get_activity()})
        self.record_activity(f"Relayed {entry['app'].title()} message from {entry['sender']}", "system")
        return entry

    def get_mobile_messages(self, app: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """Return recent relayed mobile messages, optionally filtered by app."""
        with self._lock:
            items = list(self._mobile_messages)
        if app:
            target = app.strip().lower()
            items = [item for item in items if item.get("app") == target]
        return items[: max(1, min(30, int(limit)))]

    def ring_laptop_beacon(self, message: str = "") -> dict[str, Any]:
        """Wake the Windows laptop HUD, play a locator chime, and speak a beacon alert."""
        if self._is_sleeping:
            self.wake_from_sleep(source="locator_beacon", announce=False)
        if self._on_summon is not None:
            try:
                self._on_summon()
            except Exception:
                pass
        self.broadcast({"type": "summon", "reason": "locator_beacon"})

        if os.name == "nt":
            def _chime() -> None:
                try:
                    import winsound

                    for freq, dur in ((880, 180), (1175, 180), (1480, 260)):
                        winsound.Beep(freq, dur)
                        time.sleep(0.06)
                except Exception:
                    pass

            threading.Thread(target=_chime, daemon=True, name="ultron-laptop-beacon").start()

        spoken_text = message.strip() or "Locator beacon activated! Your Windows laptop is right here, Shannu."
        if self.tts.enabled:
            mp3_path, clean = self.tts.prepare_audio(spoken_text)
            self.tts.speak_prepared_async(mp3_path, clean)

        self.record_activity("Laptop locator beacon activated", "system")
        return {"ok": True, "device_id": "windows-laptop", "spoken": spoken_text}

    def push_to_direct_clients(self, payload: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed() or not self._direct_clients:
            return

        async def _send_direct() -> None:
            stale: list[WebSocket] = []
            for ws in list(self._direct_clients):
                try:
                    await ws.send_json(payload)
                except Exception:
                    stale.append(ws)
            for ws in stale:
                self._direct_clients.discard(ws)

        try:
            running = asyncio.get_running_loop()
            if running is loop:
                loop.create_task(_send_direct())
                return
        except RuntimeError:
            pass
        asyncio.run_coroutine_threadsafe(_send_direct(), loop)

    def save_voicemail_to_db(
        self,
        caller: str,
        phone: str = "",
        note: str = "",
        duration_seconds: int = 0,
        source: str = "iphone_voicemail",
    ) -> dict[str, Any]:
        entry = self.comms_hub.save_voicemail_note(
            caller=caller,
            phone=phone,
            note=note,
            duration_seconds=duration_seconds,
            source=source,
        )
        if note.strip():
            self.memory_store.add_fact(f"Voicemail note from {entry['title']}: {note.strip()[:220]}")
        activity = self.comms_hub.get_activity()
        self.record_activity(f"Voicemail note saved from {entry['title']}", "system")
        self.broadcast({"type": "comms_update", "activity": activity})
        self.push_to_direct_clients({"type": "voicemail_saved", "entry": entry, "activity": activity})
        return entry

    def execute_device_command(self, target_device_id: str, action: str, message: str = "") -> dict[str, Any]:
        """Execute a tracking/locator command on the Windows laptop or queue one for the paired iPhone."""
        target = (target_device_id or "windows-laptop").strip()
        act = (action or "ring").strip().lower()
        win = str(self.screen_watcher.get_status().get("active_window") or "")

        result_payload: dict[str, Any]
        if target in {"windows-laptop", "laptop", "pc"}:
            if act == "lock_laptop":
                lock_res = self.controller.lock_screen()
                self.record_activity("Laptop locked remotely from iPhone tracker", "security")
                result_payload = {"ok": bool(lock_res.success), "action": act, "detail": lock_res.message}
            elif act == "locate":
                laptop = self.device_tracker.refresh_laptop_status(active_window=win, force_geo=True)
                result_payload = {"ok": True, "action": act, "laptop": laptop}
            else:
                beacon = self.ring_laptop_beacon(message=message)
                result_payload = {"ok": True, "action": "ring", **beacon}
        else:
            cmd = self.device_tracker.queue_command(target_device_id=target, action=act, message=message)
            self.record_activity(f"Queued '{act}' command for {target}", "system")
            self.push_to_direct_clients({"type": "remote_command", "command": cmd})
            result_payload = {"ok": True, "action": act, "queued": True, "command": cmd}

        registry = self.device_tracker.get_registry(refresh_laptop=False, active_window=win)
        self.broadcast({"type": "device_update", "registry": registry})
        self.push_to_direct_clients({"type": "device_live_update", "registry": registry})
        return {**result_payload, "registry": registry}

    def shutdown(self) -> None:
        self.audio_visualizer.stop()
        self.direct_beacon.stop()
        self.screen_watcher.stop()
        self.autonomous_manager.stop()
        self.wake_listener.stop()
        self.tts.stop()


def create_app(
    service: UltronService | None = None,
    static_dir: Path | None = None,
) -> FastAPI:
    """Create the FastAPI application exposing ULTRON REST + WebSocket APIs and optional React UI."""
    svc = service or UltronService(start_wake_listener=False)
    ui_dist = static_dir or (Path(__file__).resolve().parent.parent / "ui" / "dist")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        svc.set_event_loop(asyncio.get_running_loop())
        stop_bg = asyncio.Event()

        async def _telemetry_loop() -> None:
            prev_wall = time.time()
            prev_mono = time.monotonic()
            while not stop_bg.is_set():
                now_wall = time.time()
                now_mono = time.monotonic()
                wall_jump = (now_wall - prev_wall) - (now_mono - prev_mono)
                prev_wall = now_wall
                prev_mono = now_mono
                if wall_jump > 20.0 and svc.settings.ultron_welcome_back_on_resume:
                    if svc.is_sleeping:
                        await asyncio.to_thread(svc.wake_from_sleep, "wall_resume", False)
                    await asyncio.to_thread(svc.trigger_system_greeting, "welcome_back")

                await asyncio.to_thread(svc.check_idle_sleep)
                if svc._ws_clients and not svc.is_sleeping:
                    payload = await asyncio.to_thread(svc.get_telemetry_payload)
                    svc.broadcast({"type": "telemetry", "data": payload})
                poll_interval = 30.0 if svc.is_sleeping else 5.0
                try:
                    await asyncio.wait_for(stop_bg.wait(), timeout=poll_interval)
                except asyncio.TimeoutError:
                    continue

        task = asyncio.create_task(_telemetry_loop())
        try:
            yield
        finally:
            stop_bg.set()
            task.cancel()
            svc.set_event_loop(None)

    app = FastAPI(title="ULTRON OS Core API", version="7.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def mobile_lan_auth_middleware(request: Request, call_next):
        client_host = request.client.host if request.client else "127.0.0.1"
        if (
            request.url.path.startswith("/api/")
            and client_host not in {"127.0.0.1", "::1", "localhost", "testclient"}
        ):
            expected_token = (svc.settings.ultron_mobile_token or "").strip()
            if expected_token:
                supplied = (
                    request.headers.get("X-ULTRON-Token")
                    or request.query_params.get("token")
                    or ""
                ).strip()
                if not supplied or not hmac.compare_digest(supplied, expected_token):
                    return JSONResponse(
                        {"detail": "Unauthorized mobile client. Provide valid X-ULTRON-Token."},
                        status_code=401,
                    )
        return await call_next(request)

    @app.get("/api/status")
    async def api_status() -> dict[str, Any]:
        return await asyncio.to_thread(svc.get_status_payload)

    @app.get("/api/telemetry")
    async def api_telemetry() -> dict[str, Any]:
        return await asyncio.to_thread(svc.get_telemetry_payload)

    @app.post("/api/chat")
    async def api_chat(req: ChatRequest) -> dict[str, Any]:
        return await asyncio.to_thread(
            svc.process_command,
            req.message,
            req.attachment_name,
            req.attachment_text,
            req.agent,
            req.source,
        )

    @app.get("/api/history")
    async def api_history(limit: int = 40) -> dict[str, Any]:
        messages = await asyncio.to_thread(svc.memory_store.get_recent_messages, limit)
        return {"messages": messages}

    @app.post("/api/history/clear")
    async def api_history_clear() -> dict[str, Any]:
        svc.brain.clear_history()
        svc.record_activity("Started new conversation session", "brain")
        return {"ok": True}

    @app.get("/api/memory")
    async def api_memory() -> dict[str, Any]:
        return await asyncio.to_thread(svc.get_memory_payload)

    @app.post("/api/memory/fact")
    async def api_memory_add_fact(req: MemoryFactRequest) -> dict[str, Any]:
        await asyncio.to_thread(svc.memory_store.add_fact, req.fact)
        payload = await asyncio.to_thread(svc.get_memory_payload)
        svc.broadcast({"type": "memory_update", "memory": payload})
        return payload

    @app.delete("/api/memory/fact")
    async def api_memory_delete_fact(keyword: str) -> dict[str, Any]:
        await asyncio.to_thread(svc.memory_store.remove_fact, keyword)
        payload = await asyncio.to_thread(svc.get_memory_payload)
        svc.broadcast({"type": "memory_update", "memory": payload})
        return payload

    @app.post("/api/memory/name")
    async def api_memory_set_name(req: MemoryNameRequest) -> dict[str, Any]:
        await asyncio.to_thread(svc.memory_store.set_operator_name, req.name)
        payload = await asyncio.to_thread(svc.get_memory_payload)
        svc.broadcast({"type": "memory_update", "memory": payload})
        return payload

    @app.get("/api/agents")
    async def api_agents() -> dict[str, Any]:
        with svc._lock:
            return {"agents": list(svc._agents)}

    @app.post("/api/agents/{agent_id}/toggle")
    async def api_agent_toggle(agent_id: str) -> dict[str, Any]:
        with svc._lock:
            agent = svc._get_agent(agent_id)
            if agent is None:
                raise HTTPException(status_code=404, detail="Agent not found")
            agent["active"] = not agent["active"]
            agent["status"] = "ACTIVE" if agent["active"] else "STANDBY"
            svc.record_activity(
                f"{agent['name']} -> {agent['status']}",
                "agents",
            )
            return {"agent": agent}

    @app.post("/api/agents/{agent_id}/run")
    async def api_agent_run(agent_id: str, req: AgentRunRequest) -> dict[str, Any]:
        agent = svc._get_agent(agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="Agent not found")
        if not agent["active"]:
            agent["active"] = True
            agent["status"] = "ACTIVE"
        return await asyncio.to_thread(
            svc.process_command,
            req.task,
            None,
            None,
            agent_id,
            "agent",
        )

    @app.post("/api/automation/execute")
    async def api_automation_execute(req: AutomationRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.execute_automation, req.action, req.target)

    @app.get("/api/screenshots/latest")
    async def api_latest_screenshot():
        screenshots_dir = svc.settings.data_dir / "screenshots"
        if not screenshots_dir.exists():
            raise HTTPException(status_code=404, detail="No screenshots captured yet")
        files = sorted(screenshots_dir.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            raise HTTPException(status_code=404, detail="No screenshots captured yet")
        return FileResponse(files[0], media_type="image/png")

    @app.post("/api/voice/listen")
    async def api_voice_listen() -> dict[str, Any]:
        svc.trigger_listen_once()
        return {"ok": True}

    @app.post("/api/voice/tts")
    async def api_voice_tts(req: ToggleRequest) -> dict[str, Any]:
        svc.tts.enabled = req.enabled
        if not req.enabled:
            svc.tts.stop()
        svc.record_activity(f"Voice output {'enabled' if req.enabled else 'muted'}", "voice")
        return {"enabled": svc.tts.enabled}

    @app.post("/api/voice/wake")
    async def api_voice_wake(req: ToggleRequest) -> dict[str, Any]:
        if req.enabled:
            svc.wake_listener.start()
        else:
            svc.wake_listener.stop()
        svc.record_activity(
            f"Wake word ('{svc.settings.ultron_wake_word}') {'armed' if req.enabled else 'disarmed'}",
            "voice",
        )
        return {"enabled": svc.wake_listener.is_running}

    @app.post("/api/voice/stop")
    async def api_voice_stop() -> dict[str, Any]:
        svc.tts.stop()
        return {"ok": True}

    @app.post("/api/settings")
    async def api_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
        if req.provider is not None:
            svc.brain.set_provider(req.provider)
        if req.stt_language is not None:
            svc.stt.set_language(req.stt_language)
            svc.settings.ultron_stt_language = req.stt_language
        if req.wake_word is not None:
            svc.settings.ultron_wake_word = req.wake_word
            svc.wake_listener.set_wake_word(req.wake_word)
        if req.tts_voice is not None:
            svc.tts.set_voice(req.tts_voice)
        if req.voice_enabled is not None:
            svc.tts.enabled = req.voice_enabled
        if req.wake_enabled is not None:
            if req.wake_enabled:
                svc.wake_listener.start()
            else:
                svc.wake_listener.stop()
        if req.full_autonomous is not None:
            svc.security_gate.set_policy(
                require_medium_approval=False,
                require_high_approval=not req.full_autonomous,
            )
            svc.record_activity(
                f"System Control Mode -> {'FULL AUTONOMOUS (Admin Override)' if req.full_autonomous else 'SUPERVISED'}",
                "security",
            )
        if req.idle_sleep_seconds is not None:
            svc.settings.ultron_idle_sleep_seconds = max(0, int(req.idle_sleep_seconds))
            svc.touch_activity()
        return await asyncio.to_thread(svc.get_status_payload)

    @app.post("/api/power/sleep")
    async def api_power_sleep() -> dict[str, Any]:
        return await asyncio.to_thread(svc.enter_sleep_mode, "ui", False)

    @app.post("/api/power/wake")
    async def api_power_wake() -> dict[str, Any]:
        woken = await asyncio.to_thread(svc.wake_from_sleep, "ui", False)
        if svc._on_summon is not None:
            svc._on_summon()
        return {"ok": True, "woken": woken, "sleeping": svc.is_sleeping}

    @app.get("/api/personalities")
    async def api_personalities() -> dict[str, Any]:
        return {
            "active": svc.brain.active_personality,
            "personalities": list_personalities(),
        }

    @app.post("/api/personality")
    async def api_set_personality(req: PersonalityRequest) -> dict[str, Any]:
        personality = await asyncio.to_thread(svc.set_personality, req.personality_id)
        return {"ok": True, "personality": personality}

    @app.post("/api/security/{request_id}/decision")
    async def api_security_decision(request_id: str, req: SecurityDecisionRequest) -> dict[str, Any]:
        resolved = svc.resolve_approval(request_id, req.approved)
        if not resolved:
            raise HTTPException(status_code=404, detail="Approval request expired or not found")
        return {"ok": True, "approved": req.approved}

    @app.post("/api/window/{action}")
    async def api_window_action(action: str) -> dict[str, Any]:
        if svc._on_window_action is None:
            return {"ok": False, "reason": "No native desktop window attached"}
        result = svc._on_window_action(action)
        return {"ok": True, "result": result}

    @app.post("/api/vision/analyze")
    async def api_vision_analyze(req: VisionAnalyzeRequest) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if req.image_base64:
                raw_b64 = req.image_base64.split(",", 1)[-1]
                img_bytes = base64.b64decode(raw_b64)
            else:
                img_bytes, _ = svc.controller.capture_screen_bytes()
            resp = svc.brain.analyze_image(req.prompt, img_bytes, mime_type=req.mime_type)
            return resp.model_dump()

        return await asyncio.to_thread(_run)

    @app.get("/api/vision/watcher")
    async def api_vision_watcher_status() -> dict[str, Any]:
        return await asyncio.to_thread(svc.screen_watcher.get_status)

    @app.post("/api/vision/watcher")
    async def api_vision_watcher_update(req: ScreenWatcherUpdateRequest) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if req.enabled is not None:
                svc.settings.ultron_screen_watch_enabled = req.enabled
            status = svc.screen_watcher.set_config(
                enabled=req.enabled,
                pause_threshold_seconds=req.pause_threshold_seconds,
                sample_interval_seconds=req.sample_interval_seconds,
            )
            proposal = None
            if req.check_now:
                prop = svc.screen_watcher.step_once(force_analyze=True)
                status = svc.screen_watcher.get_status()
                proposal = prop.model_dump(mode="json") if prop is not None else None
            svc.broadcast({"type": "telemetry", "data": svc.get_telemetry_payload()})
            return {"ok": True, "vision": status, "proposal": proposal}

        return await asyncio.to_thread(_run)

    @app.get("/api/vision/live-frame")
    async def api_vision_live_frame():
        frame = svc.screen_watcher.get_latest_frame()
        if not frame:
            raise HTTPException(status_code=404, detail="No live frame captured yet")
        return Response(content=frame, media_type="image/jpeg")

    @app.post("/api/vision/proposals/{proposal_id}/decision")
    async def api_vision_proposal_decision(proposal_id: str, req: SecurityDecisionRequest) -> dict[str, Any]:
        result = await asyncio.to_thread(svc.resolve_screen_proposal, proposal_id, req.approved)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=str(result.get("error") or "Proposal not found"))
        return result

    @app.get("/api/predictor/next")
    async def api_predictor_next(limit: int = 3) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            win = str(svc.screen_watcher.get_status().get("active_window") or "")
            preds = svc.action_predictor.predict_next(active_window=win, limit=limit)
            return {
                "predictions": [p.model_dump(mode="json") for p in preds],
                "metrics": svc.action_predictor.get_metrics(),
                "full_control_auto": svc.settings.ultron_full_control_auto_complete,
                "auto_execute_confidence": svc.settings.ultron_auto_execute_confidence,
            }

        return await asyncio.to_thread(_run)

    @app.post("/api/predictor/execute")
    async def api_predictor_execute(req: PredictionExecuteRequest) -> dict[str, Any]:
        result = await asyncio.to_thread(svc.execute_prediction, req.prediction_id)
        if not result.get("ok") and "not found" in str(result.get("error", "")).lower():
            raise HTTPException(status_code=404, detail=str(result.get("error") or "Prediction not found"))
        return result

    @app.post("/api/predictor/feedback")
    async def api_predictor_feedback(req: PredictionFeedbackRequest) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            metrics = svc.action_predictor.record_feedback(req.action_key, accepted=req.accepted)
            svc._broadcast_predictions()
            win = str(svc.screen_watcher.get_status().get("active_window") or "")
            preds = svc.action_predictor.predict_next(active_window=win, limit=3)
            return {
                "ok": True,
                "metrics": metrics,
                "predictions": [p.model_dump(mode="json") for p in preds],
            }

        return await asyncio.to_thread(_run)

    @app.post("/api/control/full")
    async def api_control_full(req: FullControlRequest) -> dict[str, Any]:
        return await asyncio.to_thread(
            svc.set_full_control,
            req.enabled,
            req.auto_execute_confidence,
        )

    @app.get("/api/google/status")
    async def api_google_status() -> dict[str, Any]:
        return await asyncio.to_thread(svc.google_workspace.get_status)

    @app.post("/api/google/configure")
    async def api_google_configure(req: GoogleConfigureRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(
            svc.google_workspace.configure,
            req.gmail_address,
            req.gmail_app_password,
            req.calendar_ics_url,
            req.save_to_env,
            req.oauth_client_id,
            req.oauth_client_secret,
        )
        svc.broadcast({"type": "telemetry", "data": await asyncio.to_thread(svc.get_telemetry_payload)})
        return res

    @app.post("/api/google/oauth/start")
    async def api_google_oauth_start() -> dict[str, Any]:
        res = await asyncio.to_thread(svc.google_workspace.start_oauth_login, True)
        svc.broadcast({"type": "telemetry", "data": await asyncio.to_thread(svc.get_telemetry_payload)})
        return res

    @app.post("/api/google/oauth/disconnect")
    async def api_google_oauth_disconnect() -> dict[str, Any]:
        res = await asyncio.to_thread(svc.google_workspace.disconnect_oauth)
        svc.broadcast({"type": "telemetry", "data": await asyncio.to_thread(svc.get_telemetry_payload)})
        return res

    @app.get("/api/google/emails")
    async def api_google_emails(limit: int = 8) -> dict[str, Any]:
        count, emails, err = await asyncio.to_thread(svc.google_workspace.fetch_unread_emails, limit, True)
        if not err and count > 0:
            svc._email_read_offer_at = time.monotonic()
        return {
            "unread_count": count,
            "emails": [e.model_dump() for e in emails],
            "error": err,
        }

    @app.get("/api/google/calendar")
    async def api_google_calendar(hours_ahead: int = 24) -> dict[str, Any]:
        events, err = await asyncio.to_thread(svc.google_workspace.fetch_calendar_events, hours_ahead, True)
        return {
            "events": [e.model_dump() for e in events],
            "error": err,
        }

    @app.post("/api/google/briefing")
    async def api_google_briefing(req: BriefingRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.trigger_system_greeting, req.mode, True)

    @app.get("/api/neural/schema")
    async def api_neural_schema() -> dict[str, Any]:
        return await asyncio.to_thread(svc.get_neural_schema_payload)

    @app.post("/api/neural/pulse")
    async def api_neural_pulse(req: NeuralPulseRequest) -> dict[str, Any]:
        pulse = svc.emit_neural_pulse(
            source=req.source,
            target=req.target,
            label=req.label,
            kind=req.kind,
            intensity=req.intensity,
        )
        return {"ok": True, "pulse": pulse}

    @app.get("/api/tutor/status")
    async def api_tutor_status() -> dict[str, Any]:
        return await asyncio.to_thread(svc.tutor_engine.get_status)

    @app.post("/api/tutor/lessons")
    async def api_tutor_add_lesson(req: TutorLessonRequest) -> dict[str, Any]:
        try:
            lesson = await asyncio.to_thread(
                svc.tutor_engine.add_lesson,
                req.title,
                req.rule,
                req.category,
                req.priority,
                "shannu",
            )
            svc.emit_neural_pulse("ultron_core", "memory_graph", f"Taught: {lesson.title}", "memory", 1.1)
            return {"ok": True, "lesson": lesson.model_dump(mode="json"), "status": svc.tutor_engine.get_status()}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/tutor/lessons/{lesson_id}")
    async def api_tutor_delete_lesson(lesson_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.tutor_engine.remove_lesson, lesson_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Lesson not found")
        return {"ok": True, "status": svc.tutor_engine.get_status()}

    @app.post("/api/tutor/lessons/{lesson_id}/toggle")
    async def api_tutor_toggle_lesson(lesson_id: str) -> dict[str, Any]:
        toggled = await asyncio.to_thread(svc.tutor_engine.toggle_lesson, lesson_id)
        if toggled is None:
            raise HTTPException(status_code=404, detail="Lesson not found")
        return {"ok": True, "lesson": toggled.model_dump(mode="json"), "status": svc.tutor_engine.get_status()}

    @app.post("/api/tutor/skills")
    async def api_tutor_add_skill(req: TutorSkillRequest) -> dict[str, Any]:
        try:
            skill = await asyncio.to_thread(
                svc.tutor_engine.add_skill,
                req.name,
                req.triggers,
                req.actions,
                req.description,
                req.spoken_reply,
                "shannu",
            )
            svc.emit_neural_pulse("ultron_core", "action_agent", f"Skill added: {skill.name}", "execution", 1.1)
            return {"ok": True, "skill": skill.model_dump(mode="json"), "status": svc.tutor_engine.get_status()}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/tutor/skills/{skill_id}")
    async def api_tutor_delete_skill(skill_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.tutor_engine.remove_skill, skill_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Skill not found")
        return {"ok": True, "status": svc.tutor_engine.get_status()}

    @app.post("/api/tutor/skills/{skill_id}/run")
    async def api_tutor_run_skill(skill_id: str) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.execute_tutor_skill, skill_id)
        if not res.get("ok") and res.get("error") == "Skill not found":
            raise HTTPException(status_code=404, detail="Skill not found")
        return res

    @app.post("/api/tutor/audit")
    async def api_tutor_audit() -> dict[str, Any]:
        audit = await asyncio.to_thread(svc.tutor_engine.run_mastery_audit, svc)
        return {"ok": True, "audit": audit.model_dump(mode="json"), "status": svc.tutor_engine.get_status()}

    @app.get("/api/tutor/kb")
    async def api_tutor_kb_list(category: str | None = None, q: str = "") -> dict[str, Any]:
        entries = await asyncio.to_thread(svc.personal_kb.list_entries, category, q)
        return {"entries": entries, "summary": svc.personal_kb.get_summary()}

    @app.post("/api/tutor/kb")
    async def api_tutor_kb_add(req: TutorKbAddRequest) -> dict[str, Any]:
        try:
            entry = await asyncio.to_thread(
                svc.personal_kb.add_entry,
                req.question,
                req.answer,
                req.category,
                req.tags,
                "shannu",
            )
            svc.emit_neural_pulse("ultron_core", "memory_graph", f"Trained Q&A: {entry['question'][:40]}", "memory", 1.1)
            return {"ok": True, "entry": entry, "summary": svc.personal_kb.get_summary()}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/tutor/kb/{entry_id}")
    async def api_tutor_kb_delete(entry_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.personal_kb.delete_entry, entry_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Q&A entry not found")
        return {"ok": True, "summary": svc.personal_kb.get_summary()}

    @app.post("/api/tutor/kb/test")
    async def api_tutor_kb_test(req: TutorKbTestRequest) -> dict[str, Any]:
        matches = await asyncio.to_thread(svc.personal_kb.search, req.question, 3, req.category)
        best = matches[0] if matches else None
        return {"ok": True, "query": req.question, "best": best, "matches": matches}

    @app.get("/api/visualizer/status")
    async def api_visualizer_status() -> dict[str, Any]:
        return svc.audio_visualizer.get_status()

    @app.post("/api/visualizer/toggle")
    async def api_visualizer_toggle(req: VisualizerToggleRequest) -> dict[str, Any]:
        if req.enabled:
            res = await asyncio.to_thread(svc.audio_visualizer.start, req.source)
        else:
            res = await asyncio.to_thread(svc.audio_visualizer.stop)
        svc.broadcast({"type": "visualizer_status", "status": svc.audio_visualizer.get_status()})
        return res

    @app.get("/api/notes")
    async def api_notes_list(category: str = "all", q: str = "") -> dict[str, Any]:
        notes = await asyncio.to_thread(svc.screen_clipper.list_notes, category, q)
        return {"notes": notes, "summary": svc.screen_clipper.get_summary()}

    @app.post("/api/notes/clip-screen")
    async def api_notes_clip_screen(req: ScreenClipRequest) -> dict[str, Any]:
        win_title = req.active_window.strip()
        if not win_title:
            try:
                win_title = str(svc.controller.get_active_window_title() or "")
            except Exception:
                win_title = ""
        try:
            note = await asyncio.to_thread(
                svc.screen_clipper.capture_and_clip,
                req.mode,
                req.prompt,
                svc.brain,
                win_title,
            )
            svc.broadcast({"type": "note_clipped", "note": note})
            svc.emit_neural_pulse("vision_watcher", "memory_graph", f"Clipped: {note['title'][:36]}", "memory", 1.15)
            return {"ok": True, "note": note, "summary": svc.screen_clipper.get_summary()}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Screen clip failed: {exc}")

    @app.post("/api/notes/clip-text")
    async def api_notes_clip_text(req: TextClipRequest) -> dict[str, Any]:
        try:
            note = await asyncio.to_thread(
                svc.screen_clipper.clip_text,
                req.title,
                req.text,
                req.category,
                svc.brain,
            )
            svc.broadcast({"type": "note_clipped", "note": note})
            svc.emit_neural_pulse("ultron_core", "memory_graph", f"Text clip: {note['title'][:36]}", "memory", 1.05)
            return {"ok": True, "note": note, "summary": svc.screen_clipper.get_summary()}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/notes/{note_id}/pin")
    async def api_notes_pin(note_id: str) -> dict[str, Any]:
        note = await asyncio.to_thread(svc.screen_clipper.toggle_pin, note_id)
        if note is None:
            raise HTTPException(status_code=404, detail="Note not found")
        return {"ok": True, "note": note, "summary": svc.screen_clipper.get_summary()}

    @app.post("/api/notes/{note_id}/promote-kb")
    async def api_notes_promote_kb(note_id: str) -> dict[str, Any]:
        note = await asyncio.to_thread(svc.screen_clipper.get_note, note_id)
        if note is None:
            raise HTTPException(status_code=404, detail="Note not found")
        cards = note.get("flashcards") or []
        promoted: list[dict[str, Any]] = []
        note_cat = str(note.get("category") or "notes").lower()
        kb_cat = "tech" if note_cat in ("error", "code") else "academics" if note_cat == "lecture" else "custom"
        for card in cards:
            q = str(card.get("q") or "").strip()
            a = str(card.get("a") or "").strip()
            if not q or not a:
                continue
            try:
                entry = await asyncio.to_thread(
                    svc.personal_kb.add_entry,
                    q,
                    a,
                    kb_cat,
                    ["clipper", note_cat],
                    "screen_clipper",
                )
                promoted.append(entry)
            except Exception:
                continue
        if promoted:
            svc.emit_neural_pulse("ultron_core", "memory_graph", f"Promoted {len(promoted)} flashcards", "memory", 1.15)
        return {
            "ok": True,
            "promoted_count": len(promoted),
            "promoted": promoted,
            "kb_summary": svc.personal_kb.get_summary(),
        }

    @app.delete("/api/notes/{note_id}")
    async def api_notes_delete(note_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.screen_clipper.delete_note, note_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Note not found")
        return {"ok": True, "summary": svc.screen_clipper.get_summary()}

    # ---------------- Phase 25: Humanized Cognitive OS ----------------
    @app.get("/api/cognition/state")
    async def api_cognition_state() -> dict[str, Any]:
        return await asyncio.to_thread(svc.cognition.get_state, svc)

    @app.post("/api/cognition/mode")
    async def api_cognition_set_mode(req: OperatingModeRequest) -> dict[str, Any]:
        try:
            mode = await asyncio.to_thread(svc.cognition.set_mode, req.mode)
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "mode": mode, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/comm")
    async def api_cognition_comm(req: CommSettingsRequest) -> dict[str, Any]:
        comm = await asyncio.to_thread(
            svc.cognition.update_comm_settings,
            req.quiet_mode,
            req.speaking_speed,
            req.language,
            req.face_consent_enabled,
        )
        if req.quiet_mode:
            svc.tts.stop()
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "comm": comm, "state": state}

    @app.post("/api/cognition/quiet")
    async def api_cognition_quiet(req: ToggleRequest) -> dict[str, Any]:
        comm = await asyncio.to_thread(svc.cognition.update_comm_settings, req.enabled)
        if req.enabled:
            svc.tts.stop()
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "quiet_mode": comm["quiet_mode"], "state": state}

    @app.post("/api/cognition/memory/episodic")
    async def api_cognition_add_episodic(req: EpisodicMemoryRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(
                svc.cognition.add_episodic_memory, req.event, req.emotion, req.importance, req.tags
            )
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "item": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/memory/graph")
    async def api_cognition_add_graph(req: GraphTripleRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(
                svc.cognition.add_graph_triple, req.subject, req.relation, req.object, req.confidence, "user"
            )
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "item": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/memory/procedural")
    async def api_cognition_add_procedural(req: ProceduralSkillRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(svc.cognition.add_procedural_skill, req.name, req.trigger, req.steps)
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "item": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/cognition/memory/{memory_type}/{item_id}")
    async def api_cognition_delete_memory(memory_type: str, item_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.cognition.delete_memory_item, memory_type, item_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Memory item not found")
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "state": state}

    @app.post("/api/cognition/contacts")
    async def api_cognition_add_contact(req: ContactAddRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(
                svc.cognition.add_contact,
                req.name,
                req.relation,
                req.style,
                req.language,
                req.privacy_level,
                req.notes,
            )
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "contact": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/cognition/contacts/{contact_id}")
    async def api_cognition_delete_contact(contact_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.cognition.delete_contact, contact_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Contact not found or protected")
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "state": state}

    @app.post("/api/cognition/speaker")
    async def api_cognition_set_speaker(req: SpeakerSetRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.cognition.set_active_speaker, req.name)
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, **res, "state": state}

    @app.post("/api/cognition/draft-message")
    async def api_cognition_draft_message(req: DraftMessageRequest) -> dict[str, Any]:
        try:
            draft = await asyncio.to_thread(
                svc.cognition.draft_message, req.recipient, req.intent, req.formality, req.language, svc.brain
            )
            return {"ok": True, **draft}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/summarize-meeting")
    async def api_cognition_summarize_meeting(req: MeetingSummaryRequest) -> dict[str, Any]:
        try:
            summary = await asyncio.to_thread(svc.cognition.summarize_meeting, req.transcript, svc.brain)
            return {"ok": True, **summary}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/plan")
    async def api_cognition_plan(req: IndependentPlanRequest) -> dict[str, Any]:
        try:
            plan = await asyncio.to_thread(svc.cognition.analyze_and_plan, req.goal, req.context, svc.brain)
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "plan": plan, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/reflect")
    async def api_cognition_reflect(req: ReflectionRequest) -> dict[str, Any]:
        try:
            reflection = await asyncio.to_thread(
                svc.cognition.reflect_on_outcome, req.title, req.outcome, req.success, req.lesson
            )
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "reflection": reflection, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/habit/run")
    async def api_cognition_habit_run(req: HabitRunRequest) -> dict[str, Any]:
        habit = await asyncio.to_thread(svc.cognition.run_daily_habit, req.slot, svc)
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "habit": habit, "state": state}

    @app.post("/api/cognition/diagnostics")
    async def api_cognition_diagnostics() -> dict[str, Any]:
        diag = await asyncio.to_thread(svc.cognition.run_self_diagnostics, svc)
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "diagnostics": diag, "state": state}

    @app.post("/api/cognition/dream")
    async def api_cognition_dream() -> dict[str, Any]:
        dream = await asyncio.to_thread(svc.cognition.run_dream_mode, svc)
        state = await asyncio.to_thread(svc.cognition.get_state, svc)
        svc.broadcast({"type": "cognition_update", "state": state})
        return {"ok": True, "dream": dream, "state": state}

    @app.post("/api/cognition/curiosity")
    async def api_cognition_curiosity(req: CuriosityRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(svc.cognition.add_curiosity_topic, req.topic, req.run_now, svc.brain)
            state = await asyncio.to_thread(svc.cognition.get_state, svc)
            svc.broadcast({"type": "cognition_update", "state": state})
            return {"ok": True, "item": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cognition/senses/analyze")
    async def api_cognition_senses_analyze(req: SenseAnalyzeRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.cognition.analyze_sense, req.task, svc)
        return res

    # ---------------- Phase 26: 7-Language Polyglot Mesh ----------------
    @app.get("/api/polyglot/status")
    async def api_polyglot_status() -> dict[str, Any]:
        return await asyncio.to_thread(svc.polyglot_mesh.get_status)

    @app.post("/api/polyglot/build/{lang_id}")
    async def api_polyglot_build(lang_id: str) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.polyglot_mesh.build_service, lang_id)
        return {**res, "status": await asyncio.to_thread(svc.polyglot_mesh.get_status)}

    @app.post("/api/polyglot/rust/audit")
    async def api_polyglot_rust_audit(req: PolyglotAuditRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.polyglot_mesh.run_rust_security_audit, req.command)

    @app.post("/api/polyglot/cpp/ik")
    async def api_polyglot_cpp_ik(req: PolyglotIkRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.polyglot_mesh.run_cpp_robotics_ik, req.x, req.y, req.l1, req.l2)

    @app.post("/api/polyglot/cpp/kalman")
    async def api_polyglot_cpp_kalman(req: PolyglotKalmanRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.polyglot_mesh.run_cpp_kalman, req.readings)

    @app.post("/api/polyglot/go/probe")
    async def api_polyglot_go_probe(req: PolyglotProbeRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.polyglot_mesh.run_go_device_probe, req.targets)

    @app.post("/api/polyglot/csharp/inspect")
    async def api_polyglot_csharp_inspect(req: PolyglotWindowsInspectRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.polyglot_mesh.run_csharp_windows_inspect, req.action)

    # ---------------- Phase 27: ULTRON SHIELD ----------------
    @app.get("/api/shield/state")
    async def api_shield_state() -> dict[str, Any]:
        return await asyncio.to_thread(svc.shield.get_state, svc)

    @app.post("/api/shield/posture")
    async def api_shield_posture(req: ShieldPostureRequest) -> dict[str, Any]:
        try:
            info = await asyncio.to_thread(svc.shield.set_posture, req.posture)
            state = await asyncio.to_thread(svc.shield.get_state, svc)
            svc.broadcast({"type": "shield_update", "state": state})
            return {"ok": True, "posture": info, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/shield/permission-level")
    async def api_shield_permission_level(req: ShieldPermissionRequest) -> dict[str, Any]:
        lvl = await asyncio.to_thread(svc.shield.set_max_auto_permission_level, req.max_auto_level)
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, "max_auto_level": lvl, "state": state}

    @app.post("/api/shield/scan-ai")
    async def api_shield_scan_ai(req: ShieldAiScanRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.shield.scan_ai_input, req.text, req.source)

    @app.post("/api/shield/scan-file")
    async def api_shield_scan_file(req: ShieldFileScanRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.shield.scan_file_payload, req.filename, req.content)

    @app.post("/api/shield/ingest-event")
    async def api_shield_ingest_event(req: ShieldEventIngestRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(
            svc.shield.ingest_security_event,
            req.source,
            req.event_type,
            req.device,
            req.severity,
            req.details,
            req.indicator,
        )
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, **res, "state": state}

    @app.post("/api/shield/proposals/{proposal_id}/resolve")
    async def api_shield_resolve_proposal(proposal_id: str, req: ShieldProposalResolveRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.shield.resolve_response_proposal, proposal_id, req.approved)
        if res is None:
            raise HTTPException(status_code=404, detail="Proposal not found")
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, "proposal": res, "state": state}

    @app.post("/api/shield/integrity/scan")
    async def api_shield_integrity_scan(req: ShieldIntegrityRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.shield.scan_file_integrity, None, req.reset_baseline)
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, "fim": res, "state": state}

    @app.post("/api/shield/guardian/run")
    async def api_shield_guardian_run() -> dict[str, Any]:
        report = await asyncio.to_thread(svc.shield.run_guardian_audit, svc)
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, "guardian": report, "state": state}

    @app.post("/api/shield/self-protection")
    async def api_shield_self_protection(req: ShieldSelfProtectionRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.shield.set_self_protection, req.enabled, req.reason, svc)
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, **res, "state": state}

    @app.post("/api/shield/ioc")
    async def api_shield_add_ioc(req: ShieldIocRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(
                svc.shield.add_ioc, req.indicator, req.kind, req.severity, req.source, req.note
            )
            state = await asyncio.to_thread(svc.shield.get_state, svc)
            svc.broadcast({"type": "shield_update", "state": state})
            return {"ok": True, "ioc": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/shield/ioc/{ioc_id}")
    async def api_shield_delete_ioc(ioc_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.shield.delete_ioc, ioc_id)
        if not removed:
            raise HTTPException(status_code=404, detail="IOC not found")
        state = await asyncio.to_thread(svc.shield.get_state, svc)
        svc.broadcast({"type": "shield_update", "state": state})
        return {"ok": True, "state": state}

    # ---------------- Phase 28: ULTRON Cloud Core & Continuity ----------------
    @app.get("/api/cloud/state")
    async def api_cloud_state() -> dict[str, Any]:
        return await asyncio.to_thread(svc.cloud_bridge.get_state)

    @app.post("/api/cloud/config")
    async def api_cloud_config(req: CloudConfigRequest) -> dict[str, Any]:
        cfg = await asyncio.to_thread(
            svc.cloud_bridge.update_config,
            req.cloud_url,
            req.device_token,
            req.inference_backend,
            req.vllm_model,
        )
        state = await asyncio.to_thread(svc.cloud_bridge.get_state)
        svc.broadcast({"type": "cloud_update", "state": state})
        return {"ok": True, "config": cfg, "state": state}

    @app.post("/api/cloud/health")
    async def api_cloud_health() -> dict[str, Any]:
        health = await asyncio.to_thread(svc.cloud_bridge.probe_cloud_health)
        state = await asyncio.to_thread(svc.cloud_bridge.get_state)
        return {"ok": True, "health": health, "state": state}

    @app.post("/api/cloud/handoff")
    async def api_cloud_handoff(req: CloudHandoffRequest) -> dict[str, Any]:
        handoff = await asyncio.to_thread(
            svc.cloud_bridge.create_handoff,
            req.from_device,
            req.to_device,
            req.topic,
            req.summary,
            req.messages,
            req.artifacts,
        )
        state = await asyncio.to_thread(svc.cloud_bridge.get_state)
        svc.broadcast({"type": "cloud_update", "state": state})
        return {"ok": True, "handoff": handoff, "state": state}

    @app.post("/api/cloud/handoff/{handoff_id}/ack")
    async def api_cloud_handoff_ack(handoff_id: str) -> dict[str, Any]:
        handoff = await asyncio.to_thread(svc.cloud_bridge.ack_handoff, handoff_id)
        if handoff is None:
            raise HTTPException(status_code=404, detail="Handoff not found")
        state = await asyncio.to_thread(svc.cloud_bridge.get_state)
        svc.broadcast({"type": "cloud_update", "state": state})
        return {"ok": True, "handoff": handoff, "state": state}

    @app.post("/api/cloud/memory/sync")
    async def api_cloud_memory_sync(req: CloudMemorySyncRequest) -> dict[str, Any]:
        if not req.content.strip():
            raise HTTPException(status_code=400, detail="Content cannot be empty")
        item = await asyncio.to_thread(svc.cloud_bridge.sync_memory, req.content, req.category, req.source_device)
        state = await asyncio.to_thread(svc.cloud_bridge.get_state)
        svc.broadcast({"type": "cloud_update", "state": state})
        return {"ok": True, "item": item, "state": state}

    @app.post("/api/cloud/notify-mobile")
    async def api_cloud_notify_mobile(req: CloudNotifyMobileRequest) -> dict[str, Any]:
        note = await asyncio.to_thread(svc.cloud_bridge.send_mobile_notification, req.title, req.body, req.priority)
        state = await asyncio.to_thread(svc.cloud_bridge.get_state)
        svc.broadcast({"type": "cloud_update", "state": state})
        return {"ok": True, "notification": note, "state": state}

    @app.post("/api/cloud/route-preview")
    async def api_cloud_route_preview(req: CloudRoutePreviewRequest) -> dict[str, Any]:
        return await asyncio.to_thread(
            svc.cloud_bridge.decide_hybrid_route,
            req.internet_available,
            req.laptop_online,
            req.task_type,
        )

    # ---------------- Phase 29: Call Guardian & Cloud Receptionist ----------------
    async def _parse_twiml_fields(request: Request) -> dict[str, str]:
        from urllib.parse import parse_qs

        fields: dict[str, str] = {k: str(v) for k, v in request.query_params.items()}
        body_bytes = await request.body()
        if body_bytes:
            ctype = (request.headers.get("content-type") or "").lower()
            raw = body_bytes.decode("utf-8", errors="ignore").strip()
            if "json" in ctype or raw.startswith("{"):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        for k, v in parsed.items():
                            fields[str(k)] = str(v)
                except Exception:
                    pass
            else:
                for k, vals in parse_qs(raw).items():
                    if vals:
                        fields[str(k)] = str(vals[0])
        return fields

    @app.get("/api/call-guardian/state")
    async def api_cg_state() -> dict[str, Any]:
        return await asyncio.to_thread(svc.call_guardian.get_state)

    @app.post("/api/call-guardian/config")
    async def api_cg_config(req: CallGuardianConfigRequest) -> dict[str, Any]:
        cfg = await asyncio.to_thread(
            svc.call_guardian.update_config,
            req.enabled,
            req.owner_name,
            req.forwarding_number,
            req.voice_name,
            req.tier_greetings,
        )
        state = await asyncio.to_thread(svc.call_guardian.get_state)
        svc.broadcast({"type": "guardian_update", "state": state})
        return {"ok": True, "config": cfg, "state": state}

    @app.post("/api/call-guardian/contacts")
    async def api_cg_add_contact(req: CallGuardianContactRequest) -> dict[str, Any]:
        try:
            item = await asyncio.to_thread(
                svc.call_guardian.add_contact,
                req.name,
                req.phone,
                req.tier,
                req.custom_greeting,
                req.notes,
            )
            state = await asyncio.to_thread(svc.call_guardian.get_state)
            svc.broadcast({"type": "guardian_update", "state": state})
            return {"ok": True, "contact": item, "state": state}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.delete("/api/call-guardian/contacts/{contact_id}")
    async def api_cg_delete_contact(contact_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.call_guardian.delete_contact, contact_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Contact not found")
        state = await asyncio.to_thread(svc.call_guardian.get_state)
        svc.broadcast({"type": "guardian_update", "state": state})
        return {"ok": True, "state": state}

    @app.post("/api/call-guardian/simulate")
    async def api_cg_simulate(req: CallGuardianSimulateRequest) -> dict[str, Any]:
        session = await asyncio.to_thread(
            svc.call_guardian.handle_incoming_call,
            req.caller_name,
            req.phone,
            req.transcript,
            req.trigger,
            svc.brain,
            svc,
        )
        state = await asyncio.to_thread(svc.call_guardian.get_state)
        svc.broadcast({"type": "guardian_update", "state": state})
        return {"ok": True, "session": session, "state": state}

    @app.post("/api/call-guardian/callbacks/{session_id}/resolve")
    async def api_cg_resolve_callback(session_id: str, req: CallGuardianCallbackResolveRequest) -> dict[str, Any]:
        session = await asyncio.to_thread(svc.call_guardian.resolve_callback, session_id, req.status)
        if session is None:
            raise HTTPException(status_code=404, detail="Call session not found")
        state = await asyncio.to_thread(svc.call_guardian.get_state)
        svc.broadcast({"type": "guardian_update", "state": state})
        return {"ok": True, "session": session, "state": state}

    @app.post("/api/call-guardian/webhook/incoming")
    async def api_cg_webhook_incoming(request: Request) -> Response:
        fields = await _parse_twiml_fields(request)
        caller = fields.get("CallerName") or fields.get("From") or ""
        phone = fields.get("From") or ""
        xml = svc.call_guardian.build_twiml_incoming(
            caller_name=caller,
            phone=phone,
            gather_action_url="/api/call-guardian/webhook/gather",
        )
        return Response(content=xml, media_type="application/xml")

    @app.post("/api/call-guardian/webhook/gather")
    async def api_cg_webhook_gather(request: Request) -> Response:
        fields = await _parse_twiml_fields(request)
        caller = fields.get("CallerName") or fields.get("From") or "Unknown Caller"
        phone = fields.get("From") or ""
        speech = fields.get("SpeechResult") or fields.get("message") or ""
        session = await asyncio.to_thread(
            svc.call_guardian.handle_incoming_call,
            caller,
            phone,
            speech,
            "twilio_webhook",
            svc.brain,
            svc,
        )
        state = await asyncio.to_thread(svc.call_guardian.get_state)
        svc.broadcast({"type": "guardian_update", "state": state})
        xml = svc.call_guardian.build_twiml_confirmation(is_emergency=bool(session["is_emergency"]))
        return Response(content=xml, media_type="application/xml")

    # ---------------- Phase 30: Reflex Engine, Voice Pipeline & Self-Heal ----------------
    @app.get("/api/self-heal/status")
    async def api_self_heal_status(check_network: bool = False) -> dict[str, Any]:
        sh = await asyncio.to_thread(svc.self_heal.measure_status, svc, check_network)
        return {
            **sh,
            "reflex": svc.reflex_engine.get_metrics(),
            "voice_pipeline": await asyncio.to_thread(svc.voice_pipeline.get_state),
        }

    @app.post("/api/self-heal/recover")
    async def api_self_heal_recover() -> dict[str, Any]:
        res = await asyncio.to_thread(svc.self_heal.run_self_heal, svc, False)
        svc.broadcast({"type": "self_heal_update", "status": res["after"]})
        return {
            **res,
            "reflex": svc.reflex_engine.get_metrics(),
            "voice_pipeline": await asyncio.to_thread(svc.voice_pipeline.get_state),
        }

    @app.post("/api/reflex/test")
    async def api_reflex_test(req: ReflexTestRequest) -> dict[str, Any]:
        classification = svc.reflex_engine.classify_layer(req.text)
        preview = svc.reflex_engine.try_handle(req.text, controller=None, execute_actions=False)
        return {
            "ok": True,
            "text": req.text,
            "classification": classification,
            "preview": preview,
            "metrics": svc.reflex_engine.get_metrics(),
        }

    @app.get("/api/voice-pipeline/mics")
    async def api_voice_pipeline_mics() -> dict[str, Any]:
        return await asyncio.to_thread(svc.voice_pipeline.get_state)

    @app.post("/api/voice-pipeline/config")
    async def api_voice_pipeline_config(req: VoicePipelineConfigRequest) -> dict[str, Any]:
        cfg = await asyncio.to_thread(
            svc.voice_pipeline.update_config,
            req.mic_device_index,
            req.mic_device_name,
            req.sensitivity,
            req.frame_size,
            req.silence_timeout_ms,
            req.streaming_tts_enabled,
            req.noise_suppression,
        )
        return {"ok": True, "config": cfg, "state": await asyncio.to_thread(svc.voice_pipeline.get_state)}

    @app.post("/api/voice-pipeline/calibrate")
    async def api_voice_pipeline_calibrate() -> dict[str, Any]:
        cal = await asyncio.to_thread(svc.voice_pipeline.calibrate_noise_floor, 0.35)
        return {**cal, "state": await asyncio.to_thread(svc.voice_pipeline.get_state)}

    @app.get("/api/mobile/pairing")
    async def api_mobile_pairing_status(include_token: bool = False) -> dict[str, Any]:
        return await asyncio.to_thread(svc.get_mobile_pairing_status, include_token)

    @app.post("/api/mobile/pairing")
    async def api_mobile_pairing_configure(req: MobilePairingRequest) -> dict[str, Any]:
        return await asyncio.to_thread(
            svc.configure_mobile_pairing,
            req.lan_enabled,
            req.rotate_token,
            req.save_to_env,
        )

    @app.post("/api/voice/synthesize")
    async def api_voice_synthesize(req: VoiceSynthesizeRequest) -> Response:
        audio_bytes = await asyncio.to_thread(svc.tts.synthesize_mp3_bytes, req.text)
        if not audio_bytes:
            raise HTTPException(status_code=503, detail="Voice synthesis temporarily unavailable")
        return Response(content=audio_bytes, media_type="audio/mpeg")

    @app.post("/api/mobile/messages/ingest")
    async def api_mobile_messages_ingest(req: MobileMessageIngestRequest) -> dict[str, Any]:
        entry = await asyncio.to_thread(svc.ingest_mobile_message, req.app, req.sender, req.text)
        return {"ok": True, "message": entry}

    @app.get("/api/mobile/messages/latest")
    async def api_mobile_messages_latest(app: str | None = None, limit: int = 10) -> dict[str, Any]:
        messages = await asyncio.to_thread(svc.get_mobile_messages, app, limit)
        return {"messages": messages}

    @app.post("/api/brain/gemini")
    async def api_brain_configure_gemini(req: GeminiConfigureRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.brain.configure_gemini, req.api_key, req.model, req.verify)
        cleaned_key = (req.api_key or "").strip().strip('"').strip("'")
        if req.save_to_env and (res.get("connected") or cleaned_key == ""):
            env_path = getattr(svc, "_env_path", None) or svc.google_workspace._env_path
            await asyncio.to_thread(
                update_env_file,
                env_path,
                {
                    "GEMINI_API_KEY": cleaned_key,
                    "GEMINI_MODEL": str(res.get("model") or svc.settings.gemini_model),
                },
            )
        if res.get("connected"):
            svc.record_activity(f"Gemini API live -> {res.get('model')}", "brain")
            svc.emit_neural_pulse("ultron_core", "llm_brain", f"Shifted to {res.get('model')}", "cognition", 1.2)
        svc.broadcast({"type": "telemetry", "data": await asyncio.to_thread(svc.get_telemetry_payload)})
        return res

    @app.get("/api/devices/registry")
    async def api_devices_registry(refresh: bool = False) -> dict[str, Any]:
        win = str(svc.screen_watcher.get_status().get("active_window") or "")
        return await asyncio.to_thread(svc.device_tracker.get_registry, refresh, win)

    @app.post("/api/devices/checkin")
    async def api_devices_checkin(req: DeviceCheckinRequest, request: Request) -> dict[str, Any]:
        payload = req.model_dump()
        if not payload.get("local_ip") and request.client:
            payload["local_ip"] = request.client.host
        res = await asyncio.to_thread(svc.device_tracker.checkin_device, payload)
        proximity = await asyncio.to_thread(
            svc.continuity.evaluate_proximity,
            res.get("distance_meters"),
            req.name,
        )
        svc.emit_neural_pulse(
            "ultron_core",
            "os_control",
            f"iPhone check-in: {res['device'].get('name')}",
            "signal",
            0.9,
        )
        registry = await asyncio.to_thread(svc.device_tracker.get_registry, False)
        svc.broadcast({"type": "device_update", "registry": registry})
        return {**res, "registry": registry, "proximity": proximity}

    @app.post("/api/devices/refresh-laptop")
    async def api_devices_refresh_laptop() -> dict[str, Any]:
        win = str(svc.screen_watcher.get_status().get("active_window") or "")
        registry = await asyncio.to_thread(svc.device_tracker.get_registry, True, win)
        svc.broadcast({"type": "device_update", "registry": registry})
        svc.push_to_direct_clients({"type": "device_live_update", "registry": registry})
        return {"ok": True, "registry": registry}

    @app.get("/api/direct/info")
    async def api_direct_info() -> dict[str, Any]:
        return await asyncio.to_thread(svc.direct_beacon.get_status, len(svc._direct_clients))

    @app.post("/api/devices/ring")
    async def api_devices_ring(req: DeviceRingRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.execute_device_command, req.target_device_id, "ring", req.message)

    @app.post("/api/devices/command")
    async def api_devices_command(req: DeviceCommandRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.execute_device_command, req.target_device_id, req.action, req.message)

    @app.post("/api/devices/commands/{cmd_id}/ack")
    async def api_devices_command_ack(cmd_id: str) -> dict[str, Any]:
        acked = await asyncio.to_thread(svc.device_tracker.ack_command, cmd_id)
        if not acked:
            raise HTTPException(status_code=404, detail="Command not found")
        registry = await asyncio.to_thread(svc.device_tracker.get_registry, False)
        svc.broadcast({"type": "device_update", "registry": registry})
        return {"ok": True, "registry": registry}

    @app.get("/api/comms/activity")
    async def api_comms_activity(kind: str | None = None, limit: int = 40) -> dict[str, Any]:
        return await asyncio.to_thread(svc.comms_hub.get_activity, kind, limit)

    @app.get("/api/comms/voicemails")
    async def api_comms_voicemails(limit: int = 50) -> dict[str, Any]:
        notes = await asyncio.to_thread(svc.comms_hub.list_voicemail_notes, limit)
        return {"voicemails": notes, "summary": svc.comms_hub.get_summary()}

    @app.post("/api/comms/voicemails")
    async def api_comms_save_voicemail(req: VoicemailNoteRequest) -> dict[str, Any]:
        entry = await asyncio.to_thread(
            svc.save_voicemail_to_db,
            req.caller,
            req.phone,
            req.note,
            req.duration_seconds,
            req.source,
        )
        return {"ok": True, "entry": entry, "activity": svc.comms_hub.get_activity()}

    @app.post("/api/comms/whatsapp")
    async def api_comms_log_whatsapp(req: CommsWhatsappRequest) -> dict[str, Any]:
        entry = await asyncio.to_thread(
            svc.comms_hub.log_whatsapp,
            req.sender,
            req.text,
            req.phone,
            req.direction,
            req.source,
        )
        svc.record_activity(f"WhatsApp logged: {entry['title']}", "system")
        activity = await asyncio.to_thread(svc.comms_hub.get_activity)
        svc.broadcast({"type": "comms_update", "activity": activity})
        return {"ok": True, "entry": entry, "activity": activity}

    @app.post("/api/comms/calls")
    async def api_comms_log_call(req: CommsCallRequest) -> dict[str, Any]:
        entry = await asyncio.to_thread(
            svc.comms_hub.log_call,
            req.caller,
            req.phone,
            req.direction,
            req.status,
            req.note,
            req.duration_seconds,
            req.source,
        )
        svc.record_activity(f"Call logged ({entry['status']}): {entry['title']}", "system")
        activity = await asyncio.to_thread(svc.comms_hub.get_activity)
        svc.broadcast({"type": "comms_update", "activity": activity})
        return {"ok": True, "entry": entry, "activity": activity}

    @app.post("/api/comms/busy-callback")
    async def api_comms_busy_callback(req: CommsBusyCallbackRequest) -> dict[str, Any]:
        profile = await asyncio.to_thread(svc.memory_manager.get_profile)
        res = await asyncio.to_thread(
            svc.comms_hub.trigger_busy_callback,
            req.caller,
            req.phone,
            profile.operator_name or "Shannu",
            req.custom_message,
            req.send_twilio,
        )
        svc.record_activity(f"Busy callback prepared for {req.caller or req.phone or 'Caller'}", "system")
        svc.broadcast({"type": "comms_update", "activity": res["activity"]})
        return res

    @app.get("/api/remotedesk/status")
    async def api_remotedesk_status() -> dict[str, Any]:
        return svc.remote_desktop.get_status()

    @app.post("/api/remotedesk/session")
    async def api_remotedesk_session(req: RemoteDeskSessionRequest) -> dict[str, Any]:
        status = await asyncio.to_thread(
            svc.remote_desktop.configure_session,
            pc_stream_active=req.pc_stream_active,
            allow_pc_control=req.allow_pc_control,
            iphone_mirror_active=req.iphone_mirror_active,
            target_fps=req.target_fps,
            emergency_stop=req.emergency_stop,
        )
        svc.broadcast({"type": "remotedesk_status", "status": status})
        svc.push_to_direct_clients({"type": "remotedesk_status", "status": status})
        if req.emergency_stop:
            svc.record_activity("Remote Desktop EMERGENCY STOP activated", "security")
        return {"ok": True, "status": status}

    @app.get("/api/remotedesk/pc-frame")
    async def api_remotedesk_pc_frame(
        max_width: int = 1080,
        quality: int = 58,
        format: str = "jpeg",
    ):
        res = await asyncio.to_thread(svc.remote_desktop.capture_pc_frame, max_width, quality)
        if not res.get("ok"):
            return JSONResponse(status_code=503, content={"ok": False, "error": res.get("error", "Capture failed")})
        if (format or "").strip().lower() == "json":
            return {
                "ok": True,
                "image_b64": res["image_b64"],
                "width": res["width"],
                "height": res["height"],
                "screen_width": res["screen_width"],
                "screen_height": res["screen_height"],
                "timestamp": res["timestamp"],
                "frame_count": res["frame_count"],
            }
        return Response(
            content=res["jpeg_bytes"],
            media_type="image/jpeg",
            headers={
                "X-Screen-Width": str(res["screen_width"]),
                "X-Screen-Height": str(res["screen_height"]),
                "X-Frame-Count": str(res["frame_count"]),
                "Cache-Control": "no-store",
            },
        )

    @app.post("/api/remotedesk/pc-input")
    async def api_remotedesk_pc_input(req: RemotePcInputRequest) -> dict[str, Any]:
        payload = req.model_dump()
        res = await asyncio.to_thread(svc.remote_desktop.dispatch_pc_input, payload, svc.controller)
        if res.get("ok"):
            svc.broadcast({"type": "remotedesk_status", "status": svc.remote_desktop.get_status()})
        return res

    @app.post("/api/remotedesk/iphone-frame")
    async def api_remotedesk_upload_iphone_frame(req: IphoneFrameUploadRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(
            svc.remote_desktop.update_iphone_frame,
            image_b64=req.image_b64,
            width=req.width,
            height=req.height,
            source=req.source,
        )
        if res.get("ok"):
            svc.broadcast(
                {
                    "type": "remotedesk_iphone_frame",
                    "image_b64": req.image_b64,
                    "width": res["width"],
                    "height": res["height"],
                    "timestamp": res["timestamp"],
                    "frame_count": res["frame_count"],
                    "status": svc.remote_desktop.get_status(),
                }
            )
        return res

    @app.get("/api/remotedesk/iphone-frame")
    async def api_remotedesk_get_iphone_frame(format: str = "json"):
        res = await asyncio.to_thread(svc.remote_desktop.get_iphone_frame)
        if (format or "").strip().lower() == "jpeg":
            raw = res.get("jpeg_bytes")
            if not raw:
                return JSONResponse(status_code=404, content={"ok": False, "error": "No iPhone mirror frame yet."})
            return Response(content=raw, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
        return {
            "ok": bool(res.get("ok")),
            "has_frame": bool(res.get("has_frame")),
            "image_b64": res.get("image_b64", ""),
            "width": res.get("width", 0),
            "height": res.get("height", 0),
            "timestamp": res.get("timestamp", 0.0),
            "frame_count": res.get("frame_count", 0),
        }

    @app.post("/api/remotedesk/iphone-action")
    async def api_remotedesk_iphone_action(req: IphoneRemoteActionRequest) -> dict[str, Any]:
        action = (req.action or "").strip()
        if not action:
            return {"ok": False, "error": "Missing action."}
        payload = {
            "type": "iphone_remote_action",
            "action": action,
            "target": req.target,
            "text": req.text,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        svc.push_to_direct_clients(payload)
        svc.record_activity(f"Sent remote iPhone action: {action}", "system")
        return {
            "ok": True,
            "action": action,
            "target": req.target,
            "direct_clients": len(svc._direct_clients),
            "queued_to_direct": len(svc._direct_clients) > 0,
        }

    @app.get("/api/devstudio/state")
    async def api_devstudio_state() -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.get_state, svc.brain)

    @app.post("/api/devstudio/workspace/create")
    async def api_devstudio_workspace_create(req: DevWorkspaceCreateRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.dev_studio.create_workspace, req.name, req.template, req.custom_path)
        if res.get("ok"):
            svc.record_activity(f"Dev Studio project created: {res['workspace']}", "coding")
        return res

    @app.post("/api/devstudio/workspace/select")
    async def api_devstudio_workspace_select(req: DevWorkspaceSelectRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.select_workspace, req.path)

    @app.get("/api/devstudio/files")
    async def api_devstudio_files(workspace: str | None = None) -> dict[str, Any]:
        tree = await asyncio.to_thread(svc.dev_studio.list_tree, workspace)
        return {"ok": True, "workspace": workspace or svc.dev_studio.get_state(svc.brain)["active_workspace"], "tree": tree}

    @app.get("/api/devstudio/file")
    async def api_devstudio_read_file(path: str, workspace: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.read_workspace_file, path, workspace)

    @app.post("/api/devstudio/file")
    async def api_devstudio_write_file(req: DevFileWriteRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.write_workspace_file, req.path, req.content, req.workspace)

    @app.delete("/api/devstudio/file")
    async def api_devstudio_delete_file(path: str, workspace: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.delete_workspace_file, path, workspace)

    @app.post("/api/devstudio/terminal")
    async def api_devstudio_terminal(req: DevTerminalRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.run_workspace_command, req.command, req.workspace, req.timeout)

    @app.post("/api/devstudio/ollama/start")
    async def api_devstudio_ollama_start() -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.start_ollama_server)

    @app.post("/api/devstudio/ollama/pull")
    async def api_devstudio_ollama_pull(req: DevOllamaPullRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.pull_ollama_model, req.model)

    @app.post("/api/devstudio/ollama/launch")
    async def api_devstudio_ollama_launch(req: DevOllamaLaunchRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(
            svc.dev_studio.launch_ollama_tool,
            req.tool_id,
            req.workspace,
            req.model,
            req.config_only,
            req.auto_yes,
        )
        if res.get("ok"):
            svc.record_activity(f"Launched `{res['command']}`", "coding")
        return res

    @app.post("/api/devstudio/model")
    async def api_devstudio_select_model(req: DevModelSelectRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.select_model, req.provider, req.model_id, req.effort, svc.brain)

    @app.post("/api/devstudio/build/start")
    async def api_devstudio_build_start(req: DevBuildStartRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.dev_studio.start_build_task, req.goal, req.workspace, req.effort, svc.brain, req.max_steps)
        if res.get("ok"):
            svc.record_activity(f"Dev Studio autonomous build started: {req.goal[:48]}", "coding")
        return res

    @app.post("/api/devstudio/build/stop")
    async def api_devstudio_build_stop(task_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.stop_build_task, task_id)

    @app.post("/api/devstudio/ask")
    async def api_devstudio_ask(req: DevAskRequest) -> dict[str, Any]:
        return await asyncio.to_thread(svc.dev_studio.ask_accurate_ai, req.question, req.workspace, req.active_file, req.effort, svc.brain)

    @app.get("/api/portfolio")
    async def api_portfolio_get() -> dict[str, Any]:
        return await asyncio.to_thread(svc.portfolio.get_portfolio)

    @app.post("/api/portfolio")
    async def api_portfolio_update(req: PortfolioUpdateRequest) -> dict[str, Any]:
        patch = {k: v for k, v in req.model_dump().items() if v is not None}
        updated = await asyncio.to_thread(svc.portfolio.update_portfolio, patch)
        svc.broadcast({"type": "portfolio_update", "portfolio": updated})
        return {"ok": True, "portfolio": updated}

    @app.post("/api/portfolio/sync-github")
    async def api_portfolio_sync_github(req: PortfolioSyncRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.portfolio.sync_github, req.username)
        if res.get("ok"):
            svc.broadcast({"type": "portfolio_update", "portfolio": res["portfolio"]})
            svc.record_activity(f"Synced {res.get('synced_repos', 0)} GitHub repos into Portfolio", "system")
        return res

    @app.post("/api/portfolio/dispatch")
    async def api_portfolio_dispatch(req: PortfolioDispatchRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.portfolio.submit_dispatch, req.sender, req.contact, req.message)
        if res.get("ok"):
            svc.broadcast({"type": "portfolio_update", "portfolio": res["portfolio"]})
            svc.record_activity(f"Portfolio dispatch received from {req.sender}", "system")
        return res

    @app.post("/api/comms/read")
    async def api_comms_mark_read(req: CommsReadRequest) -> dict[str, Any]:
        activity = await asyncio.to_thread(svc.comms_hub.mark_read, req.kind)
        svc.broadcast({"type": "comms_update", "activity": activity})
        return {"ok": True, "activity": activity}

    @app.delete("/api/comms/{entry_id}")
    async def api_comms_delete(entry_id: str) -> dict[str, Any]:
        removed = await asyncio.to_thread(svc.comms_hub.delete_entry, entry_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Activity entry not found")
        activity = await asyncio.to_thread(svc.comms_hub.get_activity)
        svc.broadcast({"type": "comms_update", "activity": activity})
        return {"ok": True, "activity": activity}

    @app.get("/api/continuity/status")
    async def api_continuity_status() -> dict[str, Any]:
        return await asyncio.to_thread(svc.continuity.get_status_snapshot)

    @app.get("/api/continuity/clipboard")
    async def api_continuity_clipboard_list(limit: int = 20) -> dict[str, Any]:
        items = await asyncio.to_thread(svc.continuity.get_clipboard, limit)
        return {"items": items, "latest": items[0] if items else None}

    @app.post("/api/continuity/clipboard")
    async def api_continuity_clipboard_push(req: ClipboardPushRequest) -> dict[str, Any]:
        try:
            entry = await asyncio.to_thread(
                svc.continuity.push_clipboard,
                req.text,
                req.source,
                req.kind,
                req.title,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        items = await asyncio.to_thread(svc.continuity.get_clipboard, 20)
        svc.record_activity(f"Neural Clipboard synced from {entry['source'].upper()}", "system")
        svc.broadcast({"type": "clipboard_update", "latest": entry, "items": items})
        return {"ok": True, "entry": entry, "items": items}

    @app.post("/api/continuity/tunnel")
    async def api_continuity_tunnel(req: TunnelConfigRequest) -> dict[str, Any]:
        tunnel = await asyncio.to_thread(
            svc.continuity.configure_tunnel,
            req.remote_url,
            req.provider,
            req.enabled,
        )
        return {"ok": True, "tunnel": tunnel}

    @app.post("/api/continuity/proximity")
    async def api_continuity_proximity(req: ProximityConfigRequest) -> dict[str, Any]:
        proximity = await asyncio.to_thread(
            svc.continuity.configure_proximity,
            req.enabled,
            req.away_distance_meters,
        )
        return {"ok": True, "proximity": proximity}

    @app.get("/api/protocols")
    async def api_protocols_list() -> dict[str, Any]:
        return {
            "active": svc.continuity.get_active_protocol(),
            "protocols": svc.continuity.list_protocols(),
        }

    @app.post("/api/protocols/activate")
    async def api_protocols_activate(req: ProtocolActivateRequest) -> dict[str, Any]:
        try:
            proto = await asyncio.to_thread(svc.continuity.activate_protocol, req.protocol_id, req.source)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        svc.record_activity(f"Activated {proto['name']}", "system")
        return {"ok": True, "protocol": proto}

    @app.get("/api/missions")
    async def api_missions_list(limit: int = 20) -> dict[str, Any]:
        return {
            "active": svc.continuity.get_active_mission(),
            "missions": await asyncio.to_thread(svc.continuity.list_missions, limit),
        }

    @app.post("/api/missions/start")
    async def api_missions_start(req: MissionStartRequest) -> dict[str, Any]:
        mission = await asyncio.to_thread(
            svc.continuity.start_mission,
            req.goal,
            req.preset,
            req.steps,
            req.source,
            None,
            req.step_delay_sec,
        )
        svc.record_activity(f"Mission started: {mission['goal'][:48]}", "automation")
        return {"ok": True, "mission": mission}

    @app.post("/api/missions/{mission_id}/cancel")
    async def api_missions_cancel(mission_id: str) -> dict[str, Any]:
        ok = await asyncio.to_thread(svc.continuity.cancel_mission, mission_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Mission not found")
        return {"ok": True}

    @app.post("/api/research")
    async def api_research(req: ResearchRequest) -> dict[str, Any]:
        return await asyncio.to_thread(research_topic, req.query, req.max_results)

    @app.post("/api/rnd/calculate")
    async def api_rnd_calculate(req: RndCalcRequest) -> dict[str, Any]:
        fn = calculate_mechanics if req.domain.lower() == "mechanics" else calculate_circuit
        try:
            return fn(req.formula, req.params)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/rnd/simulate")
    async def api_rnd_simulate(req: RndSimRequest) -> dict[str, Any]:
        try:
            return run_simulation(req.kind, req.params)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/rnd/arxiv")
    async def api_rnd_arxiv(req: ResearchRequest) -> dict[str, Any]:
        return await asyncio.to_thread(search_arxiv, req.query, req.max_results)

    @app.get("/api/tasks")
    async def api_tasks_list() -> dict[str, Any]:
        return {
            "tasks": [t.model_dump(mode="json") for t in svc.autonomous_manager.list_tasks()],
            "jobs": [j.model_dump(mode="json") for j in svc.autonomous_manager.list_jobs()],
            "alerts": [a.model_dump(mode="json") for a in svc.autonomous_manager.get_alerts()],
        }

    @app.post("/api/tasks")
    async def api_tasks_create(req: TaskCreateRequest) -> dict[str, Any]:
        task = svc.autonomous_manager.add_task(
            title=req.title,
            delay_minutes=req.delay_minutes,
            command=req.command,
            kind="workflow" if req.command.strip() else "reminder",
            interval_minutes=req.interval_minutes,
        )
        return {"ok": True, "task": task.model_dump(mode="json")}

    @app.delete("/api/tasks/{task_id}")
    async def api_tasks_delete(task_id: str) -> dict[str, Any]:
        removed = svc.autonomous_manager.remove_task(task_id)
        return {"ok": removed}

    @app.get("/api/tasks/report")
    async def api_tasks_report() -> dict[str, Any]:
        profile = await asyncio.to_thread(svc.memory_manager.get_profile)
        with svc._lock:
            acts = list(svc._activities)
        report = await asyncio.to_thread(
            svc.autonomous_manager.generate_daily_report,
            profile.operator_name,
            acts,
            len(profile.facts),
        )
        return {"report": report}

    @app.get("/api/nodes")
    async def api_nodes_list() -> dict[str, Any]:
        nodes = [n.model_dump(mode="json") for n in svc.controller._node_manager.list_nodes()]
        return {"nodes": nodes}

    @app.post("/api/nodes")
    async def api_nodes_add(req: RemoteNodeRequest) -> dict[str, Any]:
        node = RemoteNode(
            name=req.name,
            host=req.host,
            port=req.port,
            protocol="ssh" if req.protocol == "ssh" else "ultron_http",
            username=req.username,
            description=req.description,
        )
        saved = svc.controller._node_manager.add_node(node)
        return {"ok": True, "node": saved.model_dump(mode="json")}

    @app.delete("/api/nodes/{name}")
    async def api_nodes_delete(name: str) -> dict[str, Any]:
        return {"ok": svc.controller._node_manager.remove_node(name)}

    @app.post("/api/nodes/{name}/ping")
    async def api_nodes_ping(name: str) -> dict[str, Any]:
        return await asyncio.to_thread(svc.controller._node_manager.ping_node, name)

    @app.post("/api/nodes/{name}/execute")
    async def api_nodes_execute(name: str, req: RemoteExecRequest) -> dict[str, Any]:
        res = await asyncio.to_thread(svc.controller.control_remote_system, name, req.command, req.action)
        return res.model_dump()

    @app.websocket("/ws")
    async def ws_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        svc._ws_clients.add(websocket)
        try:
            await websocket.send_json({"type": "telemetry", "data": await asyncio.to_thread(svc.get_telemetry_payload)})
            while True:
                msg = await websocket.receive_json()
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            pass
        finally:
            svc._ws_clients.discard(websocket)

    @app.websocket("/ws/direct")
    async def ws_direct_endpoint(websocket: WebSocket) -> None:
        client_host = websocket.client.host if websocket.client else "127.0.0.1"
        expected_token = (svc.settings.ultron_mobile_token or "").strip()
        if client_host not in {"127.0.0.1", "::1", "localhost", "testclient"} and expected_token:
            supplied = (
                websocket.headers.get("X-ULTRON-Token")
                or websocket.query_params.get("token")
                or ""
            ).strip()
            if not supplied or not hmac.compare_digest(supplied, expected_token):
                await websocket.close(code=4401)
                return

        await websocket.accept()
        svc._direct_clients.add(websocket)
        try:
            win = str(svc.screen_watcher.get_status().get("active_window") or "")
            await websocket.send_json(
                {
                    "type": "direct_hello",
                    "registry": await asyncio.to_thread(svc.device_tracker.get_registry, False, win),
                    "continuity": await asyncio.to_thread(svc.continuity.get_status_snapshot),
                    "voicemails": await asyncio.to_thread(svc.comms_hub.list_voicemail_notes, 15),
                }
            )
            while True:
                msg = await websocket.receive_json()
                if not isinstance(msg, dict):
                    continue
                mtype = str(msg.get("type") or "").strip().lower()
                if mtype == "ping":
                    await websocket.send_json({"type": "pong", "ts": msg.get("ts")})
                elif mtype == "location_push":
                    payload = {
                        "device_id": str(msg.get("device_id") or "iphone-15-shannu"),
                        "name": str(msg.get("name") or "Shannu's iPhone 15"),
                        "platform": "ios",
                        "lat": msg.get("lat"),
                        "lon": msg.get("lon"),
                        "accuracy_m": msg.get("accuracy_m"),
                        "address": str(msg.get("address") or ""),
                        "location_source": "Direct P2P GPS",
                        "battery_percent": msg.get("battery_percent"),
                        "is_charging": msg.get("is_charging"),
                        "network_name": str(msg.get("network_name") or "Direct Link"),
                        "status": "online",
                    }
                    res = await asyncio.to_thread(svc.device_tracker.checkin_device, payload)
                    prox = await asyncio.to_thread(
                        svc.continuity.evaluate_proximity,
                        res.get("distance_meters"),
                        payload["name"],
                    )
                    reg = await asyncio.to_thread(svc.device_tracker.get_registry, False)
                    svc.broadcast({"type": "device_update", "registry": reg})
                    await websocket.send_json({"type": "device_live_update", "registry": reg, "proximity": prox})
                elif mtype == "voicemail_note":
                    entry = await asyncio.to_thread(
                        svc.save_voicemail_to_db,
                        str(msg.get("caller") or "Caller"),
                        str(msg.get("phone") or ""),
                        str(msg.get("note") or ""),
                        int(msg.get("duration_seconds") or 0),
                        str(msg.get("source") or "iphone_voicemail"),
                    )
                    await websocket.send_json({"type": "voicemail_saved", "entry": entry})
                elif mtype == "clipboard_push":
                    text_val = str(msg.get("text") or "").strip()
                    if text_val:
                        clip_entry = await asyncio.to_thread(svc.continuity.push_clipboard, text_val, "iphone")
                        items = await asyncio.to_thread(svc.continuity.get_clipboard, 20)
                        svc.broadcast({"type": "clipboard_update", "latest": clip_entry, "items": items})
                        await websocket.send_json({"type": "clipboard_ack", "entry": clip_entry})
                elif mtype == "chat":
                    text_val = str(msg.get("text") or "").strip()
                    if text_val:
                        chat_res = await asyncio.to_thread(svc.process_command, text_val, None, None, None, "iphone")
                        await websocket.send_json({"type": "chat_reply", "assistant": chat_res.get("assistant")})
                elif mtype == "pc_frame_request":
                    max_w = int(msg.get("max_width") or 960)
                    qual = int(msg.get("quality") or 55)
                    frame_res = await asyncio.to_thread(svc.remote_desktop.capture_pc_frame, max_w, qual)
                    if frame_res.get("ok"):
                        await websocket.send_json(
                            {
                                "type": "pc_frame",
                                "ok": True,
                                "image_b64": frame_res["image_b64"],
                                "width": frame_res["width"],
                                "height": frame_res["height"],
                                "screen_width": frame_res["screen_width"],
                                "screen_height": frame_res["screen_height"],
                                "timestamp": frame_res["timestamp"],
                                "frame_count": frame_res["frame_count"],
                            }
                        )
                    else:
                        await websocket.send_json({"type": "pc_frame", "ok": False, "error": frame_res.get("error", "")})
                elif mtype == "pc_input":
                    input_res = await asyncio.to_thread(svc.remote_desktop.dispatch_pc_input, msg, svc.controller)
                    await websocket.send_json({"type": "pc_input_ack", **input_res})
                elif mtype == "iphone_frame":
                    up_res = await asyncio.to_thread(
                        svc.remote_desktop.update_iphone_frame,
                        image_b64=str(msg.get("image_b64") or ""),
                        width=int(msg.get("width") or 0),
                        height=int(msg.get("height") or 0),
                        source=str(msg.get("source") or "iphone_15"),
                    )
                    if up_res.get("ok"):
                        svc.broadcast(
                            {
                                "type": "remotedesk_iphone_frame",
                                "image_b64": str(msg.get("image_b64") or ""),
                                "width": up_res["width"],
                                "height": up_res["height"],
                                "timestamp": up_res["timestamp"],
                                "frame_count": up_res["frame_count"],
                                "status": svc.remote_desktop.get_status(),
                            }
                        )
                    await websocket.send_json({"type": "iphone_frame_ack", **up_res})
        except WebSocketDisconnect:
            pass
        finally:
            svc._direct_clients.discard(websocket)

    assets_dir = ui_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        index_file = ui_dist / "index.html"
        if index_file.exists():
            candidate = (ui_dist / full_path).resolve()
            if full_path and candidate.is_file() and ui_dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(index_file)
        return JSONResponse({"name": "ULTRON OS API", "version": "7.0", "ui_built": False})

    return app
