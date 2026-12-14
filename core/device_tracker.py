"""Bidirectional device tracking engine for Windows Laptop <-> iPhone 15 in ULTRON OS."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import platform
import socket
import subprocess
import threading
import urllib.request
import uuid
from typing import Any

import psutil

_log = logging.getLogger("ultron.device_tracker")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    r = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a))), 2)


def _detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.25)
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


def _detect_wifi_ssid() -> str:
    if os.name != "nt":
        return ""
    try:
        out = subprocess.check_output(
            ["netsh", "wlan", "show", "interfaces"],
            text=True,
            timeout=1.5,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for line in out.splitlines():
            if "SSID" in line and "BSSID" not in line and ":" in line:
                ssid = line.split(":", 1)[1].strip()
                if ssid:
                    return ssid
    except Exception:
        pass
    return ""


def _probe_windows_geolocation() -> tuple[float, float, float | None, str] | None:
    if os.name != "nt":
        return None
    ps_script = (
        "Add-Type -AssemblyName System.Device; "
        "$w = New-Object System.Device.Location.GeoCoordinateWatcher([System.Device.Location.GeoPositionAccuracy]::Default); "
        "$w.TryStart($false, [TimeSpan]::FromMilliseconds(1800)) | Out-Null; "
        "$c = $w.Position.Location; "
        "if (-not $c.IsUnknown) { "
        "Write-Output ($c.Latitude.ToString([System.Globalization.CultureInfo]::InvariantCulture) + ',' + "
        "$c.Longitude.ToString([System.Globalization.CultureInfo]::InvariantCulture) + ',' + "
        "$c.HorizontalAccuracy.ToString([System.Globalization.CultureInfo]::InvariantCulture)) } "
        "$w.Stop()"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            text=True,
            timeout=3.5,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).strip()
        if "," in out:
            parts = out.split(",")
            lat = float(parts[0])
            lon = float(parts[1])
            acc = float(parts[2]) if len(parts) > 2 and parts[2] not in {"NaN", ""} else None
            if math.isfinite(lat) and math.isfinite(lon):
                return lat, lon, acc, "Windows Location Service"
    except Exception:
        pass
    return None


def _probe_ip_geolocation() -> dict[str, Any] | None:
    try:
        req = urllib.request.Request(
            "https://ipwho.is/",
            headers={"User-Agent": "ULTRON-OS/7.0"},
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not data.get("success", True):
            return None
        lat = data.get("latitude")
        lon = data.get("longitude")
        if lat is None or lon is None:
            return None
        city = str(data.get("city") or "").strip()
        region = str(data.get("region") or "").strip()
        country = str(data.get("country") or "").strip()
        addr = ", ".join(p for p in (city, region, country) if p)
        return {
            "lat": float(lat),
            "lon": float(lon),
            "accuracy_m": 2500.0,
            "address": addr or "Approximate Network Location",
            "source": "IP Geolocation",
        }
    except Exception:
        return None


class DeviceTracker:
    """Maintains persistent device telemetry, GPS coordinates, trail history, and locator commands."""

    def __init__(self, storage_path: Path, allow_network_geo: bool = True) -> None:
        self._storage_path = storage_path
        self._storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._allow_network_geo = bool(allow_network_geo)
        self._lock = threading.RLock()
        self._devices: dict[str, dict[str, Any]] = {}
        self._trails: dict[str, list[dict[str, Any]]] = {}
        self._commands: list[dict[str, Any]] = []
        self._last_geo_probe_at = 0.0
        self._load()
        self._ensure_laptop_record()

    def _load(self) -> None:
        if not self._storage_path.exists():
            return
        try:
            raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                if isinstance(raw.get("devices"), dict):
                    self._devices = raw["devices"]
                if isinstance(raw.get("trails"), dict):
                    self._trails = raw["trails"]
                if isinstance(raw.get("commands"), list):
                    self._commands = raw["commands"]
        except Exception as exc:
            _log.warning("Failed to load device_tracker storage: %s", exc)

    def _save(self) -> None:
        try:
            payload = {
                "devices": self._devices,
                "trails": self._trails,
                "commands": self._commands[-50:],
                "updated_at": _utc_now_iso(),
            }
            self._storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as exc:
            _log.warning("Failed to save device_tracker storage: %s", exc)

    def _ensure_laptop_record(self) -> None:
        with self._lock:
            if "windows-laptop" not in self._devices:
                self._devices["windows-laptop"] = {
                    "device_id": "windows-laptop",
                    "name": f"{socket.gethostname()} (ULTRON PC)",
                    "platform": "windows",
                    "lat": None,
                    "lon": None,
                    "accuracy_m": None,
                    "address": "Local Workstation",
                    "location_source": "local",
                    "battery_percent": None,
                    "is_charging": None,
                    "cpu_percent": 0.0,
                    "ram_percent": 0.0,
                    "local_ip": _detect_local_ip(),
                    "network_name": (_detect_wifi_ssid() if self._allow_network_geo else "") or "LAN",
                    "active_window": "",
                    "status": "online",
                    "last_seen": _utc_now_iso(),
                }
                self._save()

    def _append_trail_point(
        self,
        device_id: str,
        lat: float | None,
        lon: float | None,
        address: str = "",
        source: str = "",
    ) -> None:
        if lat is None or lon is None:
            return
        trail = self._trails.setdefault(device_id, [])
        if trail:
            last = trail[-1]
            if (
                last.get("lat") is not None
                and last.get("lon") is not None
                and haversine_meters(float(last["lat"]), float(last["lon"]), float(lat), float(lon)) < 15.0
                and last.get("address") == address
            ):
                last["timestamp"] = _utc_now_iso()
                return
        trail.append(
            {
                "lat": float(lat),
                "lon": float(lon),
                "address": address,
                "source": source,
                "timestamp": _utc_now_iso(),
            }
        )
        if len(trail) > 40:
            self._trails[device_id] = trail[-40:]

    def refresh_laptop_status(self, active_window: str = "", force_geo: bool = False) -> dict[str, Any]:
        with self._lock:
            self._ensure_laptop_record()
            rec = dict(self._devices["windows-laptop"])

            batt = None
            try:
                batt = psutil.sensors_battery()
            except Exception:
                batt = None

            cpu_pct = 0.0
            ram_pct = 0.0
            try:
                cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
                ram_pct = round(float(psutil.virtual_memory().percent), 1)
            except Exception:
                pass

            ssid = _detect_wifi_ssid() if self._allow_network_geo else ""
            now_mono = datetime.now(timezone.utc).timestamp()
            should_probe_geo = self._allow_network_geo and (
                force_geo or rec.get("lat") is None or (now_mono - self._last_geo_probe_at) > 300.0
            )
            if should_probe_geo:
                self._last_geo_probe_at = now_mono
                win_geo = _probe_windows_geolocation()
                if win_geo is not None:
                    lat, lon, acc, src = win_geo
                    rec["lat"] = lat
                    rec["lon"] = lon
                    rec["accuracy_m"] = acc
                    rec["location_source"] = src
                    if not rec.get("address") or rec.get("address") == "Local Workstation":
                        rec["address"] = f"Windows GPS ({lat:.4f}, {lon:.4f})"
                else:
                    ip_geo = _probe_ip_geolocation()
                    if ip_geo is not None:
                        rec["lat"] = ip_geo["lat"]
                        rec["lon"] = ip_geo["lon"]
                        rec["accuracy_m"] = ip_geo["accuracy_m"]
                        rec["address"] = ip_geo["address"]
                        rec["location_source"] = ip_geo["source"]

            rec.update(
                {
                    "device_id": "windows-laptop",
                    "name": f"{socket.gethostname()} (ULTRON PC)",
                    "platform": f"windows ({platform.release()})",
                    "battery_percent": int(round(batt.percent)) if batt is not None else rec.get("battery_percent"),
                    "is_charging": bool(batt.power_plugged) if batt is not None else rec.get("is_charging"),
                    "cpu_percent": cpu_pct,
                    "ram_percent": ram_pct,
                    "local_ip": _detect_local_ip(),
                    "network_name": ssid or rec.get("network_name") or "LAN",
                    "active_window": active_window or rec.get("active_window") or "",
                    "status": "online",
                    "last_seen": _utc_now_iso(),
                }
            )
            self._devices["windows-laptop"] = rec
            self._append_trail_point(
                "windows-laptop",
                rec.get("lat"),
                rec.get("lon"),
                str(rec.get("address") or ""),
                str(rec.get("location_source") or "laptop"),
            )
            self._save()
            return dict(rec)

    def _compute_distance(self, dev_a: dict[str, Any] | None, dev_b: dict[str, Any] | None) -> float | None:
        if not dev_a or not dev_b:
            return None
        lat1, lon1 = dev_a.get("lat"), dev_a.get("lon")
        lat2, lon2 = dev_b.get("lat"), dev_b.get("lon")
        if lat1 is None or lon1 is None or lat2 is None or lon2 is None:
            return None
        return haversine_meters(float(lat1), float(lon1), float(lat2), float(lon2))

    def checkin_device(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            device_id = str(payload.get("device_id") or "iphone-15-shannu").strip() or "iphone-15-shannu"
            existing = dict(self._devices.get(device_id, {}))

            lat = payload.get("lat")
            lon = payload.get("lon")
            accuracy = payload.get("accuracy_m")
            address = str(payload.get("address") or "").strip()

            rec = {
                "device_id": device_id,
                "name": str(payload.get("name") or existing.get("name") or "Shannu's iPhone 15").strip(),
                "platform": str(payload.get("platform") or existing.get("platform") or "ios").strip(),
                "lat": float(lat) if lat is not None else existing.get("lat"),
                "lon": float(lon) if lon is not None else existing.get("lon"),
                "accuracy_m": float(accuracy) if accuracy is not None else existing.get("accuracy_m"),
                "address": address or existing.get("address") or "Location pending",
                "location_source": str(payload.get("location_source") or ("CoreLocation GPS" if lat is not None else existing.get("location_source") or "checkin")),
                "battery_percent": payload.get("battery_percent") if payload.get("battery_percent") is not None else existing.get("battery_percent"),
                "is_charging": payload.get("is_charging") if payload.get("is_charging") is not None else existing.get("is_charging"),
                "network_name": str(payload.get("network_name") or existing.get("network_name") or "Wi-Fi / 5G").strip(),
                "local_ip": str(payload.get("local_ip") or existing.get("local_ip") or "").strip(),
                "status": str(payload.get("status") or "online").strip(),
                "last_seen": _utc_now_iso(),
            }
            self._devices[device_id] = rec
            self._append_trail_point(
                device_id,
                rec.get("lat"),
                rec.get("lon"),
                str(rec.get("address") or ""),
                str(rec.get("location_source") or "ios"),
            )

            laptop = self.refresh_laptop_status()
            distance = self._compute_distance(laptop, rec)
            pending = self.get_pending_commands(device_id)
            self._save()
            return {
                "ok": True,
                "device": dict(rec),
                "laptop": laptop,
                "distance_meters": distance,
                "pending_commands": pending,
            }

    def queue_command(self, target_device_id: str, action: str, message: str = "") -> dict[str, Any]:
        with self._lock:
            cmd = {
                "id": uuid.uuid4().hex[:10],
                "target_device_id": target_device_id,
                "action": action,
                "message": message.strip() or f"ULTRON locator {action} triggered",
                "status": "pending",
                "created_at": _utc_now_iso(),
            }
            self._commands.append(cmd)
            if len(self._commands) > 50:
                self._commands = self._commands[-50:]
            self._save()
            return dict(cmd)

    def get_pending_commands(self, device_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                dict(c)
                for c in self._commands
                if c.get("target_device_id") == device_id and c.get("status") == "pending"
            ]

    def ack_command(self, command_id: str) -> bool:
        with self._lock:
            for cmd in self._commands:
                if cmd.get("id") == command_id:
                    cmd["status"] = "acked"
                    cmd["acked_at"] = _utc_now_iso()
                    self._save()
                    return True
            return False

    def get_primary_mobile(self) -> dict[str, Any] | None:
        with self._lock:
            mobiles = [
                dict(d)
                for did, d in self._devices.items()
                if did != "windows-laptop"
            ]
            if not mobiles:
                return None
            mobiles.sort(key=lambda d: str(d.get("last_seen") or ""), reverse=True)
            return mobiles[0]

    def get_registry(self, refresh_laptop: bool = False, active_window: str = "") -> dict[str, Any]:
        with self._lock:
            if refresh_laptop:
                laptop = self.refresh_laptop_status(active_window=active_window, force_geo=True)
            else:
                self._ensure_laptop_record()
                laptop = dict(self._devices["windows-laptop"])

            primary_mobile = self.get_primary_mobile()
            distance = self._compute_distance(laptop, primary_mobile)
            devices_list = [laptop] + sorted(
                (dict(d) for did, d in self._devices.items() if did != "windows-laptop"),
                key=lambda d: str(d.get("last_seen") or ""),
                reverse=True,
            )
            return {
                "laptop": laptop,
                "primary_mobile": primary_mobile,
                "devices": devices_list,
                "trails": {k: list(v[-15:]) for k, v in self._trails.items()},
                "pending_commands": [dict(c) for c in self._commands if c.get("status") == "pending"],
                "distance_meters": distance,
                "updated_at": _utc_now_iso(),
            }

    def get_summary(self) -> dict[str, Any]:
        """Lightweight summary for telemetry heartbeats without copying movement trails."""
        with self._lock:
            self._ensure_laptop_record()
            laptop = self._devices["windows-laptop"]
            mobile = self.get_primary_mobile()
            return {
                "laptop_name": laptop.get("name"),
                "laptop_ip": laptop.get("local_ip"),
                "mobile_linked": mobile is not None,
                "mobile_name": mobile.get("name") if mobile else None,
                "distance_meters": self._compute_distance(laptop, mobile),
                "pending_commands_count": sum(1 for c in self._commands if c.get("status") == "pending"),
            }

    def format_tracking_reply(self, target: str = "iphone") -> str:
        reg = self.get_registry(refresh_laptop=False)
        laptop = reg["laptop"]
        mobile = reg["primary_mobile"]
        dist = reg.get("distance_meters")

        def _fmt_dist(m: float | None) -> str:
            if m is None:
                return ""
            if m < 1000:
                return f" (~{int(round(m))} meters from your laptop)"
            return f" (~{m / 1000.0:.2f} km from your laptop)"

        if target == "laptop":
            addr = laptop.get("address") or "Local Workstation"
            batt = f"{laptop['battery_percent']}%" if laptop.get("battery_percent") is not None else "unknown battery"
            net = laptop.get("network_name") or "LAN"
            return (
                f"Your Windows laptop ({laptop.get('name')}) is online at {addr} "
                f"on {net} ({laptop.get('local_ip')}), battery {batt}{_fmt_dist(dist)}."
            )

        if not mobile:
            return (
                "No iPhone check-in has arrived yet, Shannu. Open U.L.T.R.O.N on your iPhone 15 "
                "and tap Track -> Sync Now to link live GPS tracking."
            )

        addr = mobile.get("address") or "Location available"
        coords = (
            f" ({mobile['lat']:.4f}, {mobile['lon']:.4f})"
            if mobile.get("lat") is not None and mobile.get("lon") is not None
            else ""
        )
        batt = f", battery {mobile['battery_percent']}%" if mobile.get("battery_percent") is not None else ""
        return (
            f"Your {mobile.get('name')} was last tracked at {addr}{coords}{_fmt_dist(dist)}{batt}."
        )
