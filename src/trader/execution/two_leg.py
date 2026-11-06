"""MV23 two-leg coordinator: one approved pair of legs legged in, protected, held and exited.

Owner document: .cache/mv-design/PLAN.md section 4.7 ("Two-leg primitive", lines 509-530) and
task MV23 (lines 1745-1769); P5 PLAN section 2 step 6 (INV-01) and E14 (the capped IOC).

Behaviour (section 4.7, "Execution (MV23)"):
- the thinner venue's leg goes first as a capped IOC (``LegPlan.cap_price``; the smaller visible
  depth inside the cap goes first, leg 0 on a tie);
- the second leg follows for EXACTLY the first leg's filled quantity, within
  ``TwoLegKeys.leg_timeout_ms`` (two_leg.leg_timeout_ms 2000) of the first leg's send;
- any shortfall (a partial or missing second leg, a lapsed authority, a venue down mid-legging,
  the timeout) is unwound at once: role lgu, reduce-only, origin SYSTEM. An unwind consults no
  authority, brain or review port: it never waits for a brain (M23-1);
- each leg has its own exchange-side stop on its venue's mark, placed on its first fill and
  verified on the exchange (INV-01); a stop not verified within ``stop_verify_ms`` is placed
  again, and when ``stop_attempts`` are spent both legs close (UNPROTECTED);
- if either leg stops, is liquidated or ADL'd, or is closed, the other leg closes at once (the
  coupled exit, M23-2): a leg whose observed position is smaller than the coordinator's record
  was reduced outside it;
- divergence |P_L / P_S - 1| >= two_leg.max_divergence (0.01) closes both (P_L the long leg's
  mark, P_S the short leg's);
- if one venue goes UNKNOWN, the healthy leg is held up to two_leg.unknown_hold_s (900), then he
  is alerted (``AlertSink``); nothing is closed because of the hold itself;
- a margin ratio below two_leg.margin_exit_multiple (2) times the venue's maintenance closes
  both;
- a funding interval or cap change triggers a re-evaluation (``CarryReview``) at the next funding
  time; a refusal closes both.

Identities are deterministic (C-01/AMEND4, trader_domain.exec_ids): each leg's intent id is
derived from the trade_ref and the leg index (``leg_intent_id``) and every write's client id from
its DispatchKey (``leg_client_id``): entries (PRIMARY, ent, slice 0), stops (PROTECT_STOP, stp,
slice 0), shortfall unwinds (EXCESS_CLOSE, lgu, slice 3) and exits (EMERGENCY, lgu, slice 3; the
EMERGENCY slices 0-2 are emg, bkp and brc). The attempt is the count of earlier writes of that
kind on that leg, so a restart recomputes the same ids.

Restart replay: every step is written to the ``PairJournal`` BEFORE its venue write ("sent") and
its answer after ("result"). ``restore`` folds the rows back into the pair, resolves every write
whose answer is missing or unknown by a query of its deterministic client id (``LegVenue.resolve``:
never a resend) and continues the legging or the exit. After a restart the second-leg window is
judged on the UTC time of the first leg's send.

Books: SIMULATION, PAPER and LIVE (the book letter is in every client id); BACKTEST is refused.

Ports (narrow, so that a VenueBundle of MV21 can satisfy them later; wiring into the registry and
trader.sys.service is deferred to MV21/E17):
- ``LegVenue`` per VenueId: the leg's entry goes through the venue's ExecEngine.submit under the
  pair's TWO_LEG approval (RiskGate, LiveGate), the reduce-only closes and stops through
  ExecEngine.submit_system (origin SYSTEM), the reads through the recon reads. The method names
  are not the VENUE_WRITES names: only trader.execution.dispatch calls those (EXC-6);
- ``PairJournal``: the existing audit facility (trader.store.audit_db.AuditLog.append under an
  AuditContext of the composition, and AuditLog.rows_with_prefix) carries the rows; no migration;
- ``PairAuthority``: the pair's TWO_LEG authority, checked before EVERY entry send ("nothing
  trades without the brains" holds for both legs, readme :151) and never before an unwind or exit;
- ``CarryReview``: the risk re-check on new funding terms; ``AlertSink``; ``Pause`` (the injected
  wait between resolution queries).

The coordinator does no risk arithmetic, no sizing and no HTTP; it never raises a quantity: the
second leg is the first leg's fill, and every close is reduce-only.
"""

