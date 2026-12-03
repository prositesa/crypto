"""FULL audit of recovered venue exposure, distinct from original approval and dispatch."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.migrate import require_full
from trader_domain.account_position_freshness import (
    AccountPositionFreshnessSnapshot as AccountPositionFreshnessSnapshot,  # noqa: PLC0414 -- Preserve the Store import contract.
)
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, decode, encode
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.recovered_primary import (
    PrimaryRecoveryError,
    RecoveredAccountPosition,
    RecoveredAccountProtection,
    RecoveredPrimary,
    _complete,
    _one_way_packet,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    ConfigKind,
    VenueConfig,
    VenuePosition,
    VenueReadClockReceipt,
    VenueScope,
)
from trader_domain.venues import VenueId, require_binance_segment

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader_domain.clock import Clock
    from trader_domain.recon_model import CapturedRead, ReadSet
    from trader_domain.venue_models import VenueAlgo, VenueFill
    from trader_domain.venues import InstrumentKey


_CODEC = TypeAdapter(RecoveredPrimary)
_ACTION = "execution.primary-recovery.observed"
_RETIRED_ACTION = "execution.primary-recovery.retired"
_ACCOUNT_ACTION = "execution.account-recovery.position"
_ACCOUNT_UNCERTAIN_ACTION = "execution.account-recovery.uncertain"
_ACCOUNT_UNCERTAIN_V2_ACTION = "execution.account-recovery.uncertain.v2"
_ACCOUNT_CLOCK_ACTION = "execution.account-recovery.clock-receipt.v1"
_ACCOUNT_CLOCK_V2_ACTION = "execution.account-recovery.clock-receipt.v2"
_REVIEW_ACTION = "execution.account-review.intake"
_ACCOUNT_CODEC = TypeAdapter(RecoveredAccountPosition)
_POSITION_CODEC = TypeAdapter(VenuePosition)
_MODE_CODEC = TypeAdapter(VenueConfig)
_SCOPE_CODEC = TypeAdapter(VenueScope)
_CLOCK_POINT_CODEC = TypeAdapter(OwnedExchangeObservation)
_ACCOUNT_LEGACY_FIELDS = frozenset({"position_json", "receive_boot_id", "received_ns"})
_ACCOUNT_EVIDENCE_FIELDS = _ACCOUNT_LEGACY_FIELDS | {"mode_json", "mode_received_ns"}
_SHA256_HEX_LENGTH = 64
_VERSION_PAIR_LENGTH = 2
_CLOCK_RECEIPT_LIMIT = 2
_CLOCK_V2_RECEIPT_LIMIT = 3
_CLOCK_FIELDS = frozenset(
    {
        "scope_json",
        "trade_ref",
        "state_ver",
        "uncertainty_epoch",
        "receive_boot_id",
        "clock_receipts_json",
    }
)
_CLOCK_V2_FIELDS = _CLOCK_FIELDS | {
    "time_namespace",
    "position_received_ns",
    "mode_received_ns",
    "algo_received_ns",
}
_TIME_NAMESPACE = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")


def _nonnegative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _observation_domain(value: object, receive_boot_id: str) -> tuple[str, str]:
    if type(value) is not tuple or len(value) != _VERSION_PAIR_LENGTH:
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_OBSERVATION_DOMAIN_INVALID")
    boot, namespace = value
    if (
        type(boot) is not str
        or boot != receive_boot_id
        or type(namespace) is not str
        or _TIME_NAMESPACE.fullmatch(namespace) is None
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_OBSERVATION_DOMAIN_INVALID")
    return boot, namespace


_CLOCK_RECEIPT_FIELDS = frozenset(
    {
        "request_id",
        "venue",
        "segment",
        "read_id",
        "params",
        "outcome",
        "observation",
        "deadline_mono_ns",
    }
)


def _clock_receipt_data(receipt: VenueReadClockReceipt) -> dict[str, object]:
    observation = receipt.observation
    return {
        "request_id": receipt.request_id,
        "venue": receipt.venue.value,
        "segment": receipt.segment,
        "read_id": receipt.read_id,
        "params": dict(receipt.params),
        "outcome": loads_strict(encode(receipt.outcome)),
        "observation": (
            None if observation is None else loads_strict(_CLOCK_POINT_CODEC.dump_json(observation))
        ),
        "deadline_mono_ns": receipt.deadline_mono_ns,
    }


def _encode_account_clock_receipts(receipts: tuple[VenueReadClockReceipt, ...]) -> str:
    return canonical_bytes([_clock_receipt_data(receipt) for receipt in receipts]).decode("ascii")


def _decode_account_clock_receipts(
    encoded: str, scope: VenueScope, symbol: str, *, allow_mode: bool = False
) -> tuple[VenueReadClockReceipt, ...]:
    """Read only the closed Binance USD-M original position/stop receipt shape."""
    raw = encoded.encode("ascii")
    data = loads_strict(raw)
    if (
        type(data) is not list
        or not 1 <= len(data) <= (_CLOCK_V2_RECEIPT_LIMIT if allow_mode else _CLOCK_RECEIPT_LIMIT)
        or canonical_bytes(data) != raw
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
    rows: list[VenueReadClockReceipt] = []
    for item in data:
        if type(item) is not dict or set(item) != _CLOCK_RECEIPT_FIELDS:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
        params = item["params"]
        if scope.venue_id is not VenueId.BINANCE:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
        require_binance_segment(scope.segment)
        if (
            scope.segment is not ContractVenue.USD_M
            or item["venue"] != scope.venue_id.value
            or item["segment"] != scope.segment.value
            or item["read_id"]
            not in (
                {"BN-UM-R-POSITION-RISK", "BN-UM-R-OPEN-ALGO-ORDERS", "BN-UM-R-POSITION-SIDE-DUAL"}
                if allow_mode
                else {"BN-UM-R-POSITION-RISK", "BN-UM-R-OPEN-ALGO-ORDERS"}
            )
            or type(params) is not dict
            or params not in ({}, {"symbol": symbol})
            or (item["read_id"] == "BN-UM-R-POSITION-SIDE-DUAL" and params != {})
            or type(item["request_id"]) is not str
            or not item["request_id"]
            or type(item["deadline_mono_ns"]) is not int
            or item["deadline_mono_ns"] <= 0
        ):
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
        outcome = decode(GateOutcome, canonical_bytes(item["outcome"]))
        raw_point = item["observation"]
        point = None
        if raw_point is not None:
            point = _CLOCK_POINT_CODEC.validate_json(canonical_bytes(raw_point), strict=True)
            if point.source is not scope.venue_id:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_SOURCE_CHANGED")
            if canonical_bytes(
                loads_strict(_CLOCK_POINT_CODEC.dump_json(point))
            ) != canonical_bytes(raw_point):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
        rows.append(
            VenueReadClockReceipt(
                item["request_id"],
                scope.venue_id,
                scope.segment.value,
                item["read_id"],
                tuple(sorted(params.items())),
                outcome,
                point,
                item["deadline_mono_ns"],
            )
        )
    if (
        len({row.read_id for row in rows}) != len(rows)
        or not any(row.observation is not None for row in rows)
        or _encode_account_clock_receipts(tuple(rows)) != encoded
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
    return tuple(rows)


def _receipt_observed_mono(receipts: tuple[VenueReadClockReceipt, ...], read_id: str) -> int | None:
    matching = tuple(row for row in receipts if row.read_id == read_id)
    if len(matching) != 1 or matching[0].observation is None:
        return None
    observed = matching[0].observation.point.monotonic_ns
    return observed if observed < matching[0].deadline_mono_ns else None


def _account_semantics(value: RecoveredAccountPosition) -> tuple[object, ...]:
    protection = value.protection
    return (
        value.position.signed_quantity,
        value.position.entry_price,
        value.retired,
        value.stop_price,
        None if protection is None else protection.semantic_key(),
    )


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


def _uncertain_account_event(payload: Mapping[str, object]) -> tuple[VenueScope, tuple[str, ...]]:
    scope_json = payload.get("scope_json")
    received_ns = payload.get("received_ns")
    refs_data = payload.get("trade_refs")
    if (
        set(payload) != {"scope_json", "trade_refs", "receive_boot_id", "received_ns", "reason"}
        or type(scope_json) is not str
        or type(payload["receive_boot_id"]) is not str
        or not payload["receive_boot_id"]
        or type(received_ns) is not int
        or received_ns < 0
        or payload["reason"]
        not in {"MODE_UNKNOWN", "MODE_UNSUPPORTED", "POSITION_UNKNOWN", "POSITION_ABSENT"}
        or type(refs_data) is not list
        or not refs_data
        or any(type(ref) is not str for ref in refs_data)
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_UNCERTAINTY_AUDIT_CHANGED")
    scope = _SCOPE_CODEC.validate_json(scope_json, strict=True)
    refs = tuple(refs_data)
    if (
        _SCOPE_CODEC.dump_json(scope).decode("ascii") != scope_json
        or scope.book is not RiskBook.LIVE
        or tuple(sorted(set(refs))) != refs
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_UNCERTAINTY_AUDIT_CHANGED")
    return scope, refs


def _account_rows(  # noqa: C901, PLR0912, PLR0915 -- Replay one ordered account lifecycle.
    audit: AuditLog,
) -> dict[tuple[object, object], list[RecoveredAccountPosition]]:
    audit.verify()
    rows: dict[tuple[object, object], list[RecoveredAccountPosition]] = {}
    epochs: dict[str, int] = {}
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if action in {_ACCOUNT_UNCERTAIN_ACTION, _ACCOUNT_UNCERTAIN_V2_ACTION}:
            scope, refs = _uncertain_account_event(payload)
            active = {
                history[-1].trade_ref
                for history in rows.values()
                if not history[-1].retired and history[-1].position.scope == scope
            }
            if not set(refs) <= active:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_UNCERTAINTY_AUDIT_CHANGED")
            for ref in refs:
                epochs[ref] = epochs.get(ref, 0) + 1
            if action == _ACCOUNT_UNCERTAIN_V2_ACTION:
                for history in rows.values():
                    uncertain_previous = history[-1]
                    if uncertain_previous.trade_ref in refs and (
                        uncertain_previous.stop_price is not None
                        or uncertain_previous.protection is not None
                    ):
                        history.append(
                            replace(
                                uncertain_previous,
                                state_ver=uncertain_previous.state_ver + 1,
                                stop_price=None,
                                protection=None,
                            )
                        )
            continue
        if action in {_ACCOUNT_CLOCK_ACTION, _ACCOUNT_CLOCK_V2_ACTION}:
            scope_json = payload.get("scope_json")
            clock_json = payload.get("clock_receipts_json")
            if (
                set(payload)
                != (_CLOCK_FIELDS if action == _ACCOUNT_CLOCK_ACTION else _CLOCK_V2_FIELDS)
                or type(scope_json) is not str
                or type(payload["trade_ref"]) is not str
                or type(payload["state_ver"]) is not int
                or type(payload["uncertainty_epoch"]) is not int
                or type(payload["receive_boot_id"]) is not str
                or not payload["receive_boot_id"]
                or (
                    type(clock_json) is not str
                    and not (action == _ACCOUNT_CLOCK_V2_ACTION and clock_json is None)
                )
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            if action == _ACCOUNT_CLOCK_V2_ACTION and (
                type(payload["time_namespace"]) is not str
                or _TIME_NAMESPACE.fullmatch(payload["time_namespace"]) is None
                or any(
                    payload[name] is not None and not _nonnegative_int(payload[name])
                    for name in (
                        "position_received_ns",
                        "mode_received_ns",
                        "algo_received_ns",
                    )
                )
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            scope = _SCOPE_CODEC.validate_json(scope_json, strict=True)
            if _SCOPE_CODEC.dump_json(scope).decode("ascii") != scope_json:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            matching = tuple(
                history[-1]
                for history in rows.values()
                if not history[-1].retired
                and history[-1].position.scope == scope
                and history[-1].trade_ref == payload["trade_ref"]
            )
            if (
                len(matching) != 1
                or matching[0].state_ver != payload["state_ver"]
                or epochs.get(matching[0].trade_ref, 0) != payload["uncertainty_epoch"]
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            receipts: tuple[VenueReadClockReceipt, ...] = ()
            if clock_json is not None:
                receipts = _decode_account_clock_receipts(
                    clock_json,
                    scope,
                    matching[0].position.key.symbol,
                    allow_mode=action == _ACCOUNT_CLOCK_V2_ACTION,
                )
            if action == _ACCOUNT_CLOCK_V2_ACTION and any(
                payload[name] != _receipt_observed_mono(receipts, read_id)
                for name, read_id in (
                    ("position_received_ns", "BN-UM-R-POSITION-RISK"),
                    ("mode_received_ns", "BN-UM-R-POSITION-SIDE-DUAL"),
                    ("algo_received_ns", "BN-UM-R-OPEN-ALGO-ORDERS"),
                )
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            continue
        encoded = payload.get("position_json")
        received_boot_id = payload.get("receive_boot_id")
        received_ns = payload.get("received_ns")
        if (
            action != _ACCOUNT_ACTION
            or set(payload) not in (_ACCOUNT_LEGACY_FIELDS, _ACCOUNT_EVIDENCE_FIELDS)
            or type(encoded) is not str
            or type(received_boot_id) is not str
            or not received_boot_id
            or type(received_ns) is not int
            or received_ns < 0
        ):
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
        value = _ACCOUNT_CODEC.validate_json(encoded, strict=True)
        if _ACCOUNT_CODEC.dump_json(value).decode("ascii") != encoded:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
        if set(payload) == _ACCOUNT_EVIDENCE_FIELDS:
            raw_mode, mode_received = payload["mode_json"], payload["mode_received_ns"]
            if type(raw_mode) is not str or type(mode_received) is not int or mode_received < 0:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_MODE_AUDIT_CHANGED")
            mode = _MODE_CODEC.validate_json(raw_mode, strict=True)
            if (
                _MODE_CODEC.dump_json(mode).decode("ascii") != raw_mode
                or mode.scope != value.position.scope
                or mode.kind is not ConfigKind.POSITION_MODE
                or mode.dual_side_position is not False
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_MODE_AUDIT_CHANGED")
        identity = value.position.scope, value.position.key
        history = rows.setdefault(identity, [])
        previous = history[-1] if history else None
        if previous is None or previous.retired:
            generation = _account_generation(history)
            if (
                value.retired
                or value.state_ver != 0
                or value.trade_ref
                != _account_trade_ref(value.position, generation, received_boot_id, received_ns)
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_GENERATION_CHANGED")
        else:
            if value.position.signed_quantity * previous.position.signed_quantity < 0:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_REVERSAL_WITHOUT_FLAT")
            changed = _account_semantics(value) != _account_semantics(previous)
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


@dataclass(frozen=True, slots=True)
class AccountPositionClockSnapshot:
    """Original durable receipt and its actual position, boot and epoch association."""

    scope: VenueScope
    trade_ref: str
    state_ver: int
    uncertainty_epoch: int
    receive_boot_id: str
    receipts: tuple[VenueReadClockReceipt, ...]


def account_position_clock_snapshot(
    audit: AuditLog, trade_ref: str
) -> AccountPositionClockSnapshot | None:
    """Read the latest original receipt for the active version and uncertainty epoch.

    A returned observation is historical DATA. The caller must establish freshness
    and a current owned clock point before using it in a management review. A reader
    connection must hold its original snapshot; a Writer call is already serialized.
    """
    if isinstance(audit.handle, ReaderConnection) and not audit.handle.snapshot_active:
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_SNAPSHOT_REQUIRED")
    active = next(
        (row for row in recovered_account_positions(audit) if row.trade_ref == trade_ref), None
    )
    if active is None:
        return None
    latest: AccountPositionClockSnapshot | None = None
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if action in {_ACCOUNT_UNCERTAIN_ACTION, _ACCOUNT_UNCERTAIN_V2_ACTION}:
            _scope, refs = _uncertain_account_event(payload)
            if trade_ref in refs:
                latest = None
        elif (
            action in {_ACCOUNT_CLOCK_ACTION, _ACCOUNT_CLOCK_V2_ACTION}
            and payload["trade_ref"] == trade_ref
            and payload["state_ver"] == active.state_ver
        ):
            epoch = payload.get("uncertainty_epoch")
            boot_id = payload.get("receive_boot_id")
            clock_json = payload.get("clock_receipts_json")
            if action == _ACCOUNT_CLOCK_V2_ACTION and clock_json is None:
                latest = None
                continue
            if type(epoch) is not int or type(boot_id) is not str or type(clock_json) is not str:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            receipts = _decode_account_clock_receipts(
                clock_json,
                active.position.scope,
                active.position.key.symbol,
                allow_mode=action == _ACCOUNT_CLOCK_V2_ACTION,
            )
            if action == _ACCOUNT_CLOCK_V2_ACTION:
                receipts = tuple(
                    row for row in receipts if row.read_id != "BN-UM-R-POSITION-SIDE-DUAL"
                )
                if not receipts or not any(row.observation is not None for row in receipts):
                    latest = None
                    continue
            latest = AccountPositionClockSnapshot(
                scope=active.position.scope,
                trade_ref=active.trade_ref,
                state_ver=active.state_ver,
                uncertainty_epoch=epoch,
                receive_boot_id=boot_id,
                receipts=receipts,
            )
    return latest


def account_position_freshness_snapshot(
    audit: AuditLog, trade_ref: str
) -> AccountPositionFreshnessSnapshot | None:
    """Return only a v2 original-domain observation for the current active version."""
    if isinstance(audit.handle, ReaderConnection) and not audit.handle.snapshot_active:
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_SNAPSHOT_REQUIRED")
    active = next(
        (row for row in recovered_account_positions(audit) if row.trade_ref == trade_ref), None
    )
    if active is None:
        return None
    latest: AccountPositionFreshnessSnapshot | None = None
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if action in {_ACCOUNT_UNCERTAIN_ACTION, _ACCOUNT_UNCERTAIN_V2_ACTION}:
            _scope, refs = _uncertain_account_event(payload)
            if trade_ref in refs:
                latest = None
        elif action == _ACCOUNT_ACTION:
            encoded = payload.get("position_json")
            if type(encoded) is not str:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
            observed = _ACCOUNT_CODEC.validate_json(encoded, strict=True)
            if observed.trade_ref == trade_ref:
                latest = None
        elif action == _ACCOUNT_CLOCK_ACTION and payload.get("trade_ref") == trade_ref:
            latest = None
        elif (
            action == _ACCOUNT_CLOCK_V2_ACTION
            and payload.get("trade_ref") == trade_ref
            and payload.get("state_ver") == active.state_ver
        ):
            epoch = payload.get("uncertainty_epoch")
            boot = payload.get("receive_boot_id")
            namespace = payload.get("time_namespace")
            position_time = payload.get("position_received_ns")
            mode_time = payload.get("mode_received_ns")
            algo_time = payload.get("algo_received_ns")
            if (
                type(epoch) is not int
                or type(boot) is not str
                or type(namespace) is not str
                or (position_time is not None and type(position_time) is not int)
                or (mode_time is not None and type(mode_time) is not int)
                or (algo_time is not None and type(algo_time) is not int)
            ):
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_AUDIT_CHANGED")
            latest = AccountPositionFreshnessSnapshot(
                active.position.scope,
                trade_ref,
                active.state_ver,
                epoch,
                boot,
                namespace,
                position_time,
                mode_time,
                algo_time,
            )
    return latest


def account_position_clock_receipts(
    audit: AuditLog, trade_ref: str
) -> tuple[VenueReadClockReceipt, ...] | None:
    """Compatibility view of the latest original receipt; no freshness authority."""
    snapshot = account_position_clock_snapshot(audit, trade_ref)
    return None if snapshot is None else snapshot.receipts


def account_position_evidence_ref(audit: AuditLog, trade_refs: tuple[str, ...]) -> str:
    """Reference the first genuine mode/position receipt of each current state version.

    Mark-only observations do not replace that anchor. Actual freshness is rechecked
    by the caller before intake and before any risk-reducing order.
    """
    if (
        type(trade_refs) is not tuple
        or not trade_refs
        or any(type(item) is not str for item in trade_refs)
        or tuple(sorted(set(trade_refs))) != trade_refs
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_EVIDENCE_SCOPE_REQUIRED")
    active = {row.trade_ref: row for row in recovered_account_positions(audit)}
    if any(ref not in active for ref in trade_refs):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_EVIDENCE_POSITION_UNAVAILABLE")
    anchors: dict[str, str] = {}
    epochs: dict[str, int] = {}
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if action in {_ACCOUNT_UNCERTAIN_ACTION, _ACCOUNT_UNCERTAIN_V2_ACTION}:
            _scope, refs = _uncertain_account_event(payload)
            for ref in refs:
                anchors.pop(ref, None)
                epochs[ref] = epochs.get(ref, 0) + 1
            continue
        if set(payload) != _ACCOUNT_EVIDENCE_FIELDS:
            continue
        position_json = payload["position_json"]
        if type(position_json) is not str:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
        value = _ACCOUNT_CODEC.validate_json(position_json, strict=True)
        current = active.get(value.trade_ref)
        if current is None or value.state_ver != current.state_ver or value.trade_ref in anchors:
            continue
        anchors[value.trade_ref] = sha256(
            canonical_bytes(
                {
                    "position_json": payload["position_json"],
                    "mode_json": payload["mode_json"],
                    "receive_boot_id": payload["receive_boot_id"],
                    "received_ns": payload["received_ns"],
                    "mode_received_ns": payload["mode_received_ns"],
                    "uncertainty_epoch": epochs.get(value.trade_ref, 0),
                }
            )
        ).hexdigest()
    if any(ref not in anchors for ref in trade_refs):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_MODE_EVIDENCE_UNAVAILABLE")
    return content_id(
        "evd_",
        {
            "positions": [
                {"trade_ref": ref, "state_ver": active[ref].state_ver, "anchor": anchors[ref]}
                for ref in trade_refs
            ]
        },
    )


def _has_account_mode_evidence(audit: AuditLog, value: RecoveredAccountPosition) -> bool:
    has_evidence = False
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if action in {_ACCOUNT_UNCERTAIN_ACTION, _ACCOUNT_UNCERTAIN_V2_ACTION}:
            _scope, refs = _uncertain_account_event(payload)
            if value.trade_ref in refs:
                has_evidence = False
            continue
        if set(payload) != _ACCOUNT_EVIDENCE_FIELDS:
            continue
        position_json = payload["position_json"]
        if type(position_json) is not str:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_AUDIT_CHANGED")
        captured = _ACCOUNT_CODEC.validate_json(position_json, strict=True)
        if (captured.trade_ref, captured.state_ver) == (value.trade_ref, value.state_ver):
            has_evidence = True
    return has_evidence


def _account_uncertainty_epoch(audit: AuditLog, trade_ref: str) -> int:
    epoch = 0
    for action, payload in audit.rows_with_prefix("execution.account-recovery."):
        if action in {_ACCOUNT_UNCERTAIN_ACTION, _ACCOUNT_UNCERTAIN_V2_ACTION}:
            _scope, refs = _uncertain_account_event(payload)
            epoch += int(trade_ref in refs)
    return epoch


def _record_account_clock_receipts(
    audit: AuditLog,
    value: RecoveredAccountPosition,
    receive_boot_id: str,
    positions_read: CapturedRead[tuple[VenuePosition, ...]],
    mode_read: CapturedRead[tuple[VenueConfig, ...]],
    algos_read: CapturedRead[tuple[VenueAlgo, ...]] | None,
    observation_domain: tuple[str, str] | None,
) -> None:
    if value.position.scope.venue_id is not VenueId.BINANCE:
        return
    require_binance_segment(value.position.scope.segment)
    if value.position.scope.segment is not ContractVenue.USD_M:
        return
    if any(
        row.read_id != "BN-UM-R-POSITION-RISK" for row in positions_read.result.clock_receipts
    ) or (
        algos_read is not None
        and algos_read.result.clock_receipts
        and (
            algos_read.scope != positions_read.scope
            or any(
                row.read_id != "BN-UM-R-OPEN-ALGO-ORDERS"
                for row in algos_read.result.clock_receipts
            )
        )
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
    if observation_domain is not None and any(
        row.read_id != "BN-UM-R-POSITION-SIDE-DUAL" for row in mode_read.result.clock_receipts
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_RECEIPT_CHANGED")
    algo_complete = (
        algos_read is not None
        and algos_read.scope == positions_read.scope
        and algos_read.complete
        and algos_read.result.outcome.data_trustworthy
        and algos_read.result.snapshot is not None
    )
    if observation_domain is None:
        receipts = positions_read.result.clock_receipts + (
            () if algos_read is None else algos_read.result.clock_receipts
        )
    else:
        receipts = positions_read.result.clock_receipts + mode_read.result.clock_receipts
        if algo_complete and algos_read is not None:
            receipts += algos_read.result.clock_receipts
    has_clock = bool(receipts) and any(receipt.observation is not None for receipt in receipts)
    if observation_domain is None and not has_clock:
        return
    if not isinstance(audit.handle, WriterConnection) or not audit.handle.transaction_active:
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_CLOCK_TRANSACTION_REQUIRED")
    encoded = _encode_account_clock_receipts(receipts) if has_clock else None
    if encoded is not None:
        _decode_account_clock_receipts(
            encoded,
            value.position.scope,
            value.position.key.symbol,
            allow_mode=observation_domain is not None,
        )
    fields: dict[str, object] = {
        "scope_json": _SCOPE_CODEC.dump_json(value.position.scope).decode("ascii"),
        "trade_ref": value.trade_ref,
        "state_ver": value.state_ver,
        "uncertainty_epoch": _account_uncertainty_epoch(audit, value.trade_ref),
        "receive_boot_id": receive_boot_id,
        "clock_receipts_json": encoded,
    }
    action = _ACCOUNT_CLOCK_ACTION
    if observation_domain is not None:
        _boot, namespace = _observation_domain(observation_domain, receive_boot_id)
        action = _ACCOUNT_CLOCK_V2_ACTION
        fields.update(
            time_namespace=namespace,
            position_received_ns=_receipt_observed_mono(receipts, "BN-UM-R-POSITION-RISK"),
            mode_received_ns=_receipt_observed_mono(receipts, "BN-UM-R-POSITION-SIDE-DUAL"),
            algo_received_ns=_receipt_observed_mono(receipts, "BN-UM-R-OPEN-ALGO-ORDERS"),
        )
    audit.append_pending(
        action,
        fields,
        AuditContext("SYSTEM", "execution.oms.recover_account_position", value.position.scope.book),
    )


def invalidate_account_position_evidence(
    writer: WriterConnection,
    clock: Clock,
    *,
    scope: VenueScope,
    receive_boot_id: str,
    received_ns: int,
    reason: str,
    observed_keys: frozenset[InstrumentKey] | None = None,
) -> None:
    """Retain uncertainty without treating an unavailable position/mode as flat."""
    require_full(writer)
    if (
        not writer.transaction_active
        or type(scope) is not VenueScope
        or scope.book is not RiskBook.LIVE
        or type(receive_boot_id) is not str
        or not receive_boot_id
        or type(received_ns) is not int
        or received_ns < 0
        or reason not in {"MODE_UNKNOWN", "MODE_UNSUPPORTED", "POSITION_UNKNOWN", "POSITION_ABSENT"}
        or (observed_keys is not None and type(observed_keys) is not frozenset)
    ):
        raise PrimaryRecoveryError("RECOVERY_ACCOUNT_UNCERTAINTY_INVALID")
    audit = AuditLog(writer, clock)
    active = recovered_account_positions(audit)
    refs = tuple(
        sorted(
            row.trade_ref
            for row in active
            if row.position.scope == scope
            and (observed_keys is None or row.position.key not in observed_keys)
            and _has_account_mode_evidence(audit, row)
        )
    )
    if not refs:
        return
    audit.append_pending(
        _ACCOUNT_UNCERTAIN_V2_ACTION,
        {
            "scope_json": _SCOPE_CODEC.dump_json(scope).decode("ascii"),
            "trade_refs": list(refs),
            "receive_boot_id": receive_boot_id,
            "received_ns": received_ns,
            "reason": reason,
        },
        AuditContext("SYSTEM", "execution.oms.account_evidence_uncertain", scope.book),
    )


def record_account_review_intake(  # noqa: C901, PLR0912, PLR0913 -- One atomic check/effect/receipt transaction.
    writer: WriterConnection,
    clock: Clock,
    *,
    delivery_ref: str,
    request_id: str,
    request_record_hash: str,
    dispatch_record_hash: str,
    invocation_record_hash: str,
    result_record_hash: str,
    evidence_ref: str,
    deadline_utc_ns: int,
    versions: tuple[tuple[str, int], ...],
    apply_pending: Callable[[WriterConnection], None] | None,
    horizon: ManagementOperationHorizonV1 | None,
    observation_domain: tuple[str, str] | None,
) -> str:
    """CAS one actual review delivery and its already-authorized Store effect.

    The owning adapter must validate the original P9 delivery and pass only a
    synchronous, database-only mutation; this function grants no Risk or venue
    authority. Caller owns the FULL transaction containing both effect and ACK.
    """
    require_full(writer)
    if not writer.transaction_active:
        raise PrimaryRecoveryError("RECOVERY_REVIEW_TRANSACTION_REQUIRED")
    hashes = (request_record_hash, dispatch_record_hash, invocation_record_hash, result_record_hash)
    if (
        type(delivery_ref) is not str
        or type(request_id) is not str
        or not request_id
        or type(evidence_ref) is not str
        or not evidence_ref
        or type(deadline_utc_ns) is not int
        or deadline_utc_ns <= 0
        or type(versions) is not tuple
        or not versions
        or any(
            type(item) is not tuple
            or len(item) != _VERSION_PAIR_LENGTH
            or type(item[0]) is not str
            or type(item[1]) is not int
            or item[1] < 0
            for item in versions
        )
        or tuple(sorted(set(versions))) != versions
        or len({item[0] for item in versions}) != len(versions)
        or any(
            type(value) is not str
            or len(value) != _SHA256_HEX_LENGTH
            or any(char not in "0123456789abcdef" for char in value)
            for value in hashes
        )
        or delivery_ref
        != content_id(
            "rvd_",
            {"request_record_hash": request_record_hash, "result_record_hash": result_record_hash},
        )
        or (apply_pending is not None and not callable(apply_pending))
    ):
        raise PrimaryRecoveryError("RECOVERY_REVIEW_INTAKE_INVALID")
    payload = {
        "delivery_ref": delivery_ref,
        "request_id": request_id,
        "request_record_hash": request_record_hash,
        "dispatch_record_hash": dispatch_record_hash,
        "invocation_record_hash": invocation_record_hash,
        "result_record_hash": result_record_hash,
        "evidence_ref": evidence_ref,
        "deadline_utc_ns": deadline_utc_ns,
        "versions": [[ref, version] for ref, version in versions],
    }
    audit = AuditLog(writer, clock)
    audit.verify()
    for action, prior in audit.rows_with_prefix("execution.account-review."):
        if (
            action != _REVIEW_ACTION
            or set(prior) != {*payload, "disposition"}
            or prior["disposition"] not in {"APPLIED", "NO_EFFECT", "STALE", "EXPIRED"}
        ):
            raise PrimaryRecoveryError("RECOVERY_REVIEW_AUDIT_CHANGED")
        if prior["delivery_ref"] != delivery_ref:
            continue
        if any(prior[name] != value for name, value in payload.items()):
            raise PrimaryRecoveryError("RECOVERY_REVIEW_DELIVERY_CHANGED")
        return "DUPLICATE"
    if (
        type(horizon) is not ManagementOperationHorizonV1
        or horizon.deadline_utc_ns != deadline_utc_ns
        or observation_domain != (horizon.boot_id, horizon.time_namespace)
    ):
        return "UNAVAILABLE"

    def remaining() -> int | None:
        now_mono = clock.monotonic_ns()
        if type(now_mono) is not int or now_mono < horizon.issued_mono_ns:
            raise PrimaryRecoveryError("RECOVERY_REVIEW_CLOCK_UNAVAILABLE")
        return horizon.remaining_ns(
            monotonic_ns=now_mono,
            boot_id=horizon.boot_id,
            time_namespace=horizon.time_namespace,
        )

    now = clock.now_utc_ns()
    if type(now) is not int or now < 0:
        raise PrimaryRecoveryError("RECOVERY_REVIEW_CLOCK_UNAVAILABLE")
    current = {row.trade_ref: row.state_ver for row in recovered_account_positions(audit)}
    if remaining() is None:
        disposition = "EXPIRED"
    elif any(current.get(ref) != version for ref, version in versions):
        disposition = "STALE"
    else:
        actual_evidence = account_position_evidence_ref(audit, tuple(ref for ref, _ in versions))
        if actual_evidence != evidence_ref:
            disposition = "STALE"
        elif remaining() is None:
            disposition = "EXPIRED"
        elif apply_pending is None:
            disposition = "NO_EFFECT"
        else:
            apply_pending(writer)
            if remaining() is None:
                raise TimeoutError("RECOVERY_REVIEW_INTAKE_DEADLINE_EXPIRED")
            disposition = "APPLIED"
    audit.append_pending(
        _REVIEW_ACTION,
        {**payload, "disposition": disposition},
        AuditContext("SYSTEM", "execution.oms.account_review", RiskBook.LIVE),
    )
    if disposition in {"APPLIED", "NO_EFFECT"} and remaining() is None:
        raise TimeoutError("RECOVERY_REVIEW_INTAKE_DEADLINE_EXPIRED")
    return disposition


def record_account_position(
    writer: WriterConnection, clock: Clock, read: ReadSet, key: InstrumentKey
) -> RecoveredAccountPosition | None:
    """Record an actual complete one-way account position in the caller's FULL transaction.

    Missing or untrustworthy position observations never prove flat. This function
    does not adopt fills, authorize a send, or assert that any stop is working.
    """
    packet = _one_way_packet(read, key)
    return record_account_position_captured(
        writer, clock, packet.positions, packet.position_mode, read.boot_id, key, packet.algos
    )


def record_account_position_captured(  # noqa: C901, PLR0912, PLR0913 -- One position transaction and its evidence.
    writer: WriterConnection,
    clock: Clock,
    positions_read: CapturedRead[tuple[VenuePosition, ...]] | None,
    mode_read: CapturedRead[tuple[VenueConfig, ...]] | None,
    receive_boot_id: str,
    key: InstrumentKey,
    algos_read: CapturedRead[tuple[VenueAlgo, ...]] | None = None,
    *,
    observation_domain: tuple[str, str] | None = None,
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
    protection = None
    if (
        position.signed_quantity != 0
        and algos_read is not None
        and algos_read.scope == positions_read.scope
        and algos_read.complete
        and algos_read.result.outcome.data_trustworthy
        and algos_read.result.snapshot is not None
    ):
        candidates = tuple(
            candidate
            for row in algos_read.result.snapshot
            if (
                candidate := RecoveredAccountProtection(
                    row, receive_boot_id, algos_read.received_mono_ns
                )
            ).covers(position)
        )
        if len(candidates) == 1:
            protection = candidates[0]
    audit = AuditLog(writer, clock)
    history = _account_rows(audit).get((position.scope, position.key), [])
    previous = history[-1] if history else None
    unchanged = False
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
            stop_price=None if protection is None else protection.order.trigger_price,
            protection=protection,
        )
    else:
        if position.signed_quantity * previous.position.signed_quantity < 0:
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_REVERSAL_WITHOUT_FLAT")
        value = RecoveredAccountPosition(
            previous.trade_ref,
            position,
            previous.state_ver,
            position.signed_quantity == 0,
            None if protection is None else protection.order.trigger_price,
            protection,
        )
        changed = _account_semantics(value) != _account_semantics(previous)
        value = replace(value, state_ver=previous.state_ver + int(changed))
        unchanged = value == previous and _has_account_mode_evidence(audit, value)
    if not unchanged:
        audit.append_pending(
            _ACCOUNT_ACTION,
            {
                "position_json": _ACCOUNT_CODEC.dump_json(value).decode("ascii"),
                "receive_boot_id": receive_boot_id,
                "received_ns": positions_read.received_mono_ns,
                "mode_json": _MODE_CODEC.dump_json(modes[0]).decode("ascii"),
                "mode_received_ns": mode_read.received_mono_ns,
            },
            AuditContext("SYSTEM", "execution.oms.recover_account_position", position.scope.book),
        )
    if not value.retired:
        _record_account_clock_receipts(
            audit, value, receive_boot_id, positions_read, mode_read, algos_read, observation_domain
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
            recovery_json = payload["recovery_json"]
            position_json = payload["position_json"]
            mode_json = payload["mode_json"]
            if (
                type(recovery_json) is not str
                or type(position_json) is not str
                or type(mode_json) is not str
            ):
                raise PrimaryRecoveryError("RECOVERY_RETIREMENT_AUDIT_CHANGED")
            value = _CODEC.validate_json(recovery_json, strict=True)
            position = _POSITION_CODEC.validate_json(position_json, strict=True)
            mode = _MODE_CODEC.validate_json(mode_json, strict=True)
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
