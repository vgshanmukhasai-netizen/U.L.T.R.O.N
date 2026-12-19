"""ULTRON Self-Heal — Real-measurement subsystem health monitor & safe auto-recovery."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import socket
import threading
from typing import Any

from core.voice_pipeline import list_microphones

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _check_internet(timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=timeout):
            return True
    except Exception:
        return False


class SelfHealEngine:
    """Measures genuine live component health, rolling latency, failed commands & safe recovery."""

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = Path(storage_path)
        self._lock = threading.RLock()
        self._latencies_ms: deque[float] = deque(maxlen=50)
        self._failed_commands: deque[dict[str, Any]] = deque(maxlen=30)
        self._healing_log: deque[dict[str, Any]] = deque(maxlen=30)
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                return
            try:
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for item in (raw.get("healing_log") or [])[:30]:
                        self._healing_log.append(item)
                    for item in (raw.get("failed_commands") or [])[:30]:
                        self._failed_commands.append(item)
            except Exception as exc:
                logger.warning("Failed to load self_heal state: %s", exc)

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "healing_log": list(self._healing_log)[:30],
                "failed_commands": list(self._failed_commands)[:30],
            }
            self.storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def record_command_metric(self, latency_ms: float, ok: bool, command: str = "", error: str = "") -> None:
        with self._lock:
            self._latencies_ms.append(max(0.0, float(latency_ms)))
            if not ok:
                self._failed_commands.appendleft(
                    {
                        "timestamp": _utc_now_iso(),
                        "command": (command or "")[:80],
                        "error": (error or "Command failed")[:140],
                        "latency_ms": round(float(latency_ms), 1),
                    }
                )
                self._save()

    def measure_status(self, service: Any | None = None, check_network: bool = False) -> dict[str, Any]:
        # 1. Wake word
        wake_online = False
        wake_detail = "Standby (background listener off)"
        if service is not None and getattr(service, "wake_listener", None) is not None:
            wake_online = bool(getattr(service.wake_listener, "is_running", False))
            wake_detail = "Listening continuously" if wake_online else "Standby"

        # 2. Microphone (real sounddevice check)
        mics = list_microphones()
        mic_online = len(mics) > 0
        mic_detail = f"{len(mics)} input device(s) detected" if mic_online else "No microphone found"

        # 3. Speech engine (STT)
        speech_online = False
        speech_detail = "STT unavailable"
        if service is not None and getattr(service, "stt", None) is not None:
            eng_name = str(getattr(service.stt, "engine_name", "stt"))
            whisper_ok = bool(getattr(service.stt, "is_whisper_ready", False))
            speech_online = True
            speech_detail = f"{eng_name}{' (local ready)' if whisper_ok else ' (fallback active)'}"

        # 4. AI engine
        ai_online = False
        ai_detail = "Offline (Layer 1 Reflex ready)"
        if service is not None and getattr(service, "brain", None) is not None:
            try:
                bs = service.brain.get_status()
                ai_online = bool(bs.gemini_available or bs.ollama_available)
                if bs.gemini_available and bs.ollama_available:
                    ai_detail = "Gemini + Ollama ONLINE"
                elif bs.gemini_available:
                    ai_detail = f"Gemini ONLINE ({bs.gemini_model})"
                elif bs.ollama_available:
                    ai_detail = f"Ollama ONLINE ({bs.ollama_model})"
                else:
                    ai_detail = "LLM offline · Layer 1 Reflex active"
            except Exception as exc:
                ai_detail = f"Brain probe error: {exc}"

        # 5. Memory
        mem_online = False
        mem_detail = "Unavailable"
        if service is not None and getattr(service, "memory_store", None) is not None:
            try:
                ms = service.memory_store.get_status()
                mem_online = True
                mem_detail = f"{ms.backend.upper()} ({ms.facts_count} facts)"
            except Exception as exc:
                mem_detail = str(exc)

        # 6. Voice engine (TTS)
        voice_online = False
        voice_detail = "TTS disabled"
        if service is not None and getattr(service, "tts", None) is not None:
            tts_en = bool(getattr(service.tts, "enabled", False))
            vname = str(getattr(service.tts, "voice_name", "edge-tts"))
            voice_online = tts_en
            voice_detail = f"{vname} (streaming ready)" if tts_en else f"Muted/disabled ({vname})"

        internet_status = "skipped"
        if check_network:
            internet_status = "online" if _check_internet() else "offline"

        with self._lock:
            lats = list(self._latencies_ms)
            avg_ms = sum(lats) / len(lats) if lats else 0.0
            avg_s = round(avg_ms / 1000.0, 2)
            failed_list = list(self._failed_commands)
            heal_list = list(self._healing_log)

        components = [
            {"name": "Wake Word", "status": "ONLINE" if wake_online else "STANDBY", "ok": wake_online, "detail": wake_detail},
            {"name": "Microphone", "status": "ONLINE" if mic_online else "OFFLINE", "ok": mic_online, "detail": mic_detail},
            {"name": "Speech Engine", "status": "ONLINE" if speech_online else "OFFLINE", "ok": speech_online, "detail": speech_detail},
            {"name": "AI Engine", "status": "ONLINE" if ai_online else "DEGRADED", "ok": ai_online, "detail": ai_detail},
            {"name": "Memory", "status": "ONLINE" if mem_online else "OFFLINE", "ok": mem_online, "detail": mem_detail},
            {"name": "Voice Engine", "status": "ONLINE" if voice_online else "STANDBY", "ok": voice_online, "detail": voice_detail},
        ]

        hard_failures = sum(1 for c in components if c["status"] == "OFFLINE")
        if hard_failures >= 2:
            health = "ATTENTION"
        elif hard_failures == 1 or not ai_online:
            health = "DEGRADED"
        else:
            health = "GOOD"

        banner_lines = [
            "ULTRON STATUS",
            *(f"{c['name']:<16} {c['status']}" for c in components),
            f"Response Latency: {avg_s:.2f} seconds",
            f"System Health: {health}",
        ]
        banner = "\n".join(banner_lines)

        return {
            "components": components,
            "internet": internet_status,
            "avg_latency_ms": round(avg_ms, 1),
            "avg_latency_seconds": avg_s,
            "measured_commands": len(lats),
            "failed_commands_count": len(failed_list),
            "failed_commands": failed_list[:15],
            "healing_log": heal_list[:15],
            "system_health": health,
            "status_banner": banner,
            "checked_at": _utc_now_iso(),
        }

    def run_self_heal(self, service: Any | None = None, check_network: bool = False) -> dict[str, Any]:
        before = self.measure_status(service=service, check_network=check_network)
        actions: list[str] = []

        if service is not None:
            # 1. Reset TTS if stuck
            tts = getattr(service, "tts", None)
            if tts is not None:
                try:
                    tts.stop()
                    cache_dir = getattr(tts, "_cache_dir", None)
                    if cache_dir is not None:
                        Path(cache_dir).mkdir(parents=True, exist_ok=True)
                    actions.append("Reset TTS playback state & verified cache directory.")
                except Exception as exc:
                    actions.append(f"TTS recovery warning: {exc}")

            # 2. Recover default microphone via VoicePipelineManager
            vp = getattr(service, "voice_pipeline", None)
            if vp is not None:
                try:
                    mic_res = vp.recover_microphone()
                    actions.append(mic_res["detail"])
                except Exception as exc:
                    actions.append(f"Microphone recovery warning: {exc}")

            # 3. Clear stale processing flag if no active commands
            try:
                lock = getattr(service, "_lock", None)
                if lock is not None:
                    with lock:
                        if getattr(service, "_pending_commands", 0) == 0 and getattr(service, "_is_processing", False):
                            service._is_processing = False
                            actions.append("Cleared stale processing lock.")
            except Exception:
                pass

            # 4. Verify memory store responsiveness
            ms = getattr(service, "memory_store", None)
            if ms is not None:
                try:
                    st = ms.get_status()
                    actions.append(f"Verified memory store ({st.backend}, {st.facts_count} facts).")
                except Exception as exc:
                    actions.append(f"Memory verification warning: {exc}")
        else:
            actions.append("Ran standalone Self-Heal check (no active service attached).")

        after = self.measure_status(service=service, check_network=check_network)
        entry = {
            "timestamp": _utc_now_iso(),
            "before_health": before["system_health"],
            "after_health": after["system_health"],
            "actions_taken": actions,
        }
        with self._lock:
            self._healing_log.appendleft(entry)
            self._save()

        return {
            "ok": True,
            "before": before,
            "after": after,
            "actions_taken": actions,
            "status_banner": after["status_banner"],
            "healing_log": list(self._healing_log)[:15],
        }
