"""The sbox.sock server: listen after protect, admission at accept, the gate.write order (SI5).

Owner document: .cache/si-design/PLAN.md 4.4 (admission rules 1-6, the sbox.sock verbs, gate.write
    "allow-list, guard, journal row (write(2)), sign, send", the answers SENT, REFUSED with zero
    bytes sent, NOT_READY, FAULT {CONNECT, WRITE, READ}; no automatic retry), 4.5 (G1, G13, G18,
    the fail-closed table), 4.18 (the journal) and task SI5; E7/SI5 ABI v1 (p5-design PLAN
    2376-2422: exactly gate.write, peer identity from the channel, never the body).

The order of one gate.write, each step refusing before the next one runs:
1. G1, the allow-list (SI2 ``venues.build`` with minter CORE) and the client id: it must be an own
   id with no guard role and equal the row's client-id parameter (the journal key);
2. the guard: until SI6 lands, ``RiskIncreasingRefused`` refuses every request it cannot prove
   risk-reducing from the request alone (GUARD.LIVE_OFF, a race kind: no LIVE consent exists);
3. a placement's client id is used once (G1, HSI2 "a replayed client id"; 4.4 no automatic
   retry): a PLACE whose client id the journal holds in any state but NOT_SENT, or that another
   gate.write is placing at this moment, is GUARD.ALLOWLIST (H1-D1). Only NOT_SENT (nothing
   left: write.status NEVER_SENT) may be placed again under the same id, plus G14 (6)'s one
   plan-defined case: inside one gate.replace_stop, new_stop is placed once more after the
   venue refused that very placement with its pinned two-stops refusal (the bridge's step (iii)
   or the cancel-first placement; ``handle_move(again_after=...)``, a gate.write never carries
   it). The gate proves that case itself: the answer must be the two-stops refusal by SI6's
   pinned data (the U8 code, Kraken's KR24 D4 status; the ``TwoStopsRefusal`` seam), the
   journal's last row of the id exactly that 4xx answer, and the key not admitted again before
   (once: a later identical refusal of the re-placement admits nothing more);
4. G13 (cancels: CANCEL_UNKNOWN, CANCEL_TERMINAL, 3 per id a minute; then the buckets, OKX per
   instrument), checked and held as one ``RateBook.reserve`` so racing writes cannot both pass
   (H1-D2), and G18 with the lane chosen by the row: a cancel is CORE_REDUCE; a reduce-only
   placement or a risk-reducing amend is costed and never refused by G18; the rest is CORE.
   G18 is likewise checked and held as one ``WeightBook.reserve`` (the weight-free requests are
   held without a check), so racing writes cannot both pass the last IP-weight share of a lane;
5. the key (NOT_READY KEY_MISSING) and the exchange clock (NOT_READY CLOCK, or the 2,000 ms hold
   of a risk-reducing request, journal state WAITING_CLOCK);
6. the journal row, written with write(2) before anything is signed (a journal failure closes
   the connection with no reply: Core's delivery stays UNKNOWN and nothing left);
7. sign and send through the ``Dispatcher`` (SI4 signers and the sender pools: a later SI5 slice;
   until then ``NoDispatcher`` answers KEY_MISSING), with the corrected clock as the sign basis.
A refusal at steps 1-5 sends zero bytes and writes no journal row. G13's and G18's reservations
are held outside every window until the send, then count from it (``RateBook.commit``,
``WeightBook.commit``); both are released when nothing is sent (NOT_READY, the clock hold's
timeout, VIEW_STALE, a journal abort). Only the per-id claim and the RateBook and WeightBook
decisions take a lock; no lock is held across the journal write or the network send.
"""

import fcntl
import os
import socket
import stat
import struct
import threading
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol

from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.gate.admission import AcceptedConnection, Admission, AdmissionError
from trader_safebox.gate.clock import CLOCK_HOLD_MS, ClockError, ClockVerdict, ExchangeClocks
from trader_safebox.gate.conn import FrameError, read_write, send_reply
from trader_safebox.gate.journal import Journal, JournalError, WriteAction, WriteKey, WriteState
from trader_safebox.gate.peerauth import PinTable
from trader_safebox.gate.weight import (
    Bucket,
    Drawer,
    RateBook,
    Reservation,
    WeightBook,
    WeightEvent,
    WeightReservation,
    cancel_terminal,
    g13_pool,
)
from trader_safebox.guard.rules import Lane
from trader_safebox.vault.clock import Clock, SystemClock
from trader_safebox.vault.import_legacy import ImportOwner
from trader_safebox.vault.init_owner import InitOwner
from trader_safebox.vault.keys import HmacSigningKey, SigningKey
from trader_safebox.vault.tls_owner import TlsInitOwner
from trader_safebox.venues.common import ParamType
from trader_safebox.wire import FaultPhase, GateEffect, GateOutcomeKind, NotReadyReason, Venue

RESPONSE_BODY_CAP_BYTES: Final = 32_768
"""A response body beyond this is a READ fault: the request left, its answer is not usable."""
RATE_HEADERS: Final = frozenset(
    {
        "x-mbx-used-weight-1m", "x-mbx-order-count-10s", "x-mbx-order-count-1m",
        "x-bapi-limit", "x-bapi-limit-status", "x-bapi-limit-reset-timestamp", "retry-after",
    }
)  # fmt: skip
"""The only response headers a SENT answer carries (rate headers, 4.4)."""
_MAX_HEADER_VALUE: Final = 64
CANCEL_ROWS: Final = frozenset(
    {
        "BN-UM-ORDER-CANCEL", "BN-UM-ALGO-CANCEL", "BN-CM-ORDER-CANCEL", "BN-CM-ALGO-CANCEL",
        "BY-ORDER-CANCEL", "OK-CANCEL", "OK-CANCEL-ALGOS", "KR-W3",
    }
)  # fmt: skip
ALGO_CANCEL_ROWS: Final = frozenset({"BN-UM-ALGO-CANCEL", "BN-CM-ALGO-CANCEL", "OK-CANCEL-ALGOS"})
AMEND_ROWS: Final = frozenset(
    {"BN-UM-ORDER-AMEND", "BN-CM-ORDER-AMEND", "BY-ORDER-AMEND", "OK-AMEND", "KR-W2"}
)
"""Rows that change a resting order under its client id: an amend's reduce-only flag says nothing
about the order it changes."""
PLACEMENT_ROWS: Final = frozenset(
    {
        "BN-UM-ORDER-NEW", "BN-CM-ORDER-NEW", "BN-UM-ALGO-NEW", "BN-CM-ALGO-NEW",
        "BY-ORDER-CREATE", "OK-ORDER", "OK-ALGO", "KR-W1",
    }
)  # fmt: skip
"""The order placements: the only rows whose own reduce-only flag can prove them risk-reducing."""
OPEN_STATES: Final = frozenset({"NEW", "PARTIALLY_FILLED", "OPEN"})
"""What sbox's own view calls a resting order (G13 CANCEL_UNKNOWN, G18 open-entry cancels)."""
REDUCE_ONLY_PARAMS: Final = ("reduceOnly", "closePosition", "closeOnTrigger")
SYMBOL_PARAMS: Final = ("symbol", "instId")
CORE_ROLE: Final = "core"
ROLE_LENGTH: Final = 3
ACCEPT_POLL_S: Final = 0.2
BACKLOG: Final = 16
THREAD_JOIN_S: Final = 5.0
SECURITY_WINDOW_NS: Final = 60_000_000_000
HANDSHAKE_SLOTS: Final = 4
"""PA-2: signed hellos read at once; more pending connections are closed at accept."""
_NS_PER_MS: Final = 1_000_000
_CREDENTIALS: Final = struct.Struct("3i")


class ServerError(ValueError):
    """A fixed refusal of the server's own composition (never sent to a peer)."""


