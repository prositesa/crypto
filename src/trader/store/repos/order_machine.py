"""Fixed native PRIMARY snapshot operations in the caller's existing FULL transaction.

A row/DTO is history DATA, not admission, a dispatch token or an absence proof.
The typed owner never starts a transaction or repairs a missing historical row.
"""

# ruff: noqa: SLF001 -- Independently fence the actual writer and original native lease.
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, fields, replace
from fractions import Fraction
from pathlib import Path
from queue import Queue
from threading import Lock, get_ident
from typing import TYPE_CHECKING
from weakref import ReferenceType, WeakKeyDictionary, ref

from pydantic import TypeAdapter

from trader.risk.clock_source import _copy_clock_snapshot
from trader.risk.durable_state import decode_step
from trader.risk.memory_store import OwnedClockController, _Root
from trader.risk.prepared import PreparedEntry
from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos.base import effect_hash, insert_pending, load_row, replace_pending
from trader.store.repos.models import DispatchRow, OrderMachineRow, OrderRow
from trader.store.repos.native import model_copy
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ClockOffsetPolicy, ClockOffsetSnapshot, OffsetSample
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    TERMINAL,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    PendingOp,
    apply_evidence,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, content_hash, plain_object
from trader_domain.risk_reservations import ReservationEventKind, ReservationPhase
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader.store.journal_db import DbJournal


_PLAN_APPROVAL = TypeAdapter(ApprovedOrderIntent)
_PLAN_SPEC = TypeAdapter(InstrumentRiskSpec)
_PLAN_FACTS = TypeAdapter(PlanFacts)
_PLAN_REQUEST = TypeAdapter(OrderRequest)


def _model_origin_json(value: object) -> str:
    return canonical_json(loads_strict(TypeAdapter(type(value)).dump_json(value, warnings="error")))


def _validated_plan_origin(
    raw: bytes,
    record: DispatchRecord,
    approval: ApprovedOrderIntent,
) -> str:
    if type(raw) is not bytes:
        raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_BYTES_REQUIRED")
    value = loads_strict(raw)
    fields = {"format", "approval_json", "spec_json", "facts_json", "request_json", "record_json"}
    if isinstance(value, dict) and value.get("format") == "trader.native-plan-origin.v2":
        fields = fields | {"read_context_json"}
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or any(type(item) is not str for item in value.values())
        or value["format"] not in {"trader.native-plan-origin.v1", "trader.native-plan-origin.v2"}
        or canonical_json(value).encode("ascii") != raw
    ):
        raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_SHAPE_CHANGED")
    encoded_approval = value["approval_json"]
    encoded_spec, encoded_facts = value["spec_json"], value["facts_json"]
    encoded_request = value["request_json"]
    if not all(
        isinstance(item, str)
        for item in (
            encoded_approval,
            encoded_spec,
            encoded_facts,
            encoded_request,
        )
    ):
        raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_MODEL_REQUIRED")
    approved = _PLAN_APPROVAL.validate_json(encoded_approval, strict=True)
    spec = _PLAN_SPEC.validate_json(encoded_spec, strict=True)
    facts = _PLAN_FACTS.validate_json(encoded_facts, strict=True)
    request = _PLAN_REQUEST.validate_json(encoded_request, strict=True)
    approved.verify()
    approval.verify()
    if any(
        _model_origin_json(model) != encoded
        for model, encoded in (
            (approved, encoded_approval),
            (spec, encoded_spec),
            (facts, encoded_facts),
            (request, encoded_request),
        )
    ):
        raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_NONCANONICAL_MODEL")
    wire = decode(WriteRequest, record.canonical_request)
    if (
        _model_origin_json(approval) != encoded_approval
        or value["record_json"] != canonical_json(record.body())
        or approved.intent_id != record.key.intent_id
        or (approved.book, approved.venue, approved.symbol, approved.family, approved.side)
        != (
            record.scope.book,
            record.instrument.segment,
            record.instrument.symbol,
            record.family,
            record.side,
        )
        or (spec.key, spec.family) != (record.instrument, record.family)
        or facts.scope != record.scope
        or facts.dispatch_key != record.key
        or facts.capabilities.scope != record.scope
        or (
            request.scope,
            request.key,
            request.dispatch_key,
            request.client_id,
            request.quantity,
            request.side,
            request.reduce_only,
        )
        != (
            record.scope,
            record.instrument,
            record.key,
            record.client_id,
            record.quantity,
            record.side,
            record.reduce_only,
        )
        or wire.envelope is None
        or wire.envelope != request.envelope
        or wire.client_id != record.client_id
        or wire.intent_id != approved.intent_id
    ):
        raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_BINDING_CHANGED")
    if value["format"] == "trader.native-plan-origin.v2":
        _validated_dispatch_read_context(value["read_context_json"], record)
    return raw.decode("ascii")


def _validated_dispatch_read_context(
    encoded: object, record: DispatchRecord
) -> tuple[VenuePosition, str]:
    """Closed historical DATA; actual issuer custody stays with the native stage."""
    if type(encoded) is not str:
        raise OrderMachineError("ORDER_MACHINE_READ_CONTEXT_ENCODING_REQUIRED")
    value = loads_strict(encoded.encode("ascii"))
    fields = {
        "format",
        "dispatch_key",
        "request_sha256",
        "boot_id",
        "position_json",
        "fills_cursor",
        "fills_until_ms",
        "pre_fill_ids",
        "position_received_mono_ns",
        "fills_received_mono_ns",
        "position_result_sha256",
        "fills_result_sha256",
    }
    if (
        type(value) is not dict
        or set(value) != fields
        or canonical_json(value) != encoded
        or value["format"] != "trader.native-dispatch-read-context.v1"
        or value["dispatch_key"] != _key(record.key)
        or value["request_sha256"] != record.request_hash
        or value["boot_id"] != record.tx2_boot_id
    ):
        raise OrderMachineError("ORDER_MACHINE_READ_CONTEXT_BINDING_CHANGED")
    cursor, until = value["fills_cursor"], value["fills_until_ms"]
    first, last = value["position_received_mono_ns"], value["fills_received_mono_ns"]
    ids = value["pre_fill_ids"]
    if (
        type(cursor) is not str
        or re.fullmatch(r"0|[1-9][0-9]*", cursor) is None
        or type(until) is not int
        or until < int(cursor)
        or type(first) is not int
        or type(last) is not int
        or not 0 <= first <= last
        or type(ids) is not list
        or any(type(item) is not str or not item for item in ids)
        or ids != sorted(set(ids))
        or any(
            type(value[name]) is not str or re.fullmatch(r"[0-9a-f]{64}", value[name]) is None
            for name in ("position_result_sha256", "fills_result_sha256")
        )
        or type(value["position_json"]) is not str
    ):
        raise OrderMachineError("ORDER_MACHINE_READ_CONTEXT_FIELDS_CHANGED")
    position = TypeAdapter(VenuePosition).validate_json(value["position_json"], strict=True)
    if _model_origin_json(position) != value["position_json"] or (
        position.scope,
        position.key,
        position.family,
    ) != (record.scope, record.instrument, record.family):
        raise OrderMachineError("ORDER_MACHINE_READ_CONTEXT_POSITION_CHANGED")
    return position, cursor


_KERNEL_BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")
_MAX_BOOT_ID_BYTES = 128
_KERNEL_BOOT_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _valid_native_boot_id(value: object) -> str:
    if type(value) is not str or _KERNEL_BOOT_ID.fullmatch(value) is None:
        raise ValueError("boot id must be a canonical lowercase Linux boot UUID")
    return value


