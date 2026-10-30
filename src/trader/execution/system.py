"""P5 E12 the system write port: protection, close, cancel and setting writes, never an entry.

The ExecEngine implements ``SystemWriter`` (ExecEngine.submit_system) over a ``SystemLedger``;
the Guard, the ProtectionDesk and the settings writer depend only on this leaf module, so the
protective path never imports the engine's Store/OMS composition, and through it trader.risk
(AR-P-05-GUARD forbids even an indirect import).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from trader.execution.dispatch import NativeResult
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import GateEnvelope, GateOrigin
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
    sent again; REFUSED means no row was stored.
    """

    key: DispatchKey
    status: SystemStatus
    client_id: str | None = None
    result: NativeResult | None = None
    code: RiskCode | None = None


class SystemLedger(Protocol):
    """TX1 and O2 of a system row.

    ``reserve`` commits the dispatch row (and, for a placement, its order row) FULL before any
    venue I/O, exactly as DbJournal.reserve; ``never_sent`` settles a row that is still CREATED
    and that no byte left (the O2 of a system row). Neither grants send authority.
    """

    def reserve(self, record: DispatchRecord) -> None: ...

    def never_sent(self, key: DispatchKey) -> None: ...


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


__all__ = ("SystemLedger", "SystemReport", "SystemStatus", "SystemWrite", "SystemWriter")
