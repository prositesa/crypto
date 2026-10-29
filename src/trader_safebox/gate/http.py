"""The gate's stdlib http.client TLS client: allow-listed hosts, single-use connections (SI5).

Owner document: .cache/si-design/PLAN.md 4.4 ("The sender", PLAT-12: single-use write
    connections, pre-opened spares, no automatic retry), task SI5 (stdlib http.client TLS; the
    outcome phases CONNECT = NOT_SENT and WRITE / READ = FAULT; P5 E7's stale keep-alive
    measurement; response caps) and data/egress.toml (C-SB9: sbox opens no host outside it).

A ``Connection`` is one TCP and TLS connection to one allow-listed host that has carried no
request. It carries at most one request (``exchange``) and is closed after it; a second use is
refused before any byte (``ConnectionUsedError``). Nothing in this module retries.

The phases of one exchange, which are the answers the gate gives core:
* CONNECT: the host is not allow-listed, the TCP connect or the TLS handshake failed, or the
  connection is not the request's host: no request byte left (journal NOT_SENT);
* WRITE: the request line, the headers or the body could not be written: indeterminate;
* READ: the status line, the headers or the body could not be read in time, or the body is over
  the cap: indeterminate (the request left).

Where a connection goes is ``Origins``: the allow-listed host itself on port 443, or, for the
loopback fakes and the rehearsal sbox (SI28-F), a loopback address. The TLS server name and the
Host header are always the allow-listed host, and certificates are always checked.
"""

import http.client
import ipaddress
import select
import socket
import ssl
import threading
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Final, cast

from trader_safebox.gate.server import Delivered, Undelivered
from trader_safebox.sign import SignedRequest
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import FaultPhase, Venue

EGRESS_PATH: Final = Path(__file__).resolve().parents[1] / "data" / "egress.toml"
VENUE_PORT: Final = 443
CONNECT_TIMEOUT_S: Final = 5.0
"""The TCP connect plus TLS handshake bound of one new connection."""
_EGRESS_MAX_BYTES: Final = 16_384
_PORT_MAX: Final = 65_535
_METHODS: Final = frozenset({"GET", "POST", "PUT", "DELETE"})
_BODY_METHODS: Final = frozenset({"POST", "PUT", "DELETE"})


class EgressError(ValueError):
    """The egress table or an origin is refused (a fixed text, never a remote claim)."""


class ConnectError(OSError):
    """No connection: the host is not allow-listed, or the connect or the handshake failed."""


class ConnectionUsedError(RuntimeError):
    """A connection that already carried a request is never used again (single use)."""


# ---------------------------------------------------------------------------------------------
# The egress table (data/egress.toml)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Egress:
    """The hosts sbox may open per venue (all on port 443) and the hosts refused by name."""

    hosts: Mapping[Venue, frozenset[str]]
    refused: frozenset[str]

    def venue_of(self, host: str) -> Venue | None:
        if host in self.refused:
            return None
        return next((venue for venue, names in self.hosts.items() if host in names), None)

    def allowed(self, venue: Venue, host: str) -> bool:
        return host not in self.refused and host in self.hosts.get(venue, frozenset())