class ListenerRetirementError(BaseExceptionGroup[BaseException]):
    """The original listener owner could not prove complete retirement."""


class GateWriteAbortedError(RuntimeError):
    """The journal row could not be written: nothing is signed and no reply is sent."""


class Events(Protocol):
    """Where the gate records what it saw (ledger.Ledger implements it)."""

    def record(self, kind: str, fields: Mapping[str, str | int]) -> object: ...


# ---------------------------------------------------------------------------------------------
# The seams of later tasks (SI4 signers and senders, SI6 guard view)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ClockSample:
    server_ms: int
    sent_utc_ns: int
    received_utc_ns: int
    sent_mono_ns: int
    received_mono_ns: int


@dataclass(frozen=True, slots=True)
class Delivered:
    """The exchange answered: its status, headers and body (and its server time, if any)."""

    status: int
    headers: Mapping[str, str]
    body: bytes
    sample: ClockSample | None = None
    signing_fingerprint_sha256: str | None = None
    """Internal read metadata from the actual signer; never an exchange body/header field."""
    signing_load_generation: int | None = field(default=None, repr=False, compare=False)
    """The actual signer's native load generation, not a later Vault observation."""
    signing_source: SigningKey | HmacSigningKey | None = field(
        default=None, repr=False, compare=False
    )
    """Opaque resource continuity for UID re-observation only; never authority or wire DATA."""


@dataclass(frozen=True, slots=True)
class Undelivered:
    """CONNECT: nothing left (NOT_SENT). WRITE or READ: indeterminate."""

    phase: FaultPhase


class ProtectedPermit(Protocol):
    """One request-bound guard authorization, consumed on the sender worker."""

    def consume(self, venue: Venue, request: venues.CanonicalRequest) -> bool: ...

    def retire(self) -> None: ...


class Dispatcher(Protocol):
    """Signs and sends one canonical request on a single-use connection; never retries."""

    def ready(self, venue: Venue) -> bool: ...

    def send(
        self,
        venue: Venue,
        request: venues.CanonicalRequest,
        *,
        sign_basis_ms: int,
        protect: bool,
    ) -> Delivered | Undelivered: ...

    def send_protected(
        self,
        venue: Venue,
        request: venues.CanonicalRequest,
        *,
        sign_basis_ms: int,
        permit: ProtectedPermit,
    ) -> Delivered | Undelivered: ...


class NoDispatcher:
    """No signer is composed yet: every write answers NOT_READY(KEY_MISSING)."""

    def ready(self, venue: Venue) -> bool:  # noqa: ARG002 - the seam's signature
        return False

    def send_protected(
        self,
        venue: Venue,
        request: venues.CanonicalRequest,
        *,
        sign_basis_ms: int,
        permit: ProtectedPermit,
    ) -> Delivered | Undelivered:
        del venue, request, sign_basis_ms
        permit.retire()
        return Undelivered(wire.FaultPhase.CONNECT)

    def send(
        self,
        venue: Venue,  # noqa: ARG002
        request: venues.CanonicalRequest,  # noqa: ARG002
        *,
        sign_basis_ms: int,  # noqa: ARG002
        protect: bool,  # noqa: ARG002
    ) -> Delivered | Undelivered:
        raise ServerError("no signer is composed")


@dataclass(frozen=True, slots=True)
class OrderFacts:
    """sbox's own view of one client id (signed responses or its private stream; SI6)."""

    state: str
    risk_increasing_entry: bool


class OrderView(Protocol):
    def order(self, key: WriteKey) -> OrderFacts | None: ...


class NoView:
    """No guard view yet (SI6): no client id is known open or terminal."""

    def order(self, key: WriteKey) -> OrderFacts | None:  # noqa: ARG002 - the seam's signature
        return None


class TwoStopsRefusal(Protocol):
    """SI6's pinned two-stops refusal (4.5 G14 (6), QR2-08: Binance's U8 code; Kraken's KR24 D4
    status, none until U-KR-30 pins it) as data: the one venue answer after which a
    gate.replace_stop places its new_stop once more. The guard shell is composed as it."""

    def two_stops_refused(self, venue: Venue, placed: wire.GateOutcome) -> bool: ...


class Guard(Protocol):
    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]: ...


