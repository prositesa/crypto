"""Original audited PRIMARY history, never send or completeness authority.

Request fields require a unique earlier DISPATCH_RESERVE in the same verified
snapshot. No mutable order/dispatch, raw request or signing fields are exported.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditIntegrityError
from trader.store.journal_db import key_text
from trader.store.repos.base import effect_hash
from trader.store.repos.models import DispatchRow, OrderMachineRow
from trader.store.repos.order_machine import decode_order
from trader_domain.account_statement import (
    STATEMENT_CONTENT_BYTES,
    STATEMENT_MAX_ROWS,
    StatementLimitError,
    StatementRow,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import decimal_text
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState, PendingOp
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection
    from trader_domain.account_statement import StatementQuery

_KEY = TypeAdapter(DispatchKey)
_IMMUTABLE = (
    "scope",
    "key",
    "family",
    "client_id",
    "quantity",
    "settle_window_ns",
    "fills_cursor",
    "pre_dispatch_position",
)
_REQUEST_FIELDS = (
    "side",
    "type",
    "orderType",
    "ordType",
    "price",
    "px",
    "limitPrice",
    "timeInForce",
)


def _request_values(native: WriteRequest | None) -> dict[str, str | None]:
    """Exact native parameter names/text, including Kraken's KR-W1 collar."""
    return {
        "request_" + field: None if native is None else native.params.get(field)
        for field in _REQUEST_FIELDS
    }


def _machine(payload: dict[str, object], book: RiskBook) -> tuple[OrderMachineRow, OrderRecord]:
    try:
        row = OrderMachineRow.model_validate_json(
            canonical_bytes(payload.get("after")), strict=True
        )
        baseline, current = decode_order(row.baseline_json), decode_order(row.current_json)
        key = _KEY.validate_json(row.dk, strict=True)
    except (ValueError, ArithmeticError) as error:
        raise AuditIntegrityError("STATEMENT_ORDER_MACHINE_DOCUMENT_CHANGED") from error
    if payload.get("effect_hash") != effect_hash(row):
        raise AuditIntegrityError("STATEMENT_ORDER_MACHINE_AFTER_CHANGED")
    if (
        payload.get("table") != "order_machine"
        or payload.get("key") != [row.dk]
        or key_text(key) != row.dk
        or key.intent_id != row.intent_id
        or key.purpose is not DispatchPurpose.PRIMARY
        or row.book is not book
        or row.book is not RiskBook.LIVE
        or hashlib.sha256(row.baseline_json.encode("ascii")).hexdigest() != row.baseline_hash
        or hashlib.sha256(row.current_json.encode("ascii")).hexdigest() != row.current_hash
        or (row.book, row.venue_id, row.venue, row.symbol, row.client_id)
        != (
            current.scope.book,
            current.scope.venue_id,
            current.key.segment,
            current.key.symbol,
            current.client_id,
        )
        or any(getattr(baseline, field) != getattr(current, field) for field in _IMMUTABLE)
        or baseline.state is not OrderState.CREATED
        or baseline.cumulative_quantity != 0
        or baseline.pending_op is not PendingOp.NONE
        or any(
            getattr(baseline, field) is not None
            for field in (
                "order_id",
                "last_source",
                "last_exchange_ms",
                "last_observed_mono_ns",
                "verification_due_mono_ns",
                "expiry_reason_raw",
                "fills_cursor",
                "pre_dispatch_position",
            )
        )
        or row.stage not in {"CREATED", "CLAIMED", "SIGNED", "SETTLED"}
        or (row.claim_mono_ns is None) != (row.claim_utc_ns is None)
        or current.sent_mono_ns != row.claim_mono_ns
        or current.sent_exchange_ms != row.signed_ts_ms
        or current.acceptance_horizon_mono_ns != row.horizon_mono_ns
        or (row.horizon_mono_ns is not None and row.horizon_mono_ns > row.original_horizon_mono_ns)
    ):
        raise AuditIntegrityError("STATEMENT_ORDER_MACHINE_BINDING_CHANGED")
    return row, current


