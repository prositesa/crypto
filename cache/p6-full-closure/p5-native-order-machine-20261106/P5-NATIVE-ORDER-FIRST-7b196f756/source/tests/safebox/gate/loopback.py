"""Loopback venue fakes of the SI5 sender, listenKey and stream tests (no real network or key).

* ``make_certs``: a throwaway test CA and one leaf for every egress host, so the gate's own TLS
  client checks real certificates and host names against a loopback origin (http.py Origins);
* ``HttpsFake``: a TLS HTTP/1.1 server on 127.0.0.1 that records every request it receives and
  answers with a model; it can delay, hang, close without an answer, or answer over the cap;
* ``binance_model``: P5 E6's FakeBinance behind HTTPS (``DocFakeBinance`` takes Binance's
  parameter-free futures keepalive, see its text);
* ``bybit_model`` / ``okx_model``: the minimal Bybit and OKX fakes SI5 needs until MV11 and MV16
  land: they check the SI4 HMAC headers and answer an order placement or cancel;
* ``WsFake``: a TLS WebSocket server on 127.0.0.1 with the private-stream logon of each venue
  (Binance listenKey path, Bybit auth, OKX login, Kraken challenge); it records every frame it
  receives and pushes scripted frames once the session has subscribed.
Every secret here is a synthetic constant of this file.
"""

import base64
import datetime
import hashlib
import hmac
import http.server
import json
import logging
import socket
import ssl
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from urllib.parse import parse_qsl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import Server, ServerConnection, serve

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import SYNTHETIC_API, SYNTHETIC_MAC, captured_rules, profile
from tests.contract.venue.wire_facts import ModelRefusalError, SyntheticSettings, WireRequest
from tests.safebox.gate.fakes import FakeClock
from trader_domain.clock import Clock as DomainClock
from trader_safebox.gate.http import egress
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.wire import Venue

LOOPBACK = "127.0.0.1"
CLOCK = SystemClock()
BYBIT_API = "SI5-SYNTHETIC-BYBIT-KEY"
BYBIT_SECRET = b"SI5-synthetic-bybit-secret"
OKX_API = "SI5-SYNTHETIC-OKX-KEY"
OKX_SECRET = b"SI5-synthetic-okx-secret"
OKX_PHRASE = b"SI5-synthetic-phrase"
KRAKEN_API = "SI5-SYNTHETIC-KRAKEN-KEY"
KRAKEN_SECRET = b"SI5-synthetic-kraken-secret-0000"
KRAKEN_CHALLENGE = "c94bb1f9-7a43-4e0b-a8e5-1fd5d3e3d0aa"
KRAKEN_SUBSCRIBE_ECHO = ("feed", "api_key", "original_challenge", "signed_challenge")
_SILENT = logging.getLogger("tests.safebox.gate.loopback.silent")
_SILENT.disabled = True
_SILENT.propagate = False


# ---------------------------------------------------------------------------------------------
# Keys of the fakes (synthetic, in memory)
# ---------------------------------------------------------------------------------------------


def binance_key() -> HmacSigningKey:
    return HmacSigningKey(Secret(SYNTHETIC_MAC), SYNTHETIC_API, None)


def bybit_key() -> HmacSigningKey:
    return HmacSigningKey(Secret(BYBIT_SECRET), BYBIT_API, None)


def okx_key() -> HmacSigningKey:
    return HmacSigningKey(Secret(OKX_SECRET), OKX_API, Secret(OKX_PHRASE))


def kraken_key() -> HmacSigningKey:
    return HmacSigningKey(Secret(KRAKEN_SECRET), KRAKEN_API, None)


class StaticKeys:
    """A KeySource over fixed in-memory keys (the SI4 holders, never a vault)."""

    def __init__(self, keys: dict[Venue, HmacSigningKey]) -> None:
        self.keys = keys

    def key(self, venue: Venue) -> HmacSigningKey | None:
        return self.keys.get(venue)


# ---------------------------------------------------------------------------------------------
# Certificates
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Certs:
    ca: Path
    chain: Path
    key: Path

    def client(self) -> ssl.SSLContext:
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(self.ca))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context

    def server(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(self.chain), str(self.key))
        return context


def _all_hosts() -> list[str]:
    table = egress()
    return sorted({host for names in table.hosts.values() for host in names})


