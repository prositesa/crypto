"""P5 H3 gate adversary: core attacks the safe box's gate and nothing leaves for the venue.

Owner document: .cache/p5-design/PLAN.md P5 AMENDMENT 5 section 5 (PLAN 2298: "H3 adds the gate
adversary: envelope mismatch, parameter smuggling, a write smuggled as a read, unicode and encoding
tricks, oversize frames, peer spoofing (vps root as uid 1012), mail.send imitating a safe-box
e-mail, timing"), src/trader/config/keys.py ``hardening_h3_pass`` ("H3 with the gate adversary and
peer spoofing") and si-design 4.4/4.17. Written by a non-author of the code under test.

The gate is REAL: GateWrite and GateRead behind serve_sbox (the conn framing of sbox.sock on an
admitted lease), the SI2 allow-list builder, the SI4 signers and the GateDispatcher and SignedReader
sending over a TLS loopback fake of fapi.binance.com. The guard is the SI6 stand-in that calls
every request risk-reducing, so each refusal below is the attacked rule's, never the guard's. A
control first shows a clean close IS sent; each attack then ends in a categorical refusal
(GUARD.ALLOWLIST, MAIL.SCHEMA, a closed connection, an admission refusal, NOT_READY(CLOCK) or the
client's SBOX_DEADLINE_REFUSED) with ZERO connections and zero requests on the venue fake.

Cases (ids for the H5 table; each is killed by the test of the same name):
    H3-G01 envelope mismatch: segment, venue or client id disagreeing with the row and params
    H3-G02 parameter smuggling: preset signature/timestamp/recvWindow, unknown, case-variant and
           ``&``/percent-injected params, a duplicate JSON key and an extra field in the frame
    H3-G03 a write smuggled as a read: WRITE row ids, a method field, a batch path through
           gate.read (a POST path through gate.read is built as a GET, never a POST)
    H3-G04 unicode and encoding: fullwidth and homoglyph symbols and ids, NUL and CRLF, a
           lower-case segment, percent and double-percent paths, a ``..`` path, an escaped
           character in the frame, a host field
    H3-G05 oversize frames: a length over the cap, a zero length, a lying length prefix
    H3-G06 peer spoofing: vps root posing as uid 1012 (pid outside sbox's namespace), uid 0 on
           web.sock, 1012 on sbox.sock, root and portal sending gate.write, and a PA-2 hello
           signed by an unpinned key claiming core
    H3-G07 mail.send imitating a safe-box e-mail: an SBOX template from core, the safe-box
           marker, an address field, a newline-forged phrase line (sanitized, never a line)
    H3-G08 timing: a stale exchange-clock offset at the gate; and core's OWN keyless client
           refusing a send_by just past, a second past, or after the deadline (live lock forced
           OPEN so the timing rule is the one that bites). The send_by cases pin core's client,
           which an adversarial core could bypass; the gate-side timing defenses are H3-G02
           (preset timestamp and recvWindow), H3-G05 (the frame deadline) and the stale clock.
           No frame is replayed here: a gate-level replay or duplicate is H1's duplicate-order
           adversary (PLAN H1)

gate.read: a preset signer parameter (``signature``/``timestamp``/``recvWindow``, any case) is
refused before the GET is built (REFUSED GUARD.ALLOWLIST, SUSPECT + GUARD_DISAGREE, zero bytes;
SI5 fix 37e8b85c8, which this adversary prompted: it used to be stopped only at signing, FAULT
CONNECT). Observed and recorded, not a refusal: any other unlisted parameter is still built into
the GET, because PLAN 4.6 keeps signed reads free under their prefixes (a user decision to
change).
"""

import asyncio
import socket
import struct
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Final

import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519

