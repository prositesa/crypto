"""E11 Domain-only one-shot write handoff after real native durable TX1/TX2.

The service owns real admission/recheck/clock/rate/approval producers and composes
this dispatcher with the actual journal and VenueWrites. No boolean admission,
risk arithmetic, Store import, signing or verified ExecutionReport is made here.
A returned adapter observation still needs the atomic OMS outcome publisher.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    SettingRequest,
    VenueAlgo,
    VenueConfig,
    VenueOrder,
    VenueResult,
)
from trader_domain.venue_ports import DispatchToken, VenueWrites
from trader_domain.venue_write_binding import WriteOperation, WriteRow

type NativeWrite = OrderRequest | AlgoRequest | AmendRequest | CancelRequest | SettingRequest
type NativeResult = VenueResult[VenueOrder] | VenueResult[VenueAlgo] | VenueResult[VenueConfig]


class DispatchBindingError(ValueError):
    """Local immutable handoff data did not match; no request text is exposed."""


class DispatchClaimPendingError(TimeoutError):
    """The real native claim may still commit; no handoff or retry is permitted."""


class DispatchClaimHeldError(RuntimeError):
    """Owned DATA still awaits convergence; no new handoff or absence proof."""


class AsyncDispatchClaim(Protocol):
    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool: ...


class DispatchUncertainty(Protocol):
    """The caller's existing current clock metadata, never a send capability."""

    def uncertainty_ns(self) -> int | None: ...


class DispatchJournal(Protocol):
    """Actual durable CREATED-only TX2 CAS, not the idempotent replay operation.

    The owner independently checks all original stored record fields and commits
    FULL before True. Already handed/terminal rows return False, never permission
    to resend. A write exception gives no capability even if commit was uncertain.
    """

    def claim_sent(self, record: DispatchRecord) -> bool: ...


@dataclass(frozen=True, slots=True)
class AcceptanceBounds:
    """The service's explicit bounds between the TX2 handoff and the stored horizon.

    P5 section 6: horizon_local = sign_local + recvWindow + uncertainty_at_sign + acceptance
    margin, and ABSENT is never decided before it (T3). AMENDMENT 5: the gate may sign up to its
    write timeout after the handoff. So the last signing time the stored horizon still covers is
    ``horizon - recvWindow - uncertainty - margin``, and the last handoff is that minus the gate
    timeout. The horizon itself is never a send deadline.
    """

    clock_uncertainty_ns: int
    acceptance_margin_ns: int
    gate_timeout_ns: int

    def __post_init__(self) -> None:
        for value in (self.clock_uncertainty_ns, self.acceptance_margin_ns, self.gate_timeout_ns):
            if type(value) is not int or value < 0:
                raise DispatchBindingError("DISPATCH_ACCEPTANCE_BOUNDS_REFUSED")


def send_window(record: DispatchRecord, bounds: AcceptanceBounds) -> tuple[int, int]:
    """(last handoff, last signing) local monotonic times the stored horizon still covers."""
    if type(bounds) is not AcceptanceBounds:
        raise DispatchBindingError("DISPATCH_ACCEPTANCE_BOUNDS_REFUSED")
    latest_sign = (
        record.horizon_local_ns
        - record.recv_window_ms * NS_PER_MS
        - bounds.clock_uncertainty_ns
        - bounds.acceptance_margin_ns
    )
    return latest_sign - bounds.gate_timeout_ns, latest_sign


class DispatchStage(StrEnum):
    """Where one handoff stopped; only the durable dispatch row state decides what follows.

    NOT_SENT: nothing was claimed, the row is still CREATED, so the never-sent O2 outcome
    applies. CLAIMED_NOT_SENT: TX2 committed SENT (the order row is SENT too), then the send
    window closed before any byte; O2 must NOT run on a SENT row, reconciliation settles it
    after the stored horizon. ALREADY_HANDED: another caller owns the row. OBSERVED: exactly
    one native write ran and returned an adapter observation.
    """

    NOT_SENT = "NOT_SENT"
    CLAIMED_NOT_SENT = "CLAIMED_NOT_SENT"
    ALREADY_HANDED = "ALREADY_HANDED"
    OBSERVED = "OBSERVED"


@dataclass(frozen=True, slots=True)
class DispatchObservation:
    """Handoff data only; an adapter result is not a verified execution report."""

    key: DispatchKey
    stage: DispatchStage
    result: NativeResult | None


def _now(clock: Clock) -> int:
    value = clock.monotonic_ns()
    if type(value) is not int or value < 0:
        raise DispatchBindingError("DISPATCH_CLOCK_REFUSED")
    return value


