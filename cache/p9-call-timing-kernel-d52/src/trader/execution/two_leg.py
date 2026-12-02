"""MV23 two-leg coordinator: one approved pair of legs legged in, protected, held and exited.

Owner documents: .cache/mv-design/PLAN.md section 4.7 ("Two-leg primitive", lines 509-530), task
MV23 (lines 1745-1769) and the MV15 keys (line 1427); .cache/p5-design/PLAN.md section 2 step 6
(INV-01), the order machine O9/O16/O17 (lines 684-692), the never-duplicate rules N1-N13 (lines
795-811), "an exception never escapes" (line 453), the failure modes (line 937), Close All step 4
(line 934), E11 (line 1486, H5-03; keys line 1492) and E12 (lines 1516-1517; keys line 1529).

Behaviour (section 4.7, "Execution (MV23)"):
- legging: the thinner venue's leg goes first as a capped IOC (``LegPlan.cap_price``; the smaller
  visible depth inside the cap goes first, leg 0 on a tie). The second leg follows for EXACTLY the
  first leg's KNOWN fill, sent once within ``TwoLegKeys.leg_timeout_ms`` of the first leg's send
  while the pair's TWO_LEG authority holds; the first leg's stop is placed at the same time, so
  protection never costs the window;
- no entry is ever retried (N3, exec.retry.entry_attempts 0): an entry answered NOT_SENT is a
  shortfall; an UNKNOWN entry is queried by its client id every exec.indeterminate.recheck_ms and
  never sent again;
- an UNKNOWN entry's whole sent quantity counts as possibly filled (O9 and H5-03: UNKNOWN keeps the
  whole reservation): the other leg is never unwound below it, the possibly filled quantity gets
  its own reduce-only stop at once (harmless when nothing filled; N5), and the pair is held, with
  the two_leg.unknown_hold_s timer and its alert, until the query answers (O16: adopt and protect
  if filled; O17: a query's NOT_SENT means ABSENT after the acceptance horizon);
- any KNOWN shortfall is unwound at once: role lgu, reduce-only, origin SYSTEM. An unwind, exit or
  cleanup consults no authority, brain or review port: it never waits for a brain (M23-1, M23-4);
- each leg has its own exchange-side stop: reduce-only, origin SYSTEM, on its venue's mark
  (``LegStop.working_type`` MARK_PRICE, protect.working_type), verified by a read of its client id
  (INV-01) within protect.verify_deadline_ms of the leg's first possible fill (C-02). A stop
  answered NOT_SENT or UNKNOWN is placed again inside that deadline (N4, N5); a leg with a KNOWN
  fill still unverified AT the deadline closes both (E12, UNPROTECTED); a verified stop that left
  the book while the position stays starts a new deadline and is placed again at once (A7);
- if either leg stops, is liquidated or ADL'd, or is closed, the other leg closes at once (the
  coupled exit, M23-2): a leg whose observed position is smaller than the coordinator's record was
  reduced outside it;
- divergence |P_L / P_S - 1| >= two_leg.max_divergence (0.01) closes both (P_L the long leg's
  mark, P_S the short leg's);
- if one venue goes UNKNOWN, the pair is HOLDING: nothing is closed because of the hold itself,
  but the CONNECTED leg is still verified, protected again and checked for margin and the coupled
  exit (P5 line 937: protection is still attempted in failure modes). An UNKNOWN venue or an
  unanswered write while LEGGING, HOLDING or EXITING runs the unknown_hold_s timer, and he is
  alerted once per episode (``AlertSink``);
- a margin ratio below two_leg.margin_exit_multiple (2) times the venue's maintenance closes both
  (on a CONNECTED venue, also while held: the healthy leg closes);
- a funding interval or cap change triggers a re-evaluation (``CarryReview``) at the next funding
  time; a refusal closes both;
- once both legs are flat, every stop the pair may have resting is cancelled by its client id
  (purpose CLEANUP, journaled first; Close All step 4), and only then is the pair DONE: no stale
  reduce-only stop is left to cut a later position on the same instrument.

Retries (N1-N4, N13): one write per DispatchKey, never resent. A reduce-only close, a stop or a
cancel gets at most exec.retry.reduce_only_attempts further attempts (client-id attempts 0..3,
the range Recon's N13 recomputes), each only after the previous one is answered, its
exec.retry.backoff_ms has passed and a query of its client id. A write kind out of attempts alerts
once (ATTEMPTS) and is left to him.

Identities (C-01/AMEND4, trader_domain.exec_ids): each leg carries its approved TradeIntent's id
(``LegPlan.intent_id``, P4 R2 trade_intent_id, which has the leg in its key). The entry's key is
DispatchKey(intent_id, PRIMARY, 0, 0) and its client id client_id(key, ent, book, segment, 0):
exactly the key ExecEngine.submit builds and the client id exec_plan.plan_dispatch mints from it
(revision 0, a first decision), so a LegVenue over ExecEngine.submit puts the journaled id on the
wire. Every SYSTEM write's key is (intent_id, purpose, attempt, slice) with client id
client_id(key, role, book, segment, attempt), as P5 protection.py and Recon N13 mint them; and
ExecEngine.submit_system sends a request's own dispatch_key and client_id. Stops are
(PROTECT_STOP, stp, slice 0), shortfall unwinds (EXCESS_CLOSE, lgu, slice 3), exits (EMERGENCY,
lgu, slice 3; the EMERGENCY slices 0-2 are emg, bkp and brc) and cleanups (CLEANUP, the stop's
own client id, slice = the stop's attempt). An answer naming another client id, or more than the
write's quantity, is never adopted: the write counts as UNKNOWN and he is alerted (BINDING).

Ports: every call carries a monotonic ``deadline_ns`` (now + exec.report_wait_ms; the second leg's
entry no later than its window) and is raced against the injected ``Waiter`` (the bus Timers); a
call that raises or outlives its deadline is an UNKNOWN answer (a read: UNKNOWN health, no depth,
no verdict), never an escape (P5 line 453). If one pair's pass still fails (its journal), it ends
with ``PairReport.fault`` and one FAULT alert; the other pairs go on. A simulated crash is a
BaseException in the tests and is never swallowed.

Restart replay: every step is written to the ``PairJournal`` BEFORE its venue write ("sent") and
its answer after ("result"). ``restore`` reads the journal once, leaves DONE pairs unfolded (they
are folded only if asked for again), refuses a malformed pair alone (FAULT alert) and continues
every other pair concurrently, each under its own lock: unanswered writes are queried by client
id, never sent again. ``open`` requires ``restore`` first and judges a duplicate trade_ref in
memory. After a restart the second-leg window is judged on the UTC time of the first leg's send.

Books: SIMULATION, PAPER and LIVE (the book letter is in every client id); BACKTEST is refused.

Ports (narrow, so that a VenueBundle of MV21 can satisfy them later; wiring into the registry and
trader.sys.service is deferred to MV21/E17):
- ``LegVenue`` per VenueId: the leg's entry goes through the venue's ExecEngine.submit under the
  pair's TWO_LEG approval (RiskGate, LiveGate), the reduce-only closes, stops and cancels through
  ExecEngine.submit_system (origin SYSTEM), the reads through the recon reads. The method names
  are not the VENUE_WRITES names: only trader.execution.dispatch calls those (EXC-6);
- ``PairJournal``: the existing audit facility (trader.store.audit_db.AuditLog.append under an
  AuditContext of the composition, and AuditLog.rows_with_prefix) carries the rows; no migration;
- ``PairAuthority``: the pair's TWO_LEG authority, checked before EVERY entry send ("nothing
  trades without the brains" holds for both legs, readme :151) and never before an unwind, exit
  or cleanup;
- ``CarryReview``: the risk re-check on new funding terms; ``AlertSink``; ``Waiter`` (the injected
  Timers: the waits between queries and retries, and every port call's deadline).

The coordinator does no risk arithmetic, no sizing and no HTTP; it never raises a quantity: the
second leg is the first leg's fill, and every close is reduce-only.
"""

import asyncio
import contextlib
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from trader_domain.clock import Clock
from trader_domain.exchange_models import Side, WorkingType
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId, venue_of

JOURNAL_PREFIX: Final = "two_leg."
"""The audit action prefix of every row (``two_leg.<trade_ref>.<kind>``)."""
NS_PER_MS: Final = 1_000_000
NS_PER_S: Final = 1_000_000_000
LEG_COUNT: Final = 2
MAX_ATTEMPT: Final = 99
"""The two decimal digits of the client id's attempt (AMEND4)."""
TWO_LEG_SLICE: Final = 3
"""The key slice of the lgu writes (EMERGENCY slices 0-2 are emg, bkp and brc)."""
_TRADE_REF: Final = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PLAIN: Final = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
"""A journaled quantity or price: unsigned (every one the coordinator writes is >= 0)."""
_ZERO: Final = Decimal(0)
_BOOK_LETTERS: Final = MappingProxyType(
    {
        RiskBook.SIMULATION: BookLetter.SIMULATION,
        RiskBook.PAPER: BookLetter.PAPER,
        RiskBook.LIVE: BookLetter.LIVE,
    }
)


class TwoLegError(ValueError):
    """A refused input, binding or journal row (fail closed; nothing is sent after it)."""


class WriteKind(StrEnum):
    """The writes of a pair: purpose, client-id role and key slice of each (CANCEL: CLEANUP, the
    stop's own client id, slice = the stop's attempt)."""

    ENTRY = "ENTRY"
    STOP = "STOP"
    UNWIND = "UNWIND"
    EXIT = "EXIT"
    CANCEL = "CANCEL"


_KEYS: Final = MappingProxyType(
    {
        WriteKind.ENTRY: (DispatchPurpose.PRIMARY, ClientIdRole.ENT, 0),
        WriteKind.STOP: (DispatchPurpose.PROTECT_STOP, ClientIdRole.STP, 0),
        WriteKind.UNWIND: (DispatchPurpose.EXCESS_CLOSE, ClientIdRole.LGU, TWO_LEG_SLICE),
        WriteKind.EXIT: (DispatchPurpose.EMERGENCY, ClientIdRole.LGU, TWO_LEG_SLICE),
    }
)
_REDUCING: Final = (WriteKind.UNWIND, WriteKind.EXIT)
_FILLING: Final = (WriteKind.ENTRY, WriteKind.UNWIND, WriteKind.EXIT)
"""The writes whose answer carries a fill (a stop's or a cancel's does not)."""


