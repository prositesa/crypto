"""The real world of the ``market`` commands: transports, one weight pool, codecs and the hub.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (the composition root builds the adapters and
    hands them in; ``trader.marketdata`` imports L0 only), research/binance.md BX-ENV-01 (the
    production hosts), BX-CFG-01 (hosts are configuration, fixed in the composition root), BX-RL-01
    to BX-RL-03 (one weight pool, 429, 418), BX-RL-06 (the stream limits); the Phase 3 design of
    2026-10-10 (task T16, decisions D3, D5, D7, D8 and D11) and the user's amendment of the same day
    (A1, A2: the hub is a long-lived component, the commands are diagnostic clients).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Public data: no key, no Vault, no signed request.

``BinanceMarketWiring`` implements ``MarketWiring``. It is the one place where the pieces of the
market data path meet, and it is built for ONE command run (the future application supervisor
builds its own composition root and keeps the hub for the life of the program):

* the HTTP transport (``create_transport``) for the REST reads of both hosts (``fapi`` and
  ``dapi``), allowed to name those two origins only (the origins are imported from
  ``public_settings``, not repeated here);
* the WebSocket transport (``create_stream_transport``), allowed to name the two stream origins
  below only, with permessage-deflate as ``stream.compression`` says (decision D5);
* ONE set of weight budgets (``default_budgets``): the REST client and the stream handshake refusals
  (a 429 or a 418 seen on a handshake stops the REST client too, BX-RL-03) pay into and learn from
  the same pool of 2400 per minute;
* the Binance stream catalog and decoder, the market REST client (``BinanceMarketClient``), a clock
  estimator and the hub (``MarketHub``), built with the numbers of the registry.

This module holds the two WebSocket origins of the exchange exactly once, as
``PRODUCTION_FUTURES_STREAM_ORIGIN`` and ``PRODUCTION_COIN_M_STREAM_ORIGIN``; they are literals that
the scope law grants to this file alone (tests/architecture/rules/scope.py, PHASE_3_GRANTS). There
is no command line option for an origin. Everything the hub waits for goes through
``AsyncioWaiter`` (the one place of the market path that sleeps), and the reconnect jitter is
``SystemJitter`` (``random.SystemRandom``): ``trader.marketdata`` imports neither ``asyncio.sleep``
nor ``random``. The transports are created inside the event loop that uses them, so ``runtime`` is
entered from inside the running loop.
"""

import asyncio
import random
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from types import MappingProxyType
from typing import Final, Self

from trader.adapters.base.transport import (
    HttpTransport,
    PatternScrubber,
    StreamSettings,
    TransportKind,
    create_stream_transport,
    create_transport,
)
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.clock_service import BinanceClockBundle, effective_binance_clock_settings
from trader.admin.ctl.market_source import build_binance_market_source
from trader.admin.ctl.market_wiring import MarketConfig, MarketRuntime
from trader.admin.ctl.paper_clock_binding import (
    NativePaperMarketBundle,
)
from trader.admin.ctl.paper_clock_binding import (
    _original_native_paper_market_bundle_values as native_paper_market_bundle_values,
)
from trader.admin.ctl.public_settings import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    ConfigValues,
    RegistryDefaults,
    production_read_settings,
    read_settings,
)
from trader.config.keys import PHASE_3_HISTORY_KEYS, PHASE_3_HUB_KEYS, PHASE_3_KEYS
from trader.marketdata.health import RestPoolHealth
from trader.marketdata.history import HistorySettings
from trader.marketdata.session import HubConfig, HubParts, MarketHub
from trader.marketdata.settings import MarketSettings
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import QualityPolicy

PRODUCTION_FUTURES_STREAM_ORIGIN: Final = "wss://fstream.binance.com"
"""BX-ENV-01: the production WebSocket host of USD-M Futures (the market and public routes)."""
PRODUCTION_COIN_M_STREAM_ORIGIN: Final = "wss://dstream.binance.com"
"""BX-ENV-01: the production WebSocket host of COIN-M Futures (decision D7: the default host of the
per-symbol COIN-M streams; ``stream.coinm_host`` may name ``fstream`` instead)."""
PRODUCTION_STREAM_ORIGINS: Final = MappingProxyType(
    {
        StreamHost.FSTREAM: PRODUCTION_FUTURES_STREAM_ORIGIN,
        StreamHost.DSTREAM: PRODUCTION_COIN_M_STREAM_ORIGIN,
    }
)
"""The stream host of each ``StreamHost``, as the hub's ``HubConfig.origins`` wants it."""