import asyncio
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from trader_domain.canonical_json import CONTENT_ID_CHARS, canonical_sha256, crockford_base32
from trader_domain.clock import Clock
from trader_domain.exchange_models import Side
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
_PLAIN: Final = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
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
    """The four writes of a pair: purpose, client-id role and key slice of each."""

    ENTRY = "ENTRY"
    STOP = "STOP"
    UNWIND = "UNWIND"
    EXIT = "EXIT"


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
"""The writes whose answer carries a fill (a stop's does not)."""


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
    for a stop it was accepted), UNKNOWN (it may have reached the venue: query it, never send it
    again) or NOT_SENT (definitively not executed: may be decided again under the next attempt).
    """

    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"
    NOT_SENT = "NOT_SENT"


class VenueHealth(StrEnum):
    CONNECTED = "CONNECTED"
    UNKNOWN = "UNKNOWN"


class AlertCode(StrEnum):
    UNKNOWN_HOLD = "TWO_LEG_UNKNOWN_HOLD"
    """A venue stayed UNKNOWN for two_leg.unknown_hold_s with the other leg held."""
    ATTEMPTS = "TWO_LEG_ATTEMPTS"
    """A write kind ran out of attempts (the client id has two attempt digits)."""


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
    """The class H keys of section 4.7 (MV15 registers them; AI reach NEVER). Proposed defaults,
    not financial advice, to be calibrated.

    ``stop_verify_ms`` is P5 E12's protect.verify_deadline_ms, ``resolve_interval_ms`` the wait
    between two resolution queries, ``stop_attempts`` how often a missing stop is placed again
    before the pair is closed UNPROTECTED and ``write_attempts`` the attempts of one write kind.
    """

    leg_timeout_ms: int = 2_000
    max_divergence: Decimal = Decimal("0.01")
    unknown_hold_s: int = 900
    margin_exit_multiple: Decimal = Decimal(2)
    stop_verify_ms: int = 5_000
    resolve_interval_ms: int = 100
    stop_attempts: int = 2
    write_attempts: int = 20

    def __post_init__(self) -> None:
        for name in (
            "leg_timeout_ms",
            "unknown_hold_s",
            "stop_verify_ms",
            "resolve_interval_ms",
            "stop_attempts",
            "write_attempts",
        ):
            _count(getattr(self, name), name)
        if max(self.stop_attempts, self.write_attempts) > MAX_ATTEMPT + 1:
            raise TwoLegError("attempts beyond the client id's two digits")
        if _decimal(self.max_divergence, "max_divergence") >= 1:
            raise TwoLegError("max_divergence out of range")
        _decimal(self.margin_exit_multiple, "margin_exit_multiple")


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
    """One approved leg: instrument, side, quantity in COIN (the venue converts to its unit),
    the E14 cap of its capped IOC and its exchange-side stop trigger on the venue's mark (on the
    loss side, short of liquidation: INV-02, decided by the approval)."""

    instrument: InstrumentKey
    side: Side
    quantity: Decimal
    cap_price: Decimal
    stop_price: Decimal

    def __post_init__(self) -> None:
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


@dataclass(frozen=True, slots=True, kw_only=True)
class LegOrder:
    """One entry or close the coordinator asks of a leg's venue.

    An ENTRY is a capped IOC of origin AI under the pair's TWO_LEG approval (``cap_price`` set);
    an UNWIND or EXIT is a reduce-only close of origin SYSTEM, role lgu, never capped (E14).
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
    """A leg's exchange-side stop: a reduce-only stop of origin SYSTEM on the venue's mark."""

    trade_ref: str
    leg: int
    book: RiskBook
    instrument: InstrumentKey
    side: Side
    quantity: Decimal
    trigger_price: Decimal
    key: DispatchKey
    client_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LegFill:
    """A venue's answer to one write: its outcome and, when KNOWN, the filled coin quantity and
    the average price (a stop's accepted answer fills nothing)."""

    client_id: str
    outcome: LegOutcome
    filled: Decimal = Decimal(0)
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
    """The narrow per-venue port of the coordinator (a VenueBundle of MV21 satisfies it)."""

    async def depth(self, leg: LegPlan) -> Decimal | None:
        """The visible coin quantity on the leg's entry side inside its cap; None if unknown."""
        ...

    async def enter(self, order: LegOrder) -> LegFill:
        """One capped IOC entry, through the ExecEngine under the pair's approval."""
        ...

    async def reduce(self, order: LegOrder) -> LegFill:
        """One reduce-only SYSTEM close (role lgu), through ExecEngine.submit_system."""
        ...

    async def protect(self, stop: LegStop) -> LegFill:
        """Place the leg's exchange-side stop (KNOWN: accepted by the venue)."""
        ...

    async def resolve(self, order: LegOrder) -> LegFill:
        """Query one earlier write by its client id; never sends it again."""
        ...

    async def observe(self, leg: LegPlan, stop: LegStop | None) -> LegView:
        """Read the leg's position, mark, margin, stop and funding terms."""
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


class Pause(Protocol):
    async def pause(self, delay_ns: int) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class LegReport:
    leg: int
    instrument: InstrumentKey
    side: Side
    state: LegState
    filled: Decimal
    unwound: Decimal
    open: Decimal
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


