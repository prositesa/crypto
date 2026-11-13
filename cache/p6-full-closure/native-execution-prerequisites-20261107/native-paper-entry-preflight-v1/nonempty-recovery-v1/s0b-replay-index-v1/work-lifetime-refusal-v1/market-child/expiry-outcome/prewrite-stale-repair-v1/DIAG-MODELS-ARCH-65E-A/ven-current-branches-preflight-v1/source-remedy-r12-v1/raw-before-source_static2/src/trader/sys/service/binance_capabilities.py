"""Conservative native Binance planning facts; never slot or send authority.

The public adapter declaration applies to USD-M only. Installed builder rows
remain DATA, and neither their presence nor an absent vendor-parameter proof
can become a positive stop/activation/permission verdict.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Verify the actual service-owned producer graph.
from types import FunctionType
from typing import TYPE_CHECKING

from trader.adapters.binance.adapter import BinanceAdapter
from trader.adapters.binance.recon_reads import SEGMENT_PROFILES, ReadName
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.marketdata.session import MarketHub
from trader.sys.service.sbox_channel import NativeImageRegistry
from trader_domain.contract_family import ContractVenue, quantity_unit_of
from trader_domain.venue_models import ConditionalStore, MarginModeScope, VenueCapabilities
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId, require_binance_segment
from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations

if TYPE_CHECKING:
    from trader.adapters.base.face_context import RegistryInput
    from trader.config.settings import Settings
    from trader_domain.venue_models import VenueScope
    from trader_domain.venues import InstrumentKey


class NativeBinanceCapabilities:
    """One actual Store/Clock/hub and fixed installed-registry lifetime.

    Every observation rechecks current metadata under the original caller's
    deadline. No capability is inferred from an account being flat, a role
    marker, a configuration actor string or a caller-created capability DTO.
    """

    def __init__(
        self,
        settings: Settings,
        bundle: DurableBinanceClockBundle,
        source: BinanceMarketSource,
        hub: MarketHub,
        *,
        scope: VenueScope,
        registry: RegistryInput,
    ) -> None:
        require_binance_segment(scope.segment)
        if (
            type(bundle) is not DurableBinanceClockBundle
            or type(source) is not BinanceMarketSource
            or type(hub) is not MarketHub
            or type(registry.source) is not NativeImageRegistry
            or registry.source._venue is not VenueId.BINANCE
            or registry.source._settings is not settings
            or registry.source._clock is not bundle._clock
            or registry.pin is None
        ):
            raise TypeError("NATIVE_BINANCE_CAPABILITY_OWNERS_REQUIRED")
        self._bundle, self._source, self._hub = bundle, source, hub
        self._scope, self._registry = scope, registry
        self._clock = bundle._clock
        self._writer = bundle.financial._store.owner
        self._last_mono = -1
        # This constructor uses only the unsigned native public client. It does
        # not connect, sign, create a second clock source or acquire permission.
        self._adapter = BinanceAdapter(
            bundle._settings,
            bundle._transport,
            self._clock,
            read_client=bundle._raw_client,
            clock_service=bundle.service,
        )
        self._check_graph()

    def _check_graph(self) -> None:
        registry = self._registry.source
        if (
            self._source._bundle is not self._bundle
            or self._source._hub_required() is not self._hub
            or self._hub._clock is not self._clock
            or self._bundle.financial._store.owner is not self._writer
            or self._writer.clock is not self._clock
            or type(registry) is not NativeImageRegistry
            or registry.closed_now()
            or registry._pin != self._registry.pin
        ):
            raise RuntimeError("NATIVE_BINANCE_CAPABILITY_GRAPH_CHANGED")

    async def snapshot(self, key: InstrumentKey, *, deadline_ns: int) -> VenueCapabilities | None:
        self._check_graph()
        before = self._clock.monotonic_ns()
        if (
            type(deadline_ns) is not int
            or before < self._last_mono
            or before >= deadline_ns
            or key.segment is not self._scope.segment
        ):
            return None
        self._last_mono = before
        registry = self._registry.source
        if type(registry) is not NativeImageRegistry:
            raise RuntimeError("NATIVE_BINANCE_REGISTRY_CHANGED")
        def original_segment_operations() -> tuple[FunctionType, FunctionType]:
            segment_role = _NATIVE_SEGMENT_SUPPLIER
            segment_size = 7
            if type(segment_role) is not tuple or len(segment_role) != segment_size:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            segment_current = segment_role[0]
            if (
                type(segment_current) is not FunctionType
                or _native_segment_operations is not segment_current
                or segment_current.__code__ is not segment_role[1]
                or segment_current.__globals__ is not segment_role[2]
                or segment_current.__closure__ is not segment_role[3]
                or segment_current.__defaults__ is not segment_role[5]
                or segment_current.__kwdefaults__ is not segment_role[6]
                or len(segment_current.__closure__ or ()) != len(segment_role[4])
                or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
            ):
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            try:
                guard_operation, model_operation = segment_current()
            except ValueError as refusal:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
            if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
                raise ValueError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            return guard_operation, model_operation
        require_binance_segment, _ = original_segment_operations()
        require_binance_segment(key.segment)
        rows = tuple(row for row in WRITE_TABLE if row.segment is key.segment)
        for row in rows:
            actual = await registry.row(row.endpoint_id, deadline_ns=deadline_ns)
            now = self._clock.monotonic_ns()
            if now < self._last_mono or now >= deadline_ns:
                return None
            self._last_mono = now
            if actual is None or actual.registry_sha256 != self._registry.pin or actual.row != row:
                return None
            self._check_graph()
        snapshot = self._hub.view.symbol(key.symbol)
        now = self._clock.monotonic_ns()
        fetched = self._hub._tracker._fetched_mono.get(key.segment)
        if (
            now < self._last_mono
            or now >= deadline_ns
            or fetched is None
            or not 0 <= now - fetched <= self._hub._tracker.listing_max_age_ns
            or snapshot is None
            or snapshot.record.venue is not key.segment
        ):
            return None
        self._last_mono = now
        legacy = self._adapter.capabilities
        usd = key.segment is ContractVenue.USD_M
        algo_query = ReadName.ALGO_ORDER in SEGMENT_PROFILES[key.segment].rows
        algo = tuple(row for row in rows if row.operation is WriteOperation.ALGO_NEW)
        # ContractRecord does not retain original exchange-info TIF/orderTypes.
        # Therefore GTD/GTX stay unavailable rather than guessed from the venue.
        return VenueCapabilities(
            scope=self._scope,
            algo_query_by_id=algo_query,
            conditional_store=(
                ConditionalStore.SEPARATE_ALGO
                if usd and legacy.separate_conditional_store and algo_query
                else None
            ),
            algo_params_verified=bool(algo)
            and all(row.algo_params_verified is True for row in algo),
            margin_mode_scope=MarginModeScope.PER_SYMBOL,
            qty_unit=quantity_unit_of(key.segment),
            price_band=(
                snapshot.record.percent_price_up is not None
                and snapshot.record.percent_price_up > 0
                and snapshot.record.percent_price_down is not None
                and snapshot.record.percent_price_down > 0
            ),
        )
