"""R7 SAFE_BOX PTY custody and closed sign-in relay (B6, AMENDMENT 6, D2 option X).

Only this process sees raw terminal bytes. The detector copies below are pinned by the L0
login corpus; importing SERVICE/L0 parsers would violate the SAFE_BOX import boundary.
A relay completes at VERIFYING after a clean helper exit, never DONE_OK: the runner must run
the official STATUS probe, then core owns the canary. No account credential is read here.
"""

import asyncio
import errno
import os
import re
import uuid
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final, Protocol
from urllib.parse import urlsplit

from trader_safebox.attestd.slots import Lease, SlotPool
from trader_safebox.attestd.spawn_profile import (
    LaunchProfile,
    LoginKind,
    LoginRow,
    ProfileHeldError,
)

MAX_URL_CHARS: Final = 2048
_HTTPS: Final = "https"
_HTTPS_PORT: Final = 443
RING_BYTES: Final = 64 * 1024
_READ_BYTES: Final = 4096
_MAX_CODE_WIRE_BYTES: Final = 2049
_MAX_EXIT_CODE: Final = 255
_MAX_ATTEMPTS: Final = 3
_EVENT_CAPACITY: Final = 8
_MILLISECONDS: Final = 1000
_CLEANUP_SECONDS: Final = 15
_HOST_CODE_LIMIT: Final = 64
_CODE: Final = re.compile(r"[\x21-\x7e]{8,2048}")
_DEVICE_CODE: Final = re.compile(r"[A-Za-z0-9-]{4,32}")
_IDENTIFIER: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_MENU_KEYS: Final = frozenset({"\r", "1", "2", "3", "4", "5", "6", "7", "8", "9"})
_UNEXPECTED_PROMPT: Final = re.compile(
    r"(?im)^(?:enter|paste|type|select|choose|input|please enter|please paste)"
    r"\b[^\r\n]{0,256}[:?>]\s*$"
)

_OSC: Final = r"(?:\x1b\]|\x9d)(?P<osc>[^\x07\x1b\x9c]*)(?:\x07|\x1b\\|\x9c)"
_STRING_SEQUENCE: Final = r"(?:\x1b[PX^_]|[\x90\x98\x9e\x9f])[^\x1b\x9c]*(?:\x1b\\|\x9c)"
_CSI: Final = r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"
_CHARSET: Final = r"\x1b[()*+\-./][ -~]"
_OTHER_ESCAPE: Final = r"\x1b[ -/]*[0-~]"
_TERMINAL: Final = re.compile(f"{_OSC}|{_STRING_SEQUENCE}|{_CSI}|{_CHARSET}|{_OTHER_ESCAPE}")
_CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_OSC_LINK: Final = "8;"
_OSC_LINK_FIELDS: Final = 3
"""An OSC-8 hyperlink opens with ``8;<params>;<target>``."""

# --- anchored texts and sign-in screens -----------------------------------------------------------

_ERROR_PREFIX: Final = re.compile(r"(?i)^(?:(?:api\s+)?error:\s*)+")
_URL_CANDIDATE: Final = re.compile(
    r"(?i)\b(?:[a-z][a-z0-9+.-]{0,15}://|javascript:|vbscript:|data:)[^\s<>\"'`]+"
)
_URL_TRAILING: Final = ".,;:!?)]}'\""
_TOKEN_PREFIXED: Final = re.compile(
    r"\bsk-[A-Za-z0-9_-]{8,}|\beyJ[A-Za-z0-9_-]{6,}|\b(?:gh[opsu]_|github_pat_)[A-Za-z0-9_]{8,}"
    r"|\bya29\.[A-Za-z0-9._-]{8,}|\bAIza[A-Za-z0-9_-]{8,}|\bxai-[A-Za-z0-9_-]{8,}"
)
_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")
_DIGIT: Final = re.compile(r"[0-9]")
_LOWER: Final = re.compile(r"[a-z]")
_UPPER: Final = re.compile(r"[A-Z]")
_PASSWORD_PROMPT: Final = re.compile(
    r"(?i)\b(?:password|passphrase)s?\b"
    "|كلمة المرور"
    "|كلمة السر"
)
"""English "password" or "passphrase" as a whole word (or its plural; "passwordless" is not one),
or the Arabic words for a password (brain plan B6)."""


