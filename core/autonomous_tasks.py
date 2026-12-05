"""Autonomous task scheduler, concurrent job runner, health watchdog, and daily reports."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import threading
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from core.system_intel import SystemSnapshot, get_system_snapshot

_log = logging.getLogger("ultron.autonomous")


class ScheduledTask(BaseModel):
    """Reminder or recurring automated workflow persisted on disk."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    title: str
    command: str = ""  # Optional ULTRON action/chat command to execute when due
    kind: Literal["reminder", "workflow"] = "reminder"
    run_at: datetime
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
    """Coordinates scheduled reminders, recurring workflows, concurrent background jobs, and watchdog checks."""

    def __init__(
        self,
        store_path: Path | None = None,
        on_notify: Callable[[str, str, str], None] | None = None,
        on_execute_command: Callable[[str], Any] | None = None,
        start_monitor: bool = False,
    ) -> None:
        self._store_path = store_path or (Path(__file__).resolve().parent.parent / "data" / "scheduled_tasks.json")
        self._on_notify = on_notify
        self._on_execute_command = on_execute_command
        self._lock = threading.RLock()
        self._tasks: list[ScheduledTask] = []
        self._jobs: dict[str, BackgroundJob] = {}
        self._alerts: list[HealthAlert] = []
        self._last_alert_ts: dict[str, datetime] = {}
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._load_tasks()
        if start_monitor:
            self.start()

    def _load_tasks(self) -> None:
        if not self._store_path.exists():
            return
        try:
            raw = json.loads(self._store_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                self._tasks = [ScheduledTask.model_validate(item) for item in raw]
        except Exception as exc:
            _log.warning("Failed to load scheduled tasks: %s", exc)

    def _save_tasks(self) -> None:
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [t.model_dump(mode="json") for t in self._tasks]
        self._store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def add_task(
        self,
        title: str,
        delay_minutes: float = 10.0,
        command: str = "",
        kind: Literal["reminder", "workflow"] = "reminder",
        interval_minutes: int | None = None,
    ) -> ScheduledTask:
        run_at = datetime.now(timezone.utc) + timedelta(minutes=max(0.0, float(delay_minutes)))
        task = ScheduledTask(
            title=title.strip() or "ULTRON Task",
            command=command.strip(),
            kind=kind,
            run_at=run_at,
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

    def tick(self, now: datetime | None = None, check_health: bool = True) -> list[ScheduledTask]:
        """Process all due tasks and run health watchdog check once."""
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
                    else:
                        task.completed = True
                    triggered.append(task)
            if triggered:
                self._save_tasks()

        for task in triggered:
            if task.command and self._on_execute_command is not None:
                self.submit_job(f"Scheduled: {task.title}", lambda cmd=task.command: str(self._on_execute_command(cmd)))
            if self._on_notify is not None:
                self._on_notify(
                    f"ULTRON {task.kind.title()}",
                    task.title,
                    "autonomous",
                )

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
            f"- Tasks & Memory: {pending_count} pending schedules | {completed_count} completed | {len(jobs)} tracked jobs | {facts_count} remembered facts",
            "- Health Diagnostics: " + ("; ".join(a.summary for a in alerts) if alerts else "All metrics nominal."),
        ]
        if recent_acts:
            lines.append("- Recent Activity: " + " | ".join(recent_acts))
        return "\n".join(lines)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.wait(timeout=15.0):
                try:
                    self.tick()
                except Exception as exc:
                    _log.warning("Autonomous monitor tick error: %s", exc)

        self._thread = threading.Thread(target=_loop, daemon=True, name="ultron-autonomous-monitor")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