def _dispatch(
    payload: dict[str, object],
    machine: OrderMachineRow,
    current: OrderRecord,
) -> DispatchRecord:
    try:
        row = DispatchRow.model_validate_json(canonical_bytes(payload.get("after")), strict=True)
        record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
    except (ValueError, ArithmeticError) as error:
        raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_DOCUMENT_CHANGED") from error
    if payload.get("effect_hash") != effect_hash(row):
        raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_AFTER_CHANGED")
    if (
        payload.get("table") != "dispatch"
        or payload.get("key") != machine.dk
        or payload.get("phase") != "TX1_RESERVED"
        or row.dk != machine.dk
        or key_text(record.key) != machine.dk
        or record.key.purpose is not DispatchPurpose.PRIMARY
        or row.intent_id != record.key.intent_id
        or row.purpose != record.key.purpose.value
        or (row.attempt, row.slice) != (record.key.attempt, record.key.slice)
        or (row.client_id, row.book, row.venue_id, row.venue, row.symbol, row.family, row.qty)
        != (
            current.client_id,
            current.scope.book,
            current.scope.venue_id,
            current.key.segment,
            current.key.symbol,
            current.family,
            current.quantity,
        )
        or (record.client_id, record.scope, record.instrument, record.family, record.quantity)
        != (current.client_id, current.scope, current.key, current.family, current.quantity)
        or row.request_hash != machine.request_hash
        or record.request_hash != machine.request_hash
        or row.canonical_request != record.canonical_request.decode("ascii")
        or canonical_bytes(record.body()).decode("ascii") != row.record_json
        or row.kind != (None if record.kind is None else record.kind.value)
        or row.side != (None if record.side is None else record.side.value)
        or row.reduce_only is not record.reduce_only
        or row.state != "CREATED"
        or row.revision != 1
        or row.sent_utc_ns is not None
        or row.ts_utc_ns != row.reserved_utc_ns
    ):
        raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_BINDING_CHANGED")
    return record


