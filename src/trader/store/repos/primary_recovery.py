"""FULL audit of recovered venue exposure, distinct from original approval and dispatch."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.migrate import require_full
from trader_domain.canonical_json import content_id
from trader_domain.recovered_primary import (
    PrimaryRecoveryError,
    RecoveredAccountPosition,
    RecoveredPrimary,
    _complete,
    _one_way_packet,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import ConfigKind, VenueConfig, VenuePosition

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.clock import Clock
    from trader_domain.recon_model import CapturedRead, ReadSet
    from trader_domain.venue_models import VenueFill
    from trader_domain.venues import InstrumentKey


_CODEC = TypeAdapter(RecoveredPrimary)
_ACTION = "execution.primary-recovery.observed"
_RETIRED_ACTION = "execution.primary-recovery.retired"
_ACCOUNT_ACTION = "execution.account-recovery.position"
_ACCOUNT_CODEC = TypeAdapter(RecoveredAccountPosition)
_POSITION_CODEC = TypeAdapter(VenuePosition)
_MODE_CODEC = TypeAdapter(VenueConfig)


def _account_trade_ref(
    position: VenuePosition, generation: int, receive_boot_id: str, received_ns: int
) -> str:
    scope, key = position.scope, position.key
    return content_id(
        "trd_",
        {
            "origin": "RECOVERED_ACCOUNT",
            "book": scope.book.value,
            "venue_id": scope.venue_id.value,
            "segment": key.segment.value,
            "symbol": key.symbol,
            "generation": generation,
            "receive_boot_id": receive_boot_id,
            "received_ns": received_ns,
        },
    )


def _account_generation(history: list[RecoveredAccountPosition]) -> int:
    return sum(1 for index in range(len(history)) if index == 0 or history[index - 1].retired)


def _account_rows(audit: AuditLog) -> dict[tuple[object, object], list[RecoveredAccountPosition]]:
    audit.verify()
    rows: dict[tuple[object, object], list[RecoveredAccountPosition]] = {}
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if (
            action != _ACCOUNT_ACTION
            or set(payload) != {"position_json", "receive_boot_id", "received_ns"}
            or type(payload["position_json"]) is not str
            or type(payload["receive_boot_id"]) is not str
            or not payload["receive_boot_id"]
            or type(payload["received_ns"]) is not int
            or payload["received_ns"] < 0
        ):
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
        encoded = payload["position_json"]
        value = _ACCOUNT_CODEC.validate_json(encoded, strict=True)
        if _ACCOUNT_CODEC.dump_json(value).decode("ascii") != encoded:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
        identity = value.position.scope, value.position.key
        history = rows.setdefault(identity, [])
        previous = history[-1] if history else None
        if previous is None or previous.retired:
            generation = _account_generation(history)
            if (
                value.retired
                or value.state_ver != 0
                or value.trade_ref
                != _account_trade_ref(
                    value.position, generation, payload["receive_boot_id"], payload["received_ns"]
                )
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_GENERATION_CHANGED")
        else:
            if value.position.signed_quantity * previous.position.signed_quantity < 0:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_REVERSAL_WITHOUT_FLAT")
            changed = (
                value.position.signed_quantity != previous.position.signed_quantity
                or value.position.entry_price != previous.position.entry_price
                or value.stop_price != previous.stop_price
            )
            if value.trade_ref != previous.trade_ref or value.state_ver != previous.state_ver + int(
                changed
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_VERSION_CHANGED")
        history.append(value)
    return rows


def recovered_account_positions(audit: AuditLog) -> tuple[RecoveredAccountPosition, ...]:
    """Latest active account positions; retirement leaves their audit history intact."""
    return tuple(
        history[-1] for history in _account_rows(audit).values() if not history[-1].retired
    )


def record_account_position(
    writer: WriterConnection, clock: Clock, read: ReadSet, key: InstrumentKey
) -> RecoveredAccountPosition | None:
    """Record an actual complete one-way account position in the caller's FULL transaction.

    Missing or untrustworthy position observations never prove flat. This function
    does not adopt fills, authorize a send, or assert that any stop is working.
    """
    packet = _one_way_packet(read, key)
    return record_account_position_captured(
        writer, clock, packet.positions, packet.position_mode, read.boot_id, key
    )


def record_account_position_captured(
    writer: WriterConnection,
    clock: Clock,
    positions_read: CapturedRead[tuple[VenuePosition, ...]] | None,
    mode_read: CapturedRead[tuple[VenueConfig, ...]] | None,
    receive_boot_id: str,
    key: InstrumentKey,
) -> RecoveredAccountPosition | None:
    """Persist original position/mode receipts; the owning service checks their provenance."""
    require_full(writer)
    if positions_read is None or mode_read is None or positions_read.scope != mode_read.scope:
        raise PrimaryRecoveryError("RECOVERY_COMPLETE_ORIGINAL_VENUE_READS_REQUIRED")
    modes = _complete(mode_read)
    if (
        len(modes) != 1
        or modes[0].scope != positions_read.scope
        or modes[0].kind is not ConfigKind.POSITION_MODE
        or modes[0].dual_side_position is not False
        or positions_read.scope.segment is not key.segment
        or positions_read.scope.book is not RiskBook.LIVE
        or type(receive_boot_id) is not str
        or not receive_boot_id
    ):
        raise PrimaryRecoveryError("RECOVERY_NATIVE_ONE_WAY_FULL_REQUIRED")
    positions = tuple(row for row in _complete(positions_read) if row.key == key)
    if len(positions) != 1:
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_EXACT_POSITION_REQUIRED")
    position = positions[0]
    if position.scope != positions_read.scope:
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_POSITION_SCOPE_CHANGED")
    audit = AuditLog(writer, clock)
    history = _account_rows(audit).get((position.scope, position.key), [])
    previous = history[-1] if history else None
    if previous is None or previous.retired:
        if position.signed_quantity == 0:
            _retire_flat_primaries(audit, position, modes[0], receive_boot_id, positions_read)
            return None
        generation = _account_generation(history)
        value = RecoveredAccountPosition(
            _account_trade_ref(
                position, generation, receive_boot_id, positions_read.received_mono_ns
            ),
            position,
            0,
            retired=False,
        )
    else:
        if position.signed_quantity * previous.position.signed_quantity < 0:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_REVERSAL_WITHOUT_FLAT")
        changed = (
            previous.position.signed_quantity != position.signed_quantity
            or previous.position.entry_price != position.entry_price
        )
        value = RecoveredAccountPosition(
            previous.trade_ref,
            position,
            previous.state_ver + int(changed),
            position.signed_quantity == 0,
            previous.stop_price,
        )
        if value == previous:
            return previous
    audit.append_pending(
        _ACCOUNT_ACTION,
        {
            "position_json": _ACCOUNT_CODEC.dump_json(value).decode("ascii"),
            "receive_boot_id": receive_boot_id,
            "received_ns": positions_read.received_mono_ns,
        },
        AuditContext("SYSTEM", "execution.oms.recover_account_position", position.scope.book),
    )
    if value.retired:
        _retire_flat_primaries(audit, position, modes[0], receive_boot_id, positions_read)
    return value


def recovered_from_audit(audit: AuditLog) -> tuple[RecoveredPrimary, ...]:
    by_order: dict[tuple[object, object, str], RecoveredPrimary] = {}
    retired: set[tuple[object, object, str]] = set()
    for action, payload in audit.rows_with_prefix("execution.primary-recovery."):
        if action == _RETIRED_ACTION:
            fields = {
                "recovery_json",
                "position_json",
                "mode_json",
                "receive_boot_id",
                "received_ns",
            }
            if (
                set(payload) != fields
                or any(type(payload[field]) is not str for field in fields - {"received_ns"})
                or not payload["receive_boot_id"]
                or type(payload["received_ns"]) is not int
                or payload["received_ns"] < 0
            ):
                raise PrimaryRecoveryError("RECOVERY_RETIREMENT_AUDIT_CHANGED")
            value = _CODEC.validate_json(payload["recovery_json"], strict=True)
            position = _POSITION_CODEC.validate_json(payload["position_json"], strict=True)
            mode = _MODE_CODEC.validate_json(payload["mode_json"], strict=True)
            identity = value.order.scope, value.order.key, value.order.order_id
            if (
                _CODEC.dump_json(value).decode("ascii") != payload["recovery_json"]
                or _POSITION_CODEC.dump_json(position).decode("ascii") != payload["position_json"]
                or _MODE_CODEC.dump_json(mode).decode("ascii") != payload["mode_json"]
                or by_order.get(identity) != value
                or (position.scope, position.key) != (value.order.scope, value.order.key)
                or position.signed_quantity != 0
                or mode.scope != position.scope
                or mode.kind is not ConfigKind.POSITION_MODE
                or mode.dual_side_position is not False
            ):
                raise PrimaryRecoveryError("RECOVERY_RETIREMENT_AUDIT_CHANGED")
            del by_order[identity]
            retired.add(identity)
            continue
        if action != _ACTION or set(payload) != {"recovery_json", "receive_boot_id", "received_ns"}:
            raise PrimaryRecoveryError("RECOVERY_AUDIT_CHANGED")
        encoded = payload["recovery_json"]
        if type(encoded) is not str:
            raise PrimaryRecoveryError("RECOVERY_AUDIT_CHANGED")
        value = _CODEC.validate_json(encoded, strict=True)
        if _CODEC.dump_json(value).decode("ascii") != encoded:
            raise PrimaryRecoveryError("RECOVERY_AUDIT_CHANGED")
        identity = (value.order.scope, value.order.key, value.order.order_id)
        if identity in retired:
            raise PrimaryRecoveryError("RECOVERY_RETIRED_ORDER_REUSED")
        previous = by_order.get(identity)
        if previous is not None:
            _check_successor(previous, value)
        by_order[identity] = value
    return tuple(by_order.values())


def _retire_flat_primaries(
    audit: AuditLog,
    position: VenuePosition,
    mode: VenueConfig,
    receive_boot_id: str,
    positions_read: CapturedRead[tuple[VenuePosition, ...]],
) -> None:
    """Retire old observations, never the venue's still-working protective order."""
    for recovered in recovered_from_audit(audit):
        if (recovered.order.scope, recovered.order.key) != (position.scope, position.key):
            continue
        audit.append_pending(
            _RETIRED_ACTION,
            {
                "recovery_json": _CODEC.dump_json(recovered).decode("ascii"),
                "position_json": _POSITION_CODEC.dump_json(position).decode("ascii"),
                "mode_json": _MODE_CODEC.dump_json(mode).decode("ascii"),
                "receive_boot_id": receive_boot_id,
                "received_ns": positions_read.received_mono_ns,
            },
            AuditContext("SYSTEM", "execution.oms.retire_recovered", position.scope.book),
        )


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
        if previous == recovered:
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