def make_certs(directory: Path) -> Certs:
    now = datetime.datetime.fromtimestamp(CLOCK.now_utc_ns() / 1e9, tz=datetime.UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SI5 loopback test CA")])
    ca_ski = x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key())
    usage = {
        "content_commitment": False,
        "key_encipherment": False,
        "data_encipherment": False,
        "key_agreement": False,
        "encipher_only": False,
        "decipher_only": False,
    }
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, **usage),
            critical=True,
        )
        .add_extension(ca_ski, critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SI5 loopback venue")]))
        .issuer_name(ca_name)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName(host) for host in _all_hosts()]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(digital_signature=True, key_cert_sign=False, crl_sign=False, **usage),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ca_ski),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    directory.mkdir(parents=True, exist_ok=True)
    pem = serialization.Encoding.PEM
    (directory / "ca.pem").write_bytes(ca.public_bytes(pem))
    (directory / "chain.pem").write_bytes(leaf.public_bytes(pem) + ca.public_bytes(pem))
    (directory / "leaf.key").write_bytes(
        leaf_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return Certs(directory / "ca.pem", directory / "chain.pem", directory / "leaf.key")


# ---------------------------------------------------------------------------------------------
# HTTPS fake
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Seen:
    method: str
    path: str
    query: str
    body: bytes
    headers: tuple[tuple[str, str], ...]
    at_ns: int

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)


Answer = tuple[int, list[tuple[str, str]], bytes]
Model = Callable[[Seen], Answer]


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: "_Server"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - stdlib signature
        del format, args

    def _any(self) -> None:
        fake = self.server.fake
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        path, _, query = self.path.partition("?")
        seen = Seen(
            self.command, path, query, body, tuple(self.headers.items()), CLOCK.monotonic_ns()
        )
        fake.record(seen)
        if fake.hang.is_set():
            fake.release.wait(30)
            self.close_connection = True
            return
        if fake.no_answer:
            self.close_connection = True
            return
        if fake.delay_s:
            threading.Event().wait(fake.delay_s)
        status, headers, payload = fake.model(seen)
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _any  # noqa: N815 - the stdlib handler names
    do_POST = _any  # noqa: N815
    do_PUT = _any  # noqa: N815
    do_DELETE = _any  # noqa: N815


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, fake: "HttpsFake") -> None:
        self.fake = fake
        super().__init__((LOOPBACK, 0), _Handler)

    def handle_error(self, request: object, client_address: object) -> None:
        del request, client_address  # a refused handshake is the test's point, not noise

    def get_request(self) -> tuple[socket.socket, object]:
        raw, address = self.socket.accept()
        self.fake.accepted()
        tls = self.fake.context.wrap_socket(raw, server_side=True, do_handshake_on_connect=False)
        return tls, address


class HttpsFake:
    """A recording TLS loopback server with an answer model."""

    def __init__(self, certs: Certs, model: Model) -> None:
        self.context = certs.server()
        self.model = model
        self.seen: list[Seen] = []
        self.connections = 0
        self.delay_s = 0.0
        self.no_answer = False
        self.hang = threading.Event()
        self.release = threading.Event()
        self._lock = threading.Lock()
        self._server = _Server(self)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def accepted(self) -> None:
        with self._lock:
            self.connections += 1

    def record(self, seen: Seen) -> None:
        with self._lock:
            self.seen.append(seen)

    def requests(self) -> list[Seen]:
        with self._lock:
            return list(self.seen)

    def stop(self) -> None:
        self.release.set()
        self._server.shutdown()
        self._server.server_close()


def json_answer(value: object, status: int = 200) -> Answer:
    return status, [("Content-Type", "application/json")], json.dumps(value).encode("ascii")


# ---------------------------------------------------------------------------------------------
# Venue models
# ---------------------------------------------------------------------------------------------


class DocFakeBinance(FakeBinance):
    """FakeBinance with Binance's futures keepalive: PUT /fapi|dapi/v1/listenKey takes no
    parameter (DOC; the SI2 rows BN-UM/CM-LISTEN-KEY-KEEP take none) and extends the segment's
    live key. P5 E6's model requires the key as a parameter; that assumption is noted for E6."""

    def _listen(self, segment: str, method: str, p: dict[str, str]) -> dict[str, object]:
        if method == "PUT" and "listenKey" not in p:
            live = [key for key, (seg, _) in self.listenkeys.items() if seg == segment]
            if not live:
                raise ModelRefusalError(-1125, "This listenKey does not exist")
            p = {**p, "listenKey": live[-1]}
        return super()._listen(segment, method, p)


class VenueClock(FakeClock):
    """The gate tests' FakeClock with the domain Clock's datetime reading (FakeBinance's)."""

    def now_utc(self) -> datetime.datetime:
        return datetime.datetime.fromtimestamp(self.now_utc_ns() / 1e9, tz=datetime.UTC)


def fake_binance(clock: DomainClock) -> DocFakeBinance:
    settings = SyntheticSettings(
        wallet="10000",
        signature_key=SYNTHETIC_MAC,
        api_key=SYNTHETIC_API,
        require_signatures=True,
        initial_leverage=20,
        bracket_notional="1000000",
        ip_limit=2400,
        order_limit_10s=300,
        order_limit_1m=1200,
    )
    venue = DocFakeBinance(
        clock,
        switches=profile(),
        rules=captured_rules(),
        settings=settings,
    )
    venue.set_prices("fapi", "BTCUSDT", mark="60000", contract="60000")
    venue.set_prices("dapi", "BTCUSD_PERP", mark="60000", contract="60000")
    return venue


