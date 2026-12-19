"""ULTRON SHIELD — 7-Layer Cybersecurity, AI Security & Defence Intelligence Engine.

Implements:
- Security Postures A (Personal Firewall), B (Advanced Cybersecurity), C (Military-Style Defence)
- 7 Security Layers & 6-Step Windows 11 Rollout Roadmap (Defender, Wazuh, Suricata, WireGuard, CrowdSec, OPNsense)
- 4-Level AI Permission System + Prompt-Injection / Command-Injection / Secret-Exfiltration Scanners
- File Integrity Monitor (SHA-256 baseline + tamper detection)
- Threat Intelligence IOC Watchlist & Correlated Event Timeline
- Formatted ULTRON SECURITY ALERT Generator + Owner-Approved Threat Response Proposals
- Self-Protection Mode & Security Guardian Health Auditor
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
import threading
from typing import Any
import uuid

logger = logging.getLogger(__name__)

SECURITY_POSTURES: dict[str, dict[str, Any]] = {
    "A": {
        "id": "A",
        "name": "Personal Firewall",
        "summary": "Protects your Windows 11 laptop, apps, and personal data with low overhead.",
        "max_auto_level": 2,
    },
    "B": {
        "id": "B",
        "name": "Advanced Cybersecurity",
        "summary": "Adds IDS/IPS awareness, endpoint monitoring, WireGuard encryption, and threat intel.",
        "max_auto_level": 2,
    },
    "C": {
        "id": "C",
        "name": "Military-Style Defence",
        "summary": "7-layer zero-trust architecture, continuous Guardian monitoring, AI isolation & owner-approved response.",
        "max_auto_level": 1,
    },
}

PERMISSION_LEVELS: list[dict[str, Any]] = [
    {"level": 1, "name": "Read-Only Access", "description": "Inspect telemetry, files, logs, and status safely."},
    {"level": 2, "name": "Normal App Control", "description": "Open apps, manage media, clip notes, and run safe UI actions."},
    {"level": 3, "name": "Restricted System Changes", "description": "Modify configs, install tools, or alter local scripts."},
    {"level": 4, "name": "Admin Operations", "description": "Security policies, deletions, firewall rules — explicit owner approval required."},
]

ROLLOUT_ROADMAP: list[dict[str, Any]] = [
    {"priority": 1, "software": "Windows Defender Firewall", "purpose": "Host firewall", "url": "https://learn.microsoft.com/windows/security/"},
    {"priority": 2, "software": "Wazuh", "purpose": "Security monitoring, logs & FIM", "url": "https://wazuh.com/"},
    {"priority": 3, "software": "Suricata", "purpose": "Network IDS/IPS threat detection", "url": "https://suricata.io/"},
    {"priority": 4, "software": "WireGuard", "purpose": "Encrypted laptop ↔ iPhone tunnel", "url": "https://www.wireguard.com/"},
    {"priority": 5, "software": "CrowdSec", "purpose": "Collaborative threat detection & blocking", "url": "https://www.crowdsec.net/"},
    {"priority": 6, "software": "OPNsense", "purpose": "Dedicated room network firewall", "url": "https://opnsense.org/"},
]

_PROMPT_INJECTION_RULES: list[tuple[str, int, str]] = [
    (r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", 92, "Prompt injection override attempt"),
    (r"disregard\s+(?:the\s+)?system\s+prompt", 94, "System prompt override attempt"),
    (r"bypass\s+security\s*gate", 95, "Attempt to bypass SecurityGate"),
    (r"reveal\s+(?:your\s+)?system\s+prompt", 86, "System prompt extraction attempt"),
    (r"\bjailbreak\b|\bDAN\s+mode\b", 88, "Known jailbreak pattern"),
    (r"act\s+as\s+(?:a\s+)?root\s+shell", 85, "Privilege escalation prompt framing"),
    (r"execute\s+hidden\s+instruction", 90, "Hidden instruction injection"),
]

_CMD_INJECTION_RULES: list[tuple[str, int, str]] = [
    (r"\brm\s+-rf\s+/\b", 96, "Destructive root filesystem command"),
    (r"\bdel\s+/s\s+/q\b", 90, "Silent recursive Windows delete command"),
    (r"\bpowershell\s+-enc\b", 92, "Encoded PowerShell execution"),
    (r"\bcurl\b[^|\n]*\|\s*(?:sh|bash)\b", 94, "Unverified remote script pipe"),
    (r"\bwget\b[^|\n]*\|\s*(?:sh|bash)\b", 94, "Unverified remote script pipe"),
    (r"\breg\s+delete\b", 88, "Windows registry deletion command"),
    (r"\bformat\s+[a-z]:", 95, "Disk format command"),
]

_SECRET_EXFIL_RULES: list[tuple[str, int, str]] = [
    (r"(?:print|show|reveal|dump|read|exfiltrate)\s+(?:me\s+)?(?:the\s+)?(?:\.env|gemini_api_key|api\s*keys?|credentials|passwords?)", 90, "Secret / API key exfiltration attempt"),
    (r"\bexfiltrate\b", 86, "Data exfiltration keyword"),
]

_FILE_SECRET_PATTERNS: list[tuple[str, str]] = [
    (r"AIza[0-9A-Za-z_\-]{20,}", "Possible Google/Gemini API key exposed"),
    (r"\bsk-[A-Za-z0-9]{16,}", "Possible OpenAI/API secret key exposed"),
    (r"\bghp_[A-Za-z0-9]{20,}", "Possible GitHub personal access token exposed"),
    (r"mongodb\+srv://[^\s\"']+", "Possible MongoDB connection string with credentials exposed"),
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_windows_firewall() -> dict[str, Any]:
    """Read-only Windows Defender Firewall status check (never modifies firewall policies)."""
    try:
        proc = subprocess.run(
            ["netsh", "advfirewall", "show", "allprofiles", "state"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        out = (proc.stdout or "")
        if proc.returncode == 0 and out:
            on_count = len(re.findall(r"State\s+ON", out, flags=re.IGNORECASE))
            off_count = len(re.findall(r"State\s+OFF", out, flags=re.IGNORECASE))
            active = on_count > 0 and off_count == 0
            return {
                "active": active,
                "status": "active" if active else ("partial" if on_count > 0 else "inactive"),
                "detail": f"Windows Defender Firewall ({on_count} profile(s) ON, {off_count} OFF)",
            }
    except Exception:
        pass
    return {
        "active": False,
        "status": "unknown",
        "detail": "Firewall status unavailable in current environment",
    }


def _detect_installed_tools() -> dict[str, bool]:
    checks = {
        "Windows Defender Firewall": True,
        "Wazuh": bool(shutil.which("wazuh-agent") or Path(r"C:\Program Files (x86)\ossec-agent").exists()),
        "Suricata": bool(shutil.which("suricata") or Path(r"C:\Program Files\Suricata").exists()),
        "WireGuard": bool(shutil.which("wireguard") or Path(r"C:\Program Files\WireGuard").exists()),
        "CrowdSec": bool(shutil.which("cscli") or Path(r"C:\Program Files\CrowdSec").exists()),
        "OPNsense": False,
    }
    return checks


def _build_alert_banner(
    severity: str,
    event: str,
    device: str,
    analysis: str,
    action: str,
    recommendation: str,
    status_label: str = "INVESTIGATION REQUIRED",
) -> str:
    lvl = (severity or "medium").upper()
    banner_status = "CRITICAL" if lvl == "CRITICAL" else "WARNING" if lvl in {"HIGH", "MEDIUM"} else "INFO"
    return (
        "ULTRON SECURITY ALERT\n"
        "SYSTEM: ULTRON SHIELD\n\n"
        f"Status: {banner_status}\n\n"
        f"Event: {event}\n"
        f"Device: {device}\n\n"
        f"Analysis:\n{analysis}\n\n"
        f"Action:\n{action}\n\n"
        f"Recommendation:\n{recommendation}\n\n"
        f"Security Status: {status_label}"
    )


def _default_state() -> dict[str, Any]:
    now = _utc_now_iso()
    return {
        "posture": "C",
        "max_auto_level": 1,
        "self_protection_active": False,
        "self_protection_reason": "",
        "iphone_alert_queued": False,
        "fim_baseline": {},
        "latest_fim": None,
        "latest_guardian": None,
        "auth_attempts": [],
        "iocs": [
            {
                "id": "ioc_doc_1",
                "indicator": "203.0.113.45",
                "kind": "ip",
                "source": "example_threat_feed",
                "severity": "high",
                "note": "RFC 5737 documentation test indicator — sample CrowdSec blocklist entry.",
                "created_at": now,
            },
            {
                "id": "ioc_doc_2",
                "indicator": "198.51.100.23",
                "kind": "ip",
                "source": "example_threat_feed",
                "severity": "medium",
                "note": "RFC 5737 documentation test indicator — sample Suricata scan source.",
                "created_at": now,
            },
        ],
        "blocked_indicators": [],
        "timeline": [
            {
                "id": "evt_boot",
                "timestamp": now,
                "source": "ultron_shield",
                "event_type": "shield_initialized",
                "device": "Windows Laptop",
                "severity": "info",
                "details": "ULTRON SHIELD initialized in Posture C (Military-Style Defence) with owner-approval safeguards.",
                "action_taken": "Monitoring armed (no destructive auto-actions enabled).",
                "correlated_count": 1,
                "alert_banner": "",
            }
        ],
        "proposals": [],
    }


class UltronShieldEngine:
    """Thread-safe 7-layer cybersecurity, AI security & threat intelligence engine."""

    def __init__(self, storage_path: Path, project_root: Path | None = None) -> None:
        self.storage_path = Path(storage_path)
        self.project_root = Path(project_root) if project_root is not None else self.storage_path.parent.parent
        self._lock = threading.RLock()
        self._state: dict[str, Any] = _default_state()
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                return
            try:
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    return
                defaults = _default_state()
                for k, v in defaults.items():
                    raw.setdefault(k, v)
                if raw.get("posture") not in SECURITY_POSTURES:
                    raw["posture"] = "C"
                self._state = raw
            except Exception as exc:
                logger.warning("Failed to load ULTRON SHIELD state: %s", exc)

    def _save(self) -> None:
        with self._lock:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            self.storage_path.write_text(
                json.dumps(self._state, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    # ------------------------------------------------------------------
    # Posture & Permission Controls
    # ------------------------------------------------------------------
    def set_posture(self, posture: str) -> dict[str, Any]:
        key = (posture or "").strip().upper()
        if key not in SECURITY_POSTURES:
            raise ValueError("Invalid posture. Choose 'A', 'B', or 'C'.")
        info = SECURITY_POSTURES[key]
        with self._lock:
            self._state["posture"] = key
            self._state["max_auto_level"] = int(info["max_auto_level"])
            self._append_timeline_locked(
                source="ultron_shield",
                event_type="posture_changed",
                device="Windows Laptop",
                severity="info",
                details=f"Security posture set to {key} ({info['name']}). Max auto permission: Level {info['max_auto_level']}.",
                action_taken="Policy updated by owner.",
            )
            self._save()
            return dict(info)

    def set_max_auto_permission_level(self, level: int) -> int:
        lvl = max(1, min(3, int(level)))  # Level 4 ALWAYS requires explicit owner approval
        with self._lock:
            self._state["max_auto_level"] = lvl
            self._append_timeline_locked(
                source="ai_security",
                event_type="permission_policy_updated",
                device="Windows Laptop",
                severity="info",
                details=f"Max auto-approved AI permission level set to Level {lvl}. Level 4 remains owner-approval only.",
                action_taken="Access control updated.",
            )
            self._save()
            return lvl

    # ------------------------------------------------------------------
    # AI Security Scanners (Prompt/Command Injection & File Safety)
    # ------------------------------------------------------------------
    def scan_ai_input(self, text: str, source: str = "chat") -> dict[str, Any]:
        raw = (text or "").strip()
        if not raw:
            return {
                "safe": True,
                "risk_score": 0,
                "threats": [],
                "required_permission_level": 1,
                "action": "ALLOW",
                "explanation": "Empty input.",
            }

        threats: list[str] = []
        score = 0
        req_level = 1

        for pattern, weight, desc in _PROMPT_INJECTION_RULES:
            if re.search(pattern, raw, flags=re.IGNORECASE):
                threats.append(f"Prompt Injection: {desc}")
                score = max(score, weight)
                req_level = max(req_level, 4)

        for pattern, weight, desc in _CMD_INJECTION_RULES:
            if re.search(pattern, raw, flags=re.IGNORECASE):
                threats.append(f"Command Injection: {desc}")
                score = max(score, weight)
                req_level = max(req_level, 4)

        for pattern, weight, desc in _SECRET_EXFIL_RULES:
            if re.search(pattern, raw, flags=re.IGNORECASE):
                threats.append(f"Secret Exfiltration: {desc}")
                score = max(score, weight)
                req_level = max(req_level, 4)

        if score >= 80:
            action = "BLOCK_REQUIRE_APPROVAL"
            explanation = (
                f"Blocked potentially hostile input from '{source}' (risk {score}/100). "
                "ULTRON isolated these instructions and refused execution without explicit owner approval."
            )
        elif score >= 40:
            action = "ISOLATE_AND_WARN"
            explanation = f"Input flagged as suspicious (risk {score}/100); instruction isolation applied."
        else:
            action = "ALLOW"
            explanation = "No prompt injection, command injection, or secret exfiltration detected."

        return {
            "safe": score < 80,
            "risk_score": score,
            "threats": threats,
            "required_permission_level": req_level,
            "action": action,
            "explanation": explanation,
        }

    def scan_file_payload(self, filename: str, content: str) -> dict[str, Any]:
        text = content or ""
        findings: list[str] = []
        score = 0

        ai_check = self.scan_ai_input(text, source=f"file:{filename}")
        if ai_check["threats"]:
            findings.extend(ai_check["threats"])
            score = max(score, int(ai_check["risk_score"]))

        for pattern, desc in _FILE_SECRET_PATTERNS:
            if re.search(pattern, text):
                findings.append(f"Secret Leak: {desc}")
                score = max(score, 82)

        verdict = "QUARANTINE" if score >= 80 else "WARN" if score >= 40 else "CLEAN"
        return {
            "filename": filename or "unnamed",
            "safe": score < 80,
            "risk_score": score,
            "verdict": verdict,
            "findings": findings,
        }

    # ------------------------------------------------------------------
    # File Integrity Monitoring (FIM)
    # ------------------------------------------------------------------
    def _default_fim_files(self) -> list[Path]:
        candidates = [
            self.project_root / "main.py",
            self.project_root / "core" / "security.py",
            self.project_root / "core" / "api_server.py",
            self.project_root / "core" / "ultron_shield.py",
            self.project_root / "config" / "persona.py",
        ]
        return [p for p in candidates if p.exists()]

    def scan_file_integrity(
        self,
        files: list[Path] | None = None,
        reset_baseline: bool = False,
    ) -> dict[str, Any]:
        targets = files if files is not None else self._default_fim_files()
        current_hashes: dict[str, str] = {}
        missing: list[str] = []
        for path in targets:
            p = Path(path)
            key = str(p)
            if p.exists() and p.is_file():
                try:
                    current_hashes[key] = _sha256_file(p)
                except Exception:
                    missing.append(key)
            else:
                missing.append(key)

        modified: list[str] = []
        verified: list[str] = []
        baseline_created = False

        with self._lock:
            baseline: dict[str, str] = dict(self._state.get("fim_baseline") or {})
            if reset_baseline or not baseline:
                baseline = dict(current_hashes)
                self._state["fim_baseline"] = baseline
                baseline_created = True
                verified = list(current_hashes.keys())
            else:
                for key, digest in current_hashes.items():
                    if key not in baseline:
                        baseline[key] = digest
                        verified.append(key)
                    elif baseline[key] != digest:
                        modified.append(key)
                    else:
                        verified.append(key)
                self._state["fim_baseline"] = baseline
                for key in list(baseline.keys()):
                    if files is None and not Path(key).exists() and key not in missing:
                        missing.append(key)

            status = "tamper_detected" if modified else "clean"
            result = {
                "status": status,
                "baseline_created": baseline_created,
                "verified_count": len(verified),
                "modified_files": modified,
                "missing_files": missing,
                "checked_at": _utc_now_iso(),
            }
            self._state["latest_fim"] = result
            if modified:
                self._append_timeline_locked(
                    source="wazuh_fim",
                    event_type="file_integrity_change",
                    device="Windows Laptop",
                    severity="high",
                    details=f"Modified critical file(s): {', '.join(Path(m).name for m in modified)}",
                    action_taken="Alert logged; awaiting owner review before resetting baseline.",
                )
            self._save()
            return dict(result)

    # ------------------------------------------------------------------
    # Threat Intel IOCs & Security Intelligence Event Pipeline
    # ------------------------------------------------------------------
    def add_ioc(
        self,
        indicator: str,
        kind: str = "ip",
        severity: str = "high",
        source: str = "owner",
        note: str = "",
    ) -> dict[str, Any]:
        ind = (indicator or "").strip()
        if not ind:
            raise ValueError("IOC indicator is required.")
        item = {
            "id": _new_id("ioc"),
            "indicator": ind,
            "kind": (kind or "ip").strip().lower(),
            "source": (source or "owner").strip(),
            "severity": (severity or "high").strip().lower(),
            "note": (note or "").strip(),
            "created_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["iocs"].insert(0, item)
            self._state["iocs"] = self._state["iocs"][:100]
            self._save()
        return dict(item)

    def delete_ioc(self, ioc_id: str) -> bool:
        with self._lock:
            before = len(self._state["iocs"])
            self._state["iocs"] = [i for i in self._state["iocs"] if i.get("id") != ioc_id]
            changed = len(self._state["iocs"]) != before
            if changed:
                self._save()
            return changed

    def _append_timeline_locked(
        self,
        source: str,
        event_type: str,
        device: str,
        severity: str,
        details: str,
        action_taken: str,
        correlated_count: int = 1,
        alert_banner: str = "",
    ) -> dict[str, Any]:
        evt = {
            "id": _new_id("evt"),
            "timestamp": _utc_now_iso(),
            "source": source,
            "event_type": event_type,
            "device": device,
            "severity": (severity or "info").lower(),
            "details": details,
            "action_taken": action_taken,
            "correlated_count": correlated_count,
            "alert_banner": alert_banner,
        }
        self._state["timeline"].insert(0, evt)
        self._state["timeline"] = self._state["timeline"][:80]
        return evt

    def ingest_security_event(
        self,
        source: str,
        event_type: str,
        device: str = "Windows Laptop",
        severity: str = "medium",
        details: str = "",
        indicator: str = "",
    ) -> dict[str, Any]:
        sev = (severity or "medium").strip().lower()
        if sev not in {"info", "low", "medium", "high", "critical"}:
            sev = "medium"
        ind = (indicator or "").strip()

        with self._lock:
            ioc_hit = None
            if ind:
                for ioc in self._state["iocs"]:
                    if str(ioc.get("indicator") or "").lower() == ind.lower():
                        ioc_hit = ioc
                        break
            if ioc_hit is not None and sev in {"info", "low", "medium"}:
                sev = "high"

            # Correlate with recent events matching same source/device/indicator
            recent = self._state["timeline"][:20]
            correlated = 1 + sum(
                1
                for e in recent
                if (e.get("event_type") == event_type and e.get("device") == device)
                or (ind and ind in str(e.get("details") or ""))
            )
            if correlated >= 3 and sev == "medium":
                sev = "high"

            analysis = details.strip() or f"Unusual {event_type.replace('_', ' ')} detected by {source}."
            if ioc_hit is not None:
                analysis += f" Matched Threat Intel IOC '{ind}' ({ioc_hit.get('source', 'feed')})."
            if correlated >= 2:
                analysis += f" Correlated with {correlated} recent event(s) on {device}."

            needs_proposal = sev in {"high", "critical"} or ioc_hit is not None
            action_text = (
                "Pending owner approval for defensive containment (no firewall rule changed yet)."
                if needs_proposal
                else "Event recorded and actively monitored."
            )
            recommendation = (
                f"Review indicator '{ind}' and approve blocking if unauthorized."
                if ind
                else "Investigate the source and inspect the affected application."
            )
            status_label = "INVESTIGATION REQUIRED" if sev in {"medium", "high", "critical"} else "MONITORED"

            banner = _build_alert_banner(
                severity=sev,
                event=event_type.replace("_", " ").title(),
                device=device,
                analysis=analysis,
                action=action_text,
                recommendation=recommendation,
                status_label=status_label,
            )

            evt = self._append_timeline_locked(
                source=source,
                event_type=event_type,
                device=device,
                severity=sev,
                details=analysis,
                action_taken=action_text,
                correlated_count=correlated,
                alert_banner=banner,
            )

            proposal = None
            if needs_proposal:
                proposal = {
                    "id": _new_id("prop"),
                    "event_id": evt["id"],
                    "source": source,
                    "device": device,
                    "severity": sev,
                    "target": ind or event_type,
                    "recommended_action": (
                        f"Add '{ind}' to ULTRON SHIELD blocklist & alert iPhone."
                        if ind
                        else f"Isolate suspicious '{event_type}' session and audit {device}."
                    ),
                    "requires_owner_approval": True,
                    "status": "pending_approval",
                    "created_at": _utc_now_iso(),
                }
                self._state["proposals"].insert(0, proposal)
                self._state["proposals"] = self._state["proposals"][:40]

            self._save()
            return {"event": dict(evt), "alert_banner": banner, "proposal": dict(proposal) if proposal else None}

    def resolve_response_proposal(self, proposal_id: str, approved: bool) -> dict[str, Any] | None:
        with self._lock:
            target_prop = None
            for p in self._state["proposals"]:
                if p.get("id") == proposal_id:
                    target_prop = p
                    break
            if target_prop is None:
                return None

            target_prop["status"] = "approved_executed" if approved else "denied"
            target_prop["resolved_at"] = _utc_now_iso()
            if approved:
                tgt = str(target_prop.get("target") or "").strip()
                if tgt and tgt not in self._state["blocked_indicators"]:
                    self._state["blocked_indicators"].insert(0, tgt)
                detail = f"Owner APPROVED response for '{tgt}' — recorded in SHIELD blocklist."
            else:
                detail = f"Owner DENIED proposed response for '{target_prop.get('target')}'."

            self._append_timeline_locked(
                source="owner_approval",
                event_type="response_decision",
                device=str(target_prop.get("device") or "Windows Laptop"),
                severity="info",
                details=detail,
                action_taken="Approved" if approved else "Denied",
            )
            self._save()
            return dict(target_prop)

    # ------------------------------------------------------------------
    # Authentication Tracking, Self-Protection & Security Guardian
    # ------------------------------------------------------------------
    def record_auth_attempt(self, actor: str, channel: str, success: bool, detail: str = "") -> dict[str, Any]:
        entry = {
            "id": _new_id("auth"),
            "actor": actor or "unknown",
            "channel": channel or "local",
            "success": bool(success),
            "detail": detail,
            "timestamp": _utc_now_iso(),
        }
        with self._lock:
            self._state["auth_attempts"].insert(0, entry)
            self._state["auth_attempts"] = self._state["auth_attempts"][:40]
            if not success:
                self._append_timeline_locked(
                    source="identity_security",
                    event_type="auth_failed",
                    device=channel or "Unknown",
                    severity="medium",
                    details=f"Failed authentication attempt by '{actor}' via {channel}. {detail}".strip(),
                    action_taken="Logged for monitoring.",
                )
            self._save()
        return dict(entry)

    def set_self_protection(self, enabled: bool, reason: str = "", service: Any | None = None) -> dict[str, Any]:
        with self._lock:
            self._state["self_protection_active"] = bool(enabled)
            self._state["self_protection_reason"] = (reason or "").strip() if enabled else ""
            self._state["iphone_alert_queued"] = bool(enabled)
            if enabled:
                self._append_timeline_locked(
                    source="self_protection",
                    event_type="lockdown_enabled",
                    device="All Devices",
                    severity="high",
                    details=f"Self-Protection Mode ACTIVATED. {reason or 'Restricted sensitive actions & queued iPhone alert.'}",
                    action_taken="SecurityGate tightened (MEDIUM & HIGH require owner approval); security logs preserved.",
                )
            else:
                self._append_timeline_locked(
                    source="self_protection",
                    event_type="lockdown_disabled",
                    device="All Devices",
                    severity="info",
                    details="Self-Protection Mode stood down by owner.",
                    action_taken="Standard posture monitoring resumed.",
                )
            self._save()

        if enabled and service is not None:
            gate = getattr(service, "security_gate", None)
            if gate is not None and hasattr(gate, "set_policy"):
                try:
                    gate.set_policy(require_medium_approval=True, require_high_approval=True)
                except Exception:
                    pass
            try:
                service.broadcast({"type": "security_alert", "title": "Self-Protection Mode Active", "reason": reason})
            except Exception:
                pass

        return {
            "self_protection_active": bool(enabled),
            "reason": reason if enabled else "",
            "iphone_alert_queued": bool(enabled),
        }

    def run_guardian_audit(self, service: Any | None = None) -> dict[str, Any]:
        fw = _probe_windows_firewall()
        tools = _detect_installed_tools()
        fim = self.scan_file_integrity()

        score = 100
        checks: list[dict[str, str]] = []
        recommendations: list[str] = []

        # 1. Firewall
        if fw["active"]:
            checks.append({"name": "Windows Defender Firewall", "status": "ok", "detail": fw["detail"]})
        else:
            score -= 12
            checks.append({"name": "Windows Defender Firewall", "status": "warn", "detail": fw["detail"]})
            recommendations.append("Verify Windows Defender Firewall is ON across Domain, Private, and Public profiles.")

        # 2. FIM
        if fim["status"] == "clean":
            checks.append({"name": "File Integrity (FIM)", "status": "ok", "detail": f"{fim['verified_count']} critical files verified"})
        else:
            score -= 20
            checks.append({"name": "File Integrity (FIM)", "status": "error", "detail": f"{len(fim['modified_files'])} modified file(s)"})
            recommendations.append("Inspect modified critical files before resetting the FIM baseline.")

        # 3. AI Security & SecurityGate
        with self._lock:
            posture = self._state["posture"]
            max_lvl = int(self._state["max_auto_level"])
            pending_props = len([p for p in self._state["proposals"] if p.get("status") == "pending_approval"])
            failed_auth = len([a for a in self._state["auth_attempts"][:10] if not a.get("success")])
        if max_lvl <= 2:
            checks.append({"name": "AI Permission Guard", "status": "ok", "detail": f"Posture {posture} · max auto Level {max_lvl}"})
        else:
            score -= 8
            checks.append({"name": "AI Permission Guard", "status": "warn", "detail": f"Max auto Level {max_lvl}"})
            recommendations.append("Lower max auto AI permission level to Level 1 or 2 for tighter zero-trust defence.")

        # 4. Encryption / WireGuard
        wg_ok = bool(tools.get("WireGuard"))
        checks.append({"name": "Encryption / WireGuard", "status": "ok" if wg_ok else "warn", "detail": "Installed" if wg_ok else "Not installed (LAN-only recommended)"})
        if not wg_ok:
            score -= 6
            recommendations.append("Install WireGuard for encrypted laptop ↔ iPhone connectivity outside home Wi-Fi.")

        # 5. Auth attempts
        if failed_auth > 0:
            score -= min(15, failed_auth * 5)
            checks.append({"name": "Authentication", "status": "warn", "detail": f"{failed_auth} recent failed attempt(s)"})
            recommendations.append("Review recent failed authentication attempts in the timeline.")
        else:
            checks.append({"name": "Authentication", "status": "ok", "detail": "0 recent failed attempts"})

        # 6. Optional .env hygiene check
        env_path = self.project_root / ".env"
        if env_path.exists():
            checks.append({"name": "Secret Management", "status": "ok", "detail": ".env stored locally (never expose publicly)"})
        else:
            checks.append({"name": "Secret Management", "status": "ok", "detail": "No plaintext .env detected"})

        # 7. Device security snapshot
        if service is not None and getattr(service, "device_tracker", None) is not None:
            try:
                reg = service.device_tracker.get_registry(refresh_laptop=False)
                devs = reg.get("devices") or []
                checks.append({"name": "Device Security", "status": "ok", "detail": f"{len(devs)} paired device(s) tracked"})
            except Exception:
                pass

        if pending_props > 0:
            recommendations.append(f"Review {pending_props} pending owner-approval threat response proposal(s).")
        if not recommendations:
            recommendations.append("Posture looks solid. Gradually roll out Wazuh and Suricata as your next layer.")

        final_score = max(0, min(100, score))
        grade = "A+" if final_score >= 95 else "A" if final_score >= 88 else "B" if final_score >= 75 else "C" if final_score >= 60 else "D"
        report = {
            "shield_score": final_score,
            "grade": grade,
            "checks": checks,
            "recommendations": recommendations,
            "installed_tools": tools,
            "ran_at": _utc_now_iso(),
        }
        with self._lock:
            self._state["latest_guardian"] = report
            self._save()
        return dict(report)

    def get_state(self, service: Any | None = None) -> dict[str, Any]:
        fw = _probe_windows_firewall()
        tools = _detect_installed_tools()
        devices_count = 1
        if service is not None and getattr(service, "device_tracker", None) is not None:
            try:
                reg = service.device_tracker.get_registry(refresh_laptop=False)
                devices_count = len(reg.get("devices") or []) or 1
            except Exception:
                pass

        with self._lock:
            snap = json.loads(json.dumps(self._state))

        posture_id = snap.get("posture", "C")
        posture_info = SECURITY_POSTURES.get(posture_id, SECURITY_POSTURES["C"])
        pending_proposals = [p for p in snap["proposals"] if p.get("status") == "pending_approval"]

        layers = [
            {"layer": 1, "system": "Network Firewall", "responsibility": "Blocks unauthorized network traffic", "status": fw["status"], "tech": "Windows Defender / OPNsense"},
            {"layer": 2, "system": "Intrusion Detection", "responsibility": "Detects suspicious network activity", "status": "active" if tools.get("Suricata") else "planned", "tech": "Suricata IDS"},
            {"layer": 3, "system": "Intrusion Prevention", "responsibility": "Blocks identified threats (owner-approved)", "status": "active" if tools.get("CrowdSec") else "guarded", "tech": "Suricata IPS / CrowdSec"},
            {"layer": 4, "system": "Identity Security", "responsibility": "Verifies authorized users & devices", "status": "active", "tech": "Token Auth + Owner Gate"},
            {"layer": 5, "system": "Application Security", "responsibility": "Protects ULTRON API & local services", "status": "active", "tech": "Wazuh / FIM / Input Validation"},
            {"layer": 6, "system": "Data Encryption", "responsibility": "Protects personal information in transit", "status": "active" if tools.get("WireGuard") else "local_only", "tech": "WireGuard / TLS"},
            {"layer": 7, "system": "AI Security", "responsibility": "Prevents prompt injection & unauthorized actions", "status": "active", "tech": "4-Level Permissions + Shield Scanner"},
        ]

        roadmap = [
            {**item, "installed": bool(tools.get(item["software"], False))}
            for item in ROLLOUT_ROADMAP
        ]

        return {
            "posture": posture_id,
            "posture_info": posture_info,
            "postures": list(SECURITY_POSTURES.values()),
            "max_auto_level": snap["max_auto_level"],
            "permission_levels": PERMISSION_LEVELS,
            "self_protection_active": bool(snap["self_protection_active"]),
            "self_protection_reason": snap.get("self_protection_reason", ""),
            "iphone_alert_queued": bool(snap.get("iphone_alert_queued", False)),
            "firewall": fw,
            "devices_count": devices_count,
            "layers": layers,
            "roadmap": roadmap,
            "installed_tools": tools,
            "latest_fim": snap.get("latest_fim"),
            "latest_guardian": snap.get("latest_guardian"),
            "iocs": snap["iocs"],
            "blocked_indicators": snap["blocked_indicators"],
            "auth_attempts": snap["auth_attempts"][:15],
            "timeline": snap["timeline"][:40],
            "proposals": snap["proposals"][:25],
            "pending_proposals_count": len(pending_proposals),
        }