def _terminal_piece(match: re.Match[str]) -> str:
    osc = match["osc"]
    if osc is not None and osc.startswith(_OSC_LINK):
        fields = osc.split(";", _OSC_LINK_FIELDS - 1)
        target = fields[-1] if len(fields) == _OSC_LINK_FIELDS else ""
        return f"{target} " if target else ""
    return ""


def strip_terminal(text: str) -> str:
    """``text`` without terminal escapes: CSI, OSC, DCS/SOS/PM/APC strings, charset and other ESC
    sequences and control characters are removed; the target of an OSC-8 hyperlink is kept
    (followed by a space) so that the URL a link really opens can be checked; ``\\r\\n`` and a
    lone ``\\r`` become ``\\n``; tabs and newlines stay."""
    plain = _TERMINAL.sub(_terminal_piece, text)
    plain = plain.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", plain)


class UrlRefusal(StrEnum):
    """Why a URL on a sign-in screen was refused (the runner then refuses the sign-in)."""

    SCHEME = "SCHEME"
    USERINFO = "USERINFO"
    PORT = "PORT"
    HOST = "HOST"
    MALFORMED = "MALFORMED"


def check_login_url(url: str, hosts: frozenset[str]) -> UrlRefusal | None:
    """``None`` if ``url`` is an https URL whose host is exactly one of ``hosts``.

    Refused: another scheme (``http``, ``javascript:``, ``data:``), a user part
    (``https://good.example@evil.example/``), a port other than 443, a host that is not in the set
    (a look-alike or a sub-domain included), and anything malformed (white space, a backslash,
    text that is not ASCII, longer than ``MAX_URL_CHARS``). Core checks the same again before
    the portal shows a URL (task B7).
    """
    if len(url) > MAX_URL_CHARS or not url.isascii() or "\\" in url or any(map(str.isspace, url)):
        return UrlRefusal.MALFORMED
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return UrlRefusal.MALFORMED
    checks = (
        (parts.scheme.lower() != _HTTPS, UrlRefusal.SCHEME),
        ("@" in parts.netloc, UrlRefusal.USERINFO),
        (port is not None and port != _HTTPS_PORT, UrlRefusal.PORT),
        (not parts.hostname, UrlRefusal.MALFORMED),
        (parts.hostname not in hosts, UrlRefusal.HOST),
    )
    return next((refusal for failed, refusal in checks if failed), None)


@dataclass(frozen=True, slots=True)
class LoginView:
    """What a sign-in screen shows, as the runner may act on it (never the raw text).

    ``url`` is set only when every URL on the screen passed ``check_login_url``; otherwise
    ``refusal`` names the first failure and ``refused_host`` its host (or ``None``).
    """

    url: str | None
    refusal: UrlRefusal | None
    refused_host: str | None
    device_code: str | None
    paste_prompt: bool
    password_prompt: bool
    token_shaped: bool
    success: bool


def _token_shaped(text: str) -> bool:
    if _TOKEN_PREFIXED.search(text):
        return True
    return any(
        _DIGIT.search(run) and _LOWER.search(run) and _UPPER.search(run)
        for run in _LONG_RUN.findall(text)
    )


def _host_of(url: str) -> str | None:
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    if host is None:
        return None
    safe = re.sub(r"[^A-Za-z0-9_.:-]", "_", host)
    return (re.sub(r"^[^A-Za-z0-9]+", "", safe) or "unknown")[:_HOST_CODE_LIMIT]


def _starts_line(patterns: Iterable[str], lines: Sequence[str]) -> bool:
    return any(re.match(pattern, line) for pattern in patterns for line in lines)


