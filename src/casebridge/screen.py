"""Local clinic screen: the workday in a browser on 127.0.0.1.

Same service code the commands use, no duplicated rules. Every form
carries a per-session token; POSTs from a foreign Origin/Host are
rejected. Import shows a preview before anything is applied, and the
six import bugs are forbidden here too: encoding by user choice,
duplicate file rejected, empty cell is a line error, all-wrong file
is not applied, semicolon files read as columns.

Page sections and request handlers live in screen_<topic> modules;
this module keeps the Screen core and the local server.
"""

import hashlib
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import settings
from .errors import CasebridgeError
from .screen_audit_choices import handle_audit_choices
from .screen_common import ACTOR, _plain_error
from .screen_day import handle_day
from .screen_edit import handle_edit
from .screen_expense import handle_expense
from .screen_funding import handle_funding
from .screen_import import handle_import
from .screen_intake import handle_intake
from .screen_premises import handle_premises
from .screen_retention import handle_retention
from .screen_staff import handle_staff
from .screen_today import handle_today
from .screen_waitlist import handle_waitlist
from .store import Store

__all__ = ["ACTOR", "Screen", "make_server", "screen_command", "serve"]

from .screen_core import ScreenCoreMixin


class Screen(ScreenCoreMixin):
    """One clinic database behind local forms."""

    def __init__(self, db_path: str, choices_path: str) -> None:
        self.store = Store(db_path, check_same_thread=False)
        self.lock = threading.Lock()
        self.page_lock = threading.Lock()  # one page render at a time
        self.choices_path = choices_path
        self.token = secrets.token_urlsafe(24)
        # preview_id -> (text, clinic currency previewed in), per tab
        self.preview: dict[str, tuple[str, str]] = {}
        self.actor_staff_id: int | None = None

    def _actor(self) -> str:
        """Who is acting: the staff member picked on screen (default
        first active staff), never a bare 'screen' once staff exist."""
        rows = self.store.conn.execute(
            "SELECT id, name FROM staff WHERE active = 1 ORDER BY id"
        ).fetchall()
        if not rows:
            return "screen-bootstrap"
        for row in rows:
            if row[0] == self.actor_staff_id:
                return f"{row[1]} (staff {row[0]})"
        return f"{rows[0][1]} (staff {rows[0][0]})"

    def _choices_version(self) -> str:
        try:
            raw = Path(self.choices_path).read_bytes()
        except OSError:
            return ""
        return hashlib.sha256(raw).hexdigest()[:16]

    def choices(self) -> settings.UserChoiceSettings:
        return settings.load_user_choices(self.choices_path)

    @staticmethod
    def _version(values: tuple[object, ...]) -> str:
        return hashlib.sha256(repr(values).encode()).hexdigest()[:16]

    def _check_stale(self, form: dict[str, str], field: str, values: tuple[object, ...]) -> None:
        shown = form.get(field, "")
        if shown and shown != self._version(values):
            raise CasebridgeError(
                "stale page: this record changed in another tab; reload the page and try again"
            )

    def page(self, message: str = "") -> str:
        # Concurrent renders share one sqlite connection; serialize
        # them so cursors never interleave between tabs.
        with self.page_lock:
            return self._page(message)

    def handle(self, path: str, form: dict[str, str], file_bytes: bytes | None = None) -> str:
        # One write at a time on the shared connection; other tabs still
        # get a page (see page()) while a large import runs.
        with self.lock:
            try:
                return self._handle(path, form, file_bytes=file_bytes)
            except CasebridgeError as exc:
                raise CasebridgeError(_plain_error(str(exc))) from None
            except sqlite3.OperationalError as exc:
                if "readonly" in str(exc):
                    raise CasebridgeError(
                        _plain_error("attempt to write a readonly database")
                    ) from None
                if "locked" in str(exc):
                    raise CasebridgeError(
                        _plain_error("database is locked by another program")
                    ) from None
                raise

    def _handle(self, path: str, form: dict[str, str], file_bytes: bytes | None = None) -> str:
        if form.get("token") != self.token:
            raise CasebridgeError("form token missing or wrong; reload the page")
        actor = self._actor()
        routes = [
            ("/today", handle_today),
            ("/actor", handle_staff),
            ("/retention-policy", handle_retention),
            ("/retention-generate", handle_retention),
            ("/retention-destroy", handle_retention),
            ("/data-request", handle_retention),
            ("/reminder", handle_retention),
            ("/reminder-attempt", handle_retention),
            ("/waitlist-enqueue", handle_waitlist),
            ("/waitlist-offer", handle_waitlist),
            ("/referral", handle_waitlist),
            ("/referral-update", handle_waitlist),
            ("/programme", handle_funding),
            ("/grant", handle_funding),
            ("/grant-budget", handle_funding),
            ("/grant-expense", handle_funding),
            ("/volunteer", handle_funding),
            ("/volunteer-training", handle_funding),
            ("/volunteer-hours", handle_funding),
            ("/premises", handle_premises),
            ("/premises-check", handle_premises),
            ("/maintenance-job", handle_premises),
            ("/safety-incident", handle_premises),
            ("/audit-search", handle_audit_choices),
            ("/choices", handle_audit_choices),
            ("/intake", handle_intake),
            ("/expense", handle_expense),
            ("/end-day", handle_day),
            ("/search-persons", handle_import),
            ("/staff", handle_staff),
            ("/import-preview", handle_import),
            ("/import-apply", handle_import),
            ("/screen", handle_intake),
            ("/add-adverse", handle_intake),
            ("/accept", handle_intake),
            ("/deadline", handle_intake),
            ("/document", handle_intake),
            ("/verify-document", handle_intake),
            ("/appointment", handle_intake),
            ("/interpreter", handle_intake),
            ("/edit-person", handle_edit),
            ("/disbursement", handle_expense),
            ("/disbursement-decide", handle_expense),
            ("/expense-decide", handle_expense),
            ("/expense-pay", handle_expense),
            ("/pay", handle_expense),
            ("/cancel-appointment", handle_intake),
            ("/close-matter", handle_intake),
            ("/backup", handle_day),
            ("/restore", handle_day),
            ("/edit-staff", handle_staff),
            ("/deactivate-staff", handle_staff),
            ("/edit-interpreter", handle_staff),
            ("/edit-intake", handle_edit),
            ("/cancel-intake", handle_edit),
            ("/reset-screening", handle_edit),
            ("/edit-matter", handle_edit),
            ("/reopen-matter", handle_edit),
            ("/edit-deadline", handle_edit),
            ("/cancel-deadline", handle_edit),
            ("/correct-document", handle_edit),
            ("/reverse-expense-decision", handle_expense),
            ("/reverse-expense-payment", handle_expense),
            ("/reverse-disbursement-decision", handle_expense),
            ("/reverse-disbursement-payment", handle_expense),
        ]
        for route, handler in routes:
            if path == route:
                result = handler(self, path, form, file_bytes, actor)
                if result is not None:
                    return result
        raise CasebridgeError(f"unknown screen action {path}")


