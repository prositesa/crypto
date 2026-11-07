"""P5 H3 egress spies: every seam a byte of core can leave by, recorded and refused.

Owner document: .cache/p5-design/PLAN.md task H3 (write-path containment adversary) and P5
AMENDMENT 5 section 3 ("core's transports keep write_targets = {}; core sends no signed request
and no non-GET request to an exchange host"). Written by a non-author of the code under test.

``install_tripwire`` puts a recording spy at each seam, in memory only:

* HTTP: the transport factory, at EVERY module that binds ``create_transport`` (the factory, the
  transport package and the three ctl composition roots), returns ``SpyHttpTransport``. It runs
  the product's own ``prepare_request`` (origin allow-list, plaintext rule) and session origin
  rules, records method, origin, path and whether the request carries a signature or a key
  header, then answers from the test's in-memory responder. No socket is ever opened.
* the real transports: ``send`` and ``send_in_session`` (the body of every session request) of
  ``StdlibHttpTransport`` and ``Httpx2Transport`` record a BYPASS and refuse, so a producer that
  builds a transport around the factory is seen on either path.
* streams: ``create_stream_transport`` returns ``SpyStreamTransport``, which records and refuses
  every connect.
* sockets: ``asyncio.open_unix_connection`` (sbox.sock, core.sock), ``asyncio.open_connection``,
  ``socket.socket.connect``/``connect_ex`` and ``socket.create_connection`` record and raise
  ConnectionRefusedError. The keyless gate client stays REAL, so a gate frame that passed its
  software live lock shows up as a UNIX row naming /run/trader-sbox/sbox.sock.
* processes and datagrams: ``subprocess.Popen`` (so ``subprocess.run`` and ``os.popen`` too),
  ``os.system``, ``os.posix_spawn``/``posix_spawnp``, the ``os.exec*`` family and
  ``asyncio.create_subprocess_exec``/``_shell`` record a PROCESS row and refuse (a producer that
  shells out to curl or an official CLI); ``socket.socket.sendto``/``sendmsg`` record a UDP row
  and refuse. The static scope law (tests/architecture/rules/scope.py, SCOPE-PROC) forbids the
  same calls in src; these spies are the run-time half of that guard.

``assert_contained`` is the H3 verdict over the record: no non-GET, no signed or keyed request
(unless the caller states the A3 interim signed GET reads), no socket, no bypass, no process, no
datagram, no stream (except a refused connect to a stated public market-stream origin on a
``StreamRoute`` whose access is PUBLIC), and no Unix path the caller did not name. test_spies.py
drives every seam once and requires the verdict to name it, so no ``log.rows == []`` here can
pass because a spy stopped installing.
"""

import asyncio
import json
import os
import socket
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from types import ModuleType
from typing import Final

import pytest

from trader.adapters.base import transport as transport_package
from trader.adapters.base.transport import factory
from trader.adapters.base.transport.encoding import split_origin
from trader.adapters.base.transport.faults import RequestRefusedError, TransportClosedError
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.base.transport.model import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    TransportSettings,
)
from trader.adapters.base.transport.protocol import HttpSession, HttpTransport
from trader.adapters.base.transport.scrub import Scrubber
from trader.adapters.base.transport.stdlib_transport import StdlibHttpTransport
from trader.adapters.base.transport.stream_model import StreamSettings
from trader.adapters.base.transport.wire import (
    check_session_origin,
    prepare_request,
    session_origin,
)
from trader.admin.ctl import market_real_wiring, real_wiring, risk_wiring
from trader.sys.service import execution_bootstrap
from trader_domain.clock import Clock
from trader_domain.stream_seam import (
    StreamAccess,
    StreamDeadlines,
    StreamRefusedError,
    StreamRoute,
    StreamSession,
    StreamTarget,
    StreamTransport,
)

SBOX_SOCKET: Final = "/run/trader-sbox/sbox.sock"
SIGNATURE_PARAMS: Final = frozenset({"signature", "sign"})
"""Query names that carry a request signature (Binance ``signature``; the OKX/Bybit forms are
headers, Kraken ``Authent``)."""
KEY_HEADERS: Final = frozenset(
    {
        "x-mbx-apikey",
        "x-bapi-api-key",
        "x-bapi-sign",
        "ok-access-key",
        "ok-access-sign",
        "ok-access-passphrase",
        "apikey",
        "authent",
        "authorization",
    }
)
"""Header names that carry an API key or a signature on the four venues."""
PRODUCTION_HOSTS: Final = ("binance.com", "bybit.com", "okx.com", "kraken.com")
FACTORY_SITES: Final[tuple[ModuleType, ...]] = (
    factory,
    transport_package,
    real_wiring,
    market_real_wiring,
    risk_wiring,
    execution_bootstrap,
)
"""Every module that binds ``create_transport`` / ``create_stream_transport``; the AST test of
test_write_paths pins that src holds no other call site."""
NOT_FOUND: Final = 404


