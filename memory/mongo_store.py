"""MongoDB long-term memory store with automatic local JSON fallback."""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from threading import RLock
from typing import Any, Literal

from pydantic import BaseModel, Field
from pymongo import DESCENDING, MongoClient
from pymongo.errors import PyMongoError

_log = logging.getLogger("ultron.memory")


class MemoryStatus(BaseModel):
    """Health and storage summary for ULTRON's long-term memory backend."""

    backend: Literal["mongodb", "local_json"]
    connected: bool
    uri: str
    database: str
    facts_count: int
    messages_count: int
    error: str | None = None


class UserProfile(BaseModel):
    """Persistent operator identity, facts, and preferences."""

    operator_name: str = "Shannu"
    role: str = "System Administrator"
    facts: list[str] = Field(default_factory=list)
    preferences: dict[str, str] = Field(default_factory=dict)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MongoMemoryStore:
    """Stores operator profile, conversations, and action logs in MongoDB with JSON fallback."""

    _PROFILE_DOC_ID = "default_operator"

    def __init__(
        self,
        uri: str = "mongodb://localhost:27017",
        db_name: str = "ultron_os",
        fallback_path: Path | None = None,
        client: Any = None,
    ) -> None:
        self._uri = uri
        self._db_name = db_name
        self._fallback_path = fallback_path or (Path(__file__).resolve().parent.parent / "data" / "memory_fallback.json")
        self._lock = RLock()
        self._backend: Literal["mongodb", "local_json"] = "local_json"
        self._error: str | None = None
        self._client: Any = None
        self._db: Any = None

        self._connect(client)

    def _connect(self, injected_client: Any = None) -> None:
        try:
            client = injected_client or MongoClient(self._uri, serverSelectionTimeoutMS=2000)
            client.admin.command("ping")
            self._client = client
            self._db = client[self._db_name]
            self._backend = "mongodb"
            self._error = None
            _log.info("Connected to MongoDB memory store (%s/%s)", self._uri, self._db_name)
        except (PyMongoError, OSError, Exception) as exc:
            self._client = None
            self._db = None
            self._backend = "local_json"
            self._error = str(exc)
            _log.warning("MongoDB unavailable (%s); using local JSON fallback at %s", exc, self._fallback_path)
            self._ensure_fallback_file()

    def _ensure_fallback_file(self) -> None:
        self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
        if not self._fallback_path.exists():
            initial = {
                "profile": UserProfile().model_dump(mode="json"),
                "conversations": [],
                "action_logs": [],
            }
            self._fallback_path.write_text(json.dumps(initial, indent=2), encoding="utf-8")

    def _read_fallback(self) -> dict[str, Any]:
        self._ensure_fallback_file()
        try:
            data = json.loads(self._fallback_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {
            "profile": UserProfile().model_dump(mode="json"),
            "conversations": [],
            "action_logs": [],
        }

    def _write_fallback(self, data: dict[str, Any]) -> None:
        self._ensure_fallback_file()
        self._fallback_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _fallback_to_local(self, exc: Exception) -> None:
        self._backend = "local_json"
        self._error = str(exc)
        self._db = None
        _log.warning("Switching memory store to local JSON fallback: %s", exc)

    def get_profile(self) -> UserProfile:
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    doc = self._db["user_profile"].find_one({"_id": self._PROFILE_DOC_ID})
                    if not doc:
                        profile = UserProfile()
                        self._save_mongo_profile(profile)
                        return profile
                    return UserProfile(
                        operator_name=doc.get("operator_name", "Shannu"),
                        role=doc.get("role", "System Administrator"),
                        facts=list(doc.get("facts", [])),
                        preferences=dict(doc.get("preferences", {})),
                        updated_at=doc.get("updated_at") or datetime.now(timezone.utc),
                    )
                except PyMongoError as exc:
                    self._fallback_to_local(exc)

            data = self._read_fallback()
            return UserProfile.model_validate(data.get("profile", {}))

    def _save_mongo_profile(self, profile: UserProfile) -> None:
        payload = profile.model_dump()
        self._db["user_profile"].update_one(
            {"_id": self._PROFILE_DOC_ID},
            {"$set": payload},
            upsert=True,
        )

    def _save_profile(self, profile: UserProfile) -> UserProfile:
        profile.updated_at = datetime.now(timezone.utc)
        if self._backend == "mongodb" and self._db is not None:
            try:
                self._save_mongo_profile(profile)
                return profile
            except PyMongoError as exc:
                self._fallback_to_local(exc)

        data = self._read_fallback()
        data["profile"] = profile.model_dump(mode="json")
        self._write_fallback(data)
        return profile

    def set_operator_name(self, name: str) -> UserProfile:
        cleaned = name.strip()
        with self._lock:
            profile = self.get_profile()
            if cleaned:
                profile.operator_name = cleaned
            return self._save_profile(profile)

    def add_fact(self, fact: str) -> UserProfile:
        cleaned = " ".join(fact.strip().split())
        with self._lock:
            profile = self.get_profile()
            if cleaned and not any(existing.lower() == cleaned.lower() for existing in profile.facts):
                profile.facts.append(cleaned)
                return self._save_profile(profile)
            return profile

    def remove_fact(self, keyword: str) -> int:
        needle = keyword.strip().lower()
        if not needle:
            return 0
        with self._lock:
            profile = self.get_profile()
            kept = [fact for fact in profile.facts if needle not in fact.lower()]
            removed = len(profile.facts) - len(kept)
            if removed > 0:
                profile.facts = kept
                self._save_profile(profile)
            return removed

    def set_preference(self, key: str, value: str) -> UserProfile:
        clean_key = key.strip().lower()
        clean_val = value.strip()
        with self._lock:
            profile = self.get_profile()
            if clean_key and clean_val:
                profile.preferences[clean_key] = clean_val
                return self._save_profile(profile)
            return profile

    def save_message(
        self,
        role: str,
        content: str,
        provider: str = "",
        model: str = "",
    ) -> None:
        entry = {
            "role": role,
            "content": content,
            "provider": provider,
            "model": model,
            "timestamp": datetime.now(timezone.utc),
        }
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    self._db["conversations"].insert_one(dict(entry))
                    return
                except PyMongoError as exc:
                    self._fallback_to_local(exc)

            data = self._read_fallback()
            conversations = list(data.get("conversations", []))
            conversations.append({**entry, "timestamp": entry["timestamp"].isoformat()})
            data["conversations"] = conversations[-500:]
            self._write_fallback(data)

    def get_recent_messages(self, limit: int = 12) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    cursor = (
                        self._db["conversations"]
                        .find({}, {"_id": 0})
                        .sort([("timestamp", DESCENDING), ("_id", DESCENDING)])
                        .limit(limit)
                    )
                    rows = list(cursor)
                    rows.reverse()
                    return rows
                except PyMongoError as exc:
                    self._fallback_to_local(exc)

            data = self._read_fallback()
            conversations = list(data.get("conversations", []))
            return conversations[-limit:]

    def log_action(
        self,
        action_name: str,
        risk_level: str,
        approved: bool,
        target: str,
        result: str,
    ) -> None:
        entry = {
            "action_name": action_name,
            "risk_level": risk_level,
            "approved": approved,
            "target": target,
            "result": result,
            "timestamp": datetime.now(timezone.utc),
        }
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    self._db["action_logs"].insert_one(dict(entry))
                    return
                except PyMongoError as exc:
                    self._fallback_to_local(exc)

            data = self._read_fallback()
            logs = list(data.get("action_logs", []))
            logs.append({**entry, "timestamp": entry["timestamp"].isoformat()})
            data["action_logs"] = logs[-500:]
            self._write_fallback(data)

    def get_status(self) -> MemoryStatus:
        with self._lock:
            profile = self.get_profile()
            messages_count = 0
            if self._backend == "mongodb" and self._db is not None:
                try:
                    messages_count = int(self._db["conversations"].count_documents({}))
                    return MemoryStatus(
                        backend="mongodb",
                        connected=True,
                        uri=self._uri,
                        database=self._db_name,
                        facts_count=len(profile.facts),
                        messages_count=messages_count,
                        error=None,
                    )
                except PyMongoError as exc:
                    self._fallback_to_local(exc)

            data = self._read_fallback()
            messages_count = len(data.get("conversations", []))
            return MemoryStatus(
                backend="local_json",
                connected=False,
                uri=self._uri,
                database=self._db_name,
                facts_count=len(profile.facts),
                messages_count=messages_count,
                error=self._error,
            )

    def ensure_admin_profile(self, admin_name: str = "Shannu") -> UserProfile:
        """Ensure the OS System Administrator record is stored cleanly in memory."""
        clean_admin = admin_name.strip() or "Shannu"
        admin_fact = f"{clean_admin} is the System Administrator of this Windows OS."
        with self._lock:
            profile = self.get_profile()
            changed = False
            if profile.operator_name.strip().lower() in {"", "operator"}:
                profile.operator_name = clean_admin
                changed = True
            if profile.role != "System Administrator":
                profile.role = "System Administrator"
                changed = True
            if profile.preferences.get("admin") != clean_admin:
                profile.preferences["admin"] = clean_admin
                changed = True
            if profile.preferences.get("role") != "System Administrator":
                profile.preferences["role"] = "System Administrator"
                changed = True
            if profile.preferences.get("youtube_music") != "https://music.youtube.com/":
                profile.preferences["youtube_music"] = "https://music.youtube.com/"
                changed = True
            if not any(f.lower() == admin_fact.lower() for f in profile.facts):
                profile.facts.insert(0, admin_fact)
                changed = True
            return self._save_profile(profile) if changed else profile

    def get_autonomous_state(self) -> dict[str, Any]:
        """Load persisted scheduled tasks & birthday wish tracking from MongoDB/fallback."""
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    doc = self._db["autonomous_state"].find_one({"_id": "scheduler"}, {"_id": 0})
                    if isinstance(doc, dict):
                        return doc
                except PyMongoError as exc:
                    self._fallback_to_local(exc)
            data = self._read_fallback()
            state = data.get("autonomous_state")
            return dict(state) if isinstance(state, dict) else {}

    def save_autonomous_state(self, state: dict[str, Any]) -> None:
        """Persist scheduled tasks & birthday wish state to MongoDB/fallback."""
        payload = dict(state or {})
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    self._db["autonomous_state"].update_one(
                        {"_id": "scheduler"},
                        {"$set": payload},
                        upsert=True,
                    )
                    return
                except PyMongoError as exc:
                    self._fallback_to_local(exc)
            data = self._read_fallback()
            data["autonomous_state"] = payload
            self._write_fallback(data)

    def get_prediction_state(self) -> dict[str, Any]:
        """Load persisted behavioral prediction transitions and habits from MongoDB/fallback."""
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    doc = self._db["prediction_state"].find_one({"_id": "predictor"}, {"_id": 0})
                    if isinstance(doc, dict):
                        return doc
                except PyMongoError as exc:
                    self._fallback_to_local(exc)
            data = self._read_fallback()
            state = data.get("prediction_state")
            return dict(state) if isinstance(state, dict) else {}

    def save_prediction_state(self, state: dict[str, Any]) -> None:
        """Persist behavioral prediction transitions and habits to MongoDB/fallback."""
        payload = dict(state or {})
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    self._db["prediction_state"].update_one(
                        {"_id": "predictor"},
                        {"$set": payload},
                        upsert=True,
                    )
                    return
                except PyMongoError as exc:
                    self._fallback_to_local(exc)
            data = self._read_fallback()
            data["prediction_state"] = payload
            self._write_fallback(data)

    def get_yt_track(self, query: str) -> dict[str, str] | None:
        """Look up a previously cached YouTube Music track URL in MongoDB/fallback."""
        key = " ".join((query or "").strip().lower().split())
        if not key:
            return None
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    doc = self._db["yt_music_tracks"].find_one({"_id": key}, {"_id": 0})
                    if isinstance(doc, dict) and doc.get("url"):
                        return {k: str(v) for k, v in doc.items()}
                except PyMongoError as exc:
                    self._fallback_to_local(exc)
            data = self._read_fallback()
            tracks = data.get("yt_music_tracks", {})
            if isinstance(tracks, dict) and isinstance(tracks.get(key), dict) and tracks[key].get("url"):
                return {k: str(v) for k, v in tracks[key].items()}
        return None

    def save_yt_track(self, query: str, video_id: str, url: str, label: str = "") -> None:
        """Cache a resolved YouTube Music track in MongoDB/fallback for instant playback."""
        key = " ".join((query or "").strip().lower().split())
        if not key or not url:
            return
        entry = {
            "video_id": video_id,
            "url": url,
            "label": label or query.strip(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            if self._backend == "mongodb" and self._db is not None:
                try:
                    self._db["yt_music_tracks"].update_one(
                        {"_id": key},
                        {"$set": entry},
                        upsert=True,
                    )
                    return
                except PyMongoError as exc:
                    self._fallback_to_local(exc)
            data = self._read_fallback()
            tracks = data.get("yt_music_tracks")
            if not isinstance(tracks, dict):
                tracks = {}
            tracks[key] = entry
            data["yt_music_tracks"] = tracks
            self._write_fallback(data)

    def format_memory_context(self) -> str:
        profile = self.get_profile()
        parts: list[str] = [f"System Administrator: {profile.operator_name} ({profile.role})"]
        if profile.preferences:
            prefs = ", ".join(f"{k}={v}" for k, v in profile.preferences.items())
            parts.append(f"Admin Preferences: {prefs}")
        if profile.facts:
            facts = "; ".join(profile.facts[-20:])
            parts.append(f"Remembered Facts: {facts}")
        return " | ".join(parts)