def _bind(
    operation: WriteOperation,
    row: WriteRow,
    proposed: NativeWrite,
    record: DispatchRecord,
    writes: VenueWrites,
    boot_id: str,
) -> NativeWrite:
    if type(operation) is not WriteOperation or type(record) is not DispatchRecord:
        raise DispatchBindingError("DISPATCH_NATIVE_DATA_REQUIRED")
    expected: type[object] = {
        WriteOperation.ORDER_NEW: OrderRequest,
        WriteOperation.ALGO_NEW: AlgoRequest,
        WriteOperation.ORDER_CANCEL: CancelRequest,
        WriteOperation.ALGO_CANCEL: CancelRequest,
        WriteOperation.ORDER_AMEND: AmendRequest,
        WriteOperation.LEVERAGE: SettingRequest,
        WriteOperation.MARGIN_TYPE: SettingRequest,
    }[operation]
    if type(proposed) is not expected:
        raise DispatchBindingError("DISPATCH_OPERATION_TYPE_REFUSED")
    copied = proposed.model_validate(proposed, strict=True)
    wire = decode(WriteRequest, record.canonical_request)
    if (
        type(boot_id) is not str
        or not boot_id
        or record.tx2_boot_id != boot_id
        or type(row) is not WriteRow
        or row.operation is not operation
        or row.segment is not record.scope.segment
        or row.endpoint_id != wire.endpoint_id
        or copied.dispatch_key != record.key
        or copied.scope != record.scope
        or writes.scope != record.scope
        or copied.key != record.instrument
        or record.request_hash != record.gate_request_sha256
    ):
        raise DispatchBindingError("DISPATCH_ORIGINAL_BINDING_CHANGED")
    if (
        isinstance(copied, OrderRequest | AlgoRequest | AmendRequest)
        and wire.envelope != copied.envelope
    ):
        raise DispatchBindingError("DISPATCH_ENVELOPE_CHANGED")
    if isinstance(copied, OrderRequest | AlgoRequest) and copied.client_id != record.client_id:
        raise DispatchBindingError("DISPATCH_CLIENT_BINDING_CHANGED")
    if isinstance(copied, OrderRequest) and (
        copied.side is not record.side
        or copied.quantity != record.quantity
        or record.kind is not JournalOrderKind.ORDER
        or copied.reduce_only is not record.reduce_only
    ):
        raise DispatchBindingError("DISPATCH_ORDER_BINDING_CHANGED")
    if isinstance(copied, AlgoRequest) and (
        record.kind is not JournalOrderKind.ALGO
        or copied.side is not record.side
        or copied.quantity != record.quantity
        or copied.reduce_only is not record.reduce_only
    ):
        raise DispatchBindingError("DISPATCH_ALGO_BINDING_CHANGED")
    if isinstance(copied, CancelRequest) and (
        (operation is WriteOperation.ORDER_CANCEL and copied.store is not OrderStore.ORDER)
        or (operation is WriteOperation.ALGO_CANCEL and copied.store is not OrderStore.ALGO)
    ):
        raise DispatchBindingError("DISPATCH_CANCEL_STORE_CHANGED")
    if isinstance(copied, SettingRequest) and (
        (
            operation is WriteOperation.LEVERAGE
            and (copied.leverage is None or copied.margin_type is not None)
        )
        or (
            operation is WriteOperation.MARGIN_TYPE
            and (copied.margin_type is None or copied.leverage is not None)
        )
    ):
        raise DispatchBindingError("DISPATCH_SETTING_KIND_CHANGED")
    return copied


def _not_sent(record: DispatchRecord, *, claimed: bool = False) -> DispatchObservation:
    return DispatchObservation(
        record.key,
        DispatchStage.CLAIMED_NOT_SENT if claimed else DispatchStage.NOT_SENT,
        VenueResult(
            ClassifiedWriteOutcome(
                OutcomeClass.NOT_SENT,
                "dispatch:claimed_local_deadline" if claimed else "dispatch:local_deadline",
                segment=record.scope.segment,
            ),
            None,
        ),
    )