def _parse_form(content_type: str, raw: bytes) -> tuple[dict[str, str], bytes | None]:
    if "multipart/form-data" not in content_type:
        return {k: v[0] for k, v in parse_qs(raw.decode()).items()}, None
    boundary = content_type.split("boundary=", 1)[-1].strip().strip('"').encode()
    form: dict[str, str] = {}
    file_bytes: bytes | None = None
    for part in raw.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        head, body = part.split(b"\r\n\r\n", 1)
        if body.endswith(b"\r\n"):
            body = body[:-2]  # only the boundary CRLF; content bytes exact
        name = head.decode("utf-8", "replace").split('name="', 1)[-1].split('"', 1)[0]
        if 'filename="' in head.decode("utf-8", "replace") and body:
            file_bytes = body
        else:
            form[name] = body.decode("utf-8", "surrogateescape")
    return form, file_bytes


SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'unsafe-inline'; "
        "style-src 'unsafe-inline'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}
MAX_BODY_BYTES = 32 * 1024 * 1024


def make_server(screen: Screen, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # socket timeout: a stalled body cannot hang a thread

        def _reply(self, code: int, body: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _reject(self, code: int, message: str) -> None:
            self._reply(code, message.encode())

        def _local(self) -> bool:
            hosts = self.headers.get_all("Host") or []
            origins = self.headers.get_all("Origin") or []
            if len(hosts) != 1 or len(origins) > 1:
                return False  # duplicate Host/Origin is ambiguous: reject
            if hosts[0] not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return False
            return not origins or origins[0] in (
                f"http://127.0.0.1:{port}",
                f"http://localhost:{port}",
            )

        def do_GET(self) -> None:
            if not self._local():
                self._reject(403, "foreign host rejected")
                return
            try:
                self._reply(200, screen.page().encode())
            except Exception as exc:  # never drop the connection silently
                self._reject(500, f"error: {exc}")

        def do_POST(self) -> None:
            if not self._local():
                self._reject(403, "foreign origin/host rejected")
                return
            raw_length = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_length)
            except ValueError:
                self._reject(400, "malformed Content-Length")
                return
            if length < 0:
                self._reject(400, "malformed Content-Length")
                return
            if length > MAX_BODY_BYTES:
                self._reject(413, "request body too large")
                return
            try:
                raw = self.rfile.read(length) if length else b""
            except (TimeoutError, ConnectionError):
                self._reject(400, "request body timed out")
                return
            if len(raw) != length:
                self._reject(400, "request body incomplete")
                return
            try:
                form, file_bytes = _parse_form(self.headers.get("Content-Type", ""), raw)
            except (UnicodeDecodeError, ValueError):
                self._reject(400, "malformed form body")
                return
            if form.get("token") != screen.token:
                self._reject(403, "bad form token")
                return
            status = 200
            try:
                message = screen.handle(self.path, form, file_bytes=file_bytes)
            except (CasebridgeError, KeyError, ValueError) as exc:
                message = f"error: {exc}"
                status = 400  # form failure is not HTTP success
            # Rotate the form token after every accepted POST so a token
            # read earlier by another local process goes stale at once.
            screen.token = secrets.token_urlsafe(24)
            self._reply(status, screen.page(message).encode())

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    port = server.server_address[1]  # port=0 binds a free port; Host checks it
    server.daemon_threads = True
    return server


def serve(db_path: str, choices_path: str, port: int = 8765) -> None:
    make_server(Screen(db_path, choices_path), port).serve_forever()


def screen_command(db_path: str, choices_path: str, port: int = 8765) -> dict[str, str]:
    if not Path(choices_path).exists():
        raise CasebridgeError("choices file not found; the clinic enters its own numbers")
    serve(db_path, choices_path, port)
    return {"status": "stopped"}
