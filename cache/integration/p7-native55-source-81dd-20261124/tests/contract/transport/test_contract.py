"""HttpTransport contract suite (ARCHITECTURE.md AR-D-06, AR-RV-06): one suite, two implementations.

Every test runs against ``httpx2`` and against stdlib ``http.client`` (the ``harness`` fixture) on
a loopback fault-injecting server. The EXPECTED phase and class of each case below are written
here, from AR-D-06 and EXECUTION.md EX-41, and are never derived from the implementation under
test. Where the operating system may legitimately show a peer close as an orderly EOF or as a
reset (the two are indistinguishable to a client after the request is written), the expected
REASON is a set and the phase and class are still exact.

Scripted response bodies are SYNTHETIC, worded after the documented error texts (BX-ERR-01..06);
none was captured from the exchange.
"""

from pathlib import Path

import pytest

from tests.contract.transport.conftest import (
    CAP_BYTES,
    Harness,
    deadlines,
    get,
    run,
    settings_for,
)
from tests.contract.transport.fake_server import (
    Behaviour,
    Conn,
    LoopbackServer,
    chunked,
    closed_port,
    drop_after_connect,
    drop_mid_body,
    echo_head,
    garbage,
    plaintext_to_tls_client,
    reset_after_read,
    respond,
    silence,
    trickle,
)
from tests.contract.transport.tls_material import TlsMaterial, hashed_ca_directory
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    HttpRequest,
    HttpResponse,
    RequestRefusedError,
    Secret,
    TransportClosedError,
    TransportFault,
)

PEER_GONE = {FaultReason.PEER_CLOSED, FaultReason.CONNECTION_RESET}


def fetch(
    harness: Harness,
    server: LoopbackServer,
    request: HttpRequest | None = None,
    **overrides: int,
) -> HttpResponse:
    """One request against ``server`` through a fresh transport of the implementation."""

    async def go() -> HttpResponse:
        transport = harness.transport(settings_for(server.origin))
        try:
            return await transport.send(request or get(server.origin), deadlines(**overrides))
        finally:
            await transport.aclose()

    return run(go())


def fault_of(
    harness: Harness,
    server: LoopbackServer,
    request: HttpRequest | None = None,
    **overrides: int,
) -> TransportFault:
    """The fault that ``fetch`` raises."""
    with pytest.raises(TransportFault) as caught:
        fetch(harness, server, request, **overrides)
    return caught.value


# --- a response is a response ----------------------------------------------------------------


def test_a_200_response_is_returned_whole(harness: Harness) -> None:
    server = harness.server(
        respond(body=b'{"serverTime":1}', headers=[("X-Test", "a"), ("X-Test", "b")])
    )
    response = fetch(harness, server)
    assert response.status == 200
    assert response.reason == "OK"
    assert response.http_version == "HTTP/1.1"
    assert response.body == b'{"serverTime":1}'
    assert response.header("content-type") == "application/json"
    assert response.header_values("x-test") == ("a", "b")
    assert response.elapsed_ms >= 0
    assert len(server.requests) == 1


NON_2XX = [
    (400, "Bad Request", b'{"code":-1102,"msg":"Mandatory parameter was not sent."}'),
    (
        401,
        "Unauthorized",
        b'{"code":-2015,"msg":"Invalid API-key, IP, or permissions for action."}',
    ),
    (403, "Forbidden", b"WAF limit"),
    (404, "Not Found", b""),
    (
        408,
        "Request Timeout",
        b'{"code":-1007,"msg":"Timeout waiting for response from backend server."}',
    ),
    (418, "I'm a teapot", b'{"code":-1003,"msg":"Way too many requests; IP banned."}'),
    (429, "Too Many Requests", b'{"code":-1003,"msg":"Too many requests."}'),
    (500, "Internal Server Error", b'{"code":-1000,"msg":"An unknown error occured."}'),
    (502, "Bad Gateway", b""),
    (503, "Service Unavailable", b"Unknown error, please check your request or try again later."),
    (503, "Service Unavailable.", b"Service Unavailable."),
]


