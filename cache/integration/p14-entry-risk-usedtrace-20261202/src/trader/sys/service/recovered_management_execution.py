"""Native recovered-management composition and its original Core operation horizon.

The original horizon is issued before management work starts. Results and recovery
consume the saved object; they never invoke this producer to replace an old horizon.
Exchange-corrected pack timestamps are not inputs to this Core call-clock bracket.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Annotated, Final, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator, model_validator

from trader.agent.brain.management import ManagementReviewDelivery
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos.primary_recovery import (
    record_account_review_intake,
    recovered_account_positions,
)
from trader_domain.brain_management import ManagementTime, ManagementTradeRef, management_scope_of
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, Clock, ClockBracketRead
from trader_domain.manage_review import ReviewV2Action
from trader_domain.manage_vocab import ExitCategory, ManageAction
from trader_domain.recovered_management import (
    ManagementOperationHorizonV1,
    RecoveredManagementRequest,
    management_filters_from_spec,
    normalize_recovered_review,
)
from trader_domain.review_admissibility import review_action_refusal

if TYPE_CHECKING:
    from trader.execution.recovered_account_management import (
        RecoveredAccountManagement,
        RecoveredManagementOutcome,
    )
    from trader.risk.engine import RiskEngine
    from trader.sys.service.brain_account_context import ContextIdentity, ContextIdentityReader
    from trader_domain.brain_management import ManagementPack, ManagementScopeV1
    from trader_domain.manage_review import ReviewV2Position
    from trader_domain.recovered_primary import RecoveredAccountPosition
    from trader_domain.risk_ports import InstrumentSource

PENDING_ACTION: Final = "execution.recovered-management.pending.v1"


class ManagementIntakeTransaction(Protocol):
    """The existing native retained job and same Writer owner execute this callback.

    This is a DB-only operation on that owner, with its existing finite observation
    wait and retained physical completion. It creates no executor, queue or ACK.
    """

    async def transact(
        self,
        delivery: ManagementReviewDelivery,
        operation: Callable[[WriterConnection], str],
    ) -> str:
        """Collect only this retained delivery; another active one returns BUSY.

        The immutable delivery stays paired with the one physical job, including
        after observer cancellation. Another delivery must never collect its ACK.
        """
        ...


type StudyTransition = Callable[[WriterConnection, ManagementReviewDelivery], None]


class RecoveredManagementIntakeUnavailableError(RuntimeError):
    """Current command facts/lifecycle owner are unavailable; no durable intake ACK."""


class _PendingFactsUnavailableError(ValueError):
    """Roll back the DB-only callback before returning a retained no-ACK observation."""


def _original_horizon(delivery: ManagementReviewDelivery) -> ManagementOperationHorizonV1 | None:
    # Dual-read the pre-horizon delivery shape. An absent historical field is
    # UNKNOWN, never a reason to call issue_management_horizon at result time.
    original: object = delivery.operation_horizon
    if original is not None and type(original) is not ManagementOperationHorizonV1:
        raise TypeError("original management horizon required")
    return original


def _request_from_delivery(
    position: RecoveredAccountPosition,
    advice: ReviewV2Position,
    delivery: ManagementReviewDelivery,
    instruments: InstrumentSource | None,
) -> RecoveredManagementRequest:
    spec = None if instruments is None else instruments.instrument(position.position.key)
    if spec is not None and (spec.key, spec.family) != (
        position.position.key,
        position.position.family,
    ):
        raise ValueError("management instrument differs from the actual position")
    command = normalize_recovered_review(
        position,
        advice,
        None if spec is None else management_filters_from_spec(spec),
        mark=position.position.mark_price,
    )
    if command is None:
        raise _PendingFactsUnavailableError("current management command unavailable")
    return RecoveredManagementRequest(
        position=position,
        action=advice,
        scope=delivery.scope,
        delivery_ref=delivery.delivery_ref,
        request_id=delivery.request_id,
        request_record_hash=delivery.request_record_hash,
        dispatch_record_hash=delivery.dispatch_record_hash,
        invocation_record_hash=delivery.invocation_record_hash,
        result_record_hash=delivery.result_record_hash,
        horizon=_original_horizon(delivery),
        final_command=command,
    )


def _first_replacement_cap(
    request: RecoveredManagementRequest,
    clock: Clock,
    identity: ContextIdentity | None,
    gap_ms: int | None,
) -> int:
    horizon = request.horizon
    if (
        horizon is None
        or identity is None
        or (identity.boot_id, identity.time_namespace) != (horizon.boot_id, horizon.time_namespace)
        or type(gap_ms) is not int
        or gap_ms <= 0
    ):
        raise _PendingFactsUnavailableError("original replacement domain unavailable")
    started = clock.monotonic_ns()
    if type(started) is not int or not (
        horizon.issued_mono_ns <= started < horizon.deadline_mono_ns
    ):
        raise _PendingFactsUnavailableError("original replacement horizon expired")
    return min(horizon.deadline_mono_ns, started + gap_ms * NS_PER_MS)


def _eligible_advice(advice: ReviewV2Position) -> bool:
    if advice.action not in {
        ReviewV2Action.CLOSE,
        ReviewV2Action.REDUCE,
        ReviewV2Action.TIGHTEN_STOP,
    }:
        return False
    return review_action_refusal(ManageAction(advice.action.value), advice.reason) is None and (
        advice.action is not ReviewV2Action.TIGHTEN_STOP
        or advice.reason is ExitCategory.THESIS_INVALIDATED
    )


def _original_context(
    delivery: ManagementReviewDelivery,
) -> tuple[ManagementPack, ManagementScopeV1, ManagementOperationHorizonV1 | None]:
    if type(delivery) is not ManagementReviewDelivery:
        raise TypeError("the original journal-bound management delivery required")
    pack, scope = delivery.pack, delivery.scope
    if (
        management_scope_of(
            pack,
            original_request_ref=scope.original_request_ref,
            deadline_utc_ns=scope.deadline_utc_ns,
        )
        != scope
    ):
        raise ValueError("management delivery differs from its original pack and scope")
    answer, horizon = delivery.answer, _original_horizon(delivery)
    if answer is not None and (
        delivery.refusal_reason is not None or answer.pack_ref != scope.pack_ref
    ):
        raise ValueError("management answer differs from its original result")
    if horizon is not None and (
        horizon.original_request_ref != scope.original_request_ref
        or horizon.deadline_utc_ns != scope.deadline_utc_ns
    ):
        raise ValueError("management delivery changed the original horizon")
    return pack, scope, horizon


def commit_management_delivery(
    writer: WriterConnection,
    clock: Clock,
    delivery: ManagementReviewDelivery,
    *,
    study_transition: StudyTransition | None = None,
    instruments: InstrumentSource | None = None,
    context_identity: ContextIdentity | None = None,
    replacement_gap_ms: int | None = None,
) -> str:
    """Validate original DATA, then atomically CAS and record pending work + intake.

    The P9 journal producer binds the hashes. This callback rechecks actual Store
    rows inside FULL; it grants neither Risk approval nor execution authority.
    """
    pack, scope, horizon = _original_context(delivery)
    answer = delivery.answer
    actions = () if answer is None else answer.positions
    actionable = tuple(action for action in actions if _eligible_advice(action))
    studies = any(action.action is ReviewV2Action.RE_STUDY for action in actions)

    def apply_pending(current: WriterConnection) -> None:
        # This callback executes only after the same FULL transaction's exact
        # state/evidence/original monotonic CAS. There is no read-then-apply gap or external I/O.
        if actionable and horizon is not None:
            rows = {
                row.trade_ref: row for row in recovered_account_positions(AuditLog(current, clock))
            }
            prepared: list[RecoveredManagementRequest] = []
            replacement_caps: list[tuple[str, int]] = []
            for action in sorted(actionable, key=lambda action: action.trade_ref):
                position = rows[action.trade_ref]
                request = _request_from_delivery(position, action, delivery, instruments)
                prepared.append(request)
                if (
                    request.final_command is not None
                    and request.final_command.action is ManageAction.TIGHTEN_STOP
                ):
                    replacement_caps.append(
                        (
                            position.trade_ref,
                            _first_replacement_cap(
                                request, clock, context_identity, replacement_gap_ms
                            ),
                        )
                    )
            requests = tuple(prepared)
            if any(request.book is not pack.native_document().book for request in requests):
                raise ValueError("management pack differs from the actual position book")
            append_recovered_management_pending(
                current,
                clock,
                RecoveredManagementPendingV1(
                    delivery_ref=delivery.delivery_ref,
                    requests=requests,
                    replacement_deadlines_mono_ns=tuple(replacement_caps),
                ),
            )
        if studies:
            if study_transition is None:
                raise _PendingFactsUnavailableError("original management study owner unavailable")
            study_transition(current, delivery)

    try:
        with writer.transaction():
            disposition = record_account_review_intake(
                writer,
                clock,
                delivery_ref=delivery.delivery_ref,
                request_id=delivery.request_id,
                request_record_hash=delivery.request_record_hash,
                dispatch_record_hash=delivery.dispatch_record_hash,
                invocation_record_hash=delivery.invocation_record_hash,
                result_record_hash=delivery.result_record_hash,
                evidence_ref=scope.evidence_ref,
                deadline_utc_ns=scope.deadline_utc_ns,
                horizon=horizon,
                observation_domain=(
                    None
                    if context_identity is None
                    else (context_identity.boot_id, context_identity.time_namespace)
                ),
                versions=tuple((row.trade_ref, row.state_ver) for row in scope.positions),
                apply_pending=apply_pending
                if studies or (actionable and horizon is not None)
                else None,
            )
            if disposition == "UNAVAILABLE":
                raise _PendingFactsUnavailableError(  # noqa: TRY301 -- Raise inside FULL to force rollback.
                    "original management domain unavailable"
                )
    except _PendingFactsUnavailableError:
        # The transaction has actually rolled back. The physical retained job
        # completed normally; the Core observer below reports the unacknowledged
        # delivery without poisoning that job owner or hiding another DB error.
        return "UNAVAILABLE"
    else:
        return disposition


class RecoveredManagementIntake:
    """P9 intake adapter over the existing native retained transaction owner."""

    def __init__(
        self,
        transaction: ManagementIntakeTransaction,
        clock: Clock,
        *,
        study_transition: StudyTransition | None = None,
        instruments: InstrumentSource | None = None,
        context_identity: ContextIdentity | None = None,
        replacement_gap_ms: int | None = None,
    ) -> None:
        self._transaction, self._clock = transaction, clock
        self._study_transition = study_transition
        self._instruments, self._identity = instruments, context_identity
        self._replacement_gap_ms = replacement_gap_ms

    async def deliver(self, delivery: ManagementReviewDelivery) -> None:
        result = await self._transaction.transact(
            delivery,
            lambda writer: commit_management_delivery(
                writer,
                self._clock,
                delivery,
                study_transition=self._study_transition,
                instruments=self._instruments,
                context_identity=self._identity,
                replacement_gap_ms=self._replacement_gap_ms,
            ),
        )
        if result in {"UNAVAILABLE", "BUSY"}:
            raise RecoveredManagementIntakeUnavailableError(
                "management delivery remains unacknowledged"
            )
        if result not in {"APPLIED", "NO_EFFECT", "STALE", "EXPIRED", "DUPLICATE"}:
            raise ValueError("a confirmed original FULL intake disposition required")


class RecoveredManagementPendingV1(BaseModel):
    """A strict DB-only command payload in the existing Core audit chain.

    It records advice and the original request, never a Risk approval or venue
    effect. The enclosing FULL transaction also records the intake CAS/receipt.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)

    v: Literal[1] = 1
    delivery_ref: Annotated[StrictStr, Field(pattern=r"^rvd_[0-9A-HJKMNP-TV-Z]{26}$")]
    requests: tuple[RecoveredManagementRequest, ...]
    replacement_deadlines_mono_ns: tuple[tuple[ManagementTradeRef, ManagementTime], ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native recovered management pending version required")
        return value

    @model_validator(mode="after")
    def _one_original_delivery(self) -> Self:
        refs = tuple(request.position.trade_ref for request in self.requests)
        if not refs or refs != tuple(sorted(set(refs))):
            raise ValueError("one pending command per actual position required")
        original = self.requests[0]
        for request in self.requests:
            if (
                request.delivery_ref != self.delivery_ref
                or request.scope != original.scope
                or request.request_id != original.request_id
                or request.request_record_hash != original.request_record_hash
                or request.dispatch_record_hash != original.dispatch_record_hash
                or request.invocation_record_hash != original.invocation_record_hash
                or request.result_record_hash != original.result_record_hash
                or request.horizon is None
                or request.horizon != original.horizon
                or request.action.action
                not in {
                    ReviewV2Action.CLOSE,
                    ReviewV2Action.REDUCE,
                    ReviewV2Action.TIGHTEN_STOP,
                }
            ):
                raise ValueError("pending management requires one original executable delivery")
        cap_refs = tuple(ref for ref, _ in self.replacement_deadlines_mono_ns)
        if cap_refs != tuple(sorted(set(cap_refs))):
            raise ValueError("one original replacement cap per position required")
        requests = {request.position.trade_ref: request for request in self.requests}
        for ref, cap in self.replacement_deadlines_mono_ns:
            bound = requests.get(ref)
            if (
                bound is None
                or bound.horizon is None
                or bound.final_command is None
                or bound.final_command.action is not ManageAction.TIGHTEN_STOP
                or not bound.horizon.issued_mono_ns < cap <= bound.horizon.deadline_mono_ns
            ):
                raise ValueError("replacement cap differs from its original management command")
        return self


def recovered_management_pending(audit: AuditLog) -> tuple[RecoveredManagementPendingV1, ...]:
    """Decode original commands without reconstructing entry history or renewing clocks."""
    audit.verify()
    result: list[RecoveredManagementPendingV1] = []
    seen: set[str] = set()
    for action, payload in audit.rows_with_prefix("execution.recovered-management."):
        if action != PENDING_ACTION:
            raise ValueError("unknown recovered management audit action")
        pending = RecoveredManagementPendingV1.model_validate_json(canonical_bytes(payload))
        if pending.delivery_ref in seen:
            raise ValueError("duplicate recovered management pending command")
        seen.add(pending.delivery_ref)
        result.append(pending)
    return tuple(result)


def append_recovered_management_pending(
    writer: WriterConnection, clock: Clock, pending: RecoveredManagementPendingV1
) -> None:
    """Append inside the caller's actual FULL intake transaction, with no external I/O."""
    require_full(writer)
    if not writer.transaction_active or type(pending) is not RecoveredManagementPendingV1:
        raise ValueError("original recovered management FULL transaction required")
    original = pending.requests[0]
    if any(request.final_command is None for request in pending.requests):
        raise ValueError("a new pending command requires its final pre-Risk decision")
    required_caps = {
        request.position.trade_ref
        for request in pending.requests
        if request.final_command is not None
        and request.final_command.action is ManageAction.TIGHTEN_STOP
    }
    if required_caps != {ref for ref, _ in pending.replacement_deadlines_mono_ns}:
        raise ValueError("a new replacement requires its original persisted cap")
    if any(request.book is not original.book for request in pending.requests):
        raise ValueError("one actual management book required")
    AuditLog(writer, clock).append_pending(
        PENDING_ACTION,
        pending.model_dump(mode="json"),
        AuditContext("SYSTEM", "execution.oms.recovered_management", original.book),
    )


async def execute_recovered_management_pending(
    pending: RecoveredManagementPendingV1,
    *,
    risk: RiskEngine,
    execution: RecoveredAccountManagement,
) -> tuple[RecoveredManagementOutcome, ...]:
    """Run the saved commands through actual Risk then the existing OMS/Desk path.

    The existing native service owns when to read and run this durable payload.
    This function adds no scheduler, delivery queue, result ACK or retry attempt.
    A returned handoff/RECORDED report is not a confirmed fill or protection.
    """
    caps = dict(pending.replacement_deadlines_mono_ns)
    outcomes: list[RecoveredManagementOutcome] = []
    for request in pending.requests:
        answer = await risk.evaluate_recovered(request)
        outcomes.append(
            await execution.execute(
                request,
                answer,
                replacement_deadline_mono_ns=caps.get(request.position.trade_ref),
            )
        )
    return tuple(outcomes)


class ManagementCoreClock(Clock, Protocol):
    """The same native Core clock that supplies the original UTC/mono bracket."""

    def read_bracket(self) -> ClockBracketRead: ...


def issue_management_horizon(
    clock: ManagementCoreClock,
    identity: ContextIdentityReader,
    *,
    original_request_ref: str,
    deadline_utc_ns: int,
) -> ManagementOperationHorizonV1:
    """Capture one conservative original cap before the operation's first I/O.

    The earlier monotonic endpoint makes the cap no longer than the original
    Core UTC budget. A bracket that has consumed that budget grants no horizon.
    The caller must persist this object with the original request, once.
    """
    domain = identity.measure()
    bracket = clock.read_bracket()
    if (
        type(bracket) is not ClockBracketRead
        or bracket.monotonic_before_ns < 0
        or bracket.monotonic_after_ns < bracket.monotonic_before_ns
        or type(deadline_utc_ns) is not int
        or deadline_utc_ns <= bracket.host_utc_ns
    ):
        raise ValueError("original management clock bracket unavailable")
    cap = bracket.monotonic_before_ns + deadline_utc_ns - bracket.host_utc_ns
    if bracket.monotonic_after_ns >= cap:
        raise ValueError("original management clock bracket expired")
    return ManagementOperationHorizonV1(
        original_request_ref=original_request_ref,
        issued_utc_ns=bracket.host_utc_ns,
        deadline_utc_ns=deadline_utc_ns,
        issued_mono_ns=bracket.monotonic_before_ns,
        deadline_mono_ns=cap,
        boot_id=domain.boot_id,
        time_namespace=domain.time_namespace,
    )
