"""Live Windows hardware and OS telemetry collector for ULTRON."""

from pathlib import Path
import platform
import shutil
import socket
import subprocess
import time

import psutil
from pydantic import BaseModel

_BYTES_PER_GB = 1024 ** 3
_BYTES_PER_MB = 1024 ** 2

_probe_cache: dict[str, object] = {
    "net_ts": 0.0,
    "internet": False,
    "gpu_ts": 0.0,
    "gpu_percent": None,
    "gpu_name": None,
}


class SystemSnapshot(BaseModel):
    """Point-in-time host telemetry snapshot."""

    os_name: str
    os_release: str
    hostname: str
    cpu_percent: float
    cpu_cores: int
    ram_percent: float
    ram_used_gb: float
    ram_total_gb: float
    disk_percent: float
    disk_free_gb: float
    disk_total_gb: float
    battery_percent: float | None = None
    battery_plugged: bool | None = None
    uptime_seconds: int
    uptime_human: str
    network_online: bool = False
    internet_connected: bool = False
    net_sent_mb: float = 0.0
    net_recv_mb: float = 0.0
    gpu_percent: float | None = None
    gpu_name: str | None = None


def _format_uptime(seconds: int) -> str:
    days, rem = divmod(max(0, seconds), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def _resolve_disk_usage(preferred_path: str) -> psutil._common.sdiskusage:
    candidates = [preferred_path, "C:\\", "/"]
    for candidate in candidates:
        try:
            if Path(candidate).exists():
                return psutil.disk_usage(candidate)
        except OSError:
            continue
    return psutil.disk_usage("/")


def _check_internet_cached() -> bool:
    now = time.monotonic()
    if (now - float(_probe_cache["net_ts"])) < 30.0:
        return bool(_probe_cache["internet"])
    connected = False
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=0.35):
            connected = True
    except OSError:
        connected = False
    _probe_cache["net_ts"] = now
    _probe_cache["internet"] = connected
    return connected


def _probe_gpu_cached() -> tuple[float | None, str | None]:
    now = time.monotonic()
    if (now - float(_probe_cache["gpu_ts"])) < 30.0:
        return _probe_cache["gpu_percent"], _probe_cache["gpu_name"]  # type: ignore[return-value]

    gpu_percent: float | None = None
    gpu_name: str | None = None
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            out = subprocess.check_output(
                [exe, "--query-gpu=utilization.gpu,name", "--format=csv,noheader,nounits"],
                timeout=1.0,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).strip()
            if out:
                first_line = out.splitlines()[0]
                parts = [p.strip() for p in first_line.split(",", 1)]
                if len(parts) == 2:
                    gpu_percent = round(float(parts[0]), 1)
                    gpu_name = parts[1]
        except Exception:
            gpu_percent = None
            gpu_name = None

    _probe_cache["gpu_ts"] = now
    _probe_cache["gpu_percent"] = gpu_percent
    _probe_cache["gpu_name"] = gpu_name
    return gpu_percent, gpu_name


def get_system_snapshot(disk_path: str = "D:\\") -> SystemSnapshot:
    """Collect live CPU, RAM, disk, battery, network, GPU, and OS uptime metrics."""
    cpu_percent = float(psutil.cpu_percent(interval=None))
    cpu_cores = psutil.cpu_count(logical=True) or 1

    memory = psutil.virtual_memory()
    disk = _resolve_disk_usage(disk_path)

    battery_percent: float | None = None
    battery_plugged: bool | None = None
    try:
        battery = psutil.sensors_battery()
        if battery is not None:
            battery_percent = round(float(battery.percent), 1)
            battery_plugged = bool(battery.power_plugged)
    except Exception:
        battery_percent = None
        battery_plugged = None

    network_online = False
    try:
        stats = psutil.net_if_stats()
        network_online = any(
            st.isup and not name.lower().startswith("loopback")
            for name, st in stats.items()
        )
    except Exception:
        network_online = False

    net_sent_mb = 0.0
    net_recv_mb = 0.0
    try:
        io = psutil.net_io_counters()
        if io is not None:
            net_sent_mb = round(io.bytes_sent / _BYTES_PER_MB, 1)
            net_recv_mb = round(io.bytes_recv / _BYTES_PER_MB, 1)
    except Exception:
        pass

    internet_connected = _check_internet_cached() if network_online else False
    gpu_percent, gpu_name = _probe_gpu_cached()
    uptime_seconds = max(0, int(time.time() - psutil.boot_time()))

    return SystemSnapshot(
        os_name=platform.system(),
        os_release=platform.release(),
        hostname=socket.gethostname(),
        cpu_percent=round(cpu_percent, 1),
        cpu_cores=cpu_cores,
        ram_percent=round(float(memory.percent), 1),
        ram_used_gb=round(memory.used / _BYTES_PER_GB, 2),
        ram_total_gb=round(memory.total / _BYTES_PER_GB, 2),
        disk_percent=round(float(disk.percent), 1),
        disk_free_gb=round(disk.free / _BYTES_PER_GB, 2),
        disk_total_gb=round(disk.total / _BYTES_PER_GB, 2),
        battery_percent=battery_percent,
        battery_plugged=battery_plugged,
        uptime_seconds=uptime_seconds,
        uptime_human=_format_uptime(uptime_seconds),
        network_online=network_online,
        internet_connected=internet_connected,
        net_sent_mb=net_sent_mb,
        net_recv_mb=net_recv_mb,
        gpu_percent=gpu_percent,
        gpu_name=gpu_name,
    )


def format_telemetry_context(snapshot: SystemSnapshot) -> str:
    """Return a concise single-paragraph system summary for LLM context injection."""
    battery_info = (
        f"Battery: {snapshot.battery_percent}% ({'AC' if snapshot.battery_plugged else 'Battery'})"
        if snapshot.battery_percent is not None
        else "Power: AC/Desktop"
    )
    return (
        f"Host {snapshot.hostname} ({snapshot.os_name} {snapshot.os_release}) | "
        f"CPU: {snapshot.cpu_percent}% ({snapshot.cpu_cores} logical cores) | "
        f"RAM: {snapshot.ram_used_gb}/{snapshot.ram_total_gb} GB ({snapshot.ram_percent}%) | "
        f"Disk: {snapshot.disk_free_gb}/{snapshot.disk_total_gb} GB free ({snapshot.disk_percent}% used) | "
        f"Network: {'Online' if snapshot.network_online else 'Offline'} "
        f"(Internet: {'Connected' if snapshot.internet_connected else 'Disconnected'}) | "
        f"{battery_info} | Uptime: {snapshot.uptime_human}."
    )