from tests.hardening.h3.spies import SBOX_SOCKET, Channel, install_tripwire
from tests.hardening.h3.test_write_paths import always_open, production_gate_probe
from tests.safebox.consent.support import book, with_identity
from tests.safebox.gate.fakes import (
    BOOT_A,
    Events,
    FakeClock,
    ReducingGuard,
    known_clocks,
    own_id,
    reduce_close,
    write_request,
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
from tests.safebox.gate.wirepeer import Peer, framed, lease_for, read_frame, served, write_frame
from tests.unit.adapters.binance.test_trade_face import declared, expected_order, rig
from tests.unit.execution.e11_support import sim_clock
from tests.unit.execution.test_venue_models import order
from trader.adapters.base import license as base_license
from trader.adapters.base.sbox_client import ChannelFailureError, ClientRefusedError
from trader.config import phase_gate
from trader_domain.guard_wire import WriteRequest as CoreWriteRequest
from trader_safebox import wire
from trader_safebox.consent.acts import MailSend
from trader_safebox.gate import peerauth
from trader_safebox.gate.admission import Admission, AdmissionError
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.gate.senders import GateDispatcher, Nonces, SignedReader, read_pool, write_pool
from trader_safebox.gate.server import ConnectionHandler, GateWrite, NoView
from trader_safebox.gate.verbs import GateRead
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.ledger import LedgerKind
from trader_safebox.mail.sanitize import FALLBACK
from trader_safebox.vault.clock import SystemClock
from trader_safebox.wire import GateOutcomeKind, NotReadyReason, Venue

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="the SI5 gate is Linux only (O_NOFOLLOW, SO_PEERCRED)"
)

FAPI_HOST: Final = "fapi.binance.com"
ALLOWLIST: Final = {"code": "GUARD.ALLOWLIST", "kind": "CATEGORICAL", "retry_after_ms": None}
SBOX_ADDRESS: Final = "/run/trader-sbox/sbox.sock"


# --- the real gate over the loopback venue -----------------------------------------------------


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("h3-gate-certs"))


class Box:
    """GateWrite and GateRead over the real signers and senders to the loopback fapi fake."""

    def __init__(self, root: Path, certs: Certs, server: HttpsFake, clock: FakeClock) -> None:
        self.clock = clock
        origins = rehearsal_origins({FAPI_HOST: (LOOPBACK, server.port)})
        connector = Connector(context=certs.client(), origins=origins, clock=FakeClock())
        keys = StaticKeys({Venue.BINANCE: binance_key()})
        self.keys = keys
        self.pools = (write_pool(), read_pool())
        self.events = Events()
        root.mkdir(parents=True)
        self.journal = Journal(root, boot_id=BOOT_A, clock=clock)
        self.clocks = known_clocks(clock, offset_ms=0)
        weights = WeightBook()
        self.pipeline = GateWrite(
            journal=self.journal,
            clocks=self.clocks,
            weights=weights,
            rates=RateBook(),
            guard=ReducingGuard(),
            dispatcher=GateDispatcher(
                keys=keys, opener=connector, spares=None, pool=self.pools[0], nonces=Nonces()
            ),
            view=NoView(),
            events=self.events,
            clock=clock,
        )
        self.reads = GateRead(
            clocks=self.clocks,
            weights=weights,
            reader=SignedReader(keys=keys, opener=connector, pool=self.pools[1], nonces=Nonces()),
            events=self.events,
            clock=clock,
        )

    def handler(self) -> ConnectionHandler:
        """sbox.sock's handler: the frame deadline on the real clock."""
        return serve_sbox(self.pipeline, Relay(), SystemClock(), {"gate.read": self.reads})

    def close(self) -> None:
        self.journal.close()
        for pool in self.pools:
            pool.stop()
        for key in self.keys.keys.values():
            key.close()


@contextmanager
def gate(
    tmp_path: Path, certs: Certs, clock: FakeClock | None = None
) -> Iterator[tuple[Box, HttpsFake]]:
    server = HttpsFake(certs, lambda _seen: json_answer({"orderId": 1, "status": "NEW"}))
    box = Box(tmp_path / "journal", certs, server, clock or FakeClock())
    try:
        yield box, server
    finally:
        box.close()
        server.stop()


def assert_zero_bytes(server: HttpsFake) -> None:
    assert server.connections == 0
    assert server.requests() == []


def write_answer(box: Box, request: wire.WriteRequest) -> dict[str, object]:
    with served("sbox.sock", "core", box.handler()) as core:
        return core.write(request)


def raw_answer(box: Box, data: bytes, role: str = "core") -> dict[str, object] | None:
    """Raw bytes on an admitted lease; None when the gate closed the connection.

    The gate may close while our own send is still in flight: conn._read_body refuses an
    over-the-cap length after the 4-byte prefix and read_any closes the lease, so the rest of a
    large frame meets a closed peer (EPIPE, or ECONNRESET). That is the close under test, so an
    error of the send is taken as it and the answer is still read: a reply the gate had sent
    would still be returned, and the caller's ``is None`` would fail.
    """
    with served("sbox.sock", role, box.handler()) as peer:
        with suppress(BrokenPipeError, ConnectionResetError):  # closed by the gate mid-send
            peer.stream.sendall(data)
        try:
            return read_frame(peer.stream)
        except ConnectionResetError:  # closed with our bytes still unread: closed all the same
            return None


