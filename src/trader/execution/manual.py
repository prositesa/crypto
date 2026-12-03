"""P17 manual entry orchestration on the original risk/intake/execution pipeline.

The HTTP/Core owner supplies fresh paired-request access and the real input producer. Neither
an actor string, a saved device digest, this request ledger nor a mapped form grants permission.
The native Risk/Exec guard still establishes LIVE, current manual session, budgets and all money
protection. No implementation of those owners is invented here.

Entry claims commit on the existing Core Writer before Risk/Exec can start. Concurrent/restarted
repeats return the original terminal result or UNKNOWN, never a second submit. Unhandled faults
and cancellation retain an UNKNOWN result and remain visible. Close/Cancel and Stop require their
original reducing/TriggerEngine controllers: until supplied they fail explicitly before a claim.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.execution.engine import ExecStatus, ExecutionReport
from trader.store.repos.manual_requests import ManualRequestActor, ManualRequestState
from trader_domain.canonical_json import canonical_bytes
from trader_domain.manual_order import FormRefusal, ManualOrderChoice, map_form_to_intent
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import NEW_TRADE_ACTIONS

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine, Occupancy
    from trader.execution.intake import IntentIntake
    from trader.store.repos.manual_requests import ManualRequestRecord, ManualRequestRepository
    from trader_domain.manual_order import ManualIntentContext, ManualOrderForm, MappedManualOrder
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_limits import RiskLimitSet
    from trader_domain.risk_ports import GateAnswer, RiskGate


class ManualAccessRefusedError(ValueError):
    """The original paired request no longer exists or names another device."""


class ManualRuntimeUnavailableError(ValueError):
    """The original controller required by this action is not integrated."""


class ManualRequestAccess(Protocol):
    def current(self) -> ManualRequestActor:
        """Fresh original paired/CSRF/native-peer check; return only observed request DATA.

        Must be bound by the original server to this exact request/verb/body. It raises on any
        refusal. This is not a boolean grant, a caller JSON field, or a reusable HUMAN token.
        """
        ...


@dataclass(frozen=True, slots=True)
class ManualInputSnapshot:
    instrument: InstrumentRiskSpec
    limits: RiskLimitSet
    context: ManualIntentContext


class ManualInputSource(Protocol):
    async def capture(self, form: ManualOrderForm, *, deadline_ns: int) -> ManualInputSnapshot:
        """Actual current listing/limits/coin map/registered strategy/context from Core."""
        ...


@dataclass(frozen=True, slots=True)
class ManualSubmission:
    record: ManualRequestRecord
    replayed: bool

    def public_result(self) -> bytes:
        """No context or device metadata leaves through the result projection."""
        if self.record.result is not None:
            return self.record.result
        return canonical_bytes(
            {
                "request_id": self.record.request_id,
                "intent_id": self.record.intent.intent_id,
                "status": "UNKNOWN_OUTCOME",
                "code": "MANUAL.ORIGINAL_RESULT_PENDING",
            }
        )


def _current(access: ManualRequestAccess, expected: ManualRequestActor) -> None:
    if access.current() != expected:
        raise ManualAccessRefusedError("MANUAL_CURRENT_REQUEST_REFUSED")


def _report(report: ExecutionReport, request_id: str) -> bytes:
    return canonical_bytes(
        {
            "request_id": request_id,
            "intent_id": report.intent_id,
            "status": report.status.value,
            "client_id": report.client_id,
            "order_state": None if report.order_state is None else report.order_state.value,
            "code": None if report.code is None else report.code.value,
        }
    )


def _bound_report(report: ExecutionReport, expected_intent_id: str) -> ExecutionReport:
    if report.intent_id != expected_intent_id:
        raise ValueError("MANUAL_ORIGINAL_EXECUTION_RESULT_BINDING_REFUSED")
    return report


class ManualExecutionRuntime:
    def __init__(
        self,
        repository: ManualRequestRepository,
        *,
        source: ManualInputSource,
        risk: RiskGate,
        intake: IntentIntake,
        engine: ExecEngine,
        occupancy: Occupancy,
        max_per_min: int,
    ) -> None:
        if type(max_per_min) is not int or max_per_min <= 0:
            raise ValueError("MANUAL_REGISTERED_RATE_REQUIRED")
        self.repository = repository
        self.source, self.risk, self.intake = source, risk, intake
        self.engine, self.occupancy, self.max_per_min = engine, occupancy, max_per_min

    async def _mapped(
        self,
        form: ManualOrderForm,
        access: ManualRequestAccess,
        actor: ManualRequestActor,
        deadline: int,
    ) -> tuple[ManualInputSnapshot, MappedManualOrder | FormRefusal]:
        _current(access, actor)
        captured = await self.source.capture(form, deadline_ns=deadline)
        _current(access, actor)
        mapped = map_form_to_intent(
            form, captured.instrument, captured.limits, context=captured.context
        )
        return captured, mapped

    async def preview(
        self, form: ManualOrderForm, access: ManualRequestAccess, *, deadline_ns: int
    ) -> GateAnswer | FormRefusal:
        actor = access.current()
        if actor.verb != "orders.manual.preview":
            raise ManualAccessRefusedError("MANUAL_REQUEST_VERB_REFUSED")
        _, mapped = await self._mapped(form, access, actor, deadline_ns)
        if isinstance(mapped, FormRefusal):
            return mapped
        answer = await self.risk.dry_run(mapped.intent)
        _current(access, actor)
        if (
            answer.verdict.intent_id != mapped.intent.intent_id
            or not answer.verdict.dry_run
            or answer.approval is not None
            or answer.protection_approval is not None
        ):
            raise ValueError("MANUAL_ORIGINAL_DRY_RUN_BINDING_REFUSED")
        return answer

    async def submit(
        self, form: ManualOrderForm, access: ManualRequestAccess, *, deadline_ns: int
    ) -> ManualSubmission | FormRefusal:
        actor = access.current()
        expected_verb = {
            ManualOrderChoice.CLOSE: "orders.manual.close",
            ManualOrderChoice.CANCEL: "orders.manual.cancel",
        }.get(form.choice, "orders.manual.submit")
        if actor.verb != expected_verb:
            raise ManualAccessRefusedError("MANUAL_REQUEST_VERB_REFUSED")
        existing = await self.repository.lookup(form, actor=actor)
        _current(access, actor)
        if existing is not None:
            return ManualSubmission(existing, replayed=True)
        captured, mapped = await self._mapped(form, access, actor, deadline_ns)
        if isinstance(mapped, FormRefusal):
            return mapped
        if form.choice in {ManualOrderChoice.CLOSE, ManualOrderChoice.CANCEL}:
            raise ManualRuntimeUnavailableError("MANUAL_ORIGINAL_REDUCING_CONTROLLER_REQUIRED")
        claim = await self.repository.claim(
            form,
            captured.context,
            mapped,
            actor=actor,
            deadline_ns=deadline_ns,
            max_per_min=self.max_per_min,
        )
        if not claim.acquired:
            _current(access, actor)
            return ManualSubmission(claim.record, replayed=True)
        try:
            _current(access, actor)
            report = _bound_report(
                await self._execute(claim.record, access, actor), claim.record.intent.intent_id
            )
        except BaseException as primary:
            try:
                await self.repository.finish(
                    claim.record,
                    canonical_bytes(
                        {
                            "request_id": form.request_id,
                            "intent_id": mapped.intent.intent_id,
                            "status": "UNKNOWN_OUTCOME",
                            "code": "MANUAL.EXECUTION_INTERRUPTED",
                        }
                    ),
                    state=ManualRequestState.UNKNOWN,
                )
            except BaseException as secondary:
                raise primary from secondary
            raise
        state = (
            ManualRequestState.UNKNOWN
            if report.status in {ExecStatus.UNKNOWN_OUTCOME, ExecStatus.DUPLICATE}
            else ManualRequestState.COMPLETE
        )
        retained = await self.repository.finish(
            claim.record, _report(report, form.request_id), state=state
        )
        _current(access, actor)
        return ManualSubmission(retained, replayed=False)

    async def _execute(
        self, record: ManualRequestRecord, access: ManualRequestAccess, actor: ManualRequestActor
    ) -> ExecutionReport:
        intent = record.intent
        if intent.action not in NEW_TRADE_ACTIONS:
            raise ManualRuntimeUnavailableError("MANUAL_ENTRY_CONTROLLER_REQUIRED")
        if self.repository.owner.clock.monotonic_ns() >= record.deadline_mono_ns:
            return ExecutionReport(
                intent.intent_id, ExecStatus.NOT_SENT, code=RiskCode.STALE_INTENT
            )
        occupancy = self.occupancy.occupied(intent)
        result = await self.intake.evaluate(intent, occupancy)
        _current(access, actor)
        if result.refusal is not None:
            return ExecutionReport(intent.intent_id, ExecStatus.REFUSED, code=result.refusal)
        answer = result.answer
        if answer is None or answer.approval is None:
            codes = () if answer is None else answer.verdict.reason_codes
            return ExecutionReport(
                intent.intent_id,
                ExecStatus.REFUSED,
                code=codes[0] if codes else RiskCode.CALC_FAILURE,
            )
        # ExecEngine owns the actual current occupancy and Intake.recheck before TX1/dispatch.
        return await self.engine.submit(intent, deadline_ns=record.deadline_mono_ns)
