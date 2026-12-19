"""ULTRON Portfolio Engine: saailab.org-inspired cyber-industrial developer portfolio backed by GitHub."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from typing import Any, Callable
import uuid

import httpx


def _default_portfolio(username: str = "vgshanmukhasai-netizen") -> dict[str, Any]:
    return {
        "monogram": "SV · SHANNU",
        "display_name": "SHANMUKH VARANASI",
        "handle": username,
        "role": "AI SYSTEMS ARCHITECT · FULL-STACK & CLOUD ENGINEER",
        "tagline": (
            "Building sovereign multi-agent ecosystems, low-latency PC ↔ iOS continuity, "
            "cloud IoT architectures, and full-stack platforms from first principles."
        ),
        "availability": "AVAILABLE",
        "location": "Hyderabad, India",
        "education": "B.Tech Computer Science & Engineering · KL University Hyderabad (KLH)",
        "github_url": f"https://github.com/{username}",
        "avatar_url": "https://avatars.githubusercontent.com/u/256019306?v=4",
        "email": "",
        "linkedin_url": "",
        "theme": "ultron_gold",
        "metrics": [
            {"label": "GitHub Repositories", "value": "33"},
            {"label": "Live Deployments", "value": "3 Vercel"},
            {"label": "Core OS Platforms", "value": "Win11 + iOS"},
            {"label": "Credentials", "value": "KLH CSE · Sec Intern"},
        ],
        "ticker": [
            {"code": "01. RUNTIME", "detail": "ULTRON PRIME Core · Gemini + Local Ollama Multi-Agent Orchestration"},
            {"code": "02. PRODUCTION", "detail": "Windows 11 HUD + Native Swift iPhone 15 Companion + AnyDesk Mirror"},
            {"code": "03. EXECUTION", "detail": "Sub-50ms Direct P2P LAN & 5G Tailscale Telemetry · AWS & IoT Edge"},
        ],
        "about_bio": (
            "Computer Science & Engineering builder at KL University Hyderabad focused on "
            "autonomous AI orchestration, Windows & iOS systems engineering, AWS cloud monitoring, "
            "and offensive/defensive cybersecurity. Creator of U.L.T.R.O.N — a two-body AI operating "
            "layer linking a Windows 11 desktop brain with a native SwiftUI iPhone 15 companion."
        ),
        "qualifications": [
            {
                "id": "btech-cse",
                "title": "B.Tech Computer Science & Engineering",
                "org": "KL University Hyderabad (KLH) · ID 2520030341",
                "detail": "Core coursework & labs in OS Systems Programming (C), AOOP (Java), DBMS, CNNP, Generative AI, ML, and Competitive DSA.",
            },
            {
                "id": "cyber-intern",
                "title": "CyberSecurity Internship",
                "org": "Applied Security & Web Hardening (Tasks 1–4)",
                "detail": "Hands-on security engineering covering vulnerability assessment, SQL injection defense, and secure web portals.",
            },
            {
                "id": "cloud-iot",
                "title": "AWS Cloud & Embedded IoT Engineering",
                "org": "CIS Cold-Chain & ESD-IoT Systems",
                "detail": "Architected cloud-backed cold-chain temperature alerting and live embedded sensor dashboards deployed on Vercel.",
            },
            {
                "id": "ai-systems",
                "title": "Generative AI & Autonomous Systems",
                "org": "U.L.T.R.O.N OS · Local Ollama & Gemini",
                "detail": "Designed real-time voice, vision screen-copilot, ReplayKit screen mirroring, and autonomous Dev Studio builders.",
            },
        ],
        "tenets": [
            {
                "id": "first-principles",
                "title": "FIRST-PRINCIPLES SYSTEMS",
                "detail": "Build real OS automation, sockets, and telemetry loops directly instead of wrapping fragile boilerplate.",
            },
            {
                "id": "hybrid-sovereign",
                "title": "LOCAL-FIRST HYBRID AI",
                "detail": "Pair cloud reasoning (Gemini) with zero-latency instant datasets and local Ollama models so systems never stall offline.",
            },
            {
                "id": "verified-execution",
                "title": "DETERMINISTIC VERIFICATION",
                "detail": "Every critical subsystem ships with security gates, automated pytest regression suites, and CI build verification.",
            },
        ],
        "flagships": [
            {
                "id": "ultron-os",
                "tag": "FLAGSHIP 01 · AUTONOMOUS OS",
                "name": "U.L.T.R.O.N OS",
                "summary": (
                    "Full-stack AI operating layer across Windows 11 (Python/FastAPI/React) and iPhone 15 "
                    "(Native SwiftUI + WidgetKit + ReplayKit AnyDesk Mirroring + Direct LAN/5G Link + Dev Studio)."
                ),
                "stack": ["Python", "FastAPI", "React", "SwiftUI", "Gemini", "Ollama"],
                "repo_url": f"https://github.com/{username}/U.L.T.R.O.N",
                "live_url": "",
                "status": "ACTIVE · 20+ PHASES",
            },
            {
                "id": "aws-cold-chain",
                "tag": "FLAGSHIP 02 · CLOUD IOT",
                "name": "AWS Smart Cold-Chain Monitor",
                "summary": (
                    "Cloud-based cold-chain temperature monitoring and automated threshold alerting "
                    "architecture engineered for pharmaceutical and logistics integrity."
                ),
                "stack": ["AWS Cloud", "IoT Telemetry", "CIS Architecture", "Alerts"],
                "repo_url": f"https://github.com/{username}/AWS-Cloud-Based-Smart-Cold-Chain-Temperature-Monitoring-and-Alert-System_-S-2_-CIS-Project-",
                "live_url": "",
                "status": "PRODUCTION SPEC",
            },
            {
                "id": "esd-iot",
                "tag": "FLAGSHIP 03 · EMBEDDED TELEMETRY",
                "name": "ESD-IoT Live Platform",
                "summary": (
                    "Python-backed embedded system design & IoT telemetry pipeline with a real-time web interface deployed live on Vercel."
                ),
                "stack": ["Python", "Embedded IoT", "Web Dashboard", "Vercel"],
                "repo_url": f"https://github.com/{username}/ESD-IOT",
                "live_url": "https://esd-iot.vercel.app",
                "status": "LIVE ON VERCEL",
            },
            {
                "id": "dbms-hackathon",
                "tag": "FLAGSHIP 04 · HACKATHON APP",
                "name": "DBMS Final Hackathon Platform",
                "summary": (
                    "Relational database application built under hackathon constraints with structured queries, transactions, and live Vercel deployment."
                ),
                "stack": ["JavaScript", "DBMS", "SQL", "Vercel"],
                "repo_url": f"https://github.com/{username}/DBMS-final-hackthon",
                "live_url": "https://dbms-final-hackthon.vercel.app",
                "status": "LIVE ON VERCEL",
            },
        ],
        "systems_matrix": [
            {
                "code": "SYS-01",
                "title": "Generative AI & Machine Learning",
                "summary": "Prompt orchestration, time-series & tabular notebooks, LLM tooling pipelines, and autonomous coding assistants.",
                "repos": ["2520030341_Generative-AI-S-3", "GenAI-Project", "G-14_Section-3_ML", "Machine-Learning-Repository-Lab"],
                "url": f"https://github.com/{username}/2520030341_Generative-AI-S-3",
            },
            {
                "code": "SYS-02",
                "title": "Healthcare & AgriTech DBMS",
                "summary": "Domain-driven relational schemas and self-service web/mobile portals for clinical records (MediSystem) and farmers (AgriTech).",
                "repos": ["KLH_CSE_2025-26_S2_Team-03_MediSystem", "Agriculture-AgriTech-Mobile-App-for-Farmer-Self-Service-DBMS"],
                "url": f"https://github.com/{username}/KLH_CSE_2025-26_S2_Team-03_MediSystem",
            },
            {
                "code": "SYS-03",
                "title": "Civic Tech & Web Deployments",
                "summary": "GHMC Pothole Reporting System enabling citizens to report geo-located road damage plus full-stack Vercel demos.",
                "repos": ["GHMC-POTHOLE-REPORTING-SYSTEM---DSA", "ghmc-potholereportingportal", "App-Demo"],
                "url": f"https://github.com/{username}/GHMC-POTHOLE-REPORTING-SYSTEM---DSA",
            },
            {
                "code": "SYS-04",
                "title": "OS & C Systems Programming",
                "summary": "Low-level process management, IPC, scheduling, and memory experiments written in C for Operating Systems labs.",
                "repos": ["Operating-System-System-Programming-2520030341-", "OSSP-2520030341_065_344"],
                "url": f"https://github.com/{username}/Operating-System-System-Programming-2520030341-",
            },
            {
                "code": "SYS-05",
                "title": "Networks & CyberSecurity",
                "summary": "Computer Networks & Network Protocols (CNNP), CyberSecurity internship deliverables, and SQLi defense research.",
                "repos": ["CNNP-Section-1_2520030341", "CNNP-Project-_-S-1", "CyberSecurity-Internship", "SQL-Injection-Payloads-List"],
                "url": f"https://github.com/{username}/CyberSecurity-Internship",
            },
            {
                "code": "SYS-06",
                "title": "Java AOOP & Competitive DSA",
                "summary": "Object-oriented design patterns in Java, Data Structures & Algorithms, and ongoing LeetCode problem solving.",
                "repos": ["AOOP-Practical_2520030341", "AOOP-Project-G-10", "DSA---2", "Coding-S3_LeetCode"],
                "url": f"https://github.com/{username}/AOOP-Practical_2520030341",
            },
        ],
        "tech_stack": [
            {"group": "LANGUAGES", "items": ["Python", "C", "Java", "JavaScript", "Swift", "SQL", "HTML5/CSS3"]},
            {"group": "AI & ML", "items": ["Gemini API", "Ollama Local LLMs", "Autonomous Agents", "Jupyter Notebooks", "Whisper STT", "Edge TTS"]},
            {"group": "FRAMEWORKS & CLOUD", "items": ["FastAPI", "React + Vite", "SwiftUI", "WidgetKit", "AWS Cloud", "MongoDB", "Vercel"]},
            {"group": "SYSTEMS & SECURITY", "items": ["OS Internals", "CNNP Networking", "WebSockets / Direct P2P", "ReplayKit", "AppSec & SQLi Hardening"]},
        ],
        "github_repos": [
            {"name": "U.L.T.R.O.N", "desc": "Autonomous Windows 11 + iOS AI OS with Voice, Vision, AnyDesk Mirroring & Dev Studio", "lang": "Python", "stars": 1, "homepage": "", "url": f"https://github.com/{username}/U.L.T.R.O.N"},
            {"name": "ESD-IOT", "desc": "Embedded System Design & IoT Monitoring", "lang": "Python", "stars": 0, "homepage": "https://esd-iot.vercel.app", "url": f"https://github.com/{username}/ESD-IOT"},
            {"name": "DBMS-final-hackthon", "desc": "Database Management Hackathon Web App", "lang": "JavaScript", "stars": 0, "homepage": "https://dbms-final-hackthon.vercel.app", "url": f"https://github.com/{username}/DBMS-final-hackthon"},
            {"name": "App-Demo", "desc": "Interactive Full-Stack Web App Demo", "lang": "JavaScript", "stars": 0, "homepage": "https://app-demo-self.vercel.app", "url": f"https://github.com/{username}/App-Demo"},
            {"name": "AWS-Cloud-Based-Smart-Cold-Chain-Temperature-Monitoring-and-Alert-System_-S-2_-CIS-Project-", "desc": "AWS Cloud Smart Cold-Chain Temperature Monitoring & Alerting", "lang": "Cloud / IoT", "stars": 0, "homepage": "", "url": f"https://github.com/{username}/AWS-Cloud-Based-Smart-Cold-Chain-Temperature-Monitoring-and-Alert-System_-S-2_-CIS-Project-"},
            {"name": "2520030341_Generative-AI-S-3", "desc": "Generative AI Lab & Architectures", "lang": "Python", "stars": 0, "homepage": "", "url": f"https://github.com/{username}/2520030341_Generative-AI-S-3"},
            {"name": "Operating-System-System-Programming-2520030341-", "desc": "OS & C System Programming", "lang": "C", "stars": 0, "homepage": "", "url": f"https://github.com/{username}/Operating-System-System-Programming-2520030341-"},
            {"name": "AOOP-Practical_2520030341", "desc": "Advanced Object-Oriented Programming in Java", "lang": "Java", "stars": 0, "homepage": "", "url": f"https://github.com/{username}/AOOP-Practical_2520030341"},
            {"name": "GHMC-POTHOLE-REPORTING-SYSTEM---DSA", "desc": "Civic Pothole Reporting Web Portal", "lang": "HTML/Web", "stars": 0, "homepage": "", "url": f"https://github.com/{username}/GHMC-POTHOLE-REPORTING-SYSTEM---DSA"},
            {"name": "CyberSecurity-Internship", "desc": "CyberSecurity Internship Tasks & Deliverables", "lang": "HTML", "stars": 0, "homepage": "", "url": f"https://github.com/{username}/CyberSecurity-Internship"},
        ],
        "last_github_sync": "",
        "dispatches": [],
    }


class PortfolioEngine:
    """Thread-safe developer portfolio manager with GitHub sync and dispatch persistence."""

    def __init__(
        self,
        storage_path: Path,
        github_username: str = "vgshanmukhasai-netizen",
    ) -> None:
        self._lock = threading.RLock()
        self._storage_path = Path(storage_path)
        self._github_username = github_username
        self._data: dict[str, Any] = _default_portfolio(github_username)
        self._load()

    def _load(self) -> None:
        try:
            if self._storage_path.exists():
                loaded = json.loads(self._storage_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    merged = _default_portfolio(self._github_username)
                    for key, val in loaded.items():
                        if val is not None:
                            merged[key] = val
                    self._data = merged
        except Exception:
            pass

    def _save(self) -> None:
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def get_portfolio(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def update_portfolio(self, patch: dict[str, Any]) -> dict[str, Any]:
        allowed_fields = {
            "monogram",
            "display_name",
            "handle",
            "role",
            "tagline",
            "availability",
            "location",
            "education",
            "github_url",
            "email",
            "linkedin_url",
            "about_bio",
            "theme",
        }
        with self._lock:
            for key, val in (patch or {}).items():
                if key in allowed_fields and val is not None:
                    self._data[key] = str(val).strip()
            self._save()
            return copy.deepcopy(self._data)

    def sync_github(
        self,
        username: str | None = None,
        http_get_fn: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        target_user = (username or self._data.get("handle") or self._github_username).strip()
        if not target_user:
            return {"ok": False, "error": "GitHub username is required."}

        def _default_get(url: str) -> Any:
            headers = {
                "User-Agent": "ultron-portfolio-sync",
                "Accept": "application/vnd.github+json",
            }
            with httpx.Client(timeout=12.0, headers=headers) as client:
                resp = client.get(url)
                resp.raise_for_status()
                return resp.json()

        fetcher = http_get_fn or _default_get
        try:
            prof = fetcher(f"https://api.github.com/users/{target_user}")
            repos_raw = fetcher(f"https://api.github.com/users/{target_user}/repos?per_page=100&sort=updated")
            if not isinstance(prof, dict) or not isinstance(repos_raw, list):
                raise RuntimeError("Unexpected GitHub API payload.")

            repos: list[dict[str, Any]] = []
            live_count = 0
            langs: set[str] = set()
            for item in repos_raw:
                if not isinstance(item, dict):
                    continue
                hp = str(item.get("homepage") or "").strip()
                if hp:
                    live_count += 1
                lang = str(item.get("language") or "").strip()
                if lang:
                    langs.add(lang)
                repos.append(
                    {
                        "name": str(item.get("name") or ""),
                        "desc": str(item.get("description") or "").strip() or "Repository on GitHub",
                        "lang": lang or "Code",
                        "stars": int(item.get("stargazers_count") or 0),
                        "fork": bool(item.get("fork")),
                        "homepage": hp,
                        "url": str(item.get("html_url") or ""),
                        "updated": str(item.get("updated_at") or ""),
                    }
                )

            now_iso = datetime.now(timezone.utc).isoformat()
            with self._lock:
                self._data["handle"] = str(prof.get("login") or target_user)
                self._data["github_url"] = str(prof.get("html_url") or f"https://github.com/{target_user}")
                if prof.get("avatar_url"):
                    self._data["avatar_url"] = str(prof["avatar_url"])
                if prof.get("name"):
                    self._data["display_name"] = str(prof["name"]).upper()
                if prof.get("bio"):
                    self._data["about_bio"] = str(prof["bio"])
                if prof.get("location"):
                    self._data["location"] = str(prof["location"])
                if prof.get("email"):
                    self._data["email"] = str(prof["email"])

                pub_count = int(prof.get("public_repos") or len(repos))
                self._data["metrics"] = [
                    {"label": "GitHub Repositories", "value": str(pub_count)},
                    {"label": "Live Deployments", "value": f"{live_count} Live"},
                    {"label": "Core OS Platforms", "value": "Win11 + iOS"},
                    {"label": "Active Languages", "value": str(max(len(langs), 5))},
                ]
                self._data["github_repos"] = repos[:30]
                self._data["last_github_sync"] = now_iso
                self._save()
                snapshot = copy.deepcopy(self._data)

            return {"ok": True, "synced_repos": len(repos), "portfolio": snapshot}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "portfolio": self.get_portfolio()}

    def submit_dispatch(self, sender: str, contact: str, message: str) -> dict[str, Any]:
        clean_msg = (message or "").strip()
        if not clean_msg:
            return {"ok": False, "error": "Dispatch message cannot be empty."}
        entry = {
            "id": uuid.uuid4().hex[:8],
            "sender": (sender or "Visitor").strip(),
            "contact": (contact or "").strip(),
            "message": clean_msg,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            dispatches = list(self._data.get("dispatches") or [])
            dispatches.insert(0, entry)
            self._data["dispatches"] = dispatches[:25]
            self._save()
            snapshot = copy.deepcopy(self._data)
        return {"ok": True, "entry": entry, "portfolio": snapshot}