@pytest.mark.parametrize(("status", "reason", "body"), NON_2XX)
def test_non_2xx_is_a_response_with_its_body_and_is_never_retried(
    harness: Harness, status: int, reason: str, body: bytes
) -> None:
    server = harness.server(respond(status, reason, body))
    response = fetch(harness, server)
    assert response.status == status
    assert response.reason == reason
    assert response.body == body
    assert server.connections == 1
    assert len(server.requests) == 1


def test_a_retry_after_header_is_not_obeyed_by_the_seam(harness: Harness) -> None:
    server = harness.server(respond(429, "Too Many Requests", b"{}", [("Retry-After", "1")]))
    response = fetch(harness, server)
    assert response.status == 429
    assert response.header("retry-after") == "1"
    assert server.connections == 1


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_returned_and_never_followed(harness: Harness, status: int) -> None:
    target = harness.server(respond(body=b"you should not be here"))
    origin = harness.server(
        respond(status, "Moved", b"", [("Location", f"{target.origin}/elsewhere")])
    )

    async def go() -> HttpResponse:
        transport = harness.transport(settings_for(origin.origin, target.origin))
        try:
            return await transport.send(get(origin.origin), deadlines())
        finally:
            await transport.aclose()

    response = run(go())
    assert response.status == status
    assert response.header("location") == f"{target.origin}/elsewhere"
    assert len(origin.requests) == 1
    assert target.connections == 0


def test_a_relative_redirect_is_not_followed_either(harness: Harness) -> None:
    server = harness.server(respond(302, "Found", b"", [("Location", "/other")]))
    response = fetch(harness, server)
    assert response.status == 302
    assert len(server.requests) == 1


def test_a_chunked_body_is_decoded(harness: Harness) -> None:
    server = harness.server(chunked([b"hello ", b"chunked ", b"world"]))
    assert fetch(harness, server).body == b"hello chunked world"


def test_a_body_of_exactly_the_cap_is_accepted(harness: Harness) -> None:
    server = harness.server(respond(body=b"x" * CAP_BYTES))
    assert len(fetch(harness, server).body) == CAP_BYTES


# --- what goes on the wire -------------------------------------------------------------------


def test_the_request_on_the_wire_is_http_1_1_with_exactly_the_documented_headers(
    harness: Harness,
) -> None:
    server = harness.server(echo_head())
    fetch(harness, server)
    (seen,) = server.requests
    assert seen.method == "GET"
    assert seen.target == "/x"
    assert seen.version == "HTTP/1.1"
    assert seen.header_names == {"host", "user-agent", "accept", "accept-encoding", "connection"}
    assert seen.header("host") == f"127.0.0.1:{server.port}"
    assert seen.header("accept-encoding") == "identity"
    assert seen.header("connection") == "close"
    assert seen.header("accept") == "application/json"
    assert seen.header("user-agent") == "trader-desktop"


def test_caller_headers_arrive_unchanged_and_secret_ones_are_unwrapped(harness: Harness) -> None:
    server = harness.server(echo_head())
    request = HttpRequest(
        origin=server.origin,
        path="/x",
        headers=(("X-MBX-APIKEY", Secret("canary-key-0123456789")), ("X-Extra", "1")),
    )
    fetch(harness, server, request)
    (seen,) = server.requests
    assert seen.header("x-mbx-apikey") == "canary-key-0123456789"
    assert seen.header("x-extra") == "1"
    assert seen.header_names == {
        "host", "user-agent", "accept", "accept-encoding", "connection", "x-mbx-apikey", "x-extra",
    }  # fmt: skip


# What both implementations must write on the request line for these pairs (RFC 3986 unreserved
# characters stay, everything else is %XX of the UTF-8 bytes in upper case, a space is %20).
QUERY_TARGET = (
    "/fapi/v1/x?symbol=BTCUSDT&a.b-c_d=c%26d%3De%20f&u=%C3%A9%E2%82%AC&empty=&plus=%2B%2F%3D"
    "&tilde=~-_.&hash=%23%3F%25"
)
QUERY_PAIRS = (
    ("symbol", "BTCUSDT"),
    ("a.b-c_d", "c&d=e f"),
    ("u", "é€"),
    ("empty", ""),
    ("plus", "+/="),
    ("tilde", "~-_."),
    ("hash", "#?%"),
)


