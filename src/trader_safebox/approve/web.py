"""sbweb: the safe-box page on tcp/844 (task SI8; PC2-04, PC2-05, ATK-08, ATK-10, ATK-13).

Owner document: .cache/si-design/PLAN.md 4.8 "The trusted surface: the safe-box page and his
    acts", 4.4 web.sock (sbweb's row, the device check done by sbox itself), 4.13 step 2 (the
    approval card carries NO AI prose) and task SI8.

The server. A stdlib asyncio TLS server running as uid 1012. The root supervisor binds
172.31.2.2:844 and passes the listening socket as fd 4: ``asyncio.start_server(sock=fd4)`` whose
accept callback starts one task per connection, and that task runs the TLS handshake
(``StreamWriter.start_tls``, timeout 5 s) in the event loop, never in the accept path, where one
silent connect would stall every request. Doing the handshake in the task (rather than
``start_server(ssl=ctx)``) lets the accept callback see each connection BEFORE its handshake: a
source outside the allow-list is closed there at once and never counts toward the 16, and at most
32 connections may be in their handshake at a time (each holds an fd and an SSL object under
RLIMIT_DATA); more are closed at accept. At most 16 connections are admitted; a request head must
arrive within 5 s (on a reused connection: within 5 s of its first byte, which may come up to the
10 s idle limit); an idle keep-alive connection closes after 10 s; when 16 are open the OLDEST
IDLE one is closed to admit a new one, so a fresh press is never refused because of idle sockets.
Threads, where any start (asyncio's default executor included), start with
``threading.stack_size(1 MiB)`` (MX-2: RLIMIT_DATA counts every thread stack); ``main`` sets it
before anything else.

sbox. sbweb forwards structured requests to sbox only over web.sock in the container's own
/run/sbox-local (4.4) and never opens the vps link folder. Every web.sock call holds its own
connection (web.sock has no connection cap, 4.4 rule 2) and its own deadline, so STOP LIVE, STOP
per venue and freeze SI never wait behind another call; key.check, key.selftest and the GO LIVE
package are sbox jobs that the page polls through view (``data-poll``). sbweb keeps no device
store: it passes the raw device cookie with every view and act and sbox checks sha256(cookie)
itself (gate/web.py ``serve_web``); a refusal comes back as {"refused": "DEVICE"}.

The page. Frozen static assets (static/: Arabic, RTL, phone first, plain HTML, CSS and JS, no
framework, nothing loaded from anywhere else). Every section is rendered server-side ONLY from
web.sock ``view {section}`` answers, through a closed schema per section: a key the renderer does
not name is never shown, so an approval card can carry no AI summary, reviewer note,
recommendation or "widens nothing" banner (4.13). His anti-phishing phrase heads the page; it
comes from ``view header``, which sbox answers only after the device cookie verifies, so it never
appears before pairing.

Every state-changing request is a POST that needs all of: a source address in {10.77.0.2,
192.168.0.100} (checked at accept and again per request); Host and Origin equal to the page
origin (and Sec-Fetch-Site, when sent, same-origin); application/json; a CSRF token bound to
the cookie (HMAC under a per-process key, sent as X-CSRF-Token); and a paired device, checked by
sbox. Nothing changes on GET. Every answer carries frame-ancestors 'none' (and X-Frame-Options
DENY); a framed fetch is refused. Cookies are __Host- cookies, HttpOnly, Secure, SameSite=Strict.

Pairing (ATK-13): POST /pair/start (Host, Origin, JSON, source; no cookie yet) opens a pending
request in sbox and sets the pre-pair cookie (Max-Age 600); the page shows only the non-secret
display id; GET /pair/status polls (read only); POST /pair/finish exchanges the pre-pair cookie
for the device cookie (180 days). Neither token is ever in a response body.

Keys (MV22 as moved here by MV AMENDMENT 5): a key is either generated inside the box
(key.generate shows only its public key; he pastes the exchange's key id back, key.submit {v,
key_id}) or entered through the SEALED intake: key.begin {v, mode SEALED, purpose} opens sbox's
vault/intake.py session, view venue then carries its offer (intake_id, venue, purpose, the P-256
public key, ttl_s) and the page shows the key's fingerprint (C-SB12); app.js seals {api_key_id,
secret[, passphrase]} in the browser with WebCrypto (ECDH P-256, HKDF-SHA256, AES-256-GCM, the
exact envelope of vault/intake.py, ephemeral keys only, nothing stored) and posts only the sealed
envelope (key.submit {v, intake_id, envelope}). sbweb refuses any other key.submit shape, so a
plaintext secret never reaches sbweb's forward path or web.sock (MV-M01).
"""

import asyncio
import base64
import binascii
import contextlib
import hashlib
import hmac
import html
import ipaddress
import json
import math
import re
import secrets
import socket
import ssl
import sys
import threading
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from http import HTTPMethod
from pathlib import Path
from typing import Final, Protocol, cast
from urllib.parse import parse_qsl, urlsplit

from trader_safebox.process_guard import guard_process
from trader_safebox.wire import Venue

PORT: Final = 844
PAGE_ORIGIN: Final = "https://172.31.2.2:844"
PAGE_HOST: Final = "172.31.2.2:844"
SOURCES: Final = frozenset({"10.77.0.2", "192.168.0.100"})
"""4.8: the phone's WireGuard address and the laptop at home (the firewall enforces it too)."""
WEB_SOCK: Final = "/run/sbox-local/web.sock"
LISTEN_FD: Final = 4
MAX_CONNECTIONS: Final = 16
HANDSHAKES_MAX: Final = 32
"""Connections still in their TLS handshake; one more is closed at accept (before any TLS)."""
HANDSHAKE_S: Final = 5.0
HEAD_S: Final = 5.0
IDLE_S: Final = 10.0
CALL_S: Final = 5.0
"""The deadline of one web.sock call; a long verb answers with a job that the page polls."""
SHUTDOWN_S: Final = 1.0
"""A peer that does not answer the TLS close within this is aborted."""
STATE_METHOD: Final = HTTPMethod.POST
"""4.8: the only method of a state-changing request (every other route is GET, read only)."""
STACK_BYTES: Final = 1024 * 1024
HEAD_MAX: Final = 8192
BODY_MAX: Final = 16_384
ANSWER_MAX: Final = 65_536
FRAME_MAX: Final = 65_536
TOKEN_MAX: Final = 64
"""The longest cookie token sbweb passes on (sbox makes 43-character tokens)."""
REQUEST_LINE_PARTS: Final = 3
DEVICE_COOKIE: Final = "__Host-sb_device"
PRE_COOKIE: Final = "__Host-sb_pre"
DEVICE_MAX_AGE_S: Final = 180 * 86_400
PRE_MAX_AGE_S: Final = 600
CSRF_HEADER: Final = "x-csrf-token"
APPROVALS_SHOWN: Final = 5
STATIC_DIR: Final = Path(__file__).parent / "static"
CSP: Final = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)
SECURITY_HEADERS: Final = (
    ("Content-Security-Policy", CSP),
    ("X-Frame-Options", "DENY"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Strict-Transport-Security", "max-age=31536000"),
)
FRAMED_DESTINATIONS: Final = frozenset({"iframe", "frame", "embed", "object", "fencedframe"})
ACT_VERBS: Final = frozenset(
    {
        "halt", "venue.stop", "si.freeze", "release.rollback_parent",
        "key.check", "key.generate", "key.begin", "key.submit", "key.activate", "key.cancel",
        "key.selftest", "key.disconnect", "account.approve",
        "ceilings.save", "limits.save", "mail.recipient.save", "charter.approve",
        "charter.reject", "golive", "start", "resume", "others_fine", "manual.open",
        "si.unfreeze", "si.loosen", "sb.approve", "sb.reject", "release.activate_nonparent",
        "device.add", "device.remove",
    }
)  # fmt: skip
"""web.sock's state-changing device verbs (peers.toml sbweb verbs, view excepted)."""
POLLED_SECTIONS: Final = frozenset(
    {"golive_package", "numbers", "approvals", "devices", "touchpoints", "canary", "venue", "gap"}
)
"""GET /view/<section> (JSON, for the page's job polling); never header (the phrase is rendered
server-side only)."""
VENUES: Final = tuple(venue.value for venue in Venue)
STATUS_TEXT: Final = {
    200: "OK", 303: "See Other", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
    404: "Not Found", 405: "Method Not Allowed", 411: "Length Required",
    413: "Content Too Large", 415: "Unsupported Media Type", 421: "Misdirected Request",
    429: "Too Many Requests", 500: "Internal Server Error", 502: "Bad Gateway",
}  # fmt: skip
SLOT: Final = re.compile(r"\{\{(csrf|phrase|sections)\}\}")
INTAKE_VENUES: Final = frozenset({"bybit", "okx", "kraken"})
"""vault/intake.py's venues (lower case in the offer, the HKDF info and the AAD)."""
INTAKE_PURPOSES: Final = ("CONNECT", "RENEW")
INTAKE_ID: Final = re.compile(r"[0-9a-f]{32}\Z", re.ASCII)
INTAKE_POINT_BYTES: Final = 65
SEC1_UNCOMPRESSED: Final = 4
"""The first byte of an uncompressed SEC1 point (the only form vault/intake.py accepts)."""
INTAKE_FINGERPRINT_HEX: Final = 16
ENVELOPE_MAX: Final = 8192
"""vault/intake.py: the whole sealed envelope is at most 8 KiB."""
KEY_ID_MAX: Final = 256
KEY_SUBMIT_SHAPES: Final = (frozenset({"v", "intake_id", "envelope"}), frozenset({"v", "key_id"}))
"""The only key.submit args sbweb forwards: a sealed envelope, or the public key id of a key made
inside the box. A plaintext secret field is refused before web.sock (MV-M01)."""
"""The three slots of the frozen templates, filled in one pass (a value is never re-read)."""


# ---------------------------------------------------------------------------------------------
# The process (MX-2)
# ---------------------------------------------------------------------------------------------


def prepare_process() -> None:
    """MX-2: every thread sbweb may start gets a 1 MiB stack, set before any thread starts."""
    guard_process()
    threading.stack_size(STACK_BYTES)


# ---------------------------------------------------------------------------------------------
# web.sock (4.4 framing: a 4-byte length prefix, the canonical {"payload","v","verb"} object)
# ---------------------------------------------------------------------------------------------

Connector = Callable[[], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]]