async def _write(  # noqa: PLR0911 - the seven exact native verbs stay explicit
    writes: VenueWrites,
    operation: WriteOperation,
    token: DispatchToken,
    command: NativeWrite,
    deadline_ns: int,
) -> NativeResult:
    if operation is WriteOperation.ORDER_NEW and isinstance(command, OrderRequest):
        return await writes.submit_order(token, command, deadline_ns=deadline_ns)
    if operation is WriteOperation.ALGO_NEW and isinstance(command, AlgoRequest):
        return await writes.submit_algo(token, command, deadline_ns=deadline_ns)
    if operation is WriteOperation.ORDER_CANCEL and isinstance(command, CancelRequest):
        return await writes.cancel_order(token, command, deadline_ns=deadline_ns)
    if operation is WriteOperation.ALGO_CANCEL and isinstance(command, CancelRequest):
        return await writes.cancel_algo(token, command, deadline_ns=deadline_ns)
    if operation is WriteOperation.ORDER_AMEND and isinstance(command, AmendRequest):
        return await writes.amend_order(token, command, deadline_ns=deadline_ns)
    if operation is WriteOperation.LEVERAGE and isinstance(command, SettingRequest):
        return await writes.set_leverage(token, command, deadline_ns=deadline_ns)
    if operation is WriteOperation.MARGIN_TYPE and isinstance(command, SettingRequest):
        return await writes.set_margin_type(token, command, deadline_ns=deadline_ns)
    raise DispatchBindingError("DISPATCH_OPERATION_TYPE_REFUSED")


async def dispatch(  # noqa: PLR0913 - all native handoff inputs are explicit
    journal: DispatchJournal,
    writes: VenueWrites,
    operation: WriteOperation,
    row: WriteRow,
    proposed: NativeWrite,
    record: DispatchRecord,
    clock: Clock,
    *,
    boot_id: str,
    deadline_ns: int,
    bounds: AcceptanceBounds,
    claim_owner: AsyncDispatchClaim | None = None,
    uncertainty: DispatchUncertainty | None = None,
) -> DispatchObservation:
    """Claim actual TX2 once, then invoke exactly one native token-first write.

    The actual service supplies current kernel boot data, not a readiness flag, and
    the AcceptanceBounds that turn the stored horizon into the earlier send cutoff.
    Native VenueWrites independently binds the compiled request to its stored
    canonical frame. No retry, fallback, query or exchange-state guess is made.
    Cancellation/process exit propagates, leaving durable SENT for reconciliation.
    """
    if type(record) is not DispatchRecord:
        raise DispatchBindingError("DISPATCH_NATIVE_DATA_REQUIRED")
    record = DispatchRecord.from_body(record.body())
    command = _bind(operation, row, proposed, record, writes, boot_id)
    started = _now(clock)
    if type(deadline_ns) is not int or deadline_ns < 0:
        raise DispatchBindingError("DISPATCH_DEADLINE_REFUSED")
    cutoff, latest_sign = send_window(record, bounds)
    # The face's reply wait never passes the last signing time the stored horizon covers. Its
    # frame write ends at the cutoff: the face reads that cutoff (send_window()[0]) from the
    # durable context and never hands the gate a frame at or after it (P5 6, T3).
    deadline = min(deadline_ns, latest_sign)
    if started >= cutoff or deadline <= started:
        return _not_sent(record)
    claimed = (
        journal.claim_sent(record)
        if claim_owner is None
        else await claim_owner.claim_sent_async(record, deadline_ns=cutoff)
    )
    if type(claimed) is not bool:
        raise DispatchBindingError("DISPATCH_NATIVE_CLAIM_REFUSED")
    if not claimed:
        return DispatchObservation(record.key, DispatchStage.ALREADY_HANDED, None)
    after = _now(clock)
    if after < started:
        raise DispatchBindingError("DISPATCH_CLOCK_REWOUND")
    if after >= cutoff or after >= deadline:
        # Durable SENT already exists: this is not the never-sent CREATED case (O2).
        return _not_sent(record, claimed=True)
    if uncertainty is not None:
        current = uncertainty.uncertainty_ns()
        if type(current) is not int or current < 0 or current > bounds.clock_uncertainty_ns:
            # TX2 is already durable. Refuse a byte without turning SENT into
            # CREATED, running O2, or extending the original stored horizon.
            return DispatchObservation(
                record.key,
                DispatchStage.CLAIMED_NOT_SENT,
                VenueResult(
                    ClassifiedWriteOutcome(
                        OutcomeClass.NOT_SENT,
                        "dispatch:claimed_clock_uncertainty",
                        segment=record.scope.segment,
                        reason_code=RiskCode.CLOCK_SKEW,
                    ),
                    None,
                ),
            )
    token = DispatchToken(record.key)
    try:
        result = await _write(writes, operation, token, command, deadline)
    except Exception as diagnostic_error:  # noqa: BLE001 - unchanged unknown-write classification
        import traceback as diagnostic_traceback
        diagnostic_chain = diagnostic_error
        for diagnostic_index in range(4):
            if diagnostic_chain is None:
                break
            diagnostic_args = diagnostic_chain.args
            print("DIAG_SETTING_DISPATCH_EXCEPTION", {
                "chain": diagnostic_index, "type": type(diagnostic_chain).__name__,
                "message": (diagnostic_args[0][:240] if diagnostic_args
                            and type(diagnostic_args[0]) is str else "non-string args omitted"),
                "frames": tuple((frame.filename, frame.lineno, frame.name)
                                for frame in diagnostic_traceback.extract_tb(diagnostic_chain.__traceback__, limit=18)),
            }, flush=True)
            diagnostic_chain = (diagnostic_chain.__cause__ if diagnostic_chain.__cause__ is not None
                                else diagnostic_chain.__context__)
        # The native adapter normally returns its precise before/after-frame
        # classification. An uncategorized exception cannot prove zero bytes.
        result = VenueResult(
            ClassifiedWriteOutcome(
                OutcomeClass.INDETERMINATE,
                "dispatch:unclassified_write_failure",
                segment=record.scope.segment,
                reason_code=RiskCode.INDETERMINATE,
            ),
            None,
        )
    return DispatchObservation(record.key, DispatchStage.OBSERVED, result)


