"""Persistent behavioral & contextual next-action prediction engine for ULTRON."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import re
from threading import RLock
from typing import TYPE_CHECKING, Any, Literal
import uuid

from pydantic import BaseModel, Field

from automation.windows_control import classify_powershell_risk
from core.security import RiskLevel

if TYPE_CHECKING:
    from memory.mongo_store import MongoMemoryStore

_log = logging.getLogger("ultron.predictor")

_DESTRUCTIVE_TOOLS: frozenset[str] = frozenset(
    {
        "shutdown_pc",
        "restart_pc",
        "sleep_pc",
        "lock_screen",
        "delete_path",
        "control_remote_system",
    }
)


def is_safe_for_auto_execution(actions: list[dict[str, Any]]) -> bool:
    """Return True only when every action in the plan is non-destructive."""
    if not actions:
        return False
    for item in actions:
        if not isinstance(item, dict):
            return False
        tool = str(item.get("tool") or "").strip().lower()
        if not tool or tool in _DESTRUCTIVE_TOOLS:
            return False
        if tool == "run_powershell":
            args = item.get("args") if isinstance(item.get("args"), dict) else {}
            cmd = str(args.get("command") or args.get("cmd") or "")
            if classify_powershell_risk(cmd) == RiskLevel.HIGH:
                return False
    return True


def normalize_window_context(window_title: str) -> str:
    """Map an active Windows window title into a clean behavioral context bucket."""
    lower = (window_title or "").strip().lower()
    if not lower:
        return "desktop"
    if "codetantra" in lower or "code tantra" in lower:
        return "codetantra"
    if "youtube music" in lower or "music.youtube" in lower:
        return "youtube_music"
    if "youtube" in lower:
        return "youtube"
    if "github" in lower:
        return "github"
    if "leetcode" in lower:
        return "leetcode"
    if "visual studio code" in lower or re.search(r"\bvs\s*code\b", lower):
        return "vscode"
    if "chrome" in lower:
        return "chrome"
    if "edge" in lower:
        return "edge"
    if "firefox" in lower:
        return "firefox"
    if "brave" in lower:
        return "brave"
    if "powershell" in lower or "windows terminal" in lower or "command prompt" in lower or "cmd.exe" in lower:
        return "terminal"
    if "notepad" in lower:
        return "notepad"
    if "file explorer" in lower or "explorer" in lower:
        return "explorer"
    slug = re.sub(r"[^a-z0-9]+", "_", lower).strip("_")
    return (slug.split("_")[0] or "desktop")[:24]


def _time_bucket(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


class PredictedAction(BaseModel):
    """Ranked next-action prediction produced by ActionPredictor."""

    prediction_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    action_key: str
    title: str
    reason: str
    confidence: float
    source: Literal["learned_habit", "sequence", "time_routine", "context_prior", "vision"]
    actions: list[dict[str, Any]] = Field(default_factory=list)
    safe_for_auto: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


_CONTEXT_PRIORS: dict[str, list[dict[str, Any]]] = {
    "codetantra": [
        {
            "action_key": "prior_codetantra_solve",
            "title": "Inspect & solve current CodeTantra problem",
            "reason": "You are in CodeTantra — I can inspect the screen and help write the solution.",
            "confidence": 0.72,
            "actions": [{"tool": "analyze_screen", "args": {"question": "Read the CodeTantra coding problem and draft the complete solution."}}],
        },
        {
            "action_key": "prior_open_vscode",
            "title": "Open VS Code to test locally",
            "reason": "Useful when testing CodeTantra solutions locally before submitting.",
            "confidence": 0.61,
            "actions": [{"tool": "open_app", "args": {"app_key": "vscode"}}],
        },
    ],
    "vscode": [
        {
            "action_key": "prior_vscode_pytest",
            "title": "Run pytest suite in workspace",
            "reason": "Verify your recent edits in VS Code with automated tests.",
            "confidence": 0.70,
            "actions": [{"tool": "run_powershell", "args": {"command": ".venv\\Scripts\\pytest.exe -q"}}],
        },
        {
            "action_key": "prior_vscode_inspect",
            "title": "Inspect screen for compiler or test errors",
            "reason": "Spot and resolve diagnostics directly from your active VS Code window.",
            "confidence": 0.63,
            "actions": [{"tool": "analyze_screen", "args": {"question": "Check the VS Code editor/terminal for any errors and suggest the fix."}}],
        },
    ],
    "chrome": [
        {
            "action_key": "prior_chrome_codetantra",
            "title": "Open CodeTantra in Chrome",
            "reason": "Jump straight to your CodeTantra coding workspace.",
            "confidence": 0.66,
            "actions": [{"tool": "open_url", "args": {"url": "https://www.codetantra.com", "browser": "chrome"}}],
        },
        {
            "action_key": "prior_chrome_ytmusic",
            "title": "Open your YouTube Music",
            "reason": "Put on background focus music while browsing.",
            "confidence": 0.60,
            "actions": [{"tool": "play_yt_music", "args": {"query": ""}}],
        },
    ],
    "terminal": [
        {
            "action_key": "prior_terminal_inspect",
            "title": "Diagnose terminal output on screen",
            "reason": "Read the latest command output or traceback and suggest next fix.",
            "confidence": 0.69,
            "actions": [{"tool": "analyze_screen", "args": {"question": "Inspect the terminal output on screen and explain the next step."}}],
        },
    ],
    "default": [
        {
            "action_key": "prior_sys_report",
            "title": "Check live system telemetry",
            "reason": "Quick CPU, RAM, battery, and network health snapshot.",
            "confidence": 0.64,
            "actions": [{"tool": "get_system_report", "args": {}}],
        },
        {
            "action_key": "prior_open_vscode",
            "title": "Launch Visual Studio Code",
            "reason": "Jump back into coding.",
            "confidence": 0.60,
            "actions": [{"tool": "open_app", "args": {"app_key": "vscode"}}],
        },
        {
            "action_key": "prior_play_music",
            "title": "Play focus music on YouTube Music",
            "reason": "Open your signed-in YouTube Music account.",
            "confidence": 0.58,
            "actions": [{"tool": "play_yt_music", "args": {"query": ""}}],
        },
    ],
}


class ActionPredictor:
    """Learns Markov action sequences, window habits, and feedback calibration to predict next actions."""

    def __init__(self, memory_store: "MongoMemoryStore | None" = None) -> None:
        self._memory_store = memory_store
        self._lock = RLock()
        self._transitions: dict[str, dict[str, float]] = {}
        self._window_habits: dict[str, dict[str, float]] = {}
        self._time_habits: dict[str, dict[str, float]] = {}
        self._action_catalog: dict[str, dict[str, Any]] = {}
        self._stats: dict[str, int] = {"accepted": 0, "rejected": 0, "auto_executed": 0}
        self._timeline: list[str] = []
        self._last_action_key: str = ""
        self._last_context: str = ""
        self._latest_predictions: dict[str, PredictedAction] = {}
        self._load_state()

    def _load_state(self) -> None:
        if self._memory_store is None:
            return
        try:
            raw = self._memory_store.get_prediction_state()
        except Exception as exc:
            _log.warning("Could not load prediction state: %s", exc)
            return
        if not isinstance(raw, dict):
            return
        if isinstance(raw.get("transitions"), dict):
            self._transitions = {
                str(k): {str(ak): float(v) for ak, v in val.items()}
                for k, val in raw["transitions"].items()
                if isinstance(val, dict)
            }
        if isinstance(raw.get("window_habits"), dict):
            self._window_habits = {
                str(k): {str(ak): float(v) for ak, v in val.items()}
                for k, val in raw["window_habits"].items()
                if isinstance(val, dict)
            }
        if isinstance(raw.get("time_habits"), dict):
            self._time_habits = {
                str(k): {str(ak): float(v) for ak, v in val.items()}
                for k, val in raw["time_habits"].items()
                if isinstance(val, dict)
            }
        if isinstance(raw.get("action_catalog"), dict):
            self._action_catalog = {
                str(k): dict(val)
                for k, val in raw["action_catalog"].items()
                if isinstance(val, dict)
            }
        if isinstance(raw.get("stats"), dict):
            for stat_k in ("accepted", "rejected", "auto_executed"):
                self._stats[stat_k] = int(raw["stats"].get(stat_k, 0) or 0)
        if isinstance(raw.get("timeline"), list):
            self._timeline = [str(item) for item in raw["timeline"][-12:]]
        self._last_action_key = str(raw.get("last_action_key") or "")
        self._last_context = str(raw.get("last_context") or "")

    def _save_state(self) -> None:
        if self._memory_store is None:
            return
        payload = {
            "transitions": self._transitions,
            "window_habits": self._window_habits,
            "time_habits": self._time_habits,
            "action_catalog": self._action_catalog,
            "stats": dict(self._stats),
            "timeline": list(self._timeline[-12:]),
            "last_action_key": self._last_action_key,
            "last_context": self._last_context,
        }
        try:
            self._memory_store.save_prediction_state(payload)
        except Exception as exc:
            _log.warning("Could not persist prediction state: %s", exc)

    def record_window(self, window_title: str, now: datetime | None = None) -> str:
        norm = normalize_window_context(window_title)
        with self._lock:
            self._last_context = f"win:{norm}"
            entry = f"win:{norm}"
            if not self._timeline or self._timeline[-1] != entry:
                self._timeline.append(entry)
                self._timeline = self._timeline[-12:]
        return norm

    def record_action(
        self,
        action_key: str,
        title: str,
        actions: list[dict[str, Any]],
        context_window: str = "",
        now: datetime | None = None,
    ) -> None:
        clean_key = re.sub(r"[^a-z0-9_]+", "_", (action_key or "").strip().lower()).strip("_")
        if not clean_key or not actions:
            return
        norm_win = normalize_window_context(context_window)
        bucket = _time_bucket(now)

        with self._lock:
            existing = self._action_catalog.get(clean_key, {})
            self._action_catalog[clean_key] = {
                "title": title.strip() or existing.get("title") or clean_key,
                "actions": list(actions),
                "count": int(existing.get("count", 0)) + 1,
                "accepted": int(existing.get("accepted", 0)),
                "rejected": int(existing.get("rejected", 0)),
                "last_used": datetime.now(timezone.utc).isoformat(),
            }

            if self._last_action_key and self._last_action_key != clean_key:
                trans = self._transitions.setdefault(self._last_action_key, {})
                trans[clean_key] = float(trans.get(clean_key, 0.0)) + 1.0

            win_ctx = f"win:{norm_win}"
            win_trans = self._transitions.setdefault(win_ctx, {})
            win_trans[clean_key] = float(win_trans.get(clean_key, 0.0)) + 1.0

            wh = self._window_habits.setdefault(norm_win, {})
            wh[clean_key] = float(wh.get(clean_key, 0.0)) + 1.0

            th = self._time_habits.setdefault(bucket, {})
            th[clean_key] = float(th.get(clean_key, 0.0)) + 1.0

            self._last_action_key = clean_key
            self._timeline.append(clean_key)
            self._timeline = self._timeline[-12:]
            self._save_state()

    def record_feedback(
        self,
        action_key: str,
        accepted: bool,
        auto_executed: bool = False,
    ) -> dict[str, Any]:
        clean_key = re.sub(r"[^a-z0-9_]+", "_", (action_key or "").strip().lower()).strip("_")
        with self._lock:
            if accepted:
                self._stats["accepted"] += 1
                if auto_executed:
                    self._stats["auto_executed"] += 1
            else:
                self._stats["rejected"] += 1

            if clean_key and clean_key in self._action_catalog:
                cat = self._action_catalog[clean_key]
                if accepted:
                    cat["accepted"] = int(cat.get("accepted", 0)) + 1
                else:
                    cat["rejected"] = int(cat.get("rejected", 0)) + 1

            if clean_key and not accepted:
                for table in (self._transitions, self._window_habits, self._time_habits):
                    for bucket_map in table.values():
                        if clean_key in bucket_map:
                            bucket_map[clean_key] = round(float(bucket_map[clean_key]) * 0.7, 4)

            self._save_state()
            return self.get_metrics()

    @staticmethod
    def _share(table: dict[str, dict[str, float]], key: str, candidate: str) -> float:
        bucket = table.get(key)
        if not bucket:
            return 0.0
        total = sum(max(0.0, float(v)) for v in bucket.values())
        if total <= 0.0:
            return 0.0
        val = max(0.0, float(bucket.get(candidate, 0.0)))
        if val <= 0.0:
            return 0.0
        # Smooth with count strength so repeated observations gain higher certainty
        strength = min(1.0, total / 3.0)
        return (val / total) * (0.55 + 0.45 * strength)

    def predict_next(
        self,
        active_window: str = "",
        recent_summary: str = "",
        limit: int = 3,
        now: datetime | None = None,
    ) -> list[PredictedAction]:
        norm_win = normalize_window_context(active_window)
        bucket = _time_bucket(now)
        max_items = max(1, min(8, int(limit)))

        with self._lock:
            scored: list[PredictedAction] = []
            used_keys: set[str] = set()

            for action_key, meta in self._action_catalog.items():
                actions = list(meta.get("actions") or [])
                if not actions:
                    continue
                seq_share = (
                    self._share(self._transitions, self._last_action_key, action_key)
                    if self._last_action_key and self._last_action_key != action_key
                    else 0.0
                )
                win_trans_share = self._share(self._transitions, f"win:{norm_win}", action_key)
                win_share = self._share(self._window_habits, norm_win, action_key)
                time_share = self._share(self._time_habits, bucket, action_key)

                raw_score = 0.42 * seq_share + 0.20 * win_trans_share + 0.22 * win_share + 0.16 * time_share
                if raw_score <= 0.01:
                    continue

                acc = float(meta.get("accepted", 0))
                rej = float(meta.get("rejected", 0))
                precision_factor = (acc + 2.0) / (acc + rej + 2.5)
                conf = min(0.98, max(0.25, (0.38 + 0.62 * raw_score) * precision_factor))

                if seq_share >= max(win_share, time_share) and seq_share > 0:
                    source: Literal["learned_habit", "sequence", "time_routine", "context_prior", "vision"] = "sequence"
                    reason = f"Usually follows '{self._last_action_key.replace('_', ' ')}'."
                elif win_share >= time_share and win_share > 0:
                    source = "learned_habit"
                    reason = f"Frequent habit when working in {norm_win}."
                else:
                    source = "time_routine"
                    reason = f"Common {bucket} routine."

                if recent_summary and norm_win in recent_summary.lower():
                    conf = min(0.98, conf + 0.04)

                pred = PredictedAction(
                    action_key=action_key,
                    title=str(meta.get("title") or action_key),
                    reason=reason,
                    confidence=round(conf, 3),
                    source=source,
                    actions=actions,
                    safe_for_auto=is_safe_for_auto_execution(actions),
                )
                scored.append(pred)
                used_keys.add(action_key)

            scored.sort(key=lambda p: p.confidence, reverse=True)
            results = scored[:max_items]

            if len(results) < max_items:
                priors = list(_CONTEXT_PRIORS.get(norm_win, [])) + list(_CONTEXT_PRIORS["default"])
                for item in priors:
                    if len(results) >= max_items:
                        break
                    key = item["action_key"]
                    if key in used_keys:
                        continue
                    cat_meta = self._action_catalog.get(key)
                    conf = float(item["confidence"])
                    if cat_meta:
                        acc = float(cat_meta.get("accepted", 0))
                        rej = float(cat_meta.get("rejected", 0))
                        conf = min(0.95, max(0.20, conf * ((acc + 2.0) / (acc + rej + 2.5))))
                    actions = list(item["actions"])
                    results.append(
                        PredictedAction(
                            action_key=key,
                            title=str(item["title"]),
                            reason=str(item["reason"]),
                            confidence=round(conf, 3),
                            source="context_prior",
                            actions=actions,
                            safe_for_auto=is_safe_for_auto_execution(actions),
                        )
                    )
                    used_keys.add(key)

            for pred in results:
                self._latest_predictions[pred.prediction_id] = pred
            if len(self._latest_predictions) > 60:
                recent_keys = list(self._latest_predictions.keys())[-30:]
                self._latest_predictions = {k: self._latest_predictions[k] for k in recent_keys}

            return results

    def get_prediction(self, prediction_id: str) -> PredictedAction | None:
        with self._lock:
            return self._latest_predictions.get(prediction_id)

    def format_context_for_vision(self, active_window: str = "") -> str:
        with self._lock:
            trail = " -> ".join(self._timeline[-6:]) if self._timeline else "none"
        preds = self.predict_next(active_window=active_window, limit=3)
        top_str = ", ".join(f"{p.title} ({int(round(p.confidence * 100))}%)" for p in preds)
        return f"Recent trail: [{trail}] | Top learned next-action candidates: {top_str}"

    def get_metrics(self) -> dict[str, Any]:
        with self._lock:
            acc = self._stats["accepted"]
            rej = self._stats["rejected"]
            total_fb = acc + rej
            precision_pct = round((acc / total_fb) * 100.0, 1) if total_fb > 0 else 100.0
            trans_count = sum(len(v) for v in self._transitions.values())
            return {
                "learned_actions": len(self._action_catalog),
                "learned_transitions": trans_count,
                "accepted": acc,
                "rejected": rej,
                "auto_executed": self._stats["auto_executed"],
                "precision_pct": precision_pct,
                "recent_timeline": list(self._timeline[-6:]),
            }