def leg_intent_id(trade_ref: str, leg: int) -> str:
    """The deterministic ``ti_`` intent id of one leg of a pair (restart recomputes it)."""
    if type(trade_ref) is not str or _TRADE_REF.fullmatch(trade_ref) is None:
        raise TwoLegError("trade_ref refused")
    if leg not in {0, 1} or type(leg) is not int:
        raise TwoLegError("leg must be 0 or 1")
    digest = canonical_sha256({"v": 1, "kind": "two_leg", "trade_ref": trade_ref, "leg": leg})
    return "ti_" + crockford_base32(bytes.fromhex(digest))[:CONTENT_ID_CHARS]


def leg_client_id(plan: PairPlan, leg: int, kind: WriteKind, attempt: int) -> str:
    """The deterministic client id of one write (C-01/AMEND4 through exec_ids.client_id)."""
    return _identity(plan, leg, kind, attempt)[0]


def _identity(
    plan: PairPlan, leg: int, kind: WriteKind, attempt: int
) -> tuple[str, DispatchKey, ClientIdRole]:
    if type(attempt) is not int or not 0 <= attempt <= MAX_ATTEMPT:
        raise TwoLegError("attempt out of range")
    purpose, role, key_slice = _KEYS[kind]
    key = DispatchKey(leg_intent_id(plan.trade_ref, leg), purpose, attempt, key_slice)
    segment = plan.legs[leg].instrument.segment
    return client_id(key, role, _BOOK_LETTERS[plan.book], segment, 0), key, role


@dataclass(slots=True)
class _Write:
    kind: WriteKind
    attempt: int
    quantity: Decimal
    client_id: str
    sent_utc_ns: int
    sent_mono_ns: int | None
    outcome: LegOutcome | None = None
    filled: Decimal = Decimal(0)

    @property
    def unresolved(self) -> bool:
        return self.outcome is None or self.outcome is LegOutcome.UNKNOWN


@dataclass(slots=True)
class _Leg:
    plan: LegPlan
    writes: list[_Write] = field(default_factory=list[_Write])
    external: Decimal = Decimal(0)
    stop_verified: bool = False
    terms: FundingTerms | None = None

    def of(self, kind: WriteKind) -> list[_Write]:
        return [write for write in self.writes if write.kind is kind]

    def attempts(self, kind: WriteKind) -> int:
        return len(self.of(kind))

    def filled(self, *kinds: WriteKind) -> Decimal:
        return sum((write.filled for write in self.writes if write.kind in kinds), Decimal(0))

    @property
    def entered(self) -> Decimal:
        return self.filled(WriteKind.ENTRY)

    @property
    def open(self) -> Decimal:
        return max(self.entered - self.filled(*_REDUCING) - self.external, Decimal(0))

    def pending(self, *kinds: WriteKind) -> bool:
        return any(write.unresolved for write in self.writes if write.kind in kinds)

    @property
    def stop(self) -> _Write | None:
        stops = self.of(WriteKind.STOP)
        return stops[-1] if stops else None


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

    @property
    def lead(self) -> int:
        if self.first is None:
            raise TwoLegError("the pair has no first leg")
        return self.first


