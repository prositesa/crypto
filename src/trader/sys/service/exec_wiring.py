"""Phase 5 E11 service composition of the ExecEngine's keyless Binance write path.

Only trader.sys.service may compose the private trade face (AR-P-05-TRADEFACE). Here the ONE
core RateGovernor reaches the face through GovernorRateSource (P5 AMENDMENT 5 E11: core keeps the
governor below the gate's caps and reads the rate headers the gate returns), and the face's
durable contexts are read with the SAME AcceptanceBounds the dispatcher uses.

This composition never builds a live client and grants no send authority: the gate writer is
the caller's, and the keyless SignedVenueClient re-checks the software live lock on every write
and refuses before any byte while the lock is closed. A missing producer stays None, so the face
refuses before RPC (TRADE_PRODUCER_MISSING).
"""

from trader.adapters.base.face_context import GateWriter, RegistryInput
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.execution.rate import RateGovernor
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.clock import Clock
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


def compose_trade_face(
    scope: VenueScope,
    clock: Clock,
    *,
    gate: GateWriter | None,
    registry: RegistryInput | None,
    contexts: StoreDispatchContexts | None,
    governor: RateGovernor | None,
) -> BinanceTradeFace:
    """One LIVE-book Binance face over the core governor; its rows are the pinned WRITE_TABLE."""
    rates = None if governor is None else GovernorRateSource(governor, venue=VenueId.BINANCE)
    return BinanceTradeFace(
        scope,
        clock,
        rows=WRITE_TABLE,
        gate=gate,
        registry=registry,
        contexts=contexts,
        rates=rates,
    )
