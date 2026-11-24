"""The gate's TLS client on loopback: egress, origins, phases, single use, caps (SI5).

Every connection here is a real TCP and TLS connection to a loopback fake whose certificate is
checked against the allow-listed host name (loopback.py); nothing reaches a real network.
"""

import ast
import re
import socket
import ssl
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import FakeClock
from tests.safebox.gate.loopback import CLOCK, LOOPBACK, Certs, HttpsFake, json_answer, make_certs
from trader_safebox.gate.http import (
    EGRESS_PATH,
    ConnectError,
    Connection,
    ConnectionUsedError,
    Connector,
    EgressError,
    Origins,
    egress,
    parse_egress,
    rehearsal_origins,
)
from trader_safebox.gate.server import Delivered, Undelivered
from trader_safebox.sign import SignedRequest
from trader_safebox.wire import FaultPhase, Venue

HOST = "fapi.binance.com"
PACKAGE = Path(__file__).resolve().parents[3] / "src" / "trader_safebox"
# The trailing boundary is test_si5c_system.HOST_TEXT's: "turn.completed" or "charter.core" is a
# dotted event/frame name, not the host "turn.com" or "charter.co".
_HOST_LITERAL = re.compile(
    r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|co)(?![A-Za-z0-9_-])", re.ASCII
)


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("si5-certs"))


@pytest.fixture
def fake(certs: Certs) -> Iterator[HttpsFake]:
    server = HttpsFake(certs, lambda _seen: json_answer({"ok": True}))
    yield server
    server.stop()


def connector(certs: Certs, port: int, host: str = HOST) -> Connector:
    return Connector(
        context=certs.client(),
        origins=rehearsal_origins({host: (LOOPBACK, port)}),
        clock=FakeClock(),
    )


def signed(host: str = HOST, *, method: str = "POST", body: bytes = b"a=1") -> SignedRequest:
    headers = (("Content-Type", "application/x-www-form-urlencoded"),)
    return SignedRequest(method, host, "/fapi/v1/order", "", body, headers)


def wait_until(check: Callable[[], bool], timeout_s: float = 5.0) -> bool:
    deadline = CLOCK.monotonic_ns() + int(timeout_s * 1e9)
    pause = threading.Event()
    while not check():
        if CLOCK.monotonic_ns() > deadline:
            return False
        pause.wait(0.01)
    return True


# --- egress and origins -----------------------------------------------------------------------


def test_the_egress_table_has_every_venue_on_443_and_refuses_the_named_hosts() -> None:
    table = egress()
    assert set(table.hosts) == set(Venue)
    assert table.allowed(Venue.BINANCE, HOST)
    assert not table.allowed(Venue.BYBIT, HOST)
    assert "api.kraken.com" in table.refused
    assert table.venue_of("api.kraken.com") is None
    assert table.venue_of("stream.bybit.com") is Venue.BYBIT


def test_an_egress_table_with_another_port_or_a_missing_venue_is_refused() -> None:
    text = EGRESS_PATH.read_text(encoding="utf-8")
    with pytest.raises(EgressError):
        parse_egress(text.replace("port = 443", "port = 8443", 1).encode("utf-8"))
    without_kraken = text.split("[venues.KRAKEN]")[0] + "[mail]\nhosts = []\n"
    with pytest.raises(EgressError):
        parse_egress(without_kraken.encode("utf-8"))
    for broken in (
        text.replace("[venues.OKX]", "[venues.NOWHERE]"),
        text.replace('{ host = "www.okx.com", port = 443', '{ host = "www.okx.com"'),
        text.replace('refused_hosts = ["api.kraken.com"', 'refused_hosts = ["futures.kraken.com"'),
        "format = 2",
    ):
        with pytest.raises(EgressError):
            parse_egress(broken.encode("utf-8"))
    with pytest.raises(EgressError):
        parse_egress(b"")


def test_rehearsal_origins_are_loopback_and_allow_listed_only() -> None:
    assert Origins().address(HOST) == (HOST, 443)
    assert rehearsal_origins({HOST: (LOOPBACK, 4443)}).address(HOST) == (LOOPBACK, 4443)
    assert rehearsal_origins({HOST: ("::1", 4443)}).address("dapi.binance.com") == (
        "dapi.binance.com",
        443,
    )
    for refused in (
        {HOST: ("10.0.0.1", 443)},
        {HOST: ("fapi.binance.com", 443)},
        {"api.kraken.com": (LOOPBACK, 443)},
        {"evil.example.com": (LOOPBACK, 443)},
        {HOST: (LOOPBACK, 0)},
    ):
        with pytest.raises(EgressError):
            rehearsal_origins(refused)


