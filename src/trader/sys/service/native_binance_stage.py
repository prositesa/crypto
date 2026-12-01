"""Construction-only Binance registry stage owned by one native service lifetime.

No stream is opened and no reconciliation, Risk restore or readiness is asserted.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- This factory composes the actual existing native owners.
import asyncio
from typing import TYPE_CHECKING

from trader.adapters.binance.adapter import BinanceAdapter
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.user_stream import Attribution, BinanceUserStream
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.keys import (
    EXEC_REPORT_WAIT_MS,
    RATE_IP_WEIGHT_FRACTION,
    RATE_ORDER_FRACTION,
    RECON_ACCOUNT_MAX_AGE_MS,
    RISK_GUARD_FACTS_MAX_AGE_MS,
)
from trader.config.settings import Settings
from trader.execution.rate import VenueRatePolicy
from trader.marketdata.clock_sync import RestTimeSource
from trader.marketdata.session import MarketHub
from trader.store.repos.account_seed import AccountSeedStore
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.guard_stream import NativeGuardFacts
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader.sys.service.sbox_channel import NativeImageRegistry
from trader.sys.venues.registry import VenueRegistry, VenueStageSpec, stage_registry
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import RateLimitInterval, RateLimitType
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.venue_models import VenueScope
from trader_domain.venues import BINANCE_SEGMENTS, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.adapters.base.face_context import RegistryInput
    from trader.store.connection import WriterConnection


class NativeBinanceStageUnavailableError(RuntimeError):
    """The original construction facts are not presently available."""


def _observed[T](task: asyncio.Task[T]) -> None:
    if not task.cancelled():
        task.exception()


class NativeBinanceStage:
    """Own the staged registry, its real seed store and unopened user streams."""

    def __init__(  # noqa: PLR0913 -- The existing native graph has distinct owners.
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        bundle: DurableBinanceClockBundle,
        source: BinanceMarketSource,
        hub: MarketHub,
        guard: NativeGuardFacts,
        metadata: RegistryInput,
        *,
        scope: VenueScope,
        on_failure: Callable[[BaseException], None],
    ) -> None:
        from trader.adapters.base.sbox_verbs import StreamHub  # noqa: PLC0415 -- Existing relay owner.

        stream_hub = guard._hub
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(bundle) is not DurableBinanceClockBundle
            or type(source) is not BinanceMarketSource
            or type(hub) is not MarketHub
            or type(guard) is not NativeGuardFacts
            or type(stream_hub) is not StreamHub
            or type(scope) is not VenueScope
            or scope.book is not RiskBook.LIVE
            or scope.venue_id is not VenueId.BINANCE
            or scope.segment is not ContractVenue.USD_M
            or type(metadata.source) is not NativeImageRegistry
            or metadata.source._venue is not VenueId.BINANCE
            or metadata.source._settings is not settings
            or metadata.source._clock is not store.clock
            or metadata.source.closed_now()
            or metadata.pin is None
            or metadata.source._pin != metadata.pin
            or bundle.financial._store.owner is not store.core_writer
            or source._bundle is not bundle
            or source._hub is not hub
            or hub._clock is not store.clock
            or stream_hub._clock is not store.clock
            or not callable(on_failure)
        ):
            raise TypeError("NATIVE_BINANCE_STAGE_ORIGINAL_OWNERS_REQUIRED")
        self.settings, self.store, self.bundle = settings, store, bundle
        self.source, self.hub, self.guard, self.metadata = source, hub, guard, metadata
        self.scope = scope
        self.stream_hub = stream_hub
        self._on_failure = on_failure
        self.seed: AccountSeedStore | None = None
        self.streams: NativeVenueStreams | None = None
        self.registry: VenueRegistry | None = None
        self._task: asyncio.Task[VenueRegistry | None] | None = None
        self._deadline_ns: int | None = None
        self._retirement: asyncio.Task[None] | None = None
        self._closed = False
        self.status = "PENDING"

    def _connected(self) -> frozenset[VenueId] | None:
        try:
            facts, received = self.guard.facts_with_receipt()
            now = self.store.clock.monotonic_ns()
        except GuardUnavailable:
            return None
        max_age_ns = self.settings.get(RISK_GUARD_FACTS_MAX_AGE_MS) * 1_000_000
        if not 0 <= now - received <= max_age_ns:
            return None
        return frozenset(facts.venues)

    async def prepare(self, *, deadline_ns: int) -> VenueRegistry | None:
        """Observe the one original construction; cancellation does not abandon it."""
        if self._closed:
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_CLOSED")
        if self._task is None:
            if type(deadline_ns) is not int or deadline_ns <= self.store.clock.monotonic_ns():
                raise TimeoutError("NATIVE_STAGE_ORIGINAL_DEADLINE_EXPIRED")
            self._deadline_ns = deadline_ns
            self._task = asyncio.create_task(self._prepare(deadline_ns))
            self._task.add_done_callback(_observed)
        original = self._deadline_ns
        if original is None:
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_ORIGINAL_DEADLINE_REQUIRED")
        if self._task.done():
            result = self._task.result()
            if result is not None:
                return result
            # No owner was constructed on an unavailable initial observation.
            # A later explicit caller may observe new facts under the SAME deadline.
            if self.store.clock.monotonic_ns() >= original:
                raise TimeoutError("NATIVE_STAGE_ORIGINAL_DEADLINE_EXPIRED")
            self._task = asyncio.create_task(self._prepare(original))
            self._task.add_done_callback(_observed)
        remaining = original - self.store.clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("NATIVE_STAGE_ORIGINAL_DEADLINE_EXPIRED")
        async with asyncio.timeout(remaining / 1_000_000_000):
            return await asyncio.shield(self._task)

    async def _prepare(  # noqa: C901, PLR0912, PLR0915 -- One original staged owner transaction.
        self, deadline_ns: int
    ) -> VenueRegistry | None:
        connected = self._connected()
        if connected is None:
            self.status = "GUARD_UNKNOWN"
            return None
        if not connected:
            self.status = "NO_CONNECTED_VENUE"
            return None
        if connected != frozenset({VenueId.BINANCE}):
            self.status = "OTHER_CONNECTED_VENUE"
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_OTHER_CONNECTED_VENUE_REQUIRED")
        listings = tuple(self.hub.listing(segment) for segment in BINANCE_SEGMENTS)
        now = self.store.clock.monotonic_ns()
        if any(listing is None for listing in listings) or any(
            (age := self.hub._tracker.listing_age_ns(segment, now)) is None
            or age > self.hub._tracker.listing_max_age_ns
            for segment in BINANCE_SEGMENTS
        ):
            self.status = "LISTING_UNKNOWN"
            return None
        by_symbol: dict[str, set[ContractVenue]] = {}
        for segment, listing in zip(BINANCE_SEGMENTS, listings, strict=True):
            if listing is None:
                raise NativeBinanceStageUnavailableError("NATIVE_STAGE_LISTING_CHANGED")
            for symbol in listing.listed_symbols:
                by_symbol.setdefault(symbol, set()).add(segment)
        attribution = Attribution(
            {
                name: next(iter(segments))
                for name, segments in by_symbol.items()
                if len(segments) == 1
            }
        )
        clock = self.store.clock
        adapter = BinanceAdapter(
            self.bundle._settings,
            self.bundle._transport,
            clock,
            read_client=self.bundle._raw_client,
            clock_service=self.bundle.service,
        )
        remaining = deadline_ns - clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("NATIVE_STAGE_ORIGINAL_DEADLINE_EXPIRED")
        async with asyncio.timeout(remaining / 1_000_000_000):
            info = await adapter.exchange_info()
        orders = {
            row.limit
            for row in info.rate_limits
            if row.rate_limit_type is RateLimitType.ORDERS
            and row.interval is RateLimitInterval.MINUTE
            and row.interval_num == 1
        }
        pool = self.bundle._budgets[HostKind.FUTURES]
        if (
            type(pool) is not WeightBudget
            or self.bundle._budgets[HostKind.COIN_M] is not pool
            or len(orders) != 1
            or type(pool._limit) is not int
            or pool._limit <= 0
            or pool._fraction != self.settings.get(RATE_IP_WEIGHT_FRACTION)
        ):
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_RATE_FACTS_UNAVAILABLE")
        policy = VenueRatePolicy(
            pool._limit,
            pool._fraction,
            next(iter(orders)),
            self.settings.get(RATE_ORDER_FRACTION),
        )
        wait = self.settings.get(EXEC_REPORT_WAIT_MS)
        seed = AccountSeedStore(
            self.store.core_writer, books=frozenset({RiskBook.LIVE}), on_failure=self._on_failure
        )
        self.seed = seed
        failure: BaseException | None = None
        try:
            seeds = await seed.load(tuple(VenueId), timeout_ms=wait)
        except BaseException as error:  # noqa: BLE001 -- Join the actual Writer before propagating.
            failure = error
            seeds = {}
        try:
            # The same single Writer completes its earlier callback before this
            # metadata read, even when the load observer timed out/cancelled.
            def writer_barrier(writer: WriterConnection) -> str:
                return writer.settings.path.name

            if await self.store.core_writer.run(writer_barrier) != "core.db":
                raise NativeBinanceStageUnavailableError("NATIVE_STAGE_WRITER_CHANGED")  # noqa: TRY301 -- Both failures share the retirement path.
        except BaseException as error:
            if failure is not None:
                raise BaseExceptionGroup(
                    "NATIVE_STAGE_LOAD_RETIREMENT_FAILED", [failure, error]
                ) from None
            raise
        if failure is not None:
            raise failure
        if any(
            account.positions or account.working_entries
            for venue, books in seeds.items()
            if venue not in connected
            for account in books.values()
        ):
            self.status = "RETAINED_EXPOSURE_UNACCOUNTED"
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_RETAINED_EXPOSURE_UNACCOUNTED")
        if any(
            row.venue is not self.scope.segment
            for account in seeds.get(VenueId.BINANCE, {}).values()
            for row in (*account.positions, *account.working_entries)
        ):
            self.status = "RETAINED_EXPOSURE_UNACCOUNTED"
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_RETAINED_EXPOSURE_UNACCOUNTED")
        if self._closed or self._connected() != connected:
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_CONNECTION_CHANGED")
        if clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("NATIVE_STAGE_ORIGINAL_DEADLINE_EXPIRED")
        if any(
            self.hub.listing(segment) is not listing
            for segment, listing in zip(BINANCE_SEGMENTS, listings, strict=True)
        ):
            raise NativeBinanceStageUnavailableError("NATIVE_STAGE_LISTING_CHANGED")
        streams = {
            self.scope: BinanceUserStream(
                self.scope,
                hub=self.stream_hub,
                clock=clock,
                attribution=attribution,
            )
        }
        self.streams = NativeVenueStreams(streams, on_failure=self._on_failure)

        def budget_factory(
            actual_clock: object, *, limit_per_minute: int, non_protect_fraction: float
        ) -> WeightBudget:
            if (
                actual_clock is not clock
                or limit_per_minute != pool._limit
                or non_protect_fraction != pool._fraction
            ):
                raise NativeBinanceStageUnavailableError("NATIVE_STAGE_WEIGHT_POOL_CHANGED")
            return pool

        spec = VenueStageSpec(
            venue=VenueId.BINANCE,
            books=seed.books,
            rate_policy=policy,
            budget_factory=budget_factory,
            time_source=RestTimeSource(self.bundle.metered_rest),
            stream=self.streams,
            seed=seeds.get(VenueId.BINANCE, {}),
            persist=seed.persist,
        )
        self.registry = stage_registry(
            (spec,), clock=clock, account_max_age_ms=self.settings.get(RECON_ACCOUNT_MAX_AGE_MS)
        )
        self.status = "STAGED"
        return self.registry

    async def close(self) -> None:
        """Retain the one cleanup task and report every actual owned failure."""
        if self._retirement is None:
            self._closed = True
            self._retirement = asyncio.create_task(self._close())
            self._retirement.add_done_callback(_observed)
        await asyncio.shield(self._retirement)

    async def _close(self) -> None:
        failures: list[BaseException] = []
        if self._task is not None:
            try:
                await asyncio.shield(self._task)
            except BaseException as error:  # noqa: BLE001 -- Preserve the original work failure.
                failures.append(error)
        if self.streams is not None:
            try:
                await self.streams.close()
            except BaseException as error:  # noqa: BLE001 -- Continue independent owned cleanup.
                failures.append(error)
        if self.seed is not None:
            try:
                await self.seed.close(timeout_ms=self.settings.get(EXEC_REPORT_WAIT_MS))
            except BaseException as error:  # noqa: BLE001 -- Retain a pending original Writer handoff.
                failures.append(error)
            task = self.seed._task
            if task is not None:
                try:
                    await asyncio.shield(task)
                except BaseException as error:  # noqa: BLE001 -- Keep the physical result visible.
                    failures.append(error)
        if self.registry is not None:
            try:
                self.registry.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve all cleanup debts.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup("NATIVE_STAGE_RETIREMENT_FAILED", failures)

    @property
    def release_ready(self) -> bool:
        """Physical retirement and cleanup result of this exact stage owner."""
        task = self._retirement
        return (
            self._closed
            and task is not None
            and task.done()
            and not task.cancelled()
            and task.exception() is None
            and (self._task is None or self._task.done())
            and (self.seed is None or self.seed._task is None or self.seed._task.done())
            and (self.streams is None or self.streams.release_ready)
            and (self.registry is None or self.registry.closed)
        )