def read_boot_id() -> str:
    """Fixed native node only; same bounded contract as sys.power.boot.

    Kept below the service layer to avoid Store -> sys -> Store. No caller
    pathname, Clock epoch, callback, default-ready or restart-cause inference.
    """
    with _KERNEL_BOOT_ID_PATH.open("rb") as stream:
        payload = stream.read(_MAX_BOOT_ID_BYTES + 1)
    if len(payload) > _MAX_BOOT_ID_BYTES:
        raise ValueError("boot id exceeds the size bound")
    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("boot id must be ASCII") from error
    return _valid_native_boot_id(text.removesuffix("\n"))


@dataclass(slots=True)
class _MachineBinding:
    machine: ReferenceType[OrderMachineRepository]
    retired: bool = False


_MACHINE_LOCK = Lock()
_MACHINES: WeakKeyDictionary[WriterThread, _MachineBinding] = WeakKeyDictionary()


def peek_machine(owner: WriterThread) -> OrderMachineRepository | None:
    """Construction DATA only. PRIMARY must separately check the retained marker.

    A dead weak value never removes its binding entry for the still-live writer.
    It is not permission to restore the legacy PRIMARY path.
    """
    with _MACHINE_LOCK:
        binding = _MACHINES.get(owner)
        return None if binding is None else binding.machine()


def registered_machine(owner: WriterThread) -> OrderMachineRepository | None:
    """Native writer identity, never a row-existence or caller-purpose fallback."""
    with _MACHINE_LOCK:
        binding = _MACHINES.get(owner)
        if binding is None:
            return None
        machine = binding.machine()
        retired = binding.retired
    if retired or machine is None:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_RETIRED")
    if type(machine) is not OrderMachineRepository or machine.owner is not owner:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_CHANGED")
    return machine


def _bind_machine(owner: WriterThread, machine: OrderMachineRepository) -> None:
    """Fixed native financial source publishes one same-writer lifetime binding."""
    if (
        type(owner) is not WriterThread
        or type(machine) is not OrderMachineRepository
        or machine.owner is not owner
        or machine.clock is not owner.clock
        or owner._closed
    ):
        raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_REQUIRED")
    with _MACHINE_LOCK:
        previous = _MACHINES.get(owner)
        if previous is not None:
            if previous.retired or previous.machine() is None:
                raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_RETIRED")
            if previous.machine() is not machine:
                raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_ALREADY_BOUND")
        else:
            _MACHINES[owner] = _MachineBinding(ref(machine))


def _retire_machine(owner: WriterThread, machine: OrderMachineRepository) -> None:
    """After actual service physical reap, retain the writer's PRIMARY tombstone."""
    with _MACHINE_LOCK:
        binding = _MACHINES.get(owner)
        if binding is None or binding.machine() is not machine or machine.owner is not owner:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_CHANGED")
        binding.retired = True


_HASH_LENGTH = hashlib.sha256().digest_size * 2
_ORIGINAL_TX1_REVISION = 1
_FIRST_CLOSE_REVISION = _ORIGINAL_TX1_REVISION + 1
_GATE_ENTRY_FIELDS = 5
_BOUND_COUNT = 3
_ORDER = TypeAdapter(OrderRecord)
_FIELDS = frozenset(field.name for field in fields(OrderRecord))
_MUTABLE_DISPATCH = frozenset(
    {
        "state",
        "outcome_class",
        "exchange_id",
        "reserved_utc_ns",
        "sent_utc_ns",
        "revision",
        "ts_utc_ns",
    }
)
_IMMUTABLE_ORDER = (
    "scope",
    "key",
    "family",
    "client_id",
    "quantity",
    "settle_window_ns",
    "fills_cursor",
    "pre_dispatch_position",
)
_BUSINESS_ORDER = tuple(
    name
    for name in _FIELDS
    if name not in {"sent_mono_ns", "sent_exchange_ms", "acceptance_horizon_mono_ns"}
)


class OrderMachineError(ValueError):
    """Fixed refusal, with no financial payload or foreign exception text."""


class OrderMachineDataHeldError(OrderMachineError):
    """An occupied native DATA cell refuses a different PRIMARY claim."""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _key(key: DispatchKey) -> str:
    from trader.store.journal_db import key_text  # noqa: PLC0415 -- Closed journal/repository dependency.

    return key_text(key)


def copy_order(original: OrderRecord) -> OrderRecord:
    if type(original) is not OrderRecord:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_FIELDS_REQUIRED")
    try:
        values = {name: getattr(original, name) for name in _FIELDS}
    except AttributeError:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_FIELDS_REQUIRED") from None
    values["scope"] = model_copy(VenueScope, original.scope)
    if type(original.key) is not InstrumentKey:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_KEY_REQUIRED")
    values["key"] = InstrumentKey(original.key.segment, original.key.symbol)
    if original.pre_dispatch_position is not None:
        values["pre_dispatch_position"] = model_copy(VenuePosition, original.pre_dispatch_position)
    checked = OrderRecord(**values)
    return _ORDER.validate_json(_ORDER.dump_json(checked, warnings="error"), strict=True)


def order_json(original: OrderRecord) -> str:
    return canonical_json(loads_strict(_ORDER.dump_json(copy_order(original), warnings="error")))


def decode_order(text: str) -> OrderRecord:
    if type(text) is not str:
        raise OrderMachineError("ORDER_MACHINE_DOCUMENT_REQUIRED")
    checked = _ORDER.validate_json(text, strict=True)
    if order_json(checked) != text:
        raise OrderMachineError("ORDER_MACHINE_CANONICAL_DOCUMENT_REQUIRED")
    return checked


def _integer(value: object) -> int:
    if type(value) is not int:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_CLOCK_INTEGER_REQUIRED")
    return value


def _object(value: object, keys: set[str]) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value) or set(value) != keys:
        raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CLOCK_FIELDS_REQUIRED")
    return dict(value)


def clock_document(original: ClockOffsetSnapshot) -> dict[str, object]:
    """Losslessly encode the existing float policy as an explicit integer ratio.

    No float enters canonical/hashed data and no clock-policy default is filled.
    The ratio reconstructs only the same original binary value, never money.
    """
    snapshot = _copy_clock_snapshot(original)
    policy = snapshot.policy.model_dump(mode="python", warnings="error")
    fraction = policy.pop("degraded_fraction")
    if type(fraction) is not float:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_CLOCK_POLICY_REQUIRED")
    numerator, denominator = fraction.as_integer_ratio()
    policy["degraded_numerator"] = numerator
    policy["degraded_denominator"] = denominator
    return {
        "policy": policy,
        "samples": [
            {field.name: getattr(sample, field.name) for field in fields(OffsetSample)}
            for sample in snapshot.samples
        ],
        "invalidated": snapshot.invalidated,
    }


