"""Phase 5 E4/E11 genuine Store-owned native LIVE risk financial publication.

The existing RiskEngine receives the same native MemoryRiskRepository for its
calculations and owned source controls. That memory object remains nondurable.
This separate owner commits its entire financial transition to the actual FULL
Store before the native root may be published; no audit-tap durability is inferred.
"""

from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import MemoryRiskRepository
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
        current = store.load()
        self._store = store
        self.repository = MemoryRiskRepository(
            states=states,
            ledgers=ledgers,
            clock_config=clock_config,
            financial_publisher=self._publish,
            restored_financial=None if current is None else current.snapshot,
        )
        actual = self.repository.financial_snapshot()
        if current is None:
            store.publish(None, actual)
        elif actual != current.snapshot:
            raise AuditWriteError("DB_FINANCIAL_RESTORATION_CHANGED")

    def _publish(self, before: bytes, after: bytes) -> None:
        self._store.publish(before, after)

    def is_durable(self) -> bool:
        """Observe the actual FULL owner and matching committed financial root."""
        current = self._store.load()
        if current is None or current.snapshot != self.repository.financial_snapshot():
            raise AuditWriteError("DB_FINANCIAL_PUBLICATION_NOT_CURRENT")
        return True
