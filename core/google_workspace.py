"""Gmail & Google Calendar integration (IMAP + OAuth2 + Secret iCal) for ULTRON."""

from __future__ import annotations

import base64
from datetime import date, datetime, time as dt_time, timedelta, timezone
import email
from email.header import decode_header
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import imaplib
import json
import logging
from pathlib import Path
import re
import secrets
import threading
from threading import RLock
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import parse_qs, quote, urlencode
import webbrowser

import httpx
from pydantic import BaseModel

if TYPE_CHECKING:
    from config.settings import UltronSettings

_log = logging.getLogger("ultron.google_workspace")

_WELCOME_BACK_LINES: tuple[str, ...] = (
    "Welcome back, {name}! Great to see you again.",
    "Hey, welcome back {name}! Ready to pick right back up whenever you are.",
    "Welcome back, {name}! Hope you had a good break.",
    "Good to have you back, {name}! All systems are warm and ready.",
)


class EmailItem(BaseModel):
    """Lightweight unread email header summary."""

    uid: str
    sender: str
    subject: str
    date_str: str = ""


class CalendarEvent(BaseModel):
    """Upcoming Google Calendar event summary."""

    summary: str
    start_iso: str
    start_label: str
    end_iso: str = ""
    location: str = ""
    all_day: bool = False


