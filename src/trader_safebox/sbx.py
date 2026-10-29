"""The sbox process: ``python -I -m trader_safebox.sbx {selftest|serve}`` (task SI5, sbx.py).

Owner document: .cache/si-design/PLAN.md 4.1 (trader-sbox: status.json every 5 s with one word
    READY, KEY_MISSING, UNRESTORED, HALT or LIVE_OFF; mode 0644; the socket folders), 4.3 (sbx.py:
    an entry point), 4.4 (rules 3, 5 and 6: RLIMIT_NOFILE 1024, listen after protect,
    SBOX_UNSTABLE; sys.setswitchinterval(0.001), PC2-12; threads with a 1 MiB stack, MX-2) and
    4.18 (fdatasync of the journal every 1 s).

``serve`` composes: the ledger, the journal, HALT and the venue switches (stops.py, restored from
the ledger), the SBOX_UNSTABLE latch in front of the guard, the exchange clocks, G13/G18, the
SI5 guard stub and the protect phase; then sbox.sock (gate.write, the generic verbs and
stream.attach), root.sock, web.sock and attest.sock. With a ``KeySource`` (the SI4 KeyManager of
the vault, composed by the vault's own unlock task) it also composes the venue IO half: the TLS
connector, the GENERAL/PROTECT spares, the write and read pools, the gate.write dispatcher, the
signed reader of gate.read, sbox's listenKeys and the private sessions of all four venues relayed
to stream.attach, and the keyless time probe of the exchange clocks. Without one every gate.write
answers NOT_READY(KEY_MISSING), and until SI6's readers every venue is marked unreachable. The
commands take no other argument: paths are the image's, from the pinned matrix.
"""

import os
import resource
import signal
import ssl
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import Final

from trader_safebox import selftest
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.http import Connector, Origins, venue_context
from trader_safebox.gate.journal import BOOT_ID, Journal
from trader_safebox.gate.listenkey import ListenKeys
from trader_safebox.gate.peerauth import PEER_AUTH, load_pins
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.portal import PortalCa, PortalLeaf
from trader_safebox.gate.relay import Relay, VerbHandler, serve_sbox
from trader_safebox.gate.rootsock import (
    ATTEST_SOCKET,
    ROOT_MODE,
    ROOT_SOCKET,
    RootHandler,
    TableHandler,
    serve_root,
    serve_table,
)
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
from trader_safebox.gate.server import (
    Delivered,
    Dispatcher,
    GateWrite,
    Guard,
    Listener,
    NoDispatcher,
    NoView,
    OrderView,
    ProtectSteps,
    RiskIncreasingRefused,
    Undelivered,
    UnreachableVenues,
    protect,
)
from trader_safebox.gate.stops import LatchGuard, Stops, UnstableLatch
from trader_safebox.gate.timeprobe import TimeProbe
from trader_safebox.gate.verbs import (
    GateRead,
    Halt,
    MoveGuard,
    Reader,
    ReplaceStop,
    Status,
    VenueStop,
    WriteStatus,
)
from trader_safebox.gate.web import WEB_MODE, WEB_SOCKET, Devices, WebActs, serve_web
from trader_safebox.gate.websock import STREAMS, PrivateSession, Streams
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import Clock, SystemClock
from trader_safebox.venues import CanonicalRequest
from trader_safebox.wire import FaultPhase, Venue

COMMANDS: Final = ("selftest", "serve")
STATE_DIR: Final = Path("/data/sb/state")
TRUST_DIR: Final = Path("/data/sb/trust")
LOCAL_RUN: Final = Path("/run/sbox-local")
BOOT_ID_PATH: Final = Path("/proc/sys/kernel/random/boot_id")
GATE_SOCKET: Final = "sbox.sock"
GATE_MODE: Final = 0o666
"""4.1: "Sockets 0666; the peer is checked at accept (4.4)"."""
ATTEST_MODE: Final = 0o666
STATUS_MODE: Final = 0o644
SWITCH_INTERVAL_S: Final = 0.001
THREAD_STACK_BYTES: Final = 1 << 20
FLUSH_EVERY_S: Final = 1.0
STATUS_EVERY_TICKS: Final = 5
EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2


