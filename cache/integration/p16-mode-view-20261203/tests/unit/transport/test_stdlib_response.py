"""The stdlib implementation's response class (SAFE-06): the raw version token and interim skipping.

``http.client`` is fed bytes through a loopback ``socketpair`` (no network), so these tests state
what ``_WireResponse`` hands to the shared head check, independently of the transport around it.
"""

import http.client
import socket
from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from trader.adapters.base.transport import FaultReason, TransportFault
from trader.adapters.base.transport.stdlib_transport import _version_token, _WireResponse
from trader.adapters.base.transport.wire import ResponseHead, check_response_head

BODY = b"Content-Length: 2\r\n\r\nok"


@contextmanager
def begun[R: http.client.HTTPResponse](data: bytes, response_class: type[R]) -> Iterator[R]:
    """A response of ``response_class`` that has read the head in ``data``."""
    server, client = socket.socketpair()
    try:
        server.sendall(data)
        server.shutdown(socket.SHUT_WR)
        response = response_class(client)
        try:
            response.begin()
            yield response
        finally:
            response.close()
    finally:
        client.close()
        server.close()


def wire_response(data: bytes) -> _WireResponse:
    """The ``_WireResponse`` for ``data``, closed: its status, reason, headers and version stay."""
    with begun(data, _WireResponse) as response:
        return response


@pytest.mark.parametrize("token", ["HTTP/1.0", "HTTP/1.1", "HTTP/1.2", "HTTP/0.9"])
def test_the_version_token_is_kept_as_the_peer_wrote_it(token: str) -> None:
    response = wire_response(f"{token} 200 OK\r\n".encode("ascii") + BODY)
    assert response.wire_version == token
    assert _version_token(response) == token


def test_http_client_alone_would_have_hidden_the_token() -> None:
    # The reason _WireResponse exists: the stock class reduces HTTP/1.2 to 11 and HTTP/0.9 to 10.
    with begun(b"HTTP/1.2 200 OK\r\n" + BODY, http.client.HTTPResponse) as response:
        assert response.version == 11
    with begun(b"HTTP/0.9 200 OK\r\n" + BODY, http.client.HTTPResponse) as response:
        assert response.version == 10


def test_an_unknown_major_version_is_still_refused_by_http_client_itself() -> None:
    with (
        pytest.raises(http.client.UnknownProtocol),
        begun(b"HTTP/2.0 200 OK\r\n" + BODY, _WireResponse),
    ):
        pass


@pytest.mark.parametrize("interim", [b"100 Continue", b"102 Processing", b"103 Early Hints"])
def test_an_interim_response_is_read_past(interim: bytes) -> None:
    data = b"HTTP/1.1 " + interim + b"\r\nLink: </a>\r\n\r\nHTTP/1.1 200 OK\r\nX-F: 1\r\n" + BODY
    response = wire_response(data)
    assert (response.status, response.reason) == (200, "OK")
    assert response.getheaders() == [("X-F", "1"), ("Content-Length", "2")]
    assert response.wire_version == "HTTP/1.1"


def test_several_interim_responses_are_read_past_and_the_last_version_is_kept() -> None:
    data = b"HTTP/1.1 102 P\r\n\r\nHTTP/1.1 103 E\r\n\r\nHTTP/1.0 200 OK\r\n" + BODY
    response = wire_response(data)
    assert response.status == 200
    assert response.wire_version == "HTTP/1.0"


def test_101_is_not_read_past_so_the_head_check_can_refuse_it() -> None:
    response = wire_response(b"HTTP/1.1 101 Switching Protocols\r\nConnection: close\r\n\r\n")
    assert response.status == 101


def test_a_status_the_class_cannot_judge_is_passed_on_for_the_head_check() -> None:
    response = wire_response(b"HTTP/1.1 999 Odd\r\n" + BODY)
    assert response.status == 999


def test_a_response_that_is_not_a_wire_response_has_no_version_and_is_refused() -> None:
    with begun(b"HTTP/1.1 200 OK\r\n" + BODY, http.client.HTTPResponse) as response:
        token = _version_token(response)
    assert token == ""
    head = ResponseHead(token, 200, "OK", (("Content-Length", "2"),))
    with pytest.raises(TransportFault) as caught:
        check_response_head(head, 100, "GET https://h/x params=[]")
    assert caught.value.reason is FaultReason.MALFORMED_RESPONSE