class _DispatchBindingOriginals:
    """Opaque defining-function provenance, never a caller's write capability."""

    __slots__ = ()
    check: object

    def __init__(self) -> None:
        raise DispatchBindingError("DISPATCH_ORIGINALS_CLOSED_COMPLETION_REQUIRED")


type _DispatchFunctionRoles = tuple[tuple[str, object, object, object], ...]
type _DispatchCheckerRole = tuple[object, object, object, object, tuple[object, ...]]


def _complete_dispatch_binding_originals() -> tuple[
    _DispatchBindingOriginals,
    _DispatchFunctionRoles,
    object,
    object,
    type[_DispatchBindingOriginals],
    tuple[tuple[str, object], ...],
    _DispatchCheckerRole,
]:
    kind = _DispatchBindingOriginals
    namespace: dict[str, object] = globals()
    holder = object.__new__(kind)
    function_type = type(_bind)
    roles: _DispatchFunctionRoles = tuple(
        (name, operation, operation.__code__, operation.__globals__)
        for name, operation in (("_bind", _bind), ("send_window", send_window), ("_write", _write))
    )

    def getter() -> _DispatchFunctionRoles:
        return check(holder)

    def check(candidate: object) -> _DispatchFunctionRoles:
        if (
            candidate is not holder
            or type(candidate) is not kind
            or namespace.get("_DispatchBindingOriginals") is not kind
            or namespace.get("_DISPATCH_BINDING_ORIGINALS") is not holder
            or namespace.get("_DISPATCH_BINDING_ROLES") is not roles
            or namespace.get("_dispatch_binding_originals") is not getter
            or getter.__code__ is not getter_code
            or getter.__globals__ is not getter_globals
            or namespace.get("_DISPATCH_BINDING_CHECK") is not check
            or kind.__mro__ != mro
            or any(vars(kind).get(name) is not original for name, original in layout)
            or any(
                type(operation) is not function_type
                or namespace.get(name) is not operation
                or getattr(operation, "__code__", None) is not code
                or getattr(operation, "__globals__", None) is not owner
                for name, operation, code, owner in roles
            )
        ):
            raise DispatchBindingError("DISPATCH_ORIGINAL_DEFINING_ROLES_REQUIRED")
        return roles

    getter_code, getter_globals = getter.__code__, getter.__globals__
    # Independent class slot plus closed singleton origin, not tuple self-assertion.
    kind.check = staticmethod(check)
    mro, layout = kind.__mro__, tuple(vars(kind).items())
    role: _DispatchCheckerRole = (
        check,
        check.__code__,
        check.__globals__,
        check.__closure__,
        tuple(cell.cell_contents for cell in check.__closure__ or ()),
    )
    return holder, roles, getter, check, kind, layout, role


(
    _DISPATCH_BINDING_ORIGINALS,
    _DISPATCH_BINDING_ROLES,
    _dispatch_binding_originals,
    _DISPATCH_BINDING_CHECK,
    _DISPATCH_BINDING_KIND,
    _DISPATCH_BINDING_LAYOUT,
    _DISPATCH_BINDING_CHECK_ROLE,
) = _complete_dispatch_binding_originals()
