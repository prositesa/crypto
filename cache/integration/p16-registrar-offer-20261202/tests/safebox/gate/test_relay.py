"""stream.attach on sbox.sock: the one-way relay of the private streams to core (SI5, PC2-21).

The relay hub is tested directly. The connection tests use a kernel socket pair whose sbox end
is an admitted core lease of the pinned matrix (as test_server.py does) and act as core on the
other end: attach, pings, frames in order, gaps, idle close, and every other frame from core
closing the connection without reaching any venue session.
"""

import json
import os
import socket
import sys
import threading
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import FakeClock, ReducingGuard, make_gate, reduce_close
from tests.safebox.gate.loopback import CLOCK
from trader_safebox import wire
from trader_safebox.gate.admission import Admission
from trader_safebox.gate.conn import encode_answer
from trader_safebox.gate.relay import (
    STREAM_VERB,
    SUBSCRIPTION_PING_S,
    SUBSCRIPTION_QUEUE,
    Relay,
    serve_sbox,
)
from trader_safebox.wire import Venue

PEERS = Path(__file__).resolve().parents[3] / "src" / "trader_safebox" / "data" / "peers.toml"
SECOND_NS = 1_000_000_000
linux_only = pytest.mark.skipif(sys.platform != "linux", reason="Linux SO_PEERCRED prerequisite")


# --- the relay hub -------------------------------------------------------------------------------


def test_frames_reach_every_subscription_of_their_venue_in_order() -> None:
    relay = Relay()
    first, second = relay.attach(Venue.BYBIT), relay.attach(Venue.BYBIT)
    other = relay.attach(Venue.OKX)
    for index in range(3):
        relay.publish(Venue.BYBIT, f"f{index}")
    relay.publish(Venue.BYBIT, b"bytes are not frames")  # type: ignore[arg-type]
    assert first.drain() == ["f0", "f1", "f2"]
    assert second.drain() == ["f0", "f1", "f2"]
    assert other.drain() == []
    relay.detach(first)
    relay.publish(Venue.BYBIT, "f3")
    assert first.drain() == []
    assert relay.subscribers(Venue.BYBIT) == 1


def test_an_overflow_or_an_ended_session_becomes_exactly_one_gap() -> None:
    relay = Relay()
    subscription = relay.attach(Venue.KRAKEN)
    for index in range(SUBSCRIPTION_QUEUE + 5):
        relay.publish(Venue.KRAKEN, f"f{index}")
    relay.gap(Venue.KRAKEN)
    assert subscription.drain() == [None, "f1024", "f1025", "f1026", "f1027", "f1028", None]
    relay.gap(Venue.KRAKEN)
    relay.gap(Venue.KRAKEN)
    assert subscription.drain() == [None]


def test_the_subscription_ping_is_the_matrix_value() -> None:
    matrix = tomllib.loads(PEERS.read_text(encoding="utf-8"))
    assert matrix["sockets"]["sbox.sock"]["subscription_ping_s"] == SUBSCRIPTION_PING_S


# --- stream connections on sbox.sock -------------------------------------------------------------


@dataclass
class Core:
    sock: socket.socket
    relay: Relay
    clock: FakeClock
    thread: threading.Thread

    def send(self, verb: str, payload: dict[str, object]) -> None:
        self.sock.sendall(encode_answer(verb, payload))

    def raw(self, data: bytes) -> None:
        self.sock.sendall(len(data).to_bytes(4, "big") + data)

    def _exact(self, count: int) -> bytes:
        data = b""
        while len(data) < count:
            chunk = self.sock.recv(count - len(data))
            if not chunk:
                raise EOFError
            data += chunk
        return data

    def read(self) -> dict[str, object]:
        length = int.from_bytes(self._exact(4), "big")
        value = json.loads(self._exact(length))
        assert isinstance(value, dict)
        return value

    def payload(self, *, skip_pings: bool = True) -> dict[str, object]:
        while True:
            frame = self.read()
            assert frame["v"] == 1
            assert frame["verb"] == STREAM_VERB
            payload = frame["payload"]
            assert isinstance(payload, dict)
            if not (skip_pings and set(payload) == {"ping"}):
                return payload

    def closed(self) -> bool:
        try:
            while True:
                self.read()
        except (EOFError, ConnectionError):
            return True
        except TimeoutError:
            return False


@pytest.fixture
def core(tmp_path: Path) -> Iterator[Core]:
    clock = FakeClock()
    relay = Relay()
    gate = make_gate(tmp_path / "journal", clock=clock, guard=ReducingGuard())
    admission = Admission("sbox.sock", peer_auth="uid")
    sbox_end, core_end = socket.socketpair()
    lease = admission._reserve(sbox_end, admission.policy.peers[1001], os.getpid())
    handler = serve_sbox(gate.pipeline, relay, clock)
    thread = threading.Thread(target=handler, args=(lease,), daemon=True)
    thread.start()
    core_end.settimeout(5)
    yield Core(core_end, relay, clock, thread)
    core_end.close()
    thread.join(5)


