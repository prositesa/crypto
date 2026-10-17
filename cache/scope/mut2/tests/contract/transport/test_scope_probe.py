"""SCRATCH probes of the adversarial scope review (not part of the project)."""

from tests.contract.transport.conftest import Harness, deadlines, settings_for
from tests.contract.transport.fake_server import (
    Behaviour,
    Conn,
    chunked,
    respond,
    respond_raw,
)
from tests.contract.transport.test_session import at, in_session
from trader.adapters.base.transport import (
    FaultReason,
    HttpSession,
    TransportFault,
)

import pytest


def test_probe_redirect_on_a_session_is_returned_not_followed(harness: Harness) -> None:
    other = harness.server(respond())
    server = harness.server(respond(302, "Found", b"", [("Location", f"{other.origin}/elsewhere")]))

    async def scenario(session: HttpSession) -> int:
        response = await session.send(at(server, "/start"), deadlines())
        return response.status

    status = in_session(
        harness, server, scenario, settings=settings_for(server.origin, other.origin)
    )
    assert status == 302
    assert other.requests == []
    assert len(server.requests) == 1


def test_probe_oversized_declared_body_on_a_session_is_refused(harness: Harness) -> None:
    server = harness.server(respond(200, "OK", b"x" * 5_000))

    async def scenario(session: HttpSession) -> None:
        with pytest.raises(TransportFault) as raised:
            await session.send(at(server, "/big"), deadlines())
        assert raised.value.reason is FaultReason.RESPONSE_TOO_LARGE

    in_session(harness, server, scenario, settings=settings_for(server.origin, cap=1_000))


def test_probe_oversized_chunked_body_on_a_session_is_cut_at_the_cap(harness: Harness) -> None:
    server = harness.server(chunked([b"y" * 800, b"y" * 800, b"y" * 800]))

    async def scenario(session: HttpSession) -> None:
        with pytest.raises(TransportFault) as raised:
            await session.send(at(server, "/big"), deadlines())
        assert raised.value.reason is FaultReason.RESPONSE_TOO_LARGE

    in_session(harness, server, scenario, settings=settings_for(server.origin, cap=1_000))


def test_probe_per_request_cap_is_tighter_than_the_transport_cap(harness: Harness) -> None:
    from trader.adapters.base.transport import HttpRequest

    server = harness.server(respond(200, "OK", b"z" * 500))

    async def scenario(session: HttpSession) -> None:
        request = HttpRequest(origin=server.origin, path="/p", max_response_bytes=100)
        with pytest.raises(TransportFault) as raised:
            await session.send(request, deadlines())
        assert raised.value.reason is FaultReason.RESPONSE_TOO_LARGE

    in_session(harness, server, scenario, settings=settings_for(server.origin, cap=10_000))


def test_probe_gzip_on_a_session_is_refused(harness: Harness) -> None:
    server = harness.server(respond(200, "OK", b"{}", [("Content-Encoding", "gzip")]))

    async def scenario(session: HttpSession) -> None:
        with pytest.raises(TransportFault) as raised:
            await session.send(at(server, "/g"), deadlines())
        assert raised.value.reason is FaultReason.UNSUPPORTED_CONTENT_ENCODING

    in_session(harness, server, scenario)


def test_probe_unused_names_do_not_break_import() -> None:
    assert Behaviour is not None and Conn is not None and respond_raw is not None
