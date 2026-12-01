"""FULL audit of recovered venue exposure, distinct from original approval and dispatch."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import require_full
from trader_domain.recovered_primary import PrimaryRecoveryError, RecoveredPrimary

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.clock import Clock
    from trader_domain.venue_models import VenueFill


_CODEC = TypeAdapter(RecoveredPrimary)
_ACTION = "execution.primary-recovery.observed"


def recovered_from_audit(audit: AuditLog) -> tuple[RecoveredPrimary, ...]:
    by_order: dict[tuple[object, object, str], RecoveredPrimary] = {}
    for action, payload in audit.rows_with_prefix("execution.primary-recovery."):
        if action != _ACTION or set(payload) != {"recovery_json", "receive_boot_id", "received_ns"}:
            raise PrimaryRecoveryError("RECOVERY_AUDIT_CHANGED")
        encoded = payload["recovery_json"]
        if type(encoded) is not str:
            raise PrimaryRecoveryError("RECOVERY_AUDIT_CHANGED")
        value = _CODEC.validate_json(encoded, strict=True)
        if _CODEC.dump_json(value).decode("ascii") != encoded:
            raise PrimaryRecoveryError("RECOVERY_AUDIT_CHANGED")
        identity = (value.order.scope, value.order.key, value.order.order_id)
        previous = by_order.get(identity)
        if previous is not None:
            _check_successor(previous, value)
        by_order[identity] = value
    return tuple(by_order.values())


def _check_successor(previous: RecoveredPrimary, current: RecoveredPrimary) -> None:
    after, before = current.order, previous.order
    if (
        (before.scope, before.key, before.order_id, before.client_id, before.side, before.quantity)
        != (after.scope, after.key, after.order_id, after.client_id, after.side, after.quantity)
        or current.origin != previous.origin
        or current.original_response != previous.original_response
        or before.executed_quantity > after.executed_quantity
        or any(row not in current.fills for row in previous.fills)
    ):
        raise PrimaryRecoveryError("RECOVERY_PRIOR_NATIVE_EXECUTION_CHANGED")


def record_recovered(
    writer: WriterConnection,
    clock: Clock,
    recovered: RecoveredPrimary,
    receive_boot_id: str,
    received: tuple[tuple[VenueFill, int], ...],
) -> None:
    require_full(writer)
    audit = AuditLog(writer, clock)
    previous = next(
        (
            row
            for row in recovered_from_audit(audit)
            if (row.order.scope, row.order.key, row.order.order_id)
            == (recovered.order.scope, recovered.order.key, recovered.order.order_id)
        ),
        None,
    )
    if previous is not None:
        _check_successor(previous, recovered)
        if (
            previous == recovered
        ):
            return
    receipts = [
        {"trade_id": original.trade_id, "received_ns": at}
        for original, at in received
        if original in recovered.fills
    ]
    if not receipts:
        raise PrimaryRecoveryError("RECOVERY_ORIGINAL_FILL_RECEIPT_REQUIRED")
    audit.append_pending(
        _ACTION,
        {
            "recovery_json": _CODEC.dump_json(recovered).decode("ascii"),
            "receive_boot_id": receive_boot_id,
            "received_ns": receipts,
        },
        AuditContext("SYSTEM", "execution.oms.recover_primary", recovered.order.scope.book),
    )


def record_recovered_batch(
    writer: WriterConnection,
    clock: Clock,
    recovered: tuple[RecoveredPrimary, ...],
    receive_boot_id: str,
    received: tuple[tuple[VenueFill, int], ...],
) -> None:
    for exposure in recovered:
        record_recovered(writer, clock, exposure, receive_boot_id, received)
