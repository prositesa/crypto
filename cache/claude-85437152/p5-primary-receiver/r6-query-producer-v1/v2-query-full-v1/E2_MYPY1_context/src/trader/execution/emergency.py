"""P5 E16 the M§54 procedures of plan 7.7, over ExecEngine-compatible injected ports.

- Emergency Stop: (1) live_authorized false and the USER_STOP trip; (2) list both stores and
  cancel our entry-type orders by id; (3) keep verified protection; (4) a reduce-only MARKET
  close (role emg) of every position whose protection is unverified.
- Close All: (1) cancel entries; (2) a reduce-only MARKET close of abs(positionAmt) per symbol,
  largest notional first (role kfl); (3) ``flat_reads`` flat reads (recon.flat_reads, 2);
  (4) cancel leftover protection by id.
- Cancel Orders: our entry types (ent, add, rpl, man) by id only; never a bulk cancel, never a
  foreign order, never another book's order.
- protect_all: verified protection is kept; an unverified position gets a stop ONLY at a level
  the caller read from the durable state, else the reduce-only close: a stop level is never
  invented without the DB (RC-E01).

Every step is journaled BEFORE it acts (journal before effect) under a deterministic step id, so
a procedure is idempotent and restartable: a finished step is never repeated, and a step that was
begun but never finished is UNKNOWN, resolved by query and never resent (INV-08; RC-FT25: a
restart resumes from a fresh listing, with no over-close). A close always takes its quantity
from a fresh listing and is reduce-only. The ports are the ExecEngine's safety dispatch (one
SYSTEM safety intent per step, the composition's journal chain with its EmergencyJournal fallback
as the safety exit), the fresh exchange listing and the stop-live hook. This module imports no
Store, OMS, bus, recon, risk engine or satellite (AR-P-05-DISPATCH, EX-T06 / RC-14).

A step carries everything its venue request needs: the listing segment (ContractVenue), the book,
and for a cancel the order's store and OUR client id (plan 4.4 WRITE_TABLE: a cancel goes by
origClientOrderId or clientAlgoId, in the store the order lives in). ``step_intent`` turns a step
into the exact venue_models request inside an exec_plan SystemIntent, with a deterministic
intent id (trigger_ref = the job kind and the step id), so a restart re-derives the same client
id and a step is never sent twice under another id (RC-FT25.e3).
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from itertools import chain
from typing import Final, Literal, Protocol

from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderKind, PositionSide, Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
    client_id,
)
from trader_domain.exec_plan import SystemIntent, system_intent
from trader_domain.guard_wire import GateEnvelope
from trader_domain.risk_intent import IntentAction, IntentKey, RiskBook, trade_intent_id
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderType,
    RespType,
    StpMode,
    VenueScope,
    WorkingType,
)
from trader_domain.venues import SEGMENTS_OF, InstrumentKey, VenueId, venue_of

ENTRY_ROLES: Final = frozenset(
    {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL, ClientIdRole.MAN}
)
PROTECTIVE_ROLES: Final = frozenset({ClientIdRole.STP, ClientIdRole.TKP, ClientIdRole.TRL})
CLOSE_ROLES: Final = frozenset({ClientIdRole.EMG, ClientIdRole.KFL})
_ROLE_CHARS: Final = 3
BEGUN: Final = "BEGUN"
# The largest-first tie-break order: every listing segment, venue by venue in member order (the
# total SEGMENTS_OF table; only the vocabulary iterates ContractVenue itself, VEN-2).
_SEGMENT_ORDER: Final = tuple(chain.from_iterable(SEGMENTS_OF.values()))
# The strategy version of every emergency SYSTEM intent (an identity input only).
EMERGENCY_STRATEGY: Final = "sys_emergency@v1.0#00000e16"
_BOOKS: Final = {
    BookLetter.LIVE: RiskBook.LIVE,
    BookLetter.PAPER: RiskBook.PAPER,
    BookLetter.SIMULATION: RiskBook.SIMULATION,
    BookLetter.BACKTEST: RiskBook.BACKTEST,
}


class EmergencyError(ValueError):
    """Malformed procedure input; nothing is acted on from it."""


class ProcedureKind(StrEnum):
    EMERGENCY_STOP = "EMERGENCY_STOP"
    CLOSE_ALL = "CLOSE_ALL"
    CANCEL_ENTRIES = "CANCEL_ENTRIES"
    PROTECT_ALL = "PROTECT_ALL"


class StepKind(StrEnum):
    STOP_LIVE = "STOP_LIVE"
    CANCEL_ENTRY = "CANCEL_ENTRY"
    PROTECT = "PROTECT"
    REDUCE_CLOSE = "REDUCE_CLOSE"
    CANCEL_LEFTOVER = "CANCEL_LEFTOVER"


class StepOutcome(StrEnum):
    """DONE: accepted/filled/cancelled; GONE: nothing left to act on; UNKNOWN: by query only."""

    DONE = "DONE"
    GONE = "GONE"
    NOT_SENT = "NOT_SENT"
    UNKNOWN = "UNKNOWN"


class ProcedureStatus(StrEnum):
    COMPLETE = "COMPLETE"
    NOT_FLAT = "NOT_FLAT"
    UNRESOLVED = "UNRESOLVED"


def own_role(client_id: str | None) -> tuple[ClientIdRole, BookLetter] | None:
    """Role and book of OUR client id; None for every foreign or malformed id."""
    if client_id is None or classify_client_id(client_id) is not Ownership.OWN:
        return None
    return ClientIdRole(client_id[:_ROLE_CHARS]), BookLetter(client_id[_ROLE_CHARS])


def _text(value: object, name: str) -> str:
    if type(value) is not str or not value or not value.isascii() or not value.isprintable():
        raise EmergencyError(f"{name} must be printable ASCII text")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class ListedOrder:
    """One working order as listed from the exchange: its listing segment and its store."""

    segment: ContractVenue
    symbol: str
    order_id: str
    client_id: str | None
    store: OrderKind

    def __post_init__(self) -> None:
        if type(self.segment) is not ContractVenue or type(self.store) is not OrderKind:
            raise EmergencyError("ListedOrder needs a ContractVenue segment and an OrderKind")
        _text(self.symbol, "symbol")
        _text(self.order_id, "order_id")
        if self.client_id is not None:
            _text(self.client_id, "client_id")

    @property
    def venue(self) -> VenueId:
        return venue_of(self.segment)

    @property
    def role(self) -> tuple[ClientIdRole, BookLetter] | None:
        return own_role(self.client_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class ListedPosition:
    """One non-zero position as listed from the exchange, with its protection verdict."""

    segment: ContractVenue
    symbol: str
    side: PositionSide
    quantity: Decimal
    notional_usd: Decimal
    protection_verified: bool

    def __post_init__(self) -> None:
        if type(self.segment) is not ContractVenue:
            raise EmergencyError("segment must be a ContractVenue")
        _text(self.symbol, "symbol")
        if self.side not in {PositionSide.LONG, PositionSide.SHORT}:
            raise EmergencyError("a listed position is LONG or SHORT")
        for value in (self.quantity, self.notional_usd):
            if type(value) is not Decimal or not value.is_finite() or value < 0:
                raise EmergencyError("quantity and notional are finite non-negative Decimals")
        if self.quantity == 0:
            raise EmergencyError("a listed position has a non-zero quantity")
        if type(self.protection_verified) is not bool:
            raise EmergencyError("protection_verified is a native bool")

    @property
    def venue(self) -> VenueId:
        return venue_of(self.segment)

    @property
    def instrument(self) -> tuple[ContractVenue, str]:
        return self.segment, self.symbol


@dataclass(frozen=True, slots=True, kw_only=True)
class AccountListing:
    """A fresh listing of both stores and the positions, from the exchange (never core.db)."""

    orders: tuple[ListedOrder, ...]
    positions: tuple[ListedPosition, ...]

    def __post_init__(self) -> None:
        if type(self.orders) is not tuple or any(type(o) is not ListedOrder for o in self.orders):
            raise EmergencyError("orders must be a tuple of ListedOrder")
        if type(self.positions) is not tuple or any(
            type(p) is not ListedPosition for p in self.positions
        ):
            raise EmergencyError("positions must be a tuple of ListedPosition")


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcedureStep:
    """One journaled step; its id is the same after a restart of the same run.

    ``segment`` and ``book`` name the venue scope; a cancel also carries the order's ``store``
    and OUR ``client_id`` (the cancel target), a close or a protection its ``quantity`` from the
    fresh listing.
    """

    run_id: str
    procedure: ProcedureKind
    kind: StepKind
    book: BookLetter
    segment: ContractVenue | None
    symbol: str | None
    order_id: str | None
    client_id: str | None
    store: OrderKind | None
    quantity: Decimal | None
    attempt: int

    def __post_init__(self) -> None:
        if type(self.book) is not BookLetter:
            raise EmergencyError("a step names its BookLetter")
        if self.segment is not None and type(self.segment) is not ContractVenue:
            raise EmergencyError("a step segment is a ContractVenue")
        if self.store is not None and type(self.store) is not OrderKind:
            raise EmergencyError("a step store is an OrderKind")
        if type(self.attempt) is not int or self.attempt < 1:
            raise EmergencyError("a step attempt is a native int >= 1")

    @property
    def venue(self) -> VenueId | None:
        return None if self.segment is None else venue_of(self.segment)

    @property
    def step_id(self) -> str:
        return canonical_sha256(
            {
                "v": 2,
                "run_id": self.run_id,
                "procedure": self.procedure.value,
                "kind": self.kind.value,
                "book": self.book.value,
                "segment": None if self.segment is None else self.segment.value,
                "symbol": self.symbol,
                "order_id": self.order_id,
                "client_id": self.client_id,
                "store": None if self.store is None else self.store.value,
                "attempt": self.attempt,
            }
        )


class EmergencyReads(Protocol):
    """A FRESH listing from the exchange: both order stores and the positions."""

    async def listing(self, *, deadline_ns: int) -> AccountListing: ...


class EmergencyActions(Protocol):
    """The ExecEngine's safety dispatch: one SYSTEM safety intent per step, keyed by step id.

    Purposes: CANCEL_ENTRY (cancel_by_id of an entry), CLEANUP (leftover protection),
    EMERGENCY (role emg) or KILL_FLATTEN (role kfl) for reduce_close, PROTECT_STOP for protect.
    The dispatch never resends a key and journals as a safety exit (EmergencyJournal fallback).
    """

    async def cancel_by_id(self, step: ProcedureStep, *, deadline_ns: int) -> StepOutcome: ...

    async def reduce_close(
        self, step: ProcedureStep, *, side: PositionSide, role: ClientIdRole, deadline_ns: int
    ) -> StepOutcome: ...

    async def protect(
        self, step: ProcedureStep, *, side: PositionSide, stop_price: Decimal, deadline_ns: int
    ) -> StepOutcome: ...


class StepJournal(Protocol):
    """Records each step before it acts. ``begin`` raises when no sink could record it."""

    def begin(self, step: ProcedureStep) -> None: ...

    def finish(self, step: ProcedureStep, outcome: StepOutcome) -> None: ...

    def state(self, step_id: str) -> StepOutcome | Literal["BEGUN"] | None: ...


class LiveStopper(Protocol):
    """Emergency Stop step 1: live_authorized false and the USER_STOP trip (P4)."""

    def stop(self, *, actor: str) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class RunRef:
    """The procedure run (restart it with the same id to resume) and who asked for it."""

    run_id: str
    actor: str

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.actor, "actor")


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcedureReport:
    procedure: ProcedureKind
    run_id: str
    status: ProcedureStatus
    steps: tuple[tuple[ProcedureStep, StepOutcome], ...]
    kept_protected: tuple[tuple[ContractVenue, str], ...]
    flat: bool | None


type StopLevels = Mapping[tuple[ContractVenue, str], Decimal]


def _largest_first(position: ListedPosition) -> tuple[Decimal, int, str]:
    return (-position.notional_usd, _SEGMENT_ORDER.index(position.segment), position.symbol)


class EmergencyProcedures:
    """The 7.7 procedures; every effect goes through ``actions`` after ``journal.begin``."""

    def __init__(
        self,
        *,
        reads: EmergencyReads,
        actions: EmergencyActions,
        journal: StepJournal,
        stopper: LiveStopper,
        flat_reads: int,
        max_close_attempts: int,
        book: BookLetter = BookLetter.LIVE,
    ) -> None:
        if any(port is None for port in (reads, actions, journal, stopper)):
            raise EmergencyError("every emergency port is required")
        for value in (flat_reads, max_close_attempts):
            if type(value) is not int or value < 1:
                raise EmergencyError("flat_reads and max_close_attempts are native ints >= 1")
        if type(book) is not BookLetter:
            raise EmergencyError("the procedures act on one BookLetter")
        self._book = book
        self._reads = reads
        self._actions = actions
        self._journal = journal
        self._stopper = stopper
        self._flat_reads = flat_reads
        self._max_close_attempts = max_close_attempts

    # ----- one step ---------------------------------------------------------------------------

    async def _step(
        self, step: ProcedureStep, act: Callable[[], Awaitable[StepOutcome]]
    ) -> StepOutcome:
        state = self._journal.state(step.step_id)
        if type(state) is StepOutcome:
            return state
        if state == BEGUN:
            return StepOutcome.UNKNOWN
        try:
            self._journal.begin(step)
        except Exception:  # noqa: BLE001 - journal before effect: unrecorded means unsent
            return StepOutcome.NOT_SENT
        try:
            outcome = await act()
        except Exception:  # noqa: BLE001 - an unclear send is UNKNOWN, resolved by query only
            outcome = StepOutcome.UNKNOWN
        if type(outcome) is not StepOutcome:
            outcome = StepOutcome.UNKNOWN
        try:
            self._journal.finish(step, outcome)
        except Exception:  # noqa: BLE001 - left BEGUN: a restart reads it as UNKNOWN, no resend
            return outcome
        return outcome

    def _for_order(
        self, run: RunRef, procedure: ProcedureKind, kind: StepKind, order: ListedOrder
    ) -> ProcedureStep:
        return ProcedureStep(
            run_id=run.run_id,
            procedure=procedure,
            kind=kind,
            book=self._book,
            segment=order.segment,
            symbol=order.symbol,
            order_id=order.order_id,
            client_id=order.client_id,
            store=order.store,
            quantity=None,
            attempt=1,
        )

    def _for_position(
        self,
        run: RunRef,
        procedure: ProcedureKind,
        kind: StepKind,
        position: ListedPosition,
        *,
        attempt: int,
    ) -> ProcedureStep:
        return ProcedureStep(
            run_id=run.run_id,
            procedure=procedure,
            kind=kind,
            book=self._book,
            segment=position.segment,
            symbol=position.symbol,
            order_id=None,
            client_id=None,
            store=None,
            quantity=position.quantity,
            attempt=attempt,
        )

    async def _listing(self, deadline_ns: int) -> AccountListing:
        listing = await self._reads.listing(deadline_ns=deadline_ns)
        if type(listing) is not AccountListing:
            raise EmergencyError("the listing port returned no AccountListing")
        return listing

    async def _cancel_by_role(
        self,
        run: RunRef,
        procedure: ProcedureKind,
        kind: StepKind,
        orders: tuple[ListedOrder, ...],
        *,
        deadline_ns: int,
    ) -> list[tuple[ProcedureStep, StepOutcome]]:
        roles = ENTRY_ROLES if kind is StepKind.CANCEL_ENTRY else PROTECTIVE_ROLES
        done: list[tuple[ProcedureStep, StepOutcome]] = []
        for order in orders:
            ours = order.role
            if ours is None or ours[0] not in roles or ours[1] is not self._book:
                continue
            step = self._for_order(run, procedure, kind, order)

            async def act(step: ProcedureStep = step) -> StepOutcome:
                return await self._actions.cancel_by_id(step, deadline_ns=deadline_ns)

            done.append((step, await self._step(step, act)))
        return done

    async def _reduce(
        self,
        run: RunRef,
        procedure: ProcedureKind,
        position: ListedPosition,
        role: ClientIdRole,
        *,
        attempt: int,
        deadline_ns: int,
    ) -> tuple[ProcedureStep, StepOutcome]:
        step = self._for_position(run, procedure, StepKind.REDUCE_CLOSE, position, attempt=attempt)

        async def act() -> StepOutcome:
            return await self._actions.reduce_close(
                step, side=position.side, role=role, deadline_ns=deadline_ns
            )

        return step, await self._step(step, act)

    # ----- the procedures ---------------------------------------------------------------------

    async def cancel_entries(self, run: RunRef, *, deadline_ns: int) -> ProcedureReport:
        """M§54 Cancel Orders: our LIVE entry types by id only."""
        listing = await self._listing(deadline_ns)
        steps = await self._cancel_by_role(
            run,
            ProcedureKind.CANCEL_ENTRIES,
            StepKind.CANCEL_ENTRY,
            listing.orders,
            deadline_ns=deadline_ns,
        )
        return _report(ProcedureKind.CANCEL_ENTRIES, run, steps, kept=(), flat=None)

    async def emergency_stop(self, run: RunRef, *, deadline_ns: int) -> ProcedureReport:
        """M§54 Emergency Stop (7.7): stop live, cancel entries, keep verified protection,
        close every position whose protection is unverified."""
        self._stopper.stop(actor=run.actor)
        listing = await self._listing(deadline_ns)
        steps = await self._cancel_by_role(
            run,
            ProcedureKind.EMERGENCY_STOP,
            StepKind.CANCEL_ENTRY,
            listing.orders,
            deadline_ns=deadline_ns,
        )
        kept: list[tuple[ContractVenue, str]] = []
        for position in sorted(listing.positions, key=_largest_first):
            if position.protection_verified:
                kept.append(position.instrument)
                continue
            steps.append(
                await self._reduce(
                    run,
                    ProcedureKind.EMERGENCY_STOP,
                    position,
                    ClientIdRole.EMG,
                    attempt=1,
                    deadline_ns=deadline_ns,
                )
            )
        return _report(ProcedureKind.EMERGENCY_STOP, run, steps, kept=tuple(kept), flat=None)

    async def protect_all(
        self, run: RunRef, *, stop_levels: StopLevels | None, deadline_ns: int
    ) -> ProcedureReport:
        """Keep verified protection; protect at a DURABLE level or close (RC-E01)."""
        levels: StopLevels = {} if stop_levels is None else stop_levels
        listing = await self._listing(deadline_ns)
        steps: list[tuple[ProcedureStep, StepOutcome]] = []
        kept: list[tuple[ContractVenue, str]] = []
        for position in sorted(listing.positions, key=_largest_first):
            if position.protection_verified:
                kept.append(position.instrument)
                continue
            level = levels.get(position.instrument)
            if type(level) is Decimal and level.is_finite() and level > 0:
                step = self._for_position(
                    run, ProcedureKind.PROTECT_ALL, StepKind.PROTECT, position, attempt=1
                )

                async def act(
                    step: ProcedureStep = step,
                    position: ListedPosition = position,
                    level: Decimal = level,
                ) -> StepOutcome:
                    return await self._actions.protect(
                        step, side=position.side, stop_price=level, deadline_ns=deadline_ns
                    )

                outcome = await self._step(step, act)
                steps.append((step, outcome))
                if outcome in {StepOutcome.DONE, StepOutcome.UNKNOWN}:
                    continue
            steps.append(
                await self._reduce(
                    run,
                    ProcedureKind.PROTECT_ALL,
                    position,
                    ClientIdRole.EMG,
                    attempt=1,
                    deadline_ns=deadline_ns,
                )
            )
        return _report(ProcedureKind.PROTECT_ALL, run, steps, kept=tuple(kept), flat=None)

    async def close_out(self, run: RunRef, *, deadline_ns: int) -> ProcedureReport:
        """M§54 Close All (7.7): entries, closes largest first, flat reads, leftover cleanup."""
        procedure = ProcedureKind.CLOSE_ALL
        listing = await self._listing(deadline_ns)
        steps = await self._cancel_by_role(
            run, procedure, StepKind.CANCEL_ENTRY, listing.orders, deadline_ns=deadline_ns
        )
        blocked: set[tuple[ContractVenue, str]] = set()
        flat = False
        for attempt in range(1, self._max_close_attempts + 1):
            pending = [
                position
                for position in sorted(listing.positions, key=_largest_first)
                if position.instrument not in blocked
            ]
            for position in pending:
                step, outcome = await self._reduce(
                    run, procedure, position, ClientIdRole.KFL, attempt=attempt,
                    deadline_ns=deadline_ns,
                )  # fmt: skip
                steps.append((step, outcome))
                if outcome is StepOutcome.UNKNOWN:
                    blocked.add(position.instrument)
            flat, listing = await self._flat(deadline_ns)
            if flat or not [p for p in listing.positions if p.instrument not in blocked]:
                break
        if flat:
            steps += await self._cancel_by_role(
                run, procedure, StepKind.CANCEL_LEFTOVER, listing.orders, deadline_ns=deadline_ns
            )
        return _report(procedure, run, steps, kept=(), flat=flat)

    async def _flat(self, deadline_ns: int) -> tuple[bool, AccountListing]:
        """``flat_reads`` consecutive fresh listings without any position."""
        listing = await self._listing(deadline_ns)
        reads = 1
        while not listing.positions and reads < self._flat_reads:
            listing = await self._listing(deadline_ns)
            reads += 1
        return not listing.positions, listing


def _report(
    procedure: ProcedureKind,
    run: RunRef,
    steps: list[tuple[ProcedureStep, StepOutcome]],
    *,
    kept: tuple[tuple[ContractVenue, str], ...],
    flat: bool | None,
) -> ProcedureReport:
    if any(outcome in {StepOutcome.UNKNOWN, StepOutcome.NOT_SENT} for _step, outcome in steps):
        status = ProcedureStatus.UNRESOLVED
    elif flat is False:
        status = ProcedureStatus.NOT_FLAT
    else:
        status = ProcedureStatus.COMPLETE
    return ProcedureReport(
        procedure=procedure,
        run_id=run.run_id,
        status=status,
        steps=tuple(steps),
        kept_protected=kept,
        flat=flat,
    )


# ----- a step as its venue request (the safety dispatch's input) ---------------------------------

_CANCEL_PURPOSE: Final = {
    StepKind.CANCEL_ENTRY: DispatchPurpose.CANCEL_ENTRY,
    StepKind.CANCEL_LEFTOVER: DispatchPurpose.CLEANUP,
}
_CLOSE_PURPOSE: Final = {
    ClientIdRole.EMG: DispatchPurpose.EMERGENCY,
    ClientIdRole.KFL: DispatchPurpose.KILL_FLATTEN,
}
_ACTION: Final = {
    StepKind.CANCEL_ENTRY: IntentAction.CANCEL_ENTRY,
    StepKind.CANCEL_LEFTOVER: IntentAction.MOVE_PROTECTION,
    StepKind.PROTECT: IntentAction.MOVE_PROTECTION,
    StepKind.REDUCE_CLOSE: IntentAction.CLOSE,
}
_NO_TARGET: Final = "NONE"
_NEW_TRADE: Final = "NEW"


def _closing_side(side: object) -> Side:
    if side is PositionSide.LONG:
        return Side.SELL
    if side is PositionSide.SHORT:
        return Side.BUY
    raise EmergencyError("a close or a protection needs the LONG or SHORT position side")


@dataclass(frozen=True, slots=True)
class _Identity:
    key: IntentKey
    dispatch: DispatchKey
    scope: VenueScope
    instrument: InstrumentKey


def _identity(step: ProcedureStep, purpose: DispatchPurpose) -> _Identity:
    """The deterministic SYSTEM intent of a step: trigger_ref = the job kind and the step id."""
    if step.segment is None or step.symbol is None:
        raise EmergencyError("a venue step names its segment and symbol")
    book = _BOOKS[step.book]
    target = (
        step.client_id
        if step.client_id is not None and classify_client_id(step.client_id) is Ownership.OWN
        else _NO_TARGET
    )
    key = IntentKey(
        strategy_version_id=EMERGENCY_STRATEGY,
        book=book,
        venue=step.segment,
        symbol=step.symbol,
        action=_ACTION[step.kind],
        trade_ref=_NEW_TRADE,
        target_ref=target,
        trigger_ref=f"{step.procedure.value}.{step.step_id}",
        leg=0,
    )
    return _Identity(
        key=key,
        dispatch=DispatchKey(trade_intent_id(key), purpose, 0, 0),
        scope=VenueScope(book=book, venue_id=venue_of(step.segment), segment=step.segment),
        instrument=InstrumentKey(step.segment, step.symbol),
    )


def _quantity(step: ProcedureStep) -> Decimal:
    value = step.quantity
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise EmergencyError("a close or a protection carries the listed positive quantity")
    return value


def _cancel_request(step: ProcedureStep) -> tuple[_Identity, CancelRequest]:
    ours = own_role(step.client_id)
    if step.client_id is None or ours is None or step.store is None or ours[1] is not step.book:
        raise EmergencyError("a cancel goes by OUR client id of this book, in its store")
    identity = _identity(step, _CANCEL_PURPOSE[step.kind])
    request = CancelRequest(
        scope=identity.scope,
        key=identity.instrument,
        dispatch_key=identity.dispatch,
        client_id=step.client_id,
        venue_order_id=None,
        store=step.store,
    )
    return identity, request


def _close_request(
    step: ProcedureStep, side: object, role: object, envelope: GateEnvelope | None
) -> tuple[_Identity, OrderRequest]:
    if role not in CLOSE_ROLES or type(role) is not ClientIdRole:
        raise EmergencyError("a procedure close is role emg or kfl")
    identity = _identity(step, _CLOSE_PURPOSE[role])
    request = OrderRequest(
        scope=identity.scope,
        key=identity.instrument,
        dispatch_key=identity.dispatch,
        envelope=envelope,
        client_id=client_id(identity.dispatch, role, step.book, identity.scope.segment, 0),
        side=_closing_side(side),
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.MARKET,
        quantity=_quantity(step),
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )
    return identity, request


def _protect_request(
    step: ProcedureStep, side: object, stop_price: object, envelope: GateEnvelope | None
) -> tuple[_Identity, AlgoRequest]:
    if type(stop_price) is not Decimal or not stop_price.is_finite() or stop_price <= 0:
        raise EmergencyError("a protection needs a durable positive stop level (RC-E01)")
    identity = _identity(step, DispatchPurpose.PROTECT_STOP)
    request = AlgoRequest(
        scope=identity.scope,
        key=identity.instrument,
        dispatch_key=identity.dispatch,
        envelope=envelope,
        client_id=client_id(
            identity.dispatch, ClientIdRole.STP, step.book, identity.scope.segment, 0
        ),
        side=_closing_side(side),
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        algo_type=AlgoType.STOP_MARKET,
        quantity=_quantity(step),
        trigger_price=stop_price,
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=True,
        close_position=False,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    return identity, request


def step_intent(
    step: ProcedureStep,
    *,
    side: PositionSide | None = None,
    role: ClientIdRole | None = None,
    stop_price: Decimal | None = None,
    envelope: GateEnvelope | None = None,
) -> SystemIntent:
    """The exact venue request of one step, bound in an exec_plan SystemIntent.

    CANCEL_ENTRY and CANCEL_LEFTOVER become a CancelRequest by OUR client id in the order's own
    store (purposes CANCEL_ENTRY and CLEANUP); REDUCE_CLOSE a reduce-only MARKET OrderRequest
    of the listed quantity (role emg -> EMERGENCY, kfl -> KILL_FLATTEN); PROTECT a reduce-only
    STOP_MARKET AlgoRequest at the durable level (PROTECT_STOP). The envelope, when given, is the
    caller's SYSTEM / RISK_REDUCING declaration; system_intent refuses any other.
    """
    if type(step) is not ProcedureStep:
        raise EmergencyError("step_intent needs a ProcedureStep")
    identity: _Identity
    request: OrderRequest | AlgoRequest | CancelRequest
    if step.kind in _CANCEL_PURPOSE:
        identity, request = _cancel_request(step)
    elif step.kind is StepKind.REDUCE_CLOSE:
        identity, request = _close_request(step, side, role, envelope)
    elif step.kind is StepKind.PROTECT:
        identity, request = _protect_request(step, side, stop_price, envelope)
    else:
        raise EmergencyError("this step kind sends nothing to a venue")
    return system_intent(identity.dispatch.purpose, identity.key.trigger_ref, identity.key, request)
