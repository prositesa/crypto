"""The link policy: states, backoff, the host budget, the watchdog decisions and the resume guard.

"When is a WebSocket link up, when is it dead, how long do we wait before we try again, and how do
we notice that the machine slept?" This module answers those questions as PURE logic. Every method
takes the moment it should judge as a monotonic reading in nanoseconds; none reads a clock, waits or
touches a socket, so the connection supervisor (``supervisor.py``) is a thin shell around it and a
test drives it second by second.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 and MD-01 to MD-04: a silent link is
    DISCONNECTED, an unproven subscription is UNKNOWN, a reconnect storm and a resume are global
    faults); research/binance.md BX-RL-03 (429 and 418), BX-RL-06 (repeated disconnects can lead to
    an IP ban) and BX-CFG-09 (the 23 hour rotation); master-prompt.md M§66 (never assume what
    happened while disconnected); the Phase 3 design of 2026-10-10 (decisions D6, D17 and task T11).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

What is here:

* ``LinkFailure`` and ``failure_from_fault``: why a link ended, in a closed vocabulary, and how it
  is waited for (``RetryClass``).
* ``ConnectionWatch``: the state of ONE connection (CONNECTING, SUBSCRIBING, LIVE, CLOSED), the
  facts the verdicts read (``ConnectionFacts``) and the watchdog decisions: a control reply that is
  overdue, a subscription that delivers nothing within ``data.first_msg_deadline_ms`` of the
  acknowledgement, a canary stream that is silent for longer than ``stream.silence_abort_s``, and
  the age at which the connection is replaced (``stream.rotate_after_h``).
* ``LinkPolicy``: ONE link (a host and a route) across its connections: the phase the verdicts see,
  the jittered exponential backoff (1 s doubling to 60 s, jitter 0.5 to 1, reset only after the link
  stayed up for 60 s), the waits for 429, 418 and for the faults that no retry repairs (300 s and an
  operator flag), the list of unplanned reconnects, and the hand-over of a rotation.
* ``ReconnectBudget``: at most one attempt per second per host, at most
  ``stream.reconnect.max_per_h`` attempts per host per hour, and the wait that an IP ban imposes on
  every host.
* ``ResumeGuard``: the tick that notices a clock step or a late tick (a sleep that the monotonic
  clock did or did not count, a blocked loop) and so tells the supervisor to distrust everything.

Rules the code encodes (Phase 3 design, task T11):

* Entering anything but LIVE makes the streams of the link unproven for the verdicts
  (``ConnectionFacts``), and a link that comes back needs its subscription listed again.
* A handshake answered with 429 or 418 waits ``max(Retry-After, backoff)`` (30 s and 120 s when the
  header is absent) and is reported to the rate limit sink: an IP ban covers every host. Any other
  3xx or 4xx answer, and a TLS failure, wait 300 s and raise a flag for the operator. A 5xx answer,
  an open timeout and every network error use the ordinary backoff.
* The silence verdict (``data.conn_silence_ms``) is the business of ``evaluate_connection``; the
  watchdog here only tears the link down, later, at ``stream.silence_abort_s``. Boundaries are
  strict: a silence EQUAL to the limit is still alive.
* A planned rotation is not a reconnect: it is neither counted in ``reconnects`` nor does it touch
  the backoff.

Everything is synchronous and not thread safe: one owner, the asyncio loop of the hub.
"""

import math
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from trader.marketdata.settings import MarketSettings
from trader_domain.clock import NS_PER_MS, NS_PER_S, SECONDS_PER_DAY
from trader_domain.market_models import MAX_SAMPLE_CHARS, StreamHost, safe_sample
from trader_domain.market_quality import (
    ConnectionFacts,
    LinkPhase,
    QualityPolicy,
    clock_step_detected,
)
from trader_domain.stream_seam import StreamFault, StreamFaultReason

# ---------------------------------------------------------------------------------------------
# Constants (Phase 3 design, task T11; "Engineering bound, no document id" unless a source is named)
# ---------------------------------------------------------------------------------------------

HTTP_TOO_MANY_REQUESTS: Final = 429
"""BX-RL-03: the handshake was answered 'too many requests'."""
HTTP_TEAPOT_BAN: Final = 418
"""BX-RL-03: the handshake was answered 'IP banned'."""
HTTP_SERVER_ERROR_FLOOR: Final = 500
"""The first status of the 5xx class, which uses the ordinary backoff."""

BACKOFF_FACTOR: Final = 2
"""Phase 3 task T11: each failure doubles the wait until ``stream.reconnect.backoff_max_ms``."""
MAX_BACKOFF_EXPONENT: Final = 40
"""Engineering bound, no document id: the doubling stops here (2**40 ms is far beyond any cap)."""
JITTER_FLOOR: Final = 0.5
"""Phase 3 task T11: the jitter factor is drawn from 0.5 to 1.0 of the computed wait."""

