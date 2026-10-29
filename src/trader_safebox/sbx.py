"""The sbox process: ``python -I -m trader_safebox.sbx {selftest|serve}`` (task SI5, sbx.py).

Owner document: .cache/si-design/PLAN.md 4.1 (trader-sbox: status.json every 5 s with one word
    READY, KEY_MISSING, UNRESTORED, HALT or LIVE_OFF; mode 0644; the socket folders), 4.3 (sbx.py:
    an entry point), 4.4 (rules 3, 5 and 6: RLIMIT_NOFILE 1024, listen after protect,
    SBOX_UNSTABLE; sys.setswitchinterval(0.001), PC2-12; threads with a 1 MiB stack, MX-2) and
    4.18 (fdatasync of the journal every 1 s).

``serve`` composes what exists today: the ledger, the journal, the exchange clocks, G13/G18, the
SI5 guard stub and the protect phase, then sbox.sock and root.sock. Until the signers and the
sender pools are composed (a later SI5 slice with SI4) every gate.write answers
NOT_READY(KEY_MISSING), and until SI6's readers every venue is marked unreachable. The commands
take no other argument: paths are the image's, from the pinned matrix.
"""

import os
import resource
import signal
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Final

from trader_safebox import selftest
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.journal import BOOT_ID, Journal
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.rootsock import ROOT_MODE, ROOT_SOCKET, RootHandler, serve_root
from trader_safebox.gate.server import (
    Dispatcher,
    GateWrite,
    Guard,
    Listener,
    NoDispatcher,
    NoView,
    OrderView,
    ProtectSteps,
    RiskIncreasingRefused,
    UnreachableVenues,
    protect,
    serve_gate,
)
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import Clock, SystemClock
from trader_safebox.wire import Venue

COMMANDS: Final = ("selftest", "serve")
STATE_DIR: Final = Path("/data/sb/state")
LOCAL_RUN: Final = Path("/run/sbox-local")
BOOT_ID_PATH: Final = Path("/proc/sys/kernel/random/boot_id")
GATE_SOCKET: Final = "sbox.sock"
GATE_MODE: Final = 0o666
"""4.1: "Sockets 0666; the peer is checked at accept (4.4)"."""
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
    """Where one sbox run keeps its state and its sockets."""

    state: Path
    local_run: Path
    gate_address: str
    root_address: str


def production_layout() -> Layout:
    """The image's paths: the state mount and the matrix socket paths."""
    return Layout(
        state=STATE_DIR,
        local_run=LOCAL_RUN,
        gate_address=socket_policy(GATE_SOCKET).path,
        root_address=socket_policy(ROOT_SOCKET).path,
    )


def read_boot_id() -> str:
    """The current kernel boot id (/proc/sys/kernel/random/boot_id)."""
    value = BOOT_ID_PATH.read_text(encoding="ascii").strip()
    if BOOT_ID.fullmatch(value) is None:
        raise ValueError("unreadable boot id")
    return value


def _no_probe(_venue: Venue) -> None:
    """No keyless time reader is composed yet (the sender slice): offsets stay unknown."""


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


def default_seams() -> Seams:
    return Seams(
        dispatcher=NoDispatcher(),
        guard=RiskIncreasingRefused(),
        view=NoView(),
        steps=UnreachableVenues(),
        probe=_no_probe,
        root_handlers={},
    )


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


def _run(
    layout: Layout,
    *,
    clock: Clock,
    stop: threading.Event,
    seams: Seams,
    ledger: Ledger,
    journal: Journal,
) -> int:
    pipeline = GateWrite(
        journal=journal,
        clocks=ExchangeClocks(clock, seams.probe),
        weights=WeightBook(),
        rates=RateBook(),
        guard=seams.guard,
        dispatcher=seams.dispatcher,
        view=seams.view,
        events=ledger,
        clock=clock,
    )
    protected = protect(journal, seams.steps)
    gate = Listener(
        GATE_SOCKET,
        layout.gate_address,
        handler=serve_gate(pipeline, clock),
        events=ledger,
        clock=clock,
        mode=GATE_MODE,
    )
    root = Listener(
        ROOT_SOCKET,
        layout.root_address,
        handler=serve_root(seams.root_handlers, clock),
        events=ledger,
        clock=clock,
        mode=ROOT_MODE,
    )
    gate.start(protected)
    try:
        root.start(protected)
        try:
            ticks = 0
            word = "LIVE_OFF" if any(seams.dispatcher.ready(v) for v in Venue) else "KEY_MISSING"
            _write_status(layout, word, clock)
            while not stop.wait(FLUSH_EVERY_S):
                journal.sync()
                gate.refusals.flush()
                root.refusals.flush()
                ticks += 1
                if ticks % STATUS_EVERY_TICKS == 0:
                    _write_status(layout, word, clock)
        finally:
            root.stop()
    finally:
        gate.stop()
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
