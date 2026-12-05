"""Multi-system remote node manager for controlling networked PCs via ULTRON HTTP API or SSH."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import subprocess
from threading import RLock
from typing import Any, Literal

import httpx
from pydantic import BaseModel

_log = logging.getLogger("ultron.nodes")
_NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class RemoteNode(BaseModel):
    """Registered peer computer system controllable by ULTRON."""

    name: str
    host: str
    port: int = 8765
    protocol: Literal["ultron_http", "ssh"] = "ultron_http"
    username: str = ""
    description: str = ""


class RemoteNodeManager:
    """Manages multi-PC registration, reachability checks, and remote command dispatch."""

    def __init__(self, store_path: Path | None = None) -> None:
        self._store_path = store_path or (Path(__file__).resolve().parent.parent / "data" / "remote_nodes.json")
        self._lock = RLock()
        self._nodes: dict[str, RemoteNode] = {}
        self._load()

    def _load(self) -> None:
        if not self._store_path.exists():
            return
        try:
            raw = json.loads(self._store_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for item in raw:
                    node = RemoteNode.model_validate(item)
                    self._nodes[node.name.lower()] = node
        except Exception as exc:
            _log.warning("Could not load remote nodes: %s", exc)

    def _save(self) -> None:
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [n.model_dump(mode="json") for n in self._nodes.values()]
        self._store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def add_node(self, node: RemoteNode) -> RemoteNode:
        with self._lock:
            self._nodes[node.name.strip().lower()] = node
            self._save()
            return node

    def remove_node(self, name: str) -> bool:
        with self._lock:
            removed = self._nodes.pop(name.strip().lower(), None)
            if removed is not None:
                self._save()
                return True
            return False

    def list_nodes(self) -> list[RemoteNode]:
        with self._lock:
            return list(self._nodes.values())

    def get_node(self, name: str) -> RemoteNode | None:
        with self._lock:
            return self._nodes.get(name.strip().lower())

    def ping_node(self, name: str, timeout: float = 2.5) -> dict[str, Any]:
        node = self.get_node(name)
        if node is None:
            return {"online": False, "error": f"Unknown remote node '{name}'"}
        if node.protocol == "ultron_http":
            url = f"http://{node.host}:{node.port}/api/status"
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.get(url)
                    resp.raise_for_status()
                return {"online": True, "node": node.name, "protocol": "ultron_http", "status": resp.json()}
            except Exception as exc:
                return {"online": False, "node": node.name, "error": str(exc)}
        # SSH reachability test
        target = f"{node.username}@{node.host}" if node.username else node.host
        try:
            proc = subprocess.run(
                ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={int(max(1, timeout))}", "-p", str(node.port), target, "echo", "ULTRON_OK"],
                capture_output=True,
                text=True,
                timeout=timeout + 2,
                creationflags=_NO_WINDOW_FLAGS,
            )
            return {"online": proc.returncode == 0, "node": node.name, "output": (proc.stdout or proc.stderr).strip()}
        except Exception as exc:
            return {"online": False, "node": node.name, "error": str(exc)}

    def execute_on_node(
        self,
        name: str,
        command: str,
        action: str = "run_powershell",
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        node = self.get_node(name)
        if node is None:
            return {"success": False, "message": f"Remote node '{name}' is not registered."}

        if node.protocol == "ultron_http":
            url = f"http://{node.host}:{node.port}/api/automation/execute"
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, json={"action": action, "target": command})
                    resp.raise_for_status()
                    data = resp.json()
                    return {
                        "success": bool(data.get("success", True)),
                        "node": node.name,
                        "message": str(data.get("message", "Executed remotely")),
                        "data": data,
                    }
            except Exception as exc:
                return {"success": False, "node": node.name, "message": f"Remote ULTRON call failed: {exc}"}

        target = f"{node.username}@{node.host}" if node.username else node.host
        try:
            proc = subprocess.run(
                ["ssh", "-o", "BatchMode=yes", "-p", str(node.port), target, command],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=_NO_WINDOW_FLAGS,
            )
            output = (proc.stdout or proc.stderr or "(completed remotely)").strip()
            return {"success": proc.returncode == 0, "node": node.name, "message": output[:2500]}
        except Exception as exc:
            return {"success": False, "node": node.name, "message": f"SSH execution failed: {exc}"}