def binance_model(venue: FakeBinance) -> Model:
    lock = threading.Lock()

    def answer(seen: Seen) -> Answer:
        params = tuple(parse_qsl(seen.query, keep_blank_values=True)) + tuple(
            parse_qsl(seen.body.decode("ascii"), keep_blank_values=True)
        )
        headers = tuple((n, v) for n, v in seen.headers if n.lower() == "x-mbx-apikey")
        with lock:
            reply = venue.handle(WireRequest(seen.method, seen.path, params, headers))
        return reply.status, list(reply.headers), reply.body

    return answer


@dataclass
class VenueBook:
    """What a minimal fake accepted: (path, client id) per order operation."""

    accepted: list[tuple[str, str]] = field(default_factory=list)
    refused: int = 0


def _hex(secret: bytes, message: bytes) -> str:
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def _b64(secret: bytes, message: bytes) -> str:
    return base64.b64encode(hmac.new(secret, message, hashlib.sha256).digest()).decode("ascii")


def bybit_model(book: VenueBook) -> Model:
    """Bybit v5: HMAC hex over timestamp + key + recv_window + body; order create and cancel."""

    def answer(seen: Seen) -> Answer:
        stamp = seen.header("X-BAPI-TIMESTAMP") or ""
        window = seen.header("X-BAPI-RECV-WINDOW") or ""
        payload = (stamp + BYBIT_API + window).encode("ascii") + (
            seen.body if seen.method == "POST" else seen.query.encode("ascii")
        )
        if seen.header("X-BAPI-API-KEY") != BYBIT_API or seen.header("X-BAPI-SIGN") != _hex(
            BYBIT_SECRET, payload
        ):
            book.refused += 1
            return json_answer({"retCode": 10004, "retMsg": "error sign!", "result": {}})
        if seen.path in {"/v5/order/create", "/v5/order/cancel"}:
            link = json.loads(seen.body)["orderLinkId"]
            book.accepted.append((seen.path, link))
            return json_answer(
                {"retCode": 0, "retMsg": "OK", "result": {"orderId": "1", "orderLinkId": link}}
            )
        return json_answer({"retCode": 10001, "retMsg": "unsupported synthetic route"})

    return answer


def okx_model(book: VenueBook) -> Model:
    """OKX v5: base64 HMAC over timestamp + method + path?query + body; order and cancel."""

    def answer(seen: Seen) -> Answer:
        stamp = seen.header("OK-ACCESS-TIMESTAMP") or ""
        target = seen.path + ("?" + seen.query if seen.query else "")
        payload = (stamp + seen.method + target).encode("ascii") + seen.body
        if (
            seen.header("OK-ACCESS-KEY") != OKX_API
            or seen.header("OK-ACCESS-PASSPHRASE") != OKX_PHRASE.decode("ascii")
            or seen.header("OK-ACCESS-SIGN") != _b64(OKX_SECRET, payload)
        ):
            book.refused += 1
            return json_answer({"code": "50113", "msg": "Invalid Sign", "data": []}, 401)
        if seen.path in {"/api/v5/trade/order", "/api/v5/trade/cancel-order"}:
            client = json.loads(seen.body)["clOrdId"]
            book.accepted.append((seen.path, client))
            return json_answer(
                {"code": "0", "msg": "", "data": [{"clOrdId": client, "ordId": "1", "sCode": "0"}]}
            )
        return json_answer({"code": "50000", "msg": "unsupported synthetic route", "data": []})

    return answer


# ---------------------------------------------------------------------------------------------
# WebSocket fake
# ---------------------------------------------------------------------------------------------


SUBSCRIBE_REFUSED: Final = "refused"
"""WsFake answers the subscribe with the venue's refusal (OKX error event, Bybit success false)."""
CONN_COUNT_ERROR: Final = "conn-count"
"""WsFake acknowledges the OKX subscribe, then sends channel-conn-count-error (OKX's 30-connection
limit per channel: "the usual subscription acknowledgement followed by" the error, doc copy)."""


