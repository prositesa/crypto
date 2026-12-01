"""sbox.sock and root.sock on real Linux sockets with real kernel uids (SI5 server, rootsock).

Peers are child processes with a real uid (scripts/linux_uid_peer_fixture.py); the server checks
SO_PEERCRED at accept. A child only sends, so its effects are the dispatcher calls, the journal and
the ledger rows; the replies core reads back are checked on a socketpair-backed lease.
"""

import dataclasses
import json
import os
import socket
import sys
import tempfile
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519
from scripts.linux_uid_peer_fixture import start_sender

from tests.safebox.gate.fakes import (
    BOOT_A,
    Events,
    FakeClock,
    limit_entry,
    make_gate,
    own_id,
    reduce_close,
)
from trader_safebox import wire
from trader_safebox.gate import peerauth
from trader_safebox.gate.admission import AcceptedConnection, Admission
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.rootsock import root_handlers, serve_root
from trader_safebox.gate.server import (
    HANDSHAKE_SLOTS,
    AcceptRefusals,
    ConnectionHandler,
    Listener,
    Protected,
    ProtectError,
    ServerError,
    UnreachableVenues,
    VenueRestore,
    protect,
    serve_gate,
)
from trader_safebox.vault.clock import SystemClock
from trader_safebox.wire import Venue

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")

CLOCK = SystemClock()


def framed(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def write_frame(request: wire.WriteRequest) -> bytes:
    return framed(b'{"payload":' + wire.encode(request) + b',"v":1,"verb":"gate.write"}')


def address() -> str:
    return "\0si5-peer-" + uuid.uuid4().hex


def wait_until(predicate: Callable[[], bool], timeout_s: float = 10.0) -> bool:
    deadline = CLOCK.monotonic_ns() + int(timeout_s * 1e9)
    pause = threading.Event()
    while not predicate():
        if CLOCK.monotonic_ns() > deadline:
            return False
        pause.wait(0.01)
    return True


@contextmanager
def peer(
    uid: int, target: str, data: bytes = b"", later: tuple[tuple[float, bytes], ...] = ()
) -> Iterator[None]:
    sender = start_sender(uid, target, data, later, 0, finish_write=False)
    try:
        sender.ready()
        yield
    finally:
        sender.close()


class Watched:
    """Wraps a connection handler: who was served and when each handler returned."""

    def __init__(self, inner: ConnectionHandler) -> None:
        self.inner = inner
        self.roles: list[str] = []
        self.done = threading.Semaphore(0)

    def __call__(self, lease: AcceptedConnection) -> None:
        self.roles.append(lease.role)
        try:
            self.inner(lease)
        finally:
            self.done.release()


@contextmanager
def listening(
    name: str, handler: ConnectionHandler, events: Events, target: str | None = None
) -> Iterator[tuple[Listener, str]]:
    where = target or address()
    listener = Listener(name, where, handler=handler, events=events, clock=CLOCK)
    listener.start(protect(_empty_journal(), UnreachableVenues()))
    try:
        yield listener, where
    finally:
        listener.stop()


def _empty_journal() -> Journal:
    directory = Path(tempfile.mkdtemp(prefix="si5-j-"))
    return Journal(directory, boot_id=BOOT_A, clock=FakeClock())


# --- listen after protect ----------------------------------------------------------------------


def test_no_socket_opens_before_the_protect_phase(tmp_path: Path) -> None:
    path = tmp_path / "sbox.sock"
    listener = Listener(
        "sbox.sock", str(path), handler=lambda _lease: None, events=Events(), clock=CLOCK
    )
    with pytest.raises(ProtectError):
        listener.start(object())  # type: ignore[arg-type]
    with pytest.raises(ProtectError):
        Protected(object())
    assert not path.exists()


class Steps:
    def __init__(self, *, resolve: bool | None = True, cover: bool = True, b2: bool = True) -> None:
        self.answer = resolve
        self.covered = cover
        self.b2 = b2
        self.resolved: list[WriteKey] = []

    def restore(self, venue: Venue) -> VenueRestore:
        return VenueRestore.RESTORED if venue is Venue.BINANCE else VenueRestore.UNREACHABLE

    def cover_early(self, venue: Venue, unresolved: tuple[WriteKey, ...]) -> None:
        del venue, unresolved

    def resolve(self, key: WriteKey) -> bool | None:
        self.resolved.append(key)
        return self.answer

    def cover(self, venue: Venue) -> bool:  # noqa: ARG002
        return self.covered

    def drawdown_b2(self) -> bool:
        return self.b2


def test_the_protect_phase_resolves_covers_and_runs_b2_before_any_listen(tmp_path: Path) -> None:
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=FakeClock())
    unclear = WriteKey("BINANCE", "USD_M", "BTCUSDT", own_id("cls", 1))
    elsewhere = WriteKey("BYBIT", "BYBIT_LINEAR", "BTCUSDT", own_id("cls", 2))
    journal.record(unclear, "r", WriteState.INTENT, action=WriteAction.PLACE)
    journal.record(elsewhere, "r", WriteState.FAULT, action=WriteAction.PLACE)
    for steps, message in (
        (Steps(resolve=None), "unresolved"),
        (Steps(cover=False), "uncovered"),
        (Steps(b2=False), "B2"),
    ):
        with pytest.raises(ProtectError, match=message):
            protect(journal, steps)
    steps = Steps(resolve=True)
    assert type(protect(journal, steps)) is Protected
    assert journal.unresolved() == (elsewhere,)  # an unreachable venue stays UNKNOWN
    assert journal.may_be_live(unclear)
    assert type(protect(journal, UnreachableVenues())) is Protected
    journal.close()


