"""Compose a staged venue's real reconciliation lane and protection owner.

The caller supplies existing production actors.  Finalization constructs no
entry authority, starts no worker and does not establish that restoration ran.
"""

# ruff: noqa: SLF001 -- Check the actual borrowed actor and projection identities.
from collections.abc import Mapping

from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.config.settings import Settings
from trader.execution.guard import Guard
from trader.recon.recon import CorrectedTime
from trader.recon.repairs import RepairExecutor
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.recon_runtime import NativeReconHeldError, NativeReconRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import NativeBinanceProjection
from trader.sys.venues.registry import VenueFinished, VenueParts
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


class NativeVenueFinisher:
    """The original registry callback, for one real single-desk Binance lane.

    The existing RuntimeInputs owner must supply its own registered projection
    and continues to bind/start and retire the native source after finalization.
    Missing actors and other compositions remain held, never synthetic READY.
    """

    def __init__(  # noqa: PLR0913 -- Each input is an existing execution owner.
        self,
        *,
        settings: Settings,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        machine: OrderMachineRepository,
        book: RiskBook,
        reads: Mapping[ContractVenue, BinanceReconReads],
        corrected: CorrectedTime,
        boot_id: str,
        repairs: RepairExecutor,
        guard: Guard,
        projection: NativeBinanceProjection,
    ) -> None:
        self._settings = settings
        self._store = store
        self._financial = financial
        self._machine = machine
        self._book = book
        self._reads = dict(reads)
        self._corrected = corrected
        self._boot_id = boot_id
        self._repairs = repairs
        self._guard = guard
        self._projection = projection
        self.runtime: NativeReconRuntime | None = None

    def __call__(self, parts: VenueParts) -> VenueFinished:
        repairs, guard, projection = self._repairs, self._guard, self._projection
        if (
            self.runtime is not None
            or type(parts) is not VenueParts
            or parts.venue is not VenueId.BINANCE
            or type(repairs) is not RepairExecutor
            or type(guard) is not Guard
            or type(projection) is not NativeBinanceProjection
            or len(repairs.desks) != 1
            or guard._desk is not repairs.desks[0]
            or guard._writer is not repairs._writer
            or guard._keys != repairs.desks[0]._keys
            or guard._clock is not self._store.clock
            or projection._settings is not self._settings
            or projection._store is not self._store
            or projection._financial is not self._financial
            or projection._book is not self._book
            or set(projection._reads) != set(self._reads)
            or any(projection._reads[key] is not value for key, value in self._reads.items())
        ):
            raise NativeReconHeldError("NATIVE_VENUE_FINISHER_OWNERS_REQUIRED")
        runtime = NativeReconRuntime(
            self._settings,
            self._store,
            self._financial,
            self._machine,
            book=self._book,
            venue_id=parts.venue,
            reads=self._reads,
            corrected=self._corrected,
            boot_id=self._boot_id,
            desk=repairs.desks,
            repairs=repairs,
            account=parts.accounts,
            projection=projection,
        )
        self.runtime = runtime
        return VenueFinished(lanes={self._book: runtime.lane}, guard=guard)
