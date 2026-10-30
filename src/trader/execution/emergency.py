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
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, Literal, Protocol

from trader_domain.canonical_json import canonical_sha256
from trader_domain.exchange_models import OrderKind, PositionSide
from trader_domain.exec_ids import BookLetter, ClientIdRole, Ownership, classify_client_id
from trader_domain.venues import VenueId

ENTRY_ROLES: Final = frozenset(
    {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL, ClientIdRole.MAN}
)
PROTECTIVE_ROLES: Final = frozenset({ClientIdRole.STP, ClientIdRole.TKP, ClientIdRole.TRL})
_ROLE_CHARS: Final = 3
BEGUN: Final = "BEGUN"
_VENUE_ORDER: Final = {venue: index for index, venue in enumerate(VenueId)}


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
    """One working order as listed from the exchange (either store)."""

    venue: VenueId
    symbol: str
    order_id: str
    client_id: str | None
    store: OrderKind

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId or type(self.store) is not OrderKind:
            raise EmergencyError("ListedOrder needs a VenueId and an OrderKind")
        _text(self.symbol, "symbol")
        _text(self.order_id, "order_id")
        if self.client_id is not None:
            _text(self.client_id, "client_id")

    @property
    def role(self) -> tuple[ClientIdRole, BookLetter] | None:
        return own_role(self.client_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class ListedPosition:
    """One non-zero position as listed from the exchange, with its protection verdict."""

    venue: VenueId
    symbol: str
    side: PositionSide
    quantity: Decimal
    notional_usd: Decimal
    protection_verified: bool

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId:
            raise EmergencyError("venue must be a VenueId")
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
    """One journaled step; its id is the same after a restart of the same run."""

    run_id: str
    procedure: ProcedureKind
    kind: StepKind
    venue: VenueId | None
    symbol: str | None
    order_id: str | None
    quantity: Decimal | None
    attempt: int

    @property
    def step_id(self) -> str:
        return canonical_sha256(
            {
                "v": 1,
                "run_id": self.run_id,
                "procedure": self.procedure.value,
                "kind": self.kind.value,
                "venue": None if self.venue is None else self.venue.value,
                "symbol": self.symbol,
                "order_id": self.order_id,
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
    kept_protected: tuple[tuple[VenueId, str], ...]
    flat: bool | None


type StopLevels = Mapping[tuple[VenueId, str], Decimal]


def _largest_first(position: ListedPosition) -> tuple[Decimal, int, str]:
    return (-position.notional_usd, _VENUE_ORDER[position.venue], position.symbol)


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
    ) -> None:
        if any(port is None for port in (reads, actions, journal, stopper)):
            raise EmergencyError("every emergency port is required")
        for value in (flat_reads, max_close_attempts):
            if type(value) is not int or value < 1:
                raise EmergencyError("flat_reads and max_close_attempts are native ints >= 1")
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

    def _new(  # noqa: PLR0913 - the step identity fields, all explicit
        self,
        run: RunRef,
        procedure: ProcedureKind,
        kind: StepKind,
        *,
        venue: VenueId | None = None,
        symbol: str | None = None,
        order_id: str | None = None,
        quantity: Decimal | None = None,
        attempt: int = 1,
    ) -> ProcedureStep:
        return ProcedureStep(
            run_id=run.run_id,
            procedure=procedure,
            kind=kind,
            venue=venue,
            symbol=symbol,
            order_id=order_id,
            quantity=quantity,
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
            if ours is None or ours[0] not in roles or ours[1] is not BookLetter.LIVE:
                continue
            step = self._new(
                run,
                procedure,
                kind,
                venue=order.venue,
                symbol=order.symbol,
                order_id=order.order_id,
            )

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
        step = self._new(
            run,
            procedure,
            StepKind.REDUCE_CLOSE,
            venue=position.venue,
            symbol=position.symbol,
            quantity=position.quantity,
            attempt=attempt,
        )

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
        kept: list[tuple[VenueId, str]] = []
        for position in sorted(listing.positions, key=_largest_first):
            if position.protection_verified:
                kept.append((position.venue, position.symbol))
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
        kept: list[tuple[VenueId, str]] = []
        for position in sorted(listing.positions, key=_largest_first):
            if position.protection_verified:
                kept.append((position.venue, position.symbol))
                continue
            level = levels.get((position.venue, position.symbol))
            if type(level) is Decimal and level.is_finite() and level > 0:
                step = self._new(
                    run,
                    ProcedureKind.PROTECT_ALL,
                    StepKind.PROTECT,
                    venue=position.venue,
                    symbol=position.symbol,
                    quantity=position.quantity,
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
        blocked: set[tuple[VenueId, str]] = set()
        flat = False
        for attempt in range(1, self._max_close_attempts + 1):
            pending = [
                position
                for position in sorted(listing.positions, key=_largest_first)
                if (position.venue, position.symbol) not in blocked
            ]
            for position in pending:
                step, outcome = await self._reduce(
                    run, procedure, position, ClientIdRole.KFL, attempt=attempt,
                    deadline_ns=deadline_ns,
                )  # fmt: skip
                steps.append((step, outcome))
                if outcome is StepOutcome.UNKNOWN:
                    blocked.add((position.venue, position.symbol))
            flat, listing = await self._flat(deadline_ns)
            if flat or not [p for p in listing.positions if (p.venue, p.symbol) not in blocked]:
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
    kept: tuple[tuple[VenueId, str], ...],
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
