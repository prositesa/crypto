"""SI5's system tests: the peer matrix on real sockets and kernel uids, the 2,000-connection
flood, kill -9 at each gate.write step, the static host-literal test, the CANCEL_TERMINAL loop
and the Kraken 1015 hold against loopback fakes, the per-host cap of PROTECT (M09) and the
bench's perf assertion (si-design task SI5 Tests and Perf; PC2-01, PC2-04, PC2-12; QR2-10)."""

import ast
import os
import resource
import signal
import socket
import subprocess
import sys
import threading
import tomllib
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from urllib.parse import urlencode

import pytest
from scripts.linux_gate import ROUTER_ONLY_REASON, on_router_target

from tests.safebox.gate.fakes import (
    BOOT_A,
    BOOT_B,
    Events,
    FakeClock,
    known_clocks,
    make_gate,
    own_id,
    write_request,
)
from tests.safebox.gate.loopback import (
    LOOPBACK,
    Certs,
    HttpsFake,
    Seen,
    StaticKeys,
    VenueClock,
    binance_key,
    binance_model,
    fake_binance,
    json_answer,
    kraken_key,
    make_certs,
)
from tests.safebox.gate.test_server import Watched, peer, wait_until
from tests.safebox.gate.wirepeer import lease_for, request_frame
from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate import bench
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.journal import Journal, StatusKind, WriteAction, WriteKey, WriteState
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.relay import Relay, VerbHandler, serve_sbox
from trader_safebox.gate.rootsock import serve_root, serve_table
from trader_safebox.gate.senders import (
    GateDispatcher,
    Nonces,
    SenderPool,
    SignedReader,
    read_pool,
    write_pool,
)
from trader_safebox.gate.server import (
    GateWrite,
    Listener,
    NoView,
    OrderFacts,
    RiskIncreasingRefused,
    UnreachableVenues,
    protect,
)
from trader_safebox.gate.stops import LatchGuard, Stops, UnstableLatch
from trader_safebox.gate.timeprobe import TimeProbe
from trader_safebox.gate.verbs import GateRead, Halt, VenueStop
from trader_safebox.gate.web import Devices, WebActs, serve_web
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import SystemClock
from trader_safebox.wire import GateEffect, GateOutcomeKind, NotReadyReason, Venue

LINUX = pytest.mark.skipif(sys.platform != "linux", reason="Linux sockets, uids and /proc")
# si-design PLAN 4.4 "Latency targets on the router": judged on the router only (readme-answers
# 2026-10-29 "Tests on the router itself, never emulated" and 2026-10-31 "SafeBox gate latency
# target p99 raised to 5 ms"). Only a router run carries the marker; the Docker gate approves this
# skip for scripts/linux_gate.py ROUTER_ONLY_TESTS alone, and a router run approves no skip.
ROUTER_ONLY = pytest.mark.skipif(not on_router_target(os.environ), reason=ROUTER_ONLY_REASON)
CLOCK = SystemClock()
COOKIE = "flood-test-device-cookie-0001"
ROOT = Path(__file__).resolve().parents[3]
FIXTURE_UIDS = (0, 1000, 1001, 1002, 1003, 1004, 1005, 1006, 1007, 1012, 1120, 1131, 1226, 65534)


def address() -> str:
    return "\0si5-peer-" + uuid.uuid4().hex  # the uid fixture's target form


def empty_journal(directory: Path) -> Journal:
    directory.mkdir(parents=True, exist_ok=True)
    return Journal(directory, boot_id=BOOT_A, clock=FakeClock())


# --- the peer matrix ------------------------------------------------------------------------


def _null_handler(name: str) -> Callable[..., object]:
    if name == "root.sock":
        return serve_root({}, CLOCK)
    if name in {"attest.sock", "sbgk.sock"}:
        return serve_table(name, {}, CLOCK)
    return lambda _lease: None


def _refused(listener: Listener, uid: int) -> Callable[[], bool]:
    return lambda: uid in listener.refusals._windows