def _table(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(type(key) is not str for key in value):
        raise EgressError("invalid egress table")
    return cast("dict[str, object]", value)


def _rows(value: object) -> list[object]:
    if not isinstance(value, list):
        raise EgressError("invalid egress table")
    return cast("list[object]", value)


def parse_egress(data: bytes) -> Egress:
    """The venue hosts of an egress document; every venue host must be on port 443."""
    if type(data) is not bytes or not 0 < len(data) <= _EGRESS_MAX_BYTES:
        raise EgressError("invalid egress table")
    try:
        document = _table(tomllib.loads(data.decode("utf-8")))
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise EgressError("invalid egress table") from None
    if document.get("format") != 1:
        raise EgressError("invalid egress table")
    hosts: dict[Venue, frozenset[str]] = {}
    refused: set[str] = set()
    for name, raw in _table(document.get("venues")).items():
        try:
            venue = Venue(name)
        except ValueError:
            raise EgressError("invalid egress table") from None
        section = _table(raw)
        names: set[str] = set()
        for row in _rows(section.get("hosts")):
            entry = _table(row)
            host, port = entry.get("host"), entry.get("port")
            if type(host) is not str or not host or type(port) is not int or port != VENUE_PORT:
                raise EgressError("invalid egress table")
            names.add(host)
        for host in _rows(section.get("refused_hosts", [])):
            if type(host) is not str or not host:
                raise EgressError("invalid egress table")
            refused.add(host)
        hosts[venue] = frozenset(names)
    if set(hosts) != set(Venue) or any(refused & names for names in hosts.values()):
        raise EgressError("invalid egress table")
    return Egress(MappingProxyType(hosts), frozenset(refused))


@cache
def egress() -> Egress:
    """The image's egress table, read once (a defect refuses every connection)."""
    try:
        data = EGRESS_PATH.read_bytes()
    except OSError:
        raise EgressError("egress table unavailable") from None
    return parse_egress(data)


# ---------------------------------------------------------------------------------------------
# Origins: where an allow-listed host's connection goes
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Origins:
    """The host itself on 443 (production), or a loopback rehearsal origin per host."""

    rehearsal: Mapping[str, tuple[str, int]] = field(default_factory=lambda: MappingProxyType({}))

    def address(self, host: str) -> tuple[str, int]:
        found = self.rehearsal.get(host)
        return (host, VENUE_PORT) if found is None else found


def rehearsal_origins(mapping: Mapping[str, tuple[str, int]]) -> Origins:
    """Origins that send allow-listed hosts to loopback addresses only (fakes, SI28-F)."""
    table = egress()
    kept: dict[str, tuple[str, int]] = {}
    for host, (address, port) in mapping.items():
        try:
            loopback = ipaddress.ip_address(address).is_loopback
        except ValueError:
            loopback = False
        if (
            table.venue_of(host) is None
            or not loopback
            or type(port) is not int
            or not 0 < port <= _PORT_MAX
        ):
            raise EgressError("rehearsal origin refused")
        kept[host] = (address, port)
    return Origins(MappingProxyType(kept))


# ---------------------------------------------------------------------------------------------
# Connections
# ---------------------------------------------------------------------------------------------


class _Client(http.client.HTTPConnection):
    """http.client on an already connected TLS socket; it never opens or reopens one (the Host
    header names the host without a port: 443 is this client's default port)."""

    default_port = VENUE_PORT

    def connect(self) -> None:
        raise http.client.HTTPException("single-use connection: no reconnect")


class Connection:
    """One TLS connection to one allow-listed host that carries at most one request."""

    __slots__ = ("_carried", "_host", "_lock", "_opened_ns", "_socket", "_venue")

    def __init__(self, venue: Venue, host: str, tls: ssl.SSLSocket, opened_ns: int) -> None:
        self._venue = venue
        self._host = host
        self._socket = tls
        self._opened_ns = opened_ns
        self._carried = False
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"Connection({self._venue.value},{self._host})"

    @property
    def venue(self) -> Venue:
        return self._venue

    @property
    def host(self) -> str:
        return self._host

    @property
    def opened_ns(self) -> int:
        return self._opened_ns

    @property
    def carried(self) -> bool:
        with self._lock:
            return self._carried

    def stale(self) -> bool:
        """P5 E7's stale keep-alive measurement: a connection the peer closed (or that holds
        bytes nobody asked for) is never used for a request."""
        with self._lock:
            if self._carried:
                return True
            try:
                if self._socket.fileno() < 0:
                    return True
                readable, _, _ = select.select([self._socket], [], [], 0)
                if not readable and self._socket.pending() == 0:
                    return False
                return self._peer_closed()
            except (OSError, ValueError):
                return True

    def _peer_closed(self) -> bool:
        """Readable: TLS 1.3 session tickets (no application byte) keep it usable; an end of
        stream, a close_notify or any application byte makes it stale."""
        self._socket.settimeout(0.0)
        try:
            self._socket.recv(1)
        except (ssl.SSLWantReadError, BlockingIOError):
            return False
        return True

    def close(self) -> None:
        try:
            self._socket.close()
        except OSError:
            return

    def exchange(
        self, signed: SignedRequest, *, timeout_s: float, body_cap: int
    ) -> Delivered | Undelivered:
        """Write one request and read its answer; the connection is closed afterwards."""
        with self._lock:
            if self._carried:
                raise ConnectionUsedError("single-use connection")
            self._carried = True
        try:
            return self._exchange(signed, timeout_s=timeout_s, body_cap=body_cap)
        finally:
            self.close()

    def _exchange(
        self, signed: SignedRequest, *, timeout_s: float, body_cap: int
    ) -> Delivered | Undelivered:
        if (
            type(signed) is not SignedRequest
            or signed.host != self._host
            or signed.method not in _METHODS
        ):
            return Undelivered(FaultPhase.CONNECT)
        client = _Client(self._host, VENUE_PORT, timeout=timeout_s)
        client.auto_open = 0
        target = signed.path + ("?" + signed.query if signed.query else "")
        try:
            self._socket.settimeout(timeout_s)
            client.sock = self._socket
            client.putrequest(signed.method, target)
            for name, value in signed.headers:
                client.putheader(name, value)
            client.putheader("Connection", "close")
            if signed.body or signed.method in _BODY_METHODS:
                client.putheader("Content-Length", str(len(signed.body)))
            client.endheaders(signed.body or None)
        except (OSError, http.client.HTTPException, ValueError):
            return Undelivered(FaultPhase.WRITE)
        try:
            response = client.getresponse()
            status = response.status
            headers = {name.lower(): value for name, value in response.getheaders()}
            body = response.read(body_cap + 1)
        except (OSError, http.client.HTTPException, ValueError):
            return Undelivered(FaultPhase.READ)
        if len(body) > body_cap:
            return Undelivered(FaultPhase.READ)
        return Delivered(status, headers, body)


def _usable_context(context: ssl.SSLContext) -> bool:
    return (
        type(context) is ssl.SSLContext
        and context.verify_mode is ssl.CERT_REQUIRED
        and context.check_hostname
        and context.minimum_version >= ssl.TLSVersion.TLSv1_2
    )


def venue_context() -> ssl.SSLContext:
    """The production TLS context: the system trust store, hostname checks, TLS 1.2 or newer."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


class Connector:
    """Opens TCP and TLS connections to allow-listed hosts only (the CONNECT phase)."""

    def __init__(
        self,
        *,
        context: ssl.SSLContext,
        origins: Origins,
        clock: Clock,
        connect_timeout_s: float = CONNECT_TIMEOUT_S,
    ) -> None:
        if not _usable_context(context) or type(origins) is not Origins:
            raise EgressError("TLS context or origins refused")
        self._context = context
        self._origins = origins
        self._clock = clock
        self._timeout = connect_timeout_s

    def open(self, venue: Venue, host: str) -> Connection:
        """A connected, handshaken connection to ``host`` of ``venue``, or ConnectError."""
        try:
            allowed = egress().allowed(venue, host)
        except EgressError:
            allowed = False
        if not allowed:
            raise ConnectError("host not allow-listed")
        address = self._origins.address(host)
        try:
            raw = socket.create_connection(address, timeout=self._timeout)
        except OSError:
            raise ConnectError("connect failed") from None
        try:
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            tls = self._context.wrap_socket(raw, server_hostname=host)
        except (OSError, ValueError):
            raw.close()
            raise ConnectError("handshake failed") from None
        return Connection(venue, host, tls, self._clock.monotonic_ns())
