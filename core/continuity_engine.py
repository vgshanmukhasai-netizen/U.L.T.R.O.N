"""Continuity, Universal Clipboard, Protocol Modes, 5G Tunnel, Proximity Guard & Mission Runner."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import shutil
import subprocess
import threading
import time
from typing import Any, Callable
import uuid


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


DEFAULT_PROTOCOLS: list[dict[str, Any]] = [
    {
        "id": "deep_work",
        "name": "Deep Work Protocol",
        "short_label": "DEEP WORK",
        "personality_id": "architect",
        "tagline": "IDE armed, focus audio ready, distractions muted.",
        "actions": ["Switch to Architect Persona", "Queue Focus Playlist", "Enable Call Screening"],
        "accent": "gold",
    },
    {
        "id": "exam_study",
        "name": "Exam & Study Protocol",
        "short_label": "STUDY LAB",
        "personality_id": "sentinel",
        "tagline": "Flashcards, R&D formulas & verbal quiz mode active.",
        "actions": ["Switch to Sentinel Analyst", "Load Study Flashcards", "Track Focus Session"],
        "accent": "amber",
    },
    {
        "id": "overdrive",
        "name": "Combat Overdrive Protocol",
        "short_label": "OVERDRIVE",
        "personality_id": "overdrive",
        "tagline": "Maximum execution tempo across PC & iPhone 15.",
        "actions": ["Switch to Combat Overdrive", "Boost Desk Telemetry", "Arm Tactical Haptics"],
        "accent": "crimson",
    },
    {
        "id": "night_standby",
        "name": "Night StandBy Protocol",
        "short_label": "NIGHT DOCK",
        "personality_id": "sovereign",
        "tagline": "Pure #000000 OLED desk clock & overnight guard.",
        "actions": ["Switch to ULTRON Prime", "Dim OLED Screensaver", "Arm Proximity Lock"],
        "accent": "gold",
    },
]

MISSION_PRESET_STEPS: dict[str, list[str]] = {
    "system_health": [
        "Scanning Windows PC CPU, RAM, disk, and GPU thermals",
        "Auditing active ULTRON neural subsystems and Gmail/Calendar link",
        "Verifying iPhone 15 pairing token & continuity state",
        "Generating executive readiness summary for Shannu",
    ],
    "workspace_sync": [
        "Indexing recent desktop activity and neural memory graph",
        "Synchronizing Tutor lessons, skills, and reminders across devices",
        "Verifying Universal Neural Clipboard & tunnel readiness",
        "Finalizing PC <-> iPhone 15 continuity report",
    ],
    "research_brief": [
        "Parsing mission objective and core technical terms",
        "Gathering structured engineering context and constraints",
        "Compiling concise actionable steps for PC & mobile",
        "Publishing mission brief to HUD and Dynamic Island",
    ],
}


class ContinuityEngine:
    """Thread-safe JSON-backed coordinator for futuristic PC <-> iPhone continuity."""

    def __init__(
        self,
        storage_path: Path | str | None = None,
        on_lock_pc: Callable[[], Any] | None = None,
        on_pause_media: Callable[[], Any] | None = None,
        on_switch_personality: Callable[[str], Any] | None = None,
        on_mission_update: Callable[[dict[str, Any]], Any] | None = None,
        on_protocol_activated: Callable[[dict[str, Any]], Any] | None = None,
        allow_os_clipboard: bool = False,
    ) -> None:
        self._storage_path = Path(storage_path) if storage_path else None
        self._on_lock_pc = on_lock_pc
        self._on_pause_media = on_pause_media
        self._on_switch_personality = on_switch_personality
        self._on_mission_update = on_mission_update
        self._on_protocol_activated = on_protocol_activated
        self._allow_os_clipboard = bool(allow_os_clipboard)
        self._lock = threading.RLock()

        self._clipboard: list[dict[str, Any]] = []
        self._missions: list[dict[str, Any]] = []
        self._cancelled_missions: set[str] = set()
        self._active_protocol_id: str = "sovereign_default"
        self._tunnel: dict[str, Any] = {
            "enabled": False,
            "provider": "tailscale",
            "remote_url": "",
            "updated_at": _utc_now(),
        }
        self._proximity: dict[str, Any] = {
            "enabled": False,
            "away_distance_meters": 60.0,
            "last_state": "near",
            "last_distance_meters": None,
            "last_event": "",
            "last_event_at": None,
        }
        self._load()

    def _load(self) -> None:
        if self._storage_path is None or not self._storage_path.exists():
            return
        try:
            raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(raw, dict):
            return
        with self._lock:
            if isinstance(raw.get("clipboard"), list):
                self._clipboard = [x for x in raw["clipboard"] if isinstance(x, dict)][:50]
            if isinstance(raw.get("missions"), list):
                self._missions = [x for x in raw["missions"] if isinstance(x, dict)][:30]
            if isinstance(raw.get("active_protocol_id"), str) and raw["active_protocol_id"]:
                self._active_protocol_id = raw["active_protocol_id"]
            if isinstance(raw.get("tunnel"), dict):
                self._tunnel.update(raw["tunnel"])
            if isinstance(raw.get("proximity"), dict):
                self._proximity.update(raw["proximity"])

    def _save(self) -> None:
        if self._storage_path is None:
            return
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock:
                payload = {
                    "active_protocol_id": self._active_protocol_id,
                    "tunnel": dict(self._tunnel),
                    "proximity": dict(self._proximity),
                    "clipboard": list(self._clipboard[:50]),
                    "missions": list(self._missions[:30]),
                }
            self._storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass

    # MARK: - Universal Neural Clipboard

    def _copy_to_windows_clipboard(self, text: str) -> bool:
        if not self._allow_os_clipboard or platform.system() != "Windows":
            return False
        try:
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "$input | Set-Clipboard",
                ],
                input=text,
                text=True,
                timeout=2.5,
                check=False,
                capture_output=True,
            )
            return True
        except Exception:
            return False

    def push_clipboard(
        self,
        text: str,
        source: str = "pc",
        kind: str = "text",
        title: str = "",
    ) -> dict[str, Any]:
        clean = (text or "").strip()
        if not clean:
            raise ValueError("Clipboard text cannot be empty.")
        entry = {
            "id": f"clip_{uuid.uuid4().hex[:8]}",
            "text": clean,
            "source": (source or "pc").strip().lower(),
            "kind": (kind or "text").strip().lower(),
            "title": (title or "").strip() or clean[:42],
            "timestamp": _utc_now(),
        }
        with self._lock:
            self._clipboard.insert(0, entry)
            self._clipboard = self._clipboard[:50]
            self._save()
        if entry["source"] == "iphone":
            self._copy_to_windows_clipboard(clean)
        return dict(entry)

    def get_clipboard(self, limit: int = 20) -> list[dict[str, Any]]:
        safe_limit = max(1, min(50, int(limit)))
        with self._lock:
            return [dict(item) for item in self._clipboard[:safe_limit]]

    def get_latest_clipboard(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._clipboard[0]) if self._clipboard else None

    # MARK: - Anywhere-on-5G Tunnel Configuration

    def configure_tunnel(
        self,
        remote_url: str | None = None,
        provider: str | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if remote_url is not None:
                cleaned = remote_url.strip().rstrip("/")
                if cleaned and not cleaned.startswith(("http://", "https://")):
                    cleaned = f"https://{cleaned}"
                self._tunnel["remote_url"] = cleaned
            if provider is not None and provider.strip():
                self._tunnel["provider"] = provider.strip().lower()
            if enabled is not None:
                self._tunnel["enabled"] = bool(enabled)
            elif remote_url is not None:
                self._tunnel["enabled"] = bool(self._tunnel.get("remote_url"))
            self._tunnel["updated_at"] = _utc_now()
            self._save()
            return self.get_tunnel_status()

    def get_tunnel_status(self) -> dict[str, Any]:
        with self._lock:
            snap = dict(self._tunnel)
        snap["tailscale_installed"] = shutil.which("tailscale") is not None
        snap["cloudflared_installed"] = shutil.which("cloudflared") is not None
        snap["setup_commands"] = {
            "tailscale": "tailscale funnel --bg 8765",
            "cloudflared": "cloudflared tunnel --url http://127.0.0.1:8765",
        }
        return snap

    # MARK: - Follow-Me Proximity Auto-Lock & Welcome Back

    def configure_proximity(
        self,
        enabled: bool | None = None,
        away_distance_meters: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if enabled is not None:
                self._proximity["enabled"] = bool(enabled)
            if away_distance_meters is not None:
                self._proximity["away_distance_meters"] = max(10.0, float(away_distance_meters))
            self._save()
            return dict(self._proximity)

    def evaluate_proximity(
        self,
        distance_meters: float | None,
        device_name: str = "iPhone 15",
    ) -> dict[str, Any]:
        if distance_meters is None:
            with self._lock:
                return dict(self._proximity)

        dist = float(distance_meters)
        triggered_action: str | None = None
        lock_cb = None
        pause_cb = None

        with self._lock:
            threshold = float(self._proximity.get("away_distance_meters") or 60.0)
            prev_state = str(self._proximity.get("last_state") or "near")
            is_enabled = bool(self._proximity.get("enabled"))
            self._proximity["last_distance_meters"] = round(dist, 2)

            if is_enabled:
                next_state = "away" if dist > threshold else "near"
                if prev_state == "near" and next_state == "away":
                    self._proximity["last_state"] = "away"
                    self._proximity["last_event"] = "auto_locked_away"
                    self._proximity["last_event_at"] = _utc_now()
                    triggered_action = "auto_locked_away"
                    lock_cb = self._on_lock_pc
                    pause_cb = self._on_pause_media
                elif prev_state == "away" and next_state == "near":
                    self._proximity["last_state"] = "near"
                    self._proximity["last_event"] = "welcome_back_near"
                    self._proximity["last_event_at"] = _utc_now()
                    triggered_action = "welcome_back_near"
            self._save()
            result = dict(self._proximity)

        if lock_cb is not None:
            try:
                lock_cb()
            except Exception:
                pass
        if pause_cb is not None:
            try:
                pause_cb()
            except Exception:
                pass
        if triggered_action:
            result["triggered_action"] = triggered_action
            result["device_name"] = device_name
        return result

    # MARK: - Smart Protocol Modes

    def list_protocols(self) -> list[dict[str, Any]]:
        return [dict(p) for p in DEFAULT_PROTOCOLS]

    def get_active_protocol(self) -> dict[str, Any]:
        with self._lock:
            pid = self._active_protocol_id
        for proto in DEFAULT_PROTOCOLS:
            if proto["id"] == pid:
                return dict(proto)
        return {
            "id": "sovereign_default",
            "name": "ULTRON Prime Standard",
            "short_label": "PRIME",
            "personality_id": "sovereign",
            "tagline": "Balanced core ready for all commands.",
            "actions": ["Balanced Core Telemetry"],
            "accent": "gold",
        }

    def activate_protocol(self, protocol_id: str, source: str = "pc") -> dict[str, Any]:
        norm = (protocol_id or "").strip().lower().replace("-", "_").replace(" ", "_")
        alias_map = {
            "study": "exam_study",
            "study_mode": "exam_study",
            "exam": "exam_study",
            "work": "deep_work",
            "focus": "deep_work",
            "combat": "overdrive",
            "gaming": "overdrive",
            "night": "night_standby",
            "standby": "night_standby",
            "sleep": "night_standby",
        }
        resolved_id = alias_map.get(norm, norm)
        matched = next((dict(p) for p in DEFAULT_PROTOCOLS if p["id"] == resolved_id), None)
        if matched is None:
            raise ValueError(f"Unknown protocol '{protocol_id}'.")

        matched["activated_by"] = source
        matched["activated_at"] = _utc_now()

        with self._lock:
            self._active_protocol_id = matched["id"]
            self._save()

        if self._on_switch_personality is not None:
            try:
                self._on_switch_personality(matched["personality_id"])
            except Exception:
                pass
        if self._on_protocol_activated is not None:
            try:
                self._on_protocol_activated(dict(matched))
            except Exception:
                pass
        return matched

    # MARK: - Autonomous Background Mission Runner

    def start_mission(
        self,
        goal: str,
        preset: str = "custom",
        steps: list[str] | None = None,
        source: str = "iphone",
        step_executor: Callable[[str], str] | None = None,
        step_delay_sec: float = 0.25,
    ) -> dict[str, Any]:
        clean_goal = (goal or "").strip()
        if not clean_goal:
            clean_goal = "ULTRON Continuity Diagnostics"
        norm_preset = (preset or "custom").strip().lower()
        plan_steps = [s.strip() for s in (steps or []) if s and s.strip()]
        if not plan_steps:
            plan_steps = list(
                MISSION_PRESET_STEPS.get(
                    norm_preset,
                    [
                        f"Analyzing objective: {clean_goal}",
                        "Dispatching multi-subsystem check across PC & iPhone 15",
                        "Aggregating verification metrics and logs",
                        f"Completed mission: {clean_goal}",
                    ],
                )
            )

        mission_id = f"msn_{uuid.uuid4().hex[:8]}"
        mission: dict[str, Any] = {
            "id": mission_id,
            "goal": clean_goal,
            "preset": norm_preset,
            "source": (source or "iphone").strip().lower(),
            "status": "running",
            "steps": plan_steps,
            "current_step": 0,
            "total_steps": len(plan_steps),
            "progress_percent": 0,
            "current_step_label": plan_steps[0],
            "logs": [f"[{_utc_now()}] Mission initialized ({len(plan_steps)} steps)"],
            "result_summary": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

        with self._lock:
            self._missions.insert(0, mission)
            self._missions = self._missions[:30]
            self._save()

        self._emit_mission_update(mission)

        def _worker() -> None:
            total = len(plan_steps)
            for idx, step_text in enumerate(plan_steps, start=1):
                with self._lock:
                    if mission_id in self._cancelled_missions:
                        break
                if step_delay_sec > 0:
                    time.sleep(step_delay_sec)
                with self._lock:
                    if mission_id in self._cancelled_missions:
                        break

                note = "OK"
                if step_executor is not None:
                    try:
                        note = str(step_executor(step_text) or "OK")
                    except Exception as exc:
                        note = f"Note: {exc}"

                pct = int(round((idx / total) * 100))
                snap: dict[str, Any] | None = None
                with self._lock:
                    target = next((m for m in self._missions if m["id"] == mission_id), None)
                    if target is not None and mission_id not in self._cancelled_missions:
                        target["current_step"] = idx
                        target["progress_percent"] = pct
                        target["current_step_label"] = step_text
                        target["logs"].append(f"Step {idx}/{total}: {step_text} -> {note}")
                        target["updated_at"] = _utc_now()
                        if idx == total:
                            target["status"] = "completed"
                            target["result_summary"] = f"Completed all {total} steps for '{clean_goal}'."
                        self._save()
                        snap = dict(target)
                if snap is not None:
                    self._emit_mission_update(snap)

        threading.Thread(target=_worker, daemon=True, name=f"ultron-mission-{mission_id}").start()
        return dict(mission)

    def _emit_mission_update(self, mission: dict[str, Any]) -> None:
        if self._on_mission_update is None:
            return
        try:
            self._on_mission_update(dict(mission))
        except Exception:
            pass

    def cancel_mission(self, mission_id: str) -> bool:
        snap: dict[str, Any] | None = None
        with self._lock:
            target = next((m for m in self._missions if m["id"] == mission_id), None)
            if target is None:
                return False
            self._cancelled_missions.add(mission_id)
            if target["status"] == "running":
                target["status"] = "cancelled"
                target["result_summary"] = "Cancelled by operator."
                target["updated_at"] = _utc_now()
                self._save()
            snap = dict(target)
        if snap is not None:
            self._emit_mission_update(snap)
        return True

    def list_missions(self, limit: int = 20) -> list[dict[str, Any]]:
        safe_limit = max(1, min(30, int(limit)))
        with self._lock:
            return [dict(m) for m in self._missions[:safe_limit]]

    def get_active_mission(self) -> dict[str, Any] | None:
        with self._lock:
            for m in self._missions:
                if m.get("status") == "running":
                    return dict(m)
            return dict(self._missions[0]) if self._missions else None

    def get_status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            clip_latest = dict(self._clipboard[0]) if self._clipboard else None
            clip_count = len(self._clipboard)
            missions = [dict(m) for m in self._missions[:12]]
            prox = dict(self._proximity)
        return {
            "active_protocol": self.get_active_protocol(),
            "protocols": self.list_protocols(),
            "tunnel": self.get_tunnel_status(),
            "proximity": prox,
            "clipboard_latest": clip_latest,
            "clipboard_count": clip_count,
            "active_mission": self.get_active_mission(),
            "missions": missions,
        }
