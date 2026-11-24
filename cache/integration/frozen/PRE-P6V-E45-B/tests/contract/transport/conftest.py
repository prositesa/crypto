"""Fixtures of the transport contract suite: implementations, servers, TLS material."""

import asyncio
from collections.abc import Awaitable, Iterator
from pathlib import Path

import pytest

from tests.contract.transport.fake_server import Behaviour, LoopbackServer
from tests.contract.transport.tls_material import (
    TlsMaterial,
    loopback_names,
    make_ca,
    make_server_certificate,
    other_host_names,
)
from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpTransport,
    PatternScrubber,
    TransportKind,
    TransportSettings,
    create_transport,
)
from trader_domain.clock import SystemClock

# Deadlines used by the suite: generous for connect and total, short for read so the silence cases
# end quickly. Linux refuses a closed loopback port in 0.03 to 0.16 ms (measured 2026-10-15 in the
# runner; Windows took about two seconds), so the connect margin is for a loaded or emulated host.
CONNECT_MS = 8_000
WRITE_MS = 2_000
READ_MS = 400
TOTAL_MS = 10_000
CAP_BYTES = 64 * 1024
MAX_CONCURRENT = 4


def deadlines(
    *, connect_ms: int = CONNECT_MS, read_ms: int = READ_MS, total_ms: int = TOTAL_MS
) -> Deadlines:
    """The suite's default deadlines with optional overrides."""
    return Deadlines(connect_ms=connect_ms, write_ms=WRITE_MS, read_ms=read_ms, total_ms=total_ms)


def settings_for(
    *origins: str, trust_anchor_file: Path | None = None, cap: int = CAP_BYTES
) -> TransportSettings:
    """Settings that allow ``origins`` (plaintext loopback permitted, as only tests need)."""
    return TransportSettings(
        allowed_origins=frozenset(origins),
        max_response_bytes=cap,
        max_concurrent_requests=MAX_CONCURRENT,
        trust_anchor_file=trust_anchor_file,
        allow_plaintext_loopback=True,
    )


def get(origin: str, path: str = "/x") -> HttpRequest:
    """A GET request for ``origin`` and ``path`` without query or headers."""
    return HttpRequest(origin=origin, path=path)


def run[T](coroutine: Awaitable[T]) -> T:
    """Run a coroutine to completion in a fresh event loop."""

    async def wrapper() -> T:
        return await coroutine

    return asyncio.run(wrapper())


class Harness:
    """One transport implementation plus the servers and settings of one test."""

    def __init__(self, kind: TransportKind) -> None:
        self.kind = kind
        self.scrubber = PatternScrubber()
        self.servers: list[LoopbackServer] = []

    def server(self, behaviour: Behaviour, *, tls: TlsMaterial | None = None) -> LoopbackServer:
        """Start a server that is stopped at teardown."""
        server = LoopbackServer(behaviour, tls=tls.server_context() if tls is not None else None)
        server.start()
        self.servers.append(server)
        return server

    def transport(self, settings: TransportSettings) -> HttpTransport:
        """A transport of the implementation under test."""
        return create_transport(self.kind, settings, SystemClock(), self.scrubber)

    def stop(self) -> None:
        """Stop every server."""
        for server in self.servers:
            server.stop()


@pytest.fixture(params=[TransportKind.HTTPX2, TransportKind.STDLIB], ids=lambda kind: kind.value)
def harness(request: pytest.FixtureRequest) -> Iterator[Harness]:
    """Every contract test runs once per implementation."""
    instance = Harness(request.param)
    yield instance
    instance.stop()
    # The read-side guard: no request of any method but GET ever reached any server.
    for server in instance.servers:
        assert {r.method for r in server.requests} <= {"GET"}


def _stop_after(instance: Harness) -> Iterator[Harness]:
    yield instance
    instance.stop()
    for server in instance.servers:
        assert {r.method for r in server.requests} <= {"GET"}


@pytest.fixture
def stdlib_harness() -> Iterator[Harness]:
    """The stdlib implementation only (tests of its own mechanics)."""
    yield from _stop_after(Harness(TransportKind.STDLIB))


@pytest.fixture
def httpx2_harness() -> Iterator[Harness]:
    """The httpx2 implementation only (tests of its own mechanics)."""
    yield from _stop_after(Harness(TransportKind.HTTPX2))


@pytest.fixture(scope="session")
def tls_materials(tmp_path_factory: pytest.TempPathFactory) -> dict[str, TlsMaterial]:
    """``good`` (matches 127.0.0.1), ``wrong_host`` and ``other_ca`` certificate sets."""
    directory = tmp_path_factory.mktemp("tls")
    good_ca = make_ca(directory, "good")
    other_ca = make_ca(directory, "other")
    return {
        "good": make_server_certificate(directory, "good", good_ca, loopback_names()),
        "wrong_host": make_server_certificate(directory, "wrong-host", good_ca, other_host_names()),
        "other_ca": make_server_certificate(directory, "other-ca", other_ca, loopback_names()),
    }