@dataclass(frozen=True, slots=True)
class Layout:
    """Where one sbox run keeps its state and its sockets (None: that socket is not served)."""

    state: Path
    local_run: Path
    gate_address: str
    root_address: str
    web_address: str | None = None
    attest_address: str | None = None
    trust: Path = TRUST_DIR


def production_layout() -> Layout:
    """The image's paths: the state mount and the matrix socket paths."""
    return Layout(
        state=STATE_DIR,
        local_run=LOCAL_RUN,
        gate_address=socket_policy(GATE_SOCKET).path,
        root_address=socket_policy(ROOT_SOCKET).path,
        web_address=socket_policy(WEB_SOCKET).path,
        attest_address=socket_policy(ATTEST_SOCKET).path,
    )


def read_boot_id() -> str:
    """The current kernel boot id (/proc/sys/kernel/random/boot_id)."""
    value = BOOT_ID_PATH.read_text(encoding="utf-8").strip()
    if BOOT_ID.fullmatch(value) is None:
        raise ValueError("unreadable boot id")
    return value


def _no_probe(_venue: Venue) -> None:
    """No venue IO is composed (no key): offsets stay unknown."""


def _write_status(layout: Layout, word: str, clock: Clock) -> None:
    text = '{"at_ns":%d,"word":"%s"}\n' % (clock.now_utc_ns(), word)  # noqa: UP031 - fixed form
    target = layout.local_run / "status.json"
    staging = layout.local_run / "status.json.new"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptor = os.open(staging, flags, STATUS_MODE)
    try:
        os.fchmod(descriptor, STATUS_MODE)
        os.write(descriptor, text.encode("ascii"))
    finally:
        os.close(descriptor)
    staging.replace(target)


@dataclass(frozen=True, slots=True)
class Seams:
    """What later tasks compose into sbox; each default fails closed."""

    dispatcher: Dispatcher
    guard: Guard
    view: OrderView
    steps: ProtectSteps
    probe: Callable[[Venue], None]
    root_handlers: Mapping[str, RootHandler]
    keys: KeySource | None = None
    """The SI4 venue keys (VaultKeys over the vault's KeyManager): composes the venue IO half."""
    origins: Origins = field(default_factory=Origins)
    """Where each allow-listed host connects (production: the host on 443; rehearsal: loopback)."""
    context: ssl.SSLContext | None = None
    move_guard: MoveGuard = field(default_factory=MoveGuard)
    portal_ca: PortalCa | None = None
    attest_handlers: Mapping[str, TableHandler] = field(default_factory=dict)
    pass_freeze: Callable[[], None] = lambda: None
    """si.freeze's hand-off to sbgk over gk.sock (the gatekeeper's task)."""


def default_seams() -> Seams:
    return Seams(
        dispatcher=NoDispatcher(),
        guard=RiskIncreasingRefused(),
        view=NoView(),
        steps=UnreachableVenues(),
        probe=_no_probe,
        root_handlers={},
    )


