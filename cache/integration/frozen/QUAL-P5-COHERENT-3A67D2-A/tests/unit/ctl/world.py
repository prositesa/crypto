"""A whole program in a test: in-memory Vault, a generated key pair, the real adapter and transport.

``world`` builds exactly what ``trader.admin.ctl.entry.main`` builds, with two differences: the
Vault is in memory, and the settings point at the three loopback servers of ``fake_exchange``
(futures, spot and COIN-M; plain HTTP on 127.0.0.1, which only the tests may allow). The key
pair is real (Ed25519, made by ``KeyManager``) and the fake exchange verifies every signature with
its public half, so a request that was signed wrongly fails.
"""

import io
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.unit.ctl.fake_exchange import FakeExchange, Responder
from tests.unit.ctl.support import LABEL
from tests.unit.vault.support import FakeConsole, canary
from trader.adapters.base.transport import TransportKind
from trader.adapters.binance import BinanceReadSettings
from trader.admin.ctl import app
from trader.admin.ctl.real_wiring import BinanceWiring
from trader.admin.vault.commands import CommandContext
from trader.admin.vault.memory import InMemoryVault
from trader_domain.clock import Clock, SystemClock
from trader_domain.key_model import ExchangeKeyModel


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
    context: CommandContext
    vault: InMemoryVault
    api_key_id: str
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
def world(  # noqa: PLR0913 - a test builder: every flag is a scenario switch, all keyword-only
    *,
    kind: TransportKind = TransportKind.HTTPX2,
    key_model: ExchangeKeyModel = ExchangeKeyModel.SEPARATE_READ_TRADE,
    set_api_key_id: bool = True,
    generate_key: bool = True,
    server_offset_ns: int = 0,
    bodies: Mapping[str, object] | None = None,
    refuse_signed: tuple[int, object] | None = None,
    responder: Responder | None = None,
    coin_m: bool = True,
) -> Iterator[World]:
    """Build the program around three loopback servers; stop them on exit.

    ``coin_m`` False leaves the COIN-M origin out of the settings (the host is then not
    configured); ``responder`` answers selected requests by host and path before the defaults.
    """
    clock = SystemClock()
    vault = InMemoryVault()
    out, err = io.StringIO(), io.StringIO()
    context = CommandContext.create(vault, clock, FakeConsole(), out, err)
    api_key_id = canary("KEYID")
    public_key: Ed25519PublicKey | None = None
    if generate_key:
        generated = context.keys.generate(LABEL)
        loaded = load_pem_public_key(generated.public_key_pem.encode("ascii"))
        assert isinstance(loaded, Ed25519PublicKey)
        public_key = loaded
        if set_api_key_id:
            context.keys.set_api_key_id(LABEL, api_key_id)
    server_clock = OffsetClock(clock, server_offset_ns)
    if public_key is None:
        public_key = Ed25519PublicKey.from_public_bytes(bytes(32))
    exchange = FakeExchange(
        clock=server_clock,
        public_key=public_key,
        api_key_id=api_key_id,
        bodies=dict(bodies or {}),
        refuse_signed=refuse_signed,
        responder=responder,
    )
    with exchange:
        settings = BinanceReadSettings(
            futures_origin=exchange.futures_origin,
            spot_origin=exchange.spot_origin,
            coin_m_origin=exchange.coin_m_origin if coin_m else None,
            sync_clock_on_connect=False,
        )
        wiring = BinanceWiring(
            keys=context.keys,
            vault=vault,
            clock=clock,
            masker=context.masker,
            settings=settings,
            key_model=key_model,
            transport_kind=kind,
            allow_plaintext_loopback=True,
        )
        yield World(exchange, wiring, context, vault, api_key_id, out, err)