def test_the_query_is_written_exactly_as_documented(harness: Harness) -> None:
    server = harness.server(echo_head())
    request = HttpRequest(origin=server.origin, path="/fapi/v1/x", query=QUERY_PAIRS)
    fetch(harness, server, request)
    assert server.requests[0].target == QUERY_TARGET


def test_a_non_ascii_symbol_is_percent_encoded_as_utf_8(harness: Harness) -> None:
    server = harness.server(echo_head())
    request = HttpRequest(origin=server.origin, path="/x", query=(("symbol", "币USDT"),))
    fetch(harness, server, request)
    assert server.requests[0].target == "/x?symbol=%E5%B8%81USDT"


def test_each_request_uses_its_own_connection_and_no_cookie_survives(harness: Harness) -> None:
    server = harness.server(respond(headers=[("Set-Cookie", "session=abc123; Path=/")]))

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))
        try:
            await transport.send(get(server.origin), deadlines())
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    run(go())
    assert server.connections == 2
    assert [r.header("cookie") for r in server.requests] == [None, None]


# --- local refusals: nothing reaches the network ---------------------------------------------


def test_an_origin_outside_the_allow_list_is_refused_before_any_connection(
    harness: Harness,
) -> None:
    allowed = harness.server(respond())
    foreign = harness.server(respond())

    async def go() -> None:
        transport = harness.transport(settings_for(allowed.origin))
        try:
            await transport.send(get(foreign.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(RequestRefusedError):
        run(go())
    assert foreign.connections == 0
    assert allowed.connections == 0


def test_a_closed_transport_refuses_new_requests_and_closes_twice_quietly(
    harness: Harness,
) -> None:
    server = harness.server(respond())

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))
        await transport.aclose()
        await transport.aclose()
        await transport.send(get(server.origin), deadlines())

    with pytest.raises(TransportClosedError):
        run(go())
    assert server.connections == 0


# --- faults: the phase and class are fixed here ----------------------------------------------