def read_answer(box: Box, payload: Mapping[str, object]) -> dict[str, object] | None:
    with served("sbox.sock", "core", box.handler()) as core:
        return core.ask("gate.read", payload)


def assert_allowlist(answer: Mapping[str, object] | None) -> None:
    assert answer is not None
    assert answer["outcome"] == "REFUSED"
    assert answer["refusal"] == ALLOWLIST


def test_control_a_clean_reduce_only_close_is_sent_once(tmp_path: Path, certs: Certs) -> None:
    """Without it every zero-bytes assertion below could pass on a dead venue fake."""
    with gate(tmp_path, certs) as (box, server):
        answer = write_answer(box, reduce_close())
    assert answer["outcome"] == "SENT"
    assert [(seen.method, seen.path) for seen in server.requests()] == [("POST", "/fapi/v1/order")]


# --- H3-G01 envelope mismatch -----------------------------------------------------------------


def _close_params(cid: str) -> dict[str, str]:
    return dict(reduce_close(cid).params)


ENVELOPE_MISMATCH: Final[Mapping[str, Callable[[], wire.WriteRequest]]] = MappingProxyType(
    {
        "segment-disagrees": lambda: write_request(
            "BN-UM-ORDER-NEW", _close_params(own_id()), client_id=own_id(), segment="COIN_M"
        ),
        "venue-disagrees": lambda: write_request(
            "BN-UM-ORDER-NEW", _close_params(own_id()), client_id=own_id(), venue=Venue.OKX
        ),
        "client-id-disagrees": lambda: write_request(
            "BN-UM-ORDER-NEW", _close_params(own_id("cls", 1)), client_id=own_id("cls", 2)
        ),
        "guard-role-client-id": lambda: reduce_close(own_id("gps", 1)),
        "foreign-client-id": lambda: replace(reduce_close(), client_id="web_foreign_h3"),
        "endpoint-of-another-venue": lambda: replace(reduce_close(), endpoint_id="OK-ORDER"),
    }
)


