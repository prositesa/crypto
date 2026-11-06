"""P5 H5 killing tests of the gate rows (rows/gate.json) that the existing gate tests cannot see.

Owner document: .cache/si-design/PLAN.md SI5 (Mutations, 1922-1937) and .cache/p5-design/PLAN.md
H5 (one line per mutation with its killing test). Each test drives the real gate code on its
real behaviour, never the text of a mutant; none imports or reads the H5 catalogue.

* GATE-SI5-01: a WRITE fault is answered once; the dispatcher never retries it (si-design 4.4,
  4.5 "no automatic retry"; SI5 "a retry on a WRITE fault").
* GATE-SI5-09: a web.sock peer whose kernel pid is 0 (outside sbox's PID namespace) is refused
  at admission (4.4 web.sock; SI5 "a web.sock peer with pid 0 accepted").
* GATE-SI5-28: B1-B4 draw the SBOX tier of G13, never core's (4.5 G13; SI5 "B1 drawn from
  core's G13 tier").
* GATE-SI5-33: CANCEL_UNKNOWN is keyed by (venue, segment, symbol, client id), never the client
  id alone (4.5 G13; SI5 "CANCEL_UNKNOWN keyed by client id only").
* GATE-SI5-13: no socket is bound before the protect phase (4.4 rule 5; SI5 "the socket opened
  before protect"), on an abstract address: test_server's own test binds a tmp_path socket whose
  path under an H5 child's basetemp is over AF_UNIX's 108 bytes, so a mutant's bind fails there
  with OSError instead of the assertion (leg A run 2: ZERO_CREDIT:other).

Every other gate row also names ``test_the_child_run_is_rooted_at_the_project``: it kills
nothing; it keeps the child pytest of a row rooted at the project. Given tests/safebox nodes
alone, pytest roots the run at tests/safebox/pytest.ini, and the JUnit classnames the harness
reads no longer equal the row's node ids (every such row was BASELINE_RED "not collected").
"""

import socket
import struct
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

from tests.safebox.gate.fakes import (
    Events,
    FakeClock,
    ReducingGuard,
    cancel,
    make_gate,
    own_id,
)
from tests.safebox.gate.loopback import (
    LOOPBACK,
    Certs,
    HttpsFake,
    StaticKeys,
    binance_key,
    json_answer,
    make_certs,
)
from trader_safebox.codes import GuardCode
from trader_safebox.gate.admission import Admission, AdmissionError
from trader_safebox.gate.http import Connection, Connector, rehearsal_origins
from trader_safebox.gate.journal import WriteAction, WriteKey, WriteState
from trader_safebox.gate.senders import GateDispatcher, Nonces, write_pool
from trader_safebox.gate.server import Listener, Protected, ProtectError, Undelivered
from trader_safebox.gate.weight import CORE_RISK_INCREASING_SHARE, SBOX_SHARE, Drawer, RateBook
from trader_safebox.venues import CanonicalRequest, Kind
from trader_safebox.wire import FaultPhase, GateOutcomeKind, Venue

PROJECT = Path(__file__).resolve().parents[3]
FAPI = "fapi.binance.com"
FORM = (("Content-Type", "application/x-www-form-urlencoded"),)
T0_MS = 1_000_000
ORDERS_10S = 300
"""Binance's ORDERS pool: 300 per 10 s (gate/weight.py _BINANCE_ORDERS)."""
_CREDENTIALS = struct.Struct("3i")

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")


def test_the_child_run_is_rooted_at_the_project(pytestconfig: pytest.Config) -> None:
    assert pytestconfig.rootpath == PROJECT
    assert pytestconfig.inipath == PROJECT / "pyproject.toml"


# --- GATE-SI5-01: no automatic retry of a WRITE fault ------------------------------------------


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("h5-gate-certs"))


@pytest.fixture
def venue(certs: Certs) -> Iterator[HttpsFake]:
    server = HttpsFake(certs, lambda _seen: json_answer({"orderId": 1}))
    yield server
    server.stop()


class DeadFirst:
    """An opener whose first connection loses its socket before the request is written."""

    def __init__(self, inner: Connector) -> None:
        self.inner = inner
        self.opens = 0

    def open(self, venue: Venue, host: str) -> Connection:
        connection = self.inner.open(venue, host)
        self.opens += 1
        if self.opens == 1:
            connection.close()  # the request line can no longer be written: a WRITE fault
        return connection


def binance_write() -> CanonicalRequest:
    return CanonicalRequest(
        "POST", FAPI, "/fapi/v1/order", "", b"symbol=BTCUSDT", FORM, None, "UNIT", Kind.WRITE,
        "U", 1,
    )  # fmt: skip


def test_a_write_fault_is_answered_once_and_never_retried_by_the_dispatcher(
    certs: Certs, venue: HttpsFake
) -> None:
    origins = rehearsal_origins({FAPI: (LOOPBACK, venue.port)})
    opener = DeadFirst(Connector(context=certs.client(), origins=origins, clock=FakeClock()))
    pool = write_pool()
    try:
        dispatcher = GateDispatcher(
            keys=StaticKeys({Venue.BINANCE: binance_key()}),
            opener=opener,
            spares=None,
            pool=pool,
            nonces=Nonces(),
        )
        result = dispatcher.send(Venue.BINANCE, binance_write(), sign_basis_ms=1, protect=True)
        assert result == Undelivered(FaultPhase.WRITE)  # indeterminate, answered as it is
        assert opener.opens == 1  # no second connection for the same signed request
        assert venue.requests() == []  # and no second send of it
        assert venue.connections == 1
    finally:
        pool.stop()