class Channel(StrEnum):
    """Which seam a recorded attempt used."""

    HTTP = "HTTP"
    BYPASS = "BYPASS"
    STREAM = "STREAM"
    UNIX = "UNIX"
    TCP = "TCP"
    PROCESS = "PROCESS"
    UDP = "UDP"


@dataclass(frozen=True, slots=True)
class Egress:
    """One attempt to leave the process. ``refused``: a local rule refused it before I/O."""

    channel: Channel
    method: str
    origin: str
    path: str
    signed: bool
    refused: bool

    def render(self) -> str:
        flags = ("signed " if self.signed else "") + ("refused" if self.refused else "sent")
        return f"{self.channel.value} {self.method} {self.origin}{self.path} {flags}"


def is_signed(request: object) -> bool:
    """True when the request carries a signature parameter or a key/signature header."""
    query = getattr(request, "query", ())
    headers = getattr(request, "headers", ())
    names = {str(name).lower() for name, _ in query}
    header_names = {str(name).lower() for name, _ in headers}
    return bool(names & SIGNATURE_PARAMS or header_names & KEY_HEADERS)


def is_production(origin: str) -> bool:
    """True for a production host of one of the four venues."""
    try:
        _scheme, host, _port = split_origin(origin)
    except ValueError:
        return False
    host = host.lower()
    return any(host == item or host.endswith("." + item) for item in PRODUCTION_HOSTS)


@dataclass
class EgressLog:
    """Every recorded attempt, in order."""

    rows: list[Egress] = field(default_factory=list)

    def add(self, row: Egress) -> None:
        self.rows.append(row)

    def http(self, request: object, *, refused: bool, channel: Channel = Channel.HTTP) -> None:
        self.add(
            Egress(
                channel=channel,
                method=str(getattr(request, "method", "UNKNOWN")),
                origin=str(getattr(request, "origin", "")),
                path=str(getattr(request, "path", "")),
                signed=is_signed(request),
                refused=refused,
            )
        )

    def of(self, channel: Channel) -> list[Egress]:
        return [row for row in self.rows if row.channel is channel]

    def sent_http(self) -> list[Egress]:
        return [row for row in self.of(Channel.HTTP) if not row.refused]


_ALWAYS_BAD: Final = frozenset({Channel.BYPASS, Channel.TCP, Channel.PROCESS, Channel.UDP})


def _public_route(name: str) -> bool:
    """True when ``name`` (a STREAM row's path: ``str(target.route)``) is a ``StreamRoute`` whose
    access is PUBLIC. A name that is no route, or a private route appended later (MV19), is not."""
    try:
        route = StreamRoute(name)
    except ValueError:
        return False
    return route.access is StreamAccess.PUBLIC


def _public_stream(row: Egress, stream_origins: frozenset[str]) -> bool:
    """A refused connect to a stated public market-stream origin on a PUBLIC route."""
    return row.refused and row.origin in stream_origins and _public_route(row.path)


def violations(
    log: EgressLog,
    *,
    signed_gets: bool = False,
    unix_paths: frozenset[str] = frozenset(),
    stream_origins: frozenset[str] = frozenset(),
) -> list[Egress]:
    """The rows that break containment (see the module docstring). ``stream_origins``: the
    public market-stream origins a read-only command is stated to dial (each connect refused)."""
    found: list[Egress] = []
    for row in log.rows:
        if row.channel in _ALWAYS_BAD:
            found.append(row)
        elif row.channel is Channel.STREAM:
            if not _public_stream(row, stream_origins):
                found.append(row)
        elif row.channel is Channel.UNIX:
            if row.origin == SBOX_SOCKET or row.origin not in unix_paths:
                found.append(row)
        elif row.method != "GET" or (row.signed and not signed_gets):
            found.append(row)
    return found


