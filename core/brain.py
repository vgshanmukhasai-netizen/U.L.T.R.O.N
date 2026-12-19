"""Dual-backend AI Brain for ULTRON: Gemini API primary with Ollama local fallback."""

from collections.abc import Callable
import base64
from datetime import datetime, timezone
import logging
import threading
import time
from typing import TYPE_CHECKING, Any, Literal, Protocol

from google import genai
from google.genai import types
import httpx
from pydantic import BaseModel, Field

from config.persona import ULTRON_SYSTEM_PROMPT, get_personality
from config.settings import UltronSettings, get_settings
from core.events import EventBus, EventType
from core.humanizer import detect_mood, humanize_reply
from core.system_intel import format_telemetry_context, get_system_snapshot

if TYPE_CHECKING:
    from core.tutor_engine import TutorEngine
    from memory.manager import MemoryManager

_log = logging.getLogger("ultron.brain")

ProviderPreference = Literal["gemini", "ollama", "auto"]


class ChatMessage(BaseModel):
    """Single conversational turn stored in short-term working memory."""

    role: Literal["user", "assistant"]
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BrainResponse(BaseModel):
    """Normalized response returned by UltronBrain."""

    text: str
    provider: Literal["gemini", "ollama", "offline"]
    model: str
    latency_ms: int
    fallback_used: bool = False
    error: str | None = None


class ProviderStatus(BaseModel):
    """Availability snapshot for Gemini and local Ollama backends."""

    gemini_configured: bool
    gemini_model: str
    ollama_reachable: bool
    ollama_model: str
    ollama_models: list[str]
    active_preference: str


class LLMProvider(Protocol):
    """Interface implemented by LLM backend providers."""

    model_name: str

    def is_available(self) -> bool:
        ...

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        ...


def _sanitize_gemini_turns(messages: list[ChatMessage]) -> list[types.Content]:
    """Ensure Gemini contents start with a user turn and strictly alternate user/model."""
    merged: list[tuple[str, str]] = []
    for msg in messages:
        text = (msg.content or "").strip()
        if not text:
            continue
        role = "model" if msg.role == "assistant" else "user"
        if not merged and role == "model":
            continue
        if merged and merged[-1][0] == role:
            merged[-1] = (role, f"{merged[-1][1]}\n\n{text}")
        else:
            merged.append((role, text))
    return [
        types.Content(role=role, parts=[types.Part.from_text(text=text)])
        for role, text in merged
    ]