def extract_login(text: str, spec: LoginRow) -> LoginView:
    """Read a sign-in screen (the PTY text of the CLI's official sign-in, task B6).

    The text is first cleaned by ``strip_terminal``. Every URL-like token (any ``scheme://`` and
    ``javascript:``, ``vbscript:``, ``data:``) must pass ``check_login_url`` with the spec's hosts;
    the first one that does not refuses the screen. A password or passphrase prompt (English or
    Arabic) and token-shaped text (``sk-``, ``eyJ``, ``gh[opsu]_`` and similar prefixes, or a run
    of 40 or more base64 characters mixing digits, lower and upper case) are reported; the URLs
    themselves are left out of the token check (their state and challenge values look like
    tokens by design).
    """
    clean = strip_terminal(text)
    urls = [token.rstrip(_URL_TRAILING) for token in _URL_CANDIDATE.findall(clean)]
    refusal: UrlRefusal | None = None
    refused_host: str | None = None
    for url in urls:
        refusal = check_login_url(url, frozenset(spec.url_hosts))
        if refusal is not None:
            refused_host = _host_of(url)
            break
    rest = _URL_CANDIDATE.sub(" ", clean)
    lines = [line.strip() for line in clean.splitlines()]
    device_code = None
    if spec.kind is LoginKind.DEVICE_CODE:
        found = re.search(spec.code_regex, rest)
        device_code = None if found is None else found[0]
    success = () if spec.success_detector is None else (spec.success_detector,)
    return LoginView(
        url=urls[0] if urls and refusal is None else None,
        refusal=refusal,
        refused_host=refused_host,
        device_code=device_code,
        paste_prompt=_starts_line(spec.paste_prompts, lines),
        password_prompt=_PASSWORD_PROMPT.search(clean) is not None,
        token_shaped=_token_shaped(rest),
        success=_starts_line(success, lines),
    )


@dataclass(frozen=True, slots=True)
class PeerIdentity:
    """Actual SO_PEERCRED pid/uid, supplied only by the authenticated server boundary."""

    uid: int
    pid: int

    def __post_init__(self) -> None:
        if type(self.uid) is not int or type(self.pid) is not int or self.uid < 0 or self.pid <= 0:
            raise SignInError("invalid sign-in peer")


class SignInError(ValueError):
    """Closed local refusal; never includes raw text, a pasted code or a backend exception."""


class RelayState(StrEnum):
    """The relay cannot claim DONE_OK; only the subsequent official status probe can."""

    STARTING = "STARTING"
    WAITING_USER = "WAITING_USER"
    CODE_SUBMITTED = "CODE_SUBMITTED"
    VERIFYING = "VERIFYING"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class RelayReason(StrEnum):
    PROFILE_HELD = "PROFILE_HELD"
    BUSY = "BUSY"
    PASSWORD_PROMPT_REFUSED = "PASSWORD_PROMPT_REFUSED"  # noqa: S105 -- closed reason, no secret
    URL_HOST_REFUSED = "URL_HOST_REFUSED"
    TOKEN_SHAPED_REFUSED = "TOKEN_SHAPED_REFUSED"  # noqa: S105 -- closed reason, no secret
    UNEXPECTED_PROMPT = "UNEXPECTED_PROMPT"
    ATTEMPTS_EXHAUSTED = "ATTEMPTS_EXHAUSTED"
    TTL = "TTL"
    IDLE = "IDLE"
    CANCELLED = "CANCELLED"
    CLI_ERROR = "CLI_ERROR"
    CLEANUP_REFUSED = "CLEANUP_REFUSED"


FINAL_RELAY_STATES: Final = frozenset(
    {RelayState.VERIFYING, RelayState.FAILED, RelayState.EXPIRED, RelayState.CANCELLED}
)


def identifier(value: object) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise SignInError("invalid sign-in identifier")
    return value


def code_bytes(value: object, row: LoginRow) -> bytes:
    """The hard B6 grammar and the trusted provider pattern must BOTH admit the input."""
    if (
        type(value) is not str
        or _CODE.fullmatch(value) is None
        or re.fullmatch(row.code_regex, value) is None
    ):
        raise SignInError("invalid sign-in code")
    return value.encode("ascii") + b"\r"


@dataclass(frozen=True, slots=True)
class RelayEvent:
    """The ONLY output of a sign-in. No arbitrary output/reason field exists."""

    session_id: str
    state: RelayState
    url: str | None = field(default=None, repr=False)
    needs_paste: bool = False
    user_code: str | None = field(default=None, repr=False)
    reason: RelayReason | None = None

    def __post_init__(self) -> None:
        identifier(self.session_id)
        if type(self.state) is not RelayState or type(self.needs_paste) is not bool:
            raise SignInError("invalid relay state")
        if self.reason is not None and type(self.reason) is not RelayReason:
            raise SignInError("invalid relay reason")
        if self.url is not None and (
            type(self.url) is not str
            or check_login_url(self.url, frozenset({_host_of(self.url) or ""})) is not None
        ):
            raise SignInError("invalid relay URL")
        if self.user_code is not None and (
            type(self.user_code) is not str or _DEVICE_CODE.fullmatch(self.user_code) is None
        ):
            raise SignInError("invalid relay device code")
        if self.state is RelayState.WAITING_USER:
            if self.url is None or not (self.needs_paste or self.user_code is not None):
                raise SignInError("incomplete relay challenge")
        elif self.url is not None or self.needs_paste or self.user_code is not None:
            raise SignInError("challenge outside waiting state")
        if self.state is RelayState.FAILED and self.reason is None:
            raise SignInError("failed relay has no reason")


