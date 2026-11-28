"""Pure boot, outage-window and recovery-evidence contracts (Phase 19 FN24/FN25).

All times are supplied integer Unix milliseconds; this module never reads a clock or /proc.
``None`` means UNKNOWN, while an empty event/position tuple means a known empty set.

The order of events (FN24 "Outage window: [alive.ts, now]", P5 7.6 start sequence S0-S11), all
on the LOCAL host clock:

    window.start_ms      alive.ts, the last heartbeat the crashed process wrote;
    container_start_ms   the container's new start, inside the window; None when unknown or
                         when the container did not restart (a PROCESS_RESTART inside it);
    window.end_ms        FN24's "now", taken when THIS process started;
    protected_ms         S7 PROTECT FIRST done;
    recovered_ms         S11 reached.

    start_ms <= container_start_ms <= end_ms <= protected_ms <= recovered_ms

So ``duration_ms`` is the outage itself, never the recovery. A VERIFIED after-position was
verified by THIS process, in [end_ms, recovered_ms]: evidence dated earlier came from the crashed
process (which may have run up to precision_s after alive.ts) and is stale (M§65).

Gap events (S5/S6) are exchange facts dated on the EXCHANGE clock (``at_exch_ms``). One older than
the window is never refused: cursor reads return what the crashed process never handled. Events
before ``start_ms`` minus one heartbeat interval (precision) and the S2 skew tolerance are listed
as ``backlog_events``. An event later than ``recovered_ms`` plus the skew tolerance postdates the
reads that found it and is refused.

Positions and events carry their book, venue and listing segment (``VenueScope``) and their
instrument (``InstrumentKey``): two venues list BTCUSDT, and a LIVE row is never read as a PAPER
row (Law 6). A host reboot is not labelled a power cut: RouterOS evidence is needed for that.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.exec_ids import Ownership
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueFill, VenueIncome, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey

CLOCK_SKEW_TOLERANCE_MS: Final = 500
"""P5 7.6 S2: |offset| + uncertainty <= 500 ms between the local and the exchange clock."""

_MS_PER_S: Final = 1_000
_BOOT_ID: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _ms(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


def _optional_ms(value: object, what: str) -> int | None:
    if value is None:
        return None
    return _ms(value, what)


def _revalidated[R: (VenuePosition, VenueFill, VenueIncome)](record: R) -> R:
    """A fresh validated copy, so an unvalidated (model_construct) record is never trusted."""
    kind = type(record)
    fields = {name: getattr(record, name) for name in kind.model_fields}
    return kind.model_validate(fields, strict=True)


class BootClass(StrEnum):
    PROCESS_RESTART = "PROCESS_RESTART"
    HOST_REBOOT = "HOST_REBOOT"


def _boot_id(value: object, what: str) -> str:
    if type(value) is not str or _BOOT_ID.fullmatch(value) is None:
        raise ValueError(f"{what} must be a canonical lowercase Linux boot UUID")
    return value


def classify_boot(previous_boot_id: str, current_boot_id: str) -> BootClass:
    """Classify by boot UUID equality, never by an assumed outage cause."""
    previous = _boot_id(previous_boot_id, "previous_boot_id")
    current = _boot_id(current_boot_id, "current_boot_id")
    return BootClass.PROCESS_RESTART if previous == current else BootClass.HOST_REBOOT


@dataclass(frozen=True, slots=True)
class OutageWindow:
    """FN24's closed local-clock window [alive.ts, this process start], with explicit precision.

    ``start_ms`` is the last heartbeat of the crashed process and ``end_ms`` the start of this
    one; ``precision_s`` is the heartbeat interval, the uncertainty of the real outage start.
    """

    start_ms: int
    end_ms: int
    precision_s: int = 10

    def __post_init__(self) -> None:
        _ms(self.start_ms, "start_ms")
        _ms(self.end_ms, "end_ms")
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be after start_ms")
        if type(self.precision_s) is not int or self.precision_s <= 0:
            raise ValueError("precision_s must be a positive native integer")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    @property
    def precision_ms(self) -> int:
        return self.precision_s * _MS_PER_S

    def contains(self, moment_ms: int) -> bool:
        """Whether a LOCAL-clock moment lies in [start_ms, end_ms]."""
        return self.start_ms <= moment_ms <= self.end_ms


class ProtectionState(StrEnum):
    VERIFIED = "VERIFIED"
    PENDING = "PENDING"
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class PositionState:
    """One open position and its protection evidence; absence of evidence is not VERIFIED.

    ``position`` is the native snapshot: book, venue and listing segment (``scope``), instrument
    (``key``), the signed quantity in its segment's ``qty_unit``, and the entry, mark and
    liquidation prices (None when unknown). ``verified_at_ms`` is the local time of the VERIFIED
    evidence; only a VERIFIED row carries it.
    """

    position: VenuePosition
    protection: ProtectionState
    verified_at_ms: int | None = None

    def __post_init__(self) -> None:
        if type(self.position) is not VenuePosition:
            raise ValueError("position must be a VenuePosition snapshot")
        position = _revalidated(self.position)
        if position.signed_quantity == 0:
            raise ValueError("a flat row is not a position; a known empty set is ()")
        entry = position.entry_price
        if entry is not None and entry <= 0:
            raise ValueError("an open position's entry_price must be above zero when known")
        if type(self.protection) is not ProtectionState:
            raise ValueError("protection must be a ProtectionState")
        _optional_ms(self.verified_at_ms, "verified_at_ms")
        verified = self.protection is ProtectionState.VERIFIED
        if verified and self.verified_at_ms is None:
            raise ValueError("VERIFIED protection requires verified_at_ms")
        if not verified and self.verified_at_ms is not None:
            raise ValueError("only VERIFIED protection carries verified_at_ms")
        object.__setattr__(self, "position", position)

    @property
    def identity(self) -> tuple[VenueScope, InstrumentKey]:
        """(book, venue, segment) and instrument: one row per identity in a position set."""
        return (self.position.scope, self.position.key)


class OutageEventKind(StrEnum):
    """What S5/S6 found in the gap: FN25's list plus P5 5.5's closure exit reasons.

    ADL, DELIVERY_SETTLEMENT and EXTERNAL_CLOSE (he closed it himself, for example in the
    exchange's app) are closures that are NOT a liquidation of our position, so they never trip
    the HUMAN-only liquidation stop. The P5 exit-reason vocabulary has no code enum yet.
    """

    FILL = "FILL"
    STOP_HIT = "STOP_HIT"
    TAKE_PROFIT = "TAKE_PROFIT"
    TRAILING = "TRAILING"
    FUNDING = "FUNDING"
    LIQUIDATION = "LIQUIDATION"
    ADL = "ADL"
    DELIVERY_SETTLEMENT = "DELIVERY_SETTLEMENT"
    EXTERNAL_CLOSE = "EXTERNAL_CLOSE"


_FILL_OWNERSHIP: Final = MappingProxyType(
    {
        OutageEventKind.FILL: frozenset({Ownership.OWN, Ownership.FOREIGN}),
        OutageEventKind.STOP_HIT: frozenset({Ownership.OWN}),
        OutageEventKind.TAKE_PROFIT: frozenset({Ownership.OWN}),
        OutageEventKind.TRAILING: frozenset({Ownership.OWN}),
        OutageEventKind.LIQUIDATION: frozenset({Ownership.EXCHANGE_LIQUIDATION}),
        OutageEventKind.ADL: frozenset({Ownership.EXCHANGE_ADL}),
        OutageEventKind.DELIVERY_SETTLEMENT: frozenset({Ownership.EXCHANGE_SETTLEMENT}),
        OutageEventKind.EXTERNAL_CLOSE: frozenset({Ownership.FOREIGN}),
    }
)
"""The fill ownerships each kind may carry; FUNDING is never a fill."""
_INCOME_KINDS: Final = frozenset({OutageEventKind.FUNDING, OutageEventKind.DELIVERY_SETTLEMENT})


@dataclass(frozen=True, slots=True)
class OutageEvent:
    """One exchange fact found in the gap, as S6 classified it.

    ``fact`` is the native record: a ``VenueFill`` (trade and order ids, side, quantity, price,
    realized PnL, ownership) or, for funding and settlement income, a ``VenueIncome``
    (transaction id, income type, asset, signed amount). Book, venue, segment and instrument
    come from the fact, and its time is on the EXCHANGE clock.
    """

    kind: OutageEventKind
    fact: VenueFill | VenueIncome

    def __post_init__(self) -> None:
        if type(self.kind) is not OutageEventKind:
            raise ValueError("kind must be an OutageEventKind")
        fact = self.fact
        copied: VenueFill | VenueIncome
        if type(fact) is VenueFill:
            allowed = _FILL_OWNERSHIP.get(self.kind)
            if allowed is None or fact.ownership not in allowed:
                raise ValueError(f"a {self.kind} event cannot be a fill owned {fact.ownership}")
            copied = _revalidated(fact)
        elif type(fact) is VenueIncome:
            if self.kind not in _INCOME_KINDS:
                raise ValueError(f"a {self.kind} event cannot be an income row")
            copied = _revalidated(fact)
        else:
            raise ValueError("fact must be a VenueFill or a VenueIncome")
        object.__setattr__(self, "fact", copied)

    @property
    def at_exch_ms(self) -> int:
        """The fact's exchange-clock time."""
        return self.fact.event_time_ms

    @property
    def scope(self) -> VenueScope:
        return self.fact.scope

    @property
    def key(self) -> InstrumentKey | None:
        return self.fact.key

    @property
    def identity(self) -> tuple[object, ...]:
        """The exchange fact itself; one fact is one event, whatever its kind."""
        fact = self.fact
        if isinstance(fact, VenueFill):
            return ("TRADE", fact.scope, fact.key, fact.trade_id)
        return ("INCOME", fact.scope, fact.key, fact.income_type, fact.transaction_id)


@dataclass(frozen=True, slots=True)
class OutageRecord:
    """S12 recovery record with explicit unknowns and checked temporal evidence."""

    boot_class: BootClass
    window: OutageWindow
    nvme_wait_ms: int | None = None
    container_start_ms: int | None = None
    recovered_ms: int | None = None
    protected_ms: int | None = None
    gap_events: tuple[OutageEvent, ...] | None = None
    positions_before: tuple[PositionState, ...] | None = None
    positions_after: tuple[PositionState, ...] | None = None

    def __post_init__(self) -> None:
        if type(self.boot_class) is not BootClass:
            raise ValueError("boot_class must be a BootClass")
        if type(self.window) is not OutageWindow:
            raise ValueError("window must be an OutageWindow")
        _optional_ms(self.nvme_wait_ms, "nvme_wait_ms")
        self._validate_times()
        self._validate_events()
        self._validate_positions()

    def _validate_times(self) -> None:
        container = _optional_ms(self.container_start_ms, "container_start_ms")
        recovered = _optional_ms(self.recovered_ms, "recovered_ms")
        protected = _optional_ms(self.protected_ms, "protected_ms")
        if container is not None and not self.window.contains(container):
            raise ValueError("container_start_ms must be inside the outage window")
        for name, moment in (("protected_ms", protected), ("recovered_ms", recovered)):
            if moment is not None and moment < self.window.end_ms:
                raise ValueError(f"{name} cannot precede this process start (window end_ms)")
        if recovered is not None and protected is not None and recovered < protected:
            raise ValueError("recovered_ms cannot precede protected_ms")

    def _validate_events(self) -> None:
        if self.gap_events is None:
            return
        if type(self.gap_events) is not tuple:
            raise ValueError("gap_events must be a tuple")
        latest = None if self.recovered_ms is None else self.recovered_ms + CLOCK_SKEW_TOLERANCE_MS
        seen: set[tuple[object, ...]] = set()
        previous: int | None = None
        for event in self.gap_events:
            if type(event) is not OutageEvent:
                raise ValueError("gap_events must contain only OutageEvent rows")
            moment = event.at_exch_ms
            if latest is not None and moment > latest:
                raise ValueError("a gap event cannot postdate recovered_ms beyond the clock skew")
            if previous is not None and moment < previous:
                raise ValueError("gap events must be chronologically ordered")
            if event.identity in seen:
                raise ValueError("gap events must not repeat one exchange fact")
            seen.add(event.identity)
            previous = moment

    def _validate_positions(self) -> None:
        for name, positions in (
            ("positions_before", self.positions_before),
            ("positions_after", self.positions_after),
        ):
            if positions is None:
                continue
            if type(positions) is not tuple:
                raise ValueError(f"{name} must be a tuple")
            seen: set[tuple[VenueScope, InstrumentKey]] = set()
            for row in positions:
                if type(row) is not PositionState:
                    raise ValueError(f"{name} must contain only PositionState rows")
                if row.identity in seen:
                    raise ValueError(f"{name} must not repeat one book, segment and instrument")
                seen.add(row.identity)
        self._validate_after_evidence()

    def _validate_after_evidence(self) -> None:
        """After-position evidence must come from THIS process, never from the crashed one."""
        if self.positions_after is None:
            return
        for row in self.positions_after:
            moment = row.verified_at_ms
            if moment is None:
                continue
            if moment < self.window.end_ms:
                raise ValueError(
                    "positions_after verified_at_ms cannot precede this process start (stale)"
                )
            if self.recovered_ms is not None and moment > self.recovered_ms:
                raise ValueError("verified_at_ms cannot be after recovered_ms")

    @property
    def is_recovered(self) -> bool:
        return self.recovered_ms is not None

    @property
    def all_protected(self) -> bool:
        """Only a known after-position set can prove protection; UNKNOWN never can."""
        if self.positions_after is None:
            return False
        return all(row.protection is ProtectionState.VERIFIED for row in self.positions_after)

    def protected_in(self, book: RiskBook) -> bool:
        """``all_protected`` for one book's after-positions (the LIVE resume predicate, C1)."""
        if type(book) is not RiskBook:
            raise ValueError("book must be a RiskBook")
        if self.positions_after is None:
            return False
        return all(
            row.protection is ProtectionState.VERIFIED
            for row in self.positions_after
            if row.position.scope.book is book
        )

    @property
    def backlog_floor_exch_ms(self) -> int:
        """Exchange time before which a gap event predates the crashed process's last interval."""
        return self.window.start_ms - self.window.precision_ms - CLOCK_SKEW_TOLERANCE_MS

    @property
    def backlog_events(self) -> tuple[OutageEvent, ...] | None:
        """Kept facts dated before the outage that the crashed process never handled."""
        if self.gap_events is None:
            return None
        floor = self.backlog_floor_exch_ms
        return tuple(event for event in self.gap_events if event.at_exch_ms < floor)
