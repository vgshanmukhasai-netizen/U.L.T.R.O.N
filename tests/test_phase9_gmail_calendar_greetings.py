"""Phase 9 tests: Gmail, Google Calendar, Boot & Welcome-Back greetings, contextual 'read' follow-up, and session events."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import mongomock

from config.settings import UltronSettings
from core.api_server import UltronService, create_app
from core.brain import ChatMessage, UltronBrain
from core.google_workspace import (
    GoogleWorkspaceService,
    clean_sender_name,
    decode_mime_header,
    parse_ics_events,
)
from interface.session_events import (
    PBT_APMRESUMEAUTOMATIC,
    PBT_APMSUSPEND,
    WM_POWERBROADCAST,
    WM_WTSSESSION_CHANGE,
    WTS_SESSION_LOCK,
    WTS_SESSION_UNLOCK,
    WindowsSessionMonitor,
)
from memory.mongo_store import MongoMemoryStore


class _OfflineGemini:
    model_name = "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return False

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


class _OfflineOllama:
    model_name = "llama3.2"

    def probe(self, timeout: float = 0.6) -> tuple[bool, list[str]]:
        return False, []

    def list_models(self, timeout: float = 0.6) -> list[str]:
        return []

    def is_available(self) -> bool:
        return False

    def generate(self, messages: list[ChatMessage], system_prompt: str) -> str:
        raise RuntimeError("offline")


class _FakeImap:
    def __init__(self, messages: dict[bytes, bytes]) -> None:
        self._messages = messages
        self.logged_in: tuple[str, str] | None = None
        self.readonly = False

    def login(self, user: str, password: str) -> tuple[str, list]:
        self.logged_in = (user, password)
        return "OK", [b"Logged in"]

    def select(self, mailbox: str = "INBOX", readonly: bool = False) -> tuple[str, list]:
        self.readonly = readonly
        return "OK", [b"2"]

    def search(self, charset, *criteria) -> tuple[str, list]:
        ids = b" ".join(self._messages.keys())
        return "OK", [ids]

    def fetch(self, uid: bytes, query: str) -> tuple[str, list]:
        assert "BODY.PEEK" in query
        return "OK", [(b"1 (BODY[HEADER]", self._messages[uid])]

    def logout(self) -> tuple[str, list]:
        return "BYE", []


def test_mime_header_ics_parsing_and_imap_fetch(tmp_path: Path) -> None:
    # 1. MIME header decoding & sender cleanup
    assert decode_mime_header("=?utf-8?B?VUxUUk9OIFRlYW0=?=") == "ULTRON Team"
    assert clean_sender_name('"GitHub Notifications" <notifications@github.com>') == "GitHub Notifications"
    assert clean_sender_name("<alerts@bank.example>") == "alerts"

    # 2. ICS calendar parsing: timed, all-day, and daily recurring RRULE events
    now_local = datetime(2026, 12, 8, 9, 0, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    ics = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:ULTRON Architecture\r\n"
        "  Review\r\n"
        "DTSTART:20261208T103000\r\n"
        "DTEND:20261208T113000\r\n"
        "LOCATION:Lab 1\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Project Demo Day\r\n"
        "DTSTART;VALUE=DATE:20261208\r\n"
        "DTEND;VALUE=DATE:20261209\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Daily Standup\r\n"
        "DTSTART:20261201T150000\r\n"
        "DTEND:20261201T153000\r\n"
        "RRULE:FREQ=DAILY\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    events = parse_ics_events(ics, now_local=now_local, hours_ahead=24)
    summaries = [e.summary for e in events]
    assert "Project Demo Day" in summaries
    assert "ULTRON Architecture Review" in summaries
    assert "Daily Standup" in summaries
    arch = next(e for e in events if e.summary == "ULTRON Architecture Review")
    assert arch.start_label == "Today at 10:30 AM"
    assert arch.location == "Lab 1"

    # 3. Mocked IMAP unread emails (using BODY.PEEK so unread state stays intact)
    fake_imap = _FakeImap(
        {
            b"101": b"From: GitHub <notifications@github.com>\r\nSubject: =?utf-8?Q?PR_#42_Merged?=\r\nDate: Tue, 8 Dec 2026 08:00:00 +0530\r\n\r\n",
            b"102": b"From: CodeTantra <noreply@codetantra.com>\r\nSubject: New Lab Assignment Posted\r\nDate: Tue, 8 Dec 2026 08:15:00 +0530\r\n\r\n",
        }
    )
    settings = UltronSettings(
        gmail_address="shannu@gmail.com",
        gmail_app_password="abcd efgh ijkl mnop",
        google_calendar_ics_url="https://calendar.google.com/calendar/ical/test/basic.ics",
    )
    gw = GoogleWorkspaceService(
        settings=settings,
        env_path=tmp_path / ".env",
        imap_factory=lambda host, port: fake_imap,
        http_get=lambda url, **kw: SimpleNamespace(text=ics, raise_for_status=lambda: None),
    )

    count, emails, err = gw.fetch_unread_emails(limit=6, force_refresh=True)
    assert err is None
    assert fake_imap.readonly is True
    assert count == 2
    assert emails[0].sender == "CodeTantra"
    assert emails[0].subject == "New Lab Assignment Posted"
    assert emails[1].subject == "PR #42 Merged"

    # 4. Boot vs Welcome-Back greetings include unread count & calendar events
    boot = gw.build_briefing_summary(operator_name="Shannu", mode="boot", now=now_local)
    assert "Good morning, Shannu!" in boot["text"]
    assert "2 new emails in your Gmail" in boot["text"]
    assert "say 'read'" in boot["text"]
    assert "On your calendar:" in boot["text"]
    assert boot["has_unread_offer"] is True

    welcome = gw.build_briefing_summary(operator_name="Shannu", mode="welcome_back", now=now_local)
    assert "welcome back" in welcome["text"].lower()
    assert "2 new emails" in welcome["text"]


def test_gmail_calendar_api_and_contextual_read_command(tmp_path: Path) -> None:
    fake_imap = _FakeImap(
        {
            b"11": b"From: Google <no-reply@accounts.google.com>\r\nSubject: Security Alert\r\n\r\n",
            b"12": b"From: LeetCode <hello@leetcode.com>\r\nSubject: Weekly Contest 430\r\n\r\n",
        }
    )
    now_local = datetime.now().astimezone()
    ev_dt = (now_local + timedelta(hours=2)).strftime("%Y%m%dT%H%M%S")
    ev_end = (now_local + timedelta(hours=3)).strftime("%Y%m%dT%H%M%S")
    ics = (
        "BEGIN:VCALENDAR\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:AI Systems Sync\r\n"
        f"DTSTART:{ev_dt}\r\n"
        f"DTEND:{ev_end}\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )

    settings = UltronSettings(
        gemini_api_key="",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_screen_watch_enabled=False,
    )
    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name=f"ultron_phase9_{tmp_path.name}",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    brain = UltronBrain(
        settings=settings,
        gemini_provider=_OfflineGemini(),
        ollama_provider=_OfflineOllama(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=brain,
        start_wake_listener=False,
        start_warmup=False,
        start_screen_watcher=False,
    )
    service.tts.enabled = False
    service.google_workspace._env_path = tmp_path / ".env"
    service.google_workspace._imap_factory = lambda host, port: fake_imap
    service.google_workspace._http_get = lambda url, **kw: SimpleNamespace(text=ics, raise_for_status=lambda: None)

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        # 1. Configure Gmail + Calendar via /api/google/configure (saved to temp .env, masked in status)
        r_cfg = client.post(
            "/api/google/configure",
            json={
                "gmail_address": "shannu@gmail.com",
                "gmail_app_password": "abcd efgh ijkl mnop",
                "calendar_ics_url": "https://calendar.google.com/calendar/ical/secret/basic.ics",
                "save_to_env": True,
            },
        )
        assert r_cfg.status_code == 200
        assert r_cfg.json()["ok"] is True
        assert r_cfg.json()["status"]["gmail_connected"] is True
        assert r_cfg.json()["status"]["calendar_connected"] is True
        assert r_cfg.json()["status"]["unread_count"] == 2
        assert r_cfg.json()["status"]["upcoming_events_count"] == 1

        env_text = (tmp_path / ".env").read_text(encoding="utf-8")
        assert "GMAIL_ADDRESS=shannu@gmail.com" in env_text
        assert "GMAIL_APP_PASSWORD=abcdefghijklmnop" in env_text

        # Status endpoint never leaks raw password or secret ICS URL
        r_status = client.get("/api/google/status")
        assert r_status.status_code == 200
        assert "abcdefghijklmnop" not in r_status.text
        assert "secret/basic.ics" not in r_status.text

        # 2. Trigger boot briefing -> announces 2 unread emails + calendar event
        r_brief = client.post("/api/google/briefing", json={"mode": "boot"})
        assert r_brief.status_code == 200
        assert "2 new emails" in r_brief.json()["briefing"]["text"]
        assert "AI Systems Sync" in r_brief.json()["briefing"]["text"]

        # 3. User simply says/types "read" -> reads unread email titles & senders!
        r_read = client.post("/api/chat", json={"message": "read"})
        assert r_read.status_code == 200
        content = r_read.json()["assistant"]["content"]
        assert "LeetCode — Weekly Contest 430" in content
        assert "Google — Security Alert" in content

        # 4. Explicit Gmail & Calendar chat queries
        r_count = client.post("/api/chat", json={"message": "how many new emails do i have"})
        assert r_count.status_code == 200
        assert "2 new unread emails" in r_count.json()["assistant"]["content"]

        r_cal = client.post("/api/chat", json={"message": "check my calendar"})
        assert r_cal.status_code == 200
        assert "AI Systems Sync" in r_cal.json()["assistant"]["content"]

        # 5. REST endpoints /api/google/emails and /api/google/calendar
        assert client.get("/api/google/emails").json()["unread_count"] == 2
        assert client.get("/api/google/calendar").json()["events"][0]["summary"] == "AI Systems Sync"


def test_windows_session_monitor_suspend_resume_and_debounce() -> None:
    clock = [100.0]
    reasons: list[str] = []
    monitor = WindowsSessionMonitor(debounce_seconds=15.0, time_fn=lambda: clock[0])
    monitor.resumed.connect(reasons.append)

    assert monitor.handle_win_message(WM_POWERBROADCAST, PBT_APMSUSPEND) == "away"
    assert monitor.handle_win_message(WM_WTSSESSION_CHANGE, WTS_SESSION_LOCK) == "away"

    # Resume + unlock firing together within 1s must debounce to a single welcome-back event
    assert monitor.handle_win_message(WM_POWERBROADCAST, PBT_APMRESUMEAUTOMATIC) == "resumed"
    clock[0] = 100.5
    assert monitor.handle_win_message(WM_WTSSESSION_CHANGE, WTS_SESSION_UNLOCK) is None
    assert reasons == ["power_resume"]

    # After debounce window passes, next unlock triggers again
    clock[0] = 120.0
    assert monitor.handle_win_message(WM_WTSSESSION_CHANGE, WTS_SESSION_UNLOCK) == "resumed"
    assert reasons == ["power_resume", "session_unlock"]


def test_gmail_auth_failure_diagnostics_and_oauth_preference(tmp_path: Path) -> None:
    import json as _json

    class _FailingImap:
        def login(self, user: str, password: str):
            raise Exception("b'[AUTHENTICATIONFAILED] Invalid credentials (Failure)'")

        def logout(self):
            return "BYE", []

    ics = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"
    token_path = tmp_path / "google_token.json"
    settings = UltronSettings(
        gemini_api_key="",
        ultron_voice_enabled=False,
        ultron_wake_enabled=False,
        ultron_screen_watch_enabled=False,
        gmail_address="vgshanmukhasai@klh.edu.in",
        gmail_app_password="twentycharpassword12",
        google_calendar_ics_url="https://calendar.google.com/calendar/ical/secret/basic.ics",
        google_oauth_token_path=str(token_path),
        google_oauth_credentials_path=str(tmp_path / "missing_creds.json"),
    )

    store = MongoMemoryStore(
        uri="mongodb://localhost:27017",
        db_name=f"ultron_phase9_diag_{tmp_path.name}",
        fallback_path=tmp_path / "fallback.json",
        client=mongomock.MongoClient(),
    )
    service = UltronService(
        settings=settings,
        memory_store=store,
        brain=UltronBrain(settings=settings, gemini_provider=_OfflineGemini(), ollama_provider=_OfflineOllama()),
        start_wake_listener=False,
        start_warmup=False,
        start_screen_watcher=False,
    )
    service.tts.enabled = False
    service.google_workspace._env_path = tmp_path / ".env"
    service.google_workspace._imap_factory = lambda host, port: _FailingImap()
    service.google_workspace._http_get = lambda url, **kw: SimpleNamespace(
        text=ics,
        json=lambda: (
            {"messages": [{"id": "m1"}], "resultSizeEstimate": 1}
            if "messages?" in url or url.endswith("/messages")
            else {
                "payload": {
                    "headers": [
                        {"name": "From", "value": "Registrar <registrar@klh.edu.in>"},
                        {"name": "Subject", "value": "Exam Timetable Released"},
                    ]
                }
            }
        ),
        raise_for_status=lambda: None,
    )

    app = create_app(service=service, static_dir=tmp_path / "no_ui")
    with TestClient(app) as client:
        # 1. Bad 20-char IMAP password fails Gmail clearly while Calendar stays connected
        r_cfg = client.post(
            "/api/google/configure",
            json={
                "gmail_address": "vgshanmukhasai@klh.edu.in",
                "gmail_app_password": "twentycharpassword12",
                "calendar_ics_url": "https://calendar.google.com/calendar/ical/secret/basic.ics",
                "save_to_env": True,
            },
        )
        assert r_cfg.status_code == 200
        body = r_cfg.json()
        assert body["ok"] is False
        st = body["status"]
        assert st["gmail_configured"] is True
        assert st["gmail_connected"] is False
        assert "16-letter" in st["gmail_error"]
        assert "OAuth2" in st["gmail_error"]
        assert "@klh.edu.in" in st["gmail_error"]
        assert st["calendar_connected"] is True
        assert st["calendar_error"] is None

        # 2. Starting OAuth without client credentials fails gracefully with guidance
        r_oauth = client.post("/api/google/oauth/start")
        assert r_oauth.status_code == 200
        assert r_oauth.json()["ok"] is False
        assert "Client ID" in r_oauth.json()["error"]

        # 3. Once OAuth token exists, Gmail connects via OAuth even with bad IMAP password in .env
        token_path.write_text(
            _json.dumps({"access_token": "ya29.fake-token", "refresh_token": "1//fake-refresh"}),
            encoding="utf-8",
        )
        r_emails = client.get("/api/google/emails")
        assert r_emails.status_code == 200
        assert r_emails.json()["error"] is None
        assert r_emails.json()["unread_count"] == 1
        assert r_emails.json()["emails"][0]["subject"] == "Exam Timetable Released"
        st2 = client.get("/api/google/status").json()
        assert st2["gmail_connected"] is True
        assert st2["gmail_method"] == "oauth"
