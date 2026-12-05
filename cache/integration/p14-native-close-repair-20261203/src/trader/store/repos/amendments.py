"""Persistent amend identity on existing append-only OrderEvent and audit chain.

A FULL single-writer transaction allocates the next actual per-core audit
sequence. Gaps from other audited actions are normal. The vendor does not
validate modifyId uniqueness; this producer, not the API, owns persistence.
Neither a new nor a replayed binding authorizes a write or an unknown retry.
"""

from __future__ import annotations

import hashlib
import re
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.journal_db import key_text
from trader.store.repos.base import (
    RepositoryConflictError,
    effect_hash,
    insert_pending,
    load_row,
)
from trader.store.repos.models import OrderEventRow, OrderRow
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_machine import EvidenceSource, OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, content_hash
from trader_domain.venue_amend import DurableAmendContext, native_request, request_hash
from trader_domain.venue_models import OrderSide, OrderStore, OrderType
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.venue_models import AmendRequest

_REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")


class AmendmentRepository:
    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise ValueError("AMEND_CORE_DATABASE_REQUIRED")
        self.owner = owner

    def reserve(self, request_id: str, proposed: AmendRequest) -> DurableAmendContext:
        request = native_request(proposed)
        if (
            type(request_id) is not str
            or _REQUEST_ID.fullmatch(request_id) is None
            or request.dispatch_key.purpose is not DispatchPurpose.AMEND
            or request.scope.book is not RiskBook.LIVE
            or request.scope.venue_id is not VenueId.BINANCE
        ):
            raise ValueError("AMEND_REQUEST_SCOPE_REQUIRED")
        # No version/schema table/counter parallel to the accepted E4 chain.
        event_id = "amend:" + hashlib.sha256(request_id.encode("ascii")).hexdigest()

        def allocate(writer: WriterConnection) -> DurableAmendContext:
            with writer.transaction():
                audit = AuditLog(writer, self.owner.clock)
                head = audit.verify()
                existing = load_row(writer, OrderEventRow, (event_id,), self.owner.clock)
                if existing is not None:
                    if (
                        existing.event_kind != "AMEND_ID_RESERVED"
                        or existing.evidence_hash
                        != content_hash(
                            DurableAmendContext.model_validate_json(
                                existing.evidence_json, strict=True
                            )
                        )
                    ):
                        raise RepositoryConflictError("AMEND_RECEIPT_CHANGED")
                    stored = DurableAmendContext.model_validate_json(
                        existing.evidence_json, strict=True
                    )
                    return stored.checked_for(request, request_id)
                if request.client_id is not None:
                    candidates = writer.query(
                        'SELECT client_id FROM "order" WHERE client_id=?', (request.client_id,)
                    )
                else:
                    candidates = writer.query(
                        'SELECT client_id FROM "order" WHERE venue_id=? AND venue=? '
                        "AND symbol=? AND order_id=?",
                        (
                            request.scope.venue_id.value,
                            request.scope.segment.value,
                            request.key.symbol,
                            request.venue_order_id,
                        ),
                    )
                if len(candidates) != 1:
                    raise RepositoryConflictError("AMEND_OWN_ORDER_REQUIRED")
                row = load_row(writer, OrderRow, (candidates[0][0],), self.owner.clock)
                if (
                    row is None
                    or row.intent_id != request.dispatch_key.intent_id
                    or (row.book, row.venue_id, row.venue, row.symbol)
                    != (
                        request.scope.book,
                        request.scope.venue_id,
                        request.scope.segment,
                        request.key.symbol,
                    )
                    or row.order_id is None
                    or row.side is None
                    or row.order_type is None
                    or row.qty is None
                    or row.price is None
                    or row.last_source
                    not in {EvidenceSource.QUERY.value, EvidenceSource.STREAM.value}
                    or row.last_exchange_T is None
                    or row.pending_op != "NONE"
                    or row.close_position is True
                ):
                    raise RepositoryConflictError("AMEND_OBSERVED_ORDER_REQUIRED")
                binding = DurableAmendContext(
                    v=1,
                    request_id=request_id,
                    request_sha256=request_hash(request),
                    modify_id=head.sequence + 1,
                    order_revision=row.revision,
                    scope=request.scope,
                    key=request.key,
                    client_id=row.client_id,
                    order_id=row.order_id,
                    side=OrderSide(row.side),
                    kind=OrderStore(row.kind),
                    order_type=OrderType(row.order_type),
                    purpose=DispatchPurpose(row.purpose),
                    state=OrderState(row.state),
                    source=EvidenceSource(row.last_source),
                    quantity=row.qty,
                    price=row.price,
                    cumulative_quantity=row.cum_qty,
                    reduce_only=row.reduce_only,
                ).checked_for(request, request_id)
                event = OrderEventRow(
                    event_id=event_id,
                    dispatch_key=key_text(request.dispatch_key),
                    client_id=row.client_id,
                    book=row.book,
                    venue_id=row.venue_id,
                    venue=row.venue,
                    symbol=row.symbol,
                    source="L",
                    event_kind="AMEND_ID_RESERVED",
                    exchange_T=None,
                    evidence_json=canonical_json(binding),
                    evidence_hash=content_hash(binding),
                    ts_utc_ns=now(self.owner.clock),
                )
                payload = {
                    "table": "order_event",
                    "effect_hash": effect_hash(event),
                    "binding": binding,
                    "exchange_outcome": None,
                }
                committed = audit.append_pending(
                    "AMEND_ID_RESERVED",
                    payload,
                    AuditContext(row.origin, "execution.amend.reserve", row.book),
                    input_ref=binding.request_sha256,
                )
                if committed.sequence != binding.modify_id:
                    raise RepositoryConflictError("AMEND_COUNTER_CAS_LOST")
                insert_pending(writer, event, committed.sequence)
                return binding

        return self.owner.call(allocate)