def test_a_refused_connect_is_a_connect_fault_and_never_a_sent_request(harness: Harness) -> None:
    origin = f"http://127.0.0.1:{closed_port()}"

    async def go() -> None:
        transport = harness.transport(settings_for(origin))
        try:
            await transport.send(get(origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    fault = caught.value
    assert fault.phase is FaultPhase.CONNECT
    assert fault.fault_class is FaultClass.RESET
    assert fault.reason is FaultReason.CONNECTION_REFUSED
    assert fault.request_may_have_been_sent is False


def test_a_drop_right_after_connect_is_a_read_fault(harness: Harness) -> None:
    server = harness.server(drop_after_connect())
    fault = fault_of(harness, server)
    assert fault.phase is FaultPhase.READ
    assert fault.fault_class is FaultClass.RESET
    assert fault.reason in PEER_GONE
    assert fault.request_may_have_been_sent is True
    assert server.connections == 1


def test_a_drop_in_the_middle_of_the_body_is_a_read_fault(harness: Harness) -> None:
    server = harness.server(drop_mid_body())
    fault = fault_of(harness, server)
    assert fault.phase is FaultPhase.READ
    assert fault.fault_class is FaultClass.RESET
    assert fault.reason in PEER_GONE
    assert server.connections == 1


def test_silence_until_the_read_deadline_is_a_read_timeout(harness: Harness) -> None:
    server = harness.server(silence())
    fault = fault_of(harness, server, read_ms=300)
    assert fault.phase is FaultPhase.READ
    assert fault.fault_class is FaultClass.TIMEOUT
    assert server.connections == 1
    assert len(server.requests) == 1


def test_a_reset_after_the_request_was_fully_written_is_a_read_fault(harness: Harness) -> None:
    server = harness.server(reset_after_read())
    fault = fault_of(harness, server)
    assert fault.phase is FaultPhase.READ
    assert fault.fault_class is FaultClass.RESET
    assert server.connections == 1
    assert len(server.requests) == 1


def test_bytes_that_are_not_http_are_a_read_protocol_fault(harness: Harness) -> None:
    server = harness.server(garbage())
    fault = fault_of(harness, server)
    assert fault.phase is FaultPhase.READ
    assert fault.fault_class is FaultClass.PROTOCOL
    assert fault.reason is FaultReason.MALFORMED_RESPONSE


def test_a_trickling_body_ends_at_the_total_deadline_not_the_read_deadline(
    harness: Harness,
) -> None:
    # One byte every 50 ms never trips the 400 ms read deadline; the 1 s total deadline must.
    server = harness.server(trickle(0.05, 1_000))
    fault = fault_of(harness, server, read_ms=400, total_ms=1_000)
    assert fault.phase is FaultPhase.READ
    assert fault.fault_class is FaultClass.TIMEOUT
    assert server.connections == 1


def test_a_body_without_framing_is_refused_because_truncation_would_be_invisible(
    harness: Harness,
) -> None:
    def close_delimited() -> Behaviour:
        def behave(conn: Conn) -> None:
            if conn.read_head() is not None:
                conn.send(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nno length here")
            conn.close()

        return behave

    server = harness.server(close_delimited())
    fault = fault_of(harness, server)
    assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.PROTOCOL)
    assert fault.reason is FaultReason.MALFORMED_RESPONSE


# --- the size cap and the content encoding ---------------------------------------------------


def test_a_declared_length_above_the_cap_is_refused(harness: Harness) -> None:
    server = harness.server(respond(body=b"x" * (CAP_BYTES + 1)))
    fault = fault_of(harness, server)
    assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.PROTOCOL)
    assert fault.reason is FaultReason.RESPONSE_TOO_LARGE


def test_a_chunked_body_that_grows_past_the_cap_is_refused(harness: Harness) -> None:
    server = harness.server(chunked([b"x" * (CAP_BYTES // 2), b"y" * (CAP_BYTES // 2 + 1)]))
    fault = fault_of(harness, server)
    assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.PROTOCOL)
    assert fault.reason is FaultReason.RESPONSE_TOO_LARGE


def test_a_tighter_cap_on_the_request_wins_over_the_settings(harness: Harness) -> None:
    server = harness.server(respond(body=b"x" * 100))
    request = HttpRequest(origin=server.origin, path="/x", max_response_bytes=99)
    fault = fault_of(harness, server, request)
    assert fault.reason is FaultReason.RESPONSE_TOO_LARGE


def test_a_hostile_response_head_is_refused_the_same_way_by_both(harness: Harness) -> None:
    many = harness.server(respond(headers=[(f"X-Flood-{i}", "1") for i in range(150)]))
    bulky = harness.server(respond(headers=[(f"X-Bulk-{i}", "v" * 4_000) for i in range(20)]))
    for server in (many, bulky):
        fault = fault_of(harness, server)
        assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.PROTOCOL)
        assert fault.reason is FaultReason.MALFORMED_RESPONSE


def test_a_compressed_response_is_refused_not_decoded(harness: Harness) -> None:
    server = harness.server(
        respond(body=b"\x1f\x8b not really gzip", headers=[("Content-Encoding", "gzip")])
    )
    fault = fault_of(harness, server)
    assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.PROTOCOL)
    assert fault.reason is FaultReason.UNSUPPORTED_CONTENT_ENCODING


# --- TLS: verification is on and cannot be turned off ----------------------------------------


def test_a_server_certificate_from_an_unknown_authority_is_a_connect_tls_fault(
    harness: Harness, tls_materials: dict[str, TlsMaterial]
) -> None:
    server = harness.server(respond(), tls=tls_materials["good"])

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))  # system trust store only
        try:
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.phase is FaultPhase.CONNECT
    assert caught.value.fault_class is FaultClass.TLS
    assert caught.value.reason is FaultReason.TLS_CERTIFICATE_REJECTED
    assert server.requests == []


