"""Autonomous task scheduler, alarms, midnight birthday wisher, health watchdog, and daily reports."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import re
import threading
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from core.system_intel import SystemSnapshot, get_system_snapshot

_log = logging.getLogger("ultron.autonomous")

_REL_TIME_RE = re.compile(
    r"\bin\s+(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\b",
    re.IGNORECASE,
)
_ABS_TIME_RE = re.compile(
    r"\b(?:at|for)\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?(?!\w)",
    re.IGNORECASE,
)
_MIDNIGHT_NOON_RE = re.compile(
    r"\b(midnight|12(?::00)?\s*(?:a\.?m\.?|night)|noon|12(?::00)?\s*p\.?m\.?)(?!\w)",
    re.IGNORECASE,
)


def parse_alarm_or_reminder_time(
    text: str,
    now_local: datetime | None = None,
) -> tuple[datetime, str] | None:
    """Parse relative ('in 10 mins') or clock ('at 7:30 am', '12:00 a.m.', 'midnight') times into (utc_dt, human_label)."""
    current_local = now_local or datetime.now().astimezone()

    rel = _REL_TIME_RE.search(text)
    if rel:
        val = float(rel.group(1))
        unit = rel.group(2).lower()
        if unit.startswith("h"):
            delta = timedelta(hours=val)
        elif unit.startswith("s"):
            delta = timedelta(seconds=val)
        else:
            delta = timedelta(minutes=val)
        target_local = current_local + delta
        return target_local.astimezone(timezone.utc), target_local.strftime("%I:%M %p").lstrip("0")

    abs_m = _ABS_TIME_RE.search(text)
    if abs_m:
        hour = int(abs_m.group(1))
        minute = int(abs_m.group(2) or 0)
        ampm = (abs_m.group(3) or "").replace(".", "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        target_local = current_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target_local <= current_local:
            target_local += timedelta(days=1)
        return target_local.astimezone(timezone.utc), target_local.strftime("%I:%M %p").lstrip("0")

    special_m = _MIDNIGHT_NOON_RE.search(text)
    if special_m:
        token = special_m.group(1).lower()
        hour = 12 if ("noon" in token or "p" in token) else 0
        target_local = current_local.replace(hour=hour, minute=0, second=0, microsecond=0)
        if target_local <= current_local:
            target_local += timedelta(days=1)
        return target_local.astimezone(timezone.utc), target_local.strftime("%I:%M %p").lstrip("0")

    return None


class ScheduledTask(BaseModel):
    """Reminder, alarm, birthday celebration, or recurring workflow persisted in DB."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    title: str
    command: str = ""
    kind: Literal["reminder", "alarm", "workflow", "birthday"] = "reminder"
    run_at: datetime
    local_time_str: str = ""
    interval_minutes: int | None = None
    enabled: bool = True
    completed: bool = False
    last_run_at: datetime | None = None


class BackgroundJob(BaseModel):
    """Tracked asynchronous task execution record."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str
    status: Literal["queued", "running", "completed", "failed"] = "queued"
    output: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None


class HealthAlert(BaseModel):
    """Proactive host anomaly detected by ULTRON's watchdog."""

    severity: Literal["warning", "critical"]
    metric: str
    summary: str
    suggestion: str


def evaluate_health(snapshot: SystemSnapshot) -> list[HealthAlert]:
    """Inspect live host telemetry for bottlenecks, low battery, or low storage."""
    alerts: list[HealthAlert] = []
    if snapshot.cpu_percent >= 92.0:
        alerts.append(
            HealthAlert(
                severity="critical",
                metric="cpu",
                summary=f"CPU load elevated at {snapshot.cpu_percent:.1f}%",
                suggestion="Inspect heavy processes with 'what apps are running' or close unused apps.",
            )
        )
    if snapshot.ram_percent >= 90.0:
        alerts.append(
            HealthAlert(
                severity="warning",
                metric="ram",
                summary=f"Memory pressure high at {snapshot.ram_percent:.1f}% ({snapshot.ram_used_gb}/{snapshot.ram_total_gb} GB)",
                suggestion="Close memory-heavy browser tabs or idle applications.",
            )
        )
    if snapshot.disk_percent >= 92.0:
        alerts.append(
            HealthAlert(
                severity="warning",
                metric="disk",
                summary=f"Primary storage {snapshot.disk_percent:.1f}% full ({snapshot.disk_free_gb} GB free)",
                suggestion="Clean Downloads/temp files or inspect large folders.",
            )
        )
    if snapshot.battery_percent is not None and not snapshot.battery_plugged and snapshot.battery_percent <= 18:
        alerts.append(
            HealthAlert(
                severity="critical",
                metric="battery",
                summary=f"Battery critically low at {snapshot.battery_percent}% (on battery)",
                suggestion="Plug in power adapter or lower display brightness to conserve charge.",
            )
        )
    return alerts