class RawRing:
    """One fixed allocation; discarded bytes and the complete allocation are overwritten.

    Temporary decoding/filter strings stay inside SAFE_BOX. No repr, log, file or IPC path
    receives them. The bounded overlap also catches dangerous text split across PTY reads.
    """

    def __init__(self) -> None:
        self._data = bytearray(RING_BYTES)
        self._length = 0

    def append(self, data: bytes) -> None:
        if type(data) is not bytes or len(data) > _READ_BYTES:
            raise SignInError("invalid PTY read")
        keep = min(self._length, RING_BYTES - len(data))
        if keep < self._length:
            self._data[:keep] = self._data[self._length - keep : self._length]
        self._data[keep : keep + len(data)] = data
        self._length = keep + len(data)

    def text(self) -> str:
        return self._data[: self._length].decode("utf-8", errors="replace")

    def clear(self) -> None:
        self._data[:] = b"\0" * RING_BYTES
        self._length = 0


class SignInProcess(Protocol):
    """Trusted SAFE_BOX/IMAGE process port. wait succeeds only after helper group cleanup.

    The root helper chooses argv, uid, HOME, environment and limits. EOF of the PTY is not a
    success receipt. close MUST cancel/kill/sweep and wait for cleanup before returning.
    """

    async def read(self, limit: int) -> bytes: ...

    async def write(self, data: bytes) -> None: ...

    async def wait(self) -> int: ...

    async def close(self) -> None: ...


class SignInPort(Protocol):
    """account_id is an authenticated routing label, never a path or HOME override."""

    async def start(self, profile: LaunchProfile, account_id: str) -> SignInProcess: ...


class OwnedPty:
    """Nonblocking master received from the root helper by SCM_RIGHTS; never forwarded.

    The trusted composition supplies helpers that decode the authenticated, closed helper
    receipt and perform cancellation plus group cleanup. No caller controls these callbacks.
    A successful wait callback is an exit code, not a waitpid status or a PTY EOF.
    """

    def __init__(
        self,
        master_fd: int,
        *,
        wait: Callable[[], Awaitable[int]],
        cleanup: Callable[[], Awaitable[None]],
    ) -> None:
        if type(master_fd) is not int or master_fd < 0 or not os.isatty(master_fd):
            raise SignInError("helper did not transfer a PTY")
        self._fd = master_fd
        self._wait = wait
        self._cleanup = cleanup
        os.set_blocking(master_fd, False)

    async def _ready(self, *, writing: bool) -> None:
        if self._fd < 0:
            raise SignInError("PTY is closed")
        descriptor = self._fd
        loop = asyncio.get_running_loop()
        ready: asyncio.Future[None] = loop.create_future()

        def available() -> None:
            if not ready.done():
                ready.set_result(None)

        add = loop.add_writer if writing else loop.add_reader
        remove = loop.remove_writer if writing else loop.remove_reader
        add(descriptor, available)
        try:
            await ready
        finally:
            remove(descriptor)

    async def read(self, limit: int) -> bytes:
        if type(limit) is not int or not 0 < limit <= _READ_BYTES:
            raise SignInError("invalid PTY read bound")
        while self._fd >= 0:
            try:
                return os.read(self._fd, limit)
            except BlockingIOError:
                await self._ready(writing=False)
            except OSError as error:
                if error.errno == errno.EIO:
                    return b""  # Linux master after the last slave closes; NOT success.
                raise
        raise SignInError("PTY is closed")

    async def write(self, data: bytes) -> None:
        if type(data) is not bytes or not data or len(data) > _MAX_CODE_WIRE_BYTES:
            raise SignInError("invalid PTY write")
        offset = 0
        while offset < len(data):
            if self._fd < 0:
                raise SignInError("PTY is closed")
            try:
                count = os.write(self._fd, data[offset:])
                if count <= 0:
                    raise SignInError("PTY write failed")
                offset += count
            except BlockingIOError:
                await self._ready(writing=True)

    async def wait(self) -> int:
        result = await self._wait()
        if type(result) is not int or not 0 <= result <= _MAX_EXIT_CODE:
            raise SignInError("invalid helper exit")
        return result

    async def close(self) -> None:
        try:
            await self._cleanup()
        finally:
            if self._fd >= 0:
                os.close(self._fd)
                self._fd = -1