def decode_clock(value: object) -> ClockOffsetSnapshot:
    data = _object(value, {"policy", "samples", "invalidated"})
    keys = set(ClockOffsetPolicy.model_fields) - {"degraded_fraction"}
    policy = _object(data["policy"], keys | {"degraded_numerator", "degraded_denominator"})
    numerator = _integer(policy.pop("degraded_numerator"))
    denominator = _integer(policy.pop("degraded_denominator"))
    if not 0 < numerator < denominator:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_CLOCK_RATIO_REQUIRED")
    fraction = numerator / denominator
    if fraction.as_integer_ratio() != (numerator, denominator):
        raise OrderMachineError("ORDER_MACHINE_EXACT_CLOCK_RATIO_REQUIRED")
    policy["degraded_fraction"] = fraction
    configured = ClockOffsetPolicy.model_validate(policy, strict=True)
    raw_samples = data["samples"]
    if type(raw_samples) is not list or type(data["invalidated"]) is not bool:
        raise OrderMachineError("ORDER_MACHINE_NATIVE_CLOCK_SAMPLES_REQUIRED")
    sample_keys = {field.name for field in fields(OffsetSample)}
    samples = []
    for raw in raw_samples:
        values = _object(raw, sample_keys)
        samples.append(OffsetSample(**{key: _integer(item) for key, item in values.items()}))
    snapshot = ClockOffsetSnapshot(
        policy=configured, samples=tuple(samples), invalidated=data["invalidated"]
    )
    if canonical_json(clock_document(snapshot)) != canonical_json(data):
        raise OrderMachineError("ORDER_MACHINE_CANONICAL_CLOCK_REQUIRED")
    return snapshot


@dataclass(frozen=True, slots=True)
class _Primary:
    owner: OrderMachineRepository
    prepared: PreparedEntry
    record: DispatchRecord
    baseline: str | None
    clock_json: str
    root: object
    origin_json: str | None = None
    origin_approval_json: str | None = None


@dataclass(frozen=True, slots=True)
class _PlanOrigin:
    owner: OrderMachineRepository
    prepared: PreparedEntry
    record_json: str
    baseline: str
    origin_json: str
    approval_json: str
    retained_read_context: object | None = None


@dataclass(frozen=True, slots=True)
class _Sign:
    key: DispatchKey
    request_hash: str
    signed_ts_ms: int
    reply_hash: str


