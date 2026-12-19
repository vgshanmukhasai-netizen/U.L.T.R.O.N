"""Desktop Cloud Core Sync, Option C Hybrid Intelligence Router & ULTRON Continuity Bridge."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import threading
from typing import Any
import uuid

import httpx

from cloud_core.server import TEN_PHASE_ROADMAP

logger = logging.getLogger(__name__)

DEVICE_SPECIALIZATIONS: list[dict[str, Any]] = [
    {
        "id": "cloud",
        "name": "ULTRON CLOUD",
        "role": "The Shared Brain",
        "stack": "FastAPI · vLLM (Qwen/Llama) · LangGraph · PostgreSQL · Qdrant · WebSockets",
        "abilities": [
            "Central intelligence (no PC dependency)",
            "Long-term shared memory & preferences",
            "Heavy multi-agent research",
            "OAuth/token auth & APNs push notifications",
            "Cross-device Continuity handoffs",
        ],
    },
    {
        "id": "mobile",
        "name": "ULTRON MOBILE (iPhone 15)",
        "role": "Your Personal Companion",
        "stack": "Swift · SwiftUI · Core ML · AVFoundation · App Intents · ActivityKit · Face ID",
        "abilities": [
            "Natural voice & Dynamic Island Live Activities",
            "Face ID authentication & mobile security",
            "Camera vision & document intelligence",
            "Offline on-device Core ML fallback",
            "Reminders, location context & smart room control",
        ],
    },
    {
        "id": "desktop",
        "name": "ULTRON DESKTOP (Windows 11)",
        "role": "Your Technical Assistant",
        "stack": "Python · Rust · C++ · TypeScript · Go · C#",
        "abilities": [
            "Programming & Dev Studio orchestration",
            "ULTRON SHIELD cybersecurity defence",
            "Terminal operations & file automation",
            "System telemetry & local screen vision",
            "Heavy local builds & hardware control",
        ],
    },
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


class CloudCoreBridge:
    """Thread-safe desktop bridge connecting Windows ULTRON to ULTRON Cloud Core."""

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = Path(storage_path)
        self._lock = threading.RLock()
        self._state: dict[str, Any] = {
            "cloud_url": "",
            "device_token": "",
            "hybrid_mode": "option_c",
            "inference_backend": "vllm",
            "vllm_model": "Qwen/Qwen2.5-14B-Instruct",
            "last_health": None,
            "handoffs": [],
            "shared_memory": [],
            "mobile_notifications": [],
        }
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                return
            try:
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k in self._state:
                        if k in raw:
                            self._state[k] = raw[k]
            except Exception as exc:
                logger.warning("Failed to load cloud core bridge state: %s", exc)

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(
                json.dumps(self._state, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def update_config(
        self,
        cloud_url: str | None = None,
        device_token: str | None = None,
        inference_backend: str | None = None,
        vllm_model: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if cloud_url is not None:
                self._state["cloud_url"] = cloud_url.strip().rstrip("/")
            if device_token is not None:
                self._state["device_token"] = device_token.strip()
            if inference_backend is not None:
                self._state["inference_backend"] = inference_backend.strip().lower()
            if vllm_model is not None:
                self._state["vllm_model"] = vllm_model.strip()
            self._save()
            return self._safe_config_locked()

    def _safe_config_locked(self) -> dict[str, Any]:
        return {
            "cloud_url": self._state["cloud_url"],
            "token_configured": bool(self._state["device_token"]),
            "hybrid_mode": self._state["hybrid_mode"],
            "inference_backend": self._state["inference_backend"],
            "vllm_model": self._state["vllm_model"],
        }

    def decide_hybrid_route(
        self,
        internet_available: bool = True,
        laptop_online: bool = True,
        task_type: str = "general",
    ) -> dict[str, Any]:
        """Implement Option C Hybrid Intelligence routing across iPhone, Cloud Core, and Windows PC."""
        task = (task_type or "general").strip().lower()
        if not internet_available:
            return {
                "target": "local_coreml",
                "label": "On-Device Core ML / Instant Dataset",
                "reason": "Internet unavailable — running offline mobile intelligence locally with zero cloud calls.",
                "pc_required": False,
            }
        if task in {"terminal", "coding", "desktop_automation"} and laptop_online:
            return {
                "target": "desktop_local",
                "label": "Windows PC Desktop Intelligence",
                "reason": "Desktop engineering task and laptop is online — executing locally on Windows 11.",
                "pc_required": True,
            }
        if task in {"heavy_research", "multi_agent"}:
            return {
                "target": "cloud_agents",
                "label": "ULTRON Cloud Core Agents (vLLM)",
                "reason": "Heavy multi-agent research runs on independent Cloud Core compute.",
                "pc_required": False,
            }
        if task == "camera_vision":
            return {
                "target": "hybrid_vision",
                "label": "Local Core ML or Cloud Vision",
                "reason": "Camera frame analyzed on-device when lightweight or escalated to Cloud Core vision.",
                "pc_required": False,
            }
        if not laptop_online:
            return {
                "target": "cloud_mobile",
                "label": "Independent Mobile + Cloud AI",
                "reason": "Laptop is switched off — iPhone communicates directly with ULTRON Cloud Core.",
                "pc_required": False,
            }
        return {
            "target": "cloud_core",
            "label": "ULTRON Cloud AI (Synced with PC)",
            "reason": "Internet and laptop online — Cloud Core handles reasoning with instant Continuity sync.",
            "pc_required": False,
        }

    def create_handoff(
        self,
        from_device: str,
        to_device: str,
        topic: str,
        summary: str,
        messages: list[dict[str, Any]] | None = None,
        artifacts: list[str] | None = None,
    ) -> dict[str, Any]:
        handoff = {
            "id": _new_id("hof"),
            "from_device": from_device or "windows-pc",
            "to_device": to_device or "iphone-15",
            "topic": (topic or "Active conversation").strip(),
            "summary": (summary or "").strip(),
            "messages": list(messages or [])[-10:],
            "artifacts": list(artifacts or [])[:10],
            "status": "pending",
            "forwarded_to_cloud": False,
            "created_at": _utc_now_iso(),
        }
        cloud_url = ""
        with self._lock:
            cloud_url = self._state["cloud_url"]
        if cloud_url:
            try:
                with httpx.Client(timeout=3.0) as client:
                    resp = client.post(f"{cloud_url}/cloud/continuity/handoff", json=handoff)
                    if resp.status_code == 200:
                        handoff["forwarded_to_cloud"] = True
            except Exception:
                pass
        with self._lock:
            self._state["handoffs"].insert(0, handoff)
            self._state["handoffs"] = self._state["handoffs"][:40]
            self._save()
        return dict(handoff)

    def get_pending_handoffs(self, device_id: str = "windows-pc") -> dict[str, Any]:
        with self._lock:
            pending = [
                dict(h)
                for h in self._state["handoffs"]
                if h.get("status") == "pending" and h.get("to_device") in {device_id, "all"}
            ]
        banner = ""
        if pending:
            latest = pending[0]
            banner = (
                f"Welcome back, Shannu. We were discussing {latest['topic']}. "
                "I've synchronized the conversation."
            )
        return {"pending": pending, "welcome_banner": banner}

    def ack_handoff(self, handoff_id: str) -> dict[str, Any] | None:
        with self._lock:
            for h in self._state["handoffs"]:
                if h.get("id") == handoff_id:
                    h["status"] = "acknowledged"
                    h["acknowledged_at"] = _utc_now_iso()
                    self._save()
                    return dict(h)
        return None

    def sync_memory(self, content: str, category: str = "personal", source_device: str = "windows-pc") -> dict[str, Any]:
        item = {
            "id": _new_id("sm"),
            "content": content.strip(),
            "category": (category or "personal").strip().lower(),
            "source_device": source_device,
            "synced_to_cloud": False,
            "created_at": _utc_now_iso(),
        }
        cloud_url = ""
        with self._lock:
            cloud_url = self._state["cloud_url"]
        if cloud_url:
            try:
                with httpx.Client(timeout=3.0) as client:
                    resp = client.post(
                        f"{cloud_url}/cloud/memory",
                        json={"content": item["content"], "category": item["category"], "source_device": source_device},
                    )
                    if resp.status_code == 200:
                        item["synced_to_cloud"] = True
            except Exception:
                pass
        with self._lock:
            self._state["shared_memory"].insert(0, item)
            self._state["shared_memory"] = self._state["shared_memory"][:100]
            self._save()
        return dict(item)

    def send_mobile_notification(self, title: str, body: str, priority: str = "normal") -> dict[str, Any]:
        note = {
            "id": _new_id("mob"),
            "device_id": "iphone-15",
            "title": title.strip(),
            "body": body.strip(),
            "priority": priority,
            "forwarded_to_cloud": False,
            "created_at": _utc_now_iso(),
        }
        cloud_url = ""
        with self._lock:
            cloud_url = self._state["cloud_url"]
        if cloud_url:
            try:
                with httpx.Client(timeout=3.0) as client:
                    resp = client.post(
                        f"{cloud_url}/cloud/notifications/send",
                        json={"device_id": "iphone-15", "title": note["title"], "body": note["body"], "priority": priority},
                    )
                    if resp.status_code == 200:
                        note["forwarded_to_cloud"] = True
            except Exception:
                pass
        with self._lock:
            self._state["mobile_notifications"].insert(0, note)
            self._state["mobile_notifications"] = self._state["mobile_notifications"][:40]
            self._save()
        return dict(note)

    def probe_cloud_health(self) -> dict[str, Any]:
        with self._lock:
            url = self._state["cloud_url"]
        if not url:
            result = {
                "reachable": False,
                "status": "not_configured",
                "detail": "Set your VPS / Cloud GPU URL to link ULTRON Cloud Core.",
                "checked_at": _utc_now_iso(),
            }
        else:
            try:
                with httpx.Client(timeout=3.0) as client:
                    resp = client.get(f"{url}/cloud/health")
                    if resp.status_code == 200:
                        result = {
                            "reachable": True,
                            "status": "online",
                            "data": resp.json(),
                            "checked_at": _utc_now_iso(),
                        }
                    else:
                        result = {
                            "reachable": False,
                            "status": f"http_{resp.status_code}",
                            "detail": f"Cloud Core returned HTTP {resp.status_code}.",
                            "checked_at": _utc_now_iso(),
                        }
            except Exception as exc:
                result = {
                    "reachable": False,
                    "status": "unreachable",
                    "detail": str(exc),
                    "checked_at": _utc_now_iso(),
                }
        with self._lock:
            self._state["last_health"] = result
            self._save()
        return dict(result)

    def get_state(self) -> dict[str, Any]:
        pending_pc = self.get_pending_handoffs("windows-pc")
        with self._lock:
            return {
                "config": self._safe_config_locked(),
                "last_health": self._state["last_health"],
                "specializations": DEVICE_SPECIALIZATIONS,
                "roadmap": TEN_PHASE_ROADMAP,
                "handoffs": list(self._state["handoffs"][:25]),
                "pending_pc_handoffs": pending_pc["pending"],
                "welcome_banner": pending_pc["welcome_banner"],
                "shared_memory": list(self._state["shared_memory"][:40]),
                "mobile_notifications": list(self._state["mobile_notifications"][:20]),
            }