def _plan_payload(plan: PairPlan) -> list[object]:
    return [
        {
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


def _decode_plan(payload: Mapping[str, object]) -> PairPlan:
    rows = _field(payload, "legs", list)
    if len(rows) != LEG_COUNT or any(not isinstance(row, Mapping) for row in rows):
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: legs")
    try:
        legs = tuple(
            LegPlan(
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


def _kind_text(text: str) -> tuple[str, str]:
    """``two_leg.<trade_ref>.<kind>`` -> (trade_ref, kind)."""
    body = text.removeprefix(JOURNAL_PREFIX)
    trade_ref, dot, kind = body.rpartition(".")
    if not text.startswith(JOURNAL_PREFIX) or not dot or _TRADE_REF.fullmatch(trade_ref) is None:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: action")
    return trade_ref, kind


class TwoLegCoordinator:
    """Legs one approved pair in, protects, watches and exits it (section 4.7, task MV23).

    ``open`` legs a new pair in (and verifies its stops); ``poll`` runs one pass of the legging,
    the watch (coupled, margin, divergence, protection, funding, UNKNOWN hold) or the exit;
    ``restore`` replays the journal after a restart and continues every pair that is not DONE.
    One pair's calls are serialized; nothing here sleeps on the host clock.
    """

    def __init__(  # noqa: PLR0913 - every port is an explicit composition input
        self,
        *,
        venues: Mapping[VenueId, LegVenue],
        journal: PairJournal,
        clock: Clock,
        pause: Pause,
        authority: PairAuthority,
        review: CarryReview,
        alerts: AlertSink,
        keys: TwoLegKeys | None = None,
    ) -> None:
        bound: object = venues
        if not isinstance(bound, Mapping) or any(type(venue) is not VenueId for venue in bound):
            raise TwoLegError("venues must map VenueId to LegVenue")
        self._venues = MappingProxyType(dict(venues))
        self._journal, self._clock, self._pause = journal, clock, pause
        self._authority, self._review, self._alerts = authority, review, alerts
        self._keys = keys if keys is not None else TwoLegKeys()
        if type(self._keys) is not TwoLegKeys:
            raise TwoLegError("keys must be TwoLegKeys")
        self._pairs: dict[str, _Pair] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    # -- public -------------------------------------------------------------------------------

    async def open(self, plan: PairPlan) -> PairReport:
        """Leg a new pair in. A trade_ref that already has rows is a duplicate: nothing is sent
        again and its current report is returned."""
        if type(plan) is not PairPlan:
            raise TwoLegError("plan must be a PairPlan")
        for leg in plan.legs:
            self._venue(leg)
        async with self._lock(plan.trade_ref):
            known = self._pairs.get(plan.trade_ref)
            if known is not None or self._rows(plan.trade_ref):
                known = known or self._replay(plan.trade_ref)
                self._pairs[plan.trade_ref] = known
                return self._report(known)
            first = await self._thinner(plan) if self._authorized(plan.trade_ref) else None
            pair = _Pair(plan, (_Leg(plan.legs[0]), _Leg(plan.legs[1])), first)
            self._pairs[plan.trade_ref] = pair
            self._append(
                pair,
                "open",
                {"book": plan.book.value, "first": first, "legs": _plan_payload(plan)},
            )
            if first is None:
                self._set_phase(pair, PairPhase.DONE, ExitReason.REFUSED)
            await self._advance(pair)
            return self._report(pair)

    async def poll(self, trade_ref: str) -> PairReport:
        """One pass over a known pair (legging, watch or exit)."""
        pair = self._pairs.get(trade_ref)
        if pair is None:
            raise TwoLegError("unknown trade_ref")
        async with self._lock(trade_ref):
            await self._advance(pair)
            return self._report(pair)

    async def restore(self) -> tuple[PairReport, ...]:
        """Restart replay: rebuild every journaled pair, then continue each that is not DONE
        (unknown answers are queried by client id, never sent again)."""
        refs: list[str] = []
        for action, _ in self._journal.rows_with_prefix(JOURNAL_PREFIX):
            trade_ref = _kind_text(action)[0]
            if trade_ref not in refs:
                refs.append(trade_ref)
        reports: list[PairReport] = []
        for trade_ref in refs:
            async with self._lock(trade_ref):
                pair = self._pairs.get(trade_ref) or self._replay(trade_ref)
                self._pairs[trade_ref] = pair
                await self._advance(pair)
                reports.append(self._report(pair))
        return tuple(reports)

    def report(self, trade_ref: str) -> PairReport:
        pair = self._pairs.get(trade_ref)
        if pair is None:
            raise TwoLegError("unknown trade_ref")
        return self._report(pair)

    # -- the steps ----------------------------------------------------------------------------

    async def _advance(self, pair: _Pair) -> None:
        if pair.phase is PairPhase.LEGGING:
            await self._legging(pair)
        if pair.phase in {PairPhase.OPEN, PairPhase.HOLDING}:
            await self._watch(pair)
        if pair.phase is PairPhase.EXITING:
            await self._exit(pair)

    async def _thinner(self, plan: PairPlan) -> int | None:
        """The leg whose venue shows the smaller visible depth inside its cap goes first (leg 0
        on a tie); None (nothing is sent) when a depth is unknown."""
        depths: list[Decimal] = []
        for leg in plan.legs:
            depth = await self._venue(leg).depth(leg)
            if type(depth) is not Decimal or not depth.is_finite() or depth < 0:
                return None
            depths.append(depth)
        return 1 if depths[1] < depths[0] else 0

    async def _legging(self, pair: _Pair) -> None:
        if pair.first is None:
            self._set_phase(pair, PairPhase.DONE, ExitReason.REFUSED)
            return
        lead_index, follow_index = pair.first, 1 - pair.first
        lead, follow = pair.legs[lead_index], pair.legs[follow_index]
        for index in (lead_index, follow_index):
            await self._settle_unknown(pair, index, *_FILLING)
        if not lead.of(WriteKind.ENTRY):
            if not self._authorized(pair.plan.trade_ref):
                self._set_phase(pair, PairPhase.DONE, ExitReason.REFUSED)
                return
            await self._enter(pair, lead_index, lead.plan.quantity)
            await self._resolve_entry(pair, lead_index)
        if lead.pending(WriteKind.ENTRY):
            return
        if lead.entered == 0:
            self._set_phase(pair, PairPhase.DONE, ExitReason.NO_FILL)
            return
        await self._protect(pair, lead_index)
        await self._second_leg(pair, lead, follow_index)
        await self._balance(pair)
        if follow.open > 0:
            await self._protect(pair, follow_index)
        self._after_legging(pair)

    async def _second_leg(self, pair: _Pair, lead: _Leg, follow_index: int) -> None:
        """The second leg for EXACTLY the first leg's filled quantity (M23-3), within the leg
        timeout; a NOT_SENT answer is decided again under the next attempt while time remains,
        an unknown one is queried until the window closes."""
        follow = pair.legs[follow_index]
        while _may_enter(follow):
            if self._expired(pair) or not self._authorized(pair.plan.trade_ref):
                return
            fill = await self._enter(pair, follow_index, lead.entered)
            if fill is None or fill.outcome is not LegOutcome.NOT_SENT:
                break
            await self._wait()
        await self._resolve_entry(pair, follow_index)

    async def _resolve_entry(self, pair: _Pair, index: int) -> None:
        """Query an unanswered entry until it is known or the second-leg window closes."""
        while pair.legs[index].pending(WriteKind.ENTRY) and not self._expired(pair):
            await self._wait()
            await self._settle_unknown(pair, index, WriteKind.ENTRY)

    def _after_legging(self, pair: _Pair) -> None:
        lead, follow = pair.legs[pair.lead], pair.legs[1 - pair.lead]
        if any(leg.pending(*_FILLING) for leg in pair.legs):
            return
        if lead.open == 0 and follow.open == 0:
            self._set_phase(pair, PairPhase.DONE, ExitReason.SHORTFALL)
        elif lead.open == 0 or follow.open == 0:
            self._set_phase(pair, PairPhase.EXITING, ExitReason.SHORTFALL)
        else:
            self._set_phase(pair, PairPhase.OPEN, None)

    async def _balance(self, pair: _Pair) -> None:
        """Unwind the excess of the larger leg over the other at once (lgu, SYSTEM). A leg whose
        own close is still unanswered is not unwound again; the other leg's unanswered entry
        counts as unfilled until it is known (a late fill is then the excess)."""
        for index in (pair.lead, 1 - pair.lead):
            leg, other = pair.legs[index], pair.legs[1 - index]
            if leg.pending(*_REDUCING) or leg.pending(WriteKind.ENTRY):
                continue
            excess = leg.open - other.open
            if excess > 0:
                await self._unwind(pair, index, excess)

    async def _unwind(self, pair: _Pair, index: int, quantity: Decimal) -> None:
        """The shortfall unwind: reduce-only, origin SYSTEM, role lgu, at once. It consults no
        authority, brain or review port: it never waits for a brain (M23-1)."""
        await self._reduce(pair, index, quantity, WriteKind.UNWIND)

    async def _watch(self, pair: _Pair) -> None:
        views = await self._observe(pair)
        if await self._held(pair, views):
            return
        for index in range(LEG_COUNT):
            await self._settle_unknown(pair, index, *_FILLING)
        if self._broken(pair, views):
            self._start_exit(pair, ExitReason.COUPLED)
        elif any(
            view.margin_ratio is not None and view.margin_ratio < self._keys.margin_exit_multiple
            for view in views
        ):
            self._start_exit(pair, ExitReason.MARGIN)
        elif self._diverged(pair, views):
            self._start_exit(pair, ExitReason.DIVERGENCE)
        elif not await self._protected(pair, views):
            self._start_exit(pair, ExitReason.UNPROTECTED)
        elif not await self._funding(pair, views):
            self._start_exit(pair, ExitReason.FUNDING)
        else:
            await self._balance(pair)

    async def _observe(self, pair: _Pair) -> list[LegView]:
        return [await self._view(pair, index) for index in range(LEG_COUNT)]

    async def _view(self, pair: _Pair, index: int) -> LegView:
        leg = pair.legs[index]
        stop = leg.stop
        current = None if stop is None else self._stop_order(pair, index, stop.attempt)
        view = await self._venue(leg.plan).observe(leg.plan, current)
        if type(view) is not LegView:
            raise TwoLegError("observe must answer a LegView")
        return view

    async def _held(self, pair: _Pair, views: list[LegView]) -> bool:
        """An UNKNOWN venue holds the pair (the healthy leg is held); after unknown_hold_s he is
        alerted once. Back to OPEN when every venue is CONNECTED again."""
        now = self._clock.now_utc_ns()
        if all(view.health is VenueHealth.CONNECTED for view in views):
            if pair.phase is PairPhase.HOLDING:
                self._append(pair, "hold", {"since_utc_ns": None})
                pair.hold_since_utc_ns = None
                self._set_phase(pair, PairPhase.OPEN, None)
            return False
        if pair.hold_since_utc_ns is None:
            self._append(pair, "hold", {"since_utc_ns": now})
            pair.hold_since_utc_ns = now
            self._set_phase(pair, PairPhase.HOLDING, None)
        elif (
            not pair.alerted
            and now - pair.hold_since_utc_ns >= self._keys.unknown_hold_s * NS_PER_S
        ):
            self._append(pair, "alert", {"code": AlertCode.UNKNOWN_HOLD.value})
            pair.alerted = True
            self._alerts.alert(pair.plan.trade_ref, AlertCode.UNKNOWN_HOLD)
        return True

    def _broken(self, pair: _Pair, views: list[LegView]) -> bool:
        """The coupled exit (M23-2): a leg whose observed position is smaller than its record was
        stopped, liquidated, ADL'd or closed outside the coordinator; the reduction is journaled
        and both legs close."""
        broken = False
        for index, view in enumerate(views):
            broken = self._sync(pair, index, view) or broken
        return broken

    def _sync(self, pair: _Pair, index: int, view: LegView) -> bool:
        """Journal a reduction made outside the coordinator; never while one of its own writes
        on the leg is unanswered (that write may be the reduction)."""
        leg = pair.legs[index]
        observed = self._held_quantity(leg, view)
        if observed is None or observed >= leg.open or leg.pending(*_FILLING):
            return False
        self._external(pair, index, leg.open - observed)
        return True

    @staticmethod
    def _held_quantity(leg: _Leg, view: LegView) -> Decimal | None:
        """The observed coin size on the leg's side (0 when flat or on the other side)."""
        if view.position is None:
            return None
        signed = view.position if leg.plan.side is Side.BUY else -view.position
        return max(signed, Decimal(0))

    def _diverged(self, pair: _Pair, views: list[LegView]) -> bool:
        marks = {leg.plan.side: view.mark for leg, view in zip(pair.legs, views, strict=True)}
        long_mark, short_mark = marks.get(Side.BUY), marks.get(Side.SELL)
        if long_mark is None or short_mark is None or long_mark <= 0 or short_mark <= 0:
            return False
        return abs(long_mark / short_mark - 1) >= self._keys.max_divergence

    async def _protected(self, pair: _Pair, views: list[LegView]) -> bool:
        """INV-01: every open leg's stop rests on the exchange. A stop not verified within
        stop_verify_ms of its send is placed again while attempts remain; then False."""
        for index, (leg, view) in enumerate(zip(pair.legs, views, strict=True)):
            stop = leg.stop
            if leg.open == 0:
                continue
            if view.stop_live is True and stop is not None:
                if not leg.stop_verified:
                    self._append(pair, "verified", {"leg": index, "client_id": stop.client_id})
                    leg.stop_verified = True
                continue
            if leg.stop_verified and view.stop_live is False:
                # The stop left the book while the position stayed: protect it again.
                self._append(pair, "unverified", {"leg": index})
                leg.stop_verified = False
                stop = None
            if not leg.stop_verified and self._stop_due(stop):
                if leg.attempts(WriteKind.STOP) >= self._keys.stop_attempts:
                    return False
                await self._protect(pair, index, renew=True)
        return True

    def _stop_due(self, stop: _Write | None) -> bool:
        """No stop, an unsent one, or one not verified within stop_verify_ms of its send."""
        if stop is None or stop.outcome is LegOutcome.NOT_SENT:
            return True
        waited = self._clock.now_utc_ns() - stop.sent_utc_ns
        return waited >= self._keys.stop_verify_ms * NS_PER_MS

    async def _funding(self, pair: _Pair, views: list[LegView]) -> bool:
        """A funding interval or cap change asks CarryReview at the next funding time; False
        when it refuses the carry. The first terms seen are the baseline."""
        now = self._clock.now_utc_ns()
        for index, (leg, view) in enumerate(zip(pair.legs, views, strict=True)):
            if view.funding is None:
                continue
            if leg.terms is None:
                self._terms(pair, index, view.funding)
            elif view.funding != leg.terms and pair.review_due_utc_ns is None:
                due = view.next_funding_utc_ns if view.next_funding_utc_ns is not None else now
                self._append(pair, "review", {"due_utc_ns": due})
                pair.review_due_utc_ns = due
        review_due = pair.review_due_utc_ns
        current = tuple(view.funding for view in views)
        if review_due is None or now < review_due or current[0] is None or current[1] is None:
            return True
        verdict = await self._review.review(pair.plan.trade_ref, (current[0], current[1]))
        if verdict is None:
            return True
        if verdict is not True:
            return False
        for index, terms in enumerate(current):
            if terms is not None:
                self._terms(pair, index, terms)
        self._append(pair, "review", {"due_utc_ns": None})
        pair.review_due_utc_ns = None
        return True

    def _start_exit(self, pair: _Pair, reason: ExitReason) -> None:
        self._set_phase(pair, PairPhase.EXITING, reason)

    async def _exit(self, pair: _Pair) -> None:
        """Close every open leg (reduce-only, SYSTEM, lgu) on a CONNECTED venue; DONE when both
        are flat with no answer outstanding. An UNKNOWN venue's leg waits for the next pass."""
        for index, leg in enumerate(pair.legs):
            view = await self._view(pair, index)
            if view.health is not VenueHealth.CONNECTED:
                continue
            await self._settle_unknown(pair, index, *_FILLING)
            self._sync(pair, index, view)
            if leg.open > 0 and not leg.pending(*_FILLING):
                await self._reduce(pair, index, leg.open, WriteKind.EXIT)
        if all(leg.open == 0 and not leg.pending(*_FILLING) for leg in pair.legs):
            self._set_phase(pair, PairPhase.DONE, pair.reason)

    # -- writes -------------------------------------------------------------------------------

    async def _enter(self, pair: _Pair, index: int, quantity: Decimal) -> LegFill | None:
        return await self._send(pair, index, WriteKind.ENTRY, quantity)

    async def _reduce(
        self, pair: _Pair, index: int, quantity: Decimal, kind: WriteKind
    ) -> LegFill | None:
        return await self._send(pair, index, kind, quantity)

    async def _send(
        self, pair: _Pair, index: int, kind: WriteKind, quantity: Decimal
    ) -> LegFill | None:
        """Write-ahead "sent", one venue write, then "result". None: no attempt left."""
        leg = pair.legs[index]
        order = self._next_order(pair, index, kind, quantity)
        if order is None:
            return None
        write = self._sent(pair, index, kind, order.client_id, quantity)
        venue = self._venue(leg.plan)
        fill = await (venue.enter(order) if kind is WriteKind.ENTRY else venue.reduce(order))
        self._settle(pair, index, write, fill)
        return fill

    async def _protect(self, pair: _Pair, index: int, *, renew: bool = False) -> None:
        """Place the leg's stop for its open quantity on its first fill (INV-01); ``renew``
        places a new attempt after a missing or unverified one."""
        leg = pair.legs[index]
        if leg.open == 0 or (leg.stop is not None and not renew):
            return
        attempt = leg.attempts(WriteKind.STOP)
        if attempt >= self._keys.stop_attempts:
            return
        stop = self._stop_order(pair, index, attempt, leg.open)
        write = self._sent(pair, index, WriteKind.STOP, stop.client_id, stop.quantity)
        fill = await self._venue(leg.plan).protect(stop)
        self._settle(pair, index, write, fill)

    async def _settle_unknown(self, pair: _Pair, index: int, *kinds: WriteKind) -> None:
        """Query every unanswered write of ``kinds`` by its client id (restart, lost answers)."""
        leg = pair.legs[index]
        for write in [write for write in leg.writes if write.kind in kinds and write.unresolved]:
            order = self._order(pair, index, write.kind, write.attempt, write.quantity)
            fill = await self._venue(leg.plan).resolve(order)
            if type(fill) is LegFill and fill.outcome is not LegOutcome.UNKNOWN:
                self._settle(pair, index, write, fill)

    def _next_order(
        self, pair: _Pair, index: int, kind: WriteKind, quantity: Decimal
    ) -> LegOrder | None:
        attempt = pair.legs[index].attempts(kind)
        if attempt >= self._keys.write_attempts:
            if (index, kind) not in pair.exhausted:
                pair.exhausted.add((index, kind))
                self._append(pair, "alert", {"code": AlertCode.ATTEMPTS.value})
                self._alerts.alert(pair.plan.trade_ref, AlertCode.ATTEMPTS)
            return None
        return self._order(pair, index, kind, attempt, quantity)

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

    def _stop_order(
        self, pair: _Pair, index: int, attempt: int, quantity: Decimal | None = None
    ) -> LegStop:
        leg = pair.legs[index]
        cid, key, _ = _identity(pair.plan, index, WriteKind.STOP, attempt)
        if quantity is None:
            quantity = next(
                write.quantity for write in leg.of(WriteKind.STOP) if write.attempt == attempt
            )
        return LegStop(
            trade_ref=pair.plan.trade_ref,
            leg=index,
            book=pair.plan.book,
            instrument=leg.plan.instrument,
            side=leg.plan.closing_side,
            quantity=quantity,
            trigger_price=leg.plan.stop_price,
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
        self, pair: _Pair, index: int, kind: WriteKind, cid: str, quantity: Decimal
    ) -> _Write:
        leg = pair.legs[index]
        write = _Write(
            kind,
            leg.attempts(kind),
            quantity,
            cid,
            self._clock.now_utc_ns(),
            self._clock.monotonic_ns(),
        )
        self._append(
            pair,
            "sent",
            {
                "leg": index,
                "kind": kind.value,
                "attempt": write.attempt,
                "quantity": str(quantity),
                "client_id": cid,
                "at_utc_ns": write.sent_utc_ns,
            },
        )
        leg.writes.append(write)
        return write

    def _settle(self, pair: _Pair, index: int, write: _Write, fill: LegFill) -> None:
        if type(fill) is not LegFill or fill.client_id != write.client_id:
            raise TwoLegError("the venue answered another write")
        filled = _decimal(fill.filled, "filled", positive=False)
        if filled > write.quantity or (write.kind is WriteKind.STOP and filled != 0):
            raise TwoLegError("the venue answered more than the write's quantity")
        if fill.outcome is not LegOutcome.KNOWN and filled != 0:
            raise TwoLegError("an unknown or unsent write has no fill")
        self._append(
            pair,
            "result",
            {
                "leg": index,
                "client_id": write.client_id,
                "outcome": fill.outcome.value,
                "filled": str(filled),
                "price": None if fill.price is None else str(fill.price),
            },
        )
        write.outcome, write.filled = fill.outcome, filled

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

    def _replay(self, trade_ref: str) -> _Pair:
        """Fold the journaled rows of one pair back into its state (restart replay)."""
        rows = self._rows(trade_ref)
        if not rows or _kind_text(rows[0][0])[1] != "open":
            raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: no open row")
        head = rows[0][1]
        plan = _decode_plan(head)
        pair = _Pair(plan, (_Leg(plan.legs[0]), _Leg(plan.legs[1])), _optional_int(head, "first"))
        for action, payload in rows[1:]:
            if _field(payload, "trade_ref", str) != trade_ref:
                raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: trade_ref")
            folder = _FOLDERS.get(_kind_text(action)[1])
            if folder is None:
                raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: kind")
            folder(pair, payload)
        return pair

    # -- helpers ------------------------------------------------------------------------------

    def _lock(self, trade_ref: str) -> asyncio.Lock:
        return self._locks.setdefault(trade_ref, asyncio.Lock())

    def _venue(self, leg: LegPlan) -> LegVenue:
        venue = self._venues.get(leg.venue)
        if venue is None:
            raise TwoLegError(f"no LegVenue bound for {leg.venue.value}")
        return venue

    def _authorized(self, trade_ref: str) -> bool:
        return self._authority.valid(trade_ref, self._clock.now_utc_ns()) is True

    def _expired(self, pair: _Pair) -> bool:
        """The second-leg window (leg_timeout_ms from the first leg's send) is over. In this
        process the monotonic clock judges it; after a restart, the UTC time of the send."""
        sent = pair.legs[pair.lead].of(WriteKind.ENTRY)[0]
        limit = self._keys.leg_timeout_ms * NS_PER_MS
        if sent.sent_mono_ns is not None:
            return self._clock.monotonic_ns() - sent.sent_mono_ns >= limit
        return self._clock.now_utc_ns() - sent.sent_utc_ns >= limit

    async def _wait(self) -> None:
        await self._pause.pause(self._keys.resolve_interval_ms * NS_PER_MS)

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
                    stop_verified=leg.stop_verified,
                )
                for index, leg in enumerate(pair.legs)
            ),
            alerted=pair.alerted,
        )


def _may_enter(leg: _Leg) -> bool:
    """No entry yet, or the last one definitively not sent (decided again, next attempt)."""
    entries = leg.of(WriteKind.ENTRY)
    return not entries or entries[-1].outcome is LegOutcome.NOT_SENT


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


# -- replay folders (one per row kind) -----------------------------------------------------------


def _fold_sent(pair: _Pair, payload: Mapping[str, object]) -> None:
    index = _leg_index(payload)
    leg = pair.legs[index]
    kind = WriteKind(_field(payload, "kind", str))
    attempt = _field(payload, "attempt", int)
    if attempt != leg.attempts(kind):
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: attempt")
    cid = _field(payload, "client_id", str)
    if cid != leg_client_id(pair.plan, index, kind, attempt):
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: client_id")
    sent = _field(payload, "at_utc_ns", int)
    leg.writes.append(_Write(kind, attempt, _number(payload, "quantity"), cid, sent, None))


def _fold_result(pair: _Pair, payload: Mapping[str, object]) -> None:
    leg = pair.legs[_leg_index(payload)]
    cid = _field(payload, "client_id", str)
    write = next((row for row in reversed(leg.writes) if row.client_id == cid), None)
    if write is None:
        raise TwoLegError("TWO_LEG_JOURNAL_REFUSED: result without a sent row")
    write.outcome = LegOutcome(_field(payload, "outcome", str))
    write.filled = _number(payload, "filled")


def _fold_phase(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.phase = PairPhase(_field(payload, "phase", str))
    reason = payload.get("reason")
    pair.reason = None if reason is None else ExitReason(_field(payload, "reason", str))


def _fold_verified(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.legs[_leg_index(payload)].stop_verified = True


def _fold_unverified(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.legs[_leg_index(payload)].stop_verified = False


def _fold_external(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.legs[_leg_index(payload)].external += _number(payload, "quantity")


def _fold_hold(pair: _Pair, payload: Mapping[str, object]) -> None:
    pair.hold_since_utc_ns = _optional_int(payload, "since_utc_ns")


def _fold_alert(pair: _Pair, payload: Mapping[str, object]) -> None:
    if AlertCode(_field(payload, "code", str)) is AlertCode.UNKNOWN_HOLD:
        pair.alerted = True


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
    "ExitReason",
    "FundingTerms",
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
    "Pause",
    "TwoLegCoordinator",
    "TwoLegError",
    "TwoLegKeys",
    "VenueHealth",
    "WriteKind",
    "leg_client_id",
    "leg_intent_id",
)