class LegState(StrEnum):
    """One leg's lifecycle (section 4.7), derived from its journaled writes."""

    PENDING = "PENDING"
    """No entry was sent yet."""
    SENT = "SENT"
    """Its entry is out and its fill is not known yet (it is queried, never resent)."""
    OPEN = "OPEN"
    """Filled; its exchange-side stop is not verified yet."""
    PROTECTED = "PROTECTED"
    """Filled, and its stop is verified on the exchange (INV-01)."""
    CLOSING = "CLOSING"
    """A reduce-only SYSTEM close (role lgu) is due or out."""
    CLOSED = "CLOSED"
    """Flat again after a fill."""
    FLAT = "FLAT"
    """Never filled: nothing to close."""


class PairPhase(StrEnum):
    """Where the pair stands."""

    LEGGING = "LEGGING"
    OPEN = "OPEN"
    HOLDING = "HOLDING"
    EXITING = "EXITING"
    DONE = "DONE"


class ExitReason(StrEnum):
    """Why a pair left (or never reached) OPEN."""

    REFUSED = "REFUSED"
    """Nothing was sent: the authority or a depth reading was missing."""
    NO_FILL = "NO_FILL"
    SHORTFALL = "SHORTFALL"
    COUPLED = "COUPLED"
    DIVERGENCE = "DIVERGENCE"
    MARGIN = "MARGIN"
    UNPROTECTED = "UNPROTECTED"
    FUNDING = "FUNDING"


class LegOutcome(StrEnum):
    """One write's answer: KNOWN (the venue answered; for an entry or a close the fill is known,
    for a stop it was accepted, for a cancel the stop no longer rests), UNKNOWN (it may have
    reached the venue: query it, never send it again) or NOT_SENT (definitively not executed:
    refused before it left, or, as the answer to a query, ABSENT under O17 after the acceptance
    horizon). Only a reduce-only close, a stop or a cancel may be decided again (N4)."""

    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"
    NOT_SENT = "NOT_SENT"


class VenueHealth(StrEnum):
    CONNECTED = "CONNECTED"
    UNKNOWN = "UNKNOWN"


class AlertCode(StrEnum):
    UNKNOWN_HOLD = "TWO_LEG_UNKNOWN_HOLD"
    """A venue or a write stayed UNKNOWN for two_leg.unknown_hold_s (once per episode)."""
    ATTEMPTS = "TWO_LEG_ATTEMPTS"
    """A write kind of one leg ran out of exec.retry.reduce_only_attempts (N4)."""
    BINDING = "TWO_LEG_BINDING"
    """A venue answered another client id or more than the write's quantity (counted UNKNOWN)."""
    FAULT = "TWO_LEG_FAULT"
    """A pass of the pair ended on an exception, or its journal was refused at restore."""


def _decimal(value: object, name: str, *, positive: bool = True) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise TwoLegError(f"{name} must be a finite Decimal")
    if value < 0 or (positive and value == 0):
        raise TwoLegError(f"{name} out of range")
    return value


def _count(value: object, name: str) -> int:
    if type(value) is not int or value <= 0:
        raise TwoLegError(f"{name} must be a positive integer")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class TwoLegKeys:
    """The class H keys of section 4.7 the coordinator reads (MV15 registers them, MV PLAN line
    1427; AI reach NEVER). two_leg.max_leverage and two_leg.min_liq_distance are risk inputs of
    MV15, not of the coordinator. Proposed defaults, not financial advice, to be calibrated."""

    leg_timeout_ms: int = 2_000
    max_divergence: Decimal = Decimal("0.01")
    unknown_hold_s: int = 900
    margin_exit_multiple: Decimal = Decimal(2)

    def __post_init__(self) -> None:
        for name in ("leg_timeout_ms", "unknown_hold_s"):
            _count(getattr(self, name), name)
        if _decimal(self.max_divergence, "max_divergence") >= 1:
            raise TwoLegError("max_divergence out of range")
        _decimal(self.margin_exit_multiple, "margin_exit_multiple")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecKeys:
    """The P5 keys the coordinator obeys (class H, AI NEVER; P5 PLAN E11 line 1492 and E12 line
    1529): protect.verify_deadline_ms (C-02: a leg's stop verified within it of its first
    fill, else both close), exec.retry.reduce_only_attempts and exec.retry.backoff_ms (N4: the
    further attempts of a close, stop or cancel and the wait before each),
    exec.indeterminate.recheck_ms (the query cadence of an UNKNOWN entry), exec.report_wait_ms
    (the bound of one port call) and exec.retry.entry_attempts, which must stay 0 (N3)."""

    verify_deadline_ms: int = 10_000
    reduce_only_attempts: int = 3
    backoff_ms: tuple[int, ...] = (200, 400, 800)
    recheck_ms: int = 1_000
    report_wait_ms: int = 8_000
    entry_attempts: int = 0

    def __post_init__(self) -> None:
        for name in ("verify_deadline_ms", "reduce_only_attempts", "recheck_ms", "report_wait_ms"):
            _count(getattr(self, name), name)
        if type(self.entry_attempts) is not int or self.entry_attempts != 0:
            raise TwoLegError("N3: exec.retry.entry_attempts must be 0")
        if self.reduce_only_attempts > MAX_ATTEMPT:
            raise TwoLegError("attempts beyond the client id's two digits")
        backoff: object = self.backoff_ms
        if (
            not isinstance(backoff, tuple)
            or len(backoff) < self.reduce_only_attempts
            or any(type(delay) is not int or delay < 0 for delay in backoff)
        ):
            raise TwoLegError("backoff_ms must give a delay to every further attempt")


@dataclass(frozen=True, slots=True)
class FundingTerms:
    """A leg's funding schedule as its venue states it: interval and cap."""

    interval_s: int
    cap: Decimal

    def __post_init__(self) -> None:
        _count(self.interval_s, "interval_s")
        _decimal(self.cap, "cap")


