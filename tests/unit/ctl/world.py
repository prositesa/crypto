"""A whole keyless program in a test: the real adapter and transport on a loopback fake exchange.

``world`` builds exactly what ``trader.admin.ctl.entry.main`` builds for the ``exchange`` group,
with one difference: the settings point at the loopback servers of ``fake_exchange`` (futures, spot
and COIN-M; plain HTTP on 127.0.0.1, which only the tests may allow). P6R-08 (SI9 single key
custody): Core holds no key, so the program builds keyless adapters only; the fake exchange is
given a placeholder public key and key id that no request may ever use.
"""

import io
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from tests.unit.ctl.fake_exchange import FakeExchange, Responder
from tests.unit.ctl.leak_support import canary
from trader.adapters.base.transport import TransportKind
from trader.adapters.binance import BinanceReadSettings
from trader.admin.ctl import app
from trader.admin.ctl.exchange import ExchangeContext
from trader.admin.ctl.output import StreamSink
from trader.admin.ctl.real_wiring import BinanceWiring
from trader_domain.clock import Clock, SystemClock


class OffsetClock:
    """A clock that runs ``offset_ns`` ahead of ``base`` (a server whose clock is wrong)."""

    def __init__(self, base: Clock, offset_ns: int) -> None:
        """Wrap ``base``."""
        self._base = base
        self._offset_ns = offset_ns

    def now_utc_ns(self) -> int:
        """Base time plus the offset."""
        return self._base.now_utc_ns() + self._offset_ns

    def now_utc(self) -> datetime:
        """Not used by the fake server."""
        return self._base.now_utc()

    def monotonic_ns(self) -> int:
        """The base monotonic reading."""
        return self._base.monotonic_ns()


@dataclass
class Session:
    """What one command line produced against the whole program."""

    code: int
    stdout: str
    stderr: str


@dataclass
class World:
    """The parts of one test program."""

    exchange: FakeExchange
    wiring: BinanceWiring
    context: ExchangeContext
    out: io.StringIO
    err: io.StringIO

    def run(self, *argv: str) -> Session:
        """Run one command line and collect what it printed since the world was built."""
        self.out.seek(0)
        self.out.truncate()
        self.err.seek(0)
        self.err.truncate()
        code = app.run(self.context, self.wiring, list(argv))
        return Session(code, self.out.getvalue(), self.err.getvalue())


@contextmanager
def world(
    *,
    kind: TransportKind = TransportKind.HTTPX2,
    server_offset_ns: int = 0,
    bodies: Mapping[str, object] | None = None,
    responder: Responder | None = None,
) -> Iterator[World]:
    """Build the program around three loopback servers; stop them on exit.

    ``responder`` answers selected requests by host and path before the defaults.
    """
    clock = SystemClock()
    out, err = io.StringIO(), io.StringIO()
    context = ExchangeContext(clock=clock, out=StreamSink(out), err=StreamSink(err))
    exchange = FakeExchange(
        clock=OffsetClock(clock, server_offset_ns),
        public_key=Ed25519PublicKey.from_public_bytes(bytes(32)),
        api_key_id=canary("UNUSED"),
        bodies=dict(bodies or {}),
        responder=responder,
    )
    with exchange:
        settings = BinanceReadSettings(
            futures_origin=exchange.futures_origin,
            spot_origin=exchange.spot_origin,
            coin_m_origin=exchange.coin_m_origin,
            sync_clock_on_connect=False,
        )
        wiring = BinanceWiring(
            clock=clock,
            settings=settings,
            transport_kind=kind,
            allow_plaintext_loopback=True,
        )
        yield World(exchange, wiring, context, out, err)
