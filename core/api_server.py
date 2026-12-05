"""FastAPI + WebSocket backend connecting the ULTRON React UI to live Python subsystems."""

from __future__ import annotations

import asyncio
import base64
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from pathlib import Path
import threading
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from automation.command_router import CommandRouter
from automation.windows_control import WindowsController
from config.persona import build_greeting, list_personalities, match_personality_switch_command
from config.settings import UltronSettings, get_settings
from core.action_agent import ActionAgent
from core.autonomous_tasks import AutonomousManager
from core.brain import ProviderPreference, UltronBrain
from core.events import Event, EventBus, EventType
from core.instant_dataset import InstantDatasetEngine
from core.logger import get_audit_logger, setup_logging
from core.network_nodes import RemoteNode
from core.rnd_engine import calculate_circuit, calculate_mechanics, run_simulation, search_arxiv
from core.security import ActionRequest, SecurityGate
from core.system_intel import get_system_snapshot
from core.web_research import research_topic
from memory.manager import MemoryManager
from memory.mongo_store import MongoMemoryStore
from voice.listener import WakeWordListener
from voice.stt import SpeechRecognizer
from voice.tts import VoiceSynthesizer

_log = logging.getLogger("ultron.api")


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


class SecurityDecisionRequest(BaseModel):
    approved: bool


class PersonalityRequest(BaseModel):
    personality_id: str


