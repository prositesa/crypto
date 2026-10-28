"""Phase 5 E4/E11 genuine Store-owned native LIVE risk financial publication.

The existing RiskEngine receives the separate native DurableRiskRepository.
The original MemoryRiskRepository and its restoration refusal remain unchanged.
This separate owner commits its entire financial transition to the actual FULL
Store before the native root may be published; no audit-tap durability is inferred.
"""

from trader.risk.clock_source import OwnedClockConfig
from trader.risk.durable_repository import DurableRiskRepository
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskState


class DurableRiskPublication:
    def __init__(
        self,
        owner: WriterThread,
        *,
        states: tuple[RiskState, ...],
        ledgers: tuple[ReservationLedger, ...],
        clock_config: OwnedClockConfig,
    ) -> None:
        store = RiskPublicationRepository(owner)
        self._store = store
        self.repository = DurableRiskRepository(
            store.native_binding(), states=states, ledgers=ledgers, clock_config=clock_config
        )

    def is_durable(self) -> bool:
        """Observe the actual FULL owner and matching committed financial root."""
        return self.repository.is_durable()
