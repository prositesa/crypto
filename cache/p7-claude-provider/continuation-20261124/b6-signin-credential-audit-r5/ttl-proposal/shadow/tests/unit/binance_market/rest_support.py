"""Shared helpers of the REST market tests (Phase 3, task T8): captured bodies and client rigs.

The bodies in ``rest_data`` are CAPTURED public answers of both Binance Futures hosts (see its
README). Two rigs build a ``BinanceMarketClient``:

* ``scripted_market`` over the in-memory ``ScriptedTransport`` and a ``ManualClock``: no socket, the
  budget and the clock are exact, and the test scripts every answer;
* ``loopback_market`` over the real stdlib transport and the loopback fake hosts of the Phase 2
  tests (``FakeExchange``), which record every request they saw.

Both hand the SAME budget objects to the ``BinanceAdapter`` they also build, the way the composition
root does (``default_budgets``).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from tests.unit.binance_read.fake_exchange import FakeExchange
from tests.unit.binance_read.rig import LoopbackRig
from tests.unit.binance_read.scripted import ScriptedTransport, query_of
from trader.adapters.base.transport import (
    HttpTransport,
    PatternScrubber,
    TransportKind,
    create_transport,
)
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import (
    BinanceMarketClient,
    ExchangeNow,
    ExchangeNowSource,
)
from trader.adapters.binance.parsing import decode_json
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

DATA_DIR: Final = Path(__file__).resolve().parent / "rest_data"
README: Final = DATA_DIR / "README.md"
MAX_DATA_BYTES: Final = 300_000
"""The plan limit for the fixtures of one task (G8): about 300 KB."""

SCRIPTED_FUTURES: Final = "https://futures.example.invalid"
SCRIPTED_COIN_M: Final = "https://coinm.example.invalid"
START_UTC_NS: Final = 1_791_619_231_000 * NS_PER_MS
"""2026-10-10 08:00:31 UTC: the moment the captured 499-bar klines page was fetched."""
START_MONO_NS: Final = 100 * NS_PER_S
UNCERTAINTY_MS: Final = 147
"""LIVE 2026-10-10: the half-width of the clock offset estimate on the user's link."""
FORMING_OPEN_MS: Final = 1_791_619_200_000
"""The open time of the forming bar of ``klines_btcusdt_1m_last40.json`` (08:00:00 UTC)."""
FORMING_CLOSE_MS: Final = FORMING_OPEN_MS + 59_999
LATE_NOW_MS: Final = FORMING_CLOSE_MS + 600_000
"""An exchange time after every bar of every klines fixture has closed."""

KNOWN_FIXTURES: Final = frozenset(path.name for path in DATA_DIR.iterdir() if path.is_file())


def raw_body(name: str) -> bytes:
    """The bytes of a captured body."""
    return (DATA_DIR / name).read_bytes()


def decoded(name: str) -> Any:
    """The body as the read pipeline decodes it (``Decimal`` for fractions); a fresh object."""
    return decode_json(raw_body(name))


def fixed_exchange_now(now_ms: int, uncertainty_ms: int = UNCERTAINTY_MS) -> ExchangeNowSource:
    """An exchange clock source that always reads ``now_ms``."""

    def read() -> ExchangeNow:
        return ExchangeNow(now_ms=now_ms, uncertainty_ms=uncertainty_ms)

    return read


def settings_for(futures: str, coin_m: str | None, **overrides: Any) -> BinanceReadSettings:
    """Read settings for the two hosts with short deadlines and no clock sync."""
    values: dict[str, Any] = {
        "futures_origin": futures,
        "coin_m_origin": coin_m,
        "connect_ms": 2_000,
        "write_ms": 2_000,
        "read_ms": 1_000,
        "total_ms": 6_000,
        "sync_clock_on_connect": False,
    }
    values.update(overrides)
    return BinanceReadSettings(**values)


@dataclass
class MarketRig:
    """A market client, the adapter that shares its budgets and everything they stand on."""

    settings: BinanceReadSettings
    budgets: Mapping[HostKind, WeightBudget]
    transport: HttpTransport
    client: BinanceMarketClient
    adapter: BinanceAdapter

    def used(self) -> int:
        """The weight charged to the shared pool in the last 60 seconds (own estimate)."""
        return self.budgets[HostKind.FUTURES].snapshot().own_in_window


@dataclass
class ScriptedMarket(MarketRig):
    """A rig over the scripted transport and a manual clock."""

    clock: ManualClock
    scripted: ScriptedTransport

    def queries(self) -> list[dict[str, str]]:
        """The query of every request the transport was given, in order."""
        return [query_of(request) for request in self.scripted.requests]


def scripted_market(
    *,
    now_ms: int | None = None,
    exchange_now: ExchangeNowSource | None = None,
    uplink_ms: int = 0,
    downlink_ms: int = 0,
    **setting_overrides: Any,
) -> ScriptedMarket:
    """A rig whose answers the test scripts (``rig.scripted.on(path, ...)``)."""
    clock = ManualClock(start_utc_ns=START_UTC_NS, start_monotonic_ns=START_MONO_NS)
    scripted = ScriptedTransport(
        clock, uplink_ns=uplink_ms * NS_PER_MS, downlink_ns=downlink_ms * NS_PER_MS
    )
    settings = settings_for(SCRIPTED_FUTURES, SCRIPTED_COIN_M, **setting_overrides)
    budgets = default_budgets(settings, clock)
    bundle = BinanceClockBundle(
        settings=settings,
        transport=scripted,
        clock=clock,
        budgets=budgets,
        states=(),
        ledgers=(),
    )
    read_client = bundle.market._client
    source = (
        exchange_now
        if exchange_now is not None
        else fixed_exchange_now(START_UTC_NS // NS_PER_MS if now_ms is None else now_ms)
    )
    client = BinanceMarketClient(read_client, budgets=budgets, clock=clock, exchange_now=source)
    adapter = bundle.new_adapter(credentials=None)
    return ScriptedMarket(
        settings=settings,
        budgets=budgets,
        transport=scripted,
        client=client,
        adapter=adapter,
        clock=clock,
        scripted=scripted,
    )


@dataclass
class LoopbackMarket(MarketRig):
    """A rig over the stdlib transport and the loopback fake hosts."""

    rig: LoopbackRig

    @property
    def futures(self) -> FakeExchange:
        """The fake of ``fapi``."""
        return self.rig.futures

    @property
    def coin_m(self) -> FakeExchange:
        """The fake of ``dapi``."""
        return self.rig.coin_m


def loopback_market(rig: LoopbackRig, *, now_ms: int | None = None) -> LoopbackMarket:
    """A market client on the fake hosts of ``rig``; call it inside the loop that will use it."""
    settings = rig.settings()
    transport = create_transport(
        TransportKind.STDLIB,
        settings.transport_settings(allow_plaintext_loopback=True),
        rig.clock,
        PatternScrubber(secrets=()),
    )
    budgets = default_budgets(settings, rig.clock)
    bundle = BinanceClockBundle(
        settings=settings,
        transport=transport,
        clock=rig.clock,
        budgets=budgets,
        states=(),
        ledgers=(),
    )
    read_client = bundle.market._client
    source = fixed_exchange_now(
        rig.clock.now_utc_ns() // NS_PER_MS if now_ms is None else now_ms,
    )
    client = BinanceMarketClient(read_client, budgets=budgets, clock=rig.clock, exchange_now=source)
    adapter = bundle.new_adapter(credentials=None)
    return LoopbackMarket(
        settings=settings,
        budgets=budgets,
        transport=transport,
        client=client,
        adapter=adapter,
        rig=rig,
    )