# --- the numbers ------------------------------------------------------------------------------


def market_values(config: ConfigValues) -> dict[str, object]:
    """Every registry value the market group reads (key name -> value), from ``config``.

    Raises:
        ConfigError: a key has no value.
    """
    return {
        key.name: config.get(key)
        for key in (*PHASE_3_KEYS, *PHASE_3_HUB_KEYS, *PHASE_3_HISTORY_KEYS)
    }


def market_config(config: ConfigValues, read: BinanceReadSettings) -> MarketConfig:
    """The ``MarketConfig`` of the registry values in ``config`` (``read`` holds the ``time.*``).

    Raises:
        ConfigError: a key has no value.
        ValueError: a value is out of range for the hub (the hub never defaults a number).
    """
    values = market_values(config)
    return MarketConfig(
        settings=MarketSettings.from_values(values),
        policy=QualityPolicy.from_values(values),
        history=HistorySettings.from_values(values),
        clock_policy=read.clock_policy,
    )


def production_market_config(config: ConfigValues | None = None) -> MarketConfig:
    """The numbers of the market group with ``config`` (default: the registry defaults).

    Until ``core.db`` rows exist (Phase 5) nothing can store another value, so the default IS the
    value in force; a stored value reaches the hub through this same call.

    Raises:
        ConfigError: a key has no value.
        ValueError: a value is out of range for the hub.
    """
    values = RegistryDefaults() if config is None else config
    return market_config(values, production_read_settings(values))


# --- the small parts the hub is handed ----------------------------------------------------------


class AsyncioWaiter:
    """The ``Waiter`` of the real program: it sleeps in the event loop until a monotonic deadline.

    A deadline that has passed returns after ONE turn of the event loop (never at once without
    yielding: a hub loop that runs late must not starve the others). A timer that wakes early is
    waited out again, so the clock has reached the deadline when this returns.
    """

    def __init__(self, clock: Clock) -> None:
        """Wait on ``clock``."""
        self._clock = clock

    async def wait_until(self, deadline_mono_ns: int) -> None:
        """Return when ``clock.monotonic_ns()`` has reached ``deadline_mono_ns``."""
        while True:
            remaining_ns = deadline_mono_ns - self._clock.monotonic_ns()
            await asyncio.sleep(max(0, remaining_ns) / NS_PER_S)
            if self._clock.monotonic_ns() >= deadline_mono_ns:
                return


class SystemJitter:
    """The reconnect jitter of the real program: numbers from ``random.SystemRandom``."""

    def __init__(self) -> None:
        """Create a source of numbers from 0.0 up to (not including) 1.0."""
        self._random = random.SystemRandom()

    def __call__(self) -> float:
        """The next number."""
        return self._random.random()


class BudgetRateSink:
    """Tells the shared weight budget about a refusal seen on a stream handshake (BX-RL-03).

    An IP ban applies to every host and every lane, so a 418 or a 429 on a WebSocket handshake must
    stop the REST client too: the hub reports it here, and the budget the REST client spends from
    applies the wait.
    """

    def __init__(self, budget: WeightBudget) -> None:
        """Report to ``budget`` (the budget of the one shared pool)."""
        self._budget = budget

    def record_throttle(
        self, host_kind: StreamHost, http_status: int, retry_after_s: int | None
    ) -> int:
        """Apply a 429 or a 418 seen on ``host_kind``; return the wait applied, in seconds."""
        del host_kind  # one pool for every host: the wait applies to all of them
        return self._budget.record_throttle(http_status, retry_after_s)

    def ban(self, retry_after_s: int | None) -> None:
        """Apply a ban that another host announced."""
        self._budget.ban(retry_after_s)


