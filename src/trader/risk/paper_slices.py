"""Native PAPER schedule math over the existing reservation ledger.

These are DATA calculations. The original NativePaperWork and paper.db FULL
publisher own issuance, concurrency and durable retirement.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Literal, Protocol

from trader.risk.memory_store import InvalidCommit
from trader.risk.reservations import End, Slice, Terminal, lifecycle_transition
from trader.risk.slices import _binding, _bound, _slice_row
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import ReservationEvent, ReservationEventKind, schedule_view

if TYPE_CHECKING:
    import asyncio

    from trader.risk.engine import RiskEngine
    from trader.risk.memory_store import DecisionReceipt, _Root
    from trader.risk.native_paper import NativePaperMachineSnapshot, NativePaperRiskRepository
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_reservations import (
        ReservationItem,
        ReservationLedger,
        ReservationTransition,
    )

type SliceAction = Literal["OPEN", "CHILD", "RELEASE", "END"]


class SliceActor(Protocol):
    def check_slice_input(self, value: PaperSliceInput, *, caller: bool, current: bool) -> None: ...


def child_binding(item: ReservationItem, record: DispatchRecord) -> bool:
    """An actual original whole-order binding or this schedule's exact SLICE fact."""
    original, binding = item.spec.original, item.binding
    if (
        binding is None
        or original.intent_id != record.key.intent_id
        or original.key != record.instrument
        or binding.book is not RiskBook.PAPER
        or binding.key != record.instrument
        or binding.trade_ref != original.trade_ref
        or record.client_id is None
        or record.quantity is None
    ):
        return False
    if schedule_view(item) is None:
        return (
            record.key.slice == 0
            and binding.client_order_id == record.client_id
            and 0 < Fraction(record.quantity) <= original.quantity
        )
    return any(
        event.kind is ReservationEventKind.SLICE
        and event.binding == _binding(item, record.client_id)
        and event.units == Fraction(record.quantity)
        and event.evidence_sha256 == record.request_hash
        and event.event_id
        == content_hash({"slice": record.body(), "reservation": original.reservation_id})
        for event in item.events
    )


def child_filled_units(item: ReservationItem, client_id: str) -> Fraction:
    if schedule_view(item) is None:
        return item.known_filled_units
    return sum(
        (
            event.units
            for event in item.events
            if event.kind is ReservationEventKind.FILL
            and event.binding.client_order_id == client_id
        ),
        Fraction(0),
    )


@dataclass(frozen=True, slots=True)
class PaperSliceInput:
    """One actual original actor Task's restrictive schedule publication."""

    repository: NativePaperRiskRepository
    actor: SliceActor
    task: asyncio.Task[object]
    lease: object
    root: _Root
    machine: NativePaperMachineSnapshot
    action: SliceAction
    record: DispatchRecord
    deadline_ns: int
    filled: Decimal | None = None
    plan_origin_json: str | None = None
    known: DecisionReceipt | None = None
    order: OrderRecord | None = None
    risk: RiskEngine | None = None
    recheck: object | None = None


def slice_transition(
    ledger: ReservationLedger,
    action: SliceAction,
    record: DispatchRecord,
    *,
    order: OrderRecord | None = None,
    filled: Decimal | None = None,
) -> ReservationTransition:
    """Derive only a bound original share/terminal/END; never another reservation."""
    if ledger.book is not RiskBook.PAPER or record.scope.book is not RiskBook.PAPER:
        raise InvalidCommit("PAPER_SLICE_PAPER_BOOK_REQUIRED")
    item = _bound(ledger, record.key.intent_id)
    if item is None or item.binding is None or item.conflicts:
        raise InvalidCommit("PAPER_SLICE_UNIQUE_ORIGINAL_RESERVATION_REQUIRED")
    if not _slice_row(item, record, first=record.key.slice == 0):
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_CHILD_BINDING_REQUIRED")
    reservation = item.spec.original.reservation_id
    view = schedule_view(item)
    if action in {"OPEN", "CHILD"}:
        if record.quantity is None or record.client_id is None:
            raise InvalidCommit("PAPER_SLICE_ORIGINAL_QUANTITY_REQUIRED")
        if action == "OPEN":
            if record.key.slice != 0 or item.binding.client_order_id != record.client_id:
                raise InvalidCommit("PAPER_SLICE_ORIGINAL_FIRST_REQUIRED")
            binding = item.binding
        else:
            if (
                view is None
                or view.ended
                or record.key.slice <= 0
                or record.key.slice != len(view.shares)
                or record.client_id in dict(view.shares)
            ):
                raise InvalidCommit("PAPER_SLICE_FRESH_ORDERED_CHILD_REQUIRED")
            binding = _binding(item, record.client_id)
        event = ReservationEvent(
            ReservationEventKind.SLICE,
            content_hash({"slice": record.body(), "reservation": reservation}),
            binding,
            Fraction(record.quantity),
            record.request_hash,
        )
        return lifecycle_transition(ledger, Slice(reservation, event))
    if action == "RELEASE":
        if (
            view is None
            or record.client_id not in dict(view.shares)
            or order is None
            or order.client_id != record.client_id
            or order.state
            not in {OrderState.FILLED, OrderState.CANCELED, OrderState.EXPIRED, OrderState.REJECTED}
            or type(filled) is not Decimal
            or not filled.is_finite()
            or filled < 0
            or filled != order.cumulative_quantity
        ):
            raise InvalidCommit("PAPER_SLICE_ORIGINAL_TERMINAL_FILL_REQUIRED")
        # Native observed/query FULL normally posted this share's TERMINAL already.
        # Reusing that exact event makes release idempotent instead of inventing a
        # second terminal identity for the same physical result.
        existing = next(
            (
                event
                for event in item.events
                if event.kind is ReservationEventKind.TERMINAL
                and event.binding.client_order_id == record.client_id
                and event.units == Fraction(filled)
            ),
            None,
        )
        identity = content_hash(
            {"terminal": record.body(), "filled": str(filled), "reservation": reservation}
        )
        event = existing or ReservationEvent(
            ReservationEventKind.TERMINAL,
            identity,
            _binding(item, record.client_id),
            Fraction(filled),
            identity,
        )
        return lifecycle_transition(ledger, Terminal(reservation, event))
    if action != "END" or view is None:
        raise InvalidCommit("PAPER_SLICE_OPEN_SCHEDULE_REQUIRED")
    identity = content_hash({"end": reservation})
    return lifecycle_transition(
        ledger,
        End(
            reservation,
            ReservationEvent(ReservationEventKind.END, identity, item.binding, None, identity),
        ),
    )


def check_slice_input(value: PaperSliceInput, *, caller: bool, current: bool = True) -> None:
    """Original actor/Task ownership; values/hashes alone never issue a FULL work."""
    if type(value) is not PaperSliceInput:
        raise InvalidCommit("PAPER_SLICE_ORIGINAL_CAPTURE_REQUIRED")
    original = value.repository._slice_actor  # noqa: SLF001 -- Original native custody or late module cycle.
    if original is None or original() is not value.actor:
        raise InvalidCommit("PAPER_SLICE_BOUND_ORIGINAL_ACTOR_REQUIRED")
    value.actor.check_slice_input(value, caller=caller, current=current)