class _NoReader:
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
    """The venue IO half (task SI5-b) composed for one run, or the fail-closed stand-ins."""

    def __init__(
        self, seams: Seams, *, weights: WeightBook, relay: Relay, ledger: Ledger, clock: Clock
    ) -> None:
        self.dispatcher: Dispatcher = seams.dispatcher
        self.reader: Reader = _NoReader()
        self.probe: Callable[[Venue], None] = seams.probe
        self._stoppers: list[Callable[[], None]] = []
        self._starters: list[Callable[[], None]] = []
        self._time: TimeProbe | None = None
        keys = seams.keys
        if keys is None:
            return
        context = seams.context or venue_context()
        connector = Connector(context=context, origins=seams.origins, clock=clock)
        writes, reads = write_pool(), read_pool()
        spares = Spares(connector, hosts=WRITE_HOSTS, clock=clock)
        nonces = Nonces()
        self.dispatcher = GateDispatcher(
            keys=keys, opener=connector, spares=spares, pool=writes, nonces=nonces
        )
        self.reader = SignedReader(keys=keys, opener=connector, pool=reads, nonces=nonces)
        self._time = TimeProbe(
            opener=connector, pool=reads, weights=weights, events=ledger, clock=clock
        )
        self.probe = self._time
        listen = ListenKeys(
            keys=keys, opener=connector, pool=reads, weights=weights, events=ledger, clock=clock
        )
        sessions = [
            PrivateSession(
                spec,
                keys=keys,
                relay=relay,
                context=context,
                origins=seams.origins,
                stamp_ms=lambda: clock.now_utc_ns() // 1_000_000,
                clock=clock,
                listen_keys=listen,
            )
            for spec in STREAMS
            if keys.key(spec.venue) is not None
        ]
        streams = Streams(sessions)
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


def serve(
    layout: Layout, *, clock: Clock, boot_id: str, stop: threading.Event, seams: Seams
) -> int:
    """One sbox run until ``stop``; returns the exit code."""
    report = selftest.run(
        journal_dir=layout.state / "journal", ledger_path=layout.state / "sbox.db", clock=clock
    )
    if not report.ok:
        sys.stderr.write("SELFTEST_FAILED " + " ".join(report.failures) + "\n")
        return EXIT_FAILED
    (layout.state / "journal").mkdir(mode=0o700, exist_ok=True)
    ledger = Ledger(layout.state / "sbox.db", clock=clock)
    clean = False
    try:
        ledger.start_run(boot_id=boot_id)
        journal = Journal(layout.state / "journal", boot_id=boot_id, clock=clock)
        if journal.tail_cut is not None:
            cut = journal.tail_cut
            ledger.record(
                LedgerKind.JOURNAL_TAIL_CUT,
                {"file": cut.file, "offset": cut.offset, "bytes": cut.cut_bytes},
            )
        try:
            code = _run(layout, clock=clock, stop=stop, seams=seams, ledger=ledger, journal=journal)
        finally:
            journal.close()
        clean = True
        return code
    finally:
        # An exit by an exception is unclean: it counts towards SBOX_UNSTABLE (4.4 rule 6).
        ledger.stop_run(clean=clean)
        ledger.close()


def _verbs(  # noqa: PLR0913 - every part explicit
    *,
    journal: Journal,
    pipeline: GateWrite,
    reads: GateRead,
    stops: Stops,
    word: Callable[[], str],
    seams: Seams,
    ledger: Ledger,
    clock: Clock,
) -> dict[str, VerbHandler]:
    table: dict[str, VerbHandler] = {
        "write.status": WriteStatus(journal),
        "gate.read": reads,
        "gate.replace_stop": ReplaceStop(pipeline, seams.move_guard),
        "halt": Halt(stops),
        "venue.stop": VenueStop(stops),
        "status": Status(stops, word),
    }
    if seams.portal_ca is not None:
        table["tls.portal_leaf"] = PortalLeaf(seams.portal_ca, ledger, clock)
    return table


