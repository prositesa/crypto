"""What the ``market`` commands need from the outside, as one small interface.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (composition roots build the adapter and hand
    it in; the market data hub imports ``trader_domain`` only), MARKET_INTELLIGENCE.md section 3
    (the hub and its view), the Phase 3 design of 2026-10-10 (task T16) and the user's amendment of
    the same day: the hub is a long-lived component owned by an application supervisor, and the
    ``market`` commands are thin diagnostic clients that compose the same hub (A1, A2).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Public data, no key, no order.

``MarketWiring`` is the seam between the commands and the world, the twin of ``ExchangeWiring``.
The commands are written against it; tests hand them a fake wiring, and the real one
(``market_real_wiring.BinanceMarketWiring``) builds the HTTP transport, the WebSocket transport, the
shared weight budget, the Binance codecs and the hub. Nothing in this module touches the network,
a clock or the Vault: the ``market`` group has no Vault, no key and no console guard, so its
context (``MarketContext``) holds only a clock and two output streams.

``MarketRuntime`` is what a started wiring hands the command: the hub (not yet started: whoever
runs it starts it, and stops it when the command started it), the public REST port the hub reads
through, and the clock, waiter and quality policy of the run. It satisfies ``CheckRuntime`` of
``trader.sys.marketcheck``.
"""

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Protocol, Self, TextIO

from trader.admin.ctl.output import LineSink, StreamSink
from trader.marketdata.history import HistorySettings
from trader.marketdata.session import MarketHub
from trader.marketdata.settings import MarketSettings
from trader_domain.clock import Clock, ClockOffsetPolicy
from trader_domain.clock_service import OwnedExchangeTime
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import MarketRest, Waiter
from trader_domain.market_quality import QualityPolicy

if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketContext:
    """What a ``market`` handler may use: a clock and two output streams. No Vault, no console.

    The emitters mask every line (the second wall of the key and secret commands). Public market
    data holds no secret, so nothing is registered with the masker; a private key header in a line
    would still be replaced.
    """

    clock: Clock
    out: LineSink
    err: LineSink

    @classmethod
    def create(cls, clock: Clock, stdout: TextIO, stderr: TextIO) -> "MarketContext":
        """A context over two public text streams with identical PEM redaction."""
        return cls(clock=clock, out=StreamSink(stdout), err=StreamSink(stderr))


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketConfig:
    """The numbers of the market group, read from the registry by the composition root.

    ``settings`` are the ``stream.*``, ``book.*`` and ``data.exchange_info.refresh_s`` keys of the
    hub, ``policy`` the ``data.*`` thresholds of the quality model, ``history`` the
    ``intel.history.*`` keys of the candle keeping and ``clock_policy`` the ``time.*`` thresholds
    of the clock estimator. The commands read them only to say, before they send anything, what
    they will ask of the exchange.
    """

    settings: MarketSettings
    policy: QualityPolicy
    history: HistorySettings
    clock_policy: ClockOffsetPolicy

    def with_coinm_host(self, host: StreamHost) -> Self:
        """The same numbers with ``stream.coinm_host`` replaced (the ``--host`` of ``market book``).

        Raises:
            ValueError: the replaced settings are refused by the hub's own checks.
        """
        values = {**self.settings.model_dump(), "coinm_host": host}
        return replace(self, settings=MarketSettings.model_validate(values))


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketRuntime:
    """The hub and the parts a command needs around it, for the life of one command.

    ``hub`` is built and NOT started. ``rest`` is the public REST port the hub reads through (one
    shared weight pool). ``clock`` and ``waiter`` are the ones the hub was built with and ``policy``
    is its quality policy (``CheckRuntime`` of ``trader.sys.marketcheck``).
    """

    hub: MarketHub
    rest: MarketRest
    clock: Clock
    waiter: Waiter
    policy: QualityPolicy
    exchange_time: OwnedExchangeTime
    native_source: "BinanceMarketSource | None" = None


class MarketWiring(Protocol):
    """The world as the ``market`` commands see it."""

    def market_settings(self) -> MarketConfig:
        """The numbers of the market group (the registry values in force). Reads no network."""

    def runtime(
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AbstractAsyncContextManager[MarketRuntime]:
        """Build the hub and its transports inside the running event loop; close them on exit.

        ``clock`` is the clock of the command. ``coinm_host`` replaces ``stream.coinm_host`` for
        this run (``market book SYMBOL --host``); None keeps the registry value. Entering sends
        nothing and opens no connection (the hub does that when it is started); leaving stops the
        hub if it still runs and closes every transport, whatever happened in the block.
        """
