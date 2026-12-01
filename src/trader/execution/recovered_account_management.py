"""Actual position management through the existing normal SYSTEM write door.

The caller passes the existing RiskEngine result and retains its physical work.
This adapter owns no pending queue, entry reservation, journal, ACK or replacement
engine. The Core source must supply a fresh owned position and the existing
KernelGuard must run again immediately before the actual action. The native gate
still classifies and checks the reduce-only request itself.
"""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import Protocol

from trader.execution.protection import (
    MoveOutcome,
    ProtectionDesk,
    RecoveredProtectionBinding,
    book_letter,
    system_envelope,
)
from trader.execution.system import SystemReport, SystemWriter
from trader_domain.clock import Clock
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.guard_wire import GateEffect, GateEnvelope
from trader_domain.manage_review import ReviewV2Action
from trader_domain.manage_vocab import ExitCategory, ManageAction
from trader_domain.recovered_management import (
    RecoveredManagementRequest,
    normalize_recovered_review,
)
from trader_domain.recovered_management import (
    management_filters_from_spec as management_filters,
)
from trader_domain.recovered_primary import RecoveredAccountPosition
from trader_domain.review_admissibility import review_action_refusal
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import (
    OrderRequest,
    OrderType,
    RespType,
    StpMode,
    VenueCapabilities,
)