@LINUX
@pytest.mark.parametrize("name", ["sbox.sock", "root.sock", "attest.sock", "sbgk.sock", "web.sock"])
def test_the_peer_matrix_on_real_sockets_and_kernel_uids(name: str, tmp_path: Path) -> None:
    policy = socket_policy(name)
    listed = {uid: peer_row.role for uid, peer_row in policy.peers.items()}
    watched = Watched(_null_handler(name))  # type: ignore[arg-type]
    events = Events()
    target = address()
    listener = Listener(name, target, handler=watched, events=events, clock=CLOCK)
    listener.start(protect(empty_journal(tmp_path / "j"), UnreachableVenues()))
    try:
        for uid in FIXTURE_UIDS:
            before = len(watched.roles)
            with peer(uid, target, b"\x00"):
                if uid in listed:
                    assert watched.done.acquire(timeout=10), (name, uid)
                    assert watched.roles[before:] == [listed[uid]]
                else:
                    assert wait_until(_refused(listener, uid))
            assert len(watched.roles) == before + (uid in listed), (name, uid)
    finally:
        listener.stop()
    refused = {row[1]["uid"] for row in events.rows if row[0] == "SECURITY_EVENT"}
    assert refused == {uid for uid in FIXTURE_UIDS if uid not in listed}  # read nothing, closed


# --- the flood ------------------------------------------------------------------------------


@LINUX
def test_halt_and_venue_stop_work_while_2000_connections_arrive(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    stops = Stops(ledger, clock)
    gate = make_gate(
        tmp_path / "j",
        clock=clock,
        guard=LatchGuard(RiskIncreasingRefused(), stops, UnstableLatch(None, clock)),
    )
    verbs: dict[str, VerbHandler] = {"halt": Halt(stops), "venue.stop": VenueStop(stops)}
    sbox_at, web_at = address(), address()
    served = Watched(serve_sbox(gate.pipeline, Relay(), CLOCK, verbs))
    sbox_listener = Listener(
        "sbox.sock", sbox_at, handler=served, events=ledger, clock=CLOCK,
    )  # fmt: skip
    devices = Devices(tmp_path / "sbox.db")
    devices.add(COOKIE, "iphone", clock.now_utc_ns())
    acts = WebActs(stops, UnstableLatch(None, clock), pass_freeze=lambda: None)
    web_listener = Listener(
        "web.sock", web_at, handler=serve_web(acts.handlers(), devices, ledger, CLOCK),
        events=ledger, clock=CLOCK,
    )  # fmt: skip
    proof = protect(empty_journal(tmp_path / "e"), UnreachableVenues())
    sbox_listener.start(proof)
    web_listener.start(proof)
    pool = SenderPool("flood", threads=12, per_host=3, reserved=2)
    holders: list[socket.socket] = []
    try:
        # Core holds its whole quota of 6 connections, each streaming a partial frame.
        for _ in range(6):
            core_end, gate_end = socket.socketpair()
            policy = sbox_listener._admission.policy.peers[1001]
            lease = sbox_listener._admission._reserve(gate_end, policy, os.getpid())
            sbox_listener._spawn(lease)
            core_end.sendall(b"\x00\x00")
            holders.append(core_end)
        threads_before = threading.active_count()
        fds_before = len(list(Path("/proc/self/fd").iterdir()))
        rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        stop_flood = threading.Event()
        peaks = {"connections": 0, "threads": 0}

        def flood() -> None:
            for _ in range(2_000):
                client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    client.connect(sbox_at)
                    client.sendall(b"\x00\x00\x00\x10")
                except OSError:
                    pass
                finally:
                    client.close()
                peaks["connections"] = max(peaks["connections"], sbox_listener.connection_count)
                peaks["threads"] = max(peaks["threads"], threading.active_count())
            stop_flood.set()

        flooder = threading.Thread(target=flood)
        flooder.start()
        halt_frame = request_frame("halt", {})
        stop_frame = request_frame("venue.stop", {"args": {"v": "OKX"}, "cookie": COOKIE})
        web_halt = request_frame("halt", {"args": {}, "cookie": COOKIE})
        with peer(1002, sbox_at, halt_frame), peer(1012, web_at, stop_frame + web_halt):
            assert wait_until(lambda: len(ledger.rows(LedgerKind.HALT)) == 2, 20)
        backstop = pool.run("fapi.binance.com", protect=True, work=lambda: "left")
        assert backstop == "left"  # a backstop write still leaves during the flood
        flooder.join(120)
        assert stop_flood.is_set()
        assert peaks["connections"] <= 12  # sbox.sock's total quota
        assert peaks["threads"] <= threads_before + 16
        assert len(list(Path("/proc/self/fd").iterdir())) <= fds_before + 16
        rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        assert rss_after - rss_before < 64 * 1024  # KiB: bounded, nothing kept per connection
        actors = sorted(str(fields["actor"]) for _, fields in ledger.rows(LedgerKind.HALT))
        assert actors == ["HUMAN", "HUMAN_SAFEBOX"]
        assert stops.switch(Venue.OKX).value == "STOPPED"
        # Not one flood connection was ever served: only core's six and the portal's halt.
        assert sorted(served.roles) == ["core"] * 6 + ["portal"]
        assert sbox_listener.refusals._windows[os.getuid()][1] > 0  # recorded at accept
    finally:
        for holder in holders:
            holder.close()
        pool.stop()
        sbox_listener.stop()
        web_listener.stop()
        devices.close()
        ledger.close()


# --- kill -9 at each step -------------------------------------------------------------------


@LINUX
@pytest.mark.parametrize(
    ("step", "same_boot", "other_boot"),
    [
        ("before_row", StatusKind.NEVER_SENT, StatusKind.UNKNOWN),
        ("intent", StatusKind.UNKNOWN, StatusKind.UNKNOWN),
        ("hold", StatusKind.UNKNOWN, StatusKind.UNKNOWN),
        ("in_send", StatusKind.UNKNOWN, StatusKind.UNKNOWN),
        ("answered", StatusKind.UNKNOWN, StatusKind.UNKNOWN),
        ("closed", StatusKind.SENT, StatusKind.SENT),
    ],
)
def test_kill_9_at_each_step_then_write_status_gives_the_right_class(
    tmp_path: Path, step: str, same_boot: StatusKind, other_boot: StatusKind
) -> None:
    cid = own_id("cls", 7)
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            str(Path(__file__).with_name("killchild.py")),
            str(tmp_path),
            step,
            cid,
        ],
        stdout=subprocess.PIPE,
        cwd=ROOT,
    )
    assert child.stdout is not None
    try:
        assert child.stdout.readline() == b"READY\n"
        os.kill(child.pid, signal.SIGKILL)
        child.wait(10)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(10)
        child.stdout.close()
    assert child.returncode == -signal.SIGKILL
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=CLOCK)  # sbox starts after the kill
    assert journal.status(cid, BOOT_A).kind is same_boot
    assert journal.status(cid, BOOT_B).kind is other_boot
    journal.close()