async def _join(task: asyncio.Task[None]) -> bool:
    """Wait until ``task`` is done without ever forwarding this caller's cancellation into it.

    ``asyncio.gather`` cancels its children when the awaiting caller is cancelled (a shutdown
    cancels every connection task), which interrupted the relay's mandatory cleanup and held
    the shared helper and the provider lease. ``asyncio.wait`` neither cancels the task nor
    raises its outcome (a relay cancelled before it started included). True when the caller
    was cancelled meanwhile; the caller re-raises that cancellation after its bookkeeping.
    """
    cancelled = False
    while not task.done():
        try:
            await asyncio.wait((task,))
        except asyncio.CancelledError:
            cancelled = True
    return cancelled


@dataclass(slots=True, repr=False)
class _Session:
    profile: LaunchProfile
    account_id: str
    peer: PeerIdentity
    session_id: str
    lease: Lease
    events: asyncio.Queue[RelayEvent]
    ring: RawRing
    process: SignInProcess | None = None
    task: asyncio.Task[None] | None = None
    state: RelayState = RelayState.STARTING
    attempts: int = 0
    waiting: bool = False
    recognized: bool = False
    running: bool = False
    released: bool = False
    cleaning: bool = False
    cancel_reason: RelayReason = RelayReason.CANCELLED
    last_event: RelayEvent | None = None
    input_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class SignInRelay:
    """One session per provider, sharing the call pool so a session excludes ALL its calls.

    A successful session remains leased until cleanup finishes. Cleanup failure intentionally
    holds that provider; neither EOF nor a client cancel can release an uncleared process.
    A session exists only while its authenticated start connection exists (server owns it).
    """

    def __init__(self, slots: SlotPool, port: SignInPort) -> None:
        if type(slots) is not SlotPool:
            raise SignInError("invalid sign-in pool")
        self._slots = slots
        self._port = port
        self._sessions: dict[str, _Session] = {}

    def uses(self, slots: SlotPool) -> bool:
        return self._slots is slots

    def active(self, provider: str) -> bool:
        return any(
            item.profile.provider == provider and not item.released
            for item in self._sessions.values()
        )

    def _owned(self, profile: LaunchProfile, session_id: str, peer: PeerIdentity) -> _Session:
        item = self._sessions.get(identifier(session_id))
        if item is None or item.profile is not profile or item.peer != peer:
            raise SignInError("unknown sign-in session")
        return item

    async def start(self, profile: LaunchProfile, account_id: str, *, peer: PeerIdentity) -> str:
        identifier(account_id)
        if type(peer) is not PeerIdentity or peer.uid != profile.runner_uid:
            raise SignInError("sign-in peer/profile mismatch")
        peer.__post_init__()
        profile.require_ready()
        row = profile.login
        if row is None or not row.argv or not row.url_hosts or row.code_regex == "(?!)":
            raise ProfileHeldError("sign-in metadata is not pinned")
        row.__post_init__()
        if any(key not in _MENU_KEYS for key in row.menu_keys):
            raise ProfileHeldError("sign-in menu is not supported")
        lease = self._slots.acquire(profile.provider)
        session_id = uuid.uuid4().hex
        item = _Session(
            profile, account_id, peer, session_id, lease, asyncio.Queue(_EVENT_CAPACITY), RawRing()
        )
        self._sessions[session_id] = item
        item.events.put_nowait(RelayEvent(session_id, RelayState.STARTING))
        item.task = asyncio.create_task(self._run(item))
        return session_id

    async def next_event(
        self, profile: LaunchProfile, session_id: str, *, peer: PeerIdentity
    ) -> RelayEvent:
        return await self._owned(profile, session_id, peer).events.get()

    def _emit(self, item: _Session, event: RelayEvent) -> None:
        event.__post_init__()
        if event == item.last_event:
            return
        item.last_event = event
        item.state = event.state
        # A slow/dead peer cannot make an unbounded queue or hold up process cleanup. All
        # discarded entries are already filtered relay events, never codes or raw bytes.
        if item.events.full():
            item.events.get_nowait()
        item.events.put_nowait(event)

    async def code(
        self, profile: LaunchProfile, session_id: str, code: str, *, peer: PeerIdentity
    ) -> RelayEvent:
        item = self._owned(profile, session_id, peer)
        row = item.profile.login
        if row is None:
            raise SignInError("sign-in metadata unavailable")
        data = code_bytes(code, row)
        async with item.input_lock:
            # The final event follows the cleanup receipt, so during the relay's own cleanup
            # (refusal, IDLE/TTL expiry or exit) the state can still read WAITING_USER. No
            # input may reach a prompt the relay already refused or abandoned.
            if (
                item.cleaning
                or item.state in FINAL_RELAY_STATES
                or not item.waiting
                or item.process is None
            ):
                raise SignInError("sign-in is not awaiting code")
            if item.attempts >= _MAX_ATTEMPTS:
                await self.cancel(
                    profile, session_id, peer=peer, reason=RelayReason.ATTEMPTS_EXHAUSTED
                )
                raise SignInError("sign-in attempts exhausted")
            item.attempts += 1
            item.waiting = False
            # Erase prior prompt/challenge, so a repeated wait requires NEW PTY output and
            # terminal echo of the pasted code can never be interpreted as a device code.
            item.ring.clear()
            await item.process.write(data)
            event = RelayEvent(session_id, RelayState.CODE_SUBMITTED)
            self._emit(item, event)
            return event

    async def cancel(
        self,
        profile: LaunchProfile,
        session_id: str,
        *,
        peer: PeerIdentity,
        reason: RelayReason = RelayReason.CANCELLED,
    ) -> RelayEvent:
        item = self._owned(profile, session_id, peer)
        if reason is RelayReason.ATTEMPTS_EXHAUSTED:
            item.cancel_reason = reason
        caller_cancelled = False
        if item.task is not None and not item.task.done():
            if not item.running and not item.released:
                item.ring.clear()
                self._slots.release(item.lease)
                item.released = True
            # A second control/disconnect must not interrupt the first cancellation's
            # mandatory cleanup, and no control/disconnect may interrupt the cleanup of a
            # relay that already ended on its own (refusal, IDLE/TTL expiry or exit): an
            # interrupted cleanup cannot be confirmed, so it would hold the shared helper
            # and the provider lease. All control sockets wait for the same task/receipt.
            if item.task.cancelling() == 0 and not item.cleaning:
                item.task.cancel()
            # A handler cancelled while it waits (a shutdown cancels every connection task)
            # still waits for that receipt and never forwards its cancellation into it.
            caller_cancelled = await _join(item.task)
        if item.last_event is None or item.last_event.state not in FINAL_RELAY_STATES:
            state = (
                RelayState.FAILED
                if reason is RelayReason.ATTEMPTS_EXHAUSTED
                else (RelayState.CANCELLED)
            )
            self._emit(item, RelayEvent(session_id, state, reason=reason))
        if caller_cancelled:
            raise asyncio.CancelledError
        return item.last_event or RelayEvent(session_id, RelayState.CANCELLED, reason=reason)

    async def forget(self, profile: LaunchProfile, session_id: str, *, peer: PeerIdentity) -> None:
        item = self._owned(profile, session_id, peer)
        try:
            await self.cancel(profile, session_id, peer=peer)
        finally:
            # Also when this disconnect handler was cancelled while it waited: a session whose
            # cleanup is confirmed is forgotten; an unconfirmed cleanup keeps it (and its hold).
            final = item.last_event
            if (
                final is not None
                and final.state in FINAL_RELAY_STATES
                and final.reason is not RelayReason.CLEANUP_REFUSED
            ):
                self._sessions.pop(session_id, None)

    def _screen(  # noqa: PLR0911 -- closed refusal precedence before challenge projection
        self, item: _Session, *, eof: bool = False
    ) -> RelayReason | None:
        row = item.profile.login
        if row is None:
            return RelayReason.PROFILE_HELD
        text = item.ring.text()
        view = extract_login(text, row)
        # Detect dangerous output even in an unterminated line. Do not expose any fragment
        # of a URL or OSC-8 target while its terminal sequence/line is still arriving.
        if view.password_prompt:
            return RelayReason.PASSWORD_PROMPT_REFUSED
        if view.token_shaped:
            return RelayReason.TOKEN_SHAPED_REFUSED
        if not view.paste_prompt and _UNEXPECTED_PROMPT.search(strip_terminal(text)) is not None:
            return RelayReason.UNEXPECTED_PROMPT
        complete = text if eof else text[: max(text.rfind("\n"), text.rfind("\r")) + 1]
        stable = extract_login(complete, row)
        if stable.refusal is not None:
            return RelayReason.URL_HOST_REFUSED
        if view.success:
            item.recognized = True
            return None  # A success line alone NEVER completes the relay.
        if stable.url is not None and (view.paste_prompt or stable.device_code is not None):
            if (
                stable.device_code is not None
                and _DEVICE_CODE.fullmatch(stable.device_code) is None
            ):
                return RelayReason.UNEXPECTED_PROMPT
            item.recognized = True
            item.waiting = view.paste_prompt and row.kind is LoginKind.PASTE_CODE
            self._emit(
                item,
                RelayEvent(
                    item.session_id,
                    RelayState.WAITING_USER,
                    stable.url,
                    item.waiting,
                    stable.device_code,
                ),
            )
        return None

    async def _monitor(self, item: _Session) -> RelayEvent:
        row, process = item.profile.login, item.process
        if row is None or process is None:
            raise SignInError("sign-in process unavailable")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + row.ttl_ms / _MILLISECONDS
        for key in row.menu_keys:
            await process.write(key.encode("ascii"))
        reason: RelayReason | None
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                return RelayEvent(item.session_id, RelayState.EXPIRED, reason=RelayReason.TTL)
            idle_s = row.idle_ms / _MILLISECONDS
            try:
                async with asyncio.timeout(min(remaining, idle_s)):
                    data = await process.read(_READ_BYTES)
            except TimeoutError:
                reason = RelayReason.TTL if loop.time() >= deadline else RelayReason.IDLE
                return RelayEvent(item.session_id, RelayState.EXPIRED, reason=reason)
            if not data:
                reason = self._screen(item, eof=True)
                if reason is not None:
                    return RelayEvent(item.session_id, RelayState.FAILED, reason=reason)
                async with asyncio.timeout(max(0, deadline - loop.time())):
                    exit_code = await process.wait()
                # A clean official login exit permits the runner to VERIFY. It does not
                # assert inference readiness, an email, a status result or a canary result.
                if not item.recognized:
                    return RelayEvent(
                        item.session_id, RelayState.FAILED, reason=RelayReason.UNEXPECTED_PROMPT
                    )
                state = (
                    RelayState.VERIFYING
                    if type(exit_code) is int and exit_code == 0
                    else (RelayState.FAILED)
                )
                reason = None if state is RelayState.VERIFYING else RelayReason.CLI_ERROR
                return RelayEvent(item.session_id, state, reason=reason)
            item.ring.append(data)
            reason = self._screen(item)
            if reason is not None:
                return RelayEvent(item.session_id, RelayState.FAILED, reason=reason)

    async def _run(self, item: _Session) -> None:
        item.running = True
        event = RelayEvent(item.session_id, RelayState.FAILED, reason=RelayReason.CLI_ERROR)
        cleaned = False
        try:
            row = item.profile.login
            if row is None:
                raise SignInError("sign-in metadata unavailable")
            # The same TTL also bounds helper launch, so a blocked root helper never owns
            # an unbounded session/lease. The helper independently enforces its ceilings.
            async with asyncio.timeout(row.ttl_ms / _MILLISECONDS):
                item.process = await self._port.start(item.profile, item.account_id)
                event = await self._monitor(item)
        except asyncio.CancelledError:
            state = (
                RelayState.FAILED
                if item.cancel_reason is RelayReason.ATTEMPTS_EXHAUSTED
                else (RelayState.CANCELLED)
            )
            event = RelayEvent(item.session_id, state, reason=item.cancel_reason)
        except TimeoutError:
            event = RelayEvent(item.session_id, RelayState.EXPIRED, reason=RelayReason.TTL)
        except (OSError, ValueError, RuntimeError, TypeError):
            pass
        finally:
            item.cleaning = True
            try:
                if item.process is not None:
                    async with asyncio.timeout(_CLEANUP_SECONDS):
                        await item.process.close()
                cleaned = True
            except (OSError, ValueError, RuntimeError, TypeError, TimeoutError):
                event = RelayEvent(
                    item.session_id, RelayState.FAILED, reason=RelayReason.CLEANUP_REFUSED
                )
            finally:
                item.ring.clear()
                item.waiting = False
                if cleaned:
                    self._slots.release(item.lease)
                    item.released = True
                self._emit(item, event)