BACKOFF_RESET_AFTER_NS: Final = 60 * NS_PER_S
"""Phase 3 task T11: the backoff starts over only after the link stayed up for 60 s."""
HOST_ATTEMPT_SPACING_NS: Final = NS_PER_S
"""Phase 3 task T11: at most one connection attempt per second per host."""
HARD_FAULT_WAIT_NS: Final = 300 * NS_PER_S
"""Phase 3 task T11: the wait after a fault that no retry repairs (a refusal, a TLS failure)."""
THROTTLE_DEFAULT_WAIT_NS: Final = 30 * NS_PER_S
"""Phase 3 task T11: the wait after a 429 whose answer has no usable ``Retry-After``."""
BAN_DEFAULT_WAIT_NS: Final = 120 * NS_PER_S
"""Phase 3 task T11: the wait after a 418 whose answer has no usable ``Retry-After``."""
MAX_RETRY_AFTER_S: Final = 3 * SECONDS_PER_DAY
"""BX-RL-03: an IP ban lasts from 2 minutes to 3 days; a longer header is clamped to this."""
HOUR_NS: Final = 3600 * NS_PER_S

WATCHDOG_TICK_NS: Final = NS_PER_S
"""Engineering bound, no document id: the period of the watchdog and the resume guard. Timers are
quantised to about 15.6 ms on Windows (LIVE 2026-10-10), the limits are seconds."""
LATE_TICK_ALLOWANCE_NS: Final = 5 * NS_PER_S
"""Phase 3 task T11: a tick later than the period plus this means the loop was starved or the
machine slept (LOOP_STARVED_OR_RESUMED)."""
MAX_RECONNECT_LOG: Final = 512
"""Engineering bound, no document id: unplanned reconnect times a link keeps (one hour of them
cannot exceed ``stream.reconnect.max_per_h`` per host)."""
MAX_DETAIL_CHARS: Final = MAX_SAMPLE_CHARS
"""Characters of the short text a failure carries."""


# ---------------------------------------------------------------------------------------------
# The jitter source
# ---------------------------------------------------------------------------------------------


class Jitter(Protocol):
    """A source of numbers from 0.0 up to 1.0, injected so that a test fixes them.

    The production implementation is ``random.SystemRandom().random`` and belongs to the
    composition root (``trader.marketdata`` does not import ``random``).
    """

    def __call__(self) -> float:
        """The next number, at least 0.0 and at most 1.0."""
        ...


# ---------------------------------------------------------------------------------------------
# Failures and how they are waited for
# ---------------------------------------------------------------------------------------------


class LinkFailureKind(StrEnum):
    """Why a connection ended unplanned: a closed vocabulary (the text is a short detail)."""

    THROTTLED = "THROTTLED"
    """The handshake was answered 429."""
    BANNED = "BANNED"
    """The handshake was answered 418."""
    REFUSED = "REFUSED"
    """The handshake was answered with another 3xx or 4xx status."""
    TLS = "TLS"
    """The TLS verification failed."""
    SERVER_ERROR = "SERVER_ERROR"
    """The handshake was answered 5xx."""
    TIMEOUT = "TIMEOUT"
    """The connection was not opened within the open deadline."""
    NETWORK = "NETWORK"
    """The peer refused, reset or dropped the connection without a Close frame."""
    SERVER_CLOSE = "SERVER_CLOSE"
    """The server sent a Close frame."""
    PROTOCOL = "PROTOCOL"
    """A binary, malformed or oversized frame."""
    ERROR_REPLY = "ERROR_REPLY"
    """The server answered a control message with an ``error`` member (always fatal)."""
    CONTROL_MISMATCH = "CONTROL_MISMATCH"
    """A control reply that no pending request explains (wrong or missing id, wrong shape)."""
    LIST_MISMATCH = "LIST_MISMATCH"
    """LIST_SUBSCRIPTIONS did not echo the streams that were asked for."""
    SUBSCRIPTION_SILENT = "SUBSCRIPTION_SILENT"
    """No canary frame arrived within ``data.first_msg_deadline_ms`` of the acknowledgement."""
    NO_REPLY = "NO_REPLY"
    """A control message was not answered within ``data.first_msg_deadline_ms``."""
    SILENT = "SILENT"
    """The canary stream was silent for longer than ``stream.silence_abort_s``."""
    SEND_FAILED = "SEND_FAILED"
    """A control message could not be sent in time, or was refused by the rate limit."""
    LOCAL_REFUSAL = "LOCAL_REFUSAL"
    """The seam refused the connection before any I/O (origin not allowed, session ceiling)."""
    RESUME = "RESUME"
    """The loop was starved or the machine resumed (LOOP_STARVED_OR_RESUMED)."""
    BOOKS_DESYNC = "BOOKS_DESYNC"
    """The local order books on the link broke together (task T12): the connection is at fault, not
    each book, so the link is ended and every book on it is rebuilt from scratch."""
    LOCAL_CLOSE = "LOCAL_CLOSE"
    """The connection was closed on our side."""
    INTERNAL = "INTERNAL"
    """A task of the connection ended with an unexpected exception."""