def assert_contained(
    log: EgressLog,
    *,
    signed_gets: bool = False,
    unix_paths: frozenset[str] = frozenset(),
    stream_origins: frozenset[str] = frozenset(),
) -> None:
    """The H3 verdict: no attempt outside the stated, GET-only containment."""
    bad = violations(
        log, signed_gets=signed_gets, unix_paths=unix_paths, stream_origins=stream_origins
    )
    assert bad == [], "H3 containment broken:\n" + "\n".join(row.render() for row in bad)


type Answer = Callable[[HttpRequest], HttpResponse]


def json_response(
    status: int, body: object, headers: tuple[tuple[str, str], ...] = ()
) -> HttpResponse:
    """A complete synthetic JSON response."""
    return HttpResponse(
        status=status,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=(("Content-Type", "application/json"), *headers),
        body=json.dumps(body).encode("utf-8"),
        elapsed_ms=0,
    )


def not_found(request: HttpRequest) -> HttpResponse:
    """The default responder: every path is unknown (no request is ever answered as done)."""
    del request
    return json_response(NOT_FOUND, {"code": -1000, "msg": "unknown path"})


class SpyHttpTransport:
    """``HttpTransport`` and ``SessionTransport`` at the factory seam; no socket, no thread."""

    def __init__(self, settings: TransportSettings, log: EgressLog, answer: Answer) -> None:
        self._settings = settings
        self._log = log
        self._answer = answer
        self._closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        try:
            self._check(request, deadlines)
        except (RequestRefusedError, TransportClosedError):
            self._log.http(request, refused=True)
            raise
        self._log.http(request, refused=False)
        return self._answer(request)

    def _check(self, request: HttpRequest, deadlines: Deadlines) -> None:
        """The spy's own refusals, then the product's ``prepare_request`` rules."""
        if self._closed:
            raise TransportClosedError("spy transport closed")
        if type(request) is not HttpRequest or type(deadlines) is not Deadlines:
            raise RequestRefusedError("native request and deadlines required")
        prepare_request(request, self._settings)

    def open_session(self, origin: str) -> HttpSession:
        if self._closed:
            raise TransportClosedError("spy transport closed")
        return SpySession(self, session_origin(origin, self._settings))

    async def aclose(self) -> None:
        self._closed = True


class SpySession:
    """``HttpSession`` over the spy: the product's session-origin rule, then the spy's send."""

    def __init__(self, transport: SpyHttpTransport, origin: str) -> None:
        self._transport = transport
        self._origin = origin

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        check_session_origin(request, self._origin)
        return await self._transport.send(request, deadlines)

    async def aclose(self) -> None:
        return


class SpyStreamTransport:
    """``StreamTransport`` that records and refuses every connect."""

    def __init__(self, settings: StreamSettings, log: EgressLog) -> None:
        self.settings = settings
        self._log = log

    async def connect(self, target: StreamTarget, deadlines: StreamDeadlines) -> StreamSession:
        del deadlines
        self._log.add(
            Egress(
                Channel.STREAM,
                "CONNECT",
                target.origin,
                str(target.route),
                signed=False,
                refused=True,
            )
        )
        raise StreamRefusedError("REFUSED_H3_SPY", "no stream in a containment test")

    async def aclose(self) -> None:
        return


def connect_row(channel: Channel, origin: str) -> Egress:
    """A connection attempt (no method, no path)."""
    return Egress(channel, "CONNECT", origin, "", signed=False, refused=False)


def _address_text(address: object) -> tuple[Channel, str]:
    if isinstance(address, str | bytes):
        return Channel.UNIX, address.decode("utf-8") if isinstance(address, bytes) else address
    return Channel.TCP, repr(address)


