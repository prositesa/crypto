"""The venue IO half of one sbox run (task SI5): sbx composes it when the vault holds a key.

Owner document: .cache/si-design/PLAN.md task SI5 and 4.4 "The sender": the TLS connector to the
egress.toml hosts, the GENERAL/PROTECT spares of every write host, the write pool (12 threads,
3 per host, 2 for PROTECT) and the read pool (4, 2 per host), the gate.write dispatcher, the
signed reader of gate.read, the keyless time probe of the exchange clocks, and the private
sessions of all four venues (with sbox's own listenKeys) relayed to stream.attach. With no key
source every part is a fail-closed stand-in: gate.write answers NOT_READY(KEY_MISSING) from
NoDispatcher, gate.read NOT_READY(KEY_MISSING) before any byte, and no probe runs.
"""

import ssl
from collections.abc import Callable
from typing import TYPE_CHECKING

from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.http import Connector, Origins, venue_context
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.senders import (
    WRITE_HOSTS,
    CatalogReader,
    GateDispatcher,
    KeySource,
    Nonces,
    SignedReader,
    Spares,
    read_pool,
    write_pool,
)
from trader_safebox.gate.server import Delivered, Dispatcher, Events, Undelivered
from trader_safebox.gate.timeprobe import TimeProbe
from trader_safebox.gate.websock import private_streams
from trader_safebox.gate.weight import WeightBook
from trader_safebox.vault.clock import Clock
from trader_safebox.venues import CanonicalRequest
from trader_safebox.wire import FaultPhase, Venue

if TYPE_CHECKING:
    from trader_safebox.gate.verbs import Reader

TlsContext = ssl.SSLContext
"""The TLS context type of the venue connections (venue_context() in production)."""


class NoReader:
    """No key: every gate.read is NOT_READY(KEY_MISSING) before any byte."""

    def ready(self, venue: Venue) -> bool:  # noqa: ARG002 - the seam's signature
        return False

    def read(
        self,
        venue: Venue,  # noqa: ARG002
        request: CanonicalRequest,  # noqa: ARG002
        *,
        sign_basis_ms: int,  # noqa: ARG002
    ) -> Delivered | Undelivered:
        return Undelivered(FaultPhase.CONNECT)

    def read_catalog(
        self,
        venue: Venue,  # noqa: ARG002
        request: CanonicalRequest,  # noqa: ARG002
        *,
        sign_basis_ms: int,  # noqa: ARG002
        body_cap_bytes: int | None,  # noqa: ARG002
    ) -> Delivered | Undelivered:
        return Undelivered(FaultPhase.CONNECT)


class VenueIo:
    """The composed venue IO half, or its fail-closed stand-ins (no key source)."""

    def __init__(  # noqa: PLR0913 - every seam explicit
        self,
        *,
        keys: KeySource | None,
        dispatcher: Dispatcher,
        probe: Callable[[Venue], None],
        origins: Origins,
        context: TlsContext | None,
        weights: WeightBook,
        relay: Relay,
        events: Events,
        clock: Clock,
    ) -> None:
        self.dispatcher: Dispatcher = dispatcher
        self.reader: Reader = NoReader()
        self.catalog_reader: CatalogReader = NoReader()
        self.probe: Callable[[Venue], None] = probe
        self._time: TimeProbe | None = None
        self._starters: list[Callable[[], None]] = []
        self._stoppers: list[Callable[[], None]] = []
        if keys is None:
            return
        tls = context or venue_context()
        connector = Connector(context=tls, origins=origins, clock=clock)
        writes, reads = write_pool(), read_pool()
        spares = Spares(connector, hosts=WRITE_HOSTS, clock=clock)
        nonces = Nonces()
        self.dispatcher = GateDispatcher(
            keys=keys, opener=connector, spares=spares, pool=writes, nonces=nonces
        )
        signed_reader = SignedReader(keys=keys, opener=connector, pool=reads, nonces=nonces)
        self.reader = signed_reader
        self.catalog_reader = signed_reader
        self._time = TimeProbe(
            opener=connector, pool=reads, weights=weights, events=events, clock=clock
        )
        self.probe = self._time
        streams = private_streams(
            keys=keys,
            relay=relay,
            context=tls,
            origins=origins,
            clock=clock,
            opener=connector,
            pool=reads,
            weights=weights,
            events=events,
        )
        self._starters = [spares.start, streams.start]
        self._stoppers = [streams.stop, spares.stop, reads.stop, writes.stop]

    def attach(self, clocks: ExchangeClocks) -> None:
        if self._time is not None:
            self._time.attach(clocks)

    def start(self) -> None:
        for start in self._starters:
            start()

    def stop(self) -> None:
        for stop in self._stoppers:
            stop()