class StatementOrders:
    """One snapshot's bounded source work and immutable reservation joins."""

    def __init__(
        self,
        reader: ReaderConnection,
        query: StatementQuery,
        cut: int,
        check: Callable[[], None],
    ) -> None:
        self.reader, self.query, self.cut, self.check = reader, query, cut, check
        self._source_rows = 0
        self._source_bytes = 0
        self._requests: dict[str, tuple[int, DispatchRecord]] = {}

    def _consume(self, byte_count: int) -> None:
        self.check()
        self._source_rows += 1
        self._source_bytes += byte_count
        if self._source_rows > STATEMENT_MAX_ROWS or self._source_bytes > STATEMENT_CONTENT_BYTES:
            raise StatementLimitError("STATEMENT_ORDER_SOURCE_LIMIT")

    def _request(
        self,
        machine: OrderMachineRow,
        current: OrderRecord,
        sequence: int,
    ) -> tuple[int, DispatchRecord] | None:
        self.check()
        # Original canonical key fragment; no LIKE wildcard interpretation.
        # Decode the entire bounded match before extracting any request field.
        fragment = '"key":' + canonical_bytes(machine.dk).decode("ascii")
        selected = self.reader.query(
            "SELECT seq,input_ref,actor,payload_json FROM audit_log WHERE book=?"
            " AND action='DISPATCH_RESERVE'"
            " AND component='execution.db_journal' AND seq<? AND seq<=?"
            " AND instr(payload_json,?)>0 ORDER BY seq LIMIT 2",
            (self.query.book.value, sequence, self.cut, fragment),
        )
        if len(selected) > 1:
            raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_AMBIGUOUS")
        if not selected:
            return None
        reserve_sequence, input_ref, actor, encoded = selected[0]
        if type(reserve_sequence) is not int or type(encoded) is not str:
            raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_SOURCE_CHANGED")
        result = self._requests.get(machine.dk)
        if result is None:
            self._consume(len(encoded))
            payload = loads_strict(encoded.encode("ascii"))
            if not isinstance(payload, dict):
                raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_SOURCE_CHANGED")
            record = _dispatch(payload, machine, current)
            result = reserve_sequence, record
            self._requests[machine.dk] = result
        cached_sequence, record = result
        if (
            cached_sequence != reserve_sequence
            or input_ref != record.request_hash
            or actor != record.origin.value
        ):
            raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_SOURCE_CHANGED")
        self._binding(record, machine, current, reserve_sequence, sequence)
        return result

    @staticmethod
    def _binding(
        record: DispatchRecord,
        machine: OrderMachineRow,
        current: OrderRecord,
        reserve_sequence: int,
        sequence: int,
    ) -> None:
        if (
            reserve_sequence >= sequence
            or record.request_hash != machine.request_hash
            or key_text(record.key) != machine.dk
            or record.key.intent_id != machine.intent_id
            or (record.client_id, record.scope, record.instrument, record.family, record.quantity)
            != (current.client_id, current.scope, current.key, current.family, current.quantity)
        ):
            raise AuditIntegrityError("STATEMENT_ORDER_REQUEST_BINDING_CHANGED")

    def project(self, payload: dict[str, object], sequence: int) -> StatementRow | None:
        self.check()
        byte_count = len(canonical_bytes(payload))
        if byte_count > STATEMENT_CONTENT_BYTES:
            raise StatementLimitError("STATEMENT_ORDER_SOURCE_LIMIT")
        if type(sequence) is not int or not 0 < sequence <= self.cut:
            raise AuditIntegrityError("STATEMENT_ORDER_MACHINE_CUT_CHANGED")
        machine, current = _machine(payload, self.query.book)
        event_ns = (
            machine.ts_utc_ns
            if current.last_exchange_ms is None
            else current.last_exchange_ms * NS_PER_MS
        )
        if not self.query.from_ms * NS_PER_MS <= event_ns < self.query.to_ms * NS_PER_MS or (
            self.query.venue_id is not None and machine.venue_id is not self.query.venue_id
        ):
            return None
        # Scanned historical rows retain a per-row bound and the original caller
        # deadline. Only in-window/in-venue material consumes this export's
        # cumulative source budget, so narrowing a period can actually help.
        self._consume(byte_count)
        matched = self._request(machine, current, sequence)
        request_sequence, request = matched if matched is not None else (None, None)
        native = None if request is None else decode(WriteRequest, request.canonical_request)
        values: dict[str, str | int | bool | None] = {
            "client_id": current.client_id,
            "intent_id": machine.intent_id,
            "symbol": current.key.symbol,
            "family": current.family.value,
            "revision": machine.revision,
            "stage": machine.stage,
            "state": None if current.state is None else current.state.value,
            "qty": decimal_text(current.quantity),
            "cum_qty": decimal_text(current.cumulative_quantity),
            "order_id": current.order_id,
            "pending_op": current.pending_op.value,
            "last_source": None if current.last_source is None else current.last_source.value,
            "last_exchange_T": current.last_exchange_ms,
            "sent_exchange_ms": current.sent_exchange_ms,
            "request_audit_seq": request_sequence,
            "kind": None if request is None or request.kind is None else request.kind.value,
            "side": None if request is None or request.side is None else request.side.value,
        }
        # Preserve exact venue-native text; absence remains UNKNOWN. No asset guess.
        values.update(_request_values(native))
        self.check()
        return StatementRow(
            section="order",
            source_table="order_machine",
            source_key=(machine.dk,),
            audit_seq=sequence,
            book=RiskBook.LIVE,
            venue_id=machine.venue_id,
            venue=machine.venue,
            observed_utc_ns=machine.ts_utc_ns,
            event_time_ms=current.last_exchange_ms,
            values=tuple(values.items()),
        )