class VisionAnalyzeRequest(BaseModel):
    prompt: str = "Describe what is currently displayed on Shannu's screen."
    image_base64: str | None = None
    mime_type: str = "image/png"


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
        self.router = CommandRouter(controller=self.controller, memory_manager=self.memory_manager)
        self.instant_dataset = instant_dataset or InstantDatasetEngine(
            cache_path=self.settings.data_dir / "learned_dataset_cache.json"
        )
        self.autonomous_manager = AutonomousManager(
            store_path=self.settings.data_dir / "scheduled_tasks.json",
            on_notify=self._handle_autonomous_notification,
            on_execute_command=lambda cmd: self.process_command(cmd, source="autonomous"),
            start_monitor=start_warmup,
        )
        self.action_agent = ActionAgent(
            controller=self.controller,
            brain=self.brain,
            autonomous_manager=self.autonomous_manager,
            on_holo_control=lambda cmd: self.broadcast({"type": "holo_control", "data": cmd}),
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
        self._lock = threading.RLock()
        self._agents = _default_agents()
        self._activities: deque[dict[str, Any]] = deque(maxlen=40)
        self._pending_approvals: dict[str, dict[str, Any]] = {}
        self._ws_clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

        self._on_summon: Callable[[], None] | None = None
        self._on_window_action: Callable[[str], Any] | None = None

        self.wake_listener = WakeWordListener(
            recognizer=self.stt,
            wake_word=self.settings.ultron_wake_word,
            on_wake=self._handle_wake_triggered,
            on_command=self._handle_wake_command,
            on_level=lambda lvl: self.broadcast({"type": "voice_level", "level": lvl}),
            is_paused=lambda: self._is_listening or self.tts.is_speaking,
        )

        self._subscribe_events()
        self.record_activity("ULTRON OS command core initialized", "system")

        if start_wake_listener and self.settings.ultron_wake_enabled:
            self.wake_listener.start()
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

    def attach_shell_callbacks(
        self,
        on_summon: Callable[[], None] | None = None,
        on_window_action: Callable[[str], Any] | None = None,
    ) -> None:
        self._on_summon = on_summon
        self._on_window_action = on_window_action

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
        if self._on_summon is not None:
            self._on_summon()
        self.broadcast({"type": "summon", "reason": "wake_word"})
        self.record_activity("Wake word detected ('Hey Ultron')", "voice")
        if self.tts.enabled:
            mp3_path, spoken = self.tts.prepare_audio("Yes?")
            self.tts.speak_prepared_async(mp3_path, spoken)

    def _handle_wake_command(self, command_text: str) -> None:
        if self._on_summon is not None:
            self._on_summon()
        self.broadcast({"type": "summon", "reason": "wake_command"})
        self.broadcast({"type": "transcript", "text": command_text})
        self.process_command(command_text, source="voice")

    def trigger_listen_once(self) -> None:
        if self._is_listening:
            return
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
                if result.text:
                    self.broadcast({"type": "transcript", "text": result.text})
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

        lower_clean = cleaned.lower().rstrip(".!?")
        if lower_clean in {"stop talking", "be quiet", "silence", "pause speaking", "wait a second"}:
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
            if self.tts.enabled:
                mp3_path, spoken = self.tts.prepare_audio(resumed)
                self.tts.speak_prepared_async(
                    mp3_path,
                    spoken,
                    on_playback_start=lambda: self.broadcast({"type": "assistant_message", "message": assistant_msg}),
                )
            else:
                self.broadcast({"type": "assistant_message", "message": assistant_msg})
            return {"ok": True, "user": user_msg, "assistant": assistant_msg}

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

        action_result = None if attachment_text else self.router.try_execute(cleaned)
        switched_personality_id = None if (attachment_text or action_result is not None) else match_personality_switch_command(cleaned)
        dataset_match = None
        if switched_personality_id is None and action_result is None and not attachment_text and not agent_id:
            profile = self.memory_manager.get_profile()
            snap = get_system_snapshot()
            ds_ctx = {
                "admin_name": profile.operator_name or "Shannu",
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
            fast_tts_cache_only = self.brain.warmup_state in {"warming", "dataset_only"}
        else:
            response = self.brain.think(prompt, include_telemetry=True, include_tools=True)
            reply_text = response.text
            badge = f"{response.provider.upper()} · {response.model} · {response.latency_ms}ms"
            if response.fallback_used:
                badge += " · FALLBACK"
            provider = response.provider
            model = response.model
            latency_ms = response.latency_ms

            summary_has_actions = False
            if response.provider != "offline":
                current_reply = response.text
                for step_idx in range(3):
                    summary = self.action_agent.run_response_actions(current_reply)
                    if not summary.results:
                        reply_text = summary.clean_text or current_reply
                        break
                    summary_has_actions = True
                    if "OS ACTION" not in badge:
                        badge += " · OS ACTION"
                    if summary.needs_followup and step_idx < 2:
                        tool_report = ActionAgent.format_results_for_brain(summary.results)
                        followup_prompt = (
                            f"Shannu asked: {cleaned}\n\n"
                            f"Live Windows execution results (step {step_idx + 1}):\n{tool_report}\n\n"
                            "If more actions are needed to finish Shannu's goal, emit the next [ULTRON_ACTION] tag(s). "
                            "Otherwise respond directly to Shannu in your crisp JARVIS-buddy tone using only these real observed outputs."
                        )
                        followup = self.brain.think(followup_prompt, include_telemetry=False, include_tools=(step_idx == 0))
                        if followup.provider == "offline":
                            reply_text = summary.clean_text or ActionAgent.format_results_for_user(summary.results)
                            break
                        latency_ms += followup.latency_ms
                        current_reply = followup.text
                        reply_text = followup.text
                    else:
                        if summary.needs_followup and step_idx == 2:
                            tool_report = ActionAgent.format_results_for_brain(summary.results)
                            final_followup = self.brain.think(
                                f"Shannu asked: {cleaned}\n\nLive Windows execution results:\n{tool_report}\n\nRespond cleanly using only these outputs.",
                                include_telemetry=False,
                                include_tools=False,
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

        if self.tts.enabled:
            mp3_path, spoken = self.tts.prepare_audio(reply_text, cache_only=fast_tts_cache_only)
            self.tts.speak_prepared_async(
                mp3_path,
                spoken,
                on_playback_start=_emit_synced_reply,
            )
        else:
            self.broadcast({"type": "voice_state", "state": "idle"})
            _emit_synced_reply()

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
            },
            "active_agents": active_agents,
            "activities": activities,
            "personality": self.brain.active_personality,
            "security": self.security_gate.get_policy(),
            "warmup_state": self.brain.warmup_state,
            "dataset": {
                "intents": self.instant_dataset.intent_count,
                "learned": self.instant_dataset.learned_count,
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

    def shutdown(self) -> None:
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
            while not stop_bg.is_set():
                if svc._ws_clients:
                    payload = await asyncio.to_thread(svc.get_telemetry_payload)
                    svc.broadcast({"type": "telemetry", "data": payload})
                try:
                    await asyncio.wait_for(stop_bg.wait(), timeout=2.5)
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
        return await asyncio.to_thread(svc.get_status_payload)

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
