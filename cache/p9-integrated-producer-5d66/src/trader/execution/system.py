"""P5 E12 the system write port: protection, close, cancel and setting writes, never an entry.

The ExecEngine implements ``SystemWriter`` (ExecEngine.submit_system) over a ``SystemLedger``;
the Guard, the ProtectionDesk and the settings writer depend only on this leaf module, so the
protective path never imports the engine's Store/OMS composition, and through it trader.risk
(AR-P-05-GUARD forbids even an indirect import).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from trader.execution.dispatch import AsyncDispatchClaim, NativeResult
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import GateEnvelope, GateOrigin, GuardCode, RefusalKind
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import AlgoRequest, CancelRequest, OrderRequest, SettingRequest

type SystemWrite = OrderRequest | AlgoRequest | CancelRequest | SettingRequest


class SystemStatus(StrEnum):
    """Where one system write stopped (the engine's ExecStatus vocabulary, without entries)."""

    REFUSED = "REFUSED"
    DUPLICATE = "DUPLICATE"
    NOT_SENT = "NOT_SENT"
    UNKNOWN_OUTCOME = "UNKNOWN_OUTCOME"
    RECORDED = "RECORDED"


@dataclass(frozen=True, slots=True)
class SystemReport:
    """One system write's handoff: the adapter observation for the caller's own machine.

    RECORDED carries the venue result (the caller's E2 algo/order machine settles it);
    NOT_SENT means no byte left (the ledger settled the row); UNKNOWN_OUTCOME leaves the SENT
    row for reconciliation; DUPLICATE means the dispatch key already has a row, so nothing was
    sent again (``row_state`` is that row's committed state: NOT_SENT lets the caller decide
    again under its NEXT attempt, CREATED or SENT means the write may be in flight); REFUSED
    means no row was stored.
    """

    key: DispatchKey
    status: SystemStatus
    client_id: str | None = None
    result: NativeResult | None = None
    code: RiskCode | None = None
    row_state: str | None = None


class SystemLedger(Protocol):
    """TX1 and O2 of a system row.

    ``reserve`` commits the dispatch row (and, for a placement, its order row) FULL before any
    venue I/O, exactly as DbJournal.reserve; ``never_sent`` settles a row that is still CREATED
    and that no byte left (the O2 of a system row). Neither grants send authority.
    """

    def reserve(self, record: DispatchRecord) -> None: ...

    def never_sent(self, key: DispatchKey) -> None: ...


@runtime_checkable
class AsyncSystemLedger(SystemLedger, AsyncDispatchClaim, Protocol):
    """Optional same-owner native FULL operations, never a send capability.

    The receiver retains one physical job before awaiting it. None confirms the
    actual FULL result; cancellation or an unknown/late result never means rollback.
    O2 uses the owner's captured registered cleanup observation budget, independently
    of the expired send horizon. The original synchronous ledger is unchanged.
    """

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None: ...

    async def never_sent_async(self, key: DispatchKey) -> None: ...


class SendClass(StrEnum):
    """What one system write's report means for the caller's next decision.

    ACCEPTED: the venue took it. IN_FLIGHT: it may have reached the venue (UNKNOWN, an
    INDETERMINATE answer or a DUPLICATE of a CREATED or SENT row): never send it again, query
    it. RETRY: definitively not executed and allowed again under the NEXT attempt (a local or
    race refusal, NOT_READY, an exchange rejection, a NOT_SENT row). RATE: a GUARD.RATE
    refusal (retried once). REFUSED: a categorical guard refusal, never retried as the same
    write.
    """

    ACCEPTED = "ACCEPTED"
    IN_FLIGHT = "IN_FLIGHT"
    RETRY = "RETRY"
    RATE = "RATE"
    REFUSED = "REFUSED"


def send_class(report: SystemReport) -> SendClass:  # noqa: PLR0911 - one return per class
    """Classify one report by its typed outcome, never by its stage name alone: a write the
    gate refused locally comes back RECORDED with a NOT_SENT outcome, and that is not done."""
    if report.status is SystemStatus.DUPLICATE:
        return SendClass.RETRY if report.row_state == "NOT_SENT" else SendClass.IN_FLIGHT
    if report.status is SystemStatus.UNKNOWN_OUTCOME:
        return SendClass.IN_FLIGHT
    if report.status is SystemStatus.REFUSED:
        return SendClass.RETRY
    result = report.result
    if result is None:
        return SendClass.RETRY if report.status is SystemStatus.NOT_SENT else SendClass.IN_FLIGHT
    outcome = result.outcome
    kind = outcome.outcome_class
    if kind is OutcomeClass.ACCEPTED and report.status is SystemStatus.RECORDED:
        return SendClass.ACCEPTED
    if kind is OutcomeClass.INDETERMINATE:
        return SendClass.IN_FLIGHT
    if isinstance(outcome, ClassifiedWriteOutcome):
        if outcome.refusal_kind is RefusalKind.CATEGORICAL:
            return SendClass.REFUSED
        if outcome.guard_code is GuardCode.RATE:
            return SendClass.RATE
    return SendClass.RETRY


class SystemWriter(Protocol):
    """The one write door of the protective path (ExecEngine.submit_system)."""

    async def submit_system(
        self,
        request: SystemWrite,
        *,
        family: ContractFamily,
        envelope: GateEnvelope | None,
        origin: GateOrigin,
        trade_id: str | None,
        safety_exit: bool,
        deadline_ns: int,
    ) -> SystemReport: ...


__all__ = (
    "AsyncSystemLedger",
    "SendClass",
    "SystemLedger",
    "SystemReport",
    "SystemStatus",
    "SystemWrite",
    "SystemWriter",
    "send_class",
)
