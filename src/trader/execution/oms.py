"""Atomic durable acknowledgement transitions; no sender or effect execution."""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import (
    effect_hash,
    insert_pending,
    load_row,
    outbox_pending,
    replace_pending,
)
from trader.store.repos.models import FillRow, OrderRow
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_copy
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, Ownership
from trader_domain.exec_journal import note_payload
from trader_domain.exec_machine import (
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.risk_records import content_hash, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    apply_fill as apply_reservation_fill,
    confirm_terminal,
)
from trader_domain.user_events import OrderEvent

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection


class OmsConflictError(ValueError):
    """The requested order snapshot is stale, foreign or missing."""


class OmsEffectError(ValueError):
    """This bounded writer cannot perform the effects requested by a transition."""

    def __init__(self, effects: tuple[OrderEffect, ...]) -> None:
        self.effects = effects
        super().__init__("OMS_EFFECT_HANDLER_REQUIRED")


@dataclass(frozen=True, slots=True)
class OrderTransition:
    order: OrderRecord
    effects: tuple[OrderEffect, ...]
    duplicate: bool = False

    def __post_init__(self) -> None:
        if type(self.order) is not OrderRecord:
            raise TypeError("a native OrderRecord is required")
        if any(type(effect) is not OrderEffect for effect in self.effects):
            raise TypeError("native order effects are required")
        if type(self.duplicate) is not bool:
            raise TypeError("the duplicate marker must be boolean")


@dataclass(frozen=True, slots=True)
class FillTransition:
    order: OrderRecord
    effects: tuple[OrderEffect, ...]
    ledger: ReservationLedger
    reservation_id: str
    duplicate: bool = False

    def __post_init__(self) -> None:
        OrderTransition.__post_init__(self)
        if type(self.ledger) is not ReservationLedger:
            raise TypeError("a native reservation ledger is required")
        if type(self.reservation_id) is not str or not self.reservation_id:
            raise ValueError("a reservation identity is required")


class OMS:
    """Write acknowledgements through the existing Store's single writer."""

    def __init__(self, journal: DbJournal) -> None:
        if type(journal) is not DbJournal or type(journal.owner) is not WriterThread:
            raise TypeError("an actual DbJournal and its single writer are required")
        self._journal = journal
        self._owner = journal.owner

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        """Commit an ACKED result and its evidence atomically, or replay it unchanged."""
        if (
            type(key) is not DispatchKey
            or type(order) is not OrderRecord
            or type(evidence) is not OrderEvidence
        ):
            raise TypeError("native dispatch, order and evidence values are required")
        updated, effects = apply_evidence(order, evidence)
        if updated.state is not OrderState.ACKED or effects:
            raise OmsEffectError(effects)

        def write(writer: WriterConnection) -> OrderTransition:
            with writer.transaction():
                previous = self._current(writer, key, order)
                if self._journal.note_pending(writer, key, evidence):
                    if not _matches(previous, updated, key):
                        raise OmsConflictError("OMS_DUPLICATE_STATE_CONFLICT")
                    return OrderTransition(updated, effects, duplicate=True)
                if not _matches(previous, order, key):
                    raise OmsConflictError("OMS_STALE_OR_FOREIGN_ORDER")
                row = _updated_row(previous, updated, self._owner.clock.now_utc_ns())
                context = AuditContext(previous.origin, "execution.oms.acknowledge", previous.book)
                payload = _state_payload(row, previous)
                sequence = replace_pending(
                    writer,
                    row,
                    previous,
                    self._owner.clock,
                    context,
                    "OMS_ORDER_ACKNOWLEDGED",
                )
                outbox_pending(
                    writer,
                    self._owner.clock,
                    context,
                    "ORDER_SUBMITTED",
                    payload,
                    sequence,
                )
                return OrderTransition(updated, effects)

        return self._owner.call(write, wait_timeout_ms=self._journal.timeout_ms)

    def _current(self, writer: WriterConnection, key: DispatchKey, order: OrderRecord) -> OrderRow:
        row = load_row(writer, OrderRow, (order.client_id,), self._owner.clock)
        if row is None or not _identity(row, order, key):
            raise OmsConflictError("OMS_ORDER_NOT_FOUND_OR_FOREIGN")
        return row


def _identity(row: OrderRow, order: OrderRecord, key: DispatchKey) -> bool:
    return (
        row.intent_id == key.intent_id
        and row.purpose == key.purpose.value
        and row.attempt == key.attempt
        and row.client_id == order.client_id
        and row.book is order.scope.book
        and row.venue_id is order.scope.venue_id
        and row.venue is order.key.segment
        and row.symbol == order.key.symbol
        and row.family is order.family
        and row.qty == order.quantity
    )


def _matches(row: OrderRow, order: OrderRecord, key: DispatchKey) -> bool:
    return (
        _identity(row, order, key)
        and order.state is not None
        and row.state == order.state.value
        and row.pending_op == order.pending_op.value
        and row.cum_qty == order.cumulative_quantity
        and row.order_id == order.order_id
        and row.last_source == (None if order.last_source is None else order.last_source.value)
        and row.last_exchange_T == order.last_exchange_ms
        and row.er == order.expiry_reason_raw
    )


def _updated_row(previous: OrderRow, order: OrderRecord, timestamp: int) -> OrderRow:
    return OrderRow.model_validate(
        {
            **vars(previous),
            "state": order.state.value if order.state is not None else None,
            "pending_op": order.pending_op.value,
            "cum_qty": order.cumulative_quantity,
            "order_id": order.order_id,
            "last_source": None if order.last_source is None else order.last_source.value,
            "last_exchange_T": order.last_exchange_ms,
            "er": order.expiry_reason_raw,
            "revision": previous.revision + 1,
            "ts_utc_ns": timestamp,
        },
        strict=True,
    )


def _state_payload(row: OrderRow, previous: OrderRow) -> dict[str, object]:
    return {
        "table": "order",
        "key": (row.client_id,),
        "after": plain_object(row),
        "effect_hash": effect_hash(row),
        "before_hash": effect_hash(previous),
    }