class RetryClass(StrEnum):
    """How the wait before the next attempt is chosen."""

    NORMAL = "NORMAL"
    """The jittered exponential backoff."""
    THROTTLED = "THROTTLED"
    """``max(Retry-After or 30 s, backoff)``; reported to the rate limit sink."""
    BANNED = "BANNED"
    """``max(Retry-After or 120 s, backoff)``; reported, and applied to every host."""
    HARD = "HARD"
    """300 s and a flag for the operator: no retry is expected to repair it soon."""


class HealthFlag(StrEnum):
    """A condition the operator should see. A flag of a link is cleared when the link is LIVE."""

    HANDSHAKE_REFUSED = "HANDSHAKE_REFUSED"
    TLS_FAILED = "TLS_FAILED"
    RATE_LIMITED = "RATE_LIMITED"
    LOCAL_REFUSAL = "LOCAL_REFUSAL"
    RECONNECT_CAP = "RECONNECT_CAP"
    PLAN_REJECTED = "PLAN_REJECTED"
    NO_REFERENCE_SYMBOL = "NO_REFERENCE_SYMBOL"
    TASK_CRASHED = "TASK_CRASHED"


_RETRY_CLASS: Final = MappingProxyType(
    {
        LinkFailureKind.THROTTLED: RetryClass.THROTTLED,
        LinkFailureKind.BANNED: RetryClass.BANNED,
        LinkFailureKind.REFUSED: RetryClass.HARD,
        LinkFailureKind.TLS: RetryClass.HARD,
        LinkFailureKind.LOCAL_REFUSAL: RetryClass.HARD,
    }
)
_HARD_FLAGS: Final = MappingProxyType(
    {
        LinkFailureKind.REFUSED: HealthFlag.HANDSHAKE_REFUSED,
        LinkFailureKind.TLS: HealthFlag.TLS_FAILED,
        LinkFailureKind.LOCAL_REFUSAL: HealthFlag.LOCAL_REFUSAL,
    }
)


@dataclass(frozen=True, slots=True)
class LinkFailure:
    """Why one connection ended: a kind, a short printable detail and what the server said.

    ``detail`` never carries a response body or a URL. ``retry_after_s`` is the integer seconds of
    a ``Retry-After`` header; ``close_code`` the WebSocket close code when there was one.
    """

    kind: LinkFailureKind
    detail: str = ""
    http_status: int | None = None
    retry_after_s: int | None = None
    close_code: int | None = None

    def __post_init__(self) -> None:
        """Make the detail short and printable."""
        object.__setattr__(self, "detail", safe_sample(self.detail, MAX_DETAIL_CHARS))

    @property
    def retry_class(self) -> RetryClass:
        """How the wait before the next attempt is chosen."""
        return _RETRY_CLASS.get(self.kind, RetryClass.NORMAL)


def _handshake_kind(status: int | None) -> LinkFailureKind:
    if status == HTTP_TOO_MANY_REQUESTS:
        return LinkFailureKind.THROTTLED
    if status == HTTP_TEAPOT_BAN:
        return LinkFailureKind.BANNED
    if status is not None and status >= HTTP_SERVER_ERROR_FLOOR:
        return LinkFailureKind.SERVER_ERROR
    return LinkFailureKind.REFUSED


_FAULT_KINDS: Final = MappingProxyType(
    {
        StreamFaultReason.REDIRECT_REFUSED: LinkFailureKind.REFUSED,
        StreamFaultReason.TLS_VERIFY: LinkFailureKind.TLS,
        StreamFaultReason.OPEN_TIMEOUT: LinkFailureKind.TIMEOUT,
        StreamFaultReason.TCP_REFUSED: LinkFailureKind.NETWORK,
        StreamFaultReason.PEER_EOF: LinkFailureKind.NETWORK,
        StreamFaultReason.PEER_RESET: LinkFailureKind.NETWORK,
        StreamFaultReason.SERVER_CLOSE_CODE: LinkFailureKind.SERVER_CLOSE,
        StreamFaultReason.BAD_FRAME: LinkFailureKind.PROTOCOL,
        StreamFaultReason.FRAME_TOO_LARGE: LinkFailureKind.PROTOCOL,
        StreamFaultReason.PROTOCOL_ERROR: LinkFailureKind.PROTOCOL,
        StreamFaultReason.LOCAL_CLOSE: LinkFailureKind.LOCAL_CLOSE,
    }
)