def decode_mime_header(value: str) -> str:
    """Decode an RFC 2047 MIME-encoded header into clean Unicode text."""
    raw = (value or "").strip()
    if not raw:
        return ""
    parts: list[str] = []
    for chunk, charset in decode_header(raw):
        if isinstance(chunk, bytes):
            enc = charset or "utf-8"
            try:
                parts.append(chunk.decode(enc, errors="replace"))
            except LookupError:
                parts.append(chunk.decode("utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def clean_sender_name(from_header: str) -> str:
    """Extract a crisp friendly display name or email username from a From header."""
    decoded = decode_mime_header(from_header)
    if not decoded:
        return "Unknown sender"
    match = re.match(r'^\s*"?([^"<]+?)"?\s*<([^>]+)>\s*$', decoded)
    if match:
        name = match.group(1).strip().strip('"').strip("'")
        if name:
            return name
        addr = match.group(2).strip()
        return addr.split("@", 1)[0] or addr
    angle = re.search(r"<([^>]+)>", decoded)
    addr = angle.group(1).strip() if angle else decoded.strip()
    if "@" in addr:
        return addr.split("@", 1)[0] or addr
    return decoded


def _unescape_ics_text(val: str) -> str:
    return (
        val.replace("\\n", " ")
        .replace("\\N", " ")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
        .strip()
    )


def _unfold_ics_lines(ics_text: str) -> list[str]:
    normalized = (ics_text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for raw_line in normalized.split("\n"):
        if raw_line.startswith((" ", "\t")) and lines:
            lines[-1] += raw_line[1:]
        else:
            lines.append(raw_line)
    return lines


def _parse_ics_datetime(raw_val: str, local_tz: Any) -> tuple[datetime | None, bool]:
    val = (raw_val or "").strip()
    if not val:
        return None, False
    if re.fullmatch(r"\d{8}", val):
        dt = datetime.strptime(val, "%Y%m%d").replace(tzinfo=local_tz)
        return dt, True
    if re.fullmatch(r"\d{8}T\d{6}Z", val):
        dt_utc = datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return dt_utc.astimezone(local_tz), False
    if re.fullmatch(r"\d{8}T\d{6}", val):
        dt_loc = datetime.strptime(val, "%Y%m%dT%H%M%S").replace(tzinfo=local_tz)
        return dt_loc, False
    return None, False


def _format_event_label(start_dt: datetime, now_local: datetime, all_day: bool) -> str:
    today = now_local.date()
    ev_date = start_dt.date()
    if all_day:
        if ev_date == today:
            return "All day today"
        if ev_date == today + timedelta(days=1):
            return "All day tomorrow"
        return f"All day {start_dt.strftime('%b %d')}"

    time_str = start_dt.strftime("%I:%M %p").lstrip("0")
    if ev_date == today:
        return f"Today at {time_str}"
    if ev_date == today + timedelta(days=1):
        return f"Tomorrow at {time_str}"
    return f"{start_dt.strftime('%a %b %d')} at {time_str}"


def _parse_rrule(rrule_str: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in (rrule_str or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().upper()] = v.strip()
    return out


def _expand_rrule_starts(
    base_start: datetime,
    all_day: bool,
    rrule_str: str,
    window_start: datetime,
    window_end: datetime,
    local_tz: Any,
) -> list[datetime]:
    rule = _parse_rrule(rrule_str)
    freq = rule.get("FREQ", "").upper()
    if freq not in {"DAILY", "WEEKLY", "YEARLY"}:
        return [base_start]

    interval = max(1, int(rule.get("INTERVAL", "1") or "1"))
    max_count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else 500
    until_dt: datetime | None = None
    if rule.get("UNTIL"):
        parsed_until, until_all_day = _parse_ics_datetime(rule["UNTIL"], local_tz)
        if parsed_until is not None:
            if until_all_day:
                parsed_until = parsed_until + timedelta(hours=23, minutes=59, seconds=59)
            until_dt = parsed_until

    occurrences: list[datetime] = []
    cur = base_start
    produced = 0

    # Fast-forward daily/weekly recurrence close to window_start
    if cur < window_start - timedelta(days=2) and freq in {"DAILY", "WEEKLY"}:
        step_days = interval if freq == "DAILY" else 7 * interval
        delta_days = (window_start.date() - cur.date()).days - 1
        if delta_days > 0:
            jumps = delta_days // step_days
            if jumps > 0 and (produced + jumps) < max_count:
                cur = cur + timedelta(days=jumps * step_days)
                produced += jumps

    while produced < max_count and cur <= window_end:
        if until_dt is not None and cur > until_dt:
            break
        if cur >= window_start or (all_day and cur.date() >= window_start.date()):
            occurrences.append(cur)
        produced += 1
        if freq == "DAILY":
            cur = cur + timedelta(days=interval)
        elif freq == "WEEKLY":
            cur = cur + timedelta(days=7 * interval)
        elif freq == "YEARLY":
            target_year = cur.year + interval
            try:
                cur = cur.replace(year=target_year)
            except ValueError:
                cur = cur.replace(year=target_year, day=28)

    return occurrences


def parse_ics_events(
    ics_text: str,
    now_local: datetime | None = None,
    hours_ahead: int = 24,
) -> list[CalendarEvent]:
    """Parse an RFC 5545 .ics calendar feed into chronological upcoming CalendarEvents."""
    ref_now = now_local or datetime.now().astimezone()
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=datetime.now().astimezone().tzinfo)
    local_tz = ref_now.tzinfo
    window_end = ref_now + timedelta(hours=max(1, int(hours_ahead)))

    events_raw: list[dict[str, str]] = []
    current: dict[str, str] | None = None

    for line in _unfold_ics_lines(ics_text):
        stripped = line.strip()
        if stripped == "BEGIN:VEVENT":
            current = {}
            continue
        if stripped == "END:VEVENT":
            if current is not None:
                events_raw.append(current)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        key_part, val_part = line.split(":", 1)
        prop_name = key_part.split(";", 1)[0].strip().upper()
        if prop_name in {"SUMMARY", "DTSTART", "DTEND", "LOCATION", "RRULE", "STATUS"}:
            current[prop_name] = val_part.strip()

    parsed_events: list[tuple[datetime, CalendarEvent]] = []
    for raw in events_raw:
        if raw.get("STATUS", "").upper() == "CANCELLED":
            continue
        summary = _unescape_ics_text(raw.get("SUMMARY", "")) or "Untitled Event"
        location = _unescape_ics_text(raw.get("LOCATION", ""))
        base_start, all_day = _parse_ics_datetime(raw.get("DTSTART", ""), local_tz)
        if base_start is None:
            continue

        base_end, _ = _parse_ics_datetime(raw.get("DTEND", ""), local_tz)
        duration = (base_end - base_start) if (base_end is not None and base_end > base_start) else (
            timedelta(days=1) if all_day else timedelta(hours=1)
        )

        if raw.get("RRULE"):
            starts = _expand_rrule_starts(base_start, all_day, raw["RRULE"], ref_now - timedelta(hours=1), window_end, local_tz)
        else:
            starts = [base_start]

        for occ_start in starts:
            occ_end = occ_start + duration
            if all_day:
                day_end = datetime.combine(occ_start.date(), dt_time(23, 59, 59), tzinfo=local_tz)
                in_window = (occ_start <= window_end) and (day_end >= ref_now)
            else:
                in_window = (occ_end >= ref_now) and (occ_start <= window_end)
            if not in_window:
                continue

            parsed_events.append(
                (
                    occ_start,
                    CalendarEvent(
                        summary=summary,
                        start_iso=occ_start.isoformat(),
                        start_label=_format_event_label(occ_start, ref_now, all_day),
                        end_iso=occ_end.isoformat(),
                        location=location,
                        all_day=all_day,
                    ),
                )
            )

    parsed_events.sort(key=lambda item: item[0])
    return [ev for _, ev in parsed_events]


def update_env_file(env_path: Path, updates: dict[str, str]) -> None:
    """Update or append key=value entries in a .env file without clobbering existing keys."""
    clean_updates = {k: str(v).replace("\n", "").replace("\r", "") for k, v in updates.items()}
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in clean_updates:
                new_lines.append(f"{key}={clean_updates[key]}")
                seen.add(key)
                continue
        new_lines.append(line)

    for key, val in clean_updates.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")

    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


class GoogleWorkspaceService:
    """Connects ULTRON to Shannu's Gmail (IMAP / OAuth2) and Google Calendar (iCal / OAuth2)."""

    def __init__(
        self,
        settings: "UltronSettings",
        env_path: Path | None = None,
        imap_factory: Any = None,
        http_get: Any = None,
        http_post: Any = None,
    ) -> None:
        self._settings = settings
        self._env_path = env_path or (settings.base_dir / ".env")
        self._imap_factory = imap_factory or imaplib.IMAP4_SSL
        self._http_get = http_get or httpx.get
        self._http_post = http_post or httpx.post
        self._lock = RLock()

        self._cached_unread_count: int = 0
        self._cached_emails: list[EmailItem] = []
        self._cached_events: list[CalendarEvent] = []
        self._last_sync_at: str = ""
        self._last_error: str | None = None
        self._gmail_verified: bool = False
        self._gmail_error: str | None = None
        self._calendar_verified: bool = False
        self._calendar_error: str | None = None
        self._welcome_idx: int = -1

    def _resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self._settings.base_dir / p)

    def _resolve_oauth_client(self) -> tuple[str, str]:
        client_id = str(getattr(self._settings, "google_oauth_client_id", "") or "").strip()
        client_secret = str(getattr(self._settings, "google_oauth_client_secret", "") or "").strip()
        if client_id and client_secret:
            return client_id, client_secret
        creds_path = self._resolve_path(self._settings.google_oauth_credentials_path)
        if creds_path.exists():
            try:
                creds = json.loads(creds_path.read_text(encoding="utf-8"))
                installed = creds.get("installed") or creds.get("web") or {}
                client_id = client_id or str(installed.get("client_id") or "").strip()
                client_secret = client_secret or str(installed.get("client_secret") or "").strip()
            except Exception:
                pass
        return client_id, client_secret

    @staticmethod
    def _format_gmail_error(exc: Exception, addr: str, pw: str) -> str:
        raw = str(exc)
        low = raw.lower()
        clean_pw = (pw or "").strip().strip('"').strip("'").replace(" ", "")
        if "getaddrinfo" in low or "timed out" in low or "connect" in low or "network" in low:
            return "Cannot reach Gmail right now (check your internet connection)."
        if "application-specific password" in low or (clean_pw and (len(clean_pw) != 16 or not clean_pw.isalpha())):
            domain_note = ""
            if addr and not addr.lower().endswith("@gmail.com"):
                domain_note = (
                    f" Since '{addr}' is a college/Workspace account, your organization may block IMAP App Passwords—"
                    "use Sign in with Google (OAuth2) below if App Passwords aren't available."
                )
            return (
                "Google rejected that password: IMAP requires a 16-letter Google App Password "
                "(not your normal login password and not a 20-character key). Enable 2-Step Verification and generate one at "
                "https://myaccount.google.com/apppasswords, or connect via Sign in with Google (OAuth2)."
                + domain_note
            )
        if "authenticationfailed" in low or "invalid credentials" in low or "web login required" in low:
            return (
                f"Gmail authentication failed for '{addr}'. Verify your 16-letter App Password, confirm IMAP is enabled in Gmail settings, "
                "or connect via Sign in with Google (OAuth2)."
            )
        return f"Gmail sync error: {raw}"

    def _has_oauth_token(self) -> bool:
        tok_path = self._resolve_path(self._settings.google_oauth_token_path)
        return tok_path.exists()

    def _get_oauth_access_token(self) -> str | None:
        tok_path = self._resolve_path(self._settings.google_oauth_token_path)
        if not tok_path.exists():
            return None
        try:
            data = json.loads(tok_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None

        access_token = str(data.get("token") or data.get("access_token") or "").strip()
        refresh_token = str(data.get("refresh_token") or "").strip()
        client_id = str(data.get("client_id") or "").strip()
        client_secret = str(data.get("client_secret") or "").strip()

        if (not client_id or not client_secret) and self._resolve_path(self._settings.google_oauth_credentials_path).exists():
            try:
                creds = json.loads(self._resolve_path(self._settings.google_oauth_credentials_path).read_text(encoding="utf-8"))
                installed = creds.get("installed") or creds.get("web") or {}
                client_id = client_id or str(installed.get("client_id") or "")
                client_secret = client_secret or str(installed.get("client_secret") or "")
            except Exception:
                pass

        expiry_raw = str(data.get("expiry") or "").strip()
        needs_refresh = not access_token
        if expiry_raw:
            try:
                exp_dt = datetime.fromisoformat(expiry_raw.replace("Z", "+00:00"))
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt <= datetime.now(timezone.utc) + timedelta(minutes=2):
                    needs_refresh = True
            except ValueError:
                pass

        if needs_refresh and refresh_token and client_id and client_secret:
            try:
                resp = self._http_post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                    timeout=8.0,
                )
                resp.raise_for_status()
                refreshed = resp.json()
                if refreshed.get("access_token"):
                    access_token = str(refreshed["access_token"])
                    expires_in = int(refreshed.get("expires_in", 3600))
                    data["token"] = access_token
                    data["access_token"] = access_token
                    data["expiry"] = (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()
                    tok_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            except Exception as exc:
                _log.warning("OAuth2 token refresh failed: %s", exc)
        return access_token or None

    def is_gmail_configured(self) -> bool:
        return bool(
            (self._settings.gmail_address.strip() and self._settings.gmail_app_password.strip())
            or self._has_oauth_token()
        )

    def is_calendar_configured(self) -> bool:
        return bool(self._settings.google_calendar_ics_url.strip() or self._has_oauth_token())

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            gmail_cfg = self.is_gmail_configured()
            cal_cfg = self.is_calendar_configured()
            oauth_id, oauth_secret = self._resolve_oauth_client()
            if self._has_oauth_token():
                gmail_method = "oauth"
            elif self._settings.gmail_address.strip() and self._settings.gmail_app_password.strip():
                gmail_method = "imap"
            else:
                gmail_method = "none"
            combined_errs = [e for e in (self._gmail_error, self._calendar_error) if e]
            last_error = "; ".join(combined_errs) if combined_errs else self._last_error
            return {
                "gmail_configured": gmail_cfg,
                "gmail_connected": bool(gmail_cfg and self._gmail_verified and not self._gmail_error),
                "gmail_method": gmail_method,
                "gmail_error": self._gmail_error,
                "calendar_configured": cal_cfg,
                "calendar_connected": bool(cal_cfg and self._calendar_verified and not self._calendar_error),
                "calendar_error": self._calendar_error,
                "oauth_ready": bool(oauth_id and oauth_secret),
                "gmail_address": self._settings.gmail_address.strip(),
                "unread_count": self._cached_unread_count,
                "cached_emails_count": len(self._cached_emails),
                "upcoming_events_count": len(self._cached_events),
                "last_sync_at": self._last_sync_at,
                "last_error": last_error,
                "greet_on_boot": self._settings.ultron_greet_on_boot,
                "welcome_back_on_resume": self._settings.ultron_welcome_back_on_resume,
            }

    def configure(
        self,
        gmail_address: str | None = None,
        gmail_app_password: str | None = None,
        calendar_ics_url: str | None = None,
        save_to_env: bool = True,
        oauth_client_id: str | None = None,
        oauth_client_secret: str | None = None,
    ) -> dict[str, Any]:
        updates: dict[str, str] = {}
        with self._lock:
            if gmail_address is not None:
                self._settings.gmail_address = gmail_address.strip()
                updates["GMAIL_ADDRESS"] = self._settings.gmail_address
            if gmail_app_password is not None and gmail_app_password.strip():
                cleaned_pw = gmail_app_password.strip().strip('"').strip("'").replace(" ", "")
                self._settings.gmail_app_password = cleaned_pw
                updates["GMAIL_APP_PASSWORD"] = cleaned_pw
            if calendar_ics_url is not None:
                self._settings.google_calendar_ics_url = calendar_ics_url.strip()
                updates["GOOGLE_CALENDAR_ICS_URL"] = self._settings.google_calendar_ics_url
            if oauth_client_id is not None and oauth_client_id.strip():
                self._settings.google_oauth_client_id = oauth_client_id.strip()
                updates["GOOGLE_OAUTH_CLIENT_ID"] = self._settings.google_oauth_client_id
            if oauth_client_secret is not None and oauth_client_secret.strip():
                self._settings.google_oauth_client_secret = oauth_client_secret.strip()
                updates["GOOGLE_OAUTH_CLIENT_SECRET"] = self._settings.google_oauth_client_secret

        if save_to_env and updates:
            update_env_file(self._env_path, updates)

        gmail_error: str | None = None
        cal_error: str | None = None
        if self.is_gmail_configured():
            _, _, gmail_error = self.fetch_unread_emails(limit=5, force_refresh=True)
        if self.is_calendar_configured():
            _, cal_error = self.fetch_calendar_events(hours_ahead=24, force_refresh=True)

        errors = [e for e in (gmail_error, cal_error) if e]
        with self._lock:
            self._last_error = "; ".join(errors) if errors else None
        return {
            "ok": len(errors) == 0,
            "error": "; ".join(errors) if errors else None,
            "status": self.get_status(),
        }

    def start_oauth_login(
        self,
        open_browser: bool = True,
        timeout_seconds: float = 120.0,
    ) -> dict[str, Any]:
        """Run a loopback PKCE OAuth2 login flow in the user's browser for Gmail & Calendar."""
        client_id, client_secret = self._resolve_oauth_client()
        if not client_id or not client_secret:
            err = (
                "Add a Google OAuth Desktop Client ID & Secret (or place data/google_credentials.json) "
                "first before starting Sign in with Google."
            )
            return {"ok": False, "error": err, "status": self.get_status()}

        code_verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        expected_state = secrets.token_urlsafe(24)

        result_box: dict[str, str] = {}
        done_event = threading.Event()

        class _CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                query = self.path.split("?", 1)[1] if "?" in self.path else ""
                params = parse_qs(query)
                if params.get("state", [""])[0] == expected_state:
                    if "code" in params:
                        result_box["code"] = params["code"][0]
                    if "error" in params:
                        result_box["error"] = params["error"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                html_msg = (
                    "<html><body style='background:#0a0a0d;color:#f2ece1;font-family:sans-serif;text-align:center;padding:60px'>"
                    "<h2 style='color:#ffb830'>ULTRON Google Connection Complete</h2>"
                    "<p>You can close this tab and return to ULTRON OS.</p></body></html>"
                )
                self.wfile.write(html_msg.encode("utf-8"))
                done_event.set()

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        server = HTTPServer(("127.0.0.1", 0), _CallbackHandler)
        port = server.server_address[1]
        redirect_uri = f"http://127.0.0.1:{port}/"
        server_thread = threading.Thread(
            target=lambda: server.handle_request(),
            daemon=True,
            name="ultron-google-oauth",
        )
        server_thread.start()

        auth_params = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/calendar.readonly",
                "access_type": "offline",
                "prompt": "consent",
                "state": expected_state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{auth_params}"
        if open_browser:
            webbrowser.open(auth_url)

        try:
            if not done_event.wait(timeout=max(5.0, float(timeout_seconds))):
                return {"ok": False, "error": "Google sign-in timed out before completing.", "auth_url": auth_url, "status": self.get_status()}
        finally:
            try:
                server.server_close()
            except Exception:
                pass

        if result_box.get("error"):
            return {"ok": False, "error": f"Google sign-in error: {result_box['error']}", "status": self.get_status()}

        code = result_box.get("code")
        if not code:
            return {"ok": False, "error": "No authorization code returned from Google.", "status": self.get_status()}

        try:
            tok_resp = self._http_post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                timeout=10.0,
            )
            tok_resp.raise_for_status()
            tok_data = tok_resp.json()
            access_token = str(tok_data.get("access_token") or "").strip()
            if not access_token:
                return {"ok": False, "error": "Token response did not include access_token.", "status": self.get_status()}
            expires_in = int(tok_data.get("expires_in", 3600))
            saved_payload = {
                "token": access_token,
                "access_token": access_token,
                "refresh_token": str(tok_data.get("refresh_token") or "").strip(),
                "client_id": client_id,
                "client_secret": client_secret,
                "expiry": (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat(),
            }
            tok_path = self._resolve_path(self._settings.google_oauth_token_path)
            tok_path.parent.mkdir(parents=True, exist_ok=True)
            tok_path.write_text(json.dumps(saved_payload, indent=2), encoding="utf-8")
        except Exception as exc:
            return {"ok": False, "error": f"Failed exchanging Google OAuth code: {exc}", "status": self.get_status()}

        _, _, gmail_err = self.fetch_unread_emails(limit=5, force_refresh=True)
        _, cal_err = self.fetch_calendar_events(hours_ahead=24, force_refresh=True)
        errs = [e for e in (gmail_err, cal_err) if e]
        return {
            "ok": len(errs) == 0,
            "error": "; ".join(errs) if errs else None,
            "status": self.get_status(),
        }

    def disconnect_oauth(self) -> dict[str, Any]:
        tok_path = self._resolve_path(self._settings.google_oauth_token_path)
        if tok_path.exists():
            try:
                tok_path.unlink()
            except Exception as exc:
                return {"ok": False, "error": str(exc), "status": self.get_status()}
        with self._lock:
            self._gmail_verified = False
            self._gmail_error = None
            if not self._settings.google_calendar_ics_url.strip():
                self._calendar_verified = False
                self._calendar_error = None
        return {"ok": True, "status": self.get_status()}

    def _fetch_unread_imap(self, limit: int) -> tuple[int, list[EmailItem]]:
        addr = self._settings.gmail_address.strip()
        pw = self._settings.gmail_app_password.strip().strip('"').strip("'").replace(" ", "")
        client = self._imap_factory("imap.gmail.com", 993)
        try:
            client.login(addr, pw)
            client.select("INBOX", readonly=True)
            typ, data = client.search(None, "UNSEEN")
            if typ != "OK" or not data:
                return 0, []
            raw_ids = data[0].split() if isinstance(data[0], (bytes, bytearray)) else str(data[0]).split()
            total = len(raw_ids)
            if total == 0:
                return 0, []

            target_ids = list(reversed(raw_ids[-max(1, limit) :]))
            items: list[EmailItem] = []
            for uid in target_ids:
                uid_str = uid.decode("ascii", errors="ignore") if isinstance(uid, (bytes, bytearray)) else str(uid)
                ftyp, msg_data = client.fetch(uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if ftyp != "OK" or not msg_data:
                    continue
                raw_header = b""
                for part in msg_data:
                    if isinstance(part, tuple) and len(part) >= 2 and isinstance(part[1], (bytes, bytearray)):
                        raw_header = bytes(part[1])
                        break
                if not raw_header:
                    continue
                msg = email.message_from_bytes(raw_header)
                sender = clean_sender_name(msg.get("From", ""))
                subject = decode_mime_header(msg.get("Subject", "")) or "(No subject)"
                date_str = decode_mime_header(msg.get("Date", ""))
                items.append(EmailItem(uid=uid_str, sender=sender, subject=subject, date_str=date_str))
            return total, items
        finally:
            try:
                client.logout()
            except Exception:
                pass

    def _fetch_unread_oauth(self, token: str, limit: int) -> tuple[int, list[EmailItem]]:
        headers = {"Authorization": f"Bearer {token}"}
        list_resp = self._http_get(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            params={"q": "is:unread in:inbox", "maxResults": max(1, limit)},
            headers=headers,
            timeout=8.0,
        )
        list_resp.raise_for_status()
        payload = list_resp.json()
        msgs = payload.get("messages") or []
        total = int(payload.get("resultSizeEstimate") or len(msgs))
        items: list[EmailItem] = []
        for m in msgs[:limit]:
            mid = str(m.get("id") or "")
            if not mid:
                continue
            detail_resp = self._http_get(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}",
                params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
                headers=headers,
                timeout=8.0,
            )
            detail_resp.raise_for_status()
            hdrs = {
                str(h.get("name", "")).lower(): str(h.get("value", ""))
                for h in (detail_resp.json().get("payload", {}).get("headers") or [])
            }
            items.append(
                EmailItem(
                    uid=mid,
                    sender=clean_sender_name(hdrs.get("from", "")),
                    subject=decode_mime_header(hdrs.get("subject", "")) or "(No subject)",
                    date_str=decode_mime_header(hdrs.get("date", "")),
                )
            )
        return total, items

    def fetch_unread_emails(
        self,
        limit: int = 8,
        force_refresh: bool = False,
    ) -> tuple[int, list[EmailItem], str | None]:
        if not self.is_gmail_configured():
            with self._lock:
                self._gmail_verified = False
                self._gmail_error = None
            return 0, [], "Gmail is not connected yet."
        if not force_refresh:
            with self._lock:
                if self._last_sync_at and self._gmail_verified and (self._cached_emails or self._cached_unread_count == 0):
                    return self._cached_unread_count, list(self._cached_emails[:limit]), None

        addr = self._settings.gmail_address.strip()
        pw = self._settings.gmail_app_password.strip()
        try:
            if self._has_oauth_token():
                token = self._get_oauth_access_token()
                if not token:
                    raise RuntimeError("Google OAuth token unavailable or expired.")
                total, items = self._fetch_unread_oauth(token, limit)
            elif addr and pw:
                total, items = self._fetch_unread_imap(limit)
            else:
                return 0, [], "Gmail credentials not configured."

            with self._lock:
                self._cached_unread_count = total
                self._cached_emails = items
                self._last_sync_at = datetime.now(timezone.utc).isoformat()
                self._gmail_verified = True
                self._gmail_error = None
                self._last_error = self._calendar_error
            return total, items, None
        except Exception as exc:
            err = self._format_gmail_error(exc, addr, pw) if not self._has_oauth_token() else f"Gmail OAuth sync error: {exc}"
            _log.warning("Gmail sync error: %s", exc)
            with self._lock:
                self._gmail_verified = False
                self._gmail_error = err
                self._last_error = "; ".join(e for e in (self._gmail_error, self._calendar_error) if e) or None
            return self._cached_unread_count, list(self._cached_emails[:limit]), err

    def fetch_calendar_events(
        self,
        hours_ahead: int = 24,
        force_refresh: bool = False,
        now_local: datetime | None = None,
    ) -> tuple[list[CalendarEvent], str | None]:
        if not self.is_calendar_configured():
            with self._lock:
                self._calendar_verified = False
                self._calendar_error = None
            return [], "Google Calendar is not connected yet."
        if not force_refresh:
            with self._lock:
                if self._last_sync_at and self._calendar_verified and self._cached_events:
                    return list(self._cached_events), None

        try:
            events: list[CalendarEvent] = []
            ics_url = self._settings.google_calendar_ics_url.strip()
            if ics_url:
                resp = self._http_get(ics_url, timeout=8.0, follow_redirects=True)
                resp.raise_for_status()
                events = parse_ics_events(resp.text, now_local=now_local, hours_ahead=hours_ahead)
            else:
                token = self._get_oauth_access_token()
                if not token:
                    return [], "Google OAuth token unavailable."
                ref_now = now_local or datetime.now().astimezone()
                t_min = quote(ref_now.isoformat())
                t_max = quote((ref_now + timedelta(hours=max(1, hours_ahead))).isoformat())
                resp = self._http_get(
                    f"https://www.googleapis.com/calendar/v3/calendars/primary/events?singleEvents=true&orderBy=startTime&timeMin={t_min}&timeMax={t_max}",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=8.0,
                )
                resp.raise_for_status()
                for item in resp.json().get("items") or []:
                    start_obj = item.get("start") or {}
                    end_obj = item.get("end") or {}
                    all_day = "date" in start_obj and "dateTime" not in start_obj
                    raw_start = str(start_obj.get("dateTime") or start_obj.get("date") or "")
                    if not raw_start:
                        continue
                    dt_start = datetime.fromisoformat(raw_start.replace("Z", "+00:00"))
                    if dt_start.tzinfo is None:
                        dt_start = dt_start.replace(tzinfo=ref_now.tzinfo)
                    dt_start_local = dt_start.astimezone(ref_now.tzinfo)
                    events.append(
                        CalendarEvent(
                            summary=str(item.get("summary") or "Untitled Event"),
                            start_iso=dt_start_local.isoformat(),
                            start_label=_format_event_label(dt_start_local, ref_now, all_day),
                            end_iso=str(end_obj.get("dateTime") or end_obj.get("date") or ""),
                            location=str(item.get("location") or ""),
                            all_day=all_day,
                        )
                    )

            with self._lock:
                self._cached_events = events
                self._last_sync_at = datetime.now(timezone.utc).isoformat()
                self._calendar_verified = True
                self._calendar_error = None
                self._last_error = self._gmail_error
            return events, None
        except Exception as exc:
            err = f"Calendar sync error: {exc}"
            _log.warning(err)
            with self._lock:
                self._calendar_verified = False
                self._calendar_error = err
                self._last_error = "; ".join(e for e in (self._gmail_error, self._calendar_error) if e) or None
            return list(self._cached_events), err

    def format_email_titles(
        self,
        emails: list[EmailItem] | None = None,
        total_count: int | None = None,
        limit: int = 6,
    ) -> str:
        with self._lock:
            items = list(emails if emails is not None else self._cached_emails)[:limit]
            total = total_count if total_count is not None else max(self._cached_unread_count, len(items))
        if not items:
            return "You have no unread emails to read right now, Shannu."
        header = (
            f"Here are your {len(items)} newest unread email titles (out of {total} total):"
            if total > len(items)
            else f"Here are your {len(items)} unread email title{'s' if len(items) != 1 else ''}:"
        )
        lines = [f"{idx}. {item.sender} — {item.subject}" for idx, item in enumerate(items, start=1)]
        return header + "\n" + "\n".join(lines)

    def format_calendar_summary(
        self,
        events: list[CalendarEvent] | None = None,
        limit: int = 5,
    ) -> str:
        with self._lock:
            items = list(events if events is not None else self._cached_events)[:limit]
        if not items:
            return "Your Google Calendar is clear for the next 24 hours, Shannu."
        lines = [
            f"{idx}. {ev.summary} ({ev.start_label}" + (f" · {ev.location}" if ev.location else "") + ")"
            for idx, ev in enumerate(items, start=1)
        ]
        return "Upcoming on your Google Calendar:\n" + "\n".join(lines)

    def _next_welcome_line(self, name: str) -> str:
        with self._lock:
            self._welcome_idx = (self._welcome_idx + 1) % len(_WELCOME_BACK_LINES)
            template = _WELCOME_BACK_LINES[self._welcome_idx]
        return template.format(name=name)

    def build_briefing_summary(
        self,
        operator_name: str = "Shannu",
        mode: Literal["boot", "welcome_back", "manual"] = "boot",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        name = (operator_name or "Shannu").strip() or "Shannu"
        cur = now or datetime.now()
        hour = cur.hour
        period = "Good morning" if 5 <= hour < 12 else ("Good afternoon" if 12 <= hour < 17 else "Good evening")

        if mode == "welcome_back":
            parts = [self._next_welcome_line(name)]
        elif mode == "boot":
            parts = [f"{period}, {name}! System freshly booted and all cores are online."]
        else:
            parts = [f"Here's your live Gmail and Calendar briefing, {name}."]

        unread_count = 0
        emails: list[EmailItem] = []
        events: list[CalendarEvent] = []
        has_unread_offer = False

        if self.is_gmail_configured():
            unread_count, emails, gmail_err = self.fetch_unread_emails(limit=6, force_refresh=True)
            if gmail_err:
                parts.append("I couldn't reach Gmail just now — check your connection or app password in Settings.")
            elif unread_count > 0:
                has_unread_offer = True
                noun = "email" if unread_count == 1 else "emails"
                parts.append(
                    f"You have {unread_count} new {noun} in your Gmail. "
                    "Just say 'read' and I'll read out the titles for you."
                )
            else:
                parts.append("Your Gmail inbox is clear — no new unread emails.")

        if self.is_calendar_configured():
            events, cal_err = self.fetch_calendar_events(hours_ahead=24, force_refresh=True)
            if cal_err:
                parts.append("I couldn't sync your Google Calendar right now.")
            elif events:
                top_events = ", ".join(f"{ev.summary} ({ev.start_label})" for ev in events[:3])
                parts.append(f"On your calendar: {top_events}.")
            else:
                parts.append("Your calendar is clear for the next 24 hours.")

        return {
            "text": " ".join(parts),
            "unread_count": unread_count,
            "emails": [e.model_dump() for e in emails],
            "events": [ev.model_dump() for ev in events],
            "mode": mode,
            "has_unread_offer": has_unread_offer,
        }