__all__ = (
    "RecoveredAccountManagement",
    "RecoveredManagementCurrent",
    "RecoveredManagementGuard",
    "RecoveredManagementOutcome",
    "RecoveredManagementSource",
    "RecoveredManagementStatus",
    "management_filters",
    "management_order",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveredManagementCurrent:
    """Fresh source DATA; None evidence is uncertainty, never an empty success."""

    position: RecoveredAccountPosition | None
    evidence_ref: str | None
    boot_id: str
    time_namespace: str
    spec: InstrumentRiskSpec | None
    capabilities: VenueCapabilities
    envelope: GateEnvelope
    liquidation_status: LiquidationStatus | None = None
    coexistence: bool = False


class RecoveredManagementSource(Protocol):
    """The same native owned-position source, read again at the actual action."""

    async def current(
        self, request: RecoveredManagementRequest, *, deadline_ns: int
    ) -> RecoveredManagementCurrent: ...


class RecoveredManagementGuard(Protocol):
    """The existing KernelGuard adapter; this check has no I/O or send authority."""

    def check(
        self, request: RecoveredManagementRequest, current: RecoveredManagementCurrent
    ) -> RiskCode | None: ...


class RecoveredManagementStatus(StrEnum):
    HELD = "HELD"
    NO_EFFECT = "NO_EFFECT"
    HANDED_OFF = "HANDED_OFF"


@dataclass(frozen=True, slots=True)
class RecoveredManagementOutcome:
    """A handoff is not a fill or verified replacement."""

    status: RecoveredManagementStatus
    code: RiskCode | None = None
    report: SystemReport | None = None
    move: MoveOutcome | None = None


def _semantic_key(position: RecoveredAccountPosition) -> tuple[object, ...]:
    protection = position.protection
    native = position.position
    return (
        position.trade_ref,
        position.state_ver,
        native.scope,
        native.key,
        native.family,
        native.signed_quantity,
        native.entry_price,
        position.retired,
        position.stop_price,
        None if protection is None else protection.semantic_key(),
    )


def _bound_current(
    request: RecoveredManagementRequest, current: RecoveredManagementCurrent
) -> bool:
    if type(current) is not RecoveredManagementCurrent:
        return False
    position = current.position
    spec = current.spec
    return (
        type(current) is RecoveredManagementCurrent
        and position is not None
        and type(position) is RecoveredAccountPosition
        and not position.retired
        and current.evidence_ref == request.scope.evidence_ref
        and _semantic_key(position) == _semantic_key(request.position)
        and (
            spec is None
            or (
                type(spec) is InstrumentRiskSpec
                and (spec.key, spec.family) == (position.position.key, position.position.family)
            )
        )
        and type(current.capabilities) is VenueCapabilities
        and current.capabilities.scope == position.position.scope
        and type(current.envelope) is GateEnvelope
        and current.envelope.effect is GateEffect.RISK_REDUCING
    )


def _review_refusal(request: RecoveredManagementRequest) -> RiskCode | None:
    action = request.action.action
    if action in {ReviewV2Action.CLOSE, ReviewV2Action.REDUCE, ReviewV2Action.TIGHTEN_STOP}:
        if review_action_refusal(ManageAction(action.value), request.action.reason) is not None:
            return RiskCode.REDUCE_ONLY_REQUIRED
        if (
            action is ReviewV2Action.TIGHTEN_STOP
            and request.action.reason is not ExitCategory.THESIS_INVALIDATED
        ):
            # This recovered request carries no original R/profile/MFE/code ceiling.
            return RiskCode.STATE_NOT_RESTORED
    return None


def _command_is_current(
    request: RecoveredManagementRequest, current: RecoveredManagementCurrent
) -> bool:
    position = current.position
    if request.final_command is None or position is None:
        return False
    normalized = normalize_recovered_review(
        position,
        request.action,
        None if current.spec is None else management_filters(current.spec),
        mark=position.position.mark_price,
    )
    return normalized is not None and normalized == request.final_command


def management_order(
    request: RecoveredManagementRequest, current: RecoveredManagementCurrent
) -> OrderRequest:
    """Send the exact command finalized and audited before Risk, without re-sizing."""
    if _review_refusal(request) is not None:
        raise ValueError("the original review policy refuses this recovered action")
    if not _bound_current(request, current):
        raise ValueError("current recovered management binding required")
    if not _command_is_current(request, current):
        raise ValueError("final command changed or would leave an unplaceable remainder")
    command = request.final_command
    if command is None or command.quantity is None:
        raise ValueError("an original finalized management command required")
    position = request.position.position
    held = abs(Fraction(position.signed_quantity))
    action = command.action
    if action is ManageAction.CLOSE:
        purpose, role = DispatchPurpose.MANAGEMENT_CLOSE, ClientIdRole.CLS
    elif action is ManageAction.REDUCE:
        purpose, role = DispatchPurpose.MANAGEMENT_REDUCE, ClientIdRole.RED
    else:
        raise ValueError("a close or reduction is required")
    exact = Fraction(command.quantity)
    spec = current.spec
    if spec is None:
        if (
            action is not ManageAction.CLOSE
            or request.action.action is not ReviewV2Action.CLOSE
            or exact != held
        ):
            raise ValueError("actual filters required to finalize this management command")
    else:
        step = Fraction(spec.market_step)
        if (
            exact <= 0
            or exact % step != 0
            or exact < Fraction(spec.market_min_qty)
            or exact > Fraction(spec.market_max_qty)
            or (action is ManageAction.CLOSE and exact != held)
        ):
            raise ValueError("requested recovered quantity is outside current market filters")
        remainder = held - exact
        if (
            action is ManageAction.REDUCE
            and remainder > 0
            and remainder < Fraction(spec.market_min_qty)
        ):
            raise ValueError("requested reduction leaves an unplaceable remainder")
    dispatch = DispatchKey(request.intent_id, purpose, 0, 0)
    envelope = system_envelope(current.envelope)
    return OrderRequest(
        scope=position.scope,
        key=position.key,
        dispatch_key=dispatch,
        envelope=envelope,
        client_id=client_id(
            dispatch, role, book_letter(position.scope.book), position.scope.segment, 0
        ),
        side=Side.SELL if position.signed_quantity > 0 else Side.BUY,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.MARKET,
        quantity=command.quantity,
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )


class RecoveredAccountManagement:
    """Recheck actual current ownership/Guard, then use the existing OMS/Desk."""

    def __init__(
        self,
        *,
        clock: Clock,
        source: RecoveredManagementSource,
        guard: RecoveredManagementGuard,
        writer: SystemWriter,
        desk: ProtectionDesk,
    ) -> None:
        self._clock, self._source, self._guard = clock, source, guard
        self._writer, self._desk = writer, desk

    # Keep distinct original/source/Guard no-send gates together.
    async def execute(  # noqa: C901, PLR0911, PLR0912
        self,
        request: RecoveredManagementRequest,
        answer: GateAnswer,
        *,
        replacement_deadline_mono_ns: int | None = None,
    ) -> RecoveredManagementOutcome:
        if type(request) is not RecoveredManagementRequest or type(answer) is not GateAnswer:
            raise TypeError("actual recovered request and Risk answer required")
        refusal = _review_refusal(request)
        if refusal is not None:
            return RecoveredManagementOutcome(RecoveredManagementStatus.HELD, refusal)
        verdict = answer.verdict
        if (
            verdict.intent_id != request.intent_id
            or verdict.book is not request.book
            or verdict.venue is not request.position.position.scope.segment
            or verdict.effect is not IntentEffect.RISK_REDUCING
            or verdict.dry_run
            or answer.approval is not None
            or answer.protection_approval is not None
        ):
            return RecoveredManagementOutcome(
                RecoveredManagementStatus.HELD, RiskCode.REDUCE_ONLY_REQUIRED
            )
        if verdict.decision is not VerdictDecision.APPROVED:
            code = (
                verdict.reason_codes[0] if verdict.reason_codes else RiskCode.REDUCE_ONLY_REQUIRED
            )
            return RecoveredManagementOutcome(RecoveredManagementStatus.HELD, code)
        action = request.action.action
        if action in {ReviewV2Action.HOLD, ReviewV2Action.RE_STUDY}:
            return RecoveredManagementOutcome(RecoveredManagementStatus.NO_EFFECT)
        command = request.final_command
        if command is None:
            return RecoveredManagementOutcome(
                RecoveredManagementStatus.HELD, RiskCode.STATE_NOT_RESTORED
            )
        horizon = request.horizon
        now = self._clock.monotonic_ns()
        if (
            horizon is None
            or type(now) is not int
            or not horizon.issued_mono_ns <= now < horizon.deadline_mono_ns
        ):
            return RecoveredManagementOutcome(RecoveredManagementStatus.HELD, RiskCode.STALE_INTENT)
        current = await self._source.current(request, deadline_ns=horizon.deadline_mono_ns)
        if type(current) is not RecoveredManagementCurrent or not _bound_current(request, current):
            return RecoveredManagementOutcome(RecoveredManagementStatus.HELD, RiskCode.STALE_INTENT)
        if not _command_is_current(request, current):
            return RecoveredManagementOutcome(
                RecoveredManagementStatus.HELD,
                RiskCode.STATE_NOT_RESTORED
                if current.spec is None
                else RiskCode.SIZE_BELOW_MINIMUM,
            )
        if (
            horizon.remaining_ns(
                monotonic_ns=self._clock.monotonic_ns(),
                boot_id=current.boot_id,
                time_namespace=current.time_namespace,
            )
            is None
        ):
            return RecoveredManagementOutcome(RecoveredManagementStatus.HELD, RiskCode.STALE_INTENT)
        refused = self._guard.check(request, current)
        if refused is not None:
            return RecoveredManagementOutcome(RecoveredManagementStatus.HELD, refused)
        if command.action is ManageAction.TIGHTEN_STOP:
            trigger = command.stop
            if trigger is None:
                raise ValueError("a tightening requires its actual proposed stop")
            position = current.position
            spec = current.spec
            if position is None or spec is None or replacement_deadline_mono_ns is None:
                return RecoveredManagementOutcome(
                    RecoveredManagementStatus.HELD, RiskCode.STATE_NOT_RESTORED
                )

            async def recheck() -> RiskCode | None:
                refreshed = await self._source.current(
                    request, deadline_ns=horizon.deadline_mono_ns
                )
                if not _bound_current(request, refreshed):
                    return RiskCode.STALE_INTENT
                if not _command_is_current(request, refreshed):
                    return RiskCode.SIZE_BELOW_MINIMUM
                if (
                    horizon.remaining_ns(
                        monotonic_ns=self._clock.monotonic_ns(),
                        boot_id=refreshed.boot_id,
                        time_namespace=refreshed.time_namespace,
                    )
                    is None
                ):
                    return RiskCode.STALE_INTENT
                return self._guard.check(request, refreshed)

            move = await self._desk.move_recovered_stop(
                RecoveredProtectionBinding(
                    position=position,
                    intent_id=request.intent_id,
                    spec=spec,
                    capabilities=current.capabilities,
                    envelope=system_envelope(current.envelope),
                    liquidation_status=current.liquidation_status,
                    coexistence=current.coexistence,
                    replacement_deadline_mono_ns=replacement_deadline_mono_ns,
                ),
                trigger,
                deadline_ns=horizon.deadline_mono_ns,
                recheck=recheck,
            )
            return RecoveredManagementOutcome(
                RecoveredManagementStatus.HANDED_OFF
                if move.applied
                else RecoveredManagementStatus.HELD,
                code=move.code,
                move=move,
            )
        try:
            order = management_order(request, current)
        except ValueError:
            return RecoveredManagementOutcome(
                RecoveredManagementStatus.HELD, RiskCode.SIZE_BELOW_MINIMUM
            )
        report = await self._writer.submit_system(
            order,
            family=request.position.position.family,
            envelope=order.envelope,
            origin=system_envelope(current.envelope).origin,
            trade_id=request.position.trade_ref,
            safety_exit=False,
            deadline_ns=horizon.deadline_mono_ns,
        )
        return RecoveredManagementOutcome(RecoveredManagementStatus.HANDED_OFF, report=report)