def test_every_host_literal_of_the_safe_box_is_in_the_egress_table() -> None:
    table = egress()
    known = set(table.refused) | {host for names in table.hosts.values() for host in names}
    known.add("smtp.gmail.com")  # egress.toml [mail]
    found: dict[str, str] = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_bytes(), filename=str(path))
        prose = {
            id(node.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in prose
            ):
                for literal in _HOST_LITERAL.findall(node.value):
                    found.setdefault(literal, path.name)
    assert {host: name for host, name in found.items() if host not in known} == {}
    assert {"fstream.binance.com", "stream.bybit.com", "ws.okx.com"} <= set(found)


# --- connect -----------------------------------------------------------------------------------


def test_a_host_outside_the_allow_list_is_never_connected(certs: Certs, fake: HttpsFake) -> None:
    opener = connector(certs, fake.port)
    with pytest.raises(ConnectError):
        opener.open(Venue.BINANCE, "api.kraken.com")
    with pytest.raises(ConnectError):
        opener.open(Venue.BYBIT, HOST)
    with pytest.raises(ConnectError):
        opener.open(Venue.BINANCE, "evil.example.com")
    assert fake.connections == 0


def test_a_refused_tcp_connect_or_an_untrusted_certificate_is_the_connect_phase(
    certs: Certs, fake: HttpsFake
) -> None:
    closed = socket.socket()
    closed.bind((LOOPBACK, 0))
    port = closed.getsockname()[1]
    closed.close()
    with pytest.raises(ConnectError):
        connector(certs, port).open(Venue.BINANCE, HOST)
    untrusted = Connector(
        context=ssl.create_default_context(),
        origins=rehearsal_origins({HOST: (LOOPBACK, fake.port)}),
        clock=FakeClock(),
    )
    with pytest.raises(ConnectError):
        untrusted.open(Venue.BINANCE, HOST)
    assert fake.requests() == []


def test_a_context_without_certificate_or_host_name_checks_is_refused(certs: Certs) -> None:
    unchecked = certs.client()
    unchecked.check_hostname = False
    origins = rehearsal_origins({HOST: (LOOPBACK, 1)})
    with pytest.raises(EgressError):
        Connector(context=unchecked, origins=origins, clock=FakeClock())
    blind = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    blind.check_hostname = False
    blind.verify_mode = ssl.CERT_NONE
    with pytest.raises(EgressError):
        Connector(context=blind, origins=origins, clock=FakeClock())


# --- one exchange --------------------------------------------------------------------------------


def test_one_exchange_delivers_the_answer_and_closes_the_connection(
    certs: Certs, fake: HttpsFake
) -> None:
    connection = connector(certs, fake.port).open(Venue.BINANCE, HOST)
    assert not connection.stale()
    result = connection.exchange(signed(), timeout_s=5, body_cap=1024)
    assert isinstance(result, Delivered)
    assert result.status == 200
    assert result.body == b'{"ok": true}'
    assert result.headers["content-type"] == "application/json"
    (seen,) = fake.requests()
    assert (seen.method, seen.path, seen.body) == ("POST", "/fapi/v1/order", b"a=1")
    assert seen.header("Host") == HOST
    assert seen.header("Connection") == "close"
    assert seen.header("Content-Length") == "3"
    assert connection.carried
    assert connection.stale()


def test_a_connection_carries_one_request_only(certs: Certs, fake: HttpsFake) -> None:
    connection = connector(certs, fake.port).open(Venue.BINANCE, HOST)
    connection.exchange(signed(), timeout_s=5, body_cap=1024)
    with pytest.raises(ConnectionUsedError):
        connection.exchange(signed(), timeout_s=5, body_cap=1024)
    assert len(fake.requests()) == 1
    assert fake.connections == 1


def test_a_request_for_another_host_is_not_written(certs: Certs, fake: HttpsFake) -> None:
    connection = connector(certs, fake.port).open(Venue.BINANCE, HOST)
    result = connection.exchange(signed("dapi.binance.com"), timeout_s=5, body_cap=1024)
    assert result == Undelivered(FaultPhase.CONNECT)
    assert fake.requests() == []


def test_no_answer_is_a_read_fault_and_nothing_is_retried(certs: Certs, fake: HttpsFake) -> None:
    fake.no_answer = True
    connection = connector(certs, fake.port).open(Venue.BINANCE, HOST)
    result = connection.exchange(signed(), timeout_s=5, body_cap=1024)
    assert result == Undelivered(FaultPhase.READ)
    assert len(fake.requests()) == 1
    assert fake.connections == 1


def test_a_body_over_the_cap_is_a_read_fault(certs: Certs) -> None:
    server = HttpsFake(certs, lambda _seen: (200, [], b"x" * 2_049))
    try:
        connection = connector(certs, server.port).open(Venue.BINANCE, HOST)
        result = connection.exchange(signed(), timeout_s=5, body_cap=2_048)
        assert result == Undelivered(FaultPhase.READ)
        exact = connector(certs, server.port).open(Venue.BINANCE, HOST)
        assert isinstance(exact.exchange(signed(), timeout_s=5, body_cap=2_049), Delivered)
    finally:
        server.stop()


def test_a_held_answer_is_a_read_fault_at_the_timeout(certs: Certs, fake: HttpsFake) -> None:
    fake.hang.set()
    connection = connector(certs, fake.port).open(Venue.BINANCE, HOST)
    started = CLOCK.monotonic_ns()
    result = connection.exchange(signed(), timeout_s=0.3, body_cap=1024)
    assert result == Undelivered(FaultPhase.READ)
    assert CLOCK.monotonic_ns() - started < 3_000_000_000
    assert len(fake.requests()) == 1


def test_a_write_on_a_dead_connection_is_a_write_fault(certs: Certs, fake: HttpsFake) -> None:
    connection = connector(certs, fake.port).open(Venue.BINANCE, HOST)
    connection.close()
    result = connection.exchange(signed(), timeout_s=1, body_cap=1024)
    assert result == Undelivered(FaultPhase.WRITE)
    assert fake.requests() == []


def test_a_connection_the_peer_closed_is_stale(certs: Certs) -> None:
    context = certs.server()
    listener = socket.socket()
    listener.bind((LOOPBACK, 0))
    listener.listen(1)
    done = threading.Event()

    def accept_then_close() -> None:
        raw, _ = listener.accept()
        with context.wrap_socket(raw, server_side=True) as tls:
            done.wait(5)
            tls.close()

    thread = threading.Thread(target=accept_then_close, daemon=True)
    thread.start()
    try:
        connection = connector(certs, listener.getsockname()[1]).open(Venue.BINANCE, HOST)
        assert isinstance(connection, Connection)
        assert not connection.stale()
        done.set()
        thread.join(5)
        assert wait_until(connection.stale)
        connection.close()
    finally:
        listener.close()