# --- the static host-literal test -----------------------------------------------------------


def _hosts_in_egress() -> set[str]:
    data = tomllib.loads((ROOT / "src/trader_safebox/data/egress.toml").read_text("utf-8"))
    found: set[str] = set()

    def walk(value: object) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str) and "." in value:
            found.add(value)

    walk(data)
    for venue in Venue:
        table = venues.table(venue)
        for segment in table.segments.values():
            found |= set(segment.hosts)
    return found


HOST_TEXT = __import__("re").compile(
    r"(?<![A-Za-z0-9_.-])(?:[a-z0-9-]+\.)+(?:com|io|net|org|co|xyz|exchange|ai)(?![A-Za-z0-9_-])"
)


def _runtime_string_literals(tree: ast.AST) -> list[str]:
    documentation = {
        node.body[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
        and isinstance(node.body[0].value.value, str)
    }
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node not in documentation
    ]


def test_host_literal_scan_distinguishes_documentation_from_executable_strings() -> None:
    tree = ast.parse('''
"""Reference https://module-doc.example.com."""
ACTIVE = "blocked.example.net"
class Client:
    """Reference https://class-doc.example.com."""
    ENDPOINT = "api.example.io"
    async def send(self, host="default.example.org"):
        """Reference https://method-doc.example.com."""
        return "runtime.example.exchange"
''')
    found = {host for text in _runtime_string_literals(tree) for host in HOST_TEXT.findall(text)}
    assert found == {
        "blocked.example.net",
        "api.example.io",
        "default.example.org",
        "runtime.example.exchange",
    }


def test_every_host_literal_of_the_safe_box_is_inside_the_allow_list() -> None:
    allowed = _hosts_in_egress()
    foreign: list[tuple[str, str]] = []
    for path in sorted((ROOT / "src/trader_safebox").rglob("*.py")):
        tree = ast.parse(path.read_text("utf-8"))
        literals = _runtime_string_literals(tree)
        foreign.extend(
            (path.name, host)
            for text in literals
            for host in HOST_TEXT.findall(text)
            if host not in allowed
        )
    assert foreign == []
    assert {"fapi.binance.com", "futures.kraken.com", "ws.okx.com"} <= allowed