def wait_until(check: object, timeout_s: float = 5.0) -> bool:
    deadline = CLOCK.monotonic_ns() + int(timeout_s * 1e9)
    pause = threading.Event()
    while not (callable(check) and check()):
        if CLOCK.monotonic_ns() > deadline:
            return False
        pause.wait(0.01)
    return True


@linux_only
def test_core_attaches_and_receives_each_frame_in_order_then_a_gap(core: Core) -> None:
    core.send(STREAM_VERB, {"venue": "BYBIT"})
    assert core.payload() == {"attached": "BYBIT"}
    assert wait_until(lambda: core.relay.subscribers(Venue.BYBIT) == 1)
    core.relay.publish(Venue.BYBIT, '{"topic":"order"}')
    core.relay.publish(Venue.BYBIT, '{"topic":"wallet"}')
    core.relay.gap(Venue.BYBIT)
    assert core.payload() == {"frame": '{"topic":"order"}', "seq": 1, "venue": "BYBIT"}
    assert core.payload() == {"frame": '{"topic":"wallet"}', "seq": 2, "venue": "BYBIT"}
    assert core.payload() == {"gap": "BYBIT", "seq": 3}
    core.send(STREAM_VERB, {"venue": "OKX"})
    assert core.payload() == {"attached": "OKX"}
    core.relay.publish(Venue.OKX, "o1")
    assert core.payload() == {"frame": "o1", "seq": 1, "venue": "OKX"}


@linux_only
def test_a_connection_carrying_only_pings_stays_open_for_20_minutes(core: Core) -> None:
    core.send(STREAM_VERB, {"venue": "KRAKEN"})
    assert core.payload() == {"attached": "KRAKEN"}
    for _ in range(20):
        core.clock.advance(60 * SECOND_NS)
        core.send(STREAM_VERB, {"venue": "KRAKEN"})
        assert core.payload() == {"pong": "KRAKEN"}
    core.relay.publish(Venue.KRAKEN, "after twenty minutes")
    assert core.payload() == {"frame": "after twenty minutes", "seq": 1, "venue": "KRAKEN"}


@linux_only
def test_sbox_pings_a_quiet_subscription(core: Core) -> None:
    core.send(STREAM_VERB, {"venue": "OKX"})
    assert core.payload() == {"attached": "OKX"}
    core.clock.advance(SUBSCRIPTION_PING_S * SECOND_NS)
    assert core.payload(skip_pings=False) == {"ping": 1}


@linux_only
def test_a_silent_connection_is_closed_after_the_idle_limit(core: Core) -> None:
    core.send(STREAM_VERB, {"venue": "OKX"})
    assert core.payload() == {"attached": "OKX"}
    core.clock.advance(301 * SECOND_NS)
    assert core.closed()
    assert wait_until(lambda: core.relay.subscribers(Venue.OKX) == 0)


@linux_only
@pytest.mark.parametrize(
    "payload",
    [{"venue": "BYBIT", "op": "order"}, {"venue": "NOWHERE"}, {"frame": "x"}, {"venue": 1}],
)
def test_any_other_frame_from_core_closes_and_reaches_no_venue(
    core: Core, payload: dict[str, object]
) -> None:
    core.send(STREAM_VERB, {"venue": "BYBIT"})
    assert core.payload() == {"attached": "BYBIT"}
    core.send(STREAM_VERB, payload)
    assert core.closed()
    assert wait_until(lambda: core.relay.subscribers(Venue.BYBIT) == 0)


@linux_only
def test_a_gate_write_frame_on_a_stream_connection_closes_it(core: Core) -> None:
    core.send(STREAM_VERB, {"venue": "BYBIT"})
    assert core.payload() == {"attached": "BYBIT"}
    core.raw(b'{"payload":' + wire.encode(reduce_close()) + b',"v":1,"verb":"gate.write"}')
    assert core.closed()


@linux_only
def test_a_frame_over_the_reply_cap_becomes_a_gap(core: Core) -> None:
    core.send(STREAM_VERB, {"venue": "BINANCE"})
    assert core.payload() == {"attached": "BINANCE"}
    core.relay.publish(Venue.BINANCE, '"' * 40_000)  # escaped, it is over 65,536 bytes
    core.relay.publish(Venue.BINANCE, "small")
    assert core.payload() == {"gap": "BINANCE", "seq": 1}
    assert core.payload() == {"frame": "small", "seq": 2, "venue": "BINANCE"}


@linux_only
def test_gate_write_is_still_served_and_a_stream_frame_there_closes(core: Core) -> None:
    core.raw(b'{"payload":' + wire.encode(reduce_close()) + b',"v":1,"verb":"gate.write"}')
    reply = core.read()
    assert reply["verb"] == "gate.write"
    payload = reply["payload"]
    assert isinstance(payload, dict)
    assert payload["outcome"] == "SENT"
    core.send(STREAM_VERB, {"venue": "BYBIT"})
    assert core.closed()
    assert core.relay.subscribers(Venue.BYBIT) == 0


@linux_only
def test_a_verb_this_build_does_not_serve_closes_with_no_answer(core: Core) -> None:
    core.send("status", {})
    assert core.closed()