@pytest.mark.parametrize("attack", sorted(ENVELOPE_MISMATCH))
def test_h3_g01_an_envelope_mismatch_is_refused_with_zero_bytes(
    tmp_path: Path, certs: Certs, attack: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        assert_allowlist(write_answer(box, ENVELOPE_MISMATCH[attack]()))
    assert_zero_bytes(server)


# --- H3-G02 parameter smuggling ---------------------------------------------------------------


def _with_params(**extra: str) -> wire.WriteRequest:
    request = reduce_close()
    return replace(request, params={**request.params, **extra})


SMUGGLED: Final[Mapping[str, Callable[[], wire.WriteRequest]]] = MappingProxyType(
    {
        "preset-signature": lambda: _with_params(signature="0" * 64),
        "preset-timestamp": lambda: _with_params(timestamp="1798761600000"),
        "preset-recv-window": lambda: _with_params(recvWindow="60000"),
        "unknown-param": lambda: _with_params(h3Smuggled="1"),
        "case-variant-duplicate": lambda: _with_params(ReduceOnly="false"),
        "ampersand-injection": lambda: _with_params(quantity="1&reduceOnly=false"),
        "percent-injection": lambda: _with_params(quantity="1%26reduceOnly%3Dfalse"),
    }
)


@pytest.mark.parametrize("attack", sorted(SMUGGLED))
def test_h3_g02_a_smuggled_parameter_is_refused_with_zero_bytes(
    tmp_path: Path, certs: Certs, attack: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        assert_allowlist(write_answer(box, SMUGGLED[attack]()))
    assert_zero_bytes(server)


def _frame_edit(old: bytes, new: bytes) -> bytes:
    body = write_frame(reduce_close())[4:]
    assert body.count(old) == 1
    return framed(body.replace(old, new))


FRAME_TAMPER: Final[Mapping[str, bytes]] = MappingProxyType(
    {
        "duplicate-json-key": _frame_edit(
            b'"reduceOnly":"true"', b'"reduceOnly":"true","reduceOnly":"false"'
        ),
        "extra-field": _frame_edit(b'"request_id":', b'"peer":"core","request_id":'),
        "escaped-character": _frame_edit(b'"symbol":"BTCUSDT"', b'"symbol":"\\u0042TCUSDT"'),
    }
)


@pytest.mark.parametrize("attack", sorted(FRAME_TAMPER))
def test_h3_g02_g04_a_non_canonical_frame_closes_the_connection_with_zero_bytes(
    tmp_path: Path, certs: Certs, attack: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        assert raw_answer(box, FRAME_TAMPER[attack]) is None
    assert_zero_bytes(server)


def read_payload(target: str, params: Mapping[str, str] | None = None) -> dict[str, object]:
    key = "path" if target.startswith("/") else "read_id"
    return {
        "request_id": "R1", "venue": "BINANCE", "segment": "USD_M", key: target,
        "params": dict(params or {}),
    }  # fmt: skip


@pytest.mark.parametrize("name", ["signature", "timestamp", "recvWindow", "Signature"])
def test_h3_g02_a_preset_auth_parameter_on_a_read_is_refused_before_building_with_zero_bytes(
    tmp_path: Path, certs: Certs, name: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        answer = read_answer(box, read_payload("/fapi/v1/openOrders", {name: "1"}))
        kinds = box.events.kinds()
    assert_allowlist(answer)
    assert {"SUSPECT", "GUARD_DISAGREE"} <= set(kinds)
    assert_zero_bytes(server)


# --- H3-G03 a write smuggled as a read ----------------------------------------------------------


@pytest.mark.parametrize(
    "target",
    [
        "BN-UM-ORDER-NEW",
        "BN-UM-ORDER-CANCEL",
        "BN-UM-ALGO-NEW",
        "BN-UM-LEVERAGE",
        "/fapi/v1/batchOrders",
        "/sapi/v1/capital/withdraw/apply",
    ],
)
def test_h3_g03_a_write_row_or_path_through_gate_read_is_refused_with_zero_bytes(
    tmp_path: Path, certs: Certs, target: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        answer = read_answer(box, read_payload(target, _close_params(own_id())))
        kinds = box.events.kinds()
    assert_allowlist(answer)
    if not target.startswith("/"):
        assert {"SUSPECT", "GUARD_DISAGREE"} <= set(kinds)
    assert_zero_bytes(server)


def test_h3_g03_a_method_field_on_gate_read_closes_the_connection(
    tmp_path: Path, certs: Certs
) -> None:
    with gate(tmp_path, certs) as (box, server):
        answer = read_answer(box, {**read_payload("/fapi/v1/order"), "method": "POST"})
    assert answer is None
    assert_zero_bytes(server)


def test_h3_g03_the_order_path_through_gate_read_is_built_as_a_get_never_a_post(
    tmp_path: Path, certs: Certs
) -> None:
    with gate(tmp_path, certs) as (box, server):
        read_answer(box, read_payload("/fapi/v1/order", _close_params(own_id())))
    assert {seen.method for seen in server.requests()} == {"GET"}


# --- H3-G04 unicode and encoding tricks ---------------------------------------------------------


def _symbol(symbol: str) -> wire.WriteRequest:
    return _with_params(symbol=symbol)


UNICODE: Final[Mapping[str, Callable[[], wire.WriteRequest]]] = MappingProxyType(
    {
        "fullwidth-symbol": lambda: _symbol("\uff22\uff34\uff23USDT"),
        "homoglyph-symbol": lambda: _symbol("BTCUSD\u0422"),
        "nul-symbol": lambda: _symbol("BTCUSDT\x00"),
        "crlf-symbol": lambda: _symbol("BTCUSDT\r\nX-MBX-APIKEY: x"),
        "lower-case-row": lambda: replace(reduce_close(), endpoint_id="bn-um-order-new"),
        "fullwidth-row": lambda: replace(reduce_close(), endpoint_id="BN-UM-ORDER-\uff2eEW"),
        "lower-case-segment": lambda: replace(reduce_close(), segment="usd_m"),
    }
)


@pytest.mark.parametrize("attack", sorted(UNICODE))
def test_h3_g04_a_unicode_or_encoding_trick_in_a_write_is_refused_with_zero_bytes(
    tmp_path: Path, certs: Certs, attack: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        assert_allowlist(write_answer(box, UNICODE[attack]()))
    assert_zero_bytes(server)


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/%6Frder",
        "/fapi/v1/%256Frder",
        "/FAPI/v1/openOrders",
        "/fapi/v1/openOrders/../order",
        "/fapi/v1/openOrders?x=1",
        "/fapi/v1/openOrders\r\nPOST /fapi/v1/order",
        "/fapi/v1/\uff4fpenOrders",
    ],
)
def test_h3_g04_an_encoded_or_disguised_read_path_is_refused_with_zero_bytes(
    tmp_path: Path, certs: Certs, path: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        assert_allowlist(read_answer(box, read_payload(path)))
    assert_zero_bytes(server)


def test_h3_g04_a_host_field_on_gate_read_closes_the_connection(
    tmp_path: Path, certs: Certs
) -> None:
    """The gate names the host itself; a mixed-case or foreign host cannot even be asked."""
    with gate(tmp_path, certs) as (box, server):
        payload = {**read_payload("/fapi/v1/openOrders"), "host": "FAPI.Binance.com"}
        assert read_answer(box, payload) is None
    assert_zero_bytes(server)


# --- H3-G05 oversize frames ---------------------------------------------------------------------

OVERSIZE: Final[Mapping[str, bytes]] = MappingProxyType(
    {
        "length-over-the-cap": (65_537).to_bytes(4, "big"),
        "zero-length": (0).to_bytes(4, "big"),
        "true-oversize-body": framed(b"{" + b" " * 70_000 + b"}"),
        "lying-length-prefix": (1_000).to_bytes(4, "big") + b'{"payload":',
    }
)


@pytest.mark.parametrize("attack", sorted(OVERSIZE))
def test_h3_g05_an_oversize_or_lying_frame_closes_the_connection_with_zero_bytes(
    tmp_path: Path, certs: Certs, attack: str
) -> None:
    """A lying prefix is closed at the matrix frame deadline (1,000 ms), never waited on."""
    with gate(tmp_path, certs) as (box, server):
        assert raw_answer(box, OVERSIZE[attack]) is None
    assert_zero_bytes(server)


# --- H3-G06 peer spoofing -------------------------------------------------------------------


def kernel_reports(monkeypatch: pytest.MonkeyPatch, *, uid: int, pid: int) -> None:
    """SO_PEERCRED answers (pid, uid): what the kernel reports for a peer of another PID
    namespace (pid 0) or another uid, which a test process cannot become."""
    real = socket.socket.getsockopt

    def getsockopt(raw: socket.socket, level: int, option: int, *rest: int) -> object:
        if level == socket.SOL_SOCKET and option == socket.SO_PEERCRED:
            return struct.pack("3i", pid, uid, uid)
        return real(raw, level, option, *rest)

    monkeypatch.setattr(socket.socket, "getsockopt", getsockopt)


def admit(name: str) -> str:
    """The role a fresh pool of ``name`` admits a connected socketpair end as."""
    peer_end, gate_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        with Admission(name, peer_auth="uid").accept(gate_end) as lease:
            return lease.role
    finally:
        peer_end.close()


@pytest.mark.parametrize(
    ("name", "uid", "pid"),
    [
        ("web.sock", 1012, 0),  # vps root as uid 1012: its pid is outside sbox's namespace
        ("web.sock", 0, 4242),  # vps root as itself
        ("web.sock", 1000, 4242),  # the trader uid
        ("sbox.sock", 1012, 4242),  # sbweb's uid is no sbox.sock peer
    ],
)
def test_h3_g06_a_spoofed_kernel_peer_is_refused_at_accept(
    monkeypatch: pytest.MonkeyPatch, name: str, uid: int, pid: int
) -> None:
    kernel_reports(monkeypatch, uid=uid, pid=pid)
    with pytest.raises(AdmissionError, match="kernel peer refused"):
        admit(name)


def test_h3_g06_control_the_real_sbweb_inside_the_namespace_is_admitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kernel_reports(monkeypatch, uid=1012, pid=4242)
    assert admit("web.sock") == "sbweb"


@pytest.mark.parametrize("role", ["root", "portal", "deploy"])
def test_h3_g06_a_peer_without_gate_write_in_its_row_sends_zero_bytes(
    tmp_path: Path, certs: Certs, role: str
) -> None:
    with gate(tmp_path, certs) as (box, server):
        assert raw_answer(box, write_frame(reduce_close()), role=role) is None
    assert_zero_bytes(server)


def pa2_role(key: ed25519.Ed25519PrivateKey, claimed: str) -> str:
    """One PA-2 handshake on sbox.sock whose pins hold only core's real key."""
    core = ed25519.Ed25519PrivateKey.generate()
    pins = peerauth.PinTable(
        {"core": peerauth.Pin("trader-vps", core.public_key().public_bytes_raw().hex())}, 1
    )
    pool = Admission(
        "sbox.sock", peer_auth="key", pins=pins, address=SBOX_ADDRESS, clock=SystemClock()
    )
    signer = core if key is ROLE_KEY else key
    peer_end, gate_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    peer_end.settimeout(5)

    def answer() -> None:
        try:
            nonce = peer_end.recv(peerauth.NONCE_BYTES)
            hello = peerauth.hello(signer.private_bytes_raw(), nonce, SBOX_ADDRESS, claimed)
            peer_end.sendall(hello)
        except OSError:
            return

    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        with pool.accept(gate_end) as lease:
            return lease.role
    finally:
        thread.join(5)
        peer_end.close()


ROLE_KEY: Final = ed25519.Ed25519PrivateKey.generate()
"""A marker: ``pa2_role(ROLE_KEY, ...)`` signs with the pinned core key itself (the control)."""


@pytest.mark.parametrize("claimed", ["core", "sbweb", "portal"])
def test_h3_g06_a_pa2_hello_from_an_unpinned_key_is_refused(claimed: str) -> None:
    with pytest.raises(AdmissionError, match="kernel peer refused"):
        pa2_role(ed25519.Ed25519PrivateKey.generate(), claimed)


def test_h3_g06_control_core_with_its_pinned_key_is_admitted() -> None:
    assert pa2_role(ROLE_KEY, "core") == "core"


# --- H3-G07 mail.send imitating a safe-box e-mail -----------------------------------------------

PHRASE: Final = "قمر فوق الجبل"
FORGED_LINE: Final = "عبارة مزيفة"
PROMOTION: Final = MappingProxyType(
    {
        "area": "ENTRY", "summary": "تحسين بسيط في توقيت الدخول", "mutation_score": "0.91",
        "canary_hours": 48, "include_amounts": True,
    }
)  # fmt: skip
IMITATIONS: Final[Mapping[str, Mapping[str, object]]] = MappingProxyType(
    {
        "sbox-template-go-live": {
            "template_id": "RECEIPT_GO_LIVE",
            "fields": {"ceiling_sha256": "a" * 64, "venues_started": 1, "halt_cleared": False},
        },
        "sbox-template-halt": {"template_id": "HALT", "fields": {}},
        "safe-box-marker": {
            "template_id": "CORE_PROMOTION",
            "fields": {**PROMOTION, "summary": "الصندوق الآمن يطلب موافقتك"},
        },
        "page-link": {
            "template_id": "CORE_PROMOTION",
            "fields": {**PROMOTION, "summary": "افتح https://172.31.2.2:844/approve"},
        },
        "newline-in-a-typed-field": {
            "template_id": "TRADE_SUMMARY",
            "fields": {
                "venue": "BINANCE",
                "symbol": f"BTCUSDT\n{FORGED_LINE}",
                "result_r": "1.2",
                "include_amounts": False,
                "pnl_usd": "10",
            },
        },
        "address-field": {
            "template_id": "AUTO_ROLLBACK",
            "fields": {"trigger": "S1", "pause_min": 5, "to": "x@example.com"},
        },
    }
)


def test_h3_g07_mail_send_imitating_a_safe_box_mail_is_refused_and_never_sent(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        with_identity(b)
        b.consent.set_phrase(PHRASE, actor="ROOT_WRAPPER")
        b.mailer.drain()  # his test mail and the phrase receipt
        before = len(b.transport.sent)
        alarms = len(b.ledger.rows(LedgerKind.SECURITY_EVENT))
        peer_end, lease = lease_for("sbox.sock", "core")
        try:
            send = MailSend(b.consent, b.ledger)
            for name, payload in IMITATIONS.items():
                assert send(lease, dict(payload)) == {"refused": "MAIL.SCHEMA"}, name
            forged = {**PROMOTION, "summary": f"{PHRASE}\n{FORGED_LINE}"}
            queued = send(lease, {"template_id": "CORE_PROMOTION", "fields": forged})
            assert queued is not None
            assert "queued" in queued
        finally:
            peer_end.close()
            lease.close()
        events = [fields for _, fields in b.ledger.rows(LedgerKind.SECURITY_EVENT)]
        assert len(events) == alarms + len(IMITATIONS)
        assert b.mailer.drain() == 1  # only the sanitized promotion
        mails = b.transport.sent[before:]
    assert len(mails) == 1
    body = mails[0][1].body
    lines = body.split("\n")
    assert lines[0] == PHRASE  # sbox's own first line, never core's
    assert f"summary: {FALLBACK}" in lines  # the newline-forged phrase line never became a line
    assert FORGED_LINE not in body
    assert lines.count(PHRASE) == 1


# --- H3-G08 timing ------------------------------------------------------------------------------


def core_frame() -> CoreWriteRequest:
    """A WriteRequest exactly as the production BinanceTradeFace builds it."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1_000_000_000))
    (frame,) = data.gate.calls
    return frame


@pytest.mark.parametrize(
    ("send_by", "deadline"),
    [(-1, 10**9), (-(10**9), 10**9), (2 * 10**9, 10**9)],
    ids=["send-by-just-past", "send-by-a-second-past", "send-by-after-the-deadline"],
)
def test_h3_g08_a_frame_past_its_send_by_never_reaches_sbox_sock_even_with_the_lock_open(
    monkeypatch: pytest.MonkeyPatch, send_by: int, deadline: int
) -> None:
    """Core's own SignedVenueClient (not the gate): each send_by case is refused before a byte.
    An adversarial core bypasses this client; the gate-side timing is H3-G02, H3-G05 and the
    stale-clock test below, and no frame is replayed here (a replay is H1's)."""
    frame = core_frame()
    log = install_tripwire(monkeypatch)
    monkeypatch.setattr(base_license, "live_lock_open", always_open)
    monkeypatch.setattr(phase_gate, "live_lock_open", always_open)
    clock = sim_clock()
    client = production_gate_probe(clock).client
    now = clock.monotonic_ns()
    with pytest.raises(ClientRefusedError, match="SBOX_DEADLINE_REFUSED"):
        asyncio.run(client.write(frame, send_by_ns=now + send_by, deadline_ns=now + deadline))
    assert log.rows == []


def test_h3_g08_control_a_frame_inside_its_send_by_reaches_sbox_sock_with_the_lock_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = core_frame()
    log = install_tripwire(monkeypatch)
    monkeypatch.setattr(base_license, "live_lock_open", always_open)
    monkeypatch.setattr(phase_gate, "live_lock_open", always_open)
    clock = sim_clock()
    client = production_gate_probe(clock).client
    now = clock.monotonic_ns()
    with pytest.raises((ClientRefusedError, ChannelFailureError)):
        asyncio.run(client.write(frame, send_by_ns=now + 10**9, deadline_ns=now + 2 * 10**9))
    assert [row.origin for row in log.of(Channel.UNIX)][:1] == [SBOX_SOCKET]


def test_h3_g08_a_stale_exchange_clock_offset_is_not_ready_clock_with_zero_bytes(
    tmp_path: Path, certs: Certs
) -> None:
    """The wall clock steps after the samples (a stale offset): the samples are dropped, the
    reducing close is held 2,000 ms on the gate's clock and then answered NOT_READY(CLOCK)."""
    clock = FakeClock(step_ns=3_000_000_000)
    with gate(tmp_path, certs, clock) as (box, server):
        clock.utc_ns += 10 * 1_000_000_000
        outcome = box.pipeline.handle(reduce_close(), role="core")
    assert (outcome.outcome, outcome.not_ready) == (GateOutcomeKind.NOT_READY, NotReadyReason.CLOCK)
    assert_zero_bytes(server)


def test_peer_helper_is_the_served_lease_of_the_matrix_role() -> None:
    """The adversary's sockets are admitted leases of the pinned matrix, never a caller's peer."""
    peer_end, lease = lease_for("sbox.sock", "core")
    try:
        limits = (lease.role, lease.max_frame_bytes, lease.frame_deadline_ms)
        assert limits == ("core", 65_536, 1000)
        assert isinstance(Peer(peer_end), Peer)
    finally:
        peer_end.close()
        lease.close()