# --- CANCEL_TERMINAL against FakeBinance ----------------------------------------------------


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("si5c-certs"))


class Terminal:
    def __init__(self) -> None:
        self.facts: dict[str, OrderFacts] = {}

    def order(self, key: WriteKey) -> OrderFacts | None:
        return self.facts.get(key.client_id)


class Reducing:
    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        del request, canonical
        return GateEffect.RISK_REDUCING, None


def numbered(number: int) -> str:
    tail = "".join("0123456789ABCDEFGHJKMNPQRSTVWXYZ"[(number >> (5 * i)) % 32] for i in range(26))
    return "cls" + "L01" + tail[::-1]


def test_1000_terminal_deletes_send_zero_bytes_and_b1_still_places(
    tmp_path: Path, certs: Certs
) -> None:
    clock = VenueClock(utc_ns=1_790_000_000_000_000_000)
    venue = fake_binance(clock)
    venue.seed_position("fapi", "BTCUSDT", "0.002", entry_price="60000")
    model = binance_model(venue)
    statuses: list[int] = []

    def answer(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        found = model(seen)
        statuses.append(found[0])
        return found

    server = HttpsFake(certs, answer)
    server.delay_s = 0.005  # the injected 5 ms round trip
    pool = write_pool()
    origins = rehearsal_origins(
        dict.fromkeys(("fapi.binance.com", "dapi.binance.com"), (LOOPBACK, server.port))
    )
    dispatcher = GateDispatcher(
        keys=StaticKeys({Venue.BINANCE: binance_key()}),
        opener=Connector(context=certs.client(), origins=origins, clock=clock),
        spares=None,
        pool=pool,
        nonces=Nonces(),
    )
    view = Terminal()
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)
    weights = WeightBook()
    pipeline = GateWrite(
        journal=journal, clocks=known_clocks(clock, offset_ms=0), weights=weights,
        rates=RateBook(), guard=Reducing(), dispatcher=dispatcher, view=view, events=Events(),
        clock=clock,
    )  # fmt: skip
    try:
        for number in range(1_000):
            cid = numbered(number)
            segment, symbol, row = (
                ("USD_M", "BTCUSDT", "BN-UM-ORDER-CANCEL") if number % 2
                else ("COIN_M", "BTCUSD_PERP", "BN-CM-ORDER-CANCEL")
            )  # fmt: skip
            journal.record(
                WriteKey("BINANCE", segment, symbol, cid),
                "p",
                WriteState.SENT,
                action=WriteAction.PLACE,
            )
            view.facts[cid] = OrderFacts("FILLED", risk_increasing_entry=False)
            delete = write_request(
                row, {"symbol": symbol, "origClientOrderId": cid}, client_id=cid, segment=segment
            )
            outcome = pipeline.handle(delete, role="core")
            assert outcome.refusal is not None
            assert outcome.refusal.code is GuardCode.CANCEL_TERMINAL
        assert server.requests() == []  # zero bytes for every refusal
        now_ms = clock.monotonic_ns() // 1_000_000
        assert weights._use(Venue.BINANCE, now_ms).used <= 1_890
        gps = own_id("gps", 1)
        stop = venues.build(
            Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW",
            {
                "algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL",
                "type": "STOP_MARKET", "triggerPrice": "50000", "workingType": "MARK_PRICE",
                "priceProtect": "FALSE", "closePosition": "true", "clientAlgoId": gps,
            },
            minter=venues.Minter.GUARD,
        )  # fmt: skip
        basis = clock.now_utc_ns() // 1_000_000
        placed = dispatcher.send(Venue.BINANCE, stop, sign_basis_ms=basis, protect=True)
        assert getattr(placed, "status", None) == 200, placed  # B1 still places gps
        assert [seen.path for seen in server.requests()] == ["/fapi/v1/algoOrder"]
        assert 429 not in statuses  # no 429 was seen
        # After an injected 429, core's weight-0 reduce-only close still leaves.
        weights.note_response(
            Venue.BINANCE, status=429, headers={"retry-after": "30"}, now_ms=now_ms
        )
        close_id = own_id("cls", 9)
        close = write_request(
            "BN-UM-ORDER-NEW",
            {
                "symbol": "BTCUSDT", "side": "SELL", "type": "MARKET", "quantity": "0.001",
                "reduceOnly": "true", "newClientOrderId": close_id,
                "selfTradePreventionMode": "EXPIRE_MAKER",
            },
            client_id=close_id,
        )  # fmt: skip
        outcome = pipeline.handle(close, role="core")
        assert outcome.outcome is GateOutcomeKind.SENT, outcome
    finally:
        pool.stop()
        server.stop()
        journal.close()