class SignedEntries(Protocol):
    """SI6's guard view of what sbox signs: an admitted entry is PENDING in A_v from the moment
    its journal row is written and before it is signed, until sbox's own view resolves it."""

    def entry_signing(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> None: ...

    def entry_answered(self, request: wire.WriteRequest, *, placed: bool | None) -> None: ...


class RiskIncreasingRefused:
    """SI5's guard stub until SI6: refuses every request it cannot prove risk-reducing.

    Provably risk-reducing from the request alone: a NEW placement (PLACEMENT_ROWS) carrying a
    reduce-only or close-position flag whose envelope, if any, also declares RISK_REDUCING. An
    amend or edit (its flag says nothing about the order it changes), a cancel (it may remove
    cover) and every setting are not proven here. Everything else is GUARD.LIVE_OFF (race kind: no
    LIVE consent can exist before SI6/SI7).
    """

    def decide(
        self,
        request: wire.WriteRequest,
        canonical: venues.CanonicalRequest,
    ) -> tuple[GateEffect, GuardCode | None]:
        envelope = request.envelope
        if (
            canonical.row_id in PLACEMENT_ROWS
            and _reduce_only(request)
            and (envelope is None or envelope.effect is GateEffect.RISK_REDUCING)
        ):
            return GateEffect.RISK_REDUCING, None
        return GateEffect.RISK_INCREASING, GuardCode.LIVE_OFF


def _reduce_only(request: wire.WriteRequest) -> bool:
    return any(request.params.get(name) == "true" for name in REDUCE_ONLY_PARAMS)


_ENTRY_RETRY_MS: Final = 1_000
_HTTP_OK: Final = range(200, 300)
_HTTP_CLIENT_ERROR: Final = range(400, 500)


def _refusal_ended(outcome: wire.GateOutcome) -> bool:
    """Whether a re-placement's answer left a journal row no later ``again_after`` can match:
    SENT with a 2xx or 5xx status, or a FAULT (its FAULT row, or NOT_SENT after CONNECT). A 4xx
    answer, or a REFUSED or NOT_READY that may have written no row, can leave the key's last row
    a refusal: the key then stays in ``GateWrite._placed_again``."""
    if outcome.outcome is GateOutcomeKind.FAULT:
        return True
    return outcome.sent is not None and outcome.sent.status not in _HTTP_CLIENT_ERROR


def _placed(outcome: wire.GateOutcome) -> bool | None:
    """Whether a signed write was placed: True on 2xx, False when nothing reached the venue or
    it refused (4xx), None when indeterminate (a WRITE/READ fault or a 5xx)."""
    if outcome.outcome is GateOutcomeKind.SENT and outcome.sent is not None:
        if outcome.sent.status in _HTTP_OK:
            return True
        return False if outcome.sent.status in _HTTP_CLIENT_ERROR else None
    if outcome.outcome is GateOutcomeKind.FAULT:
        return False if outcome.fault_phase is FaultPhase.CONNECT else None
    return False


# ---------------------------------------------------------------------------------------------
# gate.write
# ---------------------------------------------------------------------------------------------


def refused(
    request_id: str, code: GuardCode, retry_after_ms: int | None = None
) -> wire.GateOutcome:
    """REFUSED {code, kind, retry_after_ms for race kinds}; zero bytes were sent."""
    kind = kind_of(code)
    return wire.GateOutcome(
        request_id=request_id,
        outcome=GateOutcomeKind.REFUSED,
        sent=None,
        refusal=wire.GateRefusal(
            code=code,
            kind=kind,
            retry_after_ms=retry_after_ms if kind is RefusalKind.RACE else None,
        ),
        not_ready=None,
        fault_phase=None,
    )


def not_ready(request_id: str, reason: NotReadyReason) -> wire.GateOutcome:
    return wire.GateOutcome(
        request_id=request_id,
        outcome=GateOutcomeKind.NOT_READY,
        sent=None,
        refusal=None,
        not_ready=reason,
        fault_phase=None,
    )


def fault(request_id: str, phase: FaultPhase) -> wire.GateOutcome:
    return wire.GateOutcome(
        request_id=request_id,
        outcome=GateOutcomeKind.FAULT,
        sent=None,
        refusal=None,
        not_ready=None,
        fault_phase=phase,
    )


def _rate_headers(headers: Mapping[str, str]) -> dict[str, str]:
    kept: dict[str, str] = {}
    for name, value in headers.items():
        lowered = name.lower()
        if (
            lowered in RATE_HEADERS
            and value.isascii()
            and value.isprintable()
            and len(value) <= _MAX_HEADER_VALUE
        ):
            kept[lowered] = value
    return kept


@dataclass(frozen=True, slots=True)
class _Planned:
    canonical: venues.CanonicalRequest
    key: WriteKey
    effect: GateEffect
    action: WriteAction
    lane: Lane
    weight_free: bool
    """A reduce-only placement or a risk-reducing amend: costed, never refused by G18."""
    g13_cost: int
    g13_pool: tuple[str, tuple[Bucket, ...]] | None

    @property
    def cancel(self) -> bool:
        return self.action is WriteAction.CANCEL


@dataclass(frozen=True, slots=True)
class _Held:
    """What one admitted gate.write holds until it is sent (commit) or not (release)."""

    rate: Reservation
    weight: WeightReservation


def _action(row_id: str | None) -> WriteAction:
    if row_id in CANCEL_ROWS:
        return WriteAction.CANCEL
    if row_id in AMEND_ROWS:
        return WriteAction.AMEND
    return WriteAction.PLACE


class GateWrite:
    """The gate.write order of 4.4 for core's requests (thread safe)."""

    def __init__(  # noqa: PLR0913 - one seam per later task, all explicit
        self,
        *,
        journal: Journal,
        clocks: ExchangeClocks,
        weights: WeightBook,
        rates: RateBook,
        guard: Guard,
        dispatcher: Dispatcher,
        view: OrderView,
        events: Events,
        clock: Clock,
        entries: SignedEntries | None = None,
        two_stops: TwoStopsRefusal | None = None,
    ) -> None:
        """``two_stops`` is SI6's pinned two-stops refusal (sbx composes the guard shell); without
        it no client id is ever placed again (G14 (6)'s re-placement needs the shell's bridge)."""
        self._journal = journal
        self._clocks = clocks
        self._weights = weights
        self._rates = rates
        self._guard = guard
        self._dispatcher = dispatcher
        self._view = view
        self._events = events
        self._clock = clock
        self._entries = entries
        self._two_stops = two_stops
        self._placing: set[str] = set()
        """The client ids a gate.write is placing now (claimed before the journal is read)."""
        self._placed_again: set[WriteKey] = set()
        """The keys whose one G14 (6) re-placement was admitted while their last journal row may
        still read as that refusal (``_refusal_ended``): a second ``again_after`` is a replay."""
        self._placing_lock = threading.Lock()

    def _claim(self, client_id: str) -> bool:
        """Claim ``client_id`` for one placement; False while another gate.write holds it."""
        with self._placing_lock:
            if client_id in self._placing:
                return False
            self._placing.add(client_id)
            return True

    def _unclaim(self, client_id: str) -> None:
        with self._placing_lock:
            self._placing.discard(client_id)

    def _placed_before(self, request: wire.WriteRequest, client_id: str) -> bool:
        """Whether the journal holds a placement of ``client_id`` in any state but NOT_SENT."""
        try:
            return self._journal.placement_used(client_id)
        except (JournalError, OSError):
            self._events.record("JOURNAL_FAILED", {"venue": request.venue.value})
            raise GateWriteAbortedError("journal unreadable") from None

    def _refused_before(
        self, request: wire.WriteRequest, key: WriteKey, again_after: wire.GateOutcome | None
    ) -> bool:
        """G14 (6): whether this is new_stop's one placement again inside a gate.replace_stop.

        ``again_after`` must be the venue's refusal (a 4xx SENT answer) of this same request
        that SI6's pinned data reads as the two-stops refusal (``TwoStopsRefusal``; any other
        error, -2021 say, goes to the gfl close and is never placed again), the journal's last
        row of ``key`` exactly that answer, with no other key of the client id standing in any
        state but NOT_SENT, and ``key`` not admitted again before (once). The caller holds the
        client id's claim. Anything unproven is False: a replay."""
        if again_after is None or self._two_stops is None:
            return False
        sent = again_after.sent
        if (
            again_after.outcome is not GateOutcomeKind.SENT
            or sent is None
            or again_after.request_id != request.request_id
            or sent.status not in _HTTP_CLIENT_ERROR
            or not self._two_stops.two_stops_refused(request.venue, again_after)
        ):
            return False
        with self._placing_lock:
            if key in self._placed_again:
                return False
        try:
            refused_now = self._journal.placement_refused(key, status=sent.status, body=sent.body)
        except (JournalError, OSError):
            self._events.record("JOURNAL_FAILED", {"venue": request.venue.value})
            return False
        if refused_now:
            with self._placing_lock:
                self._placed_again.add(key)
        return refused_now

    def _now_ms(self) -> int:
        return self._clock.monotonic_ns() // _NS_PER_MS

    def _event(self, venue: Venue, events: tuple[WeightEvent, ...]) -> None:
        for event in events:
            self._events.record(event.value, {"venue": venue.value})

    def _key(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest, action: WriteAction
    ) -> WriteKey | GuardCode:
        client_id = request.client_id
        if (
            venues.OWN_CLIENT_ID_RE.fullmatch(client_id) is None
            or client_id[:ROLE_LENGTH] in venues.GUARD_ROLES
            or canonical.row_id is None
        ):
            return GuardCode.ALLOWLIST
        row = venues.table(request.venue).rows[canonical.row_id]
        schema = row.params
        if schema is None:
            return GuardCode.ALLOWLIST
        names = [name for name, spec in schema.specs.items() if spec.kind is ParamType.CLIENT_ID]
        if names and all(request.params.get(name) != client_id for name in names):
            return GuardCode.ALLOWLIST
        symbol = next(
            (request.params[name] for name in SYMBOL_PARAMS if name in request.params), None
        )
        if symbol is None and action is not WriteAction.PLACE:
            # Kraken's edit and cancel carry no symbol: the key is the placement's, which must be
            # exactly one in the journal (G13: keyed by venue, segment, symbol and client id).
            symbols = self._journal.placement_symbols(
                request.venue.value, request.segment, client_id
            )
            if len(symbols) != 1:
                return (
                    GuardCode.CANCEL_UNKNOWN
                    if action is WriteAction.CANCEL
                    else GuardCode.ALLOWLIST
                )
            (symbol,) = symbols
        return WriteKey(request.venue.value, request.segment, symbol or "", client_id)

    def _plan(
        self,
        request: wire.WriteRequest,
        role: str,
        *,
        moved: GateEffect | None = None,
    ) -> _Planned | GuardCode:
        if role != CORE_ROLE:
            return GuardCode.ALLOWLIST
        try:
            canonical = venues.build(
                request.venue,
                request.segment,
                request.endpoint_id,
                request.params,
                minter=venues.Minter.CORE,
            )
        except (venues.AllowlistRefusedError, venues.AllowlistDataError):
            return GuardCode.ALLOWLIST
        action = _action(canonical.row_id)
        key = self._key(request, canonical, action)
        if isinstance(key, GuardCode):
            return key
        if moved is None:
            effect, code = self._guard.decide(request, canonical)
            if code is not None:
                return code
        else:
            effect = moved  # the guard decided the whole move once (G14 (6), gate.replace_stop)
        row_id = canonical.row_id or ""
        reducing = effect is GateEffect.RISK_REDUCING
        weight_free = reducing and (
            (row_id in PLACEMENT_ROWS and _reduce_only(request)) or row_id in AMEND_ROWS
        )
        if moved is not None:
            lane = Lane.BACKSTOP  # sbox's own place and cancel inside gate.replace_stop (G18)
        else:
            lane = Lane.CORE_REDUCE if action is WriteAction.CANCEL else Lane.CORE
        return _Planned(
            canonical=canonical,
            key=key,
            effect=effect,
            action=action,
            lane=lane,
            weight_free=weight_free,
            g13_cost=canonical.weight if request.venue is Venue.KRAKEN else 1,
            g13_pool=g13_pool(row_id, request.params),
        )

    def _limits(
        self, request: wire.WriteRequest, plan: _Planned, now_ms: int
    ) -> _Held | tuple[GuardCode, int | None]:
        """G13 then G18: both reservations, or the refusal (which holds no reservation)."""
        facts = self._view.order(plan.key) if plan.cancel else None
        algo = plan.canonical.row_id in ALGO_CANCEL_ROWS
        if plan.cancel:
            terminal = facts is not None and cancel_terminal(facts.state, algo=algo)
            shown_open = facts is not None and facts.state in OPEN_STATES
            if not self._journal.may_be_live(plan.key) and not shown_open:
                return GuardCode.CANCEL_UNKNOWN, None
            if terminal and not self._journal.outcome_unknown(plan.key):
                return GuardCode.CANCEL_TERMINAL, None
        reserved = self._rates.reserve(
            plan.canonical.row_id or "",
            plan.g13_cost,
            drawer=Drawer.CORE,
            risk_increasing=plan.effect is not GateEffect.RISK_REDUCING,
            now_ms=now_ms,
            pool=plan.g13_pool,
            cancel_of=(request.venue, plan.key.client_id) if plan.cancel else None,
        )
        if not isinstance(reserved, Reservation):
            return reserved
        open_entry_cancel = (
            plan.cancel
            and facts is not None
            and facts.risk_increasing_entry
            and facts.state in OPEN_STATES
        )
        admitted = False
        try:
            weighed = self._weights.reserve(
                request.venue,
                plan.lane,
                plan.canonical.weight,
                now_ms=now_ms,
                open_entry_cancel=open_entry_cancel,
                # Weight-free: bounded only by G13's reduce-only share, costed, never refused.
                refusable=not plan.weight_free,
            )
            admitted = isinstance(weighed, WeightReservation)
        finally:
            if not admitted:
                self._rates.release(reserved)  # refused by G18: G13 holds nothing for it
        if not isinstance(weighed, WeightReservation):
            return weighed
        return _Held(reserved, weighed)

    def _write(self, request: wire.WriteRequest, plan: _Planned, state: WriteState) -> None:
        try:
            self._journal.record(plan.key, request.request_id, state, action=plan.action)
        except (JournalError, OSError):
            self._events.record("JOURNAL_FAILED", {"venue": request.venue.value})
            raise GateWriteAbortedError("journal row not written") from None

    def _close(
        self,
        request: wire.WriteRequest,
        plan: _Planned,
        state: WriteState,
        *,
        status: int | None = None,
        body: str | None = None,
        phase: str | None = None,
    ) -> None:
        try:
            self._journal.record(
                plan.key,
                request.request_id,
                state,
                action=plan.action,
                status=status,
                body=body,
                phase=phase,
            )
        except (JournalError, OSError):
            # The send is over; its answer still goes back. write.status then says UNKNOWN.
            self._events.record("JOURNAL_FAILED", {"venue": request.venue.value})

    def handle(self, request: wire.WriteRequest, *, role: str) -> wire.GateOutcome:
        """One gate.write of the kernel peer ``role``; see the module text for the order."""
        return self._handle(request, role, None)

    def handle_move(
        self,
        request: wire.WriteRequest,
        *,
        role: str,
        effect: GateEffect,
        again_after: wire.GateOutcome | None = None,
    ) -> wire.GateOutcome:
        """One step (the new stop, or the old stop's cancel) of a gate.replace_stop the guard
        has already decided as a whole (G14 (6)): the same order without a second guard call,
        costed on the BACKSTOP lane of G18. Only gate/verbs.py ReplaceStop calls it.

        ``again_after`` is the venue's answer to this same new_stop's placement earlier in the
        move, which SI6's bridge found to be the pinned two-stops refusal: G14 (6) then places
        new_stop once more (the bridge's step (iii), or the cancel-first placement). Its client
        id is admitted again only when the gate's own ``TwoStopsRefusal`` reads that answer as
        the pinned refusal, while the journal's last row of it is that very refusal (4xx:
        nothing of it stands), and once per key; every other state stays refused as a replay."""
        return self._handle(request, role, effect, again_after)

    def _handle(
        self,
        request: wire.WriteRequest,
        role: str,
        moved: GateEffect | None,
        again_after: wire.GateOutcome | None = None,
    ) -> wire.GateOutcome:
        planned = self._plan(request, role, moved=moved)
        if isinstance(planned, GuardCode):
            return refused(request.request_id, planned)
        plan = planned
        if plan.action is not WriteAction.PLACE:
            return self._limited(request, plan)
        client_id = plan.key.client_id
        if not self._claim(client_id):
            return refused(request.request_id, GuardCode.ALLOWLIST)
        try:
            if not self._placed_before(request, client_id):
                return self._limited(request, plan)
            if not self._refused_before(request, plan.key, again_after):
                return refused(request.request_id, GuardCode.ALLOWLIST)
            outcome = self._limited(request, plan)
            if _refusal_ended(outcome):
                with self._placing_lock:
                    self._placed_again.discard(plan.key)
            return outcome
        finally:
            self._unclaim(client_id)

    def _limited(self, request: wire.WriteRequest, plan: _Planned) -> wire.GateOutcome:
        venue = request.venue
        now_ms = self._now_ms()
        held = self._limits(request, plan, now_ms)
        if not isinstance(held, _Held):
            code, retry = held
            if code is GuardCode.RATE:
                self._event(venue, self._rates.note_core_refusal(venue, now_ms=now_ms))
            return refused(request.request_id, code, retry)
        try:
            return self._admitted(request, plan, held)
        finally:
            # No-ops once the request was sent (committed).
            self._rates.release(held.rate)
            self._weights.release(held.weight)

    def _admitted(
        self, request: wire.WriteRequest, plan: _Planned, held: _Held
    ) -> wire.GateOutcome:
        venue = request.venue
        if not self._dispatcher.ready(venue):
            return not_ready(request.request_id, NotReadyReason.KEY_MISSING)
        basis = self._journaled_basis(request, plan)
        if basis is None:
            return not_ready(request.request_id, NotReadyReason.CLOCK)
        entries = self._entries if plan.effect is GateEffect.RISK_INCREASING else None
        if entries is not None:
            try:
                entries.entry_signing(request, plan.canonical)
            except (ValueError, KeyError, ArithmeticError):
                # The guard cannot book the entry's PENDING term: nothing is signed.
                self._close(request, plan, WriteState.NOT_SENT)
                return refused(request.request_id, GuardCode.VIEW_STALE, _ENTRY_RETRY_MS)
        outcome = self._send(request, plan, basis, held)
        if entries is not None:
            entries.entry_answered(request, placed=_placed(outcome))
        return outcome

    def _journaled_basis(self, request: wire.WriteRequest, plan: _Planned) -> int | None:
        """The clock row of the fail-closed table, then the journal row before any signing.

        None means NOT_READY(CLOCK): nothing was signed (a held request's row says NOT_SENT)."""
        venue = request.venue
        verdict = self._clocks.verdict(venue, plan.effect)
        if verdict is ClockVerdict.NOT_READY:
            return None
        if verdict is ClockVerdict.HOLD:
            self._write(request, plan, WriteState.WAITING_CLOCK)
            if not self._clocks.wait_known(venue, CLOCK_HOLD_MS):
                self._close(request, plan, WriteState.NOT_SENT)
                return None
        else:
            self._write(request, plan, WriteState.INTENT)
        try:
            return self._clocks.sign_basis_ms(venue)
        except ClockError:
            self._close(request, plan, WriteState.NOT_SENT)
            return None

    def _send(
        self, request: wire.WriteRequest, plan: _Planned, basis: int, held: _Held
    ) -> wire.GateOutcome:
        venue = request.venue
        now_ms = self._now_ms()
        # G13 and G18 count from the send, as a charge.
        self._rates.commit(held.rate, now_ms=now_ms)
        self._event(venue, self._weights.commit(held.weight, now_ms=now_ms))
        result = self._dispatcher.send(
            venue,
            plan.canonical,
            sign_basis_ms=basis,
            protect=plan.effect is GateEffect.RISK_REDUCING,
        )
        if isinstance(result, Undelivered):
            if result.phase is FaultPhase.CONNECT:
                self._close(request, plan, WriteState.NOT_SENT, phase=result.phase.value)
            else:
                self._close(request, plan, WriteState.FAULT, phase=result.phase.value)
            return fault(request.request_id, result.phase)
        self._event(
            venue,
            self._weights.note_response(
                venue, status=result.status, headers=result.headers, now_ms=self._now_ms()
            ),
        )
        if result.sample is not None:
            sample = result.sample
            self._clocks.add_sample(
                venue,
                server_ms=sample.server_ms,
                sent_utc_ns=sample.sent_utc_ns,
                received_utc_ns=sample.received_utc_ns,
                sent_mono_ns=sample.sent_mono_ns,
                received_mono_ns=sample.received_mono_ns,
            )
        try:
            body = result.body.decode("utf-8")
        except UnicodeDecodeError:
            body = None
        if body is None or len(result.body) > RESPONSE_BODY_CAP_BYTES:
            self._close(request, plan, WriteState.FAULT, phase=FaultPhase.READ.value)
            return fault(request.request_id, FaultPhase.READ)
        self._close(request, plan, WriteState.SENT, status=result.status, body=body)
        return wire.GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=wire.SentAnswer(
                status=result.status,
                rate_headers=_rate_headers(result.headers),
                body=body,
                sign_ts=basis,
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


# ---------------------------------------------------------------------------------------------
# Listen after protect (4.4 rule 5)
# ---------------------------------------------------------------------------------------------

_PROTECT_SEAL: Final = object()


class ProtectError(RuntimeError):
    """The protect phase did not finish; no socket opens."""


class Protected:
    """Compatibility marker, not an authority grant or operating-system proof."""

    __slots__ = ()

    def __init__(self, seal: object) -> None:
        del seal


class VenueRestore(StrEnum):
    RESTORED = "RESTORED"
    UNREACHABLE = "UNREACHABLE"


class ProtectSteps(Protocol):
    """Restore, protect eligible positions, resolve, verify cover, then run B2."""

    def restore(self, venue: Venue) -> VenueRestore: ...

    def cover_early(self, venue: Venue, unresolved: tuple[WriteKey, ...]) -> None: ...

    def resolve(self, key: WriteKey) -> bool | None: ...

    def cover(self, venue: Venue) -> bool: ...

    def drawdown_b2(self) -> bool: ...


class UnreachableVenues:
    """Until SI6's readers: every venue is marked unreachable (GV-0 UNRESTORED); nothing can be
    resolved or covered on it, and no B2 is due without a latch."""

    def restore(self, venue: Venue) -> VenueRestore:  # noqa: ARG002 - the seam's signature
        return VenueRestore.UNREACHABLE

    def cover_early(self, venue: Venue, unresolved: tuple[WriteKey, ...]) -> None:
        del venue, unresolved

    def resolve(self, key: WriteKey) -> bool | None:  # noqa: ARG002 - the seam's signature
        return None

    def cover(self, venue: Venue) -> bool:  # noqa: ARG002 - the seam's signature
        return False

    def drawdown_b2(self) -> bool:
        return True


def protect(journal: Journal, steps: ProtectSteps) -> Protected:
    """Run the protect phase; return the proof the listeners need, or ProtectError."""
    restored = {}
    for venue in Venue:
        state = steps.restore(venue)
        restored[venue] = state
        if state is VenueRestore.RESTORED:
            steps.cover_early(venue, journal.unresolved())
    for key in journal.unresolved():
        if restored.get(Venue(key.venue)) is not VenueRestore.RESTORED:
            continue
        seen = steps.resolve(key)
        if seen is None:
            raise ProtectError("a journal row is unresolved")
        journal.resolve(key, seen=seen)
    for venue, state in restored.items():
        if state is VenueRestore.RESTORED and not steps.cover(venue):
            raise ProtectError("a position is uncovered")
    if not steps.drawdown_b2():
        raise ProtectError("B2 has not run")
    return Protected(_PROTECT_SEAL)


# ---------------------------------------------------------------------------------------------
# The listener
# ---------------------------------------------------------------------------------------------

ConnectionHandler = Callable[[AcceptedConnection], None]


class AcceptRefusals:
    """SECURITY_EVENT once per uid per minute, with a count (4.4 rule 1)."""

    def __init__(self, socket_name: str, events: Events, clock: Clock) -> None:
        self._socket = socket_name
        self._events = events
        self._clock = clock
        self._lock = threading.Lock()
        self._windows: dict[int, list[int]] = {}

    def note(self, uid: int) -> None:
        now = self._clock.monotonic_ns()
        with self._lock:
            window = self._windows.get(uid)
            if window is not None and now - window[0] < SECURITY_WINDOW_NS:
                window[1] += 1
                return
            if window is not None:
                self._write(uid, window[1])
            self._windows[uid] = [now, 1]

    def flush(self, *, force: bool = False) -> None:
        now = self._clock.monotonic_ns()
        with self._lock:
            for uid, window in list(self._windows.items()):
                if force or now - window[0] >= SECURITY_WINDOW_NS:
                    self._write(uid, window[1])
                    del self._windows[uid]

    def _write(self, uid: int, count: int) -> None:
        self._events.record(
            "SECURITY_EVENT",
            {
                "reason": "PEER_REFUSED_AT_ACCEPT",
                "socket": self._socket,
                "uid": uid,
                "count": count,
            },
        )


def _peer_uid(raw: socket.socket) -> int:
    try:
        _pid, uid, _gid = _CREDENTIALS.unpack(
            raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
        )
    except (OSError, struct.error):
        return -1
    return int(uid)


def _clear_stale(address: str) -> None:
    """A previous run's socket file is replaced; any other entry at the path is refused."""
    if address.startswith("\0"):
        return
    path = Path(address)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(info.st_mode):
        raise ServerError("the socket path holds a foreign entry")
    path.unlink()


def _bind(address: str, mode: int | None) -> socket.socket:
    _clear_stale(address)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    bound: tuple[int, int] | None = None
    try:
        listener.bind(address)
        if not address.startswith("\0"):
            info = Path(address).stat(follow_symlinks=False)
            if not stat.S_ISSOCK(info.st_mode):
                raise ServerError("local listener path replacement retained")  # noqa: TRY301 -- Preserve the bound socket's cleanup on refusal.
            bound = info.st_dev, info.st_ino
        if mode is not None and not address.startswith("\0"):
            Path(address).chmod(mode)
        listener.listen(BACKLOG)
        listener.settimeout(ACCEPT_POLL_S)
    except BaseException as primary:
        failures: list[BaseException] = []
        try:
            listener.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve both the bind failure and actual descriptor debt.
            failures.append(error)
        if bound is not None:
            path = Path(address)
            try:
                current = path.stat(follow_symlinks=False)
                if stat.S_ISSOCK(current.st_mode) and (current.st_dev, current.st_ino) == bound:
                    path.unlink()
            except FileNotFoundError:
                pass
            except BaseException as error:  # noqa: BLE001 -- Preserve both independent cleanup failures.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup("listener bind and retirement", [primary, *failures]) from None
        raise
    return listener


_MAINTENANCE_ROOT_MODE: Final = 0o700
_MAINTENANCE_LOCK_MODE: Final = 0o600


class _MaintenanceRootOwner:
    """Exclusive runtime metadata and retained native socket inode, never authority."""

    def __init__(self, address: str) -> None:
        self.path = Path(address)
        self.directory = -1
        self.lock = -1
        self.node = -1
        self.listener: socket.socket | None = None
        self._parent: tuple[int, ...] | None = None
        self._lock_identity: tuple[int, ...] | None = None
        self._node_identity: tuple[int, ...] | None = None
        self._confirmed = False
        self._closed = False
        self._close_failure: BaseException | None = None

    @staticmethod
    def _identity(info: os.stat_result) -> tuple[int, ...]:
        return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink)

    def _check(self) -> None:
        if self.directory < 0 or self.lock < 0:
            raise ServerError("maintenance owner unavailable")
        parent = self.path.parent.lstat()
        held = os.fstat(self.directory)
        if (
            self._identity(parent)[:5] != self._parent
            or self._identity(held)[:5] != self._parent
            or self.path.parent.resolve(strict=True) != self.path.parent
            or self._identity(os.fstat(self.lock)) != self._lock_identity
            or self._identity(
                os.stat(".root-maintenance.lock", dir_fd=self.directory, follow_symlinks=False)
            )
            != self._lock_identity
        ):
            raise ServerError("maintenance runtime identity changed")

    def _leaf_matches(self) -> bool:
        try:
            current = os.stat(self.path.name, dir_fd=self.directory, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return (
            self.node >= 0
            and self._identity(current) == self._node_identity
            and self._identity(os.fstat(self.node)) == self._node_identity
        )

    def _retire_stale(self, address: str) -> None:
        try:
            before = os.stat(self.path.name, dir_fd=self.directory, follow_symlinks=False)
        except FileNotFoundError:
            return
        if (
            not stat.S_ISSOCK(before.st_mode)
            or before.st_uid != os.geteuid()
            or before.st_nlink != 1
        ):
            raise ServerError("the socket path holds a foreign entry")
        stale = os.open(
            self.path.name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=self.directory
        )
        try:
            if self._identity(os.fstat(stale)) != self._identity(before):
                raise ServerError("maintenance stale identity changed")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.settimeout(ACCEPT_POLL_S)
                try:
                    probe.connect(address)
                except ConnectionRefusedError:
                    self._check()
                    after = os.stat(self.path.name, dir_fd=self.directory, follow_symlinks=False)
                    if self._identity(after) != self._identity(before) or self._identity(
                        os.fstat(stale)
                    ) != self._identity(before):
                        raise ServerError("maintenance stale identity changed") from None
                    os.unlink(self.path.name, dir_fd=self.directory)
                else:
                    raise ServerError("maintenance socket is live")
        finally:
            os.close(stale)

    def _prove_native_bind(self, address: str) -> None:
        if self.listener is None:
            raise ServerError("maintenance bound socket unavailable")
        # Native connection correlation proves this pathname reaches OUR bound FD.
        # The probe never enters admission, a handler, or any privileged verb.
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.settimeout(ACCEPT_POLL_S)
            peer_name = b"\0sbox-owner-" + os.urandom(16).hex().encode("ascii")
            probe.bind(peer_name)
            self._check()
            probe.connect(address)
            accepted, _ = self.listener.accept()
            with accepted:
                credentials = _CREDENTIALS.unpack(
                    accepted.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
                )
                if accepted.getpeername() != peer_name or credentials[:2] != (
                    os.getpid(),
                    os.geteuid(),
                ):
                    raise ServerError("maintenance native bind proof refused")
        self._check()
        if not self._leaf_matches():
            raise ServerError("maintenance bound pathname changed")
        # O_PATH retains the proven inode even if another path replaces it.
        Path(f"/proc/self/fd/{self.node}").chmod(_MAINTENANCE_ROOT_MODE)
        self._node_identity = self._identity(os.fstat(self.node))
        if not self._leaf_matches():
            raise ServerError("maintenance bound pathname changed")
        self._confirmed = True

    def open(self) -> socket.socket:
        if self._closed or self.listener is not None:
            raise ServerError("maintenance owner already used")
        parent = self.path.parent
        if parent.resolve(strict=True) != parent:
            raise ServerError("maintenance runtime path refused")
        self.directory = os.open(
            parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        info = os.fstat(self.directory)
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != _MAINTENANCE_ROOT_MODE
        ):
            raise ServerError("maintenance runtime owner refused")
        self._parent = self._identity(info)[:5]
        self.lock = os.open(
            ".root-maintenance.lock",
            os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=self.directory,
        )
        locked = os.fstat(self.lock)
        if (
            not stat.S_ISREG(locked.st_mode)
            or locked.st_uid != os.geteuid()
            or stat.S_IMODE(locked.st_mode) != _MAINTENANCE_LOCK_MODE
            or locked.st_nlink != 1
            or locked.st_size != 0
        ):
            raise ServerError("maintenance lock identity refused")
        self._lock_identity = self._identity(locked)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ServerError("maintenance owner already active") from None
        self._check()
        address = f"/proc/self/fd/{self.directory}/{self.path.name}"
        self._retire_stale(address)
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(address)
        self.node = os.open(
            self.path.name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=self.directory
        )
        node = os.fstat(self.node)
        if not stat.S_ISSOCK(node.st_mode) or node.st_uid != os.geteuid() or node.st_nlink != 1:
            raise ServerError("maintenance bound inode refused")
        self._node_identity = self._identity(node)
        self.listener.listen(BACKLOG)
        self.listener.settimeout(ACCEPT_POLL_S)
        self._prove_native_bind(address)
        return self.listener

    def close(self) -> None:
        if self._closed:
            if self._close_failure is not None:
                raise self._close_failure
            return
        self._closed = True
        failures: list[BaseException] = []
        try:
            if self.listener is not None:
                self.listener.close()
            if self._confirmed and self._leaf_matches():
                os.unlink(self.path.name, dir_fd=self.directory)
        except BaseException as error:  # noqa: BLE001 -- Every owned descriptor still needs retirement.
            failures.append(error)
        finally:
            for name in ("node", "lock", "directory"):
                descriptor = getattr(self, name)
                setattr(self, name, -1)
                if descriptor >= 0:
                    try:
                        os.close(descriptor)
                    except BaseException as error:  # noqa: BLE001 -- Attempt every remaining descriptor once.
                        failures.append(error)
        if len(failures) == 1:
            self._close_failure = failures[0]
        elif failures:
            self._close_failure = BaseExceptionGroup("maintenance owner retirement", failures)
        if self._close_failure is not None:
            raise self._close_failure


class _StopTicket:
    """One actual stop owner and the result seen by concurrent callers."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.error: BaseException | None = None
        self.retirement_attempted = False


class Listener:
    """One AF_UNIX listener of the matrix: admission at accept, one thread per connection."""

    def __init__(  # noqa: PLR0913 - the matrix socket, its address and each seam explicit
        self,
        socket_name: str,
        address: str,
        *,
        handler: ConnectionHandler,
        events: Events,
        clock: Clock,
        mode: int | None = None,
        peer_auth: str = "uid",
        pins: PinTable | None = None,
    ) -> None:
        self._admission = Admission(
            socket_name, peer_auth=peer_auth, pins=pins, address=address, clock=clock
        )
        self._handshakes = threading.BoundedSemaphore(HANDSHAKE_SLOTS)
        self._name = socket_name
        self._address = address
        self._handler = handler
        self._events = events
        self._mode = mode
        self.refusals = AcceptRefusals(socket_name, events, clock)
        self._stopping = threading.Event()
        self._lock = threading.Lock()
        self._start_done: threading.Event | None = None
        self._stop_ticket: _StopTicket | None = None
        self._listener_close_attempted = False
        self._listener_close_error: BaseException | None = None
        self._live: dict[AcceptedConnection, threading.Thread] = {}
        self._starting: dict[threading.Thread, threading.Event] = {}
        self._handshake_live: dict[socket.socket, threading.Thread] = {}
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._bound_path: tuple[int, int] | None = None

    def local_health(self) -> dict[str, str | int]:
        """Facts of this actual listening socket, never a caller ready flag."""
        with self._lock:
            listener = self._socket
            if (
                listener is None
                or self._stopping.is_set()
                or self._thread is None
                or not self._thread.is_alive()
            ):
                raise ServerError("local listener unavailable")
            fd_info = os.fstat(listener.fileno())
            path_info = Path(self._address).stat(follow_symlinks=False)
            if (
                listener.getsockname() != self._address
                or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
                or not stat.S_ISSOCK(fd_info.st_mode)
                or not stat.S_ISSOCK(path_info.st_mode)
                or path_info.st_uid != os.geteuid()
                or (path_info.st_dev, path_info.st_ino) != self._bound_path
            ):
                raise ServerError("local listener identity differs")
            return {
                "name": self._name,
                "path": self._address,
                "fd_device": fd_info.st_dev,
                "fd_inode": fd_info.st_ino,
                "path_device": path_info.st_dev,
                "path_inode": path_info.st_ino,
                "uid": path_info.st_uid,
                "mode": stat.S_IMODE(path_info.st_mode),
            }

    @property
    def connection_count(self) -> int:
        return self._admission.connection_count

    def _begin_start(self) -> threading.Event:
        with self._lock:
            if self._stopping.is_set() or self._start_done is not None:
                raise ServerError("listener start unavailable")
            if self._socket is not None:
                raise ServerError("already listening")
            done = threading.Event()
            self._start_done = done
            return done

    def _finish_start(self, done: threading.Event) -> bool:
        with self._lock:
            stopping = self._stopping.is_set()
            self._start_done = None
            done.set()
            return stopping

    def start(self, protected: Protected) -> None:
        """Bind and listen; only after the protect phase (4.4 rule 5)."""
        del protected  # The caller's completed protect phase, not a marker, orders startup.
        done = self._begin_start()
        try:
            self._socket = _bind(self._address, self._mode)
            if not self._address.startswith("\0"):
                bound = Path(self._address).stat(follow_symlinks=False)
                self._bound_path = bound.st_dev, bound.st_ino
            self._thread = threading.Thread(
                target=self._accept_loop, name=f"sbox-accept-{self._name}", daemon=True
            )
            self._thread.start()
        except BaseException as primary:
            self._finish_start(done)
            if self._socket is None:
                raise
            try:
                self.stop()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve both the primary and retirement debt.
                raise BaseExceptionGroup(
                    "listener start and retirement", [primary, cleanup]
                ) from None
            raise
        if self._finish_start(done):
            self.stop()
            raise ServerError("listener stopped during start")

    def start_root_maintenance(
        self,
        clock: Clock,
        *,
        import_owner: ImportOwner | None = None,
        init_owner: InitOwner | None = None,
        tls_owner: TlsInitOwner | None = None,
    ) -> None:
        """SI9 STUCK root-only ownership, never a protected gate capability.

        ``init_owner`` (supplement 1c5aa56b C2) adds only the explicit init verb's closed
        three-descriptor exchange to this same native root listener; it is never READY. The
        import verb is composed only with it (``serve_root_init``); without owners the listener
        answers no verb.
        """
        from trader_safebox.gate.rootsock import (  # noqa: PLC0415 -- Avoid the existing rootsock/server type cycle.
            ROOT_MODE,
            ROOT_SOCKET,
            serve_root,
            serve_root_init,
        )

        if import_owner is not None and type(import_owner) is not ImportOwner:
            raise ServerError("maintenance import owner refused")
        if init_owner is not None and type(init_owner) is not InitOwner:
            raise ServerError("maintenance init owner refused")
        if import_owner is not None and init_owner is None:
            raise ServerError("maintenance import needs the init owner")
        if (
            self._name != ROOT_SOCKET
            or self._mode != ROOT_MODE
            or self._admission.mode != "uid"
            or not Path(self._address).is_absolute()
            or Path(self._address).name != ROOT_SOCKET
            or self._stopping.is_set()
        ):
            raise ServerError("maintenance is root.sock only")
        done = self._begin_start()
        try:
            owner = _MaintenanceRootOwner(self._address)
            self._maintenance_owner = owner
            if init_owner is not None:
                self._handler = serve_root_init(
                    init_owner.handle,
                    clock,
                    importer=None if import_owner is None else import_owner.handle,
                    tls_initializer=None if tls_owner is None else tls_owner.handle,
                )
            else:
                self._handler = serve_root({}, clock)
            self._socket = owner.open()
            self._thread = threading.Thread(
                target=self._accept_loop, name="sbox-maintenance-root", daemon=True
            )
            self._thread.start()
        except BaseException as primary:
            self._finish_start(done)
            try:
                self.stop()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve both the primary and retirement debt.
                raise BaseExceptionGroup(
                    "maintenance start and retirement", [primary, cleanup]
                ) from None
            raise
        if self._finish_start(done):
            self.stop()
            raise ServerError("listener stopped during start")

    def _stop_root_maintenance(self, owner: _MaintenanceRootOwner, deadline: int) -> None:
        # The maintenance pathname and lock remain owned if any worker survives.
        self._stop_threads(deadline)
        owner.close()

    def _accept_loop(self) -> None:
        listener = self._socket
        if listener is None:
            return
        while not self._stopping.is_set():
            try:
                raw, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                if self._stopping.is_set():
                    return
                continue
            if self._admission.mode == "key":
                self._handshake(raw)
                continue
            uid = _peer_uid(raw)
            try:
                lease = self._admission.accept(raw)
            except AdmissionError:
                self.refusals.note(uid)
                continue
            self._spawn(lease)

    def _handshake(self, raw: socket.socket) -> None:
        """PA-2: own each bounded handshake until it transfers or retires its socket."""
        if not self._handshakes.acquire(blocking=False):
            uid = _peer_uid(raw)
            raw.close()
            self.refusals.note(uid)
            return

        def run() -> None:
            lease: AcceptedConnection | None = None
            try:
                try:
                    lease = self._admission.accept(raw)
                except AdmissionError:
                    self.refusals.note(-1)
                    return
                self._spawn(lease)
            finally:
                if lease is None:
                    raw.close()
                self._handshakes.release()
                with self._lock:
                    self._handshake_live.pop(raw, None)

        thread = threading.Thread(target=run, name=f"sbox-hello-{self._name}", daemon=True)
        started = threading.Event()
        with self._lock:
            admitted = not self._stopping.is_set()
            if admitted:
                self._handshake_live[raw] = thread
                self._starting[thread] = started
        if not admitted:
            self._handshakes.release()
            raw.close()
            return
        try:
            thread.start()
        except BaseException as primary:
            if thread.ident is None:
                with self._lock:
                    self._handshake_live.pop(raw, None)
                self._handshakes.release()
                try:
                    raw.close()
                except BaseException as cleanup:  # noqa: BLE001 -- Retain the primary and actual socket cleanup failure.
                    raise BaseExceptionGroup(
                        "handshake start and socket retirement", [primary, cleanup]
                    ) from None
            else:
                with suppress(OSError):
                    raw.shutdown(socket.SHUT_RDWR)  # The started handshake remains registered.
            raise
        finally:
            with self._lock:
                self._starting.pop(thread, None)
            started.set()

    def _spawn(self, lease: AcceptedConnection) -> None:
        thread = threading.Thread(
            target=self._run, args=(lease,), name=f"sbox-conn-{self._name}", daemon=True
        )
        started = threading.Event()
        with self._lock:
            admitted = not self._stopping.is_set()
            if admitted:
                self._live[lease] = thread
                self._starting[thread] = started
        if not admitted:
            lease.close()
            return
        try:
            thread.start()
        except BaseException as primary:
            if thread.ident is None:
                with self._lock:
                    self._live.pop(lease, None)
                try:
                    lease.close()
                except BaseException as cleanup:  # noqa: BLE001 -- Retain the primary and actual lease cleanup failure.
                    raise BaseExceptionGroup(
                        "worker start and lease retirement", [primary, cleanup]
                    ) from None
            else:
                try:
                    lease.shutdown()  # The started worker remains registered until retirement.
                except BaseException as cleanup:  # noqa: BLE001 -- Preserve the partial-start primary and actual wake failure.
                    raise BaseExceptionGroup(
                        "worker start and shutdown", [primary, cleanup]
                    ) from None
            raise
        finally:
            with self._lock:
                self._starting.pop(thread, None)
            started.set()

    def _run(self, lease: AcceptedConnection) -> None:
        try:
            if not self._stopping.is_set() and not lease.stopped:
                self._handler(lease)
        except GateWriteAbortedError:
            pass
        except Exception:  # noqa: BLE001 - a handler failure closes only its own connection
            self._events.record("HANDLER_FAILED", {"socket": self._name})
        finally:
            if not lease.closed:
                lease.close()
            with self._lock:
                self._live.pop(lease, None)

    def _stop_threads(self, deadline: int) -> None:  # noqa: C901, PLR0912, PLR0915 -- Every owned wake and retirement is attempted independently.
        failures: list[BaseException] = []
        if self._listener_close_error is not None:
            failures.append(self._listener_close_error)
        elif self._socket is not None and not self._listener_close_attempted:
            self._listener_close_attempted = True
            try:
                self._socket.close()
            except BaseException as error:  # noqa: BLE001 -- A failed close cannot skip the other owned retirements.
                self._listener_close_error = error
                failures.append(error)
        if self._thread is not None and self._thread.ident is not None:
            try:
                remaining = max(0, deadline - SystemClock().monotonic_ns()) / (1000 * _NS_PER_MS)
                self._thread.join(min(THREAD_JOIN_S, remaining))
            except BaseException as error:  # noqa: BLE001 -- Keep retiring independent owned workers.
                failures.append(error)
        with self._lock:
            live = list(self._live.items())
            handshakes = list(self._handshake_live.items())
            starting = dict(self._starting)
        for lease, _thread in live:
            try:
                lease.shutdown()
            except BaseException as error:  # noqa: BLE001 -- Wake all other workers even when one shutdown fails.
                failures.append(error)
        for raw, _thread in handshakes:
            try:
                with suppress(OSError):
                    # A concurrent handshake may already have closed it.
                    raw.shutdown(socket.SHUT_RDWR)
            except BaseException as error:  # noqa: BLE001 -- Preserve cancellation while attempting the remaining retirements.
                failures.append(error)
        stop_clock = SystemClock()
        for thread in (*[item[1] for item in live], *[item[1] for item in handshakes]):
            try:
                pending = starting.get(thread)
                if pending is not None:
                    remaining = max(0, deadline - stop_clock.monotonic_ns()) / (1000 * _NS_PER_MS)
                    if not pending.wait(min(THREAD_JOIN_S, remaining)):
                        continue
                if thread.ident is not None:
                    remaining = max(0, deadline - stop_clock.monotonic_ns()) / (1000 * _NS_PER_MS)
                    thread.join(min(THREAD_JOIN_S, remaining))
            except BaseException as error:  # noqa: BLE001 -- Do not abandon other owned threads on failure.
                failures.append(error)
        try:
            self.refusals.flush(force=True)
        except BaseException as error:  # noqa: BLE001 -- Keep the refusal flush failure and retirement facts.
            failures.append(error)
        with self._lock:
            unsettled = bool(self._live or self._handshake_live or self._starting)
        if (
            (self._thread is not None and self._thread.is_alive())
            or unsettled
            or any(thread.is_alive() for _lease, thread in live)
            or any(thread.is_alive() for _raw, thread in handshakes)
        ):
            failures.append(ServerError("listener retirement unconfirmed"))
        if len(failures) == 1:
            raise failures[0]
        if failures:
            raise BaseExceptionGroup("listener retirement", failures)

    def _stop_owned(self, deadline: int) -> None:
        owner = getattr(self, "_maintenance_owner", None)
        if isinstance(owner, _MaintenanceRootOwner):
            self._stop_root_maintenance(owner, deadline)
            return
        self._stop_threads(deadline)
        if not self._address.startswith("\0"):
            path = Path(self._address)
            try:
                current = path.stat(follow_symlinks=False)
            except FileNotFoundError:
                return
            if (
                not stat.S_ISSOCK(current.st_mode)
                or (current.st_dev, current.st_ino) != self._bound_path
            ):
                raise ServerError("local listener path replacement retained")
            path.unlink()

    def stop(self) -> None:
        clock = SystemClock()
        deadline = clock.monotonic_ns() + int(THREAD_JOIN_S * 1000) * _NS_PER_MS
        while True:
            with self._lock:
                self._stopping.set()
                starting = self._start_done
                ticket = self._stop_ticket
                owned = ticket is None
                if ticket is None:
                    ticket = _StopTicket()
                    self._stop_ticket = ticket
            if owned:
                break
            remaining = max(0, deadline - clock.monotonic_ns()) / (1000 * _NS_PER_MS)
            if not ticket.done.wait(min(THREAD_JOIN_S, remaining)):
                raise ListenerRetirementError(
                    "listener retirement unconfirmed", [ServerError("listener stop still running")]
                )
            if ticket.error is not None:
                if not ticket.retirement_attempted and clock.monotonic_ns() < deadline:
                    continue
                raise ticket.error
            return
        try:
            if starting is not None:
                remaining = max(0, deadline - clock.monotonic_ns()) / (1000 * _NS_PER_MS)
                if not starting.wait(min(THREAD_JOIN_S, remaining)):
                    raise ServerError("listener retirement unconfirmed")  # noqa: TRY301 -- Record this owner's exact failure before waking waiters.
            ticket.retirement_attempted = True
            self._stop_owned(deadline)
        except BaseException as error:  # noqa: BLE001 -- Retain the original retirement failure, including cancellation.
            retirement = ListenerRetirementError("listener retirement unconfirmed", [error])
            with self._lock:
                ticket.error = retirement
            raise retirement from None
        finally:
            with self._lock:
                self._stop_ticket = None
                ticket.done.set()


def serve_gate(pipeline: GateWrite, clock: Clock) -> ConnectionHandler:
    """sbox.sock: one gate.write frame after another on an admitted core connection."""

    def handle(lease: AcceptedConnection) -> None:
        while True:
            try:
                request = read_write(lease, clock=clock)
            except (FrameError, AdmissionError):
                return
            outcome = pipeline.handle(request, role=lease.role)
            try:
                send_reply(lease, outcome)
            except FrameError:
                return

    return handle
