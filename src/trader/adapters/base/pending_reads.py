"""Explicit unavailable results for venue queries awaiting their owning implementation.

A partially implemented venue still satisfies the read protocol. Missing facts
never become an empty successful snapshot or an AttributeError during recovery.
"""

from trader.adapters.base.gate_read import not_built
from trader_domain.risk_inputs import BracketTable
from trader_domain.venue_models import (
    VenueAlgo,
    VenueBalance,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
)
from trader_domain.venues import InstrumentKey


def _pending[T](*inputs: object) -> VenueResult[T]:
    del inputs
    return VenueResult(not_built(), None)


class PendingVenueReads:
    """Override actual queries; all unimplemented methods remain NOT_SENT/unknown."""

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return _pending(key, client_id, deadline_ns)

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return _pending(key, client_id, deadline_ns)

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        return _pending(key, deadline_ns)

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        return _pending(key, deadline_ns)

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        return _pending(key, deadline_ns)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        return _pending(deadline_ns)

    async def fills_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        return _pending(key, since_ms, until_ms, deadline_ns)

    async def orders_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        return _pending(key, since_ms, until_ms, deadline_ns)

    async def algos_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        return _pending(key, since_ms, until_ms, deadline_ns)

    async def liquidations_since(
        self, key: InstrumentKey | None, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        return _pending(key, since_ms, until_ms, deadline_ns)

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        return _pending(start_ms, end_ms, deadline_ns)

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return _pending(key, deadline_ns)

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return _pending(deadline_ns)

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return _pending(deadline_ns)

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return _pending(deadline_ns)

    async def trading_status(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return _pending(key, deadline_ns)

    async def brackets(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[BracketTable]:
        return _pending(key, deadline_ns)

    async def commission(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return _pending(key, deadline_ns)