class GeminiProvider:
    """Google Gemini API provider using the official `google-genai` SDK."""

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash") -> None:
        self._api_key = api_key.strip()
        self.model_name = model_name
        self._client: genai.Client | None = None

    def set_api_key(self, api_key: str, model_name: str | None = None) -> None:
        """Update Gemini API key and/or model at runtime without restarting."""
        cleaned = (api_key or "").strip().strip('"').strip("'")
        self._api_key = cleaned
        self._client = None
        if model_name and model_name.strip():
            self.model_name = model_name.strip()

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def is_available(self) -> bool:
        return self.is_configured()

    def _get_client(self) -> genai.Client:
        if not self.is_configured():
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    _FALLBACK_MODELS: tuple[str, ...] = (
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash-lite",
        "gemini-1.5-flash",
    )

    def verify_and_select_model(
        self,
        fallback_models: tuple[str, ...] | None = None,
    ) -> tuple[bool, str, str]:
        """Verify the configured key against Gemini with a live generate_content probe."""
        if not self.is_configured():
            return False, self.model_name, "GEMINI_API_KEY is empty."

        models = fallback_models or self._FALLBACK_MODELS
        candidates = [self.model_name] + [m for m in models if m != self.model_name]
        last_error = ""
        try:
            client = self._get_client()
        except Exception as exc:
            return False, self.model_name, str(exc)

        for candidate in candidates:
            try:
                client.models.generate_content(
                    model=candidate,
                    contents="Reply OK",
                    config=types.GenerateContentConfig(max_output_tokens=8),
                )
                self.model_name = candidate
                return True, candidate, ""
            except Exception as exc:
                msg = str(exc).strip()
                if self._api_key:
                    msg = msg.replace(self._api_key, "***")
                last_error = f"{candidate}: {msg}"
                upper = msg.upper()
                if any(tok in upper for tok in ("API_KEY_INVALID", "API KEY NOT VALID", "PERMISSION_DENIED", "401", "403")):
                    return False, self.model_name, last_error

        return False, self.model_name, last_error or "Gemini verification failed."

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        client = self._get_client()
        contents = _sanitize_gemini_turns(messages)
        if not contents:
            contents = [types.Content(role="user", parts=[types.Part.from_text(text="Hello")])]

        candidates = [self.model_name] + [m for m in self._FALLBACK_MODELS if m != self.model_name]
        last_exc: Exception | None = None
        for candidate in candidates:
            try:
                response = client.models.generate_content(
                    model=candidate,
                    contents=contents,
                    config=types.GenerateContentConfig(system_instruction=system_prompt),
                )
                text = (response.text or "").strip()
                if not text:
                    raise RuntimeError("Gemini returned an empty response.")
                self.model_name = candidate
                return text
            except Exception as exc:
                last_exc = exc
                upper = str(exc).upper()
                if any(tok in upper for tok in ("404", "NOT_FOUND", "429", "RESOURCE_EXHAUSTED")):
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Gemini returned an empty response.")

    def generate_with_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        system_prompt: str = "",
    ) -> str:
        client = self._get_client()
        contents = [
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            types.Part.from_text(text=prompt),
        ]
        response = client.models.generate_content(
            model=self.model_name,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=system_prompt) if system_prompt else None,
        )
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Gemini vision returned an empty response.")
        return text