@dataclass(frozen=True, slots=True, kw_only=True)
class LegPlan:
    """One approved leg: its approved TradeIntent's ``ti_`` id (P4 R2; ExecEngine.submit keys the
    entry by it), instrument, side, quantity in COIN (the venue converts to its unit), the E14 cap
    of its capped IOC and its exchange-side stop trigger on the venue's mark (on the loss side,
    short of liquidation: INV-02, decided by the approval)."""

    intent_id: str
    instrument: InstrumentKey
    side: Side
    quantity: Decimal
    cap_price: Decimal
    stop_price: Decimal

    def __post_init__(self) -> None:
        try:
            DispatchKey(self.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        except (TypeError, ValueError):
            raise TwoLegError("intent_id must be a ti_ intent id") from None
        if type(self.instrument) is not InstrumentKey:
            raise TwoLegError("instrument must be an InstrumentKey")
        if type(self.side) is not Side or self.side not in {Side.BUY, Side.SELL}:
            raise TwoLegError("side must be BUY or SELL")
        _decimal(self.quantity, "quantity")
        cap = _decimal(self.cap_price, "cap_price")
        stop = _decimal(self.stop_price, "stop_price")
        if (stop >= cap) if self.side is Side.BUY else (stop <= cap):
            raise TwoLegError("stop_price must be on the loss side of the entry")

    @property
    def venue(self) -> VenueId:
        return venue_of(self.instrument.segment)

    @property
    def closing_side(self) -> Side:
        return Side.SELL if self.side is Side.BUY else Side.BUY


@dataclass(frozen=True, slots=True, kw_only=True)
class PairPlan:
    """An approved pair (MV15's TwoLegIntent with its verdict): one trade_ref, two legs, one
    long and one short of the same coin quantity, on one venue (SL-C2) or two (SL-C7)."""

    trade_ref: str
    book: RiskBook
    legs: tuple[LegPlan, LegPlan]

    def __post_init__(self) -> None:
        if type(self.trade_ref) is not str or _TRADE_REF.fullmatch(self.trade_ref) is None:
            raise TwoLegError("trade_ref must be 1-64 of A-Z a-z 0-9 _ -")
        if type(self.book) is not RiskBook or self.book not in _BOOK_LETTERS:
            raise TwoLegError("book must be SIMULATION, PAPER or LIVE")
        legs: object = self.legs
        if (
            not isinstance(legs, tuple)
            or len(legs) != LEG_COUNT
            or any(type(leg) is not LegPlan for leg in legs)
        ):
            raise TwoLegError("legs must be two LegPlan")
        first, second = self.legs
        if first.side is second.side or first.quantity != second.quantity:
            raise TwoLegError("one long and one short leg of the same quantity required")
        if first.instrument == second.instrument:
            raise TwoLegError("two different instruments required")
        if first.intent_id == second.intent_id:
            raise TwoLegError("each leg has its own intent id")


@dataclass(frozen=True, slots=True, kw_only=True)
class LegOrder:
    """One entry or close the coordinator asks of a leg's venue.

    An ENTRY is a capped IOC of origin AI under the pair's TWO_LEG approval (``cap_price`` set);
    an UNWIND or EXIT is a reduce-only close of origin SYSTEM, role lgu, never capped (E14).
    ``key`` and ``client_id`` are what the venue must put on the wire.
    """

    trade_ref: str
    leg: int
    kind: WriteKind
    book: RiskBook
    instrument: InstrumentKey
    side: Side
    quantity: Decimal
    key: DispatchKey
    role: ClientIdRole
    client_id: str
    origin: GateOrigin
    reduce_only: bool
    cap_price: Decimal | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LegStop:
    """A leg's exchange-side stop: reduce-only, origin SYSTEM, triggered on the venue's mark
    (``working_type`` MARK_PRICE: protect.working_type; the adapter maps it to the venue's own
    trigger type)."""

    trade_ref: str
    leg: int
    book: RiskBook
    instrument: InstrumentKey
    side: Side
    quantity: Decimal
    trigger_price: Decimal
    working_type: WorkingType
    key: DispatchKey
    client_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LegCancel:
    """The cancel of one of a leg's stops by its client id (purpose CLEANUP, origin SYSTEM; Close
    All step 4). ``key`` is the cancel's own DispatchKey, ``stop_key`` the stop's."""

    trade_ref: str
    leg: int
    book: RiskBook
    instrument: InstrumentKey
    key: DispatchKey
    stop_key: DispatchKey
    client_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LegFill:
    """A venue's answer to one write: its outcome and, when KNOWN, the filled coin quantity and
    the average price (a stop's or a cancel's answer fills nothing)."""

    client_id: str
    outcome: LegOutcome
    filled: Decimal = _ZERO
    price: Decimal | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class LegView:
    """One read of a leg's venue: exchange-verified facts only, None where unknown.

    ``position`` is the signed coin size of the leg's instrument, ``margin_ratio`` the margin
    balance over the maintenance margin that covers the leg, ``stop_live`` whether the leg's
    current stop (by client id) rests on the exchange, ``funding`` and ``next_funding_utc_ns``
    the venue's current funding terms and next funding time.
    """

    health: VenueHealth
    position: Decimal | None = None
    mark: Decimal | None = None
    margin_ratio: Decimal | None = None
    stop_live: bool | None = None
    funding: FundingTerms | None = None
    next_funding_utc_ns: int | None = None


class LegVenue(Protocol):
    """The narrow per-venue port of the coordinator (a VenueBundle of MV21 satisfies it). Every
    call answers by ``deadline_ns`` (the injected monotonic clock); the coordinator also bounds
    it, and reads a raise or a late answer as UNKNOWN."""

    async def depth(self, leg: LegPlan, *, deadline_ns: int) -> Decimal | None:
        """The visible coin quantity on the leg's entry side inside its cap; None if unknown."""
        ...

    async def enter(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        """One capped IOC entry, through ExecEngine.submit under the pair's approval, keyed by
        ``order.key`` (DispatchKey(intent_id, PRIMARY, 0, 0)) with ``order.client_id``."""
        ...

    async def reduce(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        """One reduce-only SYSTEM close (role lgu), through ExecEngine.submit_system."""
        ...

    async def protect(self, stop: LegStop, *, deadline_ns: int) -> LegFill:
        """Place the leg's exchange-side stop (KNOWN: accepted by the venue)."""
        ...

    async def cancel(self, cancel: LegCancel, *, deadline_ns: int) -> LegFill:
        """Cancel one stop by its client id (purpose CLEANUP, through ExecEngine.submit_system).
        KNOWN: the stop no longer rests (cancelled, or absent, or already triggered)."""
        ...

    async def resolve(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        """Query one earlier write by its client id; never sends it again. NOT_SENT is O17's
        ABSENT: answered only after the write's acceptance horizon with every O17 read clean;
        until then an unfound write is UNKNOWN."""
        ...

    async def observe(self, leg: LegPlan, stop: LegStop | None, *, deadline_ns: int) -> LegView:
        """Read the leg's position, mark, margin, stop (by client id) and funding terms."""
        ...


class PairJournal(Protocol):
    """The audit rows of the pairs (AuditLog.append / AuditLog.rows_with_prefix)."""

    def append(self, action: str, payload: Mapping[str, object]) -> None: ...

    def rows_with_prefix(self, prefix: str) -> tuple[tuple[str, Mapping[str, object]], ...]: ...


class PairAuthority(Protocol):
    def valid(self, trade_ref: str, now_utc_ns: int) -> bool:
        """The pair's TWO_LEG authority still covers both legs (checked before every entry)."""
        ...


class CarryReview(Protocol):
    async def review(self, trade_ref: str, terms: tuple[FundingTerms, FundingTerms]) -> bool | None:
        """Keep the carry on the new terms (True), close it (False) or not answered yet (None)."""
        ...


class AlertSink(Protocol):
    def alert(self, trade_ref: str, code: AlertCode) -> None: ...


class Waiter(Protocol):
    async def until(self, mono_ns: int) -> None:
        """Return at or after ``mono_ns`` on the injected monotonic clock (the bus Timers)."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class LegReport:
    leg: int
    instrument: InstrumentKey
    side: Side
    state: LegState
    filled: Decimal
    unwound: Decimal
    open: Decimal
    exposure: Decimal
    """The KNOWN open quantity plus the whole sent quantity of every unanswered entry."""
    stop_verified: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class PairReport:
    trade_ref: str
    book: RiskBook
    phase: PairPhase
    first: int | None
    reason: ExitReason | None
    legs: tuple[LegReport, ...]
    alerted: bool
    fault: str | None = None


def leg_client_id(plan: PairPlan, leg: int, kind: WriteKind, attempt: int) -> str:
    """The deterministic client id of one entry, stop or close (C-01/AMEND4)."""
    return _identity(plan, leg, kind, attempt)[0]


def leg_dispatch_key(plan: PairPlan, leg: int, kind: WriteKind, attempt: int) -> DispatchKey:
    """The DispatchKey of one entry, stop or close (an entry is attempt 0 only: N3)."""
    return _identity(plan, leg, kind, attempt)[1]


def cleanup_key(plan: PairPlan, leg: int, stop_attempt: int, attempt: int) -> DispatchKey:
    """The DispatchKey of a cancel of the leg's stop ``stop_attempt`` (CLEANUP, slice = it)."""
    if type(plan) is not PairPlan or leg not in {0, 1} or type(leg) is not int:
        raise TwoLegError("cleanup_key binding refused")
    for value in (stop_attempt, attempt):
        if type(value) is not int or not 0 <= value <= MAX_ATTEMPT:
            raise TwoLegError("attempt out of range")
    return DispatchKey(plan.legs[leg].intent_id, DispatchPurpose.CLEANUP, attempt, stop_attempt)


def _identity(
    plan: PairPlan, leg: int, kind: WriteKind, attempt: int
) -> tuple[str, DispatchKey, ClientIdRole]:
    if type(plan) is not PairPlan or leg not in {0, 1} or type(leg) is not int:
        raise TwoLegError("identity binding refused")
    if type(attempt) is not int or not 0 <= attempt <= MAX_ATTEMPT:
        raise TwoLegError("attempt out of range")
    if kind is WriteKind.ENTRY and attempt != 0:
        raise TwoLegError("N3: an entry has attempt 0 only")
    if kind not in _KEYS:
        raise TwoLegError("a cancel carries its stop's client id")
    purpose, role, key_slice = _KEYS[kind]
    key = DispatchKey(plan.legs[leg].intent_id, purpose, attempt, key_slice)
    segment = plan.legs[leg].instrument.segment
    # The revision is the attempt, as P5 protection.py and Recon N13 mint system writes; for the
    # entry (attempt 0) it is ExecEngine's revision 0 of a first decision.
    return client_id(key, role, _BOOK_LETTERS[plan.book], segment, attempt), key, role


def _valid_result(kind: WriteKind, quantity: Decimal, outcome: LegOutcome, filled: Decimal) -> bool:
    """The invariants of every adopted answer, live or replayed: a fill is never negative or
    above the write's quantity, a stop or a cancel fills nothing, and only a KNOWN answer fills."""
    if filled < 0 or filled > quantity:
        return False
    if kind in {WriteKind.STOP, WriteKind.CANCEL} and filled != 0:
        return False
    return outcome is LegOutcome.KNOWN or filled == 0


@dataclass(slots=True)
class _Write:
    kind: WriteKind
    attempt: int
    quantity: Decimal
    client_id: str
    sent_utc_ns: int
    sent_mono_ns: int | None
    target: int | None = None
    """A CANCEL's stop attempt; None for every other kind."""
    outcome: LegOutcome | None = None
    filled: Decimal = _ZERO

    @property
    def unresolved(self) -> bool:
        return self.outcome is None or self.outcome is LegOutcome.UNKNOWN


@dataclass(slots=True)
class _Leg:
    plan: LegPlan
    writes: list[_Write] = field(default_factory=list[_Write])
    external: Decimal = _ZERO
    stop_verified: bool = False
    protect_due_utc_ns: int | None = None
    terms: FundingTerms | None = None

    def of(self, kind: WriteKind) -> list[_Write]:
        return [write for write in self.writes if write.kind is kind]

    def last(self, kind: WriteKind) -> _Write | None:
        rows = self.of(kind)
        return rows[-1] if rows else None

    def find(self, kind: WriteKind, attempt: int, target: int | None) -> _Write | None:
        return next(
            (
                write
                for write in self.writes
                if (write.kind, write.attempt, write.target) == (kind, attempt, target)
            ),
            None,
        )

    def cancels(self, stop_attempt: int) -> list[_Write]:
        return [row for row in self.of(WriteKind.CANCEL) if row.target == stop_attempt]

    def filled(self, *kinds: WriteKind) -> Decimal:
        return sum((write.filled for write in self.writes if write.kind in kinds), _ZERO)

    @property
    def entered(self) -> Decimal:
        return self.filled(WriteKind.ENTRY)

    @property
    def open(self) -> Decimal:
        """The KNOWN open quantity."""
        return max(self.entered - self.filled(*_REDUCING) - self.external, _ZERO)

    @property
    def possible(self) -> Decimal:
        """Everything the leg may hold: an unanswered entry's whole sent quantity counts as
        filled (O9, H5-03) until its query answers."""
        unknown = sum((row.quantity for row in self.of(WriteKind.ENTRY) if row.unresolved), _ZERO)
        return max(self.entered + unknown - self.filled(*_REDUCING) - self.external, _ZERO)

    def pending(self, *kinds: WriteKind) -> bool:
        return any(write.unresolved for write in self.writes if write.kind in kinds)

    @property
    def stop(self) -> _Write | None:
        return self.last(WriteKind.STOP)

    def resting(self) -> list[_Write]:
        """The stops that may still rest: placed (or unanswered) and not yet cancelled."""
        found: list[_Write] = []
        for stop in self.of(WriteKind.STOP):
            if stop.outcome is LegOutcome.NOT_SENT:
                continue
            cancels = self.cancels(stop.attempt)
            if not cancels or cancels[-1].outcome is not LegOutcome.KNOWN:
                found.append(stop)
        return found

    def needs(self) -> bool:
        """Anything left on this leg: a possible fill, an unanswered fill or a resting stop."""
        return self.possible > 0 or self.pending(*_FILLING) or bool(self.resting())


@dataclass(slots=True)
class _Pair:
    plan: PairPlan
    legs: tuple[_Leg, _Leg]
    first: int | None
    phase: PairPhase = PairPhase.LEGGING
    reason: ExitReason | None = None
    hold_since_utc_ns: int | None = None
    alerted: bool = False
    review_due_utc_ns: int | None = None
    exhausted: set[tuple[int, WriteKind]] = field(default_factory=set[tuple[int, WriteKind]])
    binding_alerted: bool = False
    fault: str | None = None
    fault_alerted: bool = False

    @property
    def lead(self) -> int:
        if self.first is None:
            raise TwoLegError("the pair has no first leg")
        return self.first


async def _together[T](steps: Sequence[Awaitable[T]]) -> list[T]:
    """Run ``steps`` concurrently and wait for every one of them (no step keeps running on the
    pair after this returns); then re-raise the first failure (a crash is never swallowed)."""
    results = await asyncio.gather(*steps, return_exceptions=True)
    values: list[T] = []
    for result in results:
        if isinstance(result, BaseException):
            raise result
        values.append(result)
    return values


class TwoLegCoordinator:
    """Legs one approved pair in, protects, watches and exits it (section 4.7, task MV23).

    ``restore`` (first, once) replays the journal after a start and continues every pair that is
    not DONE; ``open`` legs a new pair in (and verifies its stops); ``poll`` runs one pass of the
    legging, the watch (coupled, margin, divergence, protection, funding, UNKNOWN hold) or the
    exit. One pair's calls are serialized under its lock; nothing here sleeps on the host clock.
    """

    def __init__(  # noqa: PLR0913 - every port is an explicit composition input
        self,
        *,
        venues: Mapping[VenueId, LegVenue],
        journal: PairJournal,
        clock: Clock,
        waiter: Waiter,
        authority: PairAuthority,
        review: CarryReview,
        alerts: AlertSink,
        keys: TwoLegKeys | None = None,
        exec_keys: ExecKeys | None = None,
    ) -> None:
        bound: object = venues
        if not isinstance(bound, Mapping) or any(type(venue) is not VenueId for venue in bound):
            raise TwoLegError("venues must map VenueId to LegVenue")
        self._venues = MappingProxyType(dict(venues))
        self._journal, self._clock, self._waiter = journal, clock, waiter
        self._authority, self._review, self._alerts = authority, review, alerts
        self._keys = keys if keys is not None else TwoLegKeys()
        self._exec = exec_keys if exec_keys is not None else ExecKeys()
        if type(self._keys) is not TwoLegKeys or type(self._exec) is not ExecKeys:
            raise TwoLegError("keys must be TwoLegKeys and ExecKeys")
        self._pairs: dict[str, _Pair] = {}
        self._done: set[str] = set()
        self._refused: set[str] = set()
        self._restored = False
        self._locks: dict[str, asyncio.Lock] = {}

    # -- public -------------------------------------------------------------------------------

    @property
    def refused(self) -> frozenset[str]:
        """The trade_refs whose journal ``restore`` refused (each was alerted FAULT)."""
        return frozenset(self._refused)

    async def open(self, plan: PairPlan) -> PairReport:
        """Leg a new pair in. A trade_ref that is already known is a duplicate: nothing is sent
        again and its current report is returned. ``restore`` must have run first."""
        if type(plan) is not PairPlan:
            raise TwoLegError("plan must be a PairPlan")
        for leg in plan.legs:
            self._venue(leg)
        if not self._restored:
            raise TwoLegError("TWO_LEG_RESTORE_FIRST")
        async with self._lock(plan.trade_ref):
            if plan.trade_ref in self._refused:
                raise TwoLegError("TWO_LEG_JOURNAL_REFUSED")
            known = self._known(plan.trade_ref)
            if known is not None:
                return self._report(known)
            pair = _Pair(plan, (_Leg(plan.legs[0]), _Leg(plan.legs[1])), None)
            self._pairs[plan.trade_ref] = pair
            await self._guarded(pair, self._start(pair))
            return self._report(pair)

    async def poll(self, trade_ref: str) -> PairReport:
        """One pass over a known pair (legging, watch or exit)."""
        async with self._lock(trade_ref):
            pair = self._known(trade_ref)
            if pair is None:
                raise TwoLegError("unknown trade_ref")
            await self._guarded(pair, self._advance(pair))
            return self._report(pair)

    async def restore(self) -> tuple[PairReport, ...]:
        """Start replay: ONE read of the journal; DONE pairs stay unfolded; a malformed pair is
        refused alone (FAULT alert); every other pair continues concurrently under its own lock
        (unanswered writes are queried by client id, never sent again)."""
        groups: dict[str, list[tuple[str, Mapping[str, object]]]] = {}
        for action, payload in self._journal.rows_with_prefix(JOURNAL_PREFIX):
            trade_ref = _ref_of(action)
            if trade_ref is None:
                self._alert(JOURNAL_PREFIX.rstrip("."), AlertCode.FAULT)
                continue
            groups.setdefault(trade_ref, []).append((action, payload))
        live: list[_Pair] = []
        for trade_ref, rows in groups.items():
            if trade_ref in self._pairs or trade_ref in self._done or trade_ref in self._refused:
                continue
            if _finished(rows):
                self._done.add(trade_ref)
                continue
            try:
                pair = _replay(trade_ref, rows)
            except TwoLegError:
                self._refused.add(trade_ref)
                self._alert(trade_ref, AlertCode.FAULT)
                continue
            self._pairs[trade_ref] = pair
            live.append(pair)
        self._restored = True
        await _together([self._restart(pair) for pair in live])
        return tuple(self._report(pair) for pair in live)

    def report(self, trade_ref: str) -> PairReport:
        pair = self._known(trade_ref)
        if pair is None:
            raise TwoLegError("unknown trade_ref")
        return self._report(pair)

    # -- the steps ----------------------------------------------------------------------------

    async def _restart(self, pair: _Pair) -> None:
        async with self._lock(pair.plan.trade_ref):
            await self._guarded(pair, self._advance(pair))

    async def _guarded(self, pair: _Pair, step: Awaitable[None]) -> None:
        """One pass of one pair: a failure ends this pass of this pair only (P5 line 453)."""
        pair.fault = None
        try:
            await step
        except Exception as error:  # noqa: BLE001 - one pair's fault never escapes or stops others
            pair.fault = str(error) if isinstance(error, TwoLegError) else type(error).__name__
            if not pair.fault_alerted:
                pair.fault_alerted = True
                self._alert(pair.plan.trade_ref, AlertCode.FAULT)

    async def _start(self, pair: _Pair) -> None:
        plan = pair.plan
        pair.first = await self._thinner(plan) if self._authorized(plan.trade_ref) else None
        self._append(
            pair,
            "open",
            {"book": plan.book.value, "first": pair.first, "legs": _plan_payload(plan)},
        )
        await self._advance(pair)

    async def _advance(self, pair: _Pair) -> None:
        if pair.phase is PairPhase.LEGGING:
            await self._legging(pair)
        if pair.phase in {PairPhase.OPEN, PairPhase.HOLDING}:
            await self._watch(pair)
        if pair.phase is PairPhase.EXITING:
            await self._exit(pair)

    async def _thinner(self, plan: PairPlan) -> int | None:
        """The leg whose venue shows the smaller visible depth inside its cap goes first (leg 0
        on a tie); None (nothing is sent) when a depth is unknown. Both venues are read at once."""
        depths = await _together([self._depth(leg) for leg in plan.legs])
        first, second = depths
        if first is None or second is None:
            return None
        return 1 if second < first else 0

    async def _depth(self, leg: LegPlan) -> Decimal | None:
        venue = self._venue(leg)
        depth = await self._bounded(
            lambda deadline: venue.depth(leg, deadline_ns=deadline), self._deadline()
        )
        if type(depth) is not Decimal or not depth.is_finite() or depth < 0:
            return None
        return depth

    async def _legging(self, pair: _Pair) -> None:
        if pair.first is None:
            self._set_phase(pair, PairPhase.DONE, ExitReason.REFUSED)
            return
        lead_index, follow_index = pair.first, 1 - pair.first
        lead, follow = pair.legs[lead_index], pair.legs[follow_index]
        await self._query_both(pair, *_FILLING)
        if not lead.of(WriteKind.ENTRY):
            if not self._authorized(pair.plan.trade_ref):
                self._set_phase(pair, PairPhase.DONE, ExitReason.REFUSED)
                return
            await self._send(
                pair, lead_index, WriteKind.ENTRY, lead.plan.quantity, 0, self._deadline()
            )
            await self._resolve_entry(pair, lead_index)
        if (
            not lead.pending(WriteKind.ENTRY)
            and lead.entered > 0
            and not follow.of(WriteKind.ENTRY)
        ):
            # The lead's stop (sized to its confirmed fill, O5) and the second leg go together:
            # protecting the first leg never costs the second leg's window.
            await _together([self._protect(pair, lead_index), self._second_leg(pair, follow_index)])
        await _together([self._protect(pair, index) for index in range(LEG_COUNT)])
        await self._balance(pair)
        if any(leg.pending(*_FILLING) for leg in pair.legs):
            await self._guard_legging(pair)
            return
        self._after_legging(pair)

    async def _second_leg(self, pair: _Pair, follow_index: int) -> None:
        """The second leg for EXACTLY the first leg's KNOWN fill (M23-3), sent once (N3) within
        the window while the TWO_LEG authority holds; an UNKNOWN answer is queried until the
        window closes (and after it, by the hold)."""
        lead = pair.legs[pair.lead]
        end = self._window_end(pair)
        if self._expired(pair) or not self._authorized(pair.plan.trade_ref):
            return
        await self._send(pair, follow_index, WriteKind.ENTRY, lead.entered, 0, self._deadline(end))
        await self._resolve_entry(pair, follow_index)

    async def _resolve_entry(self, pair: _Pair, index: int) -> None:
        """Query an unanswered entry every exec.indeterminate.recheck_ms until it is known or the
        second-leg window closes (never a resend)."""
        leg = pair.legs[index]
        while leg.pending(WriteKind.ENTRY) and not self._expired(pair):
            await self._waiter.until(self._clock.monotonic_ns() + self._exec.recheck_ms * NS_PER_MS)
            await self._query(pair, index, WriteKind.ENTRY)

    async def _guard_legging(self, pair: _Pair) -> None:
        """LEGGING with an unanswered write: every CONNECTED leg with a possible fill stays under
        its verified stop (INV-01; a leg with a KNOWN fill unverified at its deadline closes both)
        and the unknown_hold_s timer runs; nothing is unwound on the strength of an UNKNOWN."""
        views = await self._observe(pair)
        if not await self._protected(pair, views):
            self._start_exit(pair, ExitReason.UNPROTECTED)
            return
        self._hold(pair, blocked=True)

    def _after_legging(self, pair: _Pair) -> None:
        lead, follow = pair.legs[pair.lead], pair.legs[1 - pair.lead]
        self._hold(pair, blocked=False)
        if lead.open == 0 and follow.open == 0:
            reason = ExitReason.NO_FILL if lead.entered == 0 else ExitReason.SHORTFALL
            self._set_phase(pair, PairPhase.EXITING, reason)
        elif lead.open == 0 or follow.open == 0:
            self._set_phase(pair, PairPhase.EXITING, ExitReason.SHORTFALL)
        else:
            self._set_phase(pair, PairPhase.OPEN, None)

    def _excess(self, pair: _Pair, index: int) -> Decimal:
        """The leg's KNOWN open quantity above everything the other leg may hold: the other
        leg's unanswered entry counts as filled for its whole sent quantity (O9, H5-03)."""
        return pair.legs[index].open - pair.legs[1 - index].possible

    async def _balance(self, pair: _Pair) -> None:
        """Unwind the excess of one leg over the other at once (lgu, SYSTEM). A leg with an
        unanswered fill of its own is not unwound; an UNKNOWN never unwinds the other leg."""
        for index in (pair.lead, 1 - pair.lead):
            if pair.legs[index].pending(*_FILLING):
                continue
            if self._excess(pair, index) > 0:
                await self._unwind(pair, index)

    async def _unwind(self, pair: _Pair, index: int) -> None:
        """The shortfall unwind: reduce-only, origin SYSTEM, role lgu, at once. It consults no
        authority, brain or review port: it never waits for a brain (M23-1)."""
        await self._close(pair, index, WriteKind.UNWIND, lambda: self._excess(pair, index))

    async def _watch(self, pair: _Pair) -> None:
        views = await self._observe(pair)
        connected = [view.health is VenueHealth.CONNECTED for view in views]
        await _together(
            [self._query(pair, index, *_FILLING) for index in range(LEG_COUNT) if connected[index]]
        )
        self._hold(
            pair, blocked=not all(connected) or any(leg.pending(*_FILLING) for leg in pair.legs)
        )
        broken = [
            self._sync(pair, index, views[index]) for index in range(LEG_COUNT) if connected[index]
        ]
        if any(broken):
            self._start_exit(pair, ExitReason.COUPLED)
        elif self._margin_breached(views):
            self._start_exit(pair, ExitReason.MARGIN)
        elif all(connected) and self._diverged(pair, views):
            self._start_exit(pair, ExitReason.DIVERGENCE)
        elif not await self._protected(pair, views):
            self._start_exit(pair, ExitReason.UNPROTECTED)
        elif all(connected) and not await self._funding(pair, views):
            self._start_exit(pair, ExitReason.FUNDING)
        elif all(connected):
            await self._balance(pair)

    async def _observe(self, pair: _Pair) -> list[LegView]:
        """Both legs read at once."""
        return await _together([self._view(pair, index) for index in range(LEG_COUNT)])

    async def _view(self, pair: _Pair, index: int) -> LegView:
        leg = pair.legs[index]
        stop = leg.stop
        current = (
            None if stop is None else self._stop_order(pair, index, stop.attempt, stop.quantity)
        )
        venue = self._venue(leg.plan)
        view = await self._bounded(
            lambda deadline: venue.observe(leg.plan, current, deadline_ns=deadline),
            self._deadline(),
        )
        if type(view) is not LegView or type(view.health) is not VenueHealth:
            return LegView(health=VenueHealth.UNKNOWN)
        return view

    def _hold(self, pair: _Pair, *, blocked: bool) -> None:
        """The unknown_hold_s timer: it starts when a venue or a write turns UNKNOWN (an OPEN pair
        becomes HOLDING), alerts him once when it runs out, and ends when all is answered again
        (HOLDING back to OPEN). Nothing is closed because of the hold itself."""
        now = self._clock.now_utc_ns()
        if not blocked:
            if pair.hold_since_utc_ns is not None:
                self._append(pair, "hold", {"since_utc_ns": None})
                pair.hold_since_utc_ns, pair.alerted = None, False
            if pair.phase is PairPhase.HOLDING:
                self._set_phase(pair, PairPhase.OPEN, None)
            return
        if pair.hold_since_utc_ns is None:
            self._append(pair, "hold", {"since_utc_ns": now})
            pair.hold_since_utc_ns = now
        elif (
            not pair.alerted
            and now - pair.hold_since_utc_ns >= self._keys.unknown_hold_s * NS_PER_S
        ):
            self._append(pair, "alert", {"code": AlertCode.UNKNOWN_HOLD.value})
            pair.alerted = True
            self._alert(pair.plan.trade_ref, AlertCode.UNKNOWN_HOLD)
        if pair.phase is PairPhase.OPEN:
            self._set_phase(pair, PairPhase.HOLDING, None)

    def _sync(self, pair: _Pair, index: int, view: LegView) -> bool:
        """The coupled exit (M23-2): a leg whose observed position is smaller than its record was
        stopped, liquidated, ADL'd or closed outside the coordinator; the reduction is journaled.
        Never while one of its own writes on the leg is unanswered (that may be the reduction)."""
        leg = pair.legs[index]
        observed = self._held_quantity(leg, view)
        if observed is None or observed >= leg.open or leg.pending(*_FILLING):
            return False
        self._external(pair, index, leg.open - observed)
        return True

    @staticmethod
    def _held_quantity(leg: _Leg, view: LegView) -> Decimal | None:
        """The observed coin size on the leg's side (0 when flat or on the other side)."""
        if view.health is not VenueHealth.CONNECTED or type(view.position) is not Decimal:
            return None
        signed = view.position if leg.plan.side is Side.BUY else -view.position
        return max(signed, _ZERO)

    def _margin_breached(self, views: Sequence[LegView]) -> bool:
        """A CONNECTED venue's margin ratio below two_leg.margin_exit_multiple (also while the
        other venue is UNKNOWN: the healthy leg closes)."""
        return any(
            view.health is VenueHealth.CONNECTED
            and type(view.margin_ratio) is Decimal
            and view.margin_ratio < self._keys.margin_exit_multiple
            for view in views
        )

    def _diverged(self, pair: _Pair, views: Sequence[LegView]) -> bool:
        marks = {leg.plan.side: view.mark for leg, view in zip(pair.legs, views, strict=True)}
        long_mark, short_mark = marks.get(Side.BUY), marks.get(Side.SELL)
        if type(long_mark) is not Decimal or type(short_mark) is not Decimal:
            return False
        if long_mark <= 0 or short_mark <= 0:
            return False
        return abs(long_mark / short_mark - 1) >= self._keys.max_divergence

    async def _protected(self, pair: _Pair, views: Sequence[LegView]) -> bool:
        """INV-01 on every CONNECTED leg with a possible fill: its stop is verified by a read of
        its client id within protect.verify_deadline_ms of the leg's first possible fill (C-02).
        Inside the deadline a stop answered NOT_SENT or UNKNOWN, or one that left the book while
        the position stays (A7: a new deadline), is placed again (N4, N5); a stop accepted but
        not seen yet is waited for. False: a leg with a KNOWN fill is still unverified AT its
        deadline (E12: both close). A leg with only an UNKNOWN entry is covered by the hold."""
        now = self._clock.now_utc_ns()
        for index, view in enumerate(views):
            leg = pair.legs[index]
            if view.health is not VenueHealth.CONNECTED or leg.possible == 0:
                continue
            stop = leg.stop
            if view.stop_live is True and stop is not None:
                if not leg.stop_verified:
                    self._append(pair, "verified", {"leg": index, "client_id": stop.client_id})
                    leg.stop_verified, leg.protect_due_utc_ns = True, None
                continue
            lost = leg.stop_verified and view.stop_live is False
            if leg.stop_verified and not lost:
                continue  # an inconclusive read never unverifies a verified stop
            if lost:
                # The stop left the book while the position stayed: a new deadline, at once.
                self._deadline_for(pair, index, restart=True)
            due = self._deadline_for(pair, index)
            if now >= due:
                if leg.open > 0:
                    return False
                continue
            if lost or stop is None or stop.outcome is not LegOutcome.KNOWN:
                await self._place_stop(pair, index)
        return True

    def _deadline_for(self, pair: _Pair, index: int, *, restart: bool = False) -> int:
        """The leg's protection deadline (UTC): started at its first possible fill, or again when
        a verified stop left the book; journaled so that a restart keeps it."""
        leg = pair.legs[index]
        if restart or leg.protect_due_utc_ns is None:
            due = self._clock.now_utc_ns() + self._exec.verify_deadline_ms * NS_PER_MS
            self._append(pair, "unverified", {"leg": index, "due_utc_ns": due})
            leg.stop_verified, leg.protect_due_utc_ns = False, due
            return due
        return leg.protect_due_utc_ns

    async def _funding(self, pair: _Pair, views: Sequence[LegView]) -> bool:
        """A funding interval or cap change asks CarryReview at the next funding time; False
        when it refuses the carry. The first terms seen are the baseline."""
        now = self._clock.now_utc_ns()
        for index, (leg, view) in enumerate(zip(pair.legs, views, strict=True)):
            if type(view.funding) is not FundingTerms:
                continue
            if leg.terms is None:
                self._terms(pair, index, view.funding)
            elif view.funding != leg.terms and pair.review_due_utc_ns is None:
                upcoming = view.next_funding_utc_ns
                due = upcoming if type(upcoming) is int else now
                self._append(pair, "review", {"due_utc_ns": due})
                pair.review_due_utc_ns = due
        review_due = pair.review_due_utc_ns
        first, second = (view.funding for view in views)
        if review_due is None or now < review_due or first is None or second is None:
            return True
        terms = (first, second)
        verdict = await self._bounded(
            lambda _deadline: self._review.review(pair.plan.trade_ref, terms), self._deadline()
        )
        if verdict is None:
            return True
        if verdict is not True:
            return False
        for index, current in enumerate(terms):
            self._terms(pair, index, current)
        self._append(pair, "review", {"due_utc_ns": None})
        pair.review_due_utc_ns = None
        return True

    def _start_exit(self, pair: _Pair, reason: ExitReason) -> None:
        self._set_phase(pair, PairPhase.EXITING, reason)

    async def _exit(self, pair: _Pair) -> None:
        """Close every leg with a KNOWN open quantity (reduce-only, SYSTEM, lgu; both venues at
        once), then cancel every stop the pair may have resting; DONE once both legs are flat,
        nothing is unanswered and no stop is left. A leg on an UNKNOWN venue or with an
        unanswered write waits (the hold timer runs). No step consults the authority: an exit
        never waits for a brain."""
        active = [index for index in range(LEG_COUNT) if pair.legs[index].needs()]
        views = dict(
            zip(active, await _together([self._view(pair, index) for index in active]), strict=True)
        )
        blocked = await _together([self._close_leg(pair, index, views[index]) for index in active])
        if any(blocked):
            self._hold(pair, blocked=True)
            return
        cleaned = await _together(
            [self._cleanup(pair, index, views.get(index)) for index in range(LEG_COUNT)]
        )
        if not all(cleaned):
            self._hold(pair, blocked=True)
            return
        self._hold(pair, blocked=False)
        self._set_phase(pair, PairPhase.DONE, pair.reason)

    async def _close_leg(self, pair: _Pair, index: int, view: LegView) -> bool:
        """One leg's exit close; True while the leg cannot be flat yet (UNKNOWN venue, an
        unanswered write, or attempts out)."""
        leg = pair.legs[index]
        if view.health is not VenueHealth.CONNECTED:
            return True
        await self._query(pair, index, *_FILLING)
        self._sync(pair, index, view)
        if leg.pending(*_FILLING):
            return True
        if leg.open > 0:
            await self._close(pair, index, WriteKind.EXIT, lambda: leg.open)
        return leg.open > 0 or leg.possible > 0 or leg.pending(*_FILLING)

    async def _cleanup(self, pair: _Pair, index: int, view: LegView | None) -> bool:
        """Close All step 4 for the pair: every stop of a flat leg that may rest is cancelled by
        its client id (CLEANUP); True once none rests."""
        leg = pair.legs[index]
        resting = leg.resting()
        if not resting:
            return True
        if view is None or view.health is not VenueHealth.CONNECTED:
            return False
        for stop in resting:
            await self._cancel(pair, index, stop)
        return not leg.resting()

    # -- writes -------------------------------------------------------------------------------

    async def _close(
        self, pair: _Pair, index: int, kind: WriteKind, need: Callable[[], Decimal]
    ) -> None:
        """A reduce-only SYSTEM close (UNWIND or EXIT, role lgu) of ``need()``: attempt 0 at
        once, then at most exec.retry.reduce_only_attempts further attempts (N4), each only after
        the previous one is answered, its backoff has passed and a query of its client id (never
        a resend). An UNKNOWN answer ends the loop: it is queried, never decided again."""
        leg = pair.legs[index]
        while need() > 0:
            previous = leg.last(kind)
            attempt = 0
            if previous is not None:
                if previous.unresolved:
                    return
                attempt = previous.attempt + 1
                if attempt > self._exec.reduce_only_attempts:
                    self._exhaust(pair, index, kind)
                    return
                await self._backoff(previous, attempt)
                answered = await self._query_one(pair, index, previous)
                if answered is None or answered is LegOutcome.UNKNOWN:
                    return
            quantity = need()
            if quantity <= 0:
                return
            outcome = await self._send(pair, index, kind, quantity, attempt, self._deadline())
            if outcome is LegOutcome.UNKNOWN:
                return

    async def _send(
        self,
        pair: _Pair,
        index: int,
        kind: WriteKind,
        quantity: Decimal,
        attempt: int,
        deadline_ns: int,
    ) -> LegOutcome:
        """Write-ahead "sent", one bounded venue write, then "result"."""
        leg = pair.legs[index]
        order = self._order(pair, index, kind, attempt, quantity)
        write = self._sent(pair, index, kind, attempt, order.client_id, quantity)
        venue = self._venue(leg.plan)
        if kind is WriteKind.ENTRY:
            fill = await self._bounded(
                lambda deadline: venue.enter(order, deadline_ns=deadline), deadline_ns
            )
        else:
            fill = await self._bounded(
                lambda deadline: venue.reduce(order, deadline_ns=deadline), deadline_ns
            )
        return self._answer(pair, index, write, fill)

    async def _protect(self, pair: _Pair, index: int) -> None:
        """INV-01 at once: a leg with a possible fill (a KNOWN one, O5, or an UNKNOWN entry's whole
        quantity, O9/N5) starts its deadline and gets its first stop."""
        leg = pair.legs[index]
        if leg.possible == 0 or leg.stop_verified:
            return
        self._deadline_for(pair, index)
        if leg.stop is None:
            await self._place_stop(pair, index)

    async def _place_stop(self, pair: _Pair, index: int) -> None:
        """Place (or place again: N4/N5, after the previous attempt's backoff; the caller's read of
        its client id is the query) the leg's stop for everything it may hold."""
        leg = pair.legs[index]
        previous = leg.stop
        attempt = 0 if previous is None else previous.attempt + 1
        if attempt > self._exec.reduce_only_attempts:
            self._exhaust(pair, index, WriteKind.STOP)
            return
        if previous is not None:
            await self._backoff(previous, attempt)
        quantity = leg.possible
        if quantity == 0:
            return
        stop = self._stop_order(pair, index, attempt, quantity)
        write = self._sent(pair, index, WriteKind.STOP, attempt, stop.client_id, quantity)
        venue = self._venue(leg.plan)
        fill = await self._bounded(
            lambda deadline: venue.protect(stop, deadline_ns=deadline), self._deadline()
        )
        self._answer(pair, index, write, fill)

    async def _cancel(self, pair: _Pair, index: int, stop: _Write) -> None:
        """Cancel one stop by its client id (CLEANUP), journaled first; asked again (attempt + 1,
        after its backoff) only when the previous cancel was not answered KNOWN (N4)."""
        leg = pair.legs[index]
        cancels = leg.cancels(stop.attempt)
        previous = cancels[-1] if cancels else None
        attempt = 0 if previous is None else previous.attempt + 1
        if attempt > self._exec.reduce_only_attempts:
            self._exhaust(pair, index, WriteKind.CANCEL)
            return
        if previous is not None:
            await self._backoff(previous, attempt)
        cancel = LegCancel(
            trade_ref=pair.plan.trade_ref,
            leg=index,
            book=pair.plan.book,
            instrument=leg.plan.instrument,
            key=cleanup_key(pair.plan, index, stop.attempt, attempt),
            stop_key=leg_dispatch_key(pair.plan, index, WriteKind.STOP, stop.attempt),
            client_id=stop.client_id,
        )
        write = self._sent(
            pair, index, WriteKind.CANCEL, attempt, stop.client_id, _ZERO, target=stop.attempt
        )
        venue = self._venue(leg.plan)
        fill = await self._bounded(
            lambda deadline: venue.cancel(cancel, deadline_ns=deadline), self._deadline()
        )
        self._answer(pair, index, write, fill)

    async def _query_both(self, pair: _Pair, *kinds: WriteKind) -> None:
        await _together([self._query(pair, index, *kinds) for index in range(LEG_COUNT)])

    async def _query(self, pair: _Pair, index: int, *kinds: WriteKind) -> None:
        """Query every unanswered write of ``kinds`` by its client id (restart, lost answers)."""
        leg = pair.legs[index]
        for write in [row for row in leg.writes if row.kind in kinds and row.unresolved]:
            await self._query_one(pair, index, write)

    async def _query_one(self, pair: _Pair, index: int, write: _Write) -> LegOutcome | None:
        """One by-id query of a fill write. An answer is adopted when the write was unanswered,
        when a NOT_SENT write turns out filled (a late order, O18) or when its fill grew; a
        smaller fill or another client id never is. Returns the write's outcome after the query,
        UNKNOWN when the query could not tell, None when it failed."""
        leg = pair.legs[index]
        order = self._order(pair, index, write.kind, write.attempt, write.quantity)
        venue = self._venue(leg.plan)
        fill = await self._bounded(
            lambda deadline: venue.resolve(order, deadline_ns=deadline), self._deadline()
        )
        checked = _checked(write, fill)
        if checked is None:
            if fill is not None:
                self._binding(pair)
            return None
        outcome, filled, price = checked
        if outcome is LegOutcome.UNKNOWN:
            return LegOutcome.UNKNOWN
        late = write.outcome is LegOutcome.NOT_SENT and outcome is LegOutcome.KNOWN
        grown = write.outcome is LegOutcome.KNOWN and outcome is LegOutcome.KNOWN
        if write.unresolved or late or (grown and filled > write.filled):
            self._result(pair, index, write, outcome, filled, price)
        return write.outcome

    async def _backoff(self, previous: _Write, attempt: int) -> None:
        """Wait exec.retry.backoff_ms[attempt - 1] after the previous attempt's send (N4)."""
        delay = self._exec.backoff_ms[attempt - 1] * NS_PER_MS
        now = self._clock.monotonic_ns()
        if previous.sent_mono_ns is not None:
            due = previous.sent_mono_ns + delay
        else:
            due = now + max(previous.sent_utc_ns + delay - self._clock.now_utc_ns(), 0)
        if due > now:
            await self._waiter.until(due)

    async def _bounded[T](self, call: Callable[[int], Awaitable[T]], deadline_ns: int) -> T | None:
        """One port call raced against its deadline on the injected Waiter: its answer, or None
        when it raised or outlived the deadline (the caller reads None as UNKNOWN). A crash
        (BaseException) is never swallowed."""
        try:
            task = asyncio.ensure_future(call(deadline_ns))
        except Exception:  # noqa: BLE001 - a port that fails before it starts answered nothing
            return None
        timer = asyncio.ensure_future(self._waiter.until(deadline_ns))
        try:
            done, _ = await asyncio.wait((task, timer), return_when=asyncio.FIRST_COMPLETED)
        finally:
            timer.cancel()
            if not task.done():
                task.cancel()
        if timer.done() and not timer.cancelled():
            timer.exception()  # retrieved: a failed timer only ends the race
        if task not in done or task.cancelled():
            return None
        error = task.exception()
        if error is None:
            return task.result()
        if isinstance(error, Exception):
            return None
        raise error

    def _answer(self, pair: _Pair, index: int, write: _Write, fill: object) -> LegOutcome:
        """Journal a write's answer; one that names another client id, or more than the write's
        quantity, or nothing at all (a raise or a timeout) is recorded UNKNOWN."""
        checked = _checked(write, fill)
        if checked is None:
            if fill is not None:
                self._binding(pair)
            checked = (LegOutcome.UNKNOWN, _ZERO, None)
        self._result(pair, index, write, *checked)
        return checked[0]

    def _order(
        self, pair: _Pair, index: int, kind: WriteKind, attempt: int, quantity: Decimal
    ) -> LegOrder:
        plan = pair.plan
        leg = plan.legs[index]
        cid, key, role = _identity(plan, index, kind, attempt)
        entry = kind is WriteKind.ENTRY
        return LegOrder(
            trade_ref=plan.trade_ref,
            leg=index,
            kind=kind,
            book=plan.book,
            instrument=leg.instrument,
            side=leg.side if entry else leg.closing_side,
            quantity=quantity,
            key=key,
            role=role,
            client_id=cid,
            origin=GateOrigin.AI if entry else GateOrigin.SYSTEM,
            reduce_only=not entry,
            cap_price=leg.cap_price if entry else None,
        )

    def _stop_order(self, pair: _Pair, index: int, attempt: int, quantity: Decimal) -> LegStop:
        leg = pair.legs[index]
        cid, key, _ = _identity(pair.plan, index, WriteKind.STOP, attempt)
        return LegStop(
            trade_ref=pair.plan.trade_ref,
            leg=index,
            book=pair.plan.book,
            instrument=leg.plan.instrument,
            side=leg.plan.closing_side,
            quantity=quantity,
            trigger_price=leg.plan.stop_price,
            working_type=WorkingType.MARK_PRICE,
            key=key,
            client_id=cid,
        )

    # -- journal ------------------------------------------------------------------------------

    def _rows(self, trade_ref: str) -> tuple[tuple[str, Mapping[str, object]], ...]:
        return self._journal.rows_with_prefix(f"{JOURNAL_PREFIX}{trade_ref}.")

    def _append(self, pair: _Pair, kind: str, payload: Mapping[str, object]) -> None:
        body: dict[str, object] = {"v": 1, "trade_ref": pair.plan.trade_ref}
        body.update(payload)
        self._journal.append(f"{JOURNAL_PREFIX}{pair.plan.trade_ref}.{kind}", body)

    def _sent(
        self,
        pair: _Pair,
        index: int,
        kind: WriteKind,
        attempt: int,
        cid: str,
        quantity: Decimal,
        *,
        target: int | None = None,
    ) -> _Write:
        leg = pair.legs[index]
        write = _Write(
            kind,
            attempt,
            quantity,
            cid,
            self._clock.now_utc_ns(),
            self._clock.monotonic_ns(),
            target,
        )
        self._append(
            pair,
            "sent",
            {
                "leg": index,
                "kind": kind.value,
                "attempt": attempt,
                "target": target,
                "quantity": str(quantity),
                "client_id": cid,
                "at_utc_ns": write.sent_utc_ns,
            },
        )
        leg.writes.append(write)
        return write

    def _result(
        self,
        pair: _Pair,
        index: int,
        write: _Write,
        outcome: LegOutcome,
        filled: Decimal,
        price: Decimal | None,
    ) -> None:
        self._append(
            pair,
            "result",
            {
                "leg": index,
                "kind": write.kind.value,
                "attempt": write.attempt,
                "target": write.target,
                "client_id": write.client_id,
                "outcome": outcome.value,
                "filled": str(filled),
                "price": None if price is None else str(price),
            },
        )
        write.outcome, write.filled = outcome, filled

    def _external(self, pair: _Pair, index: int, quantity: Decimal) -> None:
        self._append(pair, "external", {"leg": index, "quantity": str(quantity)})
        pair.legs[index].external += quantity

    def _terms(self, pair: _Pair, index: int, terms: FundingTerms) -> None:
        self._append(
            pair,
            "terms",
            {"leg": index, "interval_s": terms.interval_s, "cap": str(terms.cap)},
        )
        pair.legs[index].terms = terms

    def _set_phase(self, pair: _Pair, phase: PairPhase, reason: ExitReason | None) -> None:
        if (pair.phase, pair.reason) == (phase, reason):
            return
        self._append(
            pair,
            "phase",
            {"phase": phase.value, "reason": None if reason is None else reason.value},
        )
        pair.phase, pair.reason = phase, reason

    def _exhaust(self, pair: _Pair, index: int, kind: WriteKind) -> None:
        if (index, kind) in pair.exhausted:
            return
        pair.exhausted.add((index, kind))
        self._append(
            pair, "alert", {"code": AlertCode.ATTEMPTS.value, "leg": index, "kind": kind.value}
        )
        self._alert(pair.plan.trade_ref, AlertCode.ATTEMPTS)

    def _binding(self, pair: _Pair) -> None:
        if pair.binding_alerted:
            return
        pair.binding_alerted = True
        self._append(pair, "alert", {"code": AlertCode.BINDING.value})
        self._alert(pair.plan.trade_ref, AlertCode.BINDING)

    # -- helpers ------------------------------------------------------------------------------

    def _known(self, trade_ref: str) -> _Pair | None:
        """A live pair, or a DONE one folded from the journal only when asked for again."""
        pair = self._pairs.get(trade_ref)
        if pair is None and trade_ref in self._done:
            pair = _replay(trade_ref, self._rows(trade_ref))
            self._pairs[trade_ref] = pair
        return pair

    def _lock(self, trade_ref: str) -> asyncio.Lock:
        return self._locks.setdefault(trade_ref, asyncio.Lock())

    def _venue(self, leg: LegPlan) -> LegVenue:
        venue = self._venues.get(leg.venue)
        if venue is None:
            raise TwoLegError(f"no LegVenue bound for {leg.venue.value}")
        return venue

    def _authorized(self, trade_ref: str) -> bool:
        try:
            return self._authority.valid(trade_ref, self._clock.now_utc_ns()) is True
        except Exception:  # noqa: BLE001 - an authority that cannot answer is no authority
            return False

    def _alert(self, trade_ref: str, code: AlertCode) -> None:
        # A sink that fails changes nothing: the journal row (when any) is the durable record.
        with contextlib.suppress(Exception):
            self._alerts.alert(trade_ref, code)

    def _deadline(self, cap_ns: int | None = None) -> int:
        """A port call's monotonic deadline: now + exec.report_wait_ms, at most ``cap_ns``."""
        deadline = self._clock.monotonic_ns() + self._exec.report_wait_ms * NS_PER_MS
        return deadline if cap_ns is None else min(deadline, cap_ns)

    def _window_end(self, pair: _Pair) -> int:
        """The monotonic end of the second-leg window (leg_timeout_ms after the first leg's send).
        In this process the send's monotonic reading; after a restart, its UTC time."""
        sent = pair.legs[pair.lead].of(WriteKind.ENTRY)[0]
        limit = self._keys.leg_timeout_ms * NS_PER_MS
        if sent.sent_mono_ns is not None:
            return sent.sent_mono_ns + limit
        left = sent.sent_utc_ns + limit - self._clock.now_utc_ns()
        return self._clock.monotonic_ns() + left

    def _expired(self, pair: _Pair) -> bool:
        return self._clock.monotonic_ns() >= self._window_end(pair)

    def _report(self, pair: _Pair) -> PairReport:
        return PairReport(
            trade_ref=pair.plan.trade_ref,
            book=pair.plan.book,
            phase=pair.phase,
            first=pair.first,
            reason=pair.reason,
            legs=tuple(
                LegReport(
                    leg=index,
                    instrument=leg.plan.instrument,
                    side=leg.plan.side,
                    state=_leg_state(pair, leg),
                    filled=leg.entered,
                    unwound=leg.filled(WriteKind.UNWIND),
                    open=leg.open,
                    exposure=leg.possible,
                    stop_verified=leg.stop_verified,
                )
                for index, leg in enumerate(pair.legs)
            ),
            alerted=pair.alerted,
            fault=pair.fault,
        )


def _checked(write: _Write, fill: object) -> tuple[LegOutcome, Decimal, Decimal | None] | None:
    """A venue answer that may be adopted for ``write``, or None."""
    if (
        type(fill) is not LegFill
        or fill.client_id != write.client_id
        or type(fill.outcome) is not LegOutcome
    ):
        return None
    filled = fill.filled
    if type(filled) is not Decimal or not filled.is_finite():
        return None
    if not _valid_result(write.kind, write.quantity, fill.outcome, filled):
        return None
    price = fill.price if type(fill.price) is Decimal and fill.price.is_finite() else None
    return fill.outcome, filled, price


def _leg_state(pair: _Pair, leg: _Leg) -> LegState:
    if not leg.of(WriteKind.ENTRY):
        return LegState.FLAT if pair.phase is PairPhase.DONE else LegState.PENDING
    if leg.pending(WriteKind.ENTRY):
        return LegState.SENT
    if leg.entered == 0:
        return LegState.FLAT
    if leg.open == 0 and not leg.pending(*_REDUCING):
        return LegState.CLOSED
    if pair.phase is PairPhase.EXITING or leg.pending(*_REDUCING):
        return LegState.CLOSING
    return LegState.PROTECTED if leg.stop_verified else LegState.OPEN


# -- the journal rows ------------------------------------------------------------------------------


def _plan_payload(plan: PairPlan) -> list[object]:
    return [
        {
            "intent_id": leg.intent_id,
            "instrument": leg.instrument.text,
            "side": leg.side.value,
            "quantity": str(leg.quantity),
            "cap_price": str(leg.cap_price),
            "stop_price": str(leg.stop_price),
        }
        for leg in plan.legs
    ]


def _field[T](payload: Mapping[str, object], name: str, kind: type[T]) -> T:
    value = payload.get(name)
    if type(value) is not kind:
        raise TwoLegError(f"TWO_LEG_JOURNAL_REFUSED: {name}")
    return value


def _optional_int(payload: Mapping[str, object], name: str) -> int | None:
    value = payload.get(name)
    if value is not None and type(value) is not int:
        raise TwoLegError(f"TWO_LEG_JOURNAL_REFUSED: {name}")
    return value


def _number(payload: Mapping[str, object], name: str) -> Decimal:
    text = _field(payload, name, str)
    if _PLAIN.fullmatch(text) is None:
        raise TwoLegError(f"TWO_LEG_JOURNAL_REFUSED: {name}")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise TwoLegError(f"TWO_LEG_JOURNAL_REFUSED: {name}") from None


def _leg_index(payload: Mapping[str, object]) -> int:
    index = _field(payload, "leg", int)
    if index not in {0, 1}:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: leg")
    return index


def _kind(payload: Mapping[str, object]) -> WriteKind:
    try:
        return WriteKind(_field(payload, "kind", str))
    except ValueError:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: kind") from None


def _decode_plan(payload: Mapping[str, object]) -> PairPlan:
    rows = _field(payload, "legs", list)
    if len(rows) != LEG_COUNT or any(not isinstance(row, Mapping) for row in rows):
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: legs")
    try:
        legs = tuple(
            LegPlan(
                intent_id=_field(row, "intent_id", str),
                instrument=InstrumentKey.parse(_field(row, "instrument", str)),
                side=Side(_field(row, "side", str)),
                quantity=_number(row, "quantity"),
                cap_price=_number(row, "cap_price"),
                stop_price=_number(row, "stop_price"),
            )
            for row in rows
        )
        return PairPlan(
            trade_ref=_field(payload, "trade_ref", str),
            book=RiskBook(_field(payload, "book", str)),
            legs=(legs[0], legs[1]),
        )
    except (ValueError, TypeError) as error:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: plan") from error


def _split(action: str) -> tuple[str, str] | None:
    """``two_leg.<trade_ref>.<kind>`` -> (trade_ref, kind), or None."""
    if not action.startswith(JOURNAL_PREFIX):
        return None
    trade_ref, dot, kind = action.removeprefix(JOURNAL_PREFIX).rpartition(".")
    if not dot or _TRADE_REF.fullmatch(trade_ref) is None:
        return None
    return trade_ref, kind


def _ref_of(action: str) -> str | None:
    split = _split(action)
    return None if split is None else split[0]


def _finished(rows: Sequence[tuple[str, Mapping[str, object]]]) -> bool:
    """The pair's last phase row says DONE (its rows are then not folded at start)."""
    phase: object = None
    for action, payload in rows:
        if action.endswith(".phase"):
            phase = payload.get("phase")
    return phase == PairPhase.DONE.value


def _replay(trade_ref: str, rows: Sequence[tuple[str, Mapping[str, object]]]) -> _Pair:
    """Fold the journaled rows of one pair back into its state (restart replay)."""
    if not rows or _split(rows[0][0]) != (trade_ref, "open"):
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: no open row")
    head = rows[0][1]
    if _field(head, "trade_ref", str) != trade_ref:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: trade_ref")
    plan = _decode_plan(head)
    first = _optional_int(head, "first")
    if first not in {None, 0, 1}:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: first")
    pair = _Pair(plan, (_Leg(plan.legs[0]), _Leg(plan.legs[1])), first)
    for action, payload in rows[1:]:
        split = _split(action)
        if split is None or split[0] != trade_ref:
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: action")
        if _field(payload, "trade_ref", str) != trade_ref:
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: trade_ref")
        folder = _FOLDERS.get(split[1])
        if folder is None:
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: kind")
        try:
            folder(pair, payload)
        except (ValueError, TypeError) as error:
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: row") from error
    return pair


# -- replay folders (one per row kind) -----------------------------------------------------------


def _fold_sent(pair: _Pair, payload: Mapping[str, object]) -> None:
    index = _leg_index(payload)
    leg = pair.legs[index]
    kind = _kind(payload)
    attempt = _field(payload, "attempt", int)
    target = _optional_int(payload, "target")
    quantity = _number(payload, "quantity")
    cid = _field(payload, "client_id", str)
    if kind is WriteKind.CANCEL:
        stop = None if target is None else leg.find(WriteKind.STOP, target, None)
        if stop is None or target is None or attempt != len(leg.cancels(target)):
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: cancel")
        if cid != stop.client_id or quantity != 0:
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: cancel")
    else:
        if target is not None or attempt != len(leg.of(kind)):
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: attempt")
        if cid != leg_client_id(pair.plan, index, kind, attempt) or quantity <= 0:
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: client_id")
    sent = _field(payload, "at_utc_ns", int)
    leg.writes.append(_Write(kind, attempt, quantity, cid, sent, None, target))


def _fold_result(pair: _Pair, payload: Mapping[str, object]) -> None:
    leg = pair.legs[_leg_index(payload)]
    write = leg.find(
        _kind(payload), _field(payload, "attempt", int), _optional_int(payload, "target")
    )
    if write is None or _field(payload, "client_id", str) != write.client_id:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: result without a sent row")
    try:
        outcome = LegOutcome(_field(payload, "outcome", str))
    except ValueError:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: outcome") from None
    filled = _number(payload, "filled")
    if not _valid_result(write.kind, write.quantity, outcome, filled):
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: filled")
    write.outcome, write.filled = outcome, filled


def _fold_phase(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.phase = PairPhase(_field(payload, "phase", str))
    reason = payload.get("reason")
    pair.reason = None if reason is None else ExitReason(_field(payload, "reason", str))


def _fold_verified(pair: _Pair, payload: Mapping[str, object]) -> None:
    leg = pair.legs[_leg_index(payload)]
    leg.stop_verified, leg.protect_due_utc_ns = True, None


def _fold_unverified(pair: _Pair, payload: Mapping[str, object]) -> None:
    leg = pair.legs[_leg_index(payload)]
    leg.stop_verified, leg.protect_due_utc_ns = False, _field(payload, "due_utc_ns", int)


def _fold_external(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.legs[_leg_index(payload)].external += _number(payload, "quantity")


def _fold_hold(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.hold_since_utc_ns = _optional_int(payload, "since_utc_ns")
    if pair.hold_since_utc_ns is None:
        pair.alerted = False


def _fold_alert(pair: _Pair, payload: Mapping[str, object]) -> None:
    code = AlertCode(_field(payload, "code", str))
    if code is AlertCode.UNKNOWN_HOLD:
        pair.alerted = True
    elif code is AlertCode.ATTEMPTS:
        pair.exhausted.add((_leg_index(payload), _kind(payload)))
    elif code is AlertCode.BINDING:
        pair.binding_alerted = True


def _fold_terms(pair: _Pair, payload: Mapping[str, object]) -> None:
    terms = FundingTerms(_field(payload, "interval_s", int), _number(payload, "cap"))
    pair.legs[_leg_index(payload)].terms = terms


def _fold_review(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.review_due_utc_ns = _optional_int(payload, "due_utc_ns")


_FOLDERS: Final[Mapping[str, Callable[[_Pair, Mapping[str, object]], None]]] = MappingProxyType(
    {
        "sent": _fold_sent,
        "result": _fold_result,
        "phase": _fold_phase,
        "verified": _fold_verified,
        "unverified": _fold_unverified,
        "external": _fold_external,
        "hold": _fold_hold,
        "alert": _fold_alert,
        "terms": _fold_terms,
        "review": _fold_review,
    }
)


__all__ = (
    "JOURNAL_PREFIX",
    "AlertCode",
    "AlertSink",
    "CarryReview",
    "ExecKeys",
    "ExitReason",
    "FundingTerms",
    "LegCancel",
    "LegFill",
    "LegOrder",
    "LegOutcome",
    "LegPlan",
    "LegReport",
    "LegState",
    "LegStop",
    "LegVenue",
    "LegView",
    "PairAuthority",
    "PairJournal",
    "PairPhase",
    "PairPlan",
    "PairReport",
    "TwoLegCoordinator",
    "TwoLegError",
    "TwoLegKeys",
    "VenueHealth",
    "Waiter",
    "WriteKind",
    "cleanup_key",
    "leg_client_id",
    "leg_dispatch_key",
)