def test_a_stale_socket_is_replaced_a_foreign_entry_refused_and_modes_kept() -> None:
    directory = Path(tempfile.mkdtemp(prefix="si5-s-"))
    path = directory / "sbox.sock"
    path.write_bytes(b"not a socket")
    listener = Listener(
        "sbox.sock", str(path), handler=lambda _l: None, events=Events(), clock=CLOCK, mode=0o666
    )
    with pytest.raises(ServerError, match="foreign"):
        listener.start(protect(_empty_journal(), UnreachableVenues()))
    path.unlink()
    stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stale.bind(str(path))
    stale.close()
    listener = Listener(
        "sbox.sock", str(path), handler=lambda _l: None, events=Events(), clock=CLOCK, mode=0o666
    )
    listener.start(protect(_empty_journal(), UnreachableVenues()))
    assert oct(path.stat().st_mode & 0o777) == "0o666"
    listener.stop()
    assert not path.exists()


def _core_hello(key: ed25519.Ed25519PrivateKey, where: str, admitted: threading.Event) -> bool:
    """One PA-2 connection of core: True once its hello is admitted (no slot: closed at once)."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        try:
            client.connect(where)
            nonce = client.recv(peerauth.NONCE_BYTES)
            if len(nonce) != peerauth.NONCE_BYTES:
                return False
            client.sendall(peerauth.hello(key.private_bytes_raw(), nonce, where, "core"))
        except OSError:
            return False
        return admitted.wait(1)


def test_pa2_peers_trickling_their_hello_never_lock_core_out() -> None:
    """HANDSHAKE_SLOTS + 1 peers trickle a hello a byte every 0.1 s (an unpinned key): each slot
    is freed at one frame deadline, so core's hello is admitted within 3 deadlines, not 7 s on."""
    core, stranger = ed25519.Ed25519PrivateKey.generate(), ed25519.Ed25519PrivateKey.generate()
    public = core.public_key().public_bytes_raw().hex()
    table = peerauth.PinTable({"core": peerauth.Pin("trader-vps", public)}, 1)
    where = address()
    admitted = threading.Event()
    roles: list[str] = []

    def handler(lease: AcceptedConnection) -> None:
        roles.append(lease.role)
        admitted.set()

    listener = Listener(
        "sbox.sock", where, handler=handler, events=Events(), clock=CLOCK,
        peer_auth="key", pins=table,
    )  # fmt: skip
    listener.start(protect(_empty_journal(), UnreachableVenues()))
    done = threading.Event()
    lock = threading.Lock()
    nonces: list[bool] = []  # one entry per slow peer: it holds a slot (True) or was closed

    def trickle() -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            try:
                client.connect(where)
                nonce = client.recv(peerauth.NONCE_BYTES)
                with lock:
                    nonces.append(len(nonce) == peerauth.NONCE_BYTES)
                if len(nonce) != peerauth.NONCE_BYTES:
                    return
                for byte in peerauth.hello(stranger.private_bytes_raw(), nonce, where, "core"):
                    if done.wait(0.1):
                        return
                    client.send(bytes([byte]))
            except OSError:
                return

    threads = [threading.Thread(target=trickle) for _ in range(HANDSHAKE_SLOTS + 1)]
    deadline_s = socket_policy("sbox.sock").frame_deadline_ms / 1000
    try:
        for thread in threads:
            thread.start()
        assert wait_until(lambda: len(nonces) == HANDSHAKE_SLOTS + 1)
        assert sorted(nonces) == [False] + [True] * HANDSHAKE_SLOTS  # every slot is taken
        assert wait_until(lambda: _core_hello(core, where, admitted), timeout_s=3 * deadline_s)
    finally:
        done.set()
        for thread in threads:
            thread.join(5)
        listener.stop()
    assert roles == ["core"]


