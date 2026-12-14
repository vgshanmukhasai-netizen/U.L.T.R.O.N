"""Zero-config LAN UDP Direct Discovery Beacon for instant PC <-> iPhone 15 linking."""

from __future__ import annotations

import json
import logging
import socket
import threading
from typing import Any, Callable

_log = logging.getLogger("ultron.direct_link")

DISCOVER_MAGIC = b"ULTRON_DISCOVER_V1"


def _default_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = str(s.getsockname()[0] or "").strip()
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


class DirectDiscoveryBeacon:
    """Listens for UDP discovery probes so iPhone 15 connects directly to PC without manual setup."""

    def __init__(
        self,
        http_port: int = 8765,
        discovery_port: int = 8766,
        hostname_provider: Callable[[], str] | None = None,
        lan_ip_provider: Callable[[], str] | None = None,
    ) -> None:
        self.http_port = int(http_port)
        self.discovery_port = int(discovery_port)
        self._hostname_provider = hostname_provider or socket.gethostname
        self._lan_ip_provider = lan_ip_provider or _default_lan_ip
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._sock: socket.socket | None = None
        self._running = False
        self._lock = threading.RLock()

    def build_announcement_payload(self) -> dict[str, Any]:
        ip = str(self._lan_ip_provider() or "127.0.0.1").strip() or "127.0.0.1"
        hostname = str(self._hostname_provider() or "Windows PC").strip() or "Windows PC"
        return {
            "service": "ultron-direct",
            "protocol_version": 1,
            "hostname": hostname,
            "ip": ip,
            "port": self.http_port,
            "ws_path": "/ws/direct",
            "ws_url": f"ws://{ip}:{self.http_port}/ws/direct",
        }

    def start(self) -> bool:
        with self._lock:
            if self._running:
                return True
            self._stop_event.clear()
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.settimeout(0.5)
                sock.bind(("0.0.0.0", self.discovery_port))
                self._sock = sock
            except Exception as exc:
                _log.warning("Direct discovery beacon could not bind UDP port %s: %s", self.discovery_port, exc)
                self._sock = None
                self._running = False
                return False

            self._running = True
            self._thread = threading.Thread(
                target=self._serve_loop,
                daemon=True,
                name="ultron-direct-beacon",
            )
            self._thread.start()
            return True

    def _serve_loop(self) -> None:
        while not self._stop_event.is_set():
            sock = self._sock
            if sock is None:
                break
            try:
                data, addr = sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            except Exception:
                continue

            if DISCOVER_MAGIC in (data or b""):
                try:
                    reply = json.dumps(self.build_announcement_payload()).encode("utf-8")
                    sock.sendto(reply, addr)
                except Exception:
                    pass

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._running = False
            sock = self._sock
            self._sock = None
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def get_status(self, connected_peers: int = 0) -> dict[str, Any]:
        payload = self.build_announcement_payload()
        with self._lock:
            running = self._running
        return {
            "running": running,
            "discovery_port": self.discovery_port,
            "http_port": self.http_port,
            "ip": payload["ip"],
            "hostname": payload["hostname"],
            "ws_url": payload["ws_url"],
            "connected_peers": max(0, int(connected_peers)),
        }