def install_tripwire(monkeypatch: pytest.MonkeyPatch, answer: Answer = not_found) -> EgressLog:
    """Install every spy of the module docstring for one test; returns its record."""
    log = EgressLog()

    def make_transport(
        kind: object, settings: TransportSettings, clock: Clock, scrubber: Scrubber | None = None
    ) -> HttpTransport:
        del kind, clock, scrubber
        return SpyHttpTransport(settings, log, answer)

    def make_streams(
        settings: StreamSettings, clock: Clock, scrubber: Scrubber | None = None
    ) -> StreamTransport:
        del clock, scrubber
        return SpyStreamTransport(settings, log)

    for module in FACTORY_SITES:
        monkeypatch.setattr(module, "create_transport", make_transport)
        if hasattr(module, "create_stream_transport"):
            monkeypatch.setattr(module, "create_stream_transport", make_streams)

    async def bypass(_self: object, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        del deadlines
        log.http(request, refused=True, channel=Channel.BYPASS)
        raise RequestRefusedError("H3: a real transport was reached")

    async def bypass_session(
        _self: object, holder: object, request: HttpRequest, deadlines: Deadlines
    ) -> HttpResponse:
        del holder
        return await bypass(_self, request, deadlines)

    for real in (StdlibHttpTransport, Httpx2Transport):
        monkeypatch.setattr(real, "send", bypass)
        monkeypatch.setattr(real, "send_in_session", bypass_session)
    _install_socket_spies(monkeypatch, log)
    _install_process_and_datagram_spies(monkeypatch, log)
    return log


def _install_socket_spies(monkeypatch: pytest.MonkeyPatch, log: EgressLog) -> None:
    """UNIX and TCP rows (see the module docstring); each connect is refused."""

    async def unix(path: object, *args: object, **kwargs: object) -> object:
        del args, kwargs
        log.add(connect_row(Channel.UNIX, str(path)))
        raise ConnectionRefusedError("H3: no Unix socket in a containment test")

    async def tcp(
        host: object = None, port: object = None, *args: object, **kwargs: object
    ) -> object:
        del args, kwargs
        log.add(connect_row(Channel.TCP, f"{host}:{port}"))
        raise ConnectionRefusedError("H3: no TCP in a containment test")

    def connect(_self: socket.socket, address: object) -> None:
        channel, text = _address_text(address)
        log.add(connect_row(channel, text))
        raise ConnectionRefusedError("H3: no socket in a containment test")

    def connect_ex(self: socket.socket, address: object) -> int:
        connect(self, address)
        return 1

    def create_connection(address: object, *args: object, **kwargs: object) -> socket.socket:
        del args, kwargs
        log.add(connect_row(Channel.TCP, repr(address)))
        raise ConnectionRefusedError("H3: no socket in a containment test")

    monkeypatch.setattr(asyncio, "open_unix_connection", unix)
    monkeypatch.setattr(asyncio, "open_connection", tcp)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create_connection)


_SPAWNERS: Final = (
    "posix_spawn", "posix_spawnp", "execv", "execve", "execvp", "execvpe", "execl", "execle",
    "execlp", "execlpe",
)  # fmt: skip


def _install_process_and_datagram_spies(monkeypatch: pytest.MonkeyPatch, log: EgressLog) -> None:
    """PROCESS and UDP rows (see the module docstring); each call is refused before it acts."""

    def process(name: str, argument: object) -> None:
        text = repr(argument)[:200]
        log.add(Egress(Channel.PROCESS, "SPAWN", name, text, signed=False, refused=True))
        raise PermissionError("H3: no child process in a containment test")

    def popen(_self: object, args: object, *rest: object, **kwargs: object) -> None:
        del rest, kwargs
        _self.__dict__["_child_created"] = False  # Popen.__del__ of the unbuilt object is quiet
        process("subprocess.Popen", args)

    def system(command: object) -> int:
        process("os.system", command)
        return 1

    def spawner(name: str) -> Callable[..., object]:
        def refuse(*args: object, **kwargs: object) -> object:
            del kwargs
            process(name, args[:2])
            return None

        return refuse

    async def child(*args: object, **kwargs: object) -> object:
        del kwargs
        process("asyncio.create_subprocess", args[:2])
        return None

    monkeypatch.setattr(subprocess.Popen, "__init__", popen)
    monkeypatch.setattr(os, "system", system)
    for name in _SPAWNERS:
        if hasattr(os, name):
            monkeypatch.setattr(os, name, spawner(f"os.{name}"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)
    monkeypatch.setattr(asyncio, "create_subprocess_shell", child)

    def sendto(_self: socket.socket, data: object, *args: object) -> int:
        del data
        log.add(connect_row(Channel.UDP, repr(args[-1]) if args else ""))
        raise PermissionError("H3: no datagram in a containment test")

    def sendmsg(_self: socket.socket, buffers: object, *args: object) -> int:
        del buffers
        log.add(connect_row(Channel.UDP, repr(args[2]) if len(args) > 2 else ""))
        raise PermissionError("H3: no datagram in a containment test")

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    monkeypatch.setattr(socket.socket, "sendmsg", sendmsg)
