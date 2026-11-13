"""Fakes and a command runner for the ``market`` commands (Phase 3, task T16).

``ScenarioMarketWiring`` is a ``MarketWiring`` over the whole hub on fakes of the hub tests
(``tests.unit.marketdata.hubrig``): a scripted REST port that serves the CAPTURED listings of both
hosts, a fake stream transport with scripted peers and virtual time. While the command waits for
the window, a pump task moves the virtual clock second by second and keeps the links alive with a
canary beat, so a command of 20 seconds runs in a blink and never sleeps. Every exchange value that
is not a listing is SYNTHETIC (valid for the price filters of each contract), like the hub tests.

``run_market_ctl`` runs one command line through ``app.run_market`` with a ``MarketContext`` (a
clock and two string streams): no Vault, no console, no environment.
"""

import asyncio
import gc
import io
from collections.abc import AsyncIterator, Callable, Collection, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import Any, Final

from tests.unit.marketdata.candlekit import KlineExchange, make_history_settings
from tests.unit.marketdata.hubkit import FSTREAM_MARKET, session_text
from tests.unit.marketdata.hubrig import SMALL_UNIVERSE, HubRig, make_hub
from trader.admin.ctl import app
from trader.admin.ctl.market_wiring import MarketConfig, MarketContext, MarketRuntime
from trader_domain.clock import NS_PER_S, Clock, ClockOffsetPolicy, ManualClock
from trader_domain.market_models import StreamHost

S: Final = NS_PER_S


@dataclass
class ScenarioMarketWiring:
    """A ``MarketWiring`` over a hub rig. ``events`` is the order in which the command used it.

    ``stdout_at_runtime`` is what the command had printed when it entered ``runtime`` (the moment
    the first request becomes possible): the request plan line must already be in it. ``sessions``
    makes the pump push a ``tradingSession`` frame with every beat (without it that dense stream is
    silent, which the market check reports as a FAIL).
    """

    rig: HubRig
    exchange: KlineExchange | None = None
    stdout: io.StringIO | None = None
    sessions: bool = False
    events: list[str] = field(default_factory=list)
    stdout_at_runtime: str | None = None
    runtime_error: BaseException | None = None
    settings_error: BaseException | None = None
    on_beat: Callable[[HubRig, int], None] | None = None
    """Called by the pump with the rig and the number of the beat (1, 2, ...) after the beat was
    pushed: a test pushes depth or kline frames at the moment it wants."""
    cancel_at_beat: int | None = None
    """Cancel the main task of the command at this beat, as ``asyncio.run`` does on Ctrl+C."""
    coinm_hosts: list[StreamHost | None] = field(default_factory=list)
    """The ``coinm_host`` of every ``runtime`` call (None: the registry value)."""
    beats: int = 0
    main_task: asyncio.Task[Any] | None = None
    history_overrides: dict[str, int] = field(default_factory=dict)
    """Fields of the history settings to replace (``weight_per_min`` for a slow pace)."""

    def market_settings(self) -> MarketConfig:
        """The numbers of the rig (the registry defaults, as the real wiring reads them)."""
        self.events.append("market_settings")
        if self.settings_error is not None:
            raise self.settings_error
        return MarketConfig(
            settings=self.rig.settings,
            policy=self.rig.policy,
            history=make_history_settings(**self.history_overrides),
            clock_policy=ClockOffsetPolicy(),
        )

    async def _pump(self) -> None:
        """Move virtual time one second at a time, with a canary beat on every open link."""
        while True:
            self.rig.push_beat(marks=None)
            if self.sessions:
                self.rig.push(FSTREAM_MARKET, session_text(self.rig.now_ms))
            self.beats += 1
            if self.on_beat is not None:
                self.on_beat(self.rig, self.beats)
            if self.cancel_at_beat == self.beats and self.main_task is not None:
                self.main_task.cancel()
            await self.rig.driver.advance(S)

    @asynccontextmanager
    async def runtime(
        self, clock: Clock, *, coinm_host: StreamHost | None = None
    ) -> AsyncIterator[MarketRuntime]:
        """The rig's hub, not started; a pump moves the virtual time while the block runs."""
        del clock
        self.events.append("runtime")
        self.coinm_hosts.append(coinm_host)
        self.main_task = asyncio.current_task()
        self.stdout_at_runtime = None if self.stdout is None else self.stdout.getvalue()
        if self.runtime_error is not None:
            raise self.runtime_error
        pump = asyncio.ensure_future(self._pump())
        try:
            yield MarketRuntime(
                hub=self.rig.hub,
                rest=self.rig.rest,
                clock=self.rig.clock,
                waiter=self.rig.waiter,
                policy=self.rig.policy,
                exchange_time=self.rig.parts.clock_service.exchange_time,
            )
        finally:
            pump.cancel()
            with suppress(asyncio.CancelledError):
                await pump
            await self.rig.hub.stop()
            self.events.append("closed")


def make_wiring(
    *,
    candles: bool = True,
    sessions: bool = False,
    universe: Collection[str] | None = SMALL_UNIVERSE,
    **settings: Any,
) -> ScenarioMarketWiring:
    """A wiring over a hub rig; ``candles`` switches the candle keeping on (a klines exchange).

    ``universe`` names the listed contracts (default: the small universe of the hub tests; None:
    all 65 captured contracts).
    """
    if candles:
        rig = make_hub(
            history=make_history_settings(), settings_overrides=dict(settings), universe=universe
        )
        exchange = KlineExchange(rig.clock)
        rig.rest.klines = exchange.fetch_klines
        return ScenarioMarketWiring(rig=rig, exchange=exchange, sessions=sessions)
    return ScenarioMarketWiring(
        rig=make_hub(settings_overrides=dict(settings), universe=universe), sessions=sessions
    )


@dataclass
class MarketResult:
    """What one ``market`` command line produced."""

    code: int
    stdout: str
    stderr: str

    @property
    def everything(self) -> str:
        """Standard output and standard error together."""
        return self.stdout + "\n" + self.stderr


def run_market_ctl(
    argv: Sequence[str], wiring: ScenarioMarketWiring, *, clock: ManualClock | None = None
) -> MarketResult:
    """Run one command line (it starts with ``market``) through ``app.run_market``."""
    out, err = io.StringIO(), io.StringIO()
    wiring.stdout = out
    context = MarketContext.create(clock if clock is not None else wiring.rig.clock, out, err)
    try:
        code = app.run_market(context, wiring, list(argv))
    finally:
        gc.collect()
    return MarketResult(code, out.getvalue(), err.getvalue())