class Sbox(Protocol):
    async def ask(self, verb: str, payload: Mapping[str, object]) -> Mapping[str, object] | None:
        """sbox's answer, or None when there is none (closed, late or malformed)."""


def unix_connector(path: str) -> Connector:
    async def connect() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        return await asyncio.open_unix_connection(path)

    return connect


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


class SboxLink:
    """One web.sock connection per call, each under its own deadline (never a shared queue)."""

    def __init__(
        self,
        connect: Connector,
        *,
        deadline_s: float = CALL_S,
        key_operation_wait_s: float | None = None,
    ) -> None:
        if key_operation_wait_s is not None and (
            isinstance(key_operation_wait_s, bool)
            or not math.isfinite(key_operation_wait_s)
            or key_operation_wait_s <= 0
        ):
            raise ValueError("key operation wait must be finite and positive")
        self._connect = connect
        self._deadline_s = deadline_s
        # Only the actual configured owner supplies a calibrated key envelope.
        # None preserves the original transport bound; it proves no alignment.
        self._key_operation_wait_s = key_operation_wait_s

    async def ask(self, verb: str, payload: Mapping[str, object]) -> Mapping[str, object] | None:
        try:
            body = _canonical({"payload": dict(payload), "v": 1, "verb": verb})
        except (TypeError, ValueError):
            return None
        if len(body) > FRAME_MAX:
            return None
        wait_s = self._deadline_s
        if verb == "key.activate" and self._key_operation_wait_s is not None:
            wait_s = self._key_operation_wait_s
        try:
            async with asyncio.timeout(wait_s):
                reader, writer = await self._connect()
                try:
                    writer.write(len(body).to_bytes(4, "big") + body)
                    await writer.drain()
                    size = int.from_bytes(await reader.readexactly(4), "big")
                    if not 0 < size <= ANSWER_MAX:
                        return None
                    outer: object = json.loads(await reader.readexactly(size))
                finally:
                    writer.close()
        except (OSError, TimeoutError, EOFError, ValueError):
            return None
        if not isinstance(outer, dict) or outer.get("verb") != verb:
            return None
        answer = outer.get("payload")
        return cast("dict[str, object]", answer) if isinstance(answer, dict) else None


# ---------------------------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------------------------


class HttpError(ValueError):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


_SINGLE_HEADERS: Final = frozenset(
    {"host", "origin", "cookie", "content-type", "content-length", CSRF_HEADER,
     "sec-fetch-site", "sec-fetch-dest", "transfer-encoding"}
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class HttpRequest:
    method: str
    path: str
    query: Mapping[str, str]
    headers: Mapping[str, str]
    body: bytes
    peer_ip: str

    def cookie(self, name: str) -> str | None:
        found: str | None = None
        for part in self.headers.get("cookie", "").split(";"):
            key, sep, value = part.strip().partition("=")
            if sep and key == name:
                if found is not None:
                    return None
                found = value
        return found or None

    @property
    def closing(self) -> bool:
        return self.headers.get("connection", "").lower() == "close"


def parse_head(head: bytes) -> tuple[str, str, dict[str, str]]:
    """The request line and the headers (lower-case names); a repeated security header is
    refused (no request smuggling between two Host or Origin lines)."""
    try:
        text = head.decode("ascii")
    except UnicodeDecodeError:
        raise HttpError(400, "HEAD") from None
    lines = text.split("\r\n")
    parts = lines[0].split(" ")
    if len(parts) != REQUEST_LINE_PARTS or parts[2] != "HTTP/1.1" or not parts[1].startswith("/"):
        raise HttpError(400, "HEAD")
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line:
            continue
        name, sep, value = line.partition(":")
        name = name.strip().lower()
        if not sep or not name or name != name.strip() or " " in name:
            raise HttpError(400, "HEAD")
        if name in headers and name in _SINGLE_HEADERS:
            raise HttpError(400, "HEAD")
        headers[name] = (
            value.strip() if name not in headers else f"{headers[name]}, {value.strip()}"
        )
    return parts[0], parts[1], headers


def body_length(headers: Mapping[str, str]) -> int:
    """Content-Length only (no chunked bodies), at most BODY_MAX."""
    if "transfer-encoding" in headers:
        raise HttpError(411, "LENGTH")
    text = headers.get("content-length", "0")
    if not text.isdigit() or int(text) > BODY_MAX:
        raise HttpError(413, "LENGTH")
    return int(text)


@dataclass(slots=True)
class Response:
    status: int
    body: bytes = b""
    content_type: str = "application/json"
    headers: list[tuple[str, str]] = field(default_factory=list)

    def encode(self, *, keep_alive: bool) -> bytes:
        lines = [f"HTTP/1.1 {self.status} {STATUS_TEXT.get(self.status, 'Error')}"]
        lines += [f"{name}: {value}" for name, value in SECURITY_HEADERS]
        lines += [f"{name}: {value}" for name, value in self.headers]
        if self.body:
            lines.append(f"Content-Type: {self.content_type}")
        lines.append(f"Content-Length: {len(self.body)}")
        lines.append("Connection: keep-alive" if keep_alive else "Connection: close")
        return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + self.body


def _json(status: int, value: Mapping[str, object], *cookies: str) -> Response:
    return Response(
        status, _canonical(dict(value)), "application/json",
        [("Set-Cookie", cookie) for cookie in cookies],
    )  # fmt: skip


def _refused(status: int, code: str) -> Response:
    return _json(status, {"refused": code})


def _redirect(location: str, *cookies: str) -> Response:
    return Response(
        303, b"", "text/plain",
        [("Location", location), *(("Set-Cookie", cookie) for cookie in cookies)],
    )  # fmt: skip


def set_cookie(name: str, value: str, max_age_s: int) -> str:
    """A __Host- cookie: Secure, Path=/, no Domain; HttpOnly and SameSite=Strict (4.8)."""
    return f"{name}={value}; Max-Age={max_age_s}; Path=/; Secure; HttpOnly; SameSite=Strict"


def _token_text(value: str | None) -> str | None:
    if value is None or not 0 < len(value) <= TOKEN_MAX or not value.isascii():
        return None
    return value if value.replace("-", "").replace("_", "").isalnum() else None


def _no_float(_text: str) -> object:
    raise ValueError("numbers are integers or text")


def _json_args(body: bytes) -> dict[str, object] | None:
    """The POST body {"args": {...}} (JSON, integers only, as web.sock's framing requires)."""
    try:
        outer: object = json.loads(
            body.decode("utf-8"), parse_float=_no_float, parse_constant=_no_float
        )
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    if not isinstance(outer, dict) or set(outer) != {"args"}:
        return None
    args = outer["args"]
    return cast("dict[str, object]", args) if isinstance(args, dict) else None


def device_summary(agent: str) -> str:
    """A short, non-secret device summary from the User-Agent (pair list shows it)."""
    system = next(
        (name for key, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
         ("Windows", "Windows"), ("Mac OS", "Mac"), ("Linux", "Linux")) if key in agent),
        "device",
    )  # fmt: skip
    browser = next(
        (name for key, name in (("Edg/", "Edge"), ("Firefox/", "Firefox"),
         ("Chrome/", "Chrome"), ("Safari/", "Safari")) if key in agent),
        "browser",
    )  # fmt: skip
    return f"{system} {browser}"


# ---------------------------------------------------------------------------------------------
# Rendering: every section from its view answer alone, through a closed schema
# ---------------------------------------------------------------------------------------------