# --- GATE-SI5-09: a web.sock peer with pid 0 is refused ----------------------------------------


class KernelCredentials:
    """A connected AF_UNIX stream whose SO_PEERCRED the kernel reports as (pid, uid, gid).

    A real peer inside one PID namespace always shows its own pid; pid 0 is what the kernel
    reports for a peer outside sbox's PID namespace (4.4 web.sock), which no in-process fixture
    can produce, so the credential read is the only thing this object stands in for."""

    family = socket.AF_UNIX
    type = socket.SOCK_STREAM

    def __init__(self, pid: int, uid: int, gid: int) -> None:
        self._credentials = _CREDENTIALS.pack(pid, uid, gid)

    def getsockopt(self, level: int, option: int, size: int | None = None) -> int | bytes:
        assert level == socket.SOL_SOCKET
        if option == socket.SO_ACCEPTCONN and size is None:
            return 0  # an accepted connection, not a listener
        if option == socket.SO_PEERCRED and size == _CREDENTIALS.size:
            return self._credentials
        raise OSError("unexpected socket option")

    def getpeername(self) -> str:
        return ""


@linux_only
def test_a_web_sock_peer_with_pid_0_is_refused_at_admission() -> None:
    admission = Admission("web.sock", peer_auth="uid")
    inside = cast("socket.socket", KernelCredentials(4242, 1012, 1012))
    peer, pid = admission._kernel_peer(inside)
    assert (peer.role, peer.uid, pid) == ("sbweb", 1012, 4242)
    assert peer.pid_in_namespace
    outside = cast("socket.socket", KernelCredentials(0, 1012, 1012))
    with pytest.raises(AdmissionError, match="kernel peer refused"):
        admission._kernel_peer(outside)


# --- GATE-SI5-28: B1-B4 draw the SBOX tier, never core's ---------------------------------------


def test_backstop_charges_draw_the_sbox_tier_and_leave_cores_share_whole() -> None:
    book = RateBook()
    core_share = int(CORE_RISK_INCREASING_SHARE * ORDERS_10S)
    sbox_share = int(SBOX_SHARE * ORDERS_10S)
    for _ in range(core_share):  # B1 placements: never refused, always counted
        assert book.check(
            "BN-UM-ALGO-NEW", 1, drawer=Drawer.BACKSTOP, risk_increasing=False, now_ms=T0_MS
        ) == (None, None)
        book.charge("BN-UM-ALGO-NEW", 1, drawer=Drawer.BACKSTOP, now_ms=T0_MS)
    # The backstops used the SBOX tier: the guard's own requests (same tier) are refused now.
    code, _ = book.check(
        "BN-UM-ALGO-NEW", 1, drawer=Drawer.GUARD, risk_increasing=False, now_ms=T0_MS
    )
    assert code is GuardCode.RATE
    assert core_share > sbox_share  # B1 may go past the SBOX share; it is never refused
    admitted = 0
    for _ in range(core_share + 5):
        code, _ = book.check(
            "BN-UM-ORDER-NEW", 1, drawer=Drawer.CORE, risk_increasing=True, now_ms=T0_MS
        )
        if code is None:
            book.charge("BN-UM-ORDER-NEW", 1, drawer=Drawer.CORE, now_ms=T0_MS)
            admitted += 1
    assert admitted == core_share  # core's 35% is whole: no backstop drew from it


# --- GATE-SI5-33: CANCEL_UNKNOWN is keyed by the whole key --------------------------------------


@linux_only
def test_cancel_unknown_is_keyed_by_venue_segment_symbol_and_client_id(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    cid = own_id("ent", 7)
    gate.journal.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", cid), "p", WriteState.SENT,
        action=WriteAction.PLACE,
    )  # fmt: skip
    elsewhere = gate.pipeline.handle(cancel(cid, segment="COIN_M"), role="core")
    assert elsewhere.outcome is GateOutcomeKind.REFUSED
    assert elsewhere.refusal is not None
    assert elsewhere.refusal.code is GuardCode.CANCEL_UNKNOWN  # never placed under this key
    assert gate.dispatcher.sent == []
    placed = gate.pipeline.handle(cancel(cid, request_id="REQD"), role="core")
    assert placed.outcome is GateOutcomeKind.SENT  # the key the journal sent: may be live
    assert len(gate.dispatcher.sent) == 1


# --- GATE-SI5-13: no socket before the protect phase -------------------------------------------


@linux_only
def test_no_socket_is_bound_before_the_protect_phase() -> None:
    address = "\0h5-si5-13-" + uuid.uuid4().hex  # abstract: no path-length limit, no file
    listener = Listener(
        "sbox.sock", address, handler=lambda _lease: None, events=Events(), clock=FakeClock()
    )
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        with pytest.raises(ProtectError):
            listener.start(cast("Protected", object()))  # no proof that protect ran
        with pytest.raises(ConnectionRefusedError):
            probe.connect(address)  # nothing listens: no socket was bound
    finally:
        probe.close()
        listener.stop()
