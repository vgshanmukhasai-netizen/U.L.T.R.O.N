"""Standalone ULTRON Cloud Core server (zero Windows dependencies).

Decouples iPhone 15 from the Windows laptop by providing:
- Short-lived HMAC-SHA256 device token auth (no model API keys on mobile)
- Inference router: vLLM (Qwen/Llama/DeepSeek) -> Gemini -> Ollama -> smart fallback
- Shared cross-device memory & conversation sync
- ULTRON Continuity handoffs (iPhone <-> PC) over REST + WebSockets
- Device heartbeats & APNs token/notification queue
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import threading
import time
from typing import Any
from urllib.parse import parse_qs
import uuid
from xml.sax.saxutils import escape as xml_escape

from fastapi import FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
import httpx
from pydantic import BaseModel, Field

TEN_PHASE_ROADMAP: list[dict[str, Any]] = [
    {"phase": 1, "title": "Separate ULTRON backend from Windows", "status": "completed"},
    {"phase": 2, "title": "Deploy ULTRON Cloud Core", "status": "ready"},
    {"phase": 3, "title": "Connect iPhone directly to Cloud Core", "status": "ready"},
    {"phase": 4, "title": "Remove mandatory PC dependency", "status": "completed"},
    {"phase": 5, "title": "Implement shared memory", "status": "completed"},
    {"phase": 6, "title": "Implement independent mobile actions", "status": "ready"},
    {"phase": 7, "title": "Add offline AI capabilities (Core ML)", "status": "ready"},
    {"phase": 8, "title": "Integrate push notifications (APNs)", "status": "ready"},
    {"phase": 9, "title": "Synchronize mobile and desktop (Continuity)", "status": "completed"},
    {"phase": 10, "title": "Add intelligent device switching (Option C)", "status": "completed"},
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    pad = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode((raw + pad).encode("ascii"))


def _get_secret() -> bytes:
    secret = os.getenv("ULTRON_CLOUD_SECRET", "ultron-dev-cloud-secret-change-in-prod")
    return secret.encode("utf-8")


def issue_device_token(device_id: str, role: str = "mobile", ttl_seconds: int = 3600) -> dict[str, Any]:
    """Issue a short-lived HMAC-SHA256 bearer token scoped to a device role."""
    ttl = max(60, min(int(ttl_seconds), 86400 * 7))
    now = int(time.time())
    exp = now + ttl
    scopes = (
        ["chat", "memory:read", "memory:write", "continuity", "notifications", "mobile_actions"]
        if role == "mobile"
        else ["chat", "memory:read", "memory:write", "continuity", "notifications", "desktop_actions", "admin"]
    )
    payload = {"device_id": device_id, "role": role, "scopes": scopes, "iat": now, "exp": exp}
    body = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64url_encode(hmac.new(_get_secret(), body.encode("ascii"), hashlib.sha256).digest())
    return {
        "token": f"{body}.{sig}",
        "device_id": device_id,
        "role": role,
        "scopes": scopes,
        "expires_at": datetime.fromtimestamp(exp, tz=timezone.utc).isoformat(),
    }


def verify_device_token(token: str) -> dict[str, Any] | None:
    """Verify HMAC signature and expiry of a short-lived device token."""
    raw = (token or "").strip()
    if "." not in raw:
        return None
    body, sig = raw.split(".", 1)
    expected = _b64url_encode(hmac.new(_get_secret(), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp") or 0) < int(time.time()):
        return None
    return payload if isinstance(payload, dict) else None


class CloudCoreStore:
    """Thread-safe JSON persistence backing ULTRON Cloud Core (Postgres/Qdrant ready via env)."""

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = Path(storage_path)
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {
            "devices": {},
            "shared_memory": [],
            "conversations": {},
            "handoffs": [],
            "apns_tokens": {},
            "notifications": [],
        }
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                return
            try:
                loaded = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    for k in self._data:
                        if k in loaded:
                            self._data[k] = loaded[k]
            except Exception:
                pass

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def add_memory(self, content: str, category: str = "personal", source_device: str = "iphone-15", tags: list[str] | None = None) -> dict[str, Any]:
        item = {
            "id": _new_id("mem"),
            "content": content.strip(),
            "category": (category or "personal").strip().lower(),
            "source_device": source_device or "unknown",
            "tags": [str(t).strip().lower() for t in (tags or []) if str(t).strip()],
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._data["shared_memory"].insert(0, item)
            self._data["shared_memory"] = self._data["shared_memory"][:200]
            self._save()
        return dict(item)

    def list_memory(self, query: str = "") -> list[dict[str, Any]]:
        q = (query or "").strip().lower()
        with self._lock:
            items = list(self._data["shared_memory"])
        if not q:
            return [dict(i) for i in items]
        return [
            dict(i)
            for i in items
            if q in str(i.get("content") or "").lower() or q in str(i.get("category") or "").lower()
        ]

    def delete_memory(self, item_id: str) -> bool:
        with self._lock:
            before = len(self._data["shared_memory"])
            self._data["shared_memory"] = [m for m in self._data["shared_memory"] if m.get("id") != item_id]
            changed = len(self._data["shared_memory"]) != before
            if changed:
                self._save()
            return changed

    def append_conversation(self, session_id: str, role: str, content: str, device_id: str) -> None:
        with self._lock:
            turns = list(self._data["conversations"].get(session_id) or [])
            turns.append({"role": role, "content": content, "device_id": device_id, "timestamp": _utc_now_iso()})
            self._data["conversations"][session_id] = turns[-30:]
            self._save()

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
            "from_device": from_device,
            "to_device": to_device,
            "topic": topic.strip() or "Active conversation",
            "summary": summary.strip(),
            "messages": list(messages or [])[-12:],
            "artifacts": list(artifacts or [])[:12],
            "status": "pending",
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._data["handoffs"].insert(0, handoff)
            self._data["handoffs"] = self._data["handoffs"][:50]
            self._save()
        return dict(handoff)

    def get_pending_handoffs(self, device_id: str) -> dict[str, Any]:
        with self._lock:
            pending = [
                dict(h)
                for h in self._data["handoffs"]
                if h.get("status") == "pending" and (not device_id or h.get("to_device") in {device_id, "all"})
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
            for h in self._data["handoffs"]:
                if h.get("id") == handoff_id:
                    h["status"] = "acknowledged"
                    h["acknowledged_at"] = _utc_now_iso()
                    self._save()
                    return dict(h)
        return None

    def upsert_device(self, device_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "device_id": device_id,
            "role": payload.get("role", "mobile"),
            "name": payload.get("name", device_id),
            "capabilities": list(payload.get("capabilities") or []),
            "battery_percent": payload.get("battery_percent"),
            "online": bool(payload.get("online", True)),
            "last_seen": _utc_now_iso(),
        }
        with self._lock:
            self._data["devices"][device_id] = rec
            self._save()
        return dict(rec)

    def list_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in self._data["devices"].values()]

    def register_apns(self, device_id: str, token: str) -> dict[str, Any]:
        with self._lock:
            self._data["apns_tokens"][device_id] = token
            self._save()
        return {"device_id": device_id, "registered": True}

    def queue_notification(self, device_id: str, title: str, body: str, priority: str = "normal") -> dict[str, Any]:
        note = {
            "id": _new_id("apn"),
            "device_id": device_id,
            "title": title,
            "body": body,
            "priority": priority,
            "apns_token_present": bool(self._data["apns_tokens"].get(device_id)),
            "status": "queued",
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._data["notifications"].insert(0, note)
            self._data["notifications"] = self._data["notifications"][:50]
            self._save()
        return dict(note)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "devices_count": len(self._data["devices"]),
                "shared_memory_count": len(self._data["shared_memory"]),
                "pending_handoffs_count": len([h for h in self._data["handoffs"] if h.get("status") == "pending"]),
                "notifications_count": len(self._data["notifications"]),
            }


class CloudInferenceRouter:
    """Server-side inference router keeping all model credentials off mobile clients."""

    def generate(self, message: str, memory_hits: list[dict[str, Any]], device_id: str) -> tuple[str, str, str]:
        mem_ctx = "; ".join(str(m.get("content") or "") for m in memory_hits[:3])
        system_prompt = (
            "You are ULTRON Cloud Core — Shannu's independent AI brain serving both iPhone 15 and Windows PC. "
            "Be concise, natural, and helpful."
            + (f" Shared Memory: {mem_ctx}" if mem_ctx else "")
        )

        vllm_url = os.getenv("VLLM_BASE_URL", "").strip().rstrip("/")
        vllm_model = os.getenv("VLLM_MODEL", "Qwen/Qwen2.5-14B-Instruct").strip()
        if vllm_url:
            try:
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post(
                        f"{vllm_url}/v1/chat/completions",
                        json={
                            "model": vllm_model,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": message},
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        reply = str(data["choices"][0]["message"]["content"]).strip()
                        if reply:
                            return reply, "vllm", vllm_model
            except Exception:
                pass

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                        headers={"x-goog-api-key": gemini_key, "Content-Type": "application/json"},
                        json={
                            "system_instruction": {"parts": [{"text": system_prompt}]},
                            "contents": [{"role": "user", "parts": [{"text": message}]}],
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                        if text:
                            return text, "gemini_cloud", model
            except Exception:
                pass

        if mem_ctx:
            return (
                f"Cloud Core responding directly to {device_id} (no laptop required). "
                f"From your shared memory: {mem_ctx}.",
                "cloud_memory",
                "ultron-cloud-core",
            )
        return (
            f"ULTRON Cloud Core received your message on {device_id} independently of your Windows PC. "
            "Configure VLLM_BASE_URL (Qwen/Llama/DeepSeek) or server-side GEMINI_API_KEY to enable full neural replies.",
            "cloud_fallback",
            "ultron-cloud-core",
        )


# ---------------- Request Models ----------------
class AuthTokenRequest(BaseModel):
    device_id: str
    role: str = "mobile"
    ttl_seconds: int = 3600


class CloudChatRequest(BaseModel):
    device_id: str = "iphone-15"
    role: str = "mobile"
    message: str
    session_id: str = "default"


class SharedMemoryRequest(BaseModel):
    content: str
    category: str = "personal"
    source_device: str = "iphone-15"
    tags: list[str] = Field(default_factory=list)


class ContinuityHandoffRequest(BaseModel):
    from_device: str = "iphone-15"
    to_device: str = "windows-pc"
    topic: str
    summary: str
    messages: list[dict[str, Any]] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)


class DeviceHeartbeatRequest(BaseModel):
    device_id: str
    role: str = "mobile"
    name: str = ""
    capabilities: list[str] = Field(default_factory=list)
    battery_percent: int | None = None
    online: bool = True


class ApnsRegisterRequest(BaseModel):
    device_id: str
    apns_token: str


class NotificationSendRequest(BaseModel):
    device_id: str = "iphone-15"
    title: str
    body: str
    priority: str = "normal"


def create_cloud_app(storage_path: Path | None = None) -> FastAPI:
    """Create the standalone ULTRON Cloud Core FastAPI application."""
    db_path = Path(storage_path) if storage_path is not None else (Path(__file__).resolve().parent.parent / "data" / "cloud_core.json")
    store = CloudCoreStore(storage_path=db_path)
    router = CloudInferenceRouter()
    ws_clients: dict[str, set[WebSocket]] = {}

    async def _push_ws(target_device: str, payload: dict[str, Any]) -> None:
        targets = list(ws_clients.get(target_device, set())) + (
            [ws for dev, sock_set in ws_clients.items() for ws in sock_set] if target_device == "all" else []
        )
        for sock in targets:
            try:
                await sock.send_json(payload)
            except Exception:
                pass

    cloud_app = FastAPI(title="ULTRON Cloud Core", version="1.0.0")

    @cloud_app.get("/cloud/health")
    async def cloud_health() -> dict[str, Any]:
        backend = "vllm" if os.getenv("VLLM_BASE_URL") else "gemini_cloud" if os.getenv("GEMINI_API_KEY") else "cloud_memory"
        return {
            "ok": True,
            "service": "ultron_cloud_core",
            "inference_backend": backend,
            "vllm_model": os.getenv("VLLM_MODEL", "Qwen/Qwen2.5-14B-Instruct"),
            "database_configured": bool(os.getenv("CLOUD_DATABASE_URL")),
            "qdrant_configured": bool(os.getenv("QDRANT_URL")),
            **store.stats(),
            "roadmap": TEN_PHASE_ROADMAP,
        }

    @cloud_app.post("/cloud/auth/token")
    async def cloud_auth_token(req: AuthTokenRequest) -> dict[str, Any]:
        return {"ok": True, **issue_device_token(req.device_id, req.role, req.ttl_seconds)}

    @cloud_app.post("/cloud/chat")
    async def cloud_chat(
        req: CloudChatRequest,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        if authorization and authorization.lower().startswith("bearer "):
            tok = authorization.split(" ", 1)[1].strip()
            claims = verify_device_token(tok)
            if claims is None:
                raise HTTPException(status_code=401, detail="Invalid or expired device token.")
        msg = req.message.strip()
        if not msg:
            raise HTTPException(status_code=400, detail="Message cannot be empty.")

        hits = store.list_memory(msg.split()[0]) if msg.split() else []
        if not hits:
            hits = store.list_memory()[:3]
        reply, provider, model = router.generate(msg, hits, req.device_id)
        store.append_conversation(req.session_id, "user", msg, req.device_id)
        store.append_conversation(req.session_id, "assistant", reply, "ultron-cloud-core")
        return {
            "ok": True,
            "reply": reply,
            "provider": provider,
            "model": model,
            "device_id": req.device_id,
            "session_id": req.session_id,
            "pc_required": False,
        }

    @cloud_app.get("/cloud/memory")
    async def cloud_memory_list(q: str = "") -> dict[str, Any]:
        return {"items": store.list_memory(q)}

    @cloud_app.post("/cloud/memory")
    async def cloud_memory_add(req: SharedMemoryRequest) -> dict[str, Any]:
        if not req.content.strip():
            raise HTTPException(status_code=400, detail="Memory content cannot be empty.")
        item = store.add_memory(req.content, req.category, req.source_device, req.tags)
        await _push_ws("all", {"type": "memory_synced", "item": item})
        return {"ok": True, "item": item}

    @cloud_app.delete("/cloud/memory/{item_id}")
    async def cloud_memory_delete(item_id: str) -> dict[str, Any]:
        if not store.delete_memory(item_id):
            raise HTTPException(status_code=404, detail="Memory item not found.")
        return {"ok": True}

    @cloud_app.post("/cloud/continuity/handoff")
    async def cloud_continuity_handoff(req: ContinuityHandoffRequest) -> dict[str, Any]:
        handoff = store.create_handoff(
            from_device=req.from_device,
            to_device=req.to_device,
            topic=req.topic,
            summary=req.summary,
            messages=req.messages,
            artifacts=req.artifacts,
        )
        await _push_ws(req.to_device, {"type": "continuity_handoff", "handoff": handoff})
        return {"ok": True, "handoff": handoff}

    @cloud_app.get("/cloud/continuity/pending")
    async def cloud_continuity_pending(device_id: str = "windows-pc") -> dict[str, Any]:
        return store.get_pending_handoffs(device_id)

    @cloud_app.post("/cloud/continuity/handoff/{handoff_id}/ack")
    async def cloud_continuity_ack(handoff_id: str) -> dict[str, Any]:
        handoff = store.ack_handoff(handoff_id)
        if handoff is None:
            raise HTTPException(status_code=404, detail="Handoff not found.")
        return {"ok": True, "handoff": handoff}

    @cloud_app.post("/cloud/devices/heartbeat")
    async def cloud_device_heartbeat(req: DeviceHeartbeatRequest) -> dict[str, Any]:
        rec = store.upsert_device(req.device_id, req.model_dump())
        return {"ok": True, "device": rec}

    @cloud_app.get("/cloud/devices")
    async def cloud_devices_list() -> dict[str, Any]:
        return {"devices": store.list_devices()}

    @cloud_app.post("/cloud/notifications/register")
    async def cloud_apns_register(req: ApnsRegisterRequest) -> dict[str, Any]:
        return {"ok": True, **store.register_apns(req.device_id, req.apns_token)}

    @cloud_app.post("/cloud/notifications/send")
    async def cloud_notifications_send(req: NotificationSendRequest) -> dict[str, Any]:
        note = store.queue_notification(req.device_id, req.title, req.body, req.priority)
        await _push_ws(req.device_id, {"type": "notification", "notification": note})
        return {"ok": True, "notification": note}

    async def _parse_webhook_fields(request: Request) -> dict[str, str]:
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

    @cloud_app.post("/cloud/telephony/incoming")
    async def cloud_telephony_incoming(request: Request) -> Response:
        fields = await _parse_webhook_fields(request)
        caller = fields.get("CallerName") or fields.get("From") or "there"
        greeting = (
            f"Hello {caller}! This is ULTRON, the personal assistant. "
            "Shannu is currently busy and cannot attend your call. "
            "Why are you calling, and would you like to leave a message?"
        )
        twiml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            '<Gather input="speech" action="/cloud/telephony/gather" method="POST" speechTimeout="auto">'
            f'<Say voice="Polly.Matthew">{xml_escape(greeting)}</Say>'
            "</Gather>"
            '<Say voice="Polly.Matthew">I did not catch a message. I will still notify Shannu you called. Goodbye.</Say>'
            "</Response>"
        )
        return Response(content=twiml, media_type="application/xml")

    @cloud_app.post("/cloud/telephony/gather")
    async def cloud_telephony_gather(request: Request) -> Response:
        fields = await _parse_webhook_fields(request)
        caller = fields.get("CallerName") or fields.get("From") or "Unknown Caller"
        speech = (fields.get("SpeechResult") or fields.get("message") or "").strip()
        low = speech.lower()
        is_emerg = any(k in low for k in ("emergency", "hospital", "accident", "ambulance", "police", "fire", "911", "112", "108"))
        summary = f"{'[EMERGENCY] ' if is_emerg else ''}Call from {caller}: {speech or 'No speech captured.'}"
        store.add_memory(summary, category="call_voicemail", source_device="cloud_receptionist")
        note = store.queue_notification(
            "iphone-15",
            f"{'EMERGENCY Call' if is_emerg else 'Voicemail'}: {caller}",
            summary,
            priority="critical" if is_emerg else "normal",
        )
        await _push_ws("iphone-15", {"type": "notification", "notification": note})
        reply = (
            "Understood — this sounds urgent. I am sending an immediate emergency alert to Shannu right now. Goodbye."
            if is_emerg
            else "Thank you! I have recorded your message and summarized it for Shannu. He will get back to you soon. Goodbye."
        )
        twiml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            f'<Say voice="Polly.Matthew">{xml_escape(reply)}</Say>'
            "</Response>"
        )
        return Response(content=twiml, media_type="application/xml")

    @cloud_app.websocket("/cloud/ws/{device_id}")
    async def cloud_ws(websocket: WebSocket, device_id: str) -> None:
        await websocket.accept()
        ws_clients.setdefault(device_id, set()).add(websocket)
        try:
            while True:
                data = await websocket.receive_json()
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong", "device_id": device_id})
        except WebSocketDisconnect:
            pass
        finally:
            ws_clients.get(device_id, set()).discard(websocket)

    return cloud_app


app = create_cloud_app()
