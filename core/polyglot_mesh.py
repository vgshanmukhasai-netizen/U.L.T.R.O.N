"""Polyglot Architecture Mesh orchestrating ULTRON's 7-language stack.

Languages:
- Rust:       Speed, memory safety -> core security gate & integrity auditor
- C++:        High performance     -> robotics 2-DOF IK, PID, 1D Kalman DSP
- TypeScript: Modern app dev       -> typed dashboard & UI client
- Go:         Concurrency & net    -> concurrent device discovery & port probes
- Swift:      Apple integration    -> native iPhone 15 companion app
- C#:         Windows integration  -> native Win32 desktop control binary
- Python:     AI ecosystem         -> LLM orchestration, agents & cognition
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import math
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import time
from typing import Any

_CSC_PATH = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")


def _count_files(directory: Path, suffixes: tuple[str, ...]) -> int:
    if not directory.exists():
        return 0
    total = 0
    try:
        for p in directory.rglob("*"):
            if p.is_file() and p.suffix.lower() in suffixes:
                total += 1
    except Exception:
        return 0
    return total


class PolyglotMeshEngine:
    """Manages toolchain checks, native compilation, and hybrid execution across 7 languages."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = Path(project_root)
        self.native_dir = self.project_root / "native"

    def _binary_paths(self) -> dict[str, Path]:
        return {
            "rust": self.native_dir / "rust_security" / "target" / "release" / "ultron_security.exe",
            "cpp": self.native_dir / "cpp_realtime" / "ultron_realtime.exe",
            "go": self.native_dir / "go_device_hub" / "ultron_device_hub.exe",
            "csharp": self.native_dir / "csharp_wincontrol" / "ultron_wincontrol.exe",
        }

    def _toolchain_paths(self) -> dict[str, str | None]:
        return {
            "rust": shutil.which("cargo"),
            "cpp": shutil.which("g++") or shutil.which("clang++"),
            "typescript": shutil.which("npm"),
            "go": shutil.which("go"),
            "swift": shutil.which("swift"),
            "csharp": str(_CSC_PATH) if _CSC_PATH.exists() else shutil.which("dotnet"),
            "python": shutil.which("python"),
        }

    def _run_native_json(self, lang_id: str, args: list[str], timeout: float = 5.0) -> dict[str, Any] | None:
        binary = self._binary_paths().get(lang_id)
        if binary is None or not binary.exists():
            return None
        try:
            proc = subprocess.run(
                [str(binary)] + args,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode != 0:
                return None
            out = (proc.stdout or "").strip()
            if not out:
                return None
            parsed = json.loads(out)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def get_status(self) -> dict[str, Any]:
        bins = self._binary_paths()
        tools = self._toolchain_paths()

        ui_src = self.project_root / "ui" / "src"
        ui_dist = self.project_root / "ui" / "dist"
        ios_dir = self.project_root / "ios"

        languages: list[dict[str, Any]] = [
            {
                "id": "rust",
                "name": "Rust",
                "strength": "Speed & memory safety",
                "application": "Core security gate, command auditor & file integrity",
                "source_path": "native/rust_security/src/main.rs",
                "toolchain_installed": bool(tools["rust"]),
                "binary_compiled": bins["rust"].exists(),
                "binary_path": str(bins["rust"]) if bins["rust"].exists() else "",
                "status": "native_binary" if bins["rust"].exists() else "source_bridge",
                "files_count": _count_files(self.native_dir / "rust_security", (".rs", ".toml")),
                "can_build": True,
            },
            {
                "id": "cpp",
                "name": "C++",
                "strength": "High performance & real-time DSP",
                "application": "Robotics 2-DOF IK, PID loops & 1D Kalman filter",
                "source_path": "native/cpp_realtime/src/main.cpp",
                "toolchain_installed": bool(tools["cpp"]),
                "binary_compiled": bins["cpp"].exists(),
                "binary_path": str(bins["cpp"]) if bins["cpp"].exists() else "",
                "status": "native_binary" if bins["cpp"].exists() else "source_bridge",
                "files_count": _count_files(self.native_dir / "cpp_realtime", (".cpp", ".hpp", ".h", ".txt")),
                "can_build": True,
            },
            {
                "id": "typescript",
                "name": "TypeScript",
                "strength": "Modern typed application dev",
                "application": "Dashboard UI, typed polyglot client & interfaces",
                "source_path": "ui/src/pages/PolyglotMeshPage.tsx",
                "toolchain_installed": bool(tools["typescript"]),
                "binary_compiled": ui_dist.exists(),
                "binary_path": str(ui_dist) if ui_dist.exists() else "",
                "status": "live_runtime" if ui_dist.exists() else "source_ready",
                "files_count": _count_files(ui_src, (".ts", ".tsx")),
                "can_build": False,
            },
            {
                "id": "go",
                "name": "Go",
                "strength": "Concurrency & networking",
                "application": "Concurrent device discovery & port health probes",
                "source_path": "native/go_device_hub/main.go",
                "toolchain_installed": bool(tools["go"]),
                "binary_compiled": bins["go"].exists(),
                "binary_path": str(bins["go"]) if bins["go"].exists() else "",
                "status": "native_binary" if bins["go"].exists() else "source_bridge",
                "files_count": _count_files(self.native_dir / "go_device_hub", (".go", ".mod")),
                "can_build": True,
            },
            {
                "id": "swift",
                "name": "Swift",
                "strength": "Native Apple integration",
                "application": "iPhone 15 companion app, Live Activities & haptics",
                "source_path": "ios/project.yml",
                "toolchain_installed": bool(tools["swift"]),
                "binary_compiled": False,
                "binary_path": "",
                "status": "ios_ci_ready" if (ios_dir / "project.yml").exists() else "source_ready",
                "files_count": _count_files(ios_dir, (".swift", ".yml")),
                "can_build": False,
            },
            {
                "id": "csharp",
                "name": "C#",
                "strength": "Native Windows integration",
                "application": "Win32 window control, visible apps & process telemetry",
                "source_path": "native/csharp_wincontrol/Program.cs",
                "toolchain_installed": bool(tools["csharp"]),
                "binary_compiled": bins["csharp"].exists(),
                "binary_path": str(bins["csharp"]) if bins["csharp"].exists() else "",
                "status": "native_binary" if bins["csharp"].exists() else "source_bridge",
                "files_count": _count_files(self.native_dir / "csharp_wincontrol", (".cs", ".csproj")),
                "can_build": True,
            },
            {
                "id": "python",
                "name": "Python",
                "strength": "AI ecosystem & automation",
                "application": "LLM brain, agents, cognition, voice & mesh orchestrator",
                "source_path": "core/polyglot_mesh.py",
                "toolchain_installed": True,
                "binary_compiled": True,
                "binary_path": "",
                "status": "live_runtime",
                "files_count": _count_files(self.project_root / "core", (".py",)),
                "can_build": False,
            },
        ]

        compiled_binaries = sum(1 for item in languages if item["id"] in bins and item["binary_compiled"])
        native_ready = sum(1 for item in languages if item["status"] in {"native_binary", "live_runtime"})
        bridge_ready = sum(1 for item in languages if item["status"] == "source_bridge")

        return {
            "languages": languages,
            "summary": {
                "total": len(languages),
                "native_ready": native_ready,
                "bridge_ready": bridge_ready,
                "compiled_binaries": compiled_binaries,
            },
        }

    def build_service(self, lang_id: str) -> dict[str, Any]:
        key = (lang_id or "").strip().lower()
        bins = self._binary_paths()
        if key not in bins:
            return {"ok": False, "language": key, "error": f"'{key}' is not a compilable native binary target."}

        try:
            if key == "csharp":
                src = self.native_dir / "csharp_wincontrol" / "Program.cs"
                out = bins["csharp"]
                if _CSC_PATH.exists():
                    cmd = [str(_CSC_PATH), "/nologo", "/optimize+", f"/out:{out}", str(src)]
                elif shutil.which("dotnet"):
                    cmd = ["dotnet", "build", str(self.native_dir / "csharp_wincontrol"), "-c", "Release"]
                else:
                    return {"ok": False, "language": key, "error": "Neither csc.exe nor dotnet SDK is installed."}
                cwd = self.native_dir / "csharp_wincontrol"
            elif key == "rust":
                if not shutil.which("cargo"):
                    return {"ok": False, "language": key, "error": "Rust toolchain (cargo) is not installed on this machine."}
                cmd = ["cargo", "build", "--release"]
                cwd = self.native_dir / "rust_security"
            elif key == "cpp":
                compiler = shutil.which("g++") or shutil.which("clang++")
                if not compiler:
                    return {"ok": False, "language": key, "error": "No C++ compiler (g++/clang++) found."}
                src = self.native_dir / "cpp_realtime" / "src" / "main.cpp"
                out = bins["cpp"]
                cmd = [compiler, "-O2", "-std=c++17", str(src), "-o", str(out)]
                cwd = self.native_dir / "cpp_realtime"
            else:  # go
                if not shutil.which("go"):
                    return {"ok": False, "language": key, "error": "Go toolchain is not installed on this machine."}
                out = bins["go"]
                cmd = ["go", "build", "-o", str(out), "."]
                cwd = self.native_dir / "go_device_hub"

            proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=60, check=False)
            ok = proc.returncode == 0 and bins[key].exists()
            return {
                "ok": ok,
                "language": key,
                "binary_path": str(bins[key]) if bins[key].exists() else "",
                "stdout": (proc.stdout or "").strip()[:1000],
                "stderr": (proc.stderr or "").strip()[:1000],
                "error": "" if ok else ((proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()[:500]),
            }
        except Exception as exc:
            return {"ok": False, "language": key, "binary_path": "", "stdout": "", "stderr": "", "error": str(exc)}

    # ------------------------------------------------------------------
    # Hybrid Native-First RPCs (with honest Python fallback)
    # ------------------------------------------------------------------
    def run_rust_security_audit(self, command: str) -> dict[str, Any]:
        cmd = (command or "").strip()
        native = self._run_native_json("rust", ["--audit", cmd])
        if native is not None:
            return native

        low = cmd.lower()
        rules = [
            ("rm -rf /", 95, "Destructive root filesystem deletion"),
            ("rm -rf", 80, "Recursive forced deletion"),
            ("del /s /q", 85, "Windows silent recursive delete"),
            ("format ", 95, "Disk format command"),
            ("reg delete", 85, "Windows registry deletion"),
            ("powershell -enc", 90, "Encoded PowerShell execution"),
            ("curl | sh", 92, "Unverified remote script pipe"),
            ("wget | sh", 92, "Unverified remote script pipe"),
            ("shutdown", 70, "System shutdown or reboot trigger"),
            ("taskkill /f", 55, "Forced process termination"),
            ("..", 45, "Potential path traversal sequence"),
            ("mimikatz", 99, "Credential dumping tool reference"),
            ("net user", 60, "Account privilege modification"),
            ("chmod 777", 50, "Overly permissive file mode"),
        ]
        score = 0
        findings: list[str] = []
        for pattern, weight, desc in rules:
            if pattern in low:
                score = max(score, weight)
                findings.append(f"{desc} (matched '{pattern}')")
        verdict = "BLOCK" if score >= 80 else "REQUIRE_APPROVAL" if score >= 45 else "ALLOW"
        return {
            "language": "rust",
            "execution_mode": "python_bridge",
            "command": cmd,
            "risk_score": score,
            "verdict": verdict,
            "findings": findings,
        }

    def run_cpp_robotics_ik(self, x: float, y: float, l1: float = 10.0, l2: float = 10.0) -> dict[str, Any]:
        native = self._run_native_json("cpp", ["--ik", str(x), str(y), str(l1), str(l2)])
        if native is not None:
            return native

        t0 = time.perf_counter()
        dist_sq = x * x + y * y
        dist = math.sqrt(dist_sq)
        max_reach = l1 + l2
        min_reach = abs(l1 - l2)
        reachable = l1 > 0.0 and l2 > 0.0 and dist <= max_reach + 1e-9 and dist >= min_reach - 1e-9
        if not reachable:
            return {
                "language": "cpp",
                "execution_mode": "python_bridge",
                "reachable": False,
                "target_x": round(x, 4),
                "target_y": round(y, 4),
                "l1": round(l1, 4),
                "l2": round(l2, 4),
                "distance": round(dist, 4),
                "max_reach": round(max_reach, 4),
                "compute_us": round((time.perf_counter() - t0) * 1e6, 2),
            }
        cos_t2 = max(-1.0, min(1.0, (dist_sq - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)))
        theta2 = math.acos(cos_t2)
        theta1 = math.atan2(y, x) - math.atan2(l2 * math.sin(theta2), l1 + l2 * math.cos(theta2))
        end_x = l1 * math.cos(theta1) + l2 * math.cos(theta1 + theta2)
        end_y = l1 * math.sin(theta1) + l2 * math.sin(theta1 + theta2)
        err = math.hypot(end_x - x, end_y - y)
        return {
            "language": "cpp",
            "execution_mode": "python_bridge",
            "reachable": True,
            "target_x": round(x, 4),
            "target_y": round(y, 4),
            "l1": round(l1, 4),
            "l2": round(l2, 4),
            "theta1_deg": round(math.degrees(theta1), 4),
            "theta2_deg": round(math.degrees(theta2), 4),
            "end_x": round(end_x, 4),
            "end_y": round(end_y, 4),
            "error": round(err, 6),
            "compute_us": round((time.perf_counter() - t0) * 1e6, 2),
        }

    def run_cpp_kalman(self, readings: list[float]) -> dict[str, Any]:
        vals = [float(v) for v in (readings or [])]
        if not vals:
            return {"ok": False, "error": "Provide at least one numeric reading."}
        csv = ",".join(str(v) for v in vals)
        native = self._run_native_json("cpp", ["--kalman", csv])
        if native is not None:
            return native

        x = vals[0]
        p = 1.0
        q = 0.04
        r = 0.45
        filtered: list[float] = []
        for z in vals:
            p = p + q
            k = p / (p + r)
            x = x + k * (z - x)
            p = (1.0 - k) * p
            filtered.append(round(x, 4))
        return {
            "ok": True,
            "language": "cpp",
            "execution_mode": "python_bridge",
            "raw_count": len(vals),
            "final_estimate": round(x, 4),
            "variance": round(p, 4),
            "filtered": filtered,
        }

    def run_go_device_probe(self, targets: list[str] | None = None) -> dict[str, Any]:
        chosen = [t.strip() for t in (targets or ["127.0.0.1:8765", "127.0.0.1:11434"]) if t and t.strip()]
        if not chosen:
            chosen = ["127.0.0.1:8765", "127.0.0.1:11434"]
        native = self._run_native_json("go", ["-probe", ",".join(chosen)], timeout=6.0)
        if native is not None:
            return native

        def _probe_one(addr: str) -> dict[str, Any]:
            if ":" not in addr:
                return {"target": addr, "reachable": False, "rtt_ms": 0.0, "error": "Expected host:port"}
            host, port_s = addr.rsplit(":", 1)
            try:
                port = int(port_s)
            except ValueError:
                return {"target": addr, "reachable": False, "rtt_ms": 0.0, "error": "Invalid port"}
            t0 = time.perf_counter()
            try:
                with socket.create_connection((host.strip(), port), timeout=0.6):
                    rtt = round((time.perf_counter() - t0) * 1000.0, 2)
                    return {"target": addr, "reachable": True, "rtt_ms": rtt}
            except Exception as exc:
                rtt = round((time.perf_counter() - t0) * 1000.0, 2)
                return {"target": addr, "reachable": False, "rtt_ms": rtt, "error": str(exc)}

        with ThreadPoolExecutor(max_workers=min(8, len(chosen))) as pool:
            results = list(pool.map(_probe_one, chosen))
        return {
            "language": "go",
            "execution_mode": "python_bridge",
            "results": results,
        }

    def run_csharp_windows_inspect(self, action: str = "active-window") -> dict[str, Any]:
        act = (action or "active-window").strip().lower()
        flag_map = {
            "health": "--health",
            "active-window": "--active-window",
            "list-windows": "--list-windows",
            "processes": "--processes",
        }
        flag = flag_map.get(act, "--active-window")
        native = self._run_native_json("csharp", [flag], timeout=6.0)
        if native is not None:
            return native

        if act == "health":
            return {
                "language": "csharp",
                "service": "ultron_wincontrol",
                "execution_mode": "python_bridge",
                "native_win32": True,
                "machine_name": socket.gethostname(),
                "os_version": platform.platform(),
                "processor_count": os.cpu_count() or 1,
            }

        if act == "active-window":
            hwnd = 0
            title = ""
            try:
                user32 = ctypes.windll.user32
                hwnd = int(user32.GetForegroundWindow() or 0)
                if hwnd:
                    buf = ctypes.create_unicode_buffer(512)
                    user32.GetWindowTextW(hwnd, buf, 512)
                    title = buf.value.strip()
            except Exception:
                pass
            return {
                "language": "csharp",
                "execution_mode": "python_bridge",
                "native_win32": True,
                "hwnd": hwnd,
                "title": title,
            }

        if act == "list-windows":
            windows: list[dict[str, Any]] = []
            try:
                user32 = ctypes.windll.user32
                enum_proc_t = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

                def _cb(hwnd_val: int, _lparam: int) -> bool:
                    if len(windows) >= 20:
                        return False
                    if user32.IsWindowVisible(hwnd_val):
                        buf = ctypes.create_unicode_buffer(512)
                        length = user32.GetWindowTextW(hwnd_val, buf, 512)
                        if length > 0:
                            t = buf.value.strip()
                            if t:
                                windows.append({"hwnd": int(hwnd_val), "title": t})
                    return True

                user32.EnumWindows(enum_proc_t(_cb), 0)
            except Exception:
                pass
            return {
                "language": "csharp",
                "execution_mode": "python_bridge",
                "native_win32": True,
                "count": len(windows),
                "windows": windows,
            }

        if act == "processes":
            procs: list[dict[str, Any]] = []
            try:
                import psutil

                for proc in psutil.process_iter(["pid", "name", "memory_info"]):
                    try:
                        info = proc.info
                        mem_info = info.get("memory_info")
                        rss_mb = round((mem_info.rss / (1024.0 * 1024.0)) if mem_info else 0.0, 1)
                        procs.append(
                            {
                                "pid": int(info.get("pid") or 0),
                                "name": str(info.get("name") or ""),
                                "memory_mb": rss_mb,
                            }
                        )
                    except Exception:
                        continue
                procs.sort(key=lambda item: float(item["memory_mb"]), reverse=True)
                procs = procs[:12]
            except Exception:
                pass
            return {
                "language": "csharp",
                "execution_mode": "python_bridge",
                "native_win32": True,
                "processes": procs,
            }

        return {
            "language": "csharp",
            "execution_mode": "python_bridge",
            "native_win32": True,
            "action": act,
            "error": f"Unsupported action '{act}'.",
        }