# --- Kraken during a 900 s Cloudflare 1015 on the keyless read --------------------------------


def kraken_model(
    seen_paths: list[str],
) -> Callable[[Seen], tuple[int, list[tuple[str, str]], bytes]]:
    def answer(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        seen_paths.append(seen.path)
        if seen.path.startswith("/derivatives/api/v3/tickers"):
            return 403, [("Content-Type", "text/html")], b"<html>error code: 1015</html>"
        if seen.path == "/derivatives/api/v3/sendorder":
            return json_answer({"result": "success", "sendStatus": {"status": "placed"}})
        return json_answer({"result": "success", "accounts": {}})

    return answer


def kraken_canonical(params: Mapping[str, str], row: str = "KR-W1") -> venues.CanonicalRequest:
    return venues.CanonicalRequest(
        method="POST",
        host="futures.kraken.com",
        path="/derivatives/api/v3/sendorder",
        query="",
        body=urlencode(sorted(params.items())).encode(),
        nonsecret_headers=(("Content-Type", "application/x-www-form-urlencoded"),),
        row_id=row,
        segment="KRAKEN_PF",
        kind=venues.Kind.WRITE,
        pool="KRAKEN",
        weight=10,
    )


def kraken_build(
    venue: Venue, segment: str, endpoint_id: str, params: Mapping[str, str], *, minter: object
) -> venues.CanonicalRequest:
    del venue, segment, minter
    return kraken_canonical(params, endpoint_id)


def test_kraken_reducing_requests_are_signed_at_once_during_a_1015(  # noqa: PLR0915
    tmp_path: Path, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(venues, "build", kraken_build)
    paths: list[str] = []
    server = HttpsFake(certs, kraken_model(paths))
    server.delay_s = 0.05
    clock = SystemClock()
    origins = rehearsal_origins({"futures.kraken.com": (LOOPBACK, server.port)})
    connector = Connector(context=certs.client(), origins=origins, clock=clock)
    reads, writes = read_pool(), write_pool()
    weights = WeightBook()
    events = Events()
    probe = TimeProbe(
        opener=connector,
        pool=reads,
        weights=weights,
        events=events,
        clock=clock,
    )
    clocks = ExchangeClocks(clock, probe)
    probe.attach(clocks)
    keys = StaticKeys({Venue.KRAKEN: kraken_key()})
    dispatcher = GateDispatcher(
        keys=keys, opener=connector, spares=None, pool=writes, nonces=Nonces()
    )
    journal = Journal(tmp_path, boot_id=BOOT_A, clock=clock)

    def gate(guard: object) -> GateWrite:
        return GateWrite(
            journal=journal, clocks=clocks, weights=weights, rates=RateBook(), guard=guard,  # type: ignore[arg-type]
            dispatcher=dispatcher, view=NoView(), events=events, clock=clock,
        )  # fmt: skip

    try:
        close_id = own_id("cls", 3)
        close = write_request(
            "KR-W1",
            {"orderType": "mkt", "symbol": "PF_XBTUSD", "side": "sell", "size": "1",
             "cliOrdId": close_id, "reduceOnly": "true"},
            client_id=close_id, venue=Venue.KRAKEN, segment="KRAKEN_PF",
        )  # fmt: skip
        started = CLOCK.monotonic_ns()
        outcome = gate(RiskIncreasingRefused()).handle(close, role="core")
        assert outcome.outcome is GateOutcomeKind.SENT, outcome
        assert CLOCK.monotonic_ns() - started < 1_500_000_000  # no 2,000 ms hold
        probed = wait_until(lambda: any(p.startswith("/derivatives/api/v3/tickers") for p in paths))
        assert probed  # the keyless read was tried and met the 1015
        assert wait_until(lambda: clocks._venues[Venue.KRAKEN].quiet_until_ns is not None)
        stp = kraken_canonical(
            {"orderType": "stp", "symbol": "PF_XBTUSD", "side": "sell", "size": "1",
             "cliOrdId": own_id("gps", 2), "stopPrice": "50000", "triggerSignal": "mark",
             "reduceOnly": "true"}
        )  # fmt: skip  # B1's stp (role gps, minted by sbox's guard)
        started = CLOCK.monotonic_ns()
        placed = dispatcher.send(
            Venue.KRAKEN, stp, sign_basis_ms=clocks.sign_basis_ms(Venue.KRAKEN), protect=True
        )
        assert getattr(placed, "status", None) == 200
        assert CLOCK.monotonic_ns() - started < 1_500_000_000
        reader = SignedReader(keys=keys, opener=connector, pool=reads, nonces=Nonces())
        accounts = GateRead(
            clocks=clocks, weights=weights, reader=reader, events=events, clock=clock
        )
        peer_end, lease = lease_for("sbox.sock", "core")
        read = {
            "request_id": "A1", "venue": "KRAKEN", "segment": "KRAKEN_PF",
            "path": "/derivatives/api/v3/accounts", "params": {},
        }  # fmt: skip
        answer = accounts(lease, read)
        assert answer is not None
        assert answer["outcome"] == "SENT", answer
        lease.close()
        peer_end.close()
        entry_id = own_id("ent", 4)
        entry = write_request(
            "KR-W1",
            {"orderType": "lmt", "symbol": "PF_XBTUSD", "side": "buy", "size": "1",
             "cliOrdId": entry_id, "limitPrice": "50000"},
            client_id=entry_id, venue=Venue.KRAKEN, segment="KRAKEN_PF",
        )  # fmt: skip
        increasing = gate(_Increasing()).handle(entry, role="core")
        assert increasing.outcome is GateOutcomeKind.NOT_READY
        assert increasing.not_ready is NotReadyReason.CLOCK
        assert "/derivatives/api/v3/sendorder" in paths
        assert paths.count("/derivatives/api/v3/sendorder") == 2  # the close and the stp only
    finally:
        reads.stop()
        writes.stop()
        server.stop()
        journal.close()


class _Increasing:
    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        del request, canonical
        return GateEffect.RISK_INCREASING, None


# --- M09: the per-host cap applies to PROTECT too ----------------------------------------------


def test_protect_writes_obey_the_per_host_cap_and_go_first() -> None:
    """M09 decided from si-design 4.4 "at most 3 in flight per write host, 2 reserved for the
    PROTECT queue": the cap is per write host for every write; PROTECT's reservation is two of
    the twelve threads and the first place in the queue, never a fourth connection to a host."""
    pool = SenderPool("m09", threads=12, per_host=3, reserved=2)
    release = threading.Event()
    running: list[str] = []
    lock = threading.Lock()
    peak = [0]

    def job(tag: str) -> Callable[[], str]:
        def work() -> str:
            with lock:
                running.append(tag)
                peak[0] = max(peak[0], pool.in_flight("fapi.binance.com"))
            release.wait(10)
            return tag

        return work

    threads = [
        threading.Thread(
            target=pool.run,
            args=("fapi.binance.com",),
            kwargs={"protect": True, "work": job(f"p{i}")},
        )
        for i in range(4)
    ]
    for thread in threads:
        thread.start()
    assert wait_until(lambda: len(running) == 3)
    threading.Event().wait(0.2)  # a window for a fourth PROTECT start that must not happen
    assert len(running) == 3
    assert pool.in_flight("fapi.binance.com") == 3
    release.set()
    for thread in threads:
        thread.join(5)
    assert sorted(running) == ["p0", "p1", "p2", "p3"]
    assert peak[0] <= 3
    pool.stop()


# --- the perf assertion -----------------------------------------------------------------------


@ROUTER_ONLY
@LINUX
def test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999() -> None:
    """The plan's entry point in its own process (as sbox runs: its own heap and threads,
    switch interval 0.001), never inside the test runner's process. The p99 limit is 5 ms
    (readme-answers 2026-10-31 SI5 p99 5 ms (user)); p99.9 follows the measured
    bench.P999_MS limit (TIME-CALIBRATION-ALL-PHASES-20261127). The node retains its old name."""
    done = subprocess.run(
        [sys.executable, "-I", "-m", "trader_safebox.gate.bench"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=600,
        check=False,
    )
    sys.stdout.write(done.stdout)
    words = dict(item.split("=", 1) for item in done.stdout.split() if "=" in item)
    assert int(words["documents"]) >= 3, done.stdout  # 1 Hz markPrice and both reloads
    assert float(words["p99_ms"]) <= bench.P99_MS, done.stdout
    assert float(words["p999_ms"]) <= bench.P999_MS, done.stdout
    assert done.returncode == 0, done.stdout + done.stderr