class WsFake:
    """A TLS WebSocket loopback server with one venue's private-stream logon. It answers each
    subscribe as the venue does (Bybit one answer per frame, OKX one event per channel), or with
    the refusal ``refuse`` names."""

    def __init__(
        self,
        certs: Certs,
        venue: Venue,
        *,
        listen_keys: Callable[[], set[str]] | None = None,
        refuse: str | None = None,
    ) -> None:
        self.venue = venue
        self.refuse = refuse
        self.received: list[str] = []
        self.paths: list[str] = []
        self.subscribed = threading.Event()
        self.closed = threading.Event()
        self._pushes: list[str] = []
        self._lock = threading.Lock()
        self._listen_keys = listen_keys
        self._server: Server = serve(
            self._handle,
            LOOPBACK,
            0,
            ssl=certs.server(),
            compression=None,
            logger=_SILENT,
            server_header=None,
        )
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        return int(self._server.socket.getsockname()[1])

    def push(self, frame: str) -> None:
        with self._lock:
            self._pushes.append(frame)

    def stop(self) -> None:
        self._server.shutdown()

    def _record(self, frame: str) -> None:
        with self._lock:
            self.received.append(frame)

    def _recv(self, connection: ServerConnection) -> Any:
        message = connection.recv(timeout=5)
        assert isinstance(message, str)
        self._record(message)
        value = json.loads(message)
        assert isinstance(value, dict)
        return value

    def _logon(self, connection: ServerConnection) -> bool:
        path = connection.request.path if connection.request is not None else ""
        self.paths.append(path)
        if self.venue is Venue.BINANCE:
            keys = self._listen_keys() if self._listen_keys is not None else set()
            # USD-M /private/ws/<key>, COIN-M /ws/<key> (p5 PLAN E9, DOC)
            for prefix in ("/private/ws/", "/ws/"):
                if path.startswith(prefix):
                    return path.removeprefix(prefix) in keys
            return False
        if self.venue is Venue.BYBIT:
            auth = self._recv(connection)
            api_key, expires, signature = auth["args"]
            ok = bool(
                api_key == BYBIT_API
                and signature == _hex(BYBIT_SECRET, f"GET/realtime{expires}".encode("ascii"))
            )
            connection.send(json.dumps({"success": ok, "op": "auth", "conn_id": "c1"}))
            self._recv(connection)  # subscribe
            refused = self.refuse == SUBSCRIBE_REFUSED
            answer = {"success": not refused, "ret_msg": "x" if refused else "", "conn_id": "c1"}
            connection.send(json.dumps({**answer, "req_id": "", "op": "subscribe"}))
            return ok
        if self.venue is Venue.OKX:
            login = self._recv(connection)
            (fields,) = login["args"]
            expected = _b64(OKX_SECRET, f"{fields['timestamp']}GET/users/self/verify".encode())
            ok = bool(fields["sign"] == expected and fields["passphrase"] == OKX_PHRASE.decode())
            answer = {"event": "login", "code": "0"} if ok else {"event": "error", "code": "60009"}
            connection.send(json.dumps(answer))
            self._okx_answers(connection, self._recv(connection))  # subscribe
            return ok
        self._recv(connection)  # challenge
        connection.send(json.dumps({"event": "challenge", "message": KRAKEN_CHALLENGE}))
        digest = hashlib.sha256(KRAKEN_CHALLENGE.encode("ascii")).digest()
        signed = base64.b64encode(hmac.new(KRAKEN_SECRET, digest, hashlib.sha512).digest())
        ok = True
        for _ in range(7):
            frame = self._recv(connection)
            ok = ok and bool(frame.get("signed_challenge") == signed.decode("ascii"))
            # Kraken's documented answer to a private-feed subscribe echoes the API key, the
            # challenge and the signed challenge (sbox must never relay it to core).
            echo = {name: frame.get(name) for name in KRAKEN_SUBSCRIBE_ECHO}
            connection.send(json.dumps({"event": "subscribed", **echo}))
        return ok

    def _okx_answers(self, connection: ServerConnection, subscribe: Any) -> None:
        if self.refuse == SUBSCRIBE_REFUSED:
            refusal = {"event": "error", "code": "60012", "msg": "Invalid request", "connId": "c1"}
            connection.send(json.dumps(refusal))
            return
        for arg in subscribe["args"]:
            connection.send(json.dumps({"event": "subscribe", "arg": arg, "connId": "c1"}))
        if self.refuse == CONN_COUNT_ERROR:
            channel = subscribe["args"][0]["channel"]
            error = {"event": "channel-conn-count-error", "channel": channel, "connCount": "30"}
            connection.send(json.dumps({**error, "connId": "c1"}))

    def _handle(self, connection: ServerConnection) -> None:
        try:
            if not self._logon(connection):
                connection.close(1008)
                return
            self.subscribed.set()
            while True:
                with self._lock:
                    pushes, self._pushes = self._pushes, []
                for frame in pushes:
                    connection.send(frame)
                try:
                    message = connection.recv(timeout=0.05)
                except TimeoutError:
                    continue
                if isinstance(message, str):
                    self._record(message)
                    if message == "ping":
                        connection.send("pong")
        except ConnectionClosed:
            return
        finally:
            self.closed.set()
