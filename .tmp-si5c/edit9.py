from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) >= 1, (path, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


# 1. websock.py: one factory composes sbox's listenKeys and every private session.
p = Path("src/trader_safebox/gate/websock.py")
s = p.read_text(encoding="utf-8")
s = s.rstrip("\n") + '''


def private_streams(  # noqa: PLR0913 - every seam explicit
    *,
    keys: KeySource,
    relay: Relay,
    context: ssl.SSLContext,
    origins: Origins,
    clock: Clock,
    opener: Opener,
    pool: SenderPool,
    weights: WeightBook,
    events: Events,
) -> Streams:
    """sbx's composition: sbox's own listenKeys and the private session of every venue whose key
    the vault holds, relayed to stream.attach (4.4)."""
    listen = ListenKeys(
        keys=keys, opener=opener, pool=pool, weights=weights, events=events, clock=clock
    )
    return Streams(
        PrivateSession(
            spec,
            keys=keys,
            relay=relay,
            context=context,
            origins=origins,
            stamp_ms=lambda: clock.now_utc_ns() // _NS_PER_MS,
            clock=clock,
            listen_keys=listen,
        )
        for spec in STREAMS
        if keys.key(spec.venue) is not None
    )
'''
s = s.replace(
    "from trader_safebox.gate.senders import KeySource, VenueKey\n",
    "from trader_safebox.gate.senders import KeySource, Opener, SenderPool, VenueKey\n"
    "from trader_safebox.gate.server import Events\n"
    "from trader_safebox.gate.weight import WeightBook\n",
)
p.write_text(s, encoding="utf-8", newline="\n")

# 2. gate/venueio.py
Path("src/trader_safebox/gate/venueio.py").write_text('''"""The venue IO half of one sbox run (task SI5): sbx composes it when the vault holds a key.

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

from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.http import Connector, Origins, venue_context
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.senders import (
    WRITE_HOSTS,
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
from trader_safebox.gate.verbs import Reader
from trader_safebox.gate.websock import private_streams
from trader_safebox.gate.weight import WeightBook
from trader_safebox.vault.clock import Clock
from trader_safebox.venues import CanonicalRequest
from trader_safebox.wire import FaultPhase, Venue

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
        self.reader = SignedReader(keys=keys, opener=connector, pool=reads, nonces=nonces)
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
''', encoding="utf-8", newline="\n")

# 3. sbx.py
p = Path("src/trader_safebox/sbx.py")
s = p.read_text(encoding="utf-8")
a = s.index("class _NoReader:")
b = s.index("def serve(\n")
s = s[:a] + s[b:]
old_io = "    io = VenueIo(seams, weights=weights, relay=relay, ledger=ledger, clock=clock)\n"
assert old_io in s
s = s.replace(
    old_io,
    "    io = VenueIo(\n"
    "        keys=seams.keys,\n"
    "        dispatcher=seams.dispatcher,\n"
    "        probe=seams.probe,\n"
    "        origins=seams.origins,\n"
    "        context=seams.context,\n"
    "        weights=weights,\n"
    "        relay=relay,\n"
    "        events=ledger,\n"
    "        clock=clock,\n"
    "    )\n",
)
s = s.replace("    context: ssl.SSLContext | None = None\n", "    context: TlsContext | None = None\n")
for line in (
    "import ssl\n",
    "from trader_safebox.gate.http import Connector, Origins, venue_context\n",
    "from trader_safebox.gate.listenkey import ListenKeys\n",
    "from trader_safebox.gate.timeprobe import TimeProbe\n",
    "from trader_safebox.gate.websock import STREAMS, PrivateSession, Streams\n",
    "from trader_safebox.venues import CanonicalRequest\n",
):
    assert line in s, line
    s = s.replace(line, "")
s = s.replace(
    "from trader_safebox.gate.journal import BOOT_ID, Journal\n",
    "from trader_safebox.gate.http import Origins\nfrom trader_safebox.gate.journal import BOOT_ID, Journal\n",
)
s = s.replace(
    "from trader_safebox.gate.web import WEB_MODE, WEB_SOCKET, Devices, WebActs, serve_web\n",
    "from trader_safebox.gate.venueio import TlsContext, VenueIo\n"
    "from trader_safebox.gate.web import WEB_MODE, WEB_SOCKET, Devices, WebActs, serve_web\n",
)
p.write_text(s, encoding="utf-8", newline="\n")

# 4. timeprobe.py: hosts come from the allow-list, never a literal.
p = Path("src/trader_safebox/gate/timeprobe.py")
s = p.read_text(encoding="utf-8")
a = s.index("_HOST: Final[Mapping[Venue, str]] = {")
b = s.index("def _thread(", a)
s = s[:a] + s[b:]
old = '''    def _read_once(self, venue: Venue) -> None:
        clocks = self._clocks
        if clocks is None:
            return
        try:
            self._pool.run(_HOST[venue], protect=False, work=lambda: self._read(venue, clocks))
        except PoolStoppedError:
            clocks.probe_failed(venue)

    def _read(self, venue: Venue, clocks: ExchangeClocks) -> None:
        segment, path = TIME_READS[venue]
        try:
            canonical = venues.build_read(venue, segment, path, {})
        except (AllowlistRefusedError, AllowlistDataError):
            clocks.probe_failed(venue)
            return
'''
new = '''    def _read_once(self, venue: Venue) -> None:
        clocks = self._clocks
        if clocks is None:
            return
        segment, path = TIME_READS[venue]
        try:
            canonical = venues.build_read(venue, segment, path, {})
        except (AllowlistRefusedError, AllowlistDataError):
            clocks.probe_failed(venue)
            return
        try:
            self._pool.run(
                canonical.host, protect=False, work=lambda: self._read(venue, canonical, clocks)
            )
        except PoolStoppedError:
            clocks.probe_failed(venue)

    def _read(
        self, venue: Venue, canonical: venues.CanonicalRequest, clocks: ExchangeClocks
    ) -> None:
'''
assert old in s
s = s.replace(old, new)
s = s.replace("from collections.abc import Callable, Mapping\n", "from collections.abc import Callable\n")
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