class OllamaProvider:
    """Local Ollama HTTP API provider for offline inference."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model_name: str = "llama3.2",
        timeout: float = 60.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_name = model_name
        self._timeout = timeout

    def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
        """Perform a single fast health + model-list check against local Ollama."""
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                if models and self.model_name not in models and f"{self.model_name}:latest" not in models:
                    prefix = self.model_name.split(":")[0]
                    matched = next(
                        (m for m in models if m.split(":")[0] == prefix and "embed" not in m.lower()),
                        None,
                    )
                    if matched is None:
                        matched = next((m for m in models if "embed" not in m.lower()), None)
                    if matched is not None:
                        _log.info("Auto-selected local Ollama model '%s' (configured '%s' not found)", matched, self.model_name)
                        self.model_name = matched
                return True, models
        except httpx.HTTPError:
            return False, []

    def list_models(self, timeout: float = 0.6) -> list[str]:
        _, models = self.probe(timeout=timeout)
        return models

    def is_available(self) -> bool:
        reachable, _ = self.probe(timeout=0.6)
        return reachable

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        payload_messages = [{"role": "system", "content": system_prompt}]
        payload_messages.extend({"role": msg.role, "content": msg.content} for msg in messages)

        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self.model_name,
                    "messages": payload_messages,
                    "stream": False,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        text = str(data.get("message", {}).get("content", "")).strip()
        if not text:
            raise RuntimeError("Ollama returned an empty response.")
        return text

    def generate_with_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        system_prompt: str = "",
    ) -> str:
        encoded = base64.b64encode(image_bytes).decode("ascii")
        payload_messages: list[dict[str, object]] = []
        if system_prompt:
            payload_messages.append({"role": "system", "content": system_prompt})
        payload_messages.append({"role": "user", "content": prompt, "images": [encoded]})
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self._base_url}/api/chat",
                json={"model": self.model_name, "messages": payload_messages, "stream": False},
            )
            resp.raise_for_status()
            data = resp.json()
        text = str(data.get("message", {}).get("content", "")).strip()
        if not text:
            raise RuntimeError("Ollama vision returned an empty response.")
        return text


class UltronBrain:
    """Coordinates ULTRON's persona, conversation memory, and Gemini/Ollama routing."""

    def __init__(
        self,
        settings: UltronSettings | None = None,
        event_bus: EventBus | None = None,
        gemini_provider: GeminiProvider | None = None,
        ollama_provider: OllamaProvider | None = None,
        memory_manager: "MemoryManager | None" = None,
        tutor_engine: "TutorEngine | None" = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._event_bus = event_bus
        self._memory_manager = memory_manager
        self._tutor_engine = tutor_engine
        self._personal_kb: Any | None = None
        self._cognition: Any | None = None
        self._gemini = gemini_provider or GeminiProvider(
            api_key=self._settings.gemini_api_key,
            model_name=self._settings.gemini_model,
        )
        self._ollama = ollama_provider or OllamaProvider(
            base_url=self._settings.ollama_base_url,
            model_name=self._settings.ollama_model,
            timeout=self._settings.ollama_timeout_seconds,
        )
        self._preference: ProviderPreference = self._settings.ultron_primary_provider
        self._personality_id: str = "sovereign"
        self._warmup_state: Literal["warming", "gemini_ready", "ollama_ready", "dataset_only"] = "warming"
        self.history: list[ChatMessage] = []
        self._hydrate_history()

    @property
    def warmup_state(self) -> str:
        return self._warmup_state

    def warm_up(self, on_ready: Callable[[str], None] | None = None) -> str:
        """Warm Gemini HTTPS client or local Ollama weights in the background after boot."""
        next_state: Literal["warming", "gemini_ready", "ollama_ready", "dataset_only"] = "dataset_only"
        try:
            if self._preference != "ollama" and self._gemini.is_available():
                if hasattr(self._gemini, "_get_client"):
                    client = self._gemini._get_client()
                    client.models.get(model=self._gemini.model_name)
                next_state = "gemini_ready"
        except Exception as exc:
            _log.info("Gemini pre-warm deferred (%s); checking local Ollama.", exc)

        if next_state == "dataset_only":
            try:
                reachable, _ = self._ollama.probe(timeout=0.6) if hasattr(self._ollama, "probe") else (self._ollama.is_available(), [])
                if reachable:
                    if hasattr(self._ollama, "_base_url"):
                        with httpx.Client(timeout=15.0) as client:
                            client.post(
                                f"{self._ollama._base_url}/api/generate",
                                json={"model": self._ollama.model_name, "prompt": "", "keep_alive": "10m"},
                            )
                    next_state = "ollama_ready"
            except Exception as exc:
                _log.info("Ollama pre-warm skipped (%s).", exc)

        if next_state == "dataset_only" and self._preference == "ollama" and self._gemini.is_available():
            try:
                if hasattr(self._gemini, "_get_client"):
                    client = self._gemini._get_client()
                    client.models.get(model=self._gemini.model_name)
                next_state = "gemini_ready"
            except Exception:
                pass

        self._warmup_state = next_state
        _log.info("UltronBrain warmup completed: %s", next_state)
        if on_ready is not None:
            on_ready(next_state)
        return next_state

    def warm_up_async(self, on_ready: Callable[[str], None] | None = None) -> None:
        threading.Thread(
            target=self.warm_up,
            args=(on_ready,),
            daemon=True,
            name="ultron-brain-warmup",
        ).start()

    def unload_local_model_async(self) -> None:
        """Ask Ollama to unload local weights (keep_alive=0) to free RAM/VRAM while sleeping."""
        def _worker() -> None:
            if not hasattr(self._ollama, "_base_url"):
                return
            try:
                with httpx.Client(timeout=2.0) as client:
                    client.post(
                        f"{self._ollama._base_url}/api/generate",
                        json={"model": self._ollama.model_name, "prompt": "", "keep_alive": 0},
                    )
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True, name="ultron-ollama-unload").start()

    @property
    def active_personality(self) -> dict[str, str]:
        return get_personality(self._personality_id)

    def set_personality(self, personality_id: str) -> dict[str, str]:
        personality = get_personality(personality_id)
        self._personality_id = personality["id"]
        _log.info("Active personality switched to %s", self._personality_id)
        return personality

    def _hydrate_history(self) -> None:
        if self._memory_manager is None:
            return
        limit = min(10, max(2, self._settings.max_history_turns * 2))
        for msg in self._memory_manager.store.get_recent_messages(limit=limit):
            role = msg.get("role")
            content = str(msg.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                self.history.append(ChatMessage(role=role, content=content))

    @property
    def active_preference(self) -> ProviderPreference:
        return self._preference

    def set_provider(self, provider: ProviderPreference) -> None:
        self._preference = provider
        _log.info("Active LLM provider preference set to %s", provider)
        if self._event_bus is not None:
            self._event_bus.emit(
                EventType.PROVIDER_SWITCH,
                "brain",
                {"preference": provider, "reason": "operator_selection"},
            )

    def clear_history(self) -> None:
        self.history.clear()
        _log.info("Conversation history cleared.")

    def get_status(self) -> ProviderStatus:
        if hasattr(self._ollama, "probe"):
            ollama_reachable, ollama_models = self._ollama.probe()
        else:
            ollama_models = self._ollama.list_models()
            ollama_reachable = bool(ollama_models) or self._ollama.is_available()
        return ProviderStatus(
            gemini_configured=self._gemini.is_configured(),
            gemini_model=self._gemini.model_name,
            ollama_reachable=ollama_reachable,
            ollama_model=self._ollama.model_name,
            ollama_models=ollama_models,
            active_preference=self._preference,
        )

    def set_tutor_engine(self, tutor_engine: "TutorEngine | None") -> None:
        """Attach or replace the persistent TutorEngine curriculum."""
        self._tutor_engine = tutor_engine

    def set_personal_kb(self, personal_kb: Any | None) -> None:
        """Attach or replace the PersonalKnowledgeBase used for live RAG context."""
        self._personal_kb = personal_kb

    def set_cognition_engine(self, cognition: Any | None) -> None:
        """Attach or replace the HumanCognitionEngine used for 3-mode & 5-memory context."""
        self._cognition = cognition

    def configure_gemini(
        self,
        api_key: str,
        model_name: str | None = None,
        verify: bool = True,
    ) -> dict[str, Any]:
        """Configure Gemini API key at runtime and shift warmup_state when verified."""
        cleaned_key = (api_key or "").strip().strip('"').strip("'")
        self._settings.gemini_api_key = cleaned_key
        if model_name and model_name.strip():
            self._settings.gemini_model = model_name.strip()

        if hasattr(self._gemini, "set_api_key"):
            self._gemini.set_api_key(cleaned_key, model_name=model_name)

        if not cleaned_key:
            ollama_ok = False
            try:
                ollama_ok = self._ollama.is_available()
            except Exception:
                ollama_ok = False
            self._warmup_state = "ollama_ready" if ollama_ok else "dataset_only"
            return {
                "ok": True,
                "connected": False,
                "model": self._gemini.model_name,
                "warmup_state": self._warmup_state,
                "error": "Gemini API key cleared — using Instant Dataset mode.",
            }

        if verify and hasattr(self._gemini, "verify_and_select_model"):
            ok, chosen_model, err = self._gemini.verify_and_select_model()
        else:
            ok, chosen_model, err = True, self._gemini.model_name, ""

        if ok:
            self._settings.gemini_model = chosen_model
            self._warmup_state = "gemini_ready"
            self._emit(
                EventType.PROVIDER_SWITCH,
                {"from": "dataset_only", "to": "gemini", "model": chosen_model, "reason": "api_key_verified"},
            )
            return {
                "ok": True,
                "connected": True,
                "model": chosen_model,
                "warmup_state": self._warmup_state,
                "error": None,
            }

        ollama_ok = False
        try:
            ollama_ok = self._ollama.is_available()
        except Exception:
            ollama_ok = False
        self._warmup_state = "ollama_ready" if ollama_ok else "dataset_only"
        return {
            "ok": False,
            "connected": False,
            "model": chosen_model,
            "warmup_state": self._warmup_state,
            "error": err or "Could not verify Gemini API key.",
        }

    def _build_system_prompt(self, include_telemetry: bool, include_tools: bool = False, user_query: str = "") -> str:
        personality = self.active_personality
        sections = [ULTRON_SYSTEM_PROMPT, personality["directive"]]
        if include_tools:
            from core.action_agent import TOOLS_SYSTEM_INSTRUCTIONS

            sections.append(TOOLS_SYSTEM_INSTRUCTIONS)
        if self._tutor_engine is not None:
            sections.append(self._tutor_engine.format_prompt_context(include_tools=include_tools))
        if self._personal_kb is not None and user_query:
            kb_ctx = self._personal_kb.format_rag_context(user_query, top_k=3)
            if kb_ctx:
                sections.append(kb_ctx)
        mood_info = detect_mood(user_query) if user_query else None
        if mood_info is not None:
            sections.append(mood_info["prompt_guidance"])
        if self._cognition is not None:
            cog_ctx = self._cognition.format_prompt_context(user_query=user_query, mood_info=mood_info)
            if cog_ctx:
                sections.append(cog_ctx)
        if self._memory_manager is not None:
            memory_ctx = self._memory_manager.store.format_memory_context()
            if memory_ctx:
                sections.append(f"Persistent Admin Memory: {memory_ctx}")
        if include_telemetry:
            snapshot = get_system_snapshot()
            sections.append(f"Live Host Telemetry: {format_telemetry_context(snapshot)}")
        return "\n".join(sections)

    def _append_turn(
        self,
        user_input: str,
        assistant_reply: str,
        provider: str = "",
        model: str = "",
    ) -> None:
        from core.action_agent import strip_action_markup

        clean_reply = strip_action_markup(assistant_reply) or "Done."
        self.history.append(ChatMessage(role="user", content=user_input))
        self.history.append(ChatMessage(role="assistant", content=clean_reply))
        max_messages = max(2, self._settings.max_history_turns * 2)
        if len(self.history) > max_messages:
            self.history = self.history[-max_messages:]
        if self._memory_manager is not None:
            self._memory_manager.store.save_message("user", user_input)
            self._memory_manager.store.save_message("assistant", clean_reply, provider=provider, model=model)

    def record_turn(
        self,
        user_input: str,
        assistant_reply: str,
        provider: str = "",
        model: str = "",
    ) -> None:
        """Persist a single clean user/assistant turn to working memory and MongoDB."""
        self._append_turn(user_input, assistant_reply, provider=provider, model=model)

    def _emit(self, event_type: EventType, payload: dict[str, object]) -> None:
        if self._event_bus is not None:
            self._event_bus.emit(event_type, "brain", payload)

    def think(
        self,
        user_input: str,
        include_telemetry: bool = False,
        include_tools: bool = False,
        record_history: bool = True,
        extra_messages: list[ChatMessage] | None = None,
    ) -> BrainResponse:
        cleaned = user_input.strip()
        if not cleaned:
            return BrainResponse(
                text="Awaiting input, Shannu.",
                provider="offline",
                model="none",
                latency_ms=0,
            )

        start = time.perf_counter()
        self._emit(EventType.BRAIN_THINKING, {"preference": self._preference})

        mood_info = detect_mood(cleaned)
        system_prompt = self._build_system_prompt(include_telemetry, include_tools=include_tools, user_query=cleaned)
        pending_messages = [*self.history, *(extra_messages or []), ChatMessage(role="user", content=cleaned)]

        order: list[Literal["gemini", "ollama"]] = (
            ["ollama", "gemini"] if self._preference == "ollama" else ["gemini", "ollama"]
        )

        errors: list[str] = []
        fallback_used = False

        for index, provider_name in enumerate(order):
            provider: LLMProvider = self._gemini if provider_name == "gemini" else self._ollama
            if not provider.is_available():
                reason = (
                    "GEMINI_API_KEY not configured"
                    if provider_name == "gemini"
                    else "Ollama daemon unreachable"
                )
                errors.append(f"{provider_name}: {reason}")
                if index == 0:
                    fallback_used = self._preference != "auto"
                    self._emit(
                        EventType.PROVIDER_SWITCH,
                        {"from": provider_name, "to": order[1], "reason": reason},
                    )
                continue

            try:
                raw_reply = provider.generate(pending_messages, system_prompt)
                reply = humanize_reply(raw_reply, mood=mood_info["mood"])
                latency_ms = int((time.perf_counter() - start) * 1000)
                self._warmup_state = "gemini_ready" if provider_name == "gemini" else "ollama_ready"
                if record_history:
                    self._append_turn(cleaned, reply, provider=provider_name, model=provider.model_name)
                response = BrainResponse(
                    text=reply,
                    provider=provider_name,
                    model=provider.model_name,
                    latency_ms=latency_ms,
                    fallback_used=fallback_used,
                )
                self._emit(
                    EventType.BRAIN_RESPONSE,
                    {
                        "provider": response.provider,
                        "model": response.model,
                        "latency_ms": response.latency_ms,
                        "fallback_used": response.fallback_used,
                    },
                )
                return response
            except Exception as exc:
                _log.warning("Provider %s failed: %s", provider_name, exc)
                errors.append(f"{provider_name}: {exc}")
                if index == 0:
                    fallback_used = True
                    self._emit(
                        EventType.PROVIDER_SWITCH,
                        {"from": provider_name, "to": order[1], "reason": str(exc)},
                    )

        latency_ms = int((time.perf_counter() - start) * 1000)
        self._warmup_state = "dataset_only"
        error_summary = "; ".join(errors) if errors else "No AI backend available."
        offline_message = (
            "Neural backends are currently offline.\n"
            f"- Diagnostics: {error_summary}\n"
            "- Cloud AI: Add your `GEMINI_API_KEY` to `D:\\ultron\\.env`.\n"
            f"- Local AI: Start Ollama (`ollama serve`) and pull a model (`ollama pull {self._ollama.model_name}`)."
        )
        return BrainResponse(
            text=offline_message,
            provider="offline",
            model="none",
            latency_ms=latency_ms,
            fallback_used=False,
            error=error_summary,
        )

    def analyze_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
    ) -> BrainResponse:
        """Inspect a screenshot or image file using Gemini multimodal vision or local Ollama."""
        start = time.perf_counter()
        system_prompt = self._build_system_prompt(include_telemetry=False, include_tools=False)
        order: list[Literal["gemini", "ollama"]] = (
            ["ollama", "gemini"] if self._preference == "ollama" else ["gemini", "ollama"]
        )
        errors: list[str] = []
        fallback_used = False
        for idx, pname in enumerate(order):
            provider = self._gemini if pname == "gemini" else self._ollama
            if not provider.is_available() or not hasattr(provider, "generate_with_image"):
                errors.append(f"{pname}: unavailable")
                if idx == 0:
                    fallback_used = True
                continue
            try:
                reply = provider.generate_with_image(
                    prompt or "Describe everything visible on Shannu's screen cleanly and concisely.",
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                    system_prompt=system_prompt,
                )
                latency_ms = int((time.perf_counter() - start) * 1000)
                self._warmup_state = "gemini_ready" if pname == "gemini" else "ollama_ready"
                return BrainResponse(
                    text=reply,
                    provider=pname,
                    model=provider.model_name,
                    latency_ms=latency_ms,
                    fallback_used=fallback_used,
                )
            except Exception as exc:
                errors.append(f"{pname}: {exc}")
                if idx == 0:
                    fallback_used = True
        return BrainResponse(
            text=f"Multimodal vision analysis is offline ({'; '.join(errors)}).",
            provider="offline",
            model="none",
            latency_ms=int((time.perf_counter() - start) * 1000),
            error="; ".join(errors),
        )