def rest_pool_probe(budget: WeightBudget, clock: Clock) -> Callable[[], RestPoolHealth | None]:
    """The probe that shows the shared weight pool in the hub's health picture.

    ``clock`` must be the budget's own clock: the remaining ban and throttle are measured on its
    monotonic time (rounded up to whole seconds, so a printed wait is never too short).
    """

    def remaining_s(until_mono_ns: int | None) -> int | None:
        if until_mono_ns is None:
            return None
        left_ns = until_mono_ns - clock.monotonic_ns()
        return -(-left_ns // NS_PER_S) if left_ns > 0 else None

    def probe() -> RestPoolHealth | None:
        snapshot = budget.snapshot()
        return RestPoolHealth(
            used_estimate=snapshot.used_estimate,
            limit_per_minute=snapshot.limit_per_minute,
            cap_non_protect=snapshot.cap_non_protect,
            own_in_window=snapshot.own_in_window,
            banned=snapshot.banned_until_mono_ns is not None,
            throttled=snapshot.throttled_until_mono_ns is not None,
            ban_remaining_s=remaining_s(snapshot.banned_until_mono_ns),
            throttle_remaining_s=remaining_s(snapshot.throttled_until_mono_ns),
        )

    return probe


# --- the wiring -------------------------------------------------------------------------------


class BinanceMarketWiring:
    """The ``MarketWiring`` of the real program. See the module docstring."""

    def __init__(
        self,
        config: MarketConfig,
        read: BinanceReadSettings,
        *,
        stream_origins: Mapping[StreamHost, str] = PRODUCTION_STREAM_ORIGINS,
        transport_kind: TransportKind = TransportKind.HTTPX2,
        allow_plaintext_loopback: bool = False,
    ) -> None:
        """Keep the numbers and the hosts. Nothing is built, opened or sent here.

        ``allow_plaintext_loopback`` lets both transports talk plain HTTP and ``ws://`` to a
        loopback address; it exists for the tests that run a fake server and is never set by
        ``entry``.
        """
        self._config = config
        self._read = effective_binance_clock_settings(read, clock_policy=config.clock_policy)
        self._stream_origins = MappingProxyType(dict(stream_origins))
        self._transport_kind = transport_kind
        self._allow_plaintext_loopback = allow_plaintext_loopback

    @classmethod
    def production(cls, config: ConfigValues | None = None) -> Self:
        """The wiring of the real exchange with the numbers of ``config`` (default: the registry).

        Raises:
            ConfigError: a key has no value.
            ValueError: a value is out of range for the hub.
        """
        values = RegistryDefaults() if config is None else config
        read = production_read_settings(values)
        return cls(market_config(values, read), read)

    def market_settings(self) -> MarketConfig:
        """The numbers of the market group, as handed in."""
        return self._config

    @asynccontextmanager
    async def paper_runtime(self, bundle: NativePaperMarketBundle) -> AsyncIterator[MarketRuntime]:
        """Bind the real hub to the started PAPER owner; borrow its HTTP/clock lifetime.

        This context owns only its hub and stream transport. Its caller retains
        the original bundle, native runtime, Store and HTTP transport through
        their actual physical retirement.
        """
        values = native_paper_market_bundle_values(bundle)
        if values["_settings"] != self._read:
            raise ValueError("PAPER_MARKET_ORIGINAL_READ_SETTINGS_REQUIRED")
        clock = values["_clock"]
        config = self._config
        streams = create_stream_transport(
            StreamSettings(
                allowed_origins=frozenset(self._stream_origins.values()),
                allow_plaintext_loopback=self._allow_plaintext_loopback,
                compression=config.settings.compression,
            ),
            clock,
            PatternScrubber(),
        )
        try:
            pool = values["_budgets"][HostKind.FUTURES]
            source = build_binance_market_source(bundle)
            waiter = AsyncioWaiter(clock)
            hub = MarketHub(
                HubParts(
                    transport=streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=bundle.metered_rest,
                    stats=bundle.market,
                    clock_service=bundle.service,
                    source_writer=source.writer,
                    clock=clock,
                    waiter=waiter,
                    jitter=SystemJitter(),
                    rate_sink=BudgetRateSink(pool),
                    rest_pool=rest_pool_probe(pool, clock),
                ),
                HubConfig(
                    settings=config.settings,
                    policy=config.policy,
                    origins=self._stream_origins,
                    history=config.history,
                ),
            )
            source.bind(hub)
            try:
                yield MarketRuntime(
                    hub=hub,
                    rest=bundle.market,
                    clock=clock,
                    waiter=waiter,
                    policy=config.policy,
                    exchange_time=bundle.exchange_time,
                    native_source=source,
                )
            finally:
                await hub.stop()
        finally:
            await streams.aclose()

    @asynccontextmanager
    async def runtime(
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AsyncIterator[MarketRuntime]:
        """Build the transports and the hub inside the running loop; close them all on exit.

        ``coinm_host`` replaces ``stream.coinm_host`` for this run (None: the registry value).
        Entering sends nothing and opens no connection (the hub does that when it is started).
        Leaving stops the hub if it still runs (idempotent) and closes both transports, in that
        order, whatever happened inside the block.
        """
        config = self._config if coinm_host is None else self._config.with_coinm_host(coinm_host)
        scrubber = PatternScrubber()
        http: HttpTransport = create_transport(
            self._transport_kind,
            self._read.transport_settings(allow_plaintext_loopback=self._allow_plaintext_loopback),
            clock,
            scrubber,
        )
        streams = create_stream_transport(
            StreamSettings(
                allowed_origins=frozenset(self._stream_origins.values()),
                allow_plaintext_loopback=self._allow_plaintext_loopback,
                compression=config.settings.compression,
            ),
            clock,
            scrubber,
        )
        budgets = default_budgets(self._read, clock)
        pool = budgets[HostKind.FUTURES]
        bundle = BinanceClockBundle(
            settings=self._read,
            transport=http,
            clock=clock,
            budgets=budgets,
            states=(),
            ledgers=(),
        )
        rest = bundle.market
        source = build_binance_market_source(bundle)
        waiter = AsyncioWaiter(clock)
        hub = MarketHub(
            HubParts(
                transport=streams,
                catalog=BinanceStreamCatalog(),
                decoder=BinanceStreamDecoder(),
                rest=bundle.metered_rest,
                stats=bundle.market,
                clock_service=bundle.service,
                source_writer=source.writer,
                clock=clock,
                waiter=waiter,
                jitter=SystemJitter(),
                rate_sink=BudgetRateSink(pool),
                rest_pool=rest_pool_probe(pool, clock),
            ),
            HubConfig(
                settings=config.settings,
                policy=config.policy,
                origins=self._stream_origins,
                history=config.history,
            ),
        )
        source.bind(hub)
        try:
            yield MarketRuntime(
                hub=hub,
                rest=rest,
                clock=clock,
                waiter=waiter,
                policy=config.policy,
                exchange_time=bundle.service.exchange_time,
            )
        finally:
            try:
                await hub.stop()
            finally:
                try:
                    await streams.aclose()
                finally:
                    await http.aclose()


# Compatibility reexports of the former composition-root public helpers.
__all__ = [
    "PRODUCTION_COIN_M_ORIGIN",
    "PRODUCTION_FUTURES_ORIGIN",
    "AsyncioWaiter",
    "BinanceMarketWiring",
    "BudgetRateSink",
    "ConfigValues",
    "RegistryDefaults",
    "SystemJitter",
    "market_config",
    "market_values",
    "production_market_config",
    "production_read_settings",
    "read_settings",
    "rest_pool_probe",
]


# Capture this exact decorated wrapper and its original generator at completion.
def _complete_paper_service_wiring() -> object:
    from trader.store.runtime import _DECLARE_PAPER_SERVICE_WIRING  # noqa: PLC0415 -- Exact EOF completion, no caller-supplied class or predicate.

    return _DECLARE_PAPER_SERVICE_WIRING()


_PAPER_SERVICE_WIRING_ORIGINALS = _complete_paper_service_wiring()
