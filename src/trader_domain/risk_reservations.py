"""Conservative pure reservation lifecycle (L0, the first part of H-1).

Owner: P4 PLAN R11/1133-1137, H5-03 and H-1; P12 PLAN H-1/576.
Filled in: the reservation ledger only. Virtual settlement, reconciled fill
transfer, guard coverage, application admission and durable recovery remain open.

Every quantity is in the original instrument's native units. Receiving fills is
not reconciliation: retain the original quantity until a final per-order outcome
confirms its unfilled remainder ended, then retain the filled remainder. Margin
stays whole until retained quantity is zero; no cost proration is invented.

``blocks_new_increases`` is a REQUIRED application contract, not enforcement by
this module. The existing book matcher lacks per-order reservation IDs and the
guard fence skips dispatched reservations. These projections MUST NOT admit new
risk while coverage is pending. Reductions remain on their separate safety path.
There is no acknowledgement/coverage-clear API, I/O, clock or dispatch here.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from math import gcd
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, Identifier
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import Count, Reference, ReservationView, TimeNs, TradeId
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex
from trader_domain.venues import InstrumentKey, venue_of

_REFERENCE: Final[TypeAdapter[str]] = TypeAdapter(Reference)
_IDENTIFIER: Final[TypeAdapter[str]] = TypeAdapter(Identifier)
_TRADE: Final[TypeAdapter[str]] = TypeAdapter(TradeId)
_HASH: Final[TypeAdapter[str]] = TypeAdapter(Sha256Hex)
_TIME: Final[TypeAdapter[int]] = TypeAdapter(TimeNs)
_COUNT: Final[TypeAdapter[int]] = TypeAdapter(Count)
_MAX_RATIONAL_BITS: Final = 1024
"""Engineering work bound, not a financial limit; native input Decimals are much smaller."""
_TWO: Final = 2
_FIVE: Final = 5
_TEN: Final = 10


class ReservationInputError(ValueError):
    """Malformed or foreign input; no new ledger is published."""


class ReservationProjectionError(ValueError):
    """Retained native units cannot be represented exactly within input bounds."""


class ReservationEventKind(StrEnum):
    DISPATCH = "DISPATCH"
    UNKNOWN = "UNKNOWN"
    FILL = "FILL"
    TERMINAL = "TERMINAL"


class ReservationPhase(StrEnum):
    RESERVED = "RESERVED"
    DISPATCHED = "DISPATCHED"
    UNKNOWN = "UNKNOWN"
    TERMINAL_PENDING_RECONCILIATION = "TERMINAL_PENDING_RECONCILIATION"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"


class ReservationFaultCode(StrEnum):
    CONTENT_CONFLICT = "CONTENT_CONFLICT"
    BINDING_CONFLICT = "BINDING_CONFLICT"
    LIFECYCLE_CONFLICT = "LIFECYCLE_CONFLICT"
    QUANTITY_CONFLICT = "QUANTITY_CONFLICT"
    TERMINAL_CONFLICT = "TERMINAL_CONFLICT"


@dataclass(frozen=True, slots=True)
class ReservationSpec:
    """The unchanged approved snapshot and its single owning venue scope."""

    original: ReservationView
    scope: RiskScope

    def __post_init__(self) -> None:
        _validate_spec(self)


@dataclass(frozen=True, slots=True)
class OrderBinding:
    """One fixed per-order identity; a missing original trade reference stays missing."""

    book: RiskBook
    key: InstrumentKey
    trade_ref: str | None
    client_order_id: str

    def __post_init__(self) -> None:
        _validate_binding(self)


@dataclass(frozen=True, slots=True)
class ReservationEvent:
    """Caller-supplied per-order fact, not authentication of its evidence hash.

    FILL units are a positive delta; TERMINAL units are final cumulative executed
    units, including fills whose individual IDs may arrive later. Other kinds
    have no units. Only a real later producer can assert an actual final outcome.
    """

    kind: ReservationEventKind
    event_id: str
    binding: OrderBinding
    units: Fraction | None
    evidence_sha256: str

    def __post_init__(self) -> None:
        _validate_event(self)


@dataclass(frozen=True, slots=True)
class ReservationConflict:
    """Contradictory facts; a supported floor is not an additional executed balance."""

    reservation_id: str
    code: ReservationFaultCode
    event: ReservationEvent | None = None
    proposed_spec: ReservationSpec | None = None
    witnessed_lower_bound: Fraction | None = None
    accepted_prefix_count: int | None = None

    def __post_init__(self) -> None:
        _validate_conflict(self)


@dataclass(frozen=True, slots=True)
class ReservationItem:
    """Original approval, immutable received facts and retained lifecycle tombstones."""

    spec: ReservationSpec
    binding: OrderBinding | None = None
    events: tuple[ReservationEvent, ...] = ()
    expired_at_ns: int | None = None
    conflicts: tuple[ReservationConflict, ...] = ()

    def __post_init__(self) -> None:
        _validate_item(self)

    @property
    def known_filled_units(self) -> Fraction:
        """Monotone lower bound, not a reconciled sum of contradictory histories."""
        _validate_item(self)
        return _known_units(self)

    @property
    def unfilled_units(self) -> Fraction:
        """Known unfilled order units; terminal order has none still working."""
        _validate_item(self)
        _, terminal = _totals(self)
        return (
            Fraction(0)
            if terminal is not None
            else Fraction(self.spec.original.quantity) - _known_units(self)
        )

    @property
    def retained_units(self) -> Fraction:
        """Include filled exposure until an actual later reconciliation contract exists."""
        _validate_item(self)
        if self.conflicts:
            return Fraction(self.spec.original.quantity)
        if self.expired_at_ns is not None:
            return Fraction(0)
        _, terminal = _totals(self)
        return Fraction(self.spec.original.quantity) if terminal is None else terminal

    @property
    def phase(self) -> ReservationPhase:
        """Derived phase; an old duplicate can never clear a conflict or tombstone."""
        _validate_item(self)
        if self.conflicts:
            return ReservationPhase.UNKNOWN
        if self.expired_at_ns is not None:
            return ReservationPhase.EXPIRED
        _, terminal = _totals(self)
        if terminal is not None:
            return (
                ReservationPhase.RELEASED
                if terminal == 0
                else ReservationPhase.TERMINAL_PENDING_RECONCILIATION
            )
        if any(event.kind is ReservationEventKind.UNKNOWN for event in self.events):
            return ReservationPhase.UNKNOWN
        return ReservationPhase.RESERVED if self.binding is None else ReservationPhase.DISPATCHED


@dataclass(frozen=True, slots=True)
class ReservationLedger:
    """One immutable book-wide ledger, not independent venue/aggregate copies."""

    book: RiskBook
    revision: int = 0
    items: tuple[ReservationItem, ...] = ()

    def __post_init__(self) -> None:
        _validate_ledger(self)


@dataclass(frozen=True, slots=True)
class ReservationTransition:
    """A proposed pure change; the application must audit/commit before publication."""

    ledger: ReservationLedger
    changed: bool
    duplicate: bool
    faults: tuple[ReservationConflict, ...] = ()

    def __post_init__(self) -> None:
        _validate_ledger(self.ledger)
        _boolean(self.changed)
        _boolean(self.duplicate)
        if self.changed and self.duplicate:
            raise ReservationInputError("a duplicate cannot change the ledger")
        _tuple(self.faults)
        for fault in self.faults:
            _validate_conflict(fault)


@dataclass(frozen=True, slots=True)
class ReservationProjection:
    """Conservative snapshot plus an admission obligation, never an admission grant.

    dispatched=False means no accepted pre-send binding, not proof no write was
    possible. Unbound conflicts still block admission and retain the full amount.
    """

    views: tuple[ReservationView, ...]
    coverage_pending_ids: tuple[str, ...]
    conflict_ids: tuple[str, ...]
    blocks_new_increases: bool

    def __post_init__(self) -> None:
        for values in (self.views, self.coverage_pending_ids, self.conflict_ids):
            _tuple(values)
        for view in self.views:
            _validate_view(view)
        ids = tuple(view.reservation_id for view in self.views)
        if len(set(ids)) != len(ids):
            raise ReservationInputError("duplicate projected reservation")
        for values in (self.coverage_pending_ids, self.conflict_ids):
            for value in values:
                _text(value, _REFERENCE)
            if len(set(values)) != len(values) or not set(values) <= set(ids):
                raise ReservationInputError("invalid projected identity set")
        pending = tuple(view.reservation_id for view in self.views if view.dispatched)
        if self.coverage_pending_ids != pending:
            raise ReservationInputError("possible-send views must retain their coverage obligation")
        _boolean(self.blocks_new_increases)
        if self.blocks_new_increases != bool(pending or self.conflict_ids):
            raise ReservationInputError("projected admission flag differs from its obligations")


def _tuple(value: object) -> None:
    if type(value) is not tuple:
        raise ReservationInputError("immutable tuple required")


def _boolean(value: object) -> None:
    if type(value) is not bool:
        raise ReservationInputError("strict bool required")


def _text(value: object, adapter: TypeAdapter[str]) -> None:
    if type(value) is not str:
        raise ReservationInputError("strict text required")
    try:
        adapter.validate_python(value, strict=True)
    except ValidationError:
        raise ReservationInputError("invalid identity or evidence text") from None


def _integer(value: object, adapter: TypeAdapter[int]) -> None:
    if type(value) is not int:
        raise ReservationInputError("strict integer required, never bool")
    try:
        adapter.validate_python(value, strict=True)
    except ValidationError:
        raise ReservationInputError("integer outside its bounds") from None


def _fraction(value: Fraction) -> None:
    if type(value) is not Fraction:
        raise ReservationInputError("nonnegative exact Fraction required")
    if (
        type(value.numerator) is not int
        or type(value.denominator) is not int
        or value.numerator < 0
        or value.denominator <= 0
        or gcd(value.numerator, value.denominator) != 1
    ):
        raise ReservationInputError("canonical nonnegative rational pair required")
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > _MAX_RATIONAL_BITS:
        raise ReservationInputError("rational exceeds the bounded arithmetic workspace")


def _validate_view(value: ReservationView) -> None:
    if type(value) is not ReservationView or set(vars(value)) != set(ReservationView.model_fields):
        raise ReservationInputError("exact ReservationView fields required")
    raw = vars(value)
    try:
        checked = ReservationView.model_validate(raw)
    except (ValueError, TypeError):
        raise ReservationInputError("invalid original reservation snapshot") from None
    for name, actual in raw.items():
        expected = getattr(checked, name)
        if type(actual) is not type(expected) or actual != expected:
            raise ReservationInputError("reservation field needs structural revalidation")
    for number in (value.quantity, value.entry_price, value.stop_price, value.margin):
        if type(number) is not Decimal:
            raise ReservationInputError("reservation economics must be exact Decimal values")


def _validate_spec(value: ReservationSpec) -> None:
    if type(value) is not ReservationSpec:
        raise ReservationInputError("exact ReservationSpec required")
    _validate_view(value.original)
    if value.original.dispatched or type(value.scope) is not RiskScope:
        raise ReservationInputError("fresh approval and exact owning scope required")
    try:
        RiskScope(value.scope.kind, value.scope.venue)
    except (ValueError, TypeError):
        raise ReservationInputError("invalid owning scope structure") from None
    if value.scope != RiskScope.of_venue(venue_of(value.original.venue)):
        raise ReservationInputError("scope must name the single paying venue")


def _validate_binding(value: OrderBinding) -> None:
    if type(value) is not OrderBinding or type(value.book) is not RiskBook:
        raise ReservationInputError("exact book and binding required")
    if type(value.key) is not InstrumentKey or type(value.key.symbol) is not str:
        raise ReservationInputError("exact instrument key required")
    try:
        InstrumentKey(value.key.segment, value.key.symbol)
    except (ValueError, TypeError):
        raise ReservationInputError("invalid instrument identity") from None
    _text(value.client_order_id, _IDENTIFIER)
    if value.trade_ref is not None:
        _text(value.trade_ref, _TRADE)


def _validate_event(value: ReservationEvent) -> None:
    if type(value) is not ReservationEvent or type(value.kind) is not ReservationEventKind:
        raise ReservationInputError("exact typed event required")
    _text(value.event_id, _REFERENCE)
    _text(value.evidence_sha256, _HASH)
    _validate_binding(value.binding)
    needs_units = value.kind in {ReservationEventKind.FILL, ReservationEventKind.TERMINAL}
    if not needs_units:
        if value.units is not None:
            raise ReservationInputError("only fill/terminal events have units")
        return
    if value.units is None:
        raise ReservationInputError("fill/terminal units are required")
    _fraction(value.units)
    if value.kind is ReservationEventKind.FILL and value.units == 0:
        raise ReservationInputError("fill delta must be positive")


def _validate_conflict(value: ReservationConflict) -> None:
    if type(value) is not ReservationConflict or type(value.code) is not ReservationFaultCode:
        raise ReservationInputError("exact typed conflict required")
    _text(value.reservation_id, _REFERENCE)
    if (value.event is None) == (value.proposed_spec is None):
        raise ReservationInputError("conflict must preserve exactly one proposed fact")
    if value.event is not None:
        _validate_event(value.event)
        if value.accepted_prefix_count is None:
            raise ReservationInputError("event conflicts must preserve their accepted prefix")
        _integer(value.accepted_prefix_count, _COUNT)
    if value.proposed_spec is not None:
        _validate_spec(value.proposed_spec)
        if value.proposed_spec.original.reservation_id != value.reservation_id:
            raise ReservationInputError("conflict names a different reservation")
        if value.accepted_prefix_count is not None or value.witnessed_lower_bound is not None:
            raise ReservationInputError("spec conflicts cannot witness fill quantities")
    if value.witnessed_lower_bound is not None:
        _fraction(value.witnessed_lower_bound)


def _same_identity(spec: ReservationSpec, binding: OrderBinding) -> bool:
    original = spec.original
    return (
        binding.book is original.book
        and binding.key == original.key
        and binding.trade_ref == original.trade_ref
    )


def _event_totals(events: tuple[ReservationEvent, ...]) -> tuple[Fraction, Fraction | None]:
    filled = Fraction(0)
    terminal = None
    for event in events:
        if event.kind is ReservationEventKind.FILL and event.units is not None:
            filled += event.units
            _fraction(filled)
        elif event.kind is ReservationEventKind.TERMINAL and event.units is not None:
            terminal = event.units if terminal is None else max(terminal, event.units)
    return filled, terminal


def _totals(item: ReservationItem) -> tuple[Fraction, Fraction | None]:
    return _event_totals(item.events)


def _known_units(item: ReservationItem) -> Fraction:
    filled, terminal = _totals(item)
    return max(
        filled,
        terminal or Fraction(0),
        *(fault.witnessed_lower_bound or Fraction(0) for fault in item.conflicts),
    )


def _credible_floor(
    item: ReservationItem, event: ReservationEvent, prefix_count: int
) -> Fraction | None:
    """Derive one bounded witness solely from a fixed binding and accepted prefix."""
    if (
        not 0 < prefix_count <= len(item.events)
        or event.binding != item.binding
        or event.units is None
    ):
        return None
    maximum = Fraction(item.spec.original.quantity)
    if event.units > maximum:
        return None
    prefix = item.events[:prefix_count]
    candidate = event.units
    if event.kind is ReservationEventKind.FILL:
        filled, _ = _event_totals(prefix)
        old = next(
            (
                accepted
                for accepted in prefix
                if accepted.kind is ReservationEventKind.FILL
                and accepted.event_id == event.event_id
            ),
            None,
        )
        old_units = Fraction(0) if old is None or old.units is None else old.units
        candidate = filled - old_units + max(old_units, event.units)
    return candidate if candidate <= maximum else None


def _validate_witness(item: ReservationItem, conflict: ReservationConflict) -> None:
    if conflict.event is None:
        return
    if conflict.accepted_prefix_count is None or conflict.accepted_prefix_count > len(item.events):
        raise ReservationInputError("event conflict prefix is outside accepted history")
    if conflict.witnessed_lower_bound != _credible_floor(
        item, conflict.event, conflict.accepted_prefix_count
    ):
        raise ReservationInputError("unsupported conflict quantity witness")


def _validate_item(value: ReservationItem) -> None:
    if type(value) is not ReservationItem:
        raise ReservationInputError("exact ReservationItem required")
    _validate_spec(value.spec)
    _tuple(value.events)
    _tuple(value.conflicts)
    if value.binding is not None:
        _validate_binding(value.binding)
        if not _same_identity(value.spec, value.binding):
            raise ReservationInputError("item binding belongs to another identity")
    if bool(value.events) != (value.binding is not None):
        raise ReservationInputError("accepted events require their fixed dispatch binding")
    _validate_item_events(value)
    if value.expired_at_ns is not None:
        _integer(value.expired_at_ns, _TIME)
        # One tombstone serves expiry at the TTL and revocation before it (the
        # recheck replacement), so its time may precede the TTL; never a dispatch.
        if value.binding is not None:
            raise ReservationInputError("only never-dispatched items carry an expiry tombstone")
    for conflict in value.conflicts:
        _validate_conflict(conflict)
        _validate_witness(value, conflict)
        if conflict.reservation_id != value.spec.original.reservation_id:
            raise ReservationInputError("item contains another identity's conflict")
        if conflict.event is not None and not _same_identity(value.spec, conflict.event.binding):
            raise ReservationInputError("conflict contains a foreign per-order identity")
        if (
            conflict.proposed_spec is not None
            and conflict.proposed_spec.original.book is not value.spec.original.book
        ):
            raise ReservationInputError("conflict contains a foreign book")


def _validate_item_events(value: ReservationItem) -> None:
    keys: set[tuple[ReservationEventKind, str]] = set()
    terminal = None
    for index, event in enumerate(value.events):
        _validate_event(event)
        if event.binding != value.binding or (
            index == 0 and event.kind is not ReservationEventKind.DISPATCH
        ):
            raise ReservationInputError("accepted event has no matching prior dispatch")
        key = (event.kind, event.event_id)
        if key in keys:
            raise ReservationInputError("duplicate accepted event key")
        keys.add(key)
        if terminal is not None and event.kind in {
            ReservationEventKind.DISPATCH,
            ReservationEventKind.UNKNOWN,
        }:
            raise ReservationInputError("new dispatch/unknown after terminal must be a conflict")
        if event.kind is ReservationEventKind.TERMINAL:
            if terminal is not None and event.units != terminal:
                raise ReservationInputError("inconsistent accepted final cumulative units")
            terminal = event.units
    filled, terminal = _totals(value)
    maximum = Fraction(value.spec.original.quantity)
    if filled > maximum or (terminal is not None and (terminal > maximum or filled > terminal)):
        raise ReservationInputError("impossible quantities must stay separate conflict evidence")


def _validate_ledger(value: ReservationLedger) -> None:
    if type(value) is not ReservationLedger or type(value.book) is not RiskBook:
        raise ReservationInputError("exact book ledger required")
    _integer(value.revision, _COUNT)
    _tuple(value.items)
    ids: set[str] = set()
    for item in value.items:
        _validate_item(item)
        original = item.spec.original
        if original.book is not value.book or original.reservation_id in ids:
            raise ReservationInputError("foreign book or duplicate reservation identity")
        ids.add(original.reservation_id)


def empty_ledger(book: RiskBook) -> ReservationLedger:
    """Create explicit fresh memory data, never an assertion of durable restoration."""
    return ReservationLedger(book)


def _find(ledger: ReservationLedger, reservation_id: str) -> ReservationItem:
    _text(reservation_id, _REFERENCE)
    for item in ledger.items:
        if item.spec.original.reservation_id == reservation_id:
            return item
    raise ReservationInputError("reservation identity not found")


def _replace(ledger: ReservationLedger, item: ReservationItem) -> ReservationLedger:
    items = tuple(
        item if old.spec.original.reservation_id == item.spec.original.reservation_id else old
        for old in ledger.items
    )
    return ReservationLedger(ledger.book, ledger.revision + 1, items)


def reserve(ledger: ReservationLedger, spec: ReservationSpec) -> ReservationTransition:
    """Propose one reservation after application audit; exact retries consume nothing."""
    _validate_ledger(ledger)
    _validate_spec(spec)
    if spec.original.book is not ledger.book:
        raise ReservationInputError("reservation belongs to another book")
    for item in ledger.items:
        if item.spec.original.reservation_id == spec.original.reservation_id:
            if item.spec == spec:
                return ReservationTransition(ledger, changed=False, duplicate=True)
            fault = ReservationConflict(
                spec.original.reservation_id,
                ReservationFaultCode.CONTENT_CONFLICT,
                proposed_spec=spec,
            )
            if fault in item.conflicts:
                return ReservationTransition(ledger, changed=False, duplicate=True, faults=(fault,))
            changed = replace(item, conflicts=(*item.conflicts, fault))
            return ReservationTransition(
                _replace(ledger, changed), changed=True, duplicate=False, faults=(fault,)
            )
    result = ReservationLedger(
        ledger.book, ledger.revision + 1, (*ledger.items, ReservationItem(spec))
    )
    return ReservationTransition(result, changed=True, duplicate=False)


def _duplicate(item: ReservationItem, event: ReservationEvent) -> bool:
    return event in item.events or any(fault.event == event for fault in item.conflicts)


def _fault_for(item: ReservationItem, event: ReservationEvent) -> ReservationFaultCode | None:
    key = (event.kind, event.event_id)
    old_events = (
        *item.events,
        *(fault.event for fault in item.conflicts if fault.event is not None),
    )
    if any((old.kind, old.event_id) == key for old in old_events):
        return ReservationFaultCode.CONTENT_CONFLICT
    if item.binding is not None and event.binding != item.binding:
        return ReservationFaultCode.BINDING_CONFLICT
    if item.expired_at_ns is not None or (
        item.binding is None and event.kind is not ReservationEventKind.DISPATCH
    ):
        return ReservationFaultCode.LIFECYCLE_CONFLICT
    filled, terminal = _totals(item)
    if terminal is not None and event.kind in {
        ReservationEventKind.DISPATCH,
        ReservationEventKind.UNKNOWN,
    }:
        return ReservationFaultCode.LIFECYCLE_CONFLICT
    return _quantity_fault(item, event, filled, terminal)


def _quantity_fault(
    item: ReservationItem,
    event: ReservationEvent,
    filled: Fraction,
    terminal: Fraction | None,
) -> ReservationFaultCode | None:
    maximum = Fraction(item.spec.original.quantity)
    if event.units is not None and event.units > maximum:
        return ReservationFaultCode.QUANTITY_CONFLICT
    if event.kind is ReservationEventKind.FILL and event.units is not None:
        if filled + event.units > maximum:
            return ReservationFaultCode.QUANTITY_CONFLICT
        if terminal is not None and filled + event.units > terminal:
            return ReservationFaultCode.TERMINAL_CONFLICT
    if (
        event.kind is ReservationEventKind.TERMINAL
        and event.units is not None
        and (event.units < filled or (terminal is not None and event.units != terminal))
    ):
        return ReservationFaultCode.TERMINAL_CONFLICT
    return None


def _apply(
    ledger: ReservationLedger,
    reservation_id: str,
    event: ReservationEvent,
    kind: ReservationEventKind,
) -> ReservationTransition:
    _validate_ledger(ledger)
    _validate_event(event)
    item = _find(ledger, reservation_id)
    if event.kind is not kind or not _same_identity(item.spec, event.binding):
        raise ReservationInputError("wrong event kind or foreign per-order identity")
    if _duplicate(item, event):
        return ReservationTransition(ledger, changed=False, duplicate=True)
    code = _fault_for(item, event)
    if code is not None:
        floor = _credible_floor(item, event, len(item.events))
        fault = ReservationConflict(
            reservation_id,
            code,
            event=event,
            witnessed_lower_bound=floor,
            accepted_prefix_count=len(item.events),
        )
        changed = replace(item, conflicts=(*item.conflicts, fault))
        return ReservationTransition(
            _replace(ledger, changed), changed=True, duplicate=False, faults=(fault,)
        )
    changed = replace(item, binding=event.binding, events=(*item.events, event))
    return ReservationTransition(_replace(ledger, changed), changed=True, duplicate=False)


def mark_dispatched(
    ledger: ReservationLedger, reservation_id: str, event: ReservationEvent
) -> ReservationTransition:
    """Fix possible-send identity BEFORE a write; app must first recheck/expire under its CAS.

    This function has no clock and does not itself enforce dispatch-time TTL.
    """
    return _apply(ledger, reservation_id, event, ReservationEventKind.DISPATCH)


def mark_unknown(
    ledger: ReservationLedger, reservation_id: str, event: ReservationEvent
) -> ReservationTransition:
    """Keep the entire possible commitment; no acknowledgement clears it here."""
    return _apply(ledger, reservation_id, event, ReservationEventKind.UNKNOWN)


def apply_fill(
    ledger: ReservationLedger, reservation_id: str, event: ReservationEvent
) -> ReservationTransition:
    """Record a unique native fill delta without inventing a reconciled book transfer."""
    return _apply(ledger, reservation_id, event, ReservationEventKind.FILL)


def confirm_terminal(
    ledger: ReservationLedger, reservation_id: str, event: ReservationEvent
) -> ReservationTransition:
    """Keep final cumulative filled units pending reconciliation; release only unfilled units."""
    return _apply(ledger, reservation_id, event, ReservationEventKind.TERMINAL)


def expire(ledger: ReservationLedger, now_utc_ns: int) -> ReservationTransition:
    """Expire only never-dispatched RESERVED approvals at the inclusive TTL boundary."""
    _validate_ledger(ledger)
    _integer(now_utc_ns, _TIME)
    items = tuple(
        replace(item, expired_at_ns=now_utc_ns)
        if item.phase is ReservationPhase.RESERVED
        and now_utc_ns >= item.spec.original.valid_until_utc_ns
        else item
        for item in ledger.items
    )
    if items == ledger.items:
        return ReservationTransition(ledger, changed=False, duplicate=False)
    return ReservationTransition(
        ReservationLedger(ledger.book, ledger.revision + 1, items), changed=True, duplicate=False
    )


def revoke(
    ledger: ReservationLedger, reservation_id: str, now_utc_ns: int
) -> ReservationTransition:
    """Revoke one never-dispatched RESERVED approval, also before its TTL (recheck).

    It reuses the expiry tombstone, so there is no new phase: the item stays as
    EXPIRED history, and a later fact for it is a LIFECYCLE_CONFLICT that holds
    the whole amount again. Only an EXPIRED tombstone is an exact retry. A
    DISPATCHED, UNKNOWN, terminal or conflicted item, including a tombstone a
    late fact revived, is refused and keeps every unit it holds.
    """
    _validate_ledger(ledger)
    _integer(now_utc_ns, _TIME)
    item = _find(ledger, reservation_id)
    if item.phase is ReservationPhase.EXPIRED:
        return ReservationTransition(ledger, changed=False, duplicate=True)
    if item.phase is not ReservationPhase.RESERVED:
        raise ReservationInputError("only a never-dispatched RESERVED approval can be revoked")
    changed = replace(item, expired_at_ns=now_utc_ns)
    return ReservationTransition(_replace(ledger, changed), changed=True, duplicate=False)


def _decimal(units: Fraction) -> Decimal:
    """Exact bounded base10 construction; no ambient division, rounding or abs(Decimal)."""
    _fraction(units)
    if units == 0:
        return Decimal(0)
    denominator = units.denominator
    twos = fives = 0
    while denominator % _TWO == 0:
        denominator //= _TWO
        twos += 1
    while denominator % _FIVE == 0:
        denominator //= _FIVE
        fives += 1
    if denominator != 1:
        raise ReservationProjectionError(
            "retained units have no terminating decimal representation"
        )
    scale = max(twos, fives)
    coefficient = units.numerator * _TWO ** (scale - twos) * _FIVE ** (scale - fives)
    while coefficient % _TEN == 0:
        coefficient //= _TEN
        scale -= 1
    digits = tuple(int(char) for char in str(coefficient))
    if len(digits) > DECIMAL_MAX_DIGITS or abs(len(digits) - scale - 1) > DECIMAL_MAX_EXPONENT:
        raise ReservationProjectionError(
            "exact retained units exceed the existing Decimal input bounds"
        )
    return Decimal((0, digits, -scale))


def reservation_views(ledger: ReservationLedger) -> ReservationProjection:
    """Project exact conservative native units/full margin; pending is not safe admission."""
    _validate_ledger(ledger)
    views: list[ReservationView] = []
    conflicts: list[str] = []
    for item in sorted(ledger.items, key=lambda row: row.spec.original.reservation_id):
        units = item.retained_units
        if units == 0:
            continue
        raw = dict(vars(item.spec.original))
        raw.update(quantity=_decimal(units), dispatched=item.binding is not None)
        views.append(ReservationView.model_validate(raw))
        if item.conflicts:
            conflicts.append(item.spec.original.reservation_id)
    pending = tuple(view.reservation_id for view in views if view.dispatched)
    return ReservationProjection(
        tuple(views), pending, tuple(conflicts), bool(pending or conflicts)
    )