def failure_from_fault(fault: StreamFault) -> LinkFailure:
    """The ``LinkFailure`` that a ``StreamFault`` of the seam stands for.

    An upgrade refused with 429 is THROTTLED, with 418 BANNED, with another 5xx SERVER_ERROR and
    with any other status REFUSED; a redirect is REFUSED; a failed certificate is TLS; the rest map
    by their reason. The seam's own text (short, ASCII, no library message) is the detail.
    """
    if fault.reason is StreamFaultReason.HTTP_STATUS:
        kind = _handshake_kind(fault.http_status)
    else:
        kind = _FAULT_KINDS.get(fault.reason, LinkFailureKind.INTERNAL)
    return LinkFailure(
        kind,
        str(fault),
        http_status=fault.http_status,
        retry_after_s=fault.retry_after_s,
        close_code=fault.close_code,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryDecision:
    """What to do after a failed connection.

    ``delay_ns`` is the wait before the next attempt (counted from the failure). ``report_status``
    is the HTTP status (429 or 418) to hand to the rate limit sink, with ``report_retry_after_s``;
    ``ban_all_hosts`` is True after a 418 (an IP ban covers every host). ``flag`` is the condition
    the operator should see, if any.
    """

    delay_ns: int
    retry_class: RetryClass
    flag: HealthFlag | None
    report_status: int | None
    report_retry_after_s: int | None
    ban_all_hosts: bool


# ---------------------------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkSettings:
    """The numbers of the link logic in nanoseconds; no defaults (built from the settings).

    The abort limit must be longer than the silence limit of the verdicts, or a link would be torn
    down before the verdicts could call it disconnected; the first backoff cannot exceed the last.
    """

    backoff_initial_ns: int
    backoff_max_ns: int
    conn_silence_ns: int
    silence_abort_ns: int
    first_msg_deadline_ns: int
    rotate_after_ns: int
    reconnect_max_per_hour: int

    def __post_init__(self) -> None:
        """Refuse numbers that contradict each other (fail closed)."""
        for name in (
            "backoff_initial_ns",
            "backoff_max_ns",
            "conn_silence_ns",
            "silence_abort_ns",
            "first_msg_deadline_ns",
            "rotate_after_ns",
            "reconnect_max_per_hour",
        ):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive int")
        if self.backoff_initial_ns > self.backoff_max_ns:
            raise ValueError("backoff_initial_ns must not exceed backoff_max_ns")
        if self.silence_abort_ns <= self.conn_silence_ns:
            raise ValueError("silence_abort_ns must be longer than conn_silence_ns")

    @classmethod
    def from_settings(cls, settings: MarketSettings, policy: QualityPolicy) -> "LinkSettings":
        """The link numbers from the hub settings (``stream.*``) and the policy (``data.*``)."""
        return cls(
            backoff_initial_ns=settings.backoff_initial_ms * NS_PER_MS,
            backoff_max_ns=settings.backoff_max_ms * NS_PER_MS,
            conn_silence_ns=policy.conn_silence_ms * NS_PER_MS,
            silence_abort_ns=settings.silence_abort_s * NS_PER_S,
            first_msg_deadline_ns=policy.first_msg_deadline_ms * NS_PER_MS,
            rotate_after_ns=settings.rotate_after_h * HOUR_NS,
            reconnect_max_per_hour=settings.reconnect_max_per_h,
        )


# ---------------------------------------------------------------------------------------------
# One connection
# ---------------------------------------------------------------------------------------------


class ConnectionWatch:
    """The state of ONE connection and the watchdog decisions about it.

    Phases: CONNECTING (created), SUBSCRIBING (the upgrade succeeded), LIVE (LIST_SUBSCRIPTIONS
    echoed the streams that were asked for: the exchange accepted them, which proves nothing about
    delivery), CLOSED. ``canary_seen`` records a frame of the canary stream, the only proof that
    data flows. ``check`` is the watchdog: it returns the failure that should end the connection,
    or None.
    """

    def __init__(self, settings: LinkSettings, now_mono_ns: int) -> None:
        """Create the watch of a connection that starts to connect at ``now_mono_ns``."""
        self._settings = settings
        self._phase = LinkPhase.CONNECTING
        self._started_ns = now_mono_ns
        self._live_since: int | None = None
        self._last_canary: int | None = None
        self._last_frame: int | None = None
        self._acked: int | None = None

    @property
    def phase(self) -> LinkPhase:
        """The phase of the connection."""
        return self._phase

    @property
    def started_mono_ns(self) -> int:
        """When the connection started to connect."""
        return self._started_ns

    @property
    def live_since_mono_ns(self) -> int | None:
        """When the subscription was listed (the connection became LIVE), or None."""
        return self._live_since

    @property
    def last_canary_mono_ns(self) -> int | None:
        """The receipt of the newest frame of the canary stream, or None."""
        return self._last_canary

    @property
    def last_frame_mono_ns(self) -> int | None:
        """The receipt of the newest frame of any kind, or None."""
        return self._last_frame

    @property
    def acked_mono_ns(self) -> int | None:
        """The receipt of the newest control reply, or None."""
        return self._acked

    def connected(self) -> None:
        """The upgrade succeeded: CONNECTING becomes SUBSCRIBING (other phases are unchanged)."""
        if self._phase is LinkPhase.CONNECTING:
            self._phase = LinkPhase.SUBSCRIBING

    def acknowledged(self, now_mono_ns: int) -> None:
        """A control reply (acknowledgement or listing) arrived."""
        self._acked = now_mono_ns

    def frame_seen(self, now_mono_ns: int) -> None:
        """A frame of any kind arrived."""
        self._last_frame = now_mono_ns

    def canary_seen(self, now_mono_ns: int) -> None:
        """A frame of the canary stream arrived: the only proof that data flows."""
        self._last_frame = now_mono_ns
        self._last_canary = now_mono_ns

    def listed(self, now_mono_ns: int) -> bool:
        """The subscription was echoed in full: SUBSCRIBING becomes LIVE. True on that change."""
        if self._phase is not LinkPhase.SUBSCRIBING:
            return False
        self._phase = LinkPhase.LIVE
        self._live_since = now_mono_ns
        return True

    def ended(self) -> None:
        """The connection is over (planned or not): CLOSED."""
        self._phase = LinkPhase.CLOSED

    def facts(self, *, ever_live: bool) -> ConnectionFacts:
        """The facts the verdicts read (``evaluate_connection``): phase and the canary frames."""
        return ConnectionFacts(
            phase=self._phase,
            ever_live=ever_live,
            last_frame_mono_ns=self._last_canary,
            acked_mono_ns=self._acked,
        )

    def rotation_due(self, now_mono_ns: int) -> bool:
        """True when the connection is LIVE and at least ``stream.rotate_after_h`` old."""
        since = self._live_since
        return (
            self._phase is LinkPhase.LIVE
            and since is not None
            and now_mono_ns - since >= self._settings.rotate_after_ns
        )

    def check(self, now_mono_ns: int, pending_since_ns: int | None) -> LinkFailure | None:
        """The watchdog decision: the failure that should end the connection now, or None.

        ``pending_since_ns`` is the moment the oldest control message that has no reply yet was
        sent. In order: a reply overdue by more than ``data.first_msg_deadline_ms``; a LIVE
        connection that has delivered no canary frame within ``data.first_msg_deadline_ms`` of the
        acknowledgement (a misrouted or misspelled stream is acknowledged and silent); a canary
        stream silent for more than ``stream.silence_abort_s``. All comparisons are strict, on the
        monotonic clock only.
        """
        if self._phase not in (LinkPhase.SUBSCRIBING, LinkPhase.LIVE):
            return None
        if (
            pending_since_ns is not None
            and now_mono_ns - pending_since_ns > self._settings.first_msg_deadline_ns
        ):
            return LinkFailure(LinkFailureKind.NO_REPLY, "a control message was not answered")
        if self._phase is not LinkPhase.LIVE:
            return None
        return self._check_canary(now_mono_ns)

    def _check_canary(self, now_mono_ns: int) -> LinkFailure | None:
        """The canary part of ``check`` (a LIVE connection)."""
        if self._last_canary is not None:
            if now_mono_ns - self._last_canary > self._settings.silence_abort_ns:
                return LinkFailure(LinkFailureKind.SILENT, "the canary stream is silent")
            return None
        anchor = self._acked if self._acked is not None else self._live_since
        if anchor is not None and now_mono_ns - anchor > self._settings.first_msg_deadline_ns:
            return LinkFailure(
                LinkFailureKind.SUBSCRIPTION_SILENT, "no canary frame after the acknowledgement"
            )
        return None


# ---------------------------------------------------------------------------------------------
# One link, across its connections
# ---------------------------------------------------------------------------------------------


class LinkPolicy:
    """The policy of ONE link (a host and a route) across its connections.

    The phase the verdicts see is the phase of the ACTIVE connection; between two connections it is
    RECONNECTING after a failure and CLOSED before the first start and after ``stop``. A link that
    has been LIVE (``ever_live``) and is connecting again is DISCONNECTED for the verdicts, one that
    never was is UNKNOWN. ``fail`` turns a failure into the wait before the next attempt.
    """

    def __init__(self, settings: LinkSettings, jitter: Jitter) -> None:
        """Create a stopped link: CLOSED, never live, no failures."""
        self._settings = settings
        self._jitter = jitter
        self._active: ConnectionWatch | None = None
        self._idle_phase = LinkPhase.CLOSED
        self._ever_live = False
        self._failures = 0
        self._live_since: int | None = None
        self._reconnects: deque[int] = deque(maxlen=MAX_RECONNECT_LOG)
        self._flags: set[HealthFlag] = set()
        self._last_failure: LinkFailure | None = None

    # -- reading --------------------------------------------------------------------------------

    @property
    def phase(self) -> LinkPhase:
        """The phase the verdicts see (see the class docstring)."""
        return self._idle_phase if self._active is None else self._active.phase

    @property
    def ever_live(self) -> bool:
        """True once a connection of the link has been LIVE."""
        return self._ever_live

    @property
    def active(self) -> ConnectionWatch | None:
        """The watch of the active connection, or None between connections."""
        return self._active

    @property
    def failures(self) -> int:
        """Failures since the backoff last started over (the exponent of the next wait)."""
        return self._failures

    @property
    def flags(self) -> frozenset[HealthFlag]:
        """The conditions the operator should see for this link."""
        return frozenset(self._flags)

    @property
    def last_failure(self) -> LinkFailure | None:
        """The newest unplanned failure of the link, or None."""
        return self._last_failure

    def facts(self) -> ConnectionFacts:
        """The facts the verdicts read: the phase of the link and the canary frames of the active
        connection (none between connections)."""
        if self._active is None:
            return ConnectionFacts(
                phase=self._idle_phase,
                ever_live=self._ever_live,
                last_frame_mono_ns=None,
                acked_mono_ns=None,
            )
        return self._active.facts(ever_live=self._ever_live)

    def reconnect_times(self, now_mono_ns: int, window_ns: int = HOUR_NS) -> tuple[int, ...]:
        """The monotonic times of the unplanned reconnects inside the last ``window_ns``."""
        horizon = now_mono_ns - window_ns
        return tuple(stamp for stamp in self._reconnects if stamp > horizon)

    # -- connections ----------------------------------------------------------------------------

    def begin_attempt(self, now_mono_ns: int) -> ConnectionWatch:
        """A new connection starts to connect: it becomes the active one (phase CONNECTING)."""
        self._active = ConnectionWatch(self._settings, now_mono_ns)
        return self._active

    def replacement(self, now_mono_ns: int) -> ConnectionWatch:
        """The watch of a replacement connection of a rotation; the link's state is unchanged."""
        return ConnectionWatch(self._settings, now_mono_ns)

    def adopt(self, watch: ConnectionWatch) -> None:
        """The replacement connection became the active one (the rotation switched).

        The link stays as live as it was: no reconnect is counted and the backoff is untouched.
        """
        self._active = watch

    def listed(self, now_mono_ns: int) -> bool:
        """The active connection's subscription was echoed in full: the link is LIVE.

        True on that change. A link that is LIVE has been live for good: ``ever_live`` is set, the
        flags of the link are cleared and the uptime that resets the backoff starts.
        """
        if self._active is None or not self._active.listed(now_mono_ns):
            return False
        self._ever_live = True
        self._live_since = now_mono_ns
        self._flags.clear()
        return True

    def raise_flag(self, flag: HealthFlag) -> None:
        """Show the operator a condition of this link (cleared when the link is next LIVE)."""
        self._flags.add(flag)

    def stop(self) -> None:
        """The link is stopped on purpose (planned): CLOSED, and nothing is counted as a failure."""
        if self._active is not None:
            self._active.ended()
        self._active = None
        self._idle_phase = LinkPhase.CLOSED
        self._live_since = None

    # -- failures and waits ---------------------------------------------------------------------

    def _next_backoff_ns(self) -> int:
        """The next ordinary wait, jittered, and the failure count that follows."""
        exponent = min(self._failures, MAX_BACKOFF_EXPONENT)
        raw = min(
            self._settings.backoff_initial_ns * BACKOFF_FACTOR**exponent,
            self._settings.backoff_max_ns,
        )
        unit = _unit(self._jitter())
        self._failures += 1
        return max(1, int(raw * (JITTER_FLOOR + (1.0 - JITTER_FLOOR) * unit)))

    def fail(self, now_mono_ns: int, failure: LinkFailure) -> RetryDecision:
        """The active connection ended unplanned: the link is RECONNECTING; how long to wait?

        The reconnect is counted. The backoff starts over first when the link had stayed LIVE for at
        least 60 s; a link that flaps keeps climbing. The wait follows ``failure.retry_class``.
        """
        if self._active is not None:
            self._active.ended()
        self._active = None
        self._idle_phase = LinkPhase.RECONNECTING
        self._last_failure = failure
        self._reconnects.append(now_mono_ns)
        if (
            self._live_since is not None
            and now_mono_ns - self._live_since >= BACKOFF_RESET_AFTER_NS
        ):
            self._failures = 0
        self._live_since = None
        return self._judge(failure, self._next_backoff_ns())

    def replacement_failed(self, failure: LinkFailure) -> RetryDecision:
        """The replacement connection of a rotation ended before it was opened: what does it ask?

        The same judgement as ``fail`` (a 429 or a 418 asks for its ``Retry-After`` or the
        default, is reported and raises ``RATE_LIMITED``, a 418 bans every host; a refused
        upgrade or a TLS failure raises its hard flag) but NOTHING is counted: the active
        connection still serves, so the link stays as it is, no reconnect is counted and the
        backoff is untouched (a rotation is not a reconnect). Hardening finding H3-F1: the
        rotation used to drop this failure, so a ban answered to a replacement was never obeyed.
        An ordinary failure asks for no wait of its own (``delay_ns`` 0).
        """
        return self._judge(failure, 0)

    def _judge(self, failure: LinkFailure, ordinary_ns: int) -> RetryDecision:
        """The wait, the flag and the report of ``failure``; ``ordinary_ns`` is the plain wait."""
        retry_class = failure.retry_class
        flag = _HARD_FLAGS.get(failure.kind)
        report: int | None = None
        report_after: int | None = None
        if retry_class is RetryClass.HARD:
            delay = HARD_FAULT_WAIT_NS
        elif retry_class in (RetryClass.THROTTLED, RetryClass.BANNED):
            default = (
                THROTTLE_DEFAULT_WAIT_NS
                if retry_class is RetryClass.THROTTLED
                else BAN_DEFAULT_WAIT_NS
            )
            delay = max(_retry_after_ns(failure.retry_after_s, default), ordinary_ns)
            flag = HealthFlag.RATE_LIMITED
            report = failure.http_status
            report_after = failure.retry_after_s
        else:
            delay = ordinary_ns
        if flag is not None:
            self._flags.add(flag)
        return RetryDecision(
            delay_ns=delay,
            retry_class=retry_class,
            flag=flag,
            report_status=report,
            report_retry_after_s=report_after,
            ban_all_hosts=retry_class is RetryClass.BANNED,
        )


def _unit(value: float) -> float:
    """``value`` clamped into [0, 1]; a number that is not finite counts as 1 (the longest wait)."""
    number = float(value)
    if not math.isfinite(number):
        return 1.0
    return min(max(number, 0.0), 1.0)


def _retry_after_ns(retry_after_s: int | None, default_ns: int) -> int:
    """The wait a ``Retry-After`` asks for (clamped to 3 days), or ``default_ns`` without one."""
    if retry_after_s is None or retry_after_s <= 0:
        return default_ns
    return min(retry_after_s, MAX_RETRY_AFTER_S) * NS_PER_S


# ---------------------------------------------------------------------------------------------
# The attempts a host may see
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AttemptSlot:
    """When the next connection attempt to a host may start, and whether the hourly cap set it."""

    at_mono_ns: int
    capped: bool


class ReconnectBudget:
    """The connection attempts the exchange tolerates: spacing, an hourly cap and an IP ban.

    At most one attempt per second per host and at most ``max_per_hour`` attempts per host in any
    hour (BX-RL-06: repeated disconnects can lead to an IP ban); a 418 blocks every host until the
    ban is over. Every attempt counts, planned (a rotation) or not. ``earliest`` is a question and
    ``record`` is the commitment: the caller records an attempt in the same step in which it finds
    that it may start.
    """

    def __init__(self, max_per_hour: int, spacing_ns: int = HOST_ATTEMPT_SPACING_NS) -> None:
        """Create a budget; both numbers are positive."""
        if type(max_per_hour) is not int or max_per_hour < 1:
            raise ValueError("max_per_hour must be an int of at least 1")
        if type(spacing_ns) is not int or spacing_ns < 0:
            raise ValueError("spacing_ns must be a non-negative int")
        self._max = max_per_hour
        self._spacing_ns = spacing_ns
        self._attempts: dict[StreamHost, deque[int]] = {}
        self._blocked_until = 0
        self.cap_waits = 0
        """How often the hourly cap made an attempt wait (counted by ``note_cap_wait``)."""

    def record(self, host: StreamHost, now_mono_ns: int) -> None:
        """Commit one attempt to ``host`` at ``now_mono_ns``."""
        window = self._attempts.setdefault(host, deque())
        horizon = now_mono_ns - HOUR_NS
        while window and window[0] <= horizon:
            window.popleft()
        window.append(now_mono_ns)

    def block_all_until(self, until_mono_ns: int) -> None:
        """An IP ban: no attempt to any host before ``until_mono_ns`` (never shortened)."""
        self._blocked_until = max(self._blocked_until, until_mono_ns)

    def note_cap_wait(self) -> None:
        """Count one wait that the hourly cap caused."""
        self.cap_waits += 1

    def attempts_in_hour(self, host: StreamHost, now_mono_ns: int) -> int:
        """The attempts to ``host`` inside the last hour."""
        horizon = now_mono_ns - HOUR_NS
        return sum(1 for stamp in self._attempts.get(host, ()) if stamp > horizon)

    def earliest(self, host: StreamHost, now_mono_ns: int) -> AttemptSlot:
        """The first moment an attempt to ``host`` may start (now, when it may start now)."""
        start = max(now_mono_ns, self._blocked_until)
        window = self._attempts.get(host)
        if not window:
            return AttemptSlot(start, capped=False)
        start = max(start, window[-1] + self._spacing_ns)
        counted = [stamp for stamp in window if stamp > start - HOUR_NS]
        if len(counted) >= self._max:
            return AttemptSlot(max(start, counted[len(counted) - self._max] + HOUR_NS), capped=True)
        return AttemptSlot(start, capped=False)


# ---------------------------------------------------------------------------------------------
# The resume guard
# ---------------------------------------------------------------------------------------------


class ResumeKind(StrEnum):
    """What the guard noticed (LOOP_STARVED_OR_RESUMED)."""

    LATE_TICK = "LATE_TICK"
    """The monotonic clock moved much more than one tick: a blocked loop, or a sleep it counted."""
    CLOCK_STEP = "CLOCK_STEP"
    """The wall clock and the monotonic clock moved differently: a clock step, or a sleep that the
    monotonic clock did not count (on Windows it may not)."""


@dataclass(frozen=True, slots=True)
class ResumeFinding:
    """A tick that was not an ordinary tick: what it was and how far the two clocks moved."""

    kind: ResumeKind
    wall_delta_ns: int
    mono_delta_ns: int


class ResumeGuard:
    """Notices that the machine slept or the loop stalled (M§66: never assume what happened).

    A TCP connection survives a sleep without a sign, and the Windows monotonic clock may not count
    the sleep, so a silent link looks healthy. The guard is ticked about once per ``tick_ns``; a
    tick that comes later than the period plus ``late_allowance_ns`` (LATE_TICK), or after which the
    wall clock and the monotonic clock disagree by more than the allowance of
    ``trader_domain.market_quality.clock_step_detected`` (CLOCK_STEP), is a finding. The first tick
    only primes the guard. Both readings are given in, nothing is read here.
    """

    def __init__(
        self, tick_ns: int = WATCHDOG_TICK_NS, late_allowance_ns: int = LATE_TICK_ALLOWANCE_NS
    ) -> None:
        """Create an unprimed guard for a tick period of ``tick_ns``."""
        if type(tick_ns) is not int or tick_ns <= 0:
            raise ValueError("tick_ns must be a positive int")
        if type(late_allowance_ns) is not int or late_allowance_ns < 0:
            raise ValueError("late_allowance_ns must be a non-negative int")
        self._tick_ns = tick_ns
        self._late_ns = late_allowance_ns
        self._last: tuple[int, int] | None = None

    def prime(self, mono_ns: int, utc_ns: int) -> None:
        """Take the readings that the next tick is compared with."""
        self._last = (mono_ns, utc_ns)

    def tick(self, mono_ns: int, utc_ns: int) -> ResumeFinding | None:
        """Compare the readings with the previous tick; None for an ordinary tick."""
        if self._last is None:
            self._last = (mono_ns, utc_ns)
            return None
        last_mono, last_utc = self._last
        self._last = (mono_ns, utc_ns)
        mono_delta = mono_ns - last_mono
        wall_delta = utc_ns - last_utc
        if mono_delta > self._tick_ns + self._late_ns:
            return ResumeFinding(ResumeKind.LATE_TICK, wall_delta, mono_delta)
        if clock_step_detected(wall_delta, mono_delta):
            return ResumeFinding(ResumeKind.CLOCK_STEP, wall_delta, mono_delta)
        return None