class AutonomousManager:
    """Coordinates reminders, alarms, midnight birthday wishes, background jobs, and watchdog checks."""

    def __init__(
        self,
        store_path: Path | None = None,
        on_notify: Callable[[str, str, str], None] | None = None,
        on_speak: Callable[[str], None] | None = None,
        on_execute_command: Callable[[str], Any] | None = None,
        birthday_provider: Callable[[], tuple[str, str, str] | None] | None = None,
        start_monitor: bool = False,
        memory_store: Any = None,
    ) -> None:
        self._store_path = store_path or (Path(__file__).resolve().parent.parent / "data" / "scheduled_tasks.json")
        self._memory_store = memory_store
        self._on_notify = on_notify
        self._on_speak = on_speak
        self._on_execute_command = on_execute_command
        self._birthday_provider = birthday_provider
        self._birthday_song_delay = 7.0 if start_monitor else 0.0
        self._lock = threading.RLock()
        self._tasks: list[ScheduledTask] = []
        self._jobs: dict[str, BackgroundJob] = {}
        self._alerts: list[HealthAlert] = []
        self._last_alert_ts: dict[str, datetime] = {}
        self._last_birthday_wished_year: int | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._load_tasks()
        if start_monitor:
            self.start()

    def _load_tasks(self) -> None:
        loaded = False
        if self._memory_store is not None and hasattr(self._memory_store, "get_autonomous_state"):
            try:
                state = self._memory_store.get_autonomous_state()
                if isinstance(state, dict) and (state.get("tasks") or state.get("last_birthday_wished_year") is not None):
                    self._tasks = [ScheduledTask.model_validate(item) for item in state.get("tasks", [])]
                    wished = state.get("last_birthday_wished_year")
                    if wished is not None:
                        self._last_birthday_wished_year = int(wished)
                    loaded = True
            except Exception as exc:
                _log.warning("Failed to load autonomous state from DB: %s", exc)

        if not loaded and self._store_path.exists():
            try:
                raw = json.loads(self._store_path.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    self._tasks = [ScheduledTask.model_validate(item) for item in raw]
                elif isinstance(raw, dict):
                    self._tasks = [ScheduledTask.model_validate(item) for item in raw.get("tasks", [])]
                    wished = raw.get("last_birthday_wished_year")
                    if wished is not None:
                        self._last_birthday_wished_year = int(wished)
                if self._memory_store is not None and hasattr(self._memory_store, "save_autonomous_state") and self._tasks:
                    self._save_tasks()
            except Exception as exc:
                _log.warning("Failed to load scheduled tasks: %s", exc)

    def _save_tasks(self) -> None:
        payload = {
            "last_birthday_wished_year": self._last_birthday_wished_year,
            "tasks": [t.model_dump(mode="json") for t in self._tasks],
        }
        if self._memory_store is not None and hasattr(self._memory_store, "save_autonomous_state"):
            try:
                self._memory_store.save_autonomous_state(payload)
            except Exception as exc:
                _log.warning("Failed to persist autonomous state to DB: %s", exc)
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        self._store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def add_task(
        self,
        title: str,
        delay_minutes: float = 10.0,
        command: str = "",
        kind: Literal["reminder", "alarm", "workflow", "birthday"] = "reminder",
        interval_minutes: int | None = None,
        run_at_utc: datetime | None = None,
        local_time_str: str = "",
    ) -> ScheduledTask:
        target_utc = run_at_utc or (datetime.now(timezone.utc) + timedelta(minutes=max(0.0, float(delay_minutes))))
        human_time = local_time_str or target_utc.astimezone().strftime("%I:%M %p").lstrip("0")
        task = ScheduledTask(
            title=title.strip() or ("ULTRON Alarm" if kind == "alarm" else "ULTRON Reminder"),
            command=command.strip(),
            kind=kind,
            run_at=target_utc,
            local_time_str=human_time,
            interval_minutes=interval_minutes,
        )
        with self._lock:
            self._tasks.append(task)
            self._save_tasks()
        return task

    def remove_task(self, task_id: str) -> bool:
        with self._lock:
            before = len(self._tasks)
            self._tasks = [t for t in self._tasks if t.id != task_id]
            if len(self._tasks) != before:
                self._save_tasks()
                return True
            return False

    def clear_tasks_by_keyword(self, keyword: str) -> int:
        needle = keyword.strip().lower()
        with self._lock:
            if not needle or needle == "all":
                removed = len(self._tasks)
                self._tasks.clear()
            else:
                kept = [t for t in self._tasks if needle not in t.title.lower()]
                removed = len(self._tasks) - len(kept)
                self._tasks = kept
            if removed > 0:
                self._save_tasks()
            return removed

    def list_tasks(self) -> list[ScheduledTask]:
        with self._lock:
            return list(self._tasks)

    def list_jobs(self) -> list[BackgroundJob]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:30]

    def get_alerts(self) -> list[HealthAlert]:
        with self._lock:
            return list(self._alerts)

    def submit_job(self, name: str, fn: Callable[[], str]) -> BackgroundJob:
        job = BackgroundJob(name=name, status="queued")
        with self._lock:
            self._jobs[job.id] = job

        def _runner() -> None:
            with self._lock:
                job.status = "running"
            try:
                result_text = str(fn() or "Completed")
                with self._lock:
                    job.status = "completed"
                    job.output = result_text[:2000]
                    job.finished_at = datetime.now(timezone.utc)
            except Exception as exc:
                with self._lock:
                    job.status = "failed"
                    job.output = str(exc)
                    job.finished_at = datetime.now(timezone.utc)

        threading.Thread(target=_runner, daemon=True, name=f"ultron-job-{job.id}").start()
        return job

    def check_birthday_midnight(self, now_local: datetime | None = None) -> str | None:
        """Wish admin Happy Birthday at exact 12:00 AM (00:00) local time on their birthday."""
        if self._birthday_provider is None:
            return None
        info = self._birthday_provider()
        if not info:
            return None
        mm_dd, _pretty, admin_name = info
        current = now_local or datetime.now()
        if current.strftime("%m-%d") != mm_dd:
            return None
        if current.hour != 0 or current.minute != 0:
            return None
        with self._lock:
            if self._last_birthday_wished_year == current.year:
                return None
            self._last_birthday_wished_year = current.year
            self._save_tasks()

        name = admin_name or "Shannu"
        wish = (
            f"Happy Birthday, {name}!! It is 12:00 AM sharp! "
            f"Wishing you an unforgettable year ahead, bro—every system and goal this year is yours to conquer!"
        )
        if self._on_notify is not None:
            self._on_notify("HAPPY BIRTHDAY!", wish, "birthday")
        if self._on_speak is not None:
            self._on_speak(wish)
        if self._memory_store is not None and self._on_execute_command is not None:
            try:
                profile = self._memory_store.get_profile()
                song = profile.preferences.get("birthday_song", "").strip()
                if song:
                    delay_s = self._birthday_song_delay

                    def _play_bday_song(s: str = song, wait_s: float = delay_s) -> str:
                        if wait_s > 0:
                            self._stop_event.wait(timeout=wait_s)
                        return str(self._on_execute_command(f"play {s} on yt music"))

                    self.submit_job("Birthday Celebration Song", _play_bday_song)
            except Exception:
                pass
        return wish

    def tick(self, now: datetime | None = None, check_health: bool = True, now_local: datetime | None = None) -> list[ScheduledTask]:
        """Process due alarms/reminders/birthday wishes, and host health checks."""
        current = now or datetime.now(timezone.utc)
        triggered: list[ScheduledTask] = []
        with self._lock:
            for task in self._tasks:
                if not task.enabled or task.completed:
                    continue
                if task.run_at <= current:
                    task.last_run_at = current
                    if task.interval_minutes and task.interval_minutes > 0:
                        task.run_at = current + timedelta(minutes=task.interval_minutes)
                        task.local_time_str = task.run_at.astimezone().strftime("%I:%M %p").lstrip("0")
                    else:
                        task.completed = True
                    triggered.append(task)
            if triggered:
                self._save_tasks()

        for task in triggered:
            if task.kind == "birthday":
                admin_name = "Shannu"
                if self._memory_store is not None:
                    try:
                        admin_name = self._memory_store.get_profile().operator_name or "Shannu"
                    except Exception:
                        pass
                wish = (
                    f"Happy Birthday, {admin_name}!! It's {task.local_time_str or '12:00 AM'}! "
                    "Wishing you an awesome, unstoppable year ahead, bro—dropping your birthday song now!"
                )
                if self._on_notify is not None:
                    self._on_notify("HAPPY BIRTHDAY!", wish, "birthday")
                if self._on_speak is not None:
                    self._on_speak(wish)
                if task.command and self._on_execute_command is not None:
                    delay_s = self._birthday_song_delay

                    def _run_bday(cmd: str = task.command, wait_s: float = delay_s) -> str:
                        if wait_s > 0:
                            self._stop_event.wait(timeout=wait_s)
                        return str(self._on_execute_command(cmd))

                    self.submit_job(f"Birthday: {task.title}", _run_bday)
                continue

            if task.command and self._on_execute_command is not None:
                self.submit_job(f"Scheduled: {task.title}", lambda cmd=task.command: str(self._on_execute_command(cmd)))
            spoken_alert = (
                f"Hey! Your alarm for {task.local_time_str} is going off: {task.title}."
                if task.kind == "alarm"
                else f"Quick reminder for you: {task.title}."
            )
            if self._on_notify is not None:
                self._on_notify(f"ULTRON {task.kind.title()}", task.title, task.kind)
            if self._on_speak is not None and task.kind in {"alarm", "reminder"}:
                self._on_speak(spoken_alert)

        self.check_birthday_midnight(now_local=now_local)

        if check_health:
            snap = get_system_snapshot()
            alerts = evaluate_health(snap)
            with self._lock:
                self._alerts = alerts
            for alert in alerts:
                last = self._last_alert_ts.get(alert.metric)
                if last is None or (current - last) >= timedelta(minutes=10):
                    self._last_alert_ts[alert.metric] = current
                    if self._on_notify is not None:
                        self._on_notify(
                            f"System Watchdog ({alert.severity.upper()})",
                            f"{alert.summary}. {alert.suggestion}",
                            "watchdog",
                        )

        return triggered

    def generate_daily_report(
        self,
        admin_name: str = "Shannu",
        activities: list[dict[str, Any]] | None = None,
        facts_count: int = 0,
    ) -> str:
        snap = get_system_snapshot()
        alerts = evaluate_health(snap)
        tasks = self.list_tasks()
        jobs = self.list_jobs()
        pending_count = sum(1 for t in tasks if t.enabled and not t.completed)
        completed_count = sum(1 for t in tasks if t.completed)
        recent_acts = [str(a.get("text", "")) for a in (activities or [])[:5]]

        lines = [
            f"DAILY INTELLIGENCE BRIEFING FOR {admin_name.upper()}",
            f"- Host: {snap.hostname} ({snap.os_name} {snap.os_release}) | Uptime: {snap.uptime_human}",
            f"- Compute: CPU {snap.cpu_percent:.1f}% ({snap.cpu_cores} cores) | RAM {snap.ram_used_gb}/{snap.ram_total_gb} GB ({snap.ram_percent:.1f}%)",
            f"- Storage: {snap.disk_free_gb} GB free of {snap.disk_total_gb} GB ({snap.disk_percent:.1f}% used)",
            f"- Power & Network: Battery {snap.battery_percent if snap.battery_percent is not None else 'AC'}% | Internet {'Connected' if snap.internet_connected else 'Offline'}",
            f"- Tasks & Memory: {pending_count} pending alarms/reminders | {completed_count} completed | {len(jobs)} tracked jobs | {facts_count} remembered facts",
            "- Health Diagnostics: " + ("; ".join(a.summary for a in alerts) if alerts else "All metrics nominal."),
        ]
        if recent_acts:
            lines.append("- Recent Activity: " + " | ".join(recent_acts))
        return "\n".join(lines)

    def _compute_sleep_interval(self) -> float:
        now_utc = datetime.now(timezone.utc)
        now_local = datetime.now()
        # High precision 0.5s cadence right before midnight for exact 12:00 AM birthday wish
        if now_local.hour == 23 and now_local.minute == 59 and now_local.second >= 45:
            return 0.5
        if now_local.hour == 0 and now_local.minute == 0 and now_local.second < 10:
            return 0.5
        with self._lock:
            for t in self._tasks:
                if t.enabled and not t.completed and (t.run_at - now_utc).total_seconds() <= 15.0:
                    return 0.5
        return 5.0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            counter = 0
            while not self._stop_event.wait(timeout=self._compute_sleep_interval()):
                try:
                    counter += 1
                    # Run heavy psutil disk/health check every 3rd loop (~15s), due alarms/birthday every loop
                    self.tick(check_health=(counter % 3 == 0))
                except Exception as exc:
                    _log.warning("Autonomous monitor tick error: %s", exc)

        self._thread = threading.Thread(target=_loop, daemon=True, name="ultron-autonomous-monitor")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