def _run(
    layout: Layout,
    *,
    clock: Clock,
    stop: threading.Event,
    seams: Seams,
    ledger: Ledger,
    journal: Journal,
) -> int:
    stops = Stops(ledger, clock)
    unstable = UnstableLatch(ledger.unstable_until_ns(), clock)
    weights = WeightBook()
    relay = Relay()
    io = VenueIo(seams, weights=weights, relay=relay, ledger=ledger, clock=clock)
    clocks = ExchangeClocks(clock, io.probe)
    io.attach(clocks)
    pipeline = GateWrite(
        journal=journal,
        clocks=clocks,
        weights=weights,
        rates=RateBook(),
        guard=LatchGuard(seams.guard, stops, unstable),
        dispatcher=io.dispatcher,
        view=seams.view,
        events=ledger,
        clock=clock,
    )
    reads = GateRead(clocks=clocks, weights=weights, reader=io.reader, events=ledger, clock=clock)

    def word() -> str:
        if stops.halted:
            return "HALT"
        return "LIVE_OFF" if any(io.dispatcher.ready(v) for v in Venue) else "KEY_MISSING"

    verbs = _verbs(
        journal=journal,
        pipeline=pipeline,
        reads=reads,
        stops=stops,
        word=word,
        seams=seams,
        ledger=ledger,
        clock=clock,
    )
    io.start()
    listeners: list[Listener] = []
    try:
        protected = protect(journal, seams.steps)
        pins = (
            load_pins(layout.trust, security_event=lambda _code: None)
            if PEER_AUTH == "key"
            else None
        )
        listeners.append(
            Listener(
                GATE_SOCKET,
                layout.gate_address,
                handler=serve_sbox(pipeline, relay, clock, verbs),
                events=ledger,
                clock=clock,
                mode=GATE_MODE,
                peer_auth=PEER_AUTH,
                pins=pins,
            )
        )
        listeners.append(
            Listener(
                ROOT_SOCKET,
                layout.root_address,
                handler=serve_root(seams.root_handlers, clock),
                events=ledger,
                clock=clock,
                mode=ROOT_MODE,
            )
        )
        if layout.web_address is not None:
            devices = Devices(layout.state / "sbox.db")
            acts = WebActs(stops, unstable, pass_freeze=seams.pass_freeze)
            listeners.append(
                Listener(
                    WEB_SOCKET,
                    layout.web_address,
                    handler=serve_web(acts.handlers(), devices, ledger, clock),
                    events=ledger,
                    clock=clock,
                    mode=WEB_MODE,
                )
            )
        if layout.attest_address is not None:
            listeners.append(
                Listener(
                    ATTEST_SOCKET,
                    layout.attest_address,
                    handler=serve_table(ATTEST_SOCKET, seams.attest_handlers, clock),
                    events=ledger,
                    clock=clock,
                    mode=ATTEST_MODE,
                    peer_auth=PEER_AUTH,
                    pins=pins,
                )
            )
        started: list[Listener] = []
        try:
            for listener in listeners:
                listener.start(protected)
                started.append(listener)
            ticks = 0
            _write_status(layout, word(), clock)
            while not stop.wait(FLUSH_EVERY_S):
                journal.sync()
                for listener in started:
                    listener.refusals.flush()
                ticks += 1
                if ticks % STATUS_EVERY_TICKS == 0:
                    _write_status(layout, word(), clock)
        finally:
            for listener in reversed(started):
                listener.stop()
    finally:
        io.stop()
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """The closed command line: exactly one of COMMANDS, no other argument."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in COMMANDS:
        sys.stderr.write("usage: python -I -m trader_safebox.sbx {selftest|serve}\n")
        return EXIT_USAGE
    clock = SystemClock()
    layout = production_layout()
    if args[0] == "selftest":
        report = selftest.run(
            journal_dir=layout.state / "journal", ledger_path=layout.state / "sbox.db", clock=clock
        )
        words = ("OK" if report.ok else "FAIL", *report.failures, *report.notices)
        sys.stdout.write(" ".join(words) + "\n")
        return EXIT_OK if report.ok else EXIT_FAILED

    resource.setrlimit(resource.RLIMIT_NOFILE, (selftest.NOFILE, selftest.NOFILE))
    sys.setswitchinterval(SWITCH_INTERVAL_S)
    threading.stack_size(THREAD_STACK_BYTES)
    stop = threading.Event()

    def _terminate(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _terminate)
    signal.signal(signal.SIGINT, _terminate)
    return serve(layout, clock=clock, boot_id=read_boot_id(), stop=stop, seams=default_seams())


if __name__ == "__main__":
    sys.exit(main())