SECTION_TITLES: Final = {
    "golive_package": "الانطلاق GO LIVE",
    "numbers": "أرقامك",
    "approvals": "موافقات",
    "devices": "الأجهزة",
    "touchpoints": "ما يُطلب منك ومتى",
    "gap": "ميزانية الفجوة",
    "venue": "المنصات",
}
GOLIVE_ROWS: Final = (
    ("risk_per_trade", "المخاطرة لكل صفقة"),
    ("max_exposure", "أقصى انكشاف"),
    ("leverage", "الرافعة"),
    ("daily_loss", "سقف الخسارة اليومية"),
    ("daily_loss_step", "الدرجة الحالية للخسارة اليومية"),
    ("withdrawal", "صلاحية السحب"),
)
VENUE_ROWS: Final = (
    ("venue_switch", "الحالة"),
    ("r", "R"),
    ("equity", "رأس المال الحالي"),
    ("t", "T"),
    ("staged_release", "نسخة تنتظر START"),
)
CARD_LINES: Final = (
    "الفحوص تكشف الأخطاء ولا تثبت أن التغيير غير متعمد",
    "الرفض آمن: التداول يستمر بالنسخة الحالية",
)
"""4.13 step 2: the two fixed lines of every safe-box approval card."""
REVIEW_TAG: Final = "مراجعة آلية، قد تُخدع"
TOUCH_KEYS: Final = ("kind", "act", "next")
DECISION_VERBS: Final = {
    "SB_RELEASE": ("sb.approve", "sb.reject"),
    "SB_RELEASE_URGENT": ("sb.approve", "sb.reject"),
    "CHARTER_CORE": ("charter.approve", "charter.reject"),
}


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _scalar(key: str, value: object) -> str:
    """One value as text: booleans in Arabic, *_ns as a UTC date; anything else is a dash."""
    if type(value) is bool:
        return "نعم" if value else "لا"
    if type(value) is int and key.endswith("_ns"):
        moment = time.gmtime(value // 1_000_000_000)
        return time.strftime("%Y-%m-%d %H:%M UTC", moment)
    if type(value) in {int, str}:
        return str(value)
    return "—"


def _available(answer: Mapping[str, object] | None) -> bool:
    return answer is not None and answer.get("available") is True


def _row(label: str, value: str, *, cls: str = "row", ltr: bool = False) -> str:
    """One label and value row; both are escaped here."""
    direction = ' dir="ltr"' if ltr else ""
    return f'<div class="{cls}"><span{direction}>{_e(label)}</span><b>{_e(value)}</b></div>'


def _rows(answer: Mapping[str, object], rows: Sequence[tuple[str, str]]) -> str:
    return "".join(_row(label, _scalar(key, answer[key])) for key, label in rows if key in answer)


def _entries(answer: Mapping[str, object], key: str) -> list[dict[str, object]]:
    """The dict items of a list field (anything else in the list is skipped)."""
    found = answer.get(key)
    if not isinstance(found, list):
        return []
    return [cast("dict[str, object]", item) for item in found if isinstance(item, dict)]


def _button(label: str, verb: str, args: Mapping[str, object], **extra: str) -> str:
    attrs = "".join(f' data-{name}="{_e(value)}"' for name, value in extra.items())
    encoded = _e(_canonical(dict(args)).decode("ascii"))
    return (
        f'<button type="button" class="act" data-verb="{_e(verb)}" data-args="{encoded}"'
        f"{attrs}>{_e(label)}</button>"
    )


def _disabled(label: str) -> str:
    return f'<button type="button" disabled>{_e(label)}</button>'


def _section(section: str, title: str, body: str, *, extra: str = "") -> str:
    return (
        f'<section class="card" id="sec-{_e(section)}"{extra}><h2>{_e(title)}</h2>{body}</section>'
    )


def _missing(section: str) -> str:
    return _section(section, SECTION_TITLES[section], '<p class="muted">غير متاح بعد</p>')


def _input(name: str, label: str, *, kind: str = "text") -> str:
    return (
        f'<label class="row"><span>{_e(label)}</span><input name="{_e(name)}" type="{kind}" '
        'dir="ltr" autocomplete="off"></label>'
    )


def _form(cls: str, verb: str, body: str, submit: str, *, extra: str = "") -> str:
    """A form whose submit posts ``verb`` (app.js reads it from data-verb) after its own
    confirmation."""
    return (
        f'<form class="{cls}" data-verb="{_e(verb)}"{extra}>{body}'
        f'<button type="submit" class="act-form">{_e(submit)}</button></form>'
    )


def render_header(phrase: str | None) -> str:
    if phrase is None:
        return (
            '<div class="phrase missing" id="phrase">لم تُضبط عبارتك بعد. اضبطها عند الراوتر: '
            '<span dir="ltr">trader-safebox phrase</span></div>'
        )
    return f'<div class="phrase" id="phrase">عبارتك: <strong>{_e(phrase)}</strong></div>'


def render_canary(answer: Mapping[str, object] | None) -> str:
    if answer is None or not _available(answer) or answer.get("active") is not True:
        return ""
    release = _scalar("release", answer.get("release"))
    stage = _scalar("stage", answer.get("stage"))
    return (
        '<div class="banner" role="status" id="canary">تجربة صغيرة جارية: '
        f'<span dir="ltr">{_e(release)}</span> · {_e(stage)}</div>'
    )


def render_protect(canary: Mapping[str, object] | None) -> str:
    """Always available, one confirmation each (readme :161): STOP LIVE, freeze SI, rollback."""
    release = canary.get("active_release") if canary is not None and _available(canary) else None
    if type(release) is str and release:
        rollback = _button(
            "رجوع إلى النسخة الأم", "release.rollback_parent", {"release_id": release},
            confirm="ترجع النسخة الحالية إلى أمها؟",
        )  # fmt: skip
    else:
        rollback = _disabled("رجوع إلى النسخة الأم (لا نسخة نشطة معروفة)")
    body = (
        _button("إيقاف التداول STOP LIVE", "halt", {}, confirm="توقف التداول الآن؟", tone="stop")
        + _button("تجميد التطوير الذاتي", "si.freeze", {}, confirm="تجمّد التطوير الذاتي؟")
        + rollback
    )
    return _section("protect", "متاح دائماً", body)


def render_golive(answer: Mapping[str, object] | None) -> str:
    if answer is None or not _available(answer):
        return _missing("golive_package")
    state, recon = answer.get("state"), answer.get("recon")
    lines = "".join(
        _row(
            f"{_scalar('v', entry.get('v'))} · {_scalar('account', entry.get('account'))}",
            _scalar("balance", entry.get("balance")),
        )
        for entry in _entries(answer, "venues")
    )
    if state == "READY" and recon == "MATCH":
        press = _button("GO LIVE", "golive", {}, confirm="تنطلق بهذه الحزمة؟", tone="go")
    else:
        press = '<button type="button" class="go" disabled>GO LIVE</button>'
    body = (
        lines
        + _rows(answer, GOLIVE_ROWS)
        + _row("حالة المطابقة (حقيقة من البوت)", _scalar("recon", recon), cls="row core")
        + press
    )
    poll = ' data-poll="golive_package"' if state != "READY" else ""
    return _section("golive_package", SECTION_TITLES["golive_package"], body, extra=poll)


def _flat(prefix: str, value: object, out: list[tuple[str, object]]) -> None:
    if isinstance(value, dict):
        for key in sorted(cast("dict[str, object]", value)):
            _flat(f"{prefix}.{key}" if prefix else key, value[key], out)
    elif type(value) in {int, str, bool}:
        out.append((prefix, value))


KEY_INTAKE_NUMBER_LABELS: Final = {
    "venue_key_intake.ttl_s": "مدة صلاحية إدخال المفتاح بالثواني",
    "venue_key_intake.max_per_10min": "أقصى محاولات إنشاء أو إدخال خلال عشر دقائق",
    "venue_key_intake.max_failures": "أقصى محاولات إرسال فاشلة قبل القفل",
    "venue_key_intake.lockout_s": "مدة القفل بالثواني",
}


def _number_input(key: str, value: object) -> str:
    text = str(value).lower() if type(value) is bool else str(value)
    label = KEY_INTAKE_NUMBER_LABELS.get(key, key)
    return (
        f'<label class="row"><span dir="auto">{_e(label)}</span><input data-num="{_e(key)}" '
        f'data-type="{type(value).__name__}" value="{_e(text)}" data-old="{_e(text)}"></label>'
    )


def _numbers_form(cls: str, verb: str, values: object, version: str, submit: str) -> str:
    leaves: list[tuple[str, object]] = []
    _flat("", values, leaves)
    return _form(
        cls,
        verb,
        "".join(_number_input(key, value) for key, value in leaves),
        submit,
        extra=f' data-version="{version}"',
    )


def render_numbers(answer: Mapping[str, object] | None) -> str:
    """His numbers (ceilings.save, the gap flag included), the SI policy limits when view numbers
    carries them (limits.save: loosening them is his Save here, tightening applies at once) and
    the e-mail recipient (mail.recipient.save), each with row :170's old and new values and one
    confirmation."""
    if answer is None or not _available(answer):
        return _missing("numbers")
    original = answer.get("numbers")
    if not isinstance(original, dict):
        return _missing("numbers")
    version = _e(_scalar("version", answer.get("version")))
    values = dict(original)
    effective = answer.get("effective")
    if "brain_charter_max_bytes" not in values and isinstance(effective, dict):
        cap = effective.get("brain_charter_max_bytes")
        if type(cap) is int:
            values["brain_charter_max_bytes"] = cap
    if "venue_key_intake" not in values and isinstance(effective, dict):
        policy = effective.get("venue_key_intake")
        fields = {"ttl_s", "max_per_10min", "max_failures", "lockout_s"}
        if (
            isinstance(policy, dict)
            and set(policy) == fields
            and all(type(item) is int for item in policy.values())
        ):
            values["venue_key_intake"] = dict(policy)
    numbers = _numbers_form(
        "numbers", "ceilings.save", values, version, "حفظ (القديم والجديد وتأكيد واحد)"
    )
    limits = answer.get("limits")
    if isinstance(limits, dict) and limits:
        numbers += "<h3>حدود التطوير الذاتي</h3>" + _numbers_form(
            "limits", "limits.save", limits, version, "حفظ الحدود (القديم والجديد وتأكيد واحد)"
        )
    recipient = _form(
        "recipient",
        "mail.recipient.save",
        _input("recipient", "بريد الاستلام", kind="email"),
        "حفظ البريد (يصل بريد تجربة للعنوان الجديد)",
    )
    return _section("numbers", SECTION_TITLES["numbers"], numbers + recipient)


def render_gap(answer: Mapping[str, object] | None) -> str:
    if answer is None or not _available(answer):
        return _missing("gap")
    flag = answer.get("gap_budget")
    body = _rows(
        answer, (("gap_exposure_usd", "انكشاف الفجوة بالدولار"), ("gap_budget", "المفتاح"))
    )
    if type(flag) is bool:
        label = "إيقاف ميزانية الفجوة" if flag else "تشغيل ميزانية الفجوة"
        body += (
            f'<button type="button" class="gap-switch" data-on="{str(flag).lower()}">'
            f"{_e(label)}</button>"
        )
    return _section("gap", SECTION_TITLES["gap"], body)


def _non_positive(value: object) -> bool:
    if type(value) is int:
        return value <= 0
    if type(value) is not str:
        return False
    try:
        return Decimal(value) <= 0
    except ArithmeticError:
        return False


_KEY_JOBS: Final = {
    "IDLE": "بانتظار إدخال المفتاح",
    "PREPARED": "المفتاح جاهز للفحص",
    "CHECKING": "الفحص جارٍ",
    "CHECKED": "نجح الفحص؛ التفعيل بانتظارك",
    "CHECK_FAILED": "تعذّر اجتياز الفحص",
    "ACTIVATING": "التفعيل جارٍ",
    "ACTIVE": "المفتاح مفعّل",
    "ACTIVATION_UNKNOWN": "نتيجة التفعيل غير مؤكدة؛ لم يثبت اكتمال العملية",
    "RECOVERY_UNKNOWN": "يلزم فحص جديد لإثبات نتيجة التفعيل السابق",
    "KEY_ENTRY_UNAVAILABLE": "ربط المفاتيح غير متاح بعد",
}
_KEY_PROBLEMS: Final = {
    "PERMISSION_READ_FAILED": "تحقق من معرّف المفتاح والتوقيع والوقت واتصال المنصة، ثم أعد الفحص.",
    "PERMISSIONS_NOT_OFF": "أوقف السحب والتحويل وكل صلاحية لا يستخدمها البوت في إعدادات المفتاح.",
    "FIXED_IP_REQUIRED": "أضف عنوان الخروج الثابت المعتمد إلى قائمة IP المسموح بها للمفتاح.",
    "ACCOUNT_IDENTITY_UNPROVEN": (
        "تعذر إثبات هوية الحساب أو المفتاح من القراءة الموقعة؛ تحقق من إعداداته ثم أعد الفحص."
    ),
    "TRADING_PERMISSION_REQUIRED": "فعّل صلاحية تداول العقود اللازمة للبوت في إعدادات المفتاح.",
    "TRADING_PERMISSION_UNPROVEN": (
        "لم تثبت القراءة صلاحية تداول العقود؛ راجع إعدادات المفتاح ثم أعد الفحص."
    ),
    "UNUSED_PERMISSIONS_NOT_OFF": (
        "عطّل صلاحيات Spot وMargin والسحب والتحويل وكل صلاحية غير لازمة للبوت."
    ),
    "SYMBOL_WHITELIST_UNPROVEN": (
        "قائمة الرموز غير منطبقة على Futures؛ أعد الفحص بالإصدار المحدث "
        "مع إبقاء Spot وMargin معطّلتين."
    ),
    "KEY_EXPIRED": "المنصة ترفض صلاحية المفتاح المنتهية؛ جدده من موقعها ثم أعد الفحص.",
    "ACCOUNT_MODE_UNPROVEN": (
        "تعذر إثبات وضع الحساب من قراءته الموقعة؛ راجع وضع الحساب في المنصة ثم أعد الفحص."
    ),
    "POSITION_MODE_UNPROVEN": (
        "تعذر إثبات وضع المراكز لكل رمز متاح للبوت؛ تحقق من وضع المراكز ثم أعد الفحص."
    ),
    "BN_ONE_WAY_REQUIRED": "غيّر وضع مراكز Binance إلى One-way من موقع المنصة ثم أعد الفحص.",
    "BN_SINGLE_ASSET_REQUIRED": "غيّر Binance إلى Single-asset من موقع المنصة ثم أعد الفحص.",
    "BY_ISOLATED_MARGIN_REQUIRED": (
        "غيّر حساب Bybit إلى Isolated Margin من موقع المنصة ثم أعد الفحص."
    ),
    "BY_ONE_WAY_REQUIRED": "غيّر رموز العقود المستخدمة في Bybit إلى One-way ثم أعد الفحص.",
    "OKX_FUTURES_REQUIRED": "اختر Futures mode لحساب OKX من موقع المنصة ثم أعد الفحص.",
    "OKX_NET_MODE_REQUIRED": "غيّر وضع المراكز في OKX إلى Net mode ثم أعد الفحص.",
    "POSITION_RECONCILIATION": (
        "المراكز المقروءة لا تطابق المراكز المحمية المعروفة؛ راجع الحساب والمراكز قبل إعادة الفحص."
    ),
    "CANDIDATE_PROTECTION_UNPROVEN": (
        "لم تثبت حماية مراكز الحساب الجديد؛ راجع أوامر الحماية ثم أعد الفحص."
    ),
    "OWNERSHIP_UNAVAILABLE": (
        "تعذر إثبات ملكية المراكز؛ أبقِ الحماية قائمة وأعد الفحص بعد اكتمال المطابقة."
    ),
    "PLACEMENT_UNRESOLVED": "نتيجة أمر سابق غير محسومة؛ انتظر إثبات نتيجته قبل إعادة الفحص.",
    "ENTRY_PENDING": "يوجد أمر دخول قيد التنفيذ؛ انتظر حسمه ثم أعد الفحص.",
    "ENTRY_OPEN": "يوجد أمر دخول مفتوح؛ راجعه في المنصة قبل إعادة الفحص.",
    "OPEN_ORDERS_READ_FAILED": (
        "تعذرت قراءة جميع الأوامر المفتوحة؛ تحقق من الاتصال والصلاحيات ثم أعد الفحص."
    ),
    "OPEN_ORDERS_UNPROVEN": "لم تكتمل مطابقة الأوامر المفتوحة؛ راجعها ثم أعد الفحص.",
    "CANDIDATE_ENTRY_OPEN": "يوجد أمر دخول في الحساب الجديد؛ راجعه قبل تفعيل المفتاح.",
    "PROTECTION_UNRESOLVED": (
        "نتيجة إجراء حماية غير محسومة؛ أبقِ الحماية الحالية وانتظر إثبات النتيجة."
    ),
    "PROTECTION_UNPROVEN": "لم تثبت حماية كل مركز؛ راجع أوامر الحماية قبل إعادة الفحص.",
    "CHECK_DEADLINE": "انتهت مهلة الفحص؛ تحقق من اتصال المنصة ثم اضغط الفحص مجددًا.",
    "MODE_READ_DEADLINE": "انتهت المهلة قبل إثبات أوضاع الحساب؛ تحقق من الاتصال ثم أعد الفحص.",
    "NATIVE_KEY_OPERATION_FAILED": (
        "تعذر إتمام عملية المفتاح؛ راجع حالة المنصة ثم أعد الفحص دون افتراض نجاح التفعيل."
    ),
}
_KEY_READ_NAMES: Final = {
    "EQUITY": "الرصيد",
    "POSITIONS": "المراكز",
    "PROTECT": "أوامر الحماية",
    "LEVERAGE": "الرافعة",
}
_KEY_UNKNOWN: Final = "تعذر تفسير نتيجة الفحص؛ أبقِ الحماية الحالية وأعد الفحص."


def _key_result(answer: Mapping[str, object]) -> str:
    """Render only native fixed findings and explicitly public result fields."""
    job = answer.get("job")
    label = _KEY_JOBS.get(job, _KEY_UNKNOWN) if type(job) is str else _KEY_UNKNOWN
    rows = _row("آخر فحص للمفتاح", label)
    identity, expiry = answer.get("identity"), answer.get("reported_expiry")
    if type(identity) is str and identity:
        rows += _row("هوية المفتاح أو الحساب العامة", identity, ltr=True)
    if type(expiry) is str and expiry:
        rows += _row("تاريخ الانتهاء الذي أبلغت عنه المنصة", expiry, ltr=True)
    problems = answer.get("problems")
    if not isinstance(problems, list):
        return rows
    fixes: list[str] = []
    for code in problems:
        fix = _KEY_PROBLEMS.get(code) if type(code) is str else None
        if fix is None and type(code) is str:
            for kind, name in _KEY_READ_NAMES.items():
                if code == kind + "_READ_FAILED":
                    fix = f"تعذرت قراءة {name}؛ تحقق من اتصال المنصة والصلاحيات ثم أعد الفحص."
                elif code == kind + "_SCHEMA":
                    fix = f"تعذر تفسير قراءة {name} من المنصة؛ أعد الفحص بعد معالجة اختلاف واجهتها."
        fix = fix or _KEY_UNKNOWN
        if fix not in fixes:
            fixes.append(fix)
    if fixes:
        rows += (
            '<ul class="key-problems">' + "".join(f"<li>{_e(fix)}</li>" for fix in fixes) + "</ul>"
        )
    return rows


def _venue_card(name: str, answer: Mapping[str, object] | None) -> str:
    title = f'<h3 dir="ltr">{_e(name)}</h3>'
    if answer is None or not _available(answer):
        missing = '<p class="muted">غير متاح بعد</p>'
        return f'<div class="venue" id="venue-{_e(name)}">{title}{missing}</div>'
    trips = "".join(
        _button(f"استئناف {trip}", "resume", {"trip": trip, "v": name}, confirm=f"تستأنف {trip}؟")
        for trip in cast("list[object]", answer.get("latches") or [])
        if type(trip) is str
    )
    if _non_positive(answer.get("t")):
        start = _disabled("START (احفظ رأس مال مرجعياً جديداً أو أودع حتى يصير T موجباً)")
    else:
        start = _button(f"START {name}", "start", {"v": name}, confirm=f"تشغّل {name}؟", tone="go")
    stop = _button(f"STOP {name}", "venue.stop", {"v": name}, confirm=f"توقف {name}؟", tone="stop")
    job = ""
    poll = ""
    if "job" in answer:
        job = _key_result(answer)
        poll = f' data-poll="venue" data-v="{_e(name)}"'
    return (
        f'<div class="venue" id="venue-{_e(name)}"{poll}>{title}{_rows(answer, VENUE_ROWS)}{job}'
        f'<div class="pair-buttons">{start}{stop}</div>{trips}{_account_change(name, answer)}</div>'
    )


def _account_change(name: str, answer: Mapping[str, object]) -> str:
    """G2: a key or account fingerprint that differs from his baseline blocks the venue until he
    approves the new masked fingerprint here (account.approve, one confirmation)."""
    change = answer.get("account_change")
    if not isinstance(change, dict):
        return ""
    old, new = change.get("old"), change.get("new")
    if type(old) is not str or type(new) is not str or not new:
        return ""
    approve = _button(
        "اعتماد الحساب الجديد", "account.approve", {"fingerprint": new, "v": name},
        confirm=f"تعتمد الحساب {new} بدل {old} على {name}؟",
    )  # fmt: skip
    return (
        '<div class="facts"><strong>تغيّر الحساب أو المفتاح: المنصة موقوفة حتى تعتمده</strong>'
        + _row("السابق", old, ltr=True)
        + _row("الجديد", new, ltr=True)
        + approve
        + "</div>"
    )


def render_venues(answers: Mapping[str, Mapping[str, object] | None]) -> str:
    """START next to STOP per venue and for ALL (readme :161), the resumes, "others fine"."""
    every = (
        '<div class="pair-buttons">'
        + _button("START الكل", "start", {"v": "ALL"}, confirm="تشغّل كل المنصات؟", tone="go")
        + _button("STOP الكل", "venue.stop", {"v": "ALL"}, confirm="توقف كل المنصات؟", tone="stop")
        + "</div>"
    )
    cards = "".join(_venue_card(name, answers.get(name)) for name in VENUES)
    fine = _button(
        "المنصات الأخرى سليمة", "others_fine", {},
        confirm="تؤكد أن المنصات الأخرى سليمة بعد رؤية صلاحية السحب؟",
    )  # fmt: skip
    return _section("venue", SECTION_TITLES["venue"], every + cards + fine)


def intake_fingerprint(public_key: object) -> str | None:
    """The fingerprint of a sealed-intake public key (C-SB12): the first 16 hex characters of
    sha256 over the raw uncompressed P-256 point, in groups of 4; None for anything else. app.js
    computes the same from the key it seals to and refuses to seal on a mismatch."""
    if type(public_key) is not str or not public_key.isascii() or "=" in public_key:
        return None
    try:
        raw = base64.urlsafe_b64decode(public_key + "=" * (-len(public_key) % 4))
    except (ValueError, binascii.Error):
        return None
    if len(raw) != INTAKE_POINT_BYTES or raw[0] != SEC1_UNCOMPRESSED:
        return None
    if base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii") != public_key:
        return None
    digest = hashlib.sha256(raw).hexdigest()[:INTAKE_FINGERPRINT_HEX]
    return " ".join(digest[index : index + 4] for index in range(0, len(digest), 4))


def _offer(answer: Mapping[str, object] | None) -> dict[str, object] | None:
    """The open sealed-intake offer of view venue (closed schema), or None."""
    found = answer.get("intake") if answer is not None and _available(answer) else None
    if not isinstance(found, dict):
        return None
    offer = cast("dict[str, object]", found)
    intake_id, ttl = offer.get("intake_id"), offer.get("ttl_s")
    if (
        type(intake_id) is not str
        or INTAKE_ID.fullmatch(intake_id) is None
        or offer.get("venue") not in INTAKE_VENUES
        or offer.get("purpose") not in INTAKE_PURPOSES
        or type(ttl) is not int
        or ttl <= 0
        or intake_fingerprint(offer.get("public_key")) is None
    ):
        return None
    return {key: offer[key] for key in ("intake_id", "venue", "purpose", "public_key", "ttl_s")}


def _secret_input(name: str, label: str) -> str:
    """MV-M06: a sealed-secret input is never type=password, never autocompleted, spell-checked,
    capitalised or corrected; app.js clears it once sealed."""
    return (
        f'<label class="row"><span>{_e(label)}</span><input name="{_e(name)}" type="text" '
        'dir="ltr" autocomplete="off" spellcheck="false" autocapitalize="off" autocorrect="off">'
        "</label>"
    )


def _sealed_form(name: str, offer: Mapping[str, object]) -> str:
    """The sealed intake form for sbox's open offer, with the key's fingerprint (C-SB12)."""
    fingerprint = intake_fingerprint(offer["public_key"]) or ""
    fields = _secret_input("api_key_id", "معرّف المفتاح") + _secret_input("secret", "السر")
    if offer["venue"] == "okx":
        fields += _secret_input("passphrase", "عبارة المرور")
    data = {
        "v": name, "intake": str(offer["intake_id"]), "intake-venue": str(offer["venue"]),
        "purpose": str(offer["purpose"]), "public-key": str(offer["public_key"]),
        "fingerprint": fingerprint,
    }  # fmt: skip
    extra = "".join(f' data-{key}="{_e(value)}"' for key, value in data.items())
    head = (
        _row("بصمة مفتاح الختم في الصندوق", fingerprint, cls="row core")
        + _row("صالح لمدة (ثانية)", _scalar("ttl_s", offer["ttl_s"]))
        + '<p class="muted">يُختم المفتاح في متصفحك لهذا المفتاح العام وحده، ولا يُرسل نصاً '
        "مكشوفاً. إن لم يدعم متصفحك الختم فاربطه عند الراوتر: "
        f'<span dir="ltr">trader-vault venue connect {_e(offer["venue"])}</span></p>'
    )
    return head + _form("key-seal", "key.submit", fields, "ختم وإرسال", extra=extra)


def _key_wizard(name: str, answer: Mapping[str, object] | None) -> str:
    one = {"v": name}
    generated = _form(
        "key-id",
        "key.submit",
        _input("key_id", "معرّف المفتاح الذي أعطتك المنصة (للمفتاح المولَّد هنا)"),
        "إرسال المعرّف",
        extra=f' data-v="{_e(name)}"',
    )
    if name not in {"BINANCE", "BYBIT"}:
        generated = ""
    offer = _offer(answer)
    sealed = _sealed_form(name, offer) if offer is not None else ""
    labels = ("بدء ربط مختوم", "بدء تجديد مختوم")
    begin = "".join(
        _button(label, "key.begin", {"mode": "SEALED", "purpose": purpose, "v": name},
                confirm=f"{label} {name}؟")
        for purpose, label in zip(INTAKE_PURPOSES, labels, strict=True)
    )  # fmt: skip
    if name.lower() not in INTAKE_VENUES:
        begin = ""
    generate = (
        _button("توليد مفتاح داخل الصندوق", "key.generate", one,
                confirm=f"تولّد مفتاحاً جديداً لـ {name}؟", show="public_key")
        if name in {"BINANCE", "BYBIT"} else ""
    )  # fmt: skip
    return (
        f'<div class="venue keys" data-v="{_e(name)}"><h3 dir="ltr">{_e(name)}</h3>'
        + generate
        + generated
        + begin
        + sealed
        + _button("فحص كامل للقراءة", "key.check", one, confirm=f"تفحص مفتاح {name}؟", job="venue")
        + _button("فحص ذاتي", "key.selftest", one, confirm=f"فحص ذاتي لـ {name}؟", job="venue")
        + _button("تفعيل المفتاح", "key.activate", one, confirm=f"تفعّل مفتاح {name}؟")
        + _button("إلغاء", "key.cancel", one, confirm="تلغي هذا الربط؟")
        + _button("فصل", "key.disconnect", one, typed=name,
                  confirm=f"اكتب {name} لتفصل المفتاح (يُرفض إن كان هناك مركز أو أمر)")
        + "</div>"
    )  # fmt: skip


def render_keys(answers: Mapping[str, Mapping[str, object] | None]) -> str:
    """The MV22 connect and renew wizard: keys made inside the box (the public key shown, the key
    id pasted back), or the sealed intake (sbox's intake key fingerprint shown, sealed in the
    browser); a full read-only check before the atomic swap; disconnect is typed. Key material is
    entered on this page only, never on the portal, and leaves the browser only sealed."""
    wizards = "".join(_key_wizard(name, answers.get(name)) for name in VENUES)
    return _section("keys", "مفاتيح المنصات", wizards)


def key_submit_refusal(args: Mapping[str, object]) -> str | None:
    """MV-M01: key.submit carries a sealed envelope or a public key id, nothing else."""
    shape = frozenset(args)
    if shape not in KEY_SUBMIT_SHAPES or type(args.get("v")) is not str:
        return "SEALED"
    if "envelope" in args:
        envelope, intake_id = args["envelope"], args["intake_id"]
        if (
            type(envelope) is not str
            or not 0 < len(envelope) <= ENVELOPE_MAX
            or not envelope.isascii()
            or type(intake_id) is not str
            or INTAKE_ID.fullmatch(intake_id) is None
        ):
            return "SEALED"
        return None
    key_id = args["key_id"]
    if type(key_id) is not str or not 0 < len(key_id) <= KEY_ID_MAX:
        return "SEALED"
    return None


def render_manual() -> str:
    boxes = "".join(
        f'<label class="check"><input type="checkbox" name="venue" value="{_e(name)}">'
        f'<span dir="ltr">{_e(name)}</span></label>'
        for name in VENUES
    )
    form = _form(
        "manual",
        "manual.open",
        boxes + _input("symbols", "الرموز (حتى 5، تفصلها فاصلة)"),
        "فتح الجلسة",
    )
    return _section("manual", "جلسة يدوية (60 دقيقة)", form)


def render_pipeline() -> str:
    body = _button("فك تجميد التطوير الذاتي", "si.unfreeze", {}, confirm="تفك التجميد؟") + _form(
        "nonparent",
        "release.activate_nonparent",
        _input("release_id", "تفعيل نسخة غير الأم (اكتب رقمها)"),
        "تفعيل",
    )
    return _section("pipeline", "التطوير الذاتي والنسخ", body)


def _reviewers(answer: Mapping[str, object]) -> str:
    """Each reviewer's vendor and verdict word only, tagged as an automatic review (4.13)."""
    rows = ""
    for entry in _entries(answer, "reviewers"):
        vendor, verdict = entry.get("vendor"), entry.get("verdict")
        if type(vendor) is str and verdict in {"APPROVE", "REJECT"}:
            word = "موافق" if verdict == "APPROVE" else "رافض"
            rows += _row(vendor, f"{word} · {REVIEW_TAG}", ltr=True)
    return rows


def render_approval(answer: Mapping[str, object]) -> str:
    """The card of 4.13 step 2: facts, origin, each reviewer's vendor and verdict word, the
    fingerprint and the two fixed lines. Nothing else of the answer is ever shown."""
    approval_id, fingerprint = answer.get("approval_id"), answer.get("fingerprint")
    kind = answer.get("kind")
    if type(approval_id) is not str or type(fingerprint) is not str or type(kind) is not str:
        return ""
    facts = "".join(
        _row(str(entry["k"]), _scalar("v", entry.get("v")))
        for entry in _entries(answer, "facts")
        if type(entry.get("k")) is str
    )
    reviewers = _reviewers(answer)
    body = f'<span class="chip" dir="ltr">{_e(kind)} · {_e(approval_id)}</span>'
    body += _row("البصمة", fingerprint)
    if "origin" in answer:
        body += _row("المصدر", _scalar("origin", answer["origin"]))
    if facts:
        body += f'<div class="facts"><strong>حقائق يحسبها الصندوق الآمن</strong>{facts}</div>'
    if reviewers:
        body += f'<div class="facts"><strong>المراجعات</strong>{reviewers}</div>'
    body += "".join(f'<p class="fixed">{_e(line)}</p>' for line in CARD_LINES)
    if type(answer.get("expires_ns")) is int:
        body += _row("ينتهي", _scalar("expires_ns", answer["expires_ns"]))
    content, verbs = answer.get("content"), DECISION_VERBS.get(kind)
    if verbs is not None and isinstance(content, dict) and answer.get("state", "OPEN") == "OPEN":
        args = {"approval_id": approval_id, "content": content, "fingerprint": fingerprint}
        body += (
            '<div class="pair-buttons">'
            + _button("موافق", verbs[0], args, confirm=f"توافق على {fingerprint}؟", tone="go")
            + _button("رفض", verbs[1], args, confirm=f"ترفض {fingerprint}؟")
            + "</div>"
        )
    return f'<article class="approval" id="approval-{_e(approval_id)}">{body}</article>'


def render_approvals(
    answer: Mapping[str, object] | None, details: Sequence[Mapping[str, object] | None]
) -> str:
    if not _available(answer):
        return _missing("approvals")
    cards = "".join(render_approval(item) for item in details if item is not None)
    body = cards or '<p class="muted">لا شيء ينتظرك</p>'
    return _section("approvals", SECTION_TITLES["approvals"], body)


def render_devices(answer: Mapping[str, object] | None) -> str:
    if answer is None or not _available(answer):
        return _missing("devices")
    rows = ""
    for entry in _entries(answer, "devices"):
        if type(entry.get("id")) is int:
            label = _scalar("label", entry.get("label"))
            until = _scalar("expires_ns", entry.get("expires_ns"))
            remove = _button("إزالة", "device.remove", {"id": entry["id"]}, confirm="تزيل الجهاز؟")
            rows += f'<div class="row"><span>{_e(label)} · ينتهي {_e(until)}</span>{remove}</div>'
    pending = ""
    for entry in _entries(answer, "pending"):
        code = entry.get("display_id")
        if type(code) is str:
            seen = f"{code} · {_scalar('source', entry.get('source'))}"
            seen += f" · {_scalar('device', entry.get('device'))}"
            approve = _button(
                "اعتماد هذا الجهاز", "device.add", {"display_id": code},
                confirm=f"تعتمد الجهاز {code}؟ تأكد من المصدر والجهاز.",
            )  # fmt: skip
            pending += f'<div class="row"><span dir="ltr">{_e(seen)}</span>{approve}</div>'
    body = rows or '<p class="muted">لا أجهزة</p>'
    if pending:
        body += f"<h3>طلبات اقتران تنتظر</h3>{pending}"
    return _section("devices", SECTION_TITLES["devices"], body)


def render_touchpoints(answer: Mapping[str, object] | None) -> str:
    if answer is None or not _available(answer):
        return _missing("touchpoints")
    rows = "".join(
        "<tr>" + "".join(f"<td>{_e(_scalar(key, entry.get(key)))}</td>" for key in TOUCH_KEYS)
        + "</tr>"
        for entry in _entries(answer, "items")
    )  # fmt: skip
    budget = "".join(
        _row(
            _scalar("k", entry.get("k")),
            f"{_scalar('used', entry.get('used'))} / {_scalar('cap', entry.get('cap'))}",
        )
        for entry in _entries(answer, "budget")
    )
    body = (
        "<table><thead><tr><th>النوع</th><th>الفعل</th><th>الموعد التالي</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )
    if budget:
        body += f"<h3>ميزانية تدخّلك</h3>{budget}"
    return _section("touchpoints", SECTION_TITLES["touchpoints"], body)


# ---------------------------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Config:
    origin: str = PAGE_ORIGIN
    host: str = PAGE_HOST
    sources: frozenset[str] = SOURCES


def _asset(name: str) -> bytes:
    return (STATIC_DIR / name).read_bytes()


def _fill(template: str, values: Mapping[str, str]) -> str:
    """The template's slots in one pass; a slot this page has no value for stays empty."""
    return SLOT.sub(lambda found: values.get(found.group(1), ""), template)


class Page:
    """The routes of the safe-box page; every sbox call goes through ``sbox`` (web.sock)."""

    def __init__(self, sbox: Sbox, config: Config | None = None) -> None:
        self._sbox = sbox
        self._config = config or Config()
        self._secret = secrets.token_bytes(32)
        self._index = _asset("index.html").decode("utf-8")
        self._pair = _asset("pair.html").decode("utf-8")
        self._static = {
            "/static/app.css": ("text/css; charset=utf-8", _asset("app.css")),
            "/static/app.js": ("text/javascript; charset=utf-8", _asset("app.js")),
        }

    def allows(self, peer_ip: str) -> bool:
        """The source allow-list (4.8), asked at accept by the server and again per request."""
        return peer_ip in self._config.sources

    def csrf(self, kind: str, token: str) -> str:
        digest = hashlib.sha256(token.encode("ascii")).digest()
        return hmac.new(self._secret, kind.encode("ascii") + b"\0" + digest, "sha256").hexdigest()

    def _csrf_ok(self, request: HttpRequest, kind: str, token: str) -> bool:
        sent = request.headers.get(CSRF_HEADER, "")
        return hmac.compare_digest(
            sent.encode("ascii", "replace"), self.csrf(kind, token).encode("ascii")
        )

    async def handle(self, request: HttpRequest) -> Response:  # noqa: PLR0911 - one refusal per check
        if not self.allows(request.peer_ip):
            return _refused(403, "SOURCE")
        if request.headers.get("host") != self._config.host:
            return _refused(421, "HOST")
        if request.headers.get("sec-fetch-dest", "").lower() in FRAMED_DESTINATIONS:
            return _refused(403, "FRAMED")
        if request.path.startswith("/act/") or request.path in {"/pair/start", "/pair/finish"}:
            if request.method != STATE_METHOD:
                return _refused(405, "METHOD")
            return await self._post(request)
        if request.method != HTTPMethod.GET:
            return _refused(405, "METHOD")
        return await self._get(request)

    # --- POST: state changes ----------------------------------------------------------------

    def _post_refusal(self, request: HttpRequest) -> Response | None:
        if request.headers.get("origin") != self._config.origin:
            return _refused(403, "ORIGIN")
        site = request.headers.get("sec-fetch-site")
        if site is not None and site != "same-origin":
            return _refused(403, "ORIGIN")
        media = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media != "application/json":
            return _refused(415, "JSON")
        return None

    async def _post(self, request: HttpRequest) -> Response:  # noqa: PLR0911 - one refusal per check
        refusal = self._post_refusal(request)
        if refusal is not None:
            return refusal
        if request.path == "/pair/start":
            return await self._pair_start(request)
        if request.path == "/pair/finish":
            return await self._pair_finish(request)
        verb = request.path.removeprefix("/act/")
        if verb not in ACT_VERBS:
            return _refused(404, "VERB")
        cookie = _token_text(request.cookie(DEVICE_COOKIE))
        if cookie is None:
            return _refused(401, "DEVICE")
        if not self._csrf_ok(request, "device", cookie):
            return _refused(403, "CSRF")
        args = _json_args(request.body)
        if args is None:
            return _refused(400, "ARGS")
        if verb == "key.submit" and key_submit_refusal(args) is not None:
            return _refused(400, "SEALED")
        answer = await self._sbox.ask(verb, {"args": args, "cookie": cookie})
        if answer is None:
            return _refused(502, "SBOX")
        if answer.get("refused") == "DEVICE":
            return _json(401, answer, set_cookie(DEVICE_COOKIE, "", 0))
        return _json(200, answer)

    async def _pair_start(self, request: HttpRequest) -> Response:
        if _json_args(request.body) != {}:
            return _refused(400, "ARGS")
        device = device_summary(request.headers.get("user-agent", ""))
        answer = await self._sbox.ask(
            "pair.start", {"args": {"device": device, "source": request.peer_ip}}
        )
        if answer is None:
            return _refused(502, "SBOX")
        pre = answer.get("pre")
        token = _token_text(pre if type(pre) is str else None)
        display = answer.get("display_id")
        if token is None or type(display) is not str:
            refused = answer.get("refused")
            return _refused(429 if refused in {"CAP", "RATE"} else 403, str(refused or "PAIR"))
        return _json(
            200,
            {"csrf": self.csrf("pre", token), "display_id": display, "ttl_s": PRE_MAX_AGE_S},
            set_cookie(PRE_COOKIE, token, PRE_MAX_AGE_S),
        )

    async def _pair_finish(self, request: HttpRequest) -> Response:
        token = _token_text(request.cookie(PRE_COOKIE))
        if token is None:
            return _refused(401, "PAIR")
        if not self._csrf_ok(request, "pre", token):
            return _refused(403, "CSRF")
        if _json_args(request.body) != {}:
            return _refused(400, "ARGS")
        answer = await self._sbox.ask(
            "pair.finish", {"args": {"pre": token, "source": request.peer_ip}}
        )
        if answer is None:
            return _refused(502, "SBOX")
        device = answer.get("device")
        cookie = _token_text(device if type(device) is str else None)
        if cookie is None:
            return _json(403, {"refused": str(answer.get("refused", "PAIR"))})
        return _json(
            200,
            {"paired": True},
            set_cookie(DEVICE_COOKIE, cookie, DEVICE_MAX_AGE_S),
            set_cookie(PRE_COOKIE, "", 0),
        )

    # --- GET: reads only ---------------------------------------------------------------------

    async def _get(self, request: HttpRequest) -> Response:  # noqa: PLR0911 - one answer per route
        path = request.path
        if path in self._static:
            media, body = self._static[path]
            return Response(200, body, media)
        if path == "/":
            return await self._device_page(request)
        if path == "/pair":
            return self._pair_page(request)
        if path == "/pair/status":
            token = _token_text(request.cookie(PRE_COOKIE))
            if token is None:
                return _json(200, {"state": "UNKNOWN"})
            answer = await self._sbox.ask("pair.status", {"args": {"pre": token}})
            if answer is None:
                return _refused(502, "SBOX")
            return _json(
                200, {key: answer[key] for key in ("display_id", "state") if key in answer}
            )
        if path.startswith("/view/"):
            return await self._view_json(request, path.removeprefix("/view/"))
        return _refused(404, "PATH")

    async def _view(self, cookie: str, args: Mapping[str, object]) -> Mapping[str, object] | None:
        return await self._sbox.ask("view", {"args": dict(args), "cookie": cookie})

    async def _view_json(self, request: HttpRequest, section: str) -> Response:
        cookie = _token_text(request.cookie(DEVICE_COOKIE))
        if cookie is None:
            return _refused(401, "DEVICE")
        if section not in POLLED_SECTIONS:
            return _refused(404, "SECTION")
        args: dict[str, object] = {"section": section}
        if section == "venue":
            venue = request.query.get("v", "")
            if venue not in VENUES:
                return _refused(400, "ARGS")
            args["v"] = venue
        answer = await self._view(cookie, args)
        if answer is None:
            return _refused(502, "SBOX")
        return _json(401 if answer.get("refused") == "DEVICE" else 200, answer)

    def _pair_page(self, request: HttpRequest) -> Response:
        token = _token_text(request.cookie(PRE_COOKIE))
        csrf = self.csrf("pre", token) if token is not None else ""
        body = _fill(self._pair, {"csrf": _e(csrf)})
        return Response(200, body.encode("utf-8"), "text/html; charset=utf-8")

    async def _device_page(self, request: HttpRequest) -> Response:
        cookie = _token_text(request.cookie(DEVICE_COOKIE))
        if cookie is None:
            return _redirect("/pair")
        header = await self._view(cookie, {"section": "header"})
        if header is None:
            return _refused(502, "SBOX")
        if header.get("refused") is not None:
            return _redirect("/pair", set_cookie(DEVICE_COOKIE, "", 0))
        phrase = header.get("phrase") if _available(header) else None
        names = (
            "golive_package",
            "numbers",
            "approvals",
            "devices",
            "touchpoints",
            "canary",
            "gap",
        )
        found = await asyncio.gather(
            *(self._view(cookie, {"section": name}) for name in names),
            *(self._view(cookie, {"section": "venue", "v": name}) for name in VENUES),
        )
        views = dict(zip(names, found[: len(names)], strict=True))
        venues = dict(zip(VENUES, found[len(names) :], strict=True))
        ids: list[str] = []
        listed = views["approvals"]
        items = listed.get("items") if _available(listed) and listed is not None else None
        if isinstance(items, list):
            ids = [
                str(item["approval_id"])
                for item in items[:APPROVALS_SHOWN]
                if isinstance(item, dict) and type(item.get("approval_id")) is str
            ]
        details = await asyncio.gather(
            *(self._view(cookie, {"section": "approval", "approval_id": item}) for item in ids)
        )
        sections = (
            render_canary(views["canary"])
            + render_protect(views["canary"])
            + render_approvals(listed, [d for d in details if _available(d)])
            + render_golive(views["golive_package"])
            + render_venues(venues)
            + render_gap(views["gap"])
            + render_numbers(views["numbers"])
            + render_keys(venues)
            + render_manual()
            + render_pipeline()
            + render_devices(views["devices"])
            + render_touchpoints(views["touchpoints"])
        )
        body = _fill(
            self._index,
            {
                "csrf": _e(self.csrf("device", cookie)),
                "phrase": render_header(phrase if type(phrase) is str else None),
                "sections": sections,
            },
        )
        return Response(200, body.encode("utf-8"), "text/html; charset=utf-8")


# ---------------------------------------------------------------------------------------------
# The server (PC2-05)
# ---------------------------------------------------------------------------------------------


@dataclass(eq=False, slots=True)
class _Conn:
    writer: asyncio.StreamWriter
    since: float
    busy: bool = False


async def _close(writer: asyncio.StreamWriter) -> None:
    """Flush what was written, then close. asyncio aborts a peer that does not answer the TLS
    close within SHUTDOWN_S (the server's ssl_shutdown_timeout); an evicted connection is already
    aborted."""
    writer.close()
    with contextlib.suppress(TimeoutError, OSError):
        async with asyncio.timeout(SHUTDOWN_S):
            await writer.wait_closed()


def _peer_ip(writer: asyncio.StreamWriter) -> str:
    peer = writer.get_extra_info("peername")
    try:
        address = ipaddress.ip_address(peer[0] if isinstance(peer, tuple) else "")
    except ValueError:
        return ""
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    return str(address)


class SbwebServer:
    """The connection rules of 4.8: 16 connections, a 5 s head, a 10 s idle keep-alive, the
    oldest idle connection closed to admit a new one, the handshake off the accept path; and at
    accept, before any TLS: the source allow-list and at most 32 handshakes in flight."""

    def __init__(
        self,
        page: Page,
        context: ssl.SSLContext,
        *,
        max_connections: int = MAX_CONNECTIONS,
        handshakes_max: int = HANDSHAKES_MAX,
        handshake_s: float = HANDSHAKE_S,
        head_s: float = HEAD_S,
        idle_s: float = IDLE_S,
    ) -> None:
        self._page = page
        self._context = context
        self._max = max_connections
        self._handshakes_max = handshakes_max
        self._handshake_s = handshake_s
        self._head_s = head_s
        self._idle_s = idle_s
        self._conns: set[_Conn] = set()
        self._handshaking: set[asyncio.WriteTransport] = set()
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._server: asyncio.Server | None = None

    @property
    def open_connections(self) -> int:
        return len(self._conns)

    @property
    def handshaking(self) -> int:
        return len(self._handshaking)

    async def start(self, sock: socket.socket) -> None:
        """Plain accept; each connection's TLS handshake runs in its own task (``_handshake``)."""
        self._server = await asyncio.start_server(self._accept, sock=sock, limit=HEAD_MAX)

    async def serve_forever(self) -> None:
        if self._server is None:
            raise RuntimeError("not started")
        await self._server.serve_forever()

    async def close(self) -> None:
        if self._server is None:
            return
        self._server.close()
        for transport in list(self._handshaking):
            transport.abort()
        for writer in list(self._writers):
            writer.transport.abort()
        self._server.abort_clients()
        self._conns.clear()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(5):
                await self._server.wait_closed()

    def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """At accept, before any TLS byte: a source outside the allow-list, or one connection
        more than ``handshakes_max`` still in their handshake, is closed at once (it never counts
        toward the 16 and never evicts his idle connections). The writer is known before
        anything awaits, so the server's close reaches it even when its task never ran."""
        plain = writer.transport
        if not self._page.allows(_peer_ip(writer)) or self.handshaking >= self._handshakes_max:
            plain.abort()
            return
        self._handshaking.add(plain)
        self._writers.add(writer)
        task = asyncio.get_running_loop().create_task(self._client(reader, writer))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _handshake(self, writer: asyncio.StreamWriter) -> bool:
        """The TLS handshake of one connection, in its own task, under HANDSHAKE_S."""
        plain = writer.transport
        try:
            await writer.start_tls(
                self._context,
                ssl_handshake_timeout=self._handshake_s,
                ssl_shutdown_timeout=SHUTDOWN_S,
            )
        except Exception:  # noqa: BLE001 - a failed handshake ends only this connection
            plain.abort()
            return False
        finally:
            self._handshaking.discard(plain)
        return True

    async def _head(self, reader: asyncio.StreamReader, *, first: bool) -> bytes | None:
        """The next request head: the first within head_s of the handshake; a later one may
        start up to idle_s after the last answer and must then be complete within head_s of its
        first byte. None closes the connection."""
        try:
            if first:
                async with asyncio.timeout(self._head_s):
                    return await reader.readuntil(b"\r\n\r\n")
            async with asyncio.timeout(self._idle_s):
                lead = await reader.readexactly(1)
            async with asyncio.timeout(self._head_s):
                return lead + await reader.readuntil(b"\r\n\r\n")
        except (TimeoutError, OSError, EOFError, asyncio.LimitOverrunError):
            return None

    def _admit(self, conn: _Conn) -> bool:
        if len(self._conns) >= self._max:
            idle = [c for c in self._conns if not c.busy]
            if not idle:
                return False
            oldest = min(idle, key=lambda c: c.since)
            self._conns.discard(oldest)
            oldest.writer.transport.abort()
        self._conns.add(conn)
        return True

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        loop = asyncio.get_running_loop()
        conn = _Conn(writer, loop.time())
        peer_ip = _peer_ip(writer)
        try:
            if not await self._handshake(writer):
                return
            conn.since = loop.time()
            if not self._admit(conn):  # all 16 are busy with a request: this one is refused
                return
            first = True
            while True:
                head = await self._head(reader, first=first)
                if head is None:
                    return
                conn.busy = True
                response, keep = await self._answer(reader, head, peer_ip)
                try:
                    async with asyncio.timeout(self._head_s):
                        writer.write(response.encode(keep_alive=keep))
                        await writer.drain()
                except (TimeoutError, OSError):
                    return
                if not keep:
                    return
                conn.busy = False
                conn.since = loop.time()
                first = False
        finally:
            self._conns.discard(conn)
            try:
                await _close(writer)
            finally:
                self._writers.discard(writer)

    async def _answer(
        self, reader: asyncio.StreamReader, head: bytes, peer_ip: str
    ) -> tuple[Response, bool]:
        try:
            method, target, headers = parse_head(head[:-4])
            length = body_length(headers)
            async with asyncio.timeout(self._head_s):
                body = await reader.readexactly(length)
        except HttpError as error:
            return _refused(error.status, error.code), False
        except (TimeoutError, OSError, EOFError):
            return _refused(400, "BODY"), False
        split = urlsplit(target)
        request = HttpRequest(
            method, split.path, dict(parse_qsl(split.query)), headers, body, peer_ip
        )
        try:
            response = await self._page.handle(request)
        except Exception:  # noqa: BLE001 - one request's fault never ends the server
            return _refused(500, "PAGE"), False
        return response, not request.closing


# ---------------------------------------------------------------------------------------------
# The entry (the trader-sbox supervisor starts it as uid 1012 with the bound port as fd 4)
# ---------------------------------------------------------------------------------------------


def server_context(cert: Path, key: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    context.set_alpn_protocols(["http/1.1"])
    return context


_OPTIONS: Final = frozenset(
    {"--fd", "--cert", "--key", "--web-sock", "--origin", "--host", "--sources"}
)


def _options(argv: Sequence[str]) -> dict[str, str]:
    if len(argv) % 2:
        raise SystemExit("usage: sbweb --cert PATH --key PATH [--fd N] [--web-sock PATH]")
    found = dict(zip(argv[::2], argv[1::2], strict=True))
    if not set(found) <= _OPTIONS or not {"--cert", "--key"} <= set(found):
        raise SystemExit("usage: sbweb --cert PATH --key PATH [--fd N] [--web-sock PATH]")
    return found


async def _serve(server: SbwebServer, sock: socket.socket) -> None:
    await server.start(sock)
    try:
        await server.serve_forever()
    finally:
        await server.close()


def main(argv: Sequence[str] | None = None) -> int:
    prepare_process()
    found = _options(list(sys.argv[1:] if argv is None else argv))
    context = server_context(Path(found["--cert"]), Path(found["--key"]))
    config = Config(
        origin=found.get("--origin", PAGE_ORIGIN),
        host=found.get("--host", PAGE_HOST),
        sources=frozenset(found["--sources"].split(",")) if "--sources" in found else SOURCES,
    )
    sock = socket.socket(fileno=int(found.get("--fd", str(LISTEN_FD))))
    sock.settimeout(0.0)
    page = Page(SboxLink(unix_connector(found.get("--web-sock", WEB_SOCK))), config)
    asyncio.run(_serve(SbwebServer(page, context), sock))
    return 0