class OrderMachineRepository:
    """One actual writer/Clock/boot binding; no generic write callback or flag."""

    def __init__(
        self, owner: WriterThread, *, boot_id: str, timeout_ms: int, settle_window_ns: int
    ) -> None:
        if type(owner) is not WriterThread or type(boot_id) is not str or not boot_id:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_OWNER_REQUIRED")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_WAIT_REQUIRED")
        if type(settle_window_ns) is not int or settle_window_ns < 0:
            raise OrderMachineError("ORDER_MACHINE_REGISTERED_SETTLE_WINDOW_REQUIRED")
        self.owner, self.clock, self.boot_id = owner, owner.clock, boot_id
        self._claiming: DbJournal | None = None
        self._reader: object | None = None
        self._reader_token: object | None = None
        self._gate_slot: Queue[tuple[object, DispatchKey, str, int, str]] = Queue(maxsize=1)
        self._gate_token = object()
        self._sign: _Sign | None = None
        self._sign_lock = Lock()
        self._recovery_token: object | None = None
        self._recovery_proof: tuple[DispatchKey, str] | None = None
        self._timeout_ms = timeout_ms
        self._settle_window_ns = settle_window_ns
        self._plan_origin: _PlanOrigin | None = None
        self._primary: _Primary | None = None
        self._primary_fingerprint: str | None = None
        self._bounds: tuple[int, int, int] | None = None

    def _bind_reader(self, reader: object) -> object:
        """Private service ownership, never a caller-supplied acceptance DTO."""
        if self._reader is not None or self._reader_token is not None:
            raise OrderMachineError("ORDER_MACHINE_READER_ALREADY_BOUND")
        self._reader, self._reader_token = reader, object()
        return self._reader_token

    def _gate_channel(
        self, token: object
    ) -> tuple[Queue[tuple[object, DispatchKey, str, int, str]], object]:
        if token is not self._reader_token or self._reader_token is None:
            raise OrderMachineError("ORDER_MACHINE_ACTUAL_READER_REQUIRED")
        return self._gate_slot, self._gate_token

    def _terminal_before_sign(
        self, writer: WriterConnection, row: OrderMachineRow, current: OrderRecord, key: DispatchKey
    ) -> bool:
        """Retire optional late DATA only, never exposure/worker/cleanup authority."""
        if current.state not in TERMINAL:
            return False
        dispatch, record = self._dispatch(writer, key)
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), current)
        if (
            row.stage != "SETTLED"
            or row.boot_id != self.boot_id
            or row.claim_mono_ns is None
            or row.claim_utc_ns is None
            or dispatch.state != "OUTCOME"
            or dispatch.sent_utc_ns is None
            or row.signed_ts_ms is not None
            or current.sent_exchange_ms is not None
            or current.pending_op is not PendingOp.NONE
            or current.cumulative_quantity not in (0, current.quantity)
        ):
            raise OrderMachineError("ORDER_MACHINE_LATE_TERMINAL_DATA_HELD")
        steps = writer.query(
            "SELECT snapshot_json FROM risk_publication WHERE snapshot_sha256=?",
            (row.financial_head,),
        )
        if len(steps) != 1 or type(steps[0][0]) is not str:
            raise OrderMachineError("ORDER_MACHINE_LATE_TERMINAL_ANCHOR_REQUIRED")
        step = decode_step(steps[0][0].encode("ascii"))
        items = [
            item
            for _index, item in step.ledger_items
            if item.spec.original.reservation_id == row.reservation_id
        ]
        if len(items) != 1:
            raise OrderMachineError("ORDER_MACHINE_LATE_TERMINAL_ANCHOR_REQUIRED")
        item = items[0]
        if (
            item.conflicts
            or item.binding is None
            or item.binding.book is not record.scope.book
            or item.binding.key != record.instrument
            or item.binding.client_order_id != record.client_id
            or item.spec.original.intent_id != record.key.intent_id
            or item.spec.original.quantity != record.quantity
            or item.phase
            not in {ReservationPhase.RELEASED, ReservationPhase.TERMINAL_PENDING_RECONCILIATION}
            or item.known_filled_units != Fraction(current.cumulative_quantity)
            or not item.events
            or item.events[-1].kind is not ReservationEventKind.TERMINAL
            or item.events[-1].units != Fraction(current.cumulative_quantity)
        ):
            raise OrderMachineError("ORDER_MACHINE_LATE_TERMINAL_ANCHOR_REQUIRED")
        # No SQL mutation. sent_exchange_ms remains honestly unknown; the
        # reservation/exposure, physical worker and all permissions stay as-is.
        return True

    def _drain_sign_pending(self, writer: WriterConnection) -> None:
        """Consume one owned native observation, never a permission/absence proof.

        The channel is bound once by the actual service owner. Its opaque token
        is not wire DATA. Only the original authenticated client completion puts
        a compact observation there, before the face classifies away sign_ts.
        The native writer independently checks the exact audited request/claim.
        """
        self._native_writer(writer)
        slot = self._gate_slot
        if type(slot) is not Queue or slot.maxsize != 1:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_GATE_CHANNEL_CHANGED")
        with slot.mutex:
            entry = slot.queue[0] if slot.queue else None
        if entry is None:
            return
        if (
            type(entry) is not tuple
            or len(entry) != _GATE_ENTRY_FIELDS
            or entry[0] is not self._gate_token
            or type(entry[1]) is not DispatchKey
            or type(entry[3]) is not int
            or entry[3] < 0
            or any(
                type(value) is not str
                or len(value) != _HASH_LENGTH
                or any(c not in "0123456789abcdef" for c in value)
                for value in (entry[2], entry[4])
            )
        ):
            raise OrderMachineError("ORDER_MACHINE_OWNED_GATE_DATA_REQUIRED")
        _token, key, request_hash, signed_ts, reply_hash = entry
        row, _baseline, current = self._stored(writer, key)
        dispatch, record = self._dispatch(writer, key)
        if (
            row.request_hash != request_hash
            or record.request_hash != request_hash
            or dispatch.state not in {"SENT", "OUTCOME"}
            or dispatch.sent_utc_ns is None
            or row.claim_mono_ns is None
            or row.stage not in {"CLAIMED", "SIGNED", "SETTLED"}
            or (row.signed_ts_ms is not None and row.signed_ts_ms != signed_ts)
        ):
            raise OrderMachineError("ORDER_MACHINE_NATIVE_SIGN_BINDING_CHANGED")
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), current)
        retained = _Sign(key, request_hash, signed_ts, reply_hash)
        with slot.mutex:
            if not slot.queue or slot.queue[0] is not entry or slot.unfinished_tasks != 1:
                raise OrderMachineError("ORDER_MACHINE_GATE_DATA_MOVED")
            with self._sign_lock:
                if self._sign is not None and self._sign != retained:
                    raise OrderMachineError("ORDER_MACHINE_GATE_DATA_STILL_OWNED")
                # Staging is not retirement. The same occupied transport cell
                # keeps the actual face from accepting another PRIMARY write.
                self._sign = retained

    def _retire_postcommit_cell(self, writer: WriterConnection) -> None:
        """Observe committed native rows before an existing callback's transaction.

        SQLite autocommit plus the actual single Writer prove these are not
        this callback's uncommitted writes. No extra transaction is opened.
        An IO/validation refusal leaves the exact cell and staged DATA held.
        """
        self._native_writer(writer)
        if writer._in_transaction or WriterConnection._connection(writer).in_transaction:
            raise OrderMachineError("ORDER_MACHINE_POSTCOMMIT_OBSERVATION_REQUIRED")
        self._drain_sign_pending(writer)
        slot = self._gate_slot
        with slot.mutex:
            entry = slot.queue[0] if slot.queue else None
        if entry is None:
            with self._sign_lock:
                if self._sign is not None:
                    raise OrderMachineError("ORDER_MACHINE_STAGED_CELL_DISAPPEARED")
            return
        _token, key, request_hash, signed_ts, reply_hash = entry
        row, _baseline, current = self._stored(writer, key)
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), current)
        persisted = row.signed_ts_ms == signed_ts
        terminal = False if persisted else self._terminal_before_sign(writer, row, current, key)
        if not persisted and not terminal:
            return
        expected = _Sign(key, request_hash, signed_ts, reply_hash)
        with slot.mutex:
            if not slot.queue or slot.queue[0] is not entry or slot.unfinished_tasks != 1:
                raise OrderMachineError("ORDER_MACHINE_GATE_DATA_MOVED")
            with self._sign_lock:
                if self._sign != expected:
                    raise OrderMachineError("ORDER_MACHINE_GATE_DATA_MOVED")
                self._sign = None
            slot._get()
            slot.unfinished_tasks = 0
            slot.all_tasks_done.notify_all()
            slot.not_full.notify()

    def _require_cell_key(self, key: DispatchKey) -> None:
        """Different PRIMARY creation/claim cannot borrow an unresolved cell."""
        with self._gate_slot.mutex:
            entry = self._gate_slot.queue[0] if self._gate_slot.queue else None
            with self._sign_lock:
                staged = self._sign
        if entry is None:
            if staged is not None:
                raise OrderMachineError("ORDER_MACHINE_STAGED_CELL_DISAPPEARED")
            return
        if (
            type(entry) is not tuple
            or len(entry) != _GATE_ENTRY_FIELDS
            or entry[0] is not self._gate_token
            or type(entry[1]) is not DispatchKey
        ):
            raise OrderMachineError("ORDER_MACHINE_OWNED_GATE_DATA_REQUIRED")
        if entry[1] != key:
            raise OrderMachineDataHeldError("ORDER_MACHINE_GATE_DATA_STILL_OWNED")
        if staged is not None and staged.key != key:
            raise OrderMachineError("ORDER_MACHINE_GATE_DATA_MOVED")

    def before_primary_pending(self, writer: WriterConnection, key: DispatchKey) -> None:
        """Native pre-TX1/TX2 observation, never a caller-provided success flag."""
        self._retire_postcommit_cell(writer)
        self._require_cell_key(key)

    def _with_sign(self, row: OrderMachineRow, current: OrderRecord) -> OrderRecord:
        with self._sign_lock:
            sign = self._sign
        if sign is None or _key(sign.key) != row.dk:
            return copy_order(current)
        if (
            sign.request_hash != row.request_hash
            or row.claim_mono_ns is None
            or row.boot_id != self.boot_id
            or (row.signed_ts_ms is not None and row.signed_ts_ms != sign.signed_ts_ms)
        ):
            raise OrderMachineError("ORDER_MACHINE_NATIVE_SIGN_BINDING_CHANGED")
        # Retain the immutable handoff horizon; its genuine timing producer is
        # still a prerequisite. sign_ts alone proves no UTC/mono conversion,
        # tightening, absence, permission or renewed deadline.
        return replace(current, sent_exchange_ms=sign.signed_ts_ms)

    def _begin_recovery(self, token: object) -> None:
        if (
            self._reader_token is None
            or token is not self._reader_token
            or self._recovery_token is not None
        ):
            raise OrderMachineError("ORDER_MACHINE_ACTUAL_STARTUP_REQUIRED")
        self._recovery_token = token

    def _end_recovery(self, token: object) -> None:
        if token is not self._recovery_token or self._recovery_token is None:
            raise OrderMachineError("ORDER_MACHINE_ACTUAL_STARTUP_REQUIRED")
        self._recovery_token = self._recovery_proof = None

    def _current_for_owner(
        self, writer: WriterConnection, key: DispatchKey
    ) -> tuple[OrderMachineRow, OrderRecord]:
        self._drain_sign_pending(writer)
        row, _baseline, current = self._stored_history(writer, key)
        if row.boot_id == self.boot_id:
            return row, current
        if self._recovery_token is None or self._recovery_token is not self._reader_token:
            raise OrderMachineError("ORDER_MACHINE_FOREIGN_BOOT_HELD")
        row, current = self._created_recovery_pending(writer, key)
        self._recovery_proof = key, effect_hash(row)
        return row, current

    def _read_owned(self, token: object, key: DispatchKey) -> OrderRecord:
        if token is not self._reader_token or self._reader_token is None:
            raise OrderMachineError("ORDER_MACHINE_ACTUAL_READER_REQUIRED")

        def read(writer: WriterConnection) -> OrderRecord:
            self._retire_postcommit_cell(writer)
            with writer.transaction():
                row, current = self._current_for_owner(writer, key)
                self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), current)
                return self._with_sign(row, current)

        return self.owner.call(read)

    def bind_bounds(self, uncertainty_ns: int, margin_ns: int, gate_ns: int) -> None:
        values = uncertainty_ns, margin_ns, gate_ns
        if any(type(value) is not int or value < 0 for value in values):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_BOUNDS_REQUIRED")
        if self._bounds is not None and self._bounds != values:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_BOUNDS_CHANGED")
        self._bounds = values

    def _native_writer(self, writer: WriterConnection) -> None:
        if (
            type(writer) is not WriterConnection
            or self.owner._writer is not writer
            or self.owner.clock is not self.clock
            or self.owner._closed
            or registered_machine(self.owner) is not self
            or get_ident() != self.owner._owner
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_TRANSACTION_REQUIRED")
        require_full(writer)

    def _writer(self, writer: WriterConnection) -> None:
        self._native_writer(writer)
        if not writer._in_transaction:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_TRANSACTION_REQUIRED")

    def _native_boot(self, record: DispatchRecord) -> None:
        # The existing fixed observer reads the kernel node; caller strings and
        # row labels alone never establish the current kernel boot.
        actual = read_boot_id()
        if actual != self.boot_id or actual != record.tx2_boot_id:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_KERNEL_BOOT_CHANGED")

    def _stage_plan_origin(
        self,
        token: object,
        prepared: PreparedEntry,
        record: DispatchRecord,
        order: OrderRecord,
        origin: bytes,
        *,
        retained_read_context: object | None = None,
    ) -> _PlanOrigin:
        """Retain exact producer DATA for the existing original native TX1 only."""
        if (
            token is not self._reader_token
            or self._reader_token is None
            or self._plan_origin is not None
            or self._primary is not None
            or type(prepared) is not PreparedEntry
            or type(record) is not DispatchRecord
            or type(order) is not OrderRecord
        ):
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_OWNER_REQUIRED")
        prepared._check(prepared._repository)
        approval = prepared.answer.approval
        if approval is None or prepared._repository._store._writer is not self.owner:
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_ADMISSION_REQUIRED")
        self._identity(record, order)
        encoded = _validated_plan_origin(origin, record, approval)
        document = loads_strict(encoded.encode("ascii"))
        if type(document) is not dict:
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_SHAPE_CHANGED")
        if document["format"] == "trader.native-plan-origin.v2":
            position, cursor = _validated_dispatch_read_context(
                document["read_context_json"], record
            )
            if (
                retained_read_context is None
                or self._reader is None
                or getattr(self._reader, "_pending_read_context", None) is not retained_read_context
                or order.pre_dispatch_position != position
                or order.fills_cursor != cursor
            ):
                raise OrderMachineError("ORDER_MACHINE_NATIVE_READ_CONTEXT_REQUIRED")
        elif (
            retained_read_context is not None
            or order.pre_dispatch_position is not None
            or order.fills_cursor is not None
        ):
            raise OrderMachineError("ORDER_MACHINE_LEGACY_READ_CONTEXT_REFUSED")
        staged = _PlanOrigin(
            self,
            prepared,
            canonical_json(record.body()),
            order_json(order),
            encoded,
            _model_origin_json(approval),
            retained_read_context,
        )
        self._plan_origin = staged
        return staged

    def _retire_plan_origin(self, staged: _PlanOrigin) -> None:
        if (
            type(staged) is not _PlanOrigin
            or staged.owner is not self
            or self._plan_origin is not staged
            or self._primary is not None
        ):
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_STILL_OWNED")
        self._plan_origin = None

    def _staged_read_context(
        self, prepared: PreparedEntry, record: DispatchRecord, baseline: OrderRecord
    ) -> bool:
        staged = self._plan_origin
        if (
            type(staged) is not _PlanOrigin
            or staged.owner is not self
            or staged.prepared is not prepared
            or staged.record_json != canonical_json(record.body())
            or staged.baseline != order_json(baseline)
            or staged.retained_read_context is None
        ):
            return False
        value = loads_strict(staged.origin_json.encode("ascii"))
        if type(value) is not dict:
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_SHAPE_CHANGED")
        if value["format"] != "trader.native-plan-origin.v2":
            return False
        position, cursor = _validated_dispatch_read_context(value["read_context_json"], record)
        return (baseline.pre_dispatch_position, baseline.fills_cursor) == (position, cursor)

    def _historical_read_context(
        self, writer: WriterConnection, record: DispatchRecord, baseline: OrderRecord
    ) -> bool:
        # Reuse the full original verified origin namespace. No extra companion
        # scan or direct-index/bounded-read claim is introduced.
        encoded = self._plan_origin_pending(writer, record.key)
        if encoded is None:
            return False
        value = loads_strict(encoded.encode("ascii"))
        if type(value) is not dict:
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_SHAPE_CHANGED")
        if value["format"] != "trader.native-plan-origin.v2":
            return False
        position, cursor = _validated_dispatch_read_context(value["read_context_json"], record)
        return (baseline.pre_dispatch_position, baseline.fills_cursor) == (position, cursor)

    def prepare_primary(
        self, prepared: PreparedEntry, record: DispatchRecord, order: OrderRecord | None
    ) -> _Primary:
        if self._primary is not None or type(prepared) is not PreparedEntry:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_PREPARATION_REQUIRED")
        from trader.risk.durable_repository import DurableRiskRepository, native_method_matches  # noqa: PLC0415 -- Original native receiver, never a supplied clock accessor.
        from trader.store.repos.risk_publication import RiskPublicationRepository  # noqa: PLC0415 -- Validate the actual fixed native source.

        repository = prepared._repository
        prepared._check(repository)
        if type(repository) is not DurableRiskRepository or not native_method_matches(
            repository.clock_source, repository, DurableRiskRepository.clock_source
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CLOCK_SOURCE_REQUIRED")
        controller = repository.clock_source()
        if type(controller) is not OwnedClockController or controller._repository is not repository:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CLOCK_SOURCE_REQUIRED")
        source = repository._store._source
        if (
            repository._store._writer is not self.owner
            or type(source) is not RiskPublicationRepository
            or source._machine is not self
            or controller._clock is not self.clock
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or record.scope.book is not RiskBook.LIVE
            or record.tx2_boot_id != self.boot_id
            or self._bounds is None
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_PRIMARY_BINDING_REQUIRED")
        baseline = None if order is None else order_json(order)
        if baseline is not None:
            checked = decode_order(baseline)
            self._identity(record, checked)
            if (
                checked.state is not OrderState.CREATED
                or checked.cumulative_quantity != 0
                or checked.pending_op is not PendingOp.NONE
                or checked.order_id is not None
                or checked.last_source is not None
                or checked.last_exchange_ms is not None
                or checked.last_observed_mono_ns is not None
                or checked.verification_due_mono_ns is not None
                or checked.expiry_reason_raw is not None
                or (
                    (checked.fills_cursor is not None or checked.pre_dispatch_position is not None)
                    and not self._staged_read_context(prepared, record, checked)
                )
                or checked.settle_window_ns != self._settle_window_ns
            ):
                raise OrderMachineError("ORDER_MACHINE_CREATED_BASELINE_REQUIRED")
        root = prepared._root
        if type(root) is not _Root:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_ROOT_REQUIRED")
        snapshot = _copy_clock_snapshot(root.clock.snapshot)
        clock_json = canonical_json(
            {
                "source": root.clock.source.value,
                "snapshot": clock_document(snapshot),
                "bounds": self._bounds,
            }
        )
        origin = self._plan_origin
        if origin is not None and (
            origin.owner is not self
            or origin.prepared is not prepared
            or origin.record_json != canonical_json(record.body())
            or origin.baseline != baseline
        ):
            raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_CHANGED")
        command = _Primary(
            self,
            prepared,
            DispatchRecord.from_body(record.body()),
            baseline,
            clock_json,
            root,
            None if origin is None else origin.origin_json,
            None if origin is None else origin.approval_json,
        )
        fingerprint = self._fingerprint(command)
        self._primary = command
        self._primary_fingerprint = fingerprint
        return command

    def retire_primary(self, command: _Primary) -> None:
        if self._primary is not command:
            raise OrderMachineError("ORDER_MACHINE_PREPARATION_OWNER_CHANGED")
        self._primary = None
        self._primary_fingerprint = None

    @staticmethod
    def _fingerprint(command: _Primary) -> str:
        return _hash(
            canonical_json(
                {
                    "record": command.record.body(),
                    "baseline": command.baseline,
                    "clock": command.clock_json,
                    "plan_origin": command.origin_json,
                    "plan_approval": command.origin_approval_json,
                }
            )
        )

    def _command(self, command: _Primary) -> None:
        if (
            type(command) is not _Primary
            or command.owner is not self
            or self._primary is not command
        ):
            raise OrderMachineError("ORDER_MACHINE_ACTUAL_PREPARATION_REQUIRED")
        from trader.store.repos.risk_publication import RiskPublicationRepository  # noqa: PLC0415 -- Validate the same original source inside its writer.

        if self._primary_fingerprint != self._fingerprint(command):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_PREPARATION_CHANGED")
        if command.origin_json is not None:
            # The original task captured this approval before the writer call.
            # Replaying its canonical model here is DATA validation, not a new
            # task/admission. Original native lease/root checks remain below.
            if type(command.origin_approval_json) is not str:
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_ADMISSION_REQUIRED")
            approval = _PLAN_APPROVAL.validate_json(command.origin_approval_json, strict=True)
            _validated_plan_origin(command.origin_json.encode("ascii"), command.record, approval)
        prepared = command.prepared
        source = prepared._repository._store._source
        if (
            type(prepared._lease_lock) is not Lock
            or type(prepared._leases) is not set
            or prepared._repository._entry_lease_lock is not prepared._lease_lock
            or prepared._repository._entry_leases is not prepared._leases
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_LEASE_REGISTRY_REQUIRED")
        with prepared._lease_lock:
            live = prepared._token in prepared._leases
        if (
            not live
            or prepared._root is not command.root
            or prepared._repository._root is not command.root
            or prepared._repository._store._writer is not self.owner
            or type(source) is not RiskPublicationRepository
            or source._machine is not self
        ):
            raise OrderMachineError("ORDER_MACHINE_NATIVE_LEASE_RETIRED")

    @staticmethod
    def _identity(record: DispatchRecord, order: OrderRecord) -> None:
        if (record.scope, record.instrument, record.family, record.client_id, record.quantity) != (
            order.scope,
            order.key,
            order.family,
            order.client_id,
            order.quantity,
        ):
            raise OrderMachineError("ORDER_MACHINE_DISPATCH_IDENTITY_CHANGED")

    def _dispatch(
        self, writer: WriterConnection, key: DispatchKey
    ) -> tuple[DispatchRow, DispatchRecord]:
        from trader.store.journal_db import DbJournal  # noqa: PLC0415 -- Fixed native journal binding.

        row = load_row(writer, DispatchRow, (_key(key),), self.clock)
        if row is None:
            raise OrderMachineError("ORDER_MACHINE_DISPATCH_MISSING")
        record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
        expected = DbJournal(self.owner, timeout_ms=self._timeout_ms)._row(record)
        if record.key != key or any(
            getattr(row, name) != value
            for name, value in vars(expected).items()
            if name not in _MUTABLE_DISPATCH
        ):
            raise OrderMachineError("ORDER_MACHINE_DISPATCH_CHANGED")
        return row, record

    def _financial(self, writer: WriterConnection, digest: str) -> None:
        from trader.store.repos.risk_publication import RiskPublicationRepository  # noqa: PLC0415 -- Fixed native financial verifier, no callback.

        verified = RiskPublicationRepository(self.owner)._verified(writer)
        rows = writer.query("SELECT seq FROM risk_publication WHERE snapshot_sha256=?", (digest,))
        if (
            verified is None
            or len(rows) != 1
            or type(rows[0][0]) is not int
            or rows[0][0] > verified.row.sequence
        ):
            raise OrderMachineError("ORDER_MACHINE_FINANCIAL_ANCHOR_MISSING")

    def _baseline_link(
        self, writer: WriterConnection, row: OrderMachineRow, record: DispatchRecord
    ) -> None:
        rows = writer.query(
            "SELECT snapshot_json FROM risk_publication WHERE snapshot_sha256=?",
            (row.baseline_financial_head,),
        )
        if len(rows) != 1 or type(rows[0][0]) is not str:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_FINANCIAL_STEP_MISSING")
        step = decode_step(rows[0][0].encode("ascii"))
        matches = [
            item
            for _index, item in step.ledger_items
            if item.spec.original.reservation_id == row.reservation_id
        ]
        if len(matches) != 1:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_RESERVATION_MISSING")
        item = matches[0]
        expected = content_hash({"dispatch": record.body(), "reservation": row.reservation_id})
        if (
            item.binding is None
            or not item.events
            or item.spec.original.intent_id != record.key.intent_id
            or item.spec.original.quantity != record.quantity
            or item.binding.book is not record.scope.book
            or item.binding.key != record.instrument
            or item.binding.client_order_id != record.client_id
            or item.events[-1].kind is not ReservationEventKind.DISPATCH
            or item.events[-1].event_id != expected
            or item.events[-1].evidence_sha256 != record.request_hash
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_DISPATCH_STEP_CHANGED")

    def _stored_history(
        self, writer: WriterConnection, key: DispatchKey
    ) -> tuple[OrderMachineRow, OrderRecord, OrderRecord]:
        self._native_writer(writer)
        AuditLog(writer, self.clock).verify_new()
        row = load_row(writer, OrderMachineRow, (_key(key),), self.clock)
        if row is None:
            raise OrderMachineError("ORDER_MACHINE_PRIMARY_SNAPSHOT_MISSING")
        dispatch, record = self._dispatch(writer, key)
        baseline, current = decode_order(row.baseline_json), decode_order(row.current_json)
        if (
            _hash(row.baseline_json) != row.baseline_hash
            or _hash(row.current_json) != row.current_hash
            or row.boot_id != record.tx2_boot_id
            or row.request_hash != record.request_hash
            or row.original_horizon_mono_ns != record.horizon_local_ns
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or record.scope.book is not RiskBook.LIVE
            or row.client_id != record.client_id
            or row.intent_id != record.key.intent_id
            or (row.book, row.venue_id, row.venue, row.symbol)
            != (
                record.scope.book,
                record.scope.venue_id,
                record.scope.segment,
                record.instrument.symbol,
            )
            or any(
                getattr(baseline, field) != getattr(current, field) for field in _IMMUTABLE_ORDER
            )
            or baseline.state is not OrderState.CREATED
            or baseline.cumulative_quantity != 0
            or baseline.pending_op is not PendingOp.NONE
            or baseline.order_id is not None
            or baseline.last_source is not None
            or baseline.last_exchange_ms is not None
            or baseline.last_observed_mono_ns is not None
            or baseline.verification_due_mono_ns is not None
            or baseline.expiry_reason_raw is not None
            or (
                (baseline.fills_cursor is not None or baseline.pre_dispatch_position is not None)
                and not self._historical_read_context(writer, record, baseline)
            )
            or row.stage not in {"CREATED", "CLAIMED", "SIGNED", "SETTLED"}
            or (row.claim_mono_ns is None) != (row.claim_utc_ns is None)
            or current.sent_mono_ns != row.claim_mono_ns
            or current.sent_exchange_ms != row.signed_ts_ms
            or current.acceptance_horizon_mono_ns != row.horizon_mono_ns
            or (
                row.horizon_mono_ns is not None
                and row.horizon_mono_ns > row.original_horizon_mono_ns
            )
        ):
            raise OrderMachineError("ORDER_MACHINE_NATIVE_SNAPSHOT_CHANGED")
        self._identity(record, baseline)
        if dispatch.state == "CREATED" and row.stage != "CREATED":
            raise OrderMachineError("ORDER_MACHINE_NATIVE_STAGE_CHANGED")
        self._financial(writer, row.baseline_financial_head)
        self._financial(writer, row.financial_head)
        self._baseline_link(writer, row, record)
        if row.clock_json is None:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CLOCK_MISSING")
        clock_data = loads_strict(row.clock_json.encode("ascii"))
        if type(clock_data) is not dict or set(clock_data) != {"source", "snapshot", "bounds"}:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CLOCK_CHANGED")
        decode_clock(clock_data["snapshot"])
        source = clock_data["source"]
        bounds = clock_data["bounds"]
        if (
            type(source) is not str
            or type(bounds) is not list
            or len(bounds) != _BOUND_COUNT
            or any(type(value) is not int or value < 0 for value in bounds)
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CLOCK_CHANGED")
        return row, baseline, current

    def _stored(
        self, writer: WriterConnection, key: DispatchKey
    ) -> tuple[OrderMachineRow, OrderRecord, OrderRecord]:
        row, baseline, current = self._stored_history(writer, key)
        if row.boot_id != self.boot_id:
            raise OrderMachineError("ORDER_MACHINE_FOREIGN_BOOT_HELD")
        return row, baseline, current

    def _created_recovery_pending(
        self, writer: WriterConnection, key: DispatchKey
    ) -> tuple[OrderMachineRow, OrderRecord]:
        """Validate original TX1 DATA only; the service owns exclusive startup admission.

        This is not a gate NEVER_SENT observation and cannot authorize any write.
        No clock conversion is needed for a durable order that never entered TX2.
        """
        row, baseline, current = self._stored_history(writer, key)
        dispatch, record = self._dispatch(writer, key)
        order = load_row(writer, OrderRow, (row.client_id,), self.clock)
        self._order_row(order, current)
        if (
            row.stage != "CREATED"
            or row.revision != 1
            or dispatch.state != "CREATED"
            or dispatch.revision != 1
            or dispatch.sent_utc_ns is not None
            or dispatch.outcome_class is not None
            or dispatch.exchange_id is not None
            or record.sign_ts_ms is not None
            or dispatch.sign_ts_ms is not None
            or dispatch.sign_ts is not None
            or row.claim_mono_ns is not None
            or row.claim_utc_ns is not None
            or row.signed_ts_ms is not None
            or row.horizon_mono_ns is not None
            or row.financial_head != row.baseline_financial_head
            or current != baseline
            or order is None
            or order.revision != 1
            or writer.query("SELECT event_id FROM order_event WHERE client_id=?", (row.client_id,))
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_CREATED_REQUIRED")
        return row, copy_order(current)

    @staticmethod
    def _order_row(row: OrderRow | None, order: OrderRecord) -> None:
        if row is None or (
            row.client_id,
            row.book,
            row.venue_id,
            row.venue,
            row.symbol,
            row.family,
            row.qty,
            row.state,
            row.pending_op,
            row.cum_qty,
            row.order_id,
            row.last_source,
            row.last_exchange_T,
            row.er,
        ) != (
            order.client_id,
            order.scope.book,
            order.scope.venue_id,
            order.scope.segment,
            order.key.symbol,
            order.family,
            order.quantity,
            None if order.state is None else order.state.value,
            order.pending_op.value,
            order.cumulative_quantity,
            order.order_id,
            None if order.last_source is None else order.last_source.value,
            order.last_exchange_ms,
            order.expiry_reason_raw,
        ):
            raise OrderMachineError("ORDER_MACHINE_SQL_STATE_CHANGED")

    def current_pending(self, writer: WriterConnection, key: DispatchKey) -> OrderRecord:
        row, current = self._current_for_owner(writer, key)
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), current)
        return copy_order(current)

    def read(self, key: DispatchKey) -> OrderRecord:
        def operation(writer: WriterConnection) -> OrderRecord:
            with writer.transaction():
                return self.current_pending(writer, key)

        return self.owner.call(operation, wait_timeout_ms=self._timeout_ms)

    def _advance_pending(
        self,
        writer: WriterConnection,
        key: DispatchKey,
        before: OrderRecord,
        evidence: OrderEvidence | LocalEvidence,
    ) -> None:
        """Materialize the original native E2 transition in its existing transaction.

        OMS has already enforced its effect/financial policy. This independently
        derives the complete DATA image and refuses missing/torn native history.
        No transaction, send, checkpoint or alternate state algorithm is created.
        """
        from trader.store.repos.risk_publication import RiskPublicationRepository  # noqa: PLC0415 -- Actual same-writer financial head only.

        self._writer(writer)
        row, _baseline, current = self._stored_history(writer, key)
        if row.boot_id != self.boot_id:
            dispatch, _record = self._dispatch(writer, key)
            if (
                self._recovery_token is None
                or self._recovery_token is not self._reader_token
                or self._recovery_proof != (key, effect_hash(row))
                or type(evidence) is not LocalEvidence
                or evidence.action is not LocalAction.NOT_SENT
                or current.state is not OrderState.CREATED
                or dispatch.state != "NOT_SENT"
                or dispatch.revision != _FIRST_CLOSE_REVISION
                or dispatch.sent_utc_ns is not None
            ):
                raise OrderMachineError("ORDER_MACHINE_FOREIGN_BOOT_HELD")
        original = copy_order(before)
        visible = self._with_sign(row, current)
        after, _effects = apply_evidence(original, evidence)
        after = copy_order(after)
        if visible not in (original, after):
            raise OrderMachineError("ORDER_MACHINE_NATIVE_PREDECESSOR_CHANGED")
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), after)
        if current == after:
            return
        if (
            after.sent_mono_ns != row.claim_mono_ns
            or after.sent_exchange_ms != visible.sent_exchange_ms
            or after.acceptance_horizon_mono_ns != row.horizon_mono_ns
        ):
            raise OrderMachineError("ORDER_MACHINE_OWNED_SIGN_DATA_REQUIRED")
        verified = RiskPublicationRepository(self.owner)._verified(writer)
        if verified is None:
            raise OrderMachineError("ORDER_MACHINE_FINANCIAL_ANCHOR_MISSING")
        document = order_json(after)
        updated = row.model_copy(
            update={
                "stage": "SETTLED",
                "signed_ts_ms": after.sent_exchange_ms,
                "current_json": document,
                "current_hash": _hash(document),
                "financial_head": verified.row.sha256,
                "revision": row.revision + 1,
                "ts_utc_ns": now(self.clock),
            }
        )
        _dispatch, record = self._dispatch(writer, key)
        replace_pending(
            writer,
            updated,
            row,
            self.clock,
            AuditContext(record.origin.value, "execution.order_machine", record.scope.book),
            "ORDER_MACHINE_NATIVE_EVIDENCE",
        )
        self._recovery_proof = None

    def create_pending(
        self, writer: WriterConnection, command: _Primary, financial_head: str
    ) -> None:
        self._writer(writer)
        self._command(command)
        if command.baseline is None:
            raise OrderMachineError("ORDER_MACHINE_INITIAL_BASELINE_REQUIRED")
        record = command.record
        self._require_cell_key(record.key)
        self._native_boot(record)
        dispatch, actual = self._dispatch(writer, record.key)
        if (
            actual != record
            or dispatch.state != "CREATED"
            or load_row(writer, OrderMachineRow, (_key(record.key),), self.clock) is not None
        ):
            raise OrderMachineError("ORDER_MACHINE_DUPLICATE_REPAIR_REFUSED")
        order = decode_order(command.baseline)
        stored = load_row(writer, OrderRow, (order.client_id,), self.clock)
        self._order_row(stored, order)
        if stored is None or stored.reservation_id is None:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_RESERVATION_MISSING")
        row = OrderMachineRow(
            dk=_key(record.key),
            client_id=order.client_id,
            intent_id=record.key.intent_id,
            book=order.scope.book,
            venue_id=order.scope.venue_id,
            venue=order.scope.segment,
            symbol=order.key.symbol,
            request_hash=record.request_hash,
            boot_id=self.boot_id,
            baseline_json=command.baseline,
            baseline_hash=_hash(command.baseline),
            baseline_financial_head=financial_head,
            reservation_id=stored.reservation_id,
            current_json=command.baseline,
            current_hash=_hash(command.baseline),
            stage="CREATED",
            original_horizon_mono_ns=record.horizon_local_ns,
            clock_json=command.clock_json,
            financial_head=financial_head,
            ts_utc_ns=now(self.clock),
        )
        context = AuditContext(record.origin.value, "execution.order_machine", record.scope.book)
        payload = {
            "table": "order_machine",
            "key": (row.dk,),
            "after": plain_object(row),
            "effect_hash": effect_hash(row),
        }
        audit = AuditLog(writer, self.clock).append_pending(
            "ORDER_MACHINE_CREATED", payload, context
        )
        insert_pending(writer, row, audit.sequence)
        if command.origin_json is not None:
            if self._plan_origin_pending(writer, record.key) is not None:
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_ALREADY_EXISTS")
            AuditLog(writer, self.clock).append_pending(
                "execution.native.plan.origin",
                {
                    "format": "trader.native-plan-origin-record.v1",
                    "dispatch_key": _key(record.key),
                    "origin_sha256": _hash(command.origin_json),
                    "origin_json": command.origin_json,
                },
                context,
            )

    def retained_pending(self, writer: WriterConnection, command: _Primary) -> None:
        self._command(command)
        row, _baseline, _current = self._stored(writer, command.record.key)
        if command.baseline is not None and row.baseline_json != command.baseline:
            raise OrderMachineError("ORDER_MACHINE_RETAINED_BASELINE_CHANGED")
        if (
            command.origin_json is not None
            and self._plan_origin_pending(writer, command.record.key) != command.origin_json
        ):
            raise OrderMachineError("ORDER_MACHINE_RETAINED_PLAN_ORIGIN_CHANGED")

    def _plan_origin_pending(self, writer: WriterConnection, key: DispatchKey) -> str | None:
        """Verify the complete native plan namespace; no damaged-prefix fallback."""
        audit = AuditLog(writer, self.clock)
        audit.verify()
        found: dict[str, str] = {}
        fields = {"format", "dispatch_key", "origin_sha256", "origin_json"}
        for action, value in audit.rows_with_prefix("execution.native.plan."):
            if (
                action != "execution.native.plan.origin"
                or set(value) != fields
                or any(type(item) is not str for item in value.values())
                or value["format"] != "trader.native-plan-origin-record.v1"
            ):
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_PREFIX_DAMAGED")
            dk, encoded, digest = (
                value["dispatch_key"],
                value["origin_json"],
                value["origin_sha256"],
            )
            if (
                not isinstance(dk, str)
                or not isinstance(encoded, str)
                or not isinstance(digest, str)
            ):
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_FIELDS_CHANGED")
            if dk in found or _hash(encoded) != digest:
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_REPEATED_OR_CHANGED")
            document = loads_strict(encoded.encode("ascii"))
            if not isinstance(document, dict) or type(document.get("record_json")) is not str:
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_DOCUMENT_CHANGED")
            record = DispatchRecord.from_body(loads_strict(document["record_json"].encode("ascii")))
            _row, actual = self._dispatch(writer, record.key)
            if dk != _key(record.key) or canonical_json(actual.body()) != document["record_json"]:
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_DISPATCH_CHANGED")
            approval_json = document.get("approval_json")
            if type(approval_json) is not str:
                raise OrderMachineError("ORDER_MACHINE_PLAN_ORIGIN_APPROVAL_REQUIRED")
            approval = _PLAN_APPROVAL.validate_json(approval_json, strict=True)
            _validated_plan_origin(encoded.encode("ascii"), actual, approval)
            found[dk] = encoded
        return found.get(_key(key))

    def _plan_origin_owned(self, key: DispatchKey) -> bytes | None:
        """Complete historical observation only; callers must replay original native context."""
        if type(key) is not DispatchKey:
            raise OrderMachineError("ORDER_MACHINE_NATIVE_KEY_REQUIRED")

        def read(writer: WriterConnection) -> bytes | None:
            self._native_writer(writer)
            with writer.transaction():
                encoded = self._plan_origin_pending(writer, key)
                return None if encoded is None else encoded.encode("ascii")

        return self.owner.call(read)

    def claim_pending(
        self, writer: WriterConnection, journal: DbJournal, record: DispatchRecord
    ) -> bool:
        from trader.risk.durable_repository import native_method_matches  # noqa: PLC0415
        from trader.store.journal_db import DbJournal  # noqa: PLC0415 -- This fixed operation owns the native transition.

        self._writer(writer)
        self._require_cell_key(record.key)
        if (
            type(journal) is not DbJournal
            or journal.owner is not self.owner
            or journal.clock is not self.clock
            or journal._machine_owner() is not self
            or self._claiming is not None
            or not native_method_matches(
                journal.mark_sent_pending, journal, DbJournal.mark_sent_pending
            )
        ):
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_TX2_REQUIRED")
        row, _baseline, current = self._stored(writer, record.key)
        dispatch, actual = self._dispatch(writer, record.key)
        if actual != record:
            raise OrderMachineError("ORDER_MACHINE_ORIGINAL_REQUEST_CHANGED")
        self._native_boot(actual)
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), current)
        if dispatch.state != "CREATED":
            return False
        if row.stage != "CREATED" or current.state is not OrderState.CREATED:
            raise OrderMachineError("ORDER_MACHINE_CREATED_PREDECESSOR_REQUIRED")
        before = self.clock.monotonic_ns()
        utc = self.clock.now_utc_ns()
        mono = self.clock.monotonic_ns()
        if (
            any(type(value) is not int or value < 0 for value in (before, utc, mono))
            or mono < before
            or mono > record.horizon_local_ns
        ):
            raise OrderMachineError("ORDER_MACHINE_CLAIM_CLOCK_REFUSED")
        # ONLY this closed function performs both the original audited SQL transition
        # and its DATA materialization. No caller-supplied state/clock record is proof.
        self._claiming = journal
        try:
            journal.mark_sent_pending(writer, record.key)
        finally:
            self._claiming = None
        handed, _ = self._dispatch(writer, record.key)
        if (
            handed.state != "SENT"
            or handed.revision != dispatch.revision + 1
            or handed.sent_utc_ns is None
        ):
            raise OrderMachineError("ORDER_MACHINE_NATIVE_SENT_TRANSITION_REQUIRED")
        changed = replace(
            current,
            state=OrderState.SENT,
            sent_mono_ns=mono,
            sent_exchange_ms=None,
            acceptance_horizon_mono_ns=record.horizon_local_ns,
        )
        self._order_row(load_row(writer, OrderRow, (row.client_id,), self.clock), changed)
        document = order_json(changed)
        updated = row.model_copy(
            update={
                "stage": "CLAIMED",
                "claim_mono_ns": mono,
                "claim_utc_ns": utc,
                "horizon_mono_ns": record.horizon_local_ns,
                "current_json": document,
                "current_hash": _hash(document),
                "revision": row.revision + 1,
                "ts_utc_ns": now(self.clock),
            }
        )
        replace_pending(
            writer,
            updated,
            row,
            self.clock,
            AuditContext(record.origin.value, "execution.order_machine", record.scope.book),
            "ORDER_MACHINE_CLAIMED",
        )
        return True