# --- sbox.sock ---------------------------------------------------------------------------------


@pytest.mark.parametrize("uid", [1000, 1004, 1131, 65534])
def test_unlisted_uids_are_closed_at_accept_and_recorded_once_with_a_count(
    uid: int, tmp_path: Path
) -> None:
    gate = make_gate(tmp_path)
    events = Events()
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    with listening("sbox.sock", watched, events) as (listener, target):
        for _ in range(2):
            with peer(uid, target, write_frame(reduce_close())):
                pass
        assert wait_until(lambda: listener.refusals._windows.get(uid, [0, 0])[1] == 2)
    assert watched.roles == []
    assert gate.dispatcher.sent == []
    assert events.rows == [
        (
            "SECURITY_EVENT",
            {"reason": "PEER_REFUSED_AT_ACCEPT", "socket": "sbox.sock", "uid": uid, "count": 2},
        )
    ]


def test_core_frames_are_served_one_after_another(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    first, second = reduce_close(own_id("cls", 1)), reduce_close(own_id("cls", 2))
    with listening("sbox.sock", watched, Events()) as (_, target):
        with peer(1001, target, write_frame(first) + write_frame(second)):
            assert wait_until(lambda: len(gate.dispatcher.sent) == 2)
        assert watched.done.acquire(timeout=10)
    assert watched.roles == ["core"]
    assert next(request.query for _, request, _, _ in gate.dispatcher.sent).startswith(
        "newClientOrderId=" + first.client_id
    )
    assert gate.journal.status(second.client_id, BOOT_A).kind.value == "SENT"


def read_reply(stream: socket.socket) -> dict[str, object]:
    def exact(count: int) -> bytes:
        data = b""
        while len(data) < count:
            part = stream.recv(count - len(data))
            assert part, "the gate closed before its reply"
            data += part
        return data

    outer = json.loads(exact(int.from_bytes(exact(4), "big")))
    assert (outer["v"], outer["verb"]) == (1, "gate.write")
    payload: dict[str, object] = outer["payload"]
    return payload


def test_core_reads_each_reply_frame_back_in_order(tmp_path: Path) -> None:
    """The child peers only send; here core's end of a socketpair-backed lease reads replies."""
    gate = make_gate(tmp_path)
    admission = Admission("sbox.sock", peer_auth="uid")
    core_end, gate_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    lease = admission._reserve(gate_end, admission.policy.peers[1001], os.getpid())
    assert lease.role == "core"
    first = dataclasses.replace(reduce_close(own_id("cls", 1)), request_id="R-FIRST")
    second = dataclasses.replace(limit_entry(), request_id="R-SECOND")
    served = threading.Thread(target=serve_gate(gate.pipeline, CLOCK), args=(lease,))
    served.start()
    core_end.settimeout(10)
    try:
        core_end.sendall(write_frame(first) + write_frame(second))
        replies = [read_reply(core_end) for _ in range(2)]
    finally:
        core_end.close()
        served.join(10)
        lease.close()
    assert not served.is_alive()
    assert [(reply["request_id"], reply["outcome"]) for reply in replies] == [
        ("R-FIRST", "SENT"),
        ("R-SECOND", "REFUSED"),
    ]
    assert replies[1]["refusal"] == {
        "code": "GUARD.LIVE_OFF",
        "kind": "RACE",
        "retry_after_ms": None,
    }
    assert len(gate.dispatcher.sent) == 1


def test_a_risk_increasing_frame_from_core_sends_zero_bytes(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    with listening("sbox.sock", watched, Events()) as (_, target):
        with peer(1001, target, write_frame(limit_entry())):
            pass
        assert watched.done.acquire(timeout=10)
    assert gate.dispatcher.sent == []


@pytest.mark.parametrize(
    "data",
    [
        (65_537).to_bytes(4, "big") + b"{",
        framed(b'{"payload":{},"v":1,"verb":"gate.write"}'),
        framed(b'{"payload":{},"v":1,"verb":"key.activate"}'),
    ],
)
def test_oversize_and_invalid_frames_close_without_dispatch(tmp_path: Path, data: bytes) -> None:
    gate = make_gate(tmp_path)
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    with (
        listening("sbox.sock", watched, Events()) as (listener, target),
        peer(1001, target, data),
    ):
        assert watched.done.acquire(timeout=10)
        assert wait_until(lambda: listener.connection_count == 0)
    assert gate.dispatcher.sent == []


def test_the_frame_deadline_closes_a_slow_frame(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    body = write_frame(reduce_close())
    with (
        listening("sbox.sock", watched, Events()) as (_, target),
        peer(1001, target, body[:2], later=((1.5, body[2:]),)),
    ):
        assert watched.done.acquire(timeout=10)
    assert gate.dispatcher.sent == []


def test_a_portal_peer_cannot_use_gate_write(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    with (
        listening("sbox.sock", watched, Events()) as (_, target),
        peer(1002, target, write_frame(reduce_close())),
    ):
        assert watched.done.acquire(timeout=10)
    assert watched.roles == ["portal"]
    assert gate.dispatcher.sent == []


def test_cores_seventh_connection_is_closed_at_accept_and_stop_releases_all(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    events = Events()
    watched = Watched(serve_gate(gate.pipeline, CLOCK))
    with listening("sbox.sock", watched, events) as (listener, target), ExitStack() as stack:
        for _ in range(7):
            stack.enter_context(peer(1001, target))
        assert wait_until(lambda: listener.connection_count == 6)
        assert wait_until(lambda: listener.refusals._windows.get(1001, [0, 0])[1] == 1)
        listener.stop()  # wakes and closes the six blocked connections
        assert listener.connection_count == 0
    row = {"reason": "PEER_REFUSED_AT_ACCEPT", "socket": "sbox.sock", "uid": 1001, "count": 1}
    assert ("SECURITY_EVENT", row) in events.rows


def test_security_events_are_one_row_per_uid_per_minute() -> None:
    clock = FakeClock()
    events = Events()
    refusals = AcceptRefusals("sbox.sock", events, clock)
    for _ in range(3):
        refusals.note(1004)
    refusals.flush()
    assert events.rows == []
    clock.advance(60_000_000_000)
    refusals.flush()
    refusals.note(1004)
    refusals.flush(force=True)
    assert [fields["count"] for _, fields in events.rows] == [3, 1]


# --- root.sock ---------------------------------------------------------------------------------


def generic(verb: str, payload: Mapping[str, object] | None = None) -> bytes:
    body = json.dumps(
        {"payload": dict(payload or {}), "v": 1, "verb": verb},
        sort_keys=True,
        separators=(",", ":"),
    )
    return framed(body.encode("ascii"))


def test_root_sock_serves_only_root_and_only_registered_verbs() -> None:
    calls: list[tuple[str, Mapping[str, object]]] = []

    def pair_list(payload: Mapping[str, object]) -> Mapping[str, object]:
        calls.append(("pair.list", payload))
        return {"pending": []}

    events = Events()
    watched = Watched(serve_root({"pair.list": pair_list}, CLOCK))
    with listening("root.sock", watched, events) as (listener, target):
        with peer(0, target, generic("pair.list", {"n": 1})):
            assert wait_until(lambda: len(calls) == 1)
        assert watched.done.acquire(timeout=10)
        assert wait_until(lambda: listener.connection_count == 0)
        with peer(0, target, generic("init")):
            assert watched.done.acquire(timeout=10)
        with peer(0, target, generic("gate.write")):
            assert watched.done.acquire(timeout=10)
        with peer(1001, target, generic("pair.list")):
            assert wait_until(lambda: listener.refusals._windows.get(1001, [0, 0])[1] == 1)
    assert calls == [("pair.list", {"n": 1})]
    assert watched.roles == ["root", "root", "root"]
    assert [row for row in events.rows if row[1]["uid"] == 1001]


def test_a_failing_handler_closes_only_its_connection_and_is_recorded() -> None:
    def failing(_lease: AcceptedConnection) -> None:
        raise RuntimeError("handler defect")

    events = Events()
    watched = Watched(failing)
    with listening("sbox.sock", watched, events) as (listener, target):
        with peer(1001, target):
            assert watched.done.acquire(timeout=10)
            assert wait_until(lambda: listener.connection_count == 0)
        with peer(1001, target):
            assert watched.done.acquire(timeout=10)  # the listener still accepts
    assert events.rows == [("HANDLER_FAILED", {"socket": "sbox.sock"})] * 2


def test_root_handlers_only_for_verbs_of_roots_row() -> None:
    with pytest.raises(ServerError, match="outside"):
        root_handlers({"gate.write": lambda payload: payload})
    assert set(root_handlers({"init": lambda payload: payload})) == {"init"}
