"""Builders that wire a ``BinanceAdapter`` to a loopback fake host or to a scripted transport.

Every key here is a TEST key: the Ed25519 private key is generated in the test process and never
leaves it, and ``API_KEY`` is a made-up text. No real credential exists anywhere in Phase 2.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Final

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.fake_exchange import FakeExchange, json_reply
from tests.unit.binance_read.scripted import ScriptedTransport
from trader.adapters.base.transport import (
    Ed25519SigningKey,
    HttpTransport,
    PatternScrubber,
    Secret,
    TransportKind,
    create_transport,
)
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings, ReadCredentials
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    Clock,
    ClockOffsetPolicy,
    ManualClock,
    SystemClock,
)

API_KEY: Final = "SYNTHETIC-READ-KEY-0001"
"""A made-up key text for the fake hosts (not a credential, shorter than the scanner's 40)."""
SCRIPTED_ORIGIN: Final = "https://futures.example.invalid"
SCRIPTED_SPOT_ORIGIN: Final = "https://spot.example.invalid"
SCRIPTED_COIN_M_ORIGIN: Final = "https://coinm.example.invalid"
CONNECT_MS: Final = 2_000
WRITE_MS: Final = 2_000
READ_MS: Final = 1_000
TOTAL_MS: Final = 6_000
SAMPLES_PER_ROUND: Final = 3

FUTURES_SIGNED_PATHS: Final = (
    "/fapi/v3/account",
    "/fapi/v3/balance",
    "/fapi/v3/positionRisk",
    "/fapi/v1/openOrders",
    "/fapi/v1/openAlgoOrders",
    "/fapi/v1/accountConfig",
    "/fapi/v1/symbolConfig",
    "/fapi/v1/apiTradingStatus",
    "/fapi/v1/positionSide/dual",
    "/fapi/v1/multiAssetsMargin",
    "/fapi/v1/commissionRate",
)
SPOT_SIGNED_PATH: Final = "/sapi/v1/account/apiRestrictions"
COIN_M_POSITION_PATH: Final = "/dapi/v1/positionRisk"
COIN_M_ORDERS_PATH: Final = "/dapi/v1/openOrders"
COIN_M_SIGNED_PATHS: Final = (COIN_M_ORDERS_PATH, COIN_M_POSITION_PATH)


def new_private_key() -> Ed25519PrivateKey:
    """A fresh Ed25519 test key."""
    return Ed25519PrivateKey.generate()


def credentials_for(private_key: Ed25519PrivateKey, api_key: str = API_KEY) -> ReadCredentials:
    """Credentials made of a test key; the API key is wrapped as a ``Secret``."""
    return ReadCredentials(signing_key=Ed25519SigningKey(private_key), api_key=Secret(api_key))


def small_policy() -> ClockOffsetPolicy:
    """A clock policy with few probes per round so that loopback tests stay quick."""
    return ClockOffsetPolicy(sample_count=SAMPLES_PER_ROUND)


def install_default_routes(
    futures: FakeExchange, spot: FakeExchange | None, coin_m: FakeExchange | None = None
) -> None:
    """Default SYNTHETIC answers on every read path, signed paths marked as needing auth.

    The COIN-M host answers a flat account by default: one flat row and no working order.
    """
    futures.route(
        "/fapi/v1/time", lambda _: json_reply(fixtures.time_body(futures.server_time_ms()))
    )
    futures.respond("/fapi/v1/exchangeInfo", fixtures.exchange_info_body())
    futures.respond("/fapi/v1/ticker/bookTicker", fixtures.book_ticker_body())
    futures.respond("/fapi/v3/account", fixtures.account_body(), signed=True)
    futures.respond("/fapi/v3/balance", fixtures.balance_rows(), signed=True)
    futures.respond(
        "/fapi/v3/positionRisk",
        [fixtures.position_row("ABCUSDT"), fixtures.flat_position_row("XYZUSDT")],
        signed=True,
    )
    futures.respond("/fapi/v1/openOrders", [fixtures.order_row()], signed=True)
    futures.respond("/fapi/v1/openAlgoOrders", [fixtures.algo_row()], signed=True)
    futures.respond("/fapi/v1/accountConfig", fixtures.account_config_body(), signed=True)
    futures.respond("/fapi/v1/symbolConfig", [fixtures.symbol_config_row()], signed=True)
    futures.respond("/fapi/v1/apiTradingStatus", fixtures.trading_status_body(), signed=True)
    futures.respond("/fapi/v1/positionSide/dual", {"dualSidePosition": False}, signed=True)
    futures.respond("/fapi/v1/multiAssetsMargin", {"multiAssetsMargin": False}, signed=True)
    futures.respond("/fapi/v1/commissionRate", fixtures.commission_body(), signed=True)
    if spot is not None:
        spot.respond(SPOT_SIGNED_PATH, fixtures.restrictions_body(), signed=True)
    if coin_m is not None:
        coin_m.respond(COIN_M_ORDERS_PATH, [], signed=True)
        coin_m.respond(COIN_M_POSITION_PATH, [fixtures.coin_m_position_row()], signed=True)


@dataclass
class LoopbackRig:
    """Three fake hosts (futures, spot and COIN-M) and the key that signs for them."""

    clock: Clock
    futures: FakeExchange
    spot: FakeExchange
    coin_m: FakeExchange
    private_key: Ed25519PrivateKey
    adapters: list[BinanceAdapter] = field(default_factory=list)

    def settings(self, **overrides: Any) -> BinanceReadSettings:
        """Settings that point at the three fakes, with short deadlines."""
        values: dict[str, Any] = {
            "futures_origin": self.futures.origin,
            "spot_origin": self.spot.origin,
            "coin_m_origin": self.coin_m.origin,
            "connect_ms": CONNECT_MS,
            "write_ms": WRITE_MS,
            "read_ms": READ_MS,
            "total_ms": TOTAL_MS,
            "clock_policy": small_policy(),
            "sync_clock_on_connect": False,
        }
        values.update(overrides)
        return BinanceReadSettings(**values)

    def transport(self, settings: BinanceReadSettings) -> HttpTransport:
        """A stdlib transport that may talk to loopback (tests only)."""
        return create_transport(
            TransportKind.STDLIB,
            settings.transport_settings(allow_plaintext_loopback=True),
            self.clock,
            PatternScrubber(secrets=(API_KEY,)),
        )

    def adapter(self, *, signed: bool = True, **overrides: Any) -> BinanceAdapter:
        """A ``BinanceAdapter`` on the fakes. Call it inside the event loop that will use it."""
        settings = self.settings(**overrides)
        transport = self.transport(settings)
        bundle = BinanceClockBundle(
            settings=settings,
            transport=transport,
            clock=self.clock,
            budgets=default_budgets(settings, self.clock),
            states=(),
            ledgers=(),
        )
        adapter = bundle.new_adapter(
            credentials=credentials_for(self.private_key) if signed else None,
        )
        self.adapters.append(adapter)
        return adapter


@contextmanager
def loopback_rig(*, server_offset_ms: int = 0) -> Iterator[LoopbackRig]:
    """Start the three fakes; stop them on exit."""
    clock = SystemClock()
    private_key = new_private_key()
    futures = FakeExchange(
        clock,
        api_key=API_KEY,
        public_key=private_key.public_key(),
        server_offset_ms=server_offset_ms,
    ).start()
    spot = FakeExchange(
        clock,
        api_key=API_KEY,
        public_key=private_key.public_key(),
        server_offset_ms=server_offset_ms,
    ).start()
    coin_m = FakeExchange(
        clock,
        api_key=API_KEY,
        public_key=private_key.public_key(),
        server_offset_ms=server_offset_ms,
    ).start()
    install_default_routes(futures, spot, coin_m)
    try:
        yield LoopbackRig(clock, futures, spot, coin_m, private_key)
    finally:
        futures.stop()
        spot.stop()
        coin_m.stop()


def run_loopback[T](scenario: Callable[[LoopbackRig], Awaitable[T]]) -> T:
    """Run ``scenario(rig)`` in a fresh event loop with the fake hosts up; close the adapters."""

    async def main() -> T:
        with loopback_rig() as rig:
            try:
                return await scenario(rig)
            finally:
                for adapter in rig.adapters:
                    await adapter.close()

    return asyncio.run(main())


# --- scripted (no sockets) ----------------------------------------------------------------------


@dataclass
class ScriptedRig:
    """A ``BinanceAdapter`` over a ``ScriptedTransport`` and a ``ManualClock``."""

    clock: ManualClock
    transport: ScriptedTransport
    private_key: Ed25519PrivateKey

    def adapter(self, *, signed: bool = True, **overrides: Any) -> BinanceAdapter:
        """The adapter over the scripted transport (it needs no event loop to be built)."""
        values: dict[str, Any] = {
            "futures_origin": SCRIPTED_ORIGIN,
            "spot_origin": SCRIPTED_SPOT_ORIGIN,
            "coin_m_origin": SCRIPTED_COIN_M_ORIGIN,
            "clock_policy": small_policy(),
            "sync_clock_on_connect": False,
        }
        values.update(overrides)
        settings = BinanceReadSettings(**values)
        bundle = BinanceClockBundle(
            settings=settings,
            transport=self.transport,
            clock=self.clock,
            budgets=default_budgets(settings, self.clock),
            states=(),
            ledgers=(),
        )
        return bundle.new_adapter(credentials=credentials_for(self.private_key) if signed else None)


def scripted_rig(
    *, uplink_ms: int = 10, downlink_ms: int = 10, server_offset_ms: int = 0
) -> ScriptedRig:
    """A rig whose transport takes ``uplink_ms`` + ``downlink_ms`` per request."""
    clock = ManualClock(
        start_utc_ns=fixtures.SYNTHETIC_TIME_MS * NS_PER_MS, start_monotonic_ns=10 * NS_PER_S
    )
    transport = ScriptedTransport(
        clock,
        uplink_ns=uplink_ms * NS_PER_MS,
        downlink_ns=downlink_ms * NS_PER_MS,
        server_offset_ns=server_offset_ms * NS_PER_MS,
    )
    transport.respond_time()
    return ScriptedRig(clock, transport, new_private_key())