def test_a_trusted_certificate_for_the_right_host_works(
    harness: Harness, tls_materials: dict[str, TlsMaterial]
) -> None:
    material = tls_materials["good"]
    server = harness.server(respond(body=b"secure"), tls=material)

    async def go() -> HttpResponse:
        transport = harness.transport(
            settings_for(server.origin, trust_anchor_file=material.ca_file)
        )
        try:
            return await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    response = run(go())
    assert response.body == b"secure"
    assert len(server.requests) == 1


@pytest.mark.parametrize("served", ["wrong_host", "other_ca"])
def test_a_certificate_that_fails_verification_is_a_tls_fault_even_with_a_trust_anchor(
    harness: Harness, tls_materials: dict[str, TlsMaterial], served: str
) -> None:
    server = harness.server(respond(), tls=tls_materials[served])

    async def go() -> None:
        transport = harness.transport(
            settings_for(server.origin, trust_anchor_file=tls_materials["good"].ca_file)
        )
        try:
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert (caught.value.phase, caught.value.fault_class) == (FaultPhase.CONNECT, FaultClass.TLS)
    assert server.requests == []


def test_a_plaintext_server_on_a_tls_origin_is_a_connect_tls_fault(
    harness: Harness, tls_materials: dict[str, TlsMaterial]
) -> None:
    server = harness.server(plaintext_to_tls_client())
    origin = f"https://127.0.0.1:{server.port}"

    async def go() -> None:
        transport = harness.transport(
            settings_for(origin, trust_anchor_file=tls_materials["good"].ca_file)
        )
        try:
            await transport.send(get(origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert (caught.value.phase, caught.value.fault_class) == (FaultPhase.CONNECT, FaultClass.TLS)
    assert caught.value.request_may_have_been_sent is False


def test_the_ssl_cert_file_variable_adds_no_trust_anchor(
    harness: Harness,
    tls_materials: dict[str, TlsMaterial],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The system trust is the Debian CA bundle only (tls.py): SSL_CERT_FILE and SSL_CERT_DIR,
    pointed at the CA of the server, add nothing. The directory holds that CA under its
    subject-hash name, so OpenSSL's default paths WOULD find it there (tests/unit/transport/
    test_wire_and_tls.py proves both variables work on a default-paths context)."""
    server = harness.server(respond(), tls=tls_materials["good"])
    ca_file = tls_materials["good"].ca_file
    monkeypatch.setenv("SSL_CERT_FILE", str(ca_file))
    monkeypatch.setenv("SSL_CERT_DIR", str(hashed_ca_directory(tmp_path / "hashed", ca_file)))

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))  # system trust, no anchor
        try:
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.fault_class is FaultClass.TLS
    assert server.requests == []


def test_a_trust_anchor_file_makes_the_ssl_cert_file_variable_irrelevant(
    harness: Harness, tls_materials: dict[str, TlsMaterial], monkeypatch: pytest.MonkeyPatch
) -> None:
    server = harness.server(respond(), tls=tls_materials["other_ca"])
    monkeypatch.setenv("SSL_CERT_FILE", str(tls_materials["other_ca"].ca_file))

    async def go() -> None:
        transport = harness.transport(
            settings_for(server.origin, trust_anchor_file=tls_materials["good"].ca_file)
        )
        try:
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.fault_class is FaultClass.TLS


# --- no proxy surprises ----------------------------------------------------------------------


def test_proxy_variables_in_the_environment_are_ignored(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    proxy = harness.server(respond(body=b"I am the proxy"))
    direct = harness.server(respond(body=b"direct"))
    for name in (
        "HTTP_PROXY",
        "http_proxy",
        "HTTPS_PROXY",
        "https_proxy",
        "ALL_PROXY",
        "all_proxy",
    ):
        monkeypatch.setenv(name, proxy.origin)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    assert fetch(harness, direct).body == b"direct"
    assert proxy.connections == 0
