"""E7 actual write contracts on both native implementations; synthetic loopback only."""

import base64
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import unquote

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.contract.transport.conftest import Harness, deadlines, run
from tests.contract.transport.fake_server import (
    by_connection,
    closed_port,
    drop_after_connect,
    keep_alive,
    read_then_close,
    respond,
    silence,
)
from tests.contract.transport.tls_material import TlsMaterial
from trader.adapters.base.transport import (
    Ed25519SigningKey,
    FaultPhase,
    HttpMethod,
    HttpRequest,
    HttpTarget,
    RequestRefusedError,
    RequestSigner,
    Secret,
    SessionTransport,
    TransportFault,
    TransportKind,
    TransportSettings,
)

PATH = "/e7-control"
CANARY = "SYNTHETIC_E7_ONLY_CANARY"


@pytest.fixture(params=[TransportKind.STDLIB, TransportKind.HTTPX2], ids=lambda kind: kind.value)
def write_harness(request: pytest.FixtureRequest) -> Iterator[Harness]:
    harness = Harness(request.param)
    try:
        yield harness
    finally:
        harness.stop()


def settings(
    origin: str,
    method: HttpMethod,
    *,
    path: str = PATH,
    stream: bool = False,
    permitted: bool = True,
) -> TransportSettings:
    targets = (
        frozenset({HttpTarget(origin=origin, method=method, path=path)})
        if permitted
        else frozenset()
    )
    return TransportSettings(
        allowed_origins=frozenset({origin}),
        max_response_bytes=65536,
        max_concurrent_requests=1,
        allow_plaintext_loopback=True,
        write_targets=frozenset() if stream else targets,
        stream_session_targets=targets if stream else frozenset(),
    )


@pytest.mark.parametrize("method", [HttpMethod.POST, HttpMethod.PUT, HttpMethod.DELETE])
@pytest.mark.parametrize("stream", [False, True])
def test_exact_target_sends_one_query_only_request(
    write_harness: Harness, method: HttpMethod, stream: bool
) -> None:
    server = write_harness.server(respond(body=b"{}"))

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, method, stream=stream))
        try:
            response = await transport.send(
                HttpRequest(
                    origin=server.origin, path=PATH, method=method, query=(("value", "a/b + c"),)
                ),
                deadlines(),
            )
            assert response.status == 200
        finally:
            await transport.aclose()

    run(scenario())
    assert len(server.requests) == 1
    observed = server.requests[0]
    assert observed.method == method.value
    assert observed.target == PATH + "?value=a%2Fb%20%2B%20c"
    assert observed.header("connection") == "close"
    assert observed.header("content-length") in {None, "0"}
    assert observed.header("transfer-encoding") is None


@pytest.mark.parametrize("fault", ["empty", "method", "path", "origin"])
def test_unlisted_write_is_refused_before_connect(write_harness: Harness, fault: str) -> None:
    server = write_harness.server(respond())
    other = write_harness.server(respond())
    chosen = settings(server.origin, HttpMethod.POST, permitted=fault != "empty")
    request = HttpRequest(
        origin=other.origin if fault == "origin" else server.origin,
        method=HttpMethod.PUT if fault == "method" else HttpMethod.POST,
        path=PATH + "/other" if fault == "path" else PATH,
    )
    if fault == "origin":
        chosen = TransportSettings(
            **{
                **chosen.model_dump(),
                "allowed_origins": frozenset({server.origin, other.origin}),
                "write_targets": chosen.write_targets,
            }
        )

    async def scenario() -> None:
        transport = write_harness.transport(chosen)
        try:
            with pytest.raises(RequestRefusedError):
                await transport.send(request, deadlines())
        finally:
            await transport.aclose()

    run(scenario())
    assert server.connections == 0
    assert other.connections == 0
    assert not server.requests
    assert not other.requests


def test_kept_session_refuses_even_an_allowlisted_write(write_harness: Harness) -> None:
    server = write_harness.server(respond())

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        assert isinstance(transport, SessionTransport)
        session = transport.open_session(server.origin)
        try:
            with pytest.raises(RequestRefusedError, match="kept session admits reads only"):
                await session.send(
                    HttpRequest(origin=server.origin, path=PATH, method=HttpMethod.POST),
                    deadlines(),
                )
        finally:
            await session.aclose()
            await transport.aclose()

    run(scenario())
    assert server.connections == 0
    assert not server.requests


def test_write_uses_fresh_connection_after_a_kept_get(write_harness: Harness) -> None:
    server = write_harness.server(
        by_connection(
            keep_alive(lambda _request: b"read", serve=1, then=drop_after_connect()),
            respond(body=b"write"),
        )
    )

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        assert isinstance(transport, SessionTransport)
        session = transport.open_session(server.origin)
        try:
            read = await session.send(HttpRequest(origin=server.origin, path="/read"), deadlines())
            assert read.body == b"read"
            write = await transport.send(
                HttpRequest(origin=server.origin, path=PATH, method=HttpMethod.POST), deadlines()
            )
            assert write.body == b"write"
        finally:
            await session.aclose()
            await transport.aclose()

    run(scenario())
    assert [(row.method, row.connection) for row in server.requests] == [("GET", 1), ("POST", 2)]


def test_reset_after_head_never_retries_a_write(write_harness: Harness) -> None:
    server = write_harness.server(read_then_close())

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        try:
            with pytest.raises(TransportFault) as found:
                await transport.send(
                    HttpRequest(origin=server.origin, path=PATH, method=HttpMethod.POST),
                    deadlines(),
                )
            assert found.value.phase is FaultPhase.READ
            assert found.value.request_may_have_been_sent
        finally:
            await transport.aclose()

    run(scenario())
    assert len(server.requests) == 1
    assert server.requests[0].method == "POST"


def test_connect_refusal_is_not_sent(write_harness: Harness) -> None:
    origin = f"http://127.0.0.1:{closed_port()}"

    async def scenario() -> None:
        transport = write_harness.transport(settings(origin, HttpMethod.POST))
        try:
            with pytest.raises(TransportFault) as found:
                await transport.send(
                    HttpRequest(origin=origin, path=PATH, method=HttpMethod.POST), deadlines()
                )
            assert found.value.phase is FaultPhase.CONNECT
            assert not found.value.request_may_have_been_sent
        finally:
            await transport.aclose()

    run(scenario())


def test_read_timeout_after_write_is_uncertain_and_not_retried(write_harness: Harness) -> None:
    server = write_harness.server(silence())

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        try:
            with pytest.raises(TransportFault) as found:
                await transport.send(
                    HttpRequest(origin=server.origin, path=PATH, method=HttpMethod.POST),
                    deadlines(read_ms=100),
                )
            assert found.value.phase is FaultPhase.READ
            assert found.value.request_may_have_been_sent
        finally:
            await transport.aclose()

    run(scenario())
    assert len(server.requests) == 1


def test_unknown_503_is_returned_once_without_resend(write_harness: Harness) -> None:
    server = write_harness.server(
        respond(body=b'{"msg":"Unknown error"}', status=503, reason="Service Unavailable")
    )

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        try:
            response = await transport.send(
                HttpRequest(origin=server.origin, path=PATH, method=HttpMethod.POST), deadlines()
            )
            assert response.status == 503
            assert b"Unknown error" in response.body
        finally:
            await transport.aclose()

    run(scenario())
    assert len(server.requests) == 1
    assert server.requests[0].method == "POST"


@dataclass(frozen=True)
class FixedExchangeTime:
    def signing_timestamp_ms(self) -> int:
        return 1_790_000_000_000


def test_ed25519_signature_covers_actual_transmitted_query_and_key_is_not_logged(
    write_harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    server = write_harness.server(respond())
    private = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    signer = RequestSigner(Ed25519SigningKey(private), Secret(CANARY), FixedExchangeTime(), 3000)
    signed = signer.sign(
        HttpRequest(
            origin=server.origin,
            path=PATH,
            method=HttpMethod.POST,
            query=(("client", "synthetic/a + b"),),
        )
    )
    assert CANARY not in repr(signed)

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        try:
            assert (await transport.send(signed, deadlines())).status == 200
        finally:
            await transport.aclose()

    run(scenario())
    target = server.requests[0].target
    query = target.split("?", 1)[1]
    payload, signature = query.rsplit("&signature=", 1)
    # Signature is percent-encoded by the shared wire encoder, exactly as the server sees it.
    private.public_key().verify(
        base64.b64decode(unquote(signature), validate=True), payload.encode("ascii")
    )
    assert payload.endswith("recvWindow=3000&timestamp=1790000000000")
    assert server.requests[0].header("X-MBX-APIKEY") == CANARY
    assert CANARY not in caplog.text


@pytest.mark.parametrize(
    "fault",
    ["request-method", "target-method", "target-extra", "settings-private", "request-fields"],
)
def test_unchecked_native_models_cannot_gain_a_write_or_leak_validator_payload(
    write_harness: Harness, fault: str
) -> None:
    server = write_harness.server(respond())
    target = HttpTarget(origin=server.origin, method=HttpMethod.POST, path=PATH)
    chosen = settings(server.origin, HttpMethod.POST)
    raw = HttpRequest(
        origin=server.origin,
        method=HttpMethod.POST,
        path=PATH,
        headers=(("X-SYNTHETIC", Secret(CANARY)),),
    )
    if fault == "request-method":
        raw = raw.model_copy(update={"method": "POST"})
    elif fault == "target-method":
        target = target.model_copy(update={"method": "POST"})
        chosen = chosen.model_copy(update={"write_targets": frozenset({target})})
    elif fault == "target-extra":
        object.__setattr__(target, "__pydantic_extra__", {"unexpected": CANARY})
        chosen = chosen.model_copy(update={"write_targets": frozenset({target})})
    elif fault == "settings-private":
        object.__setattr__(chosen, "__pydantic_private__", {"unexpected": CANARY})
    else:
        object.__setattr__(raw, "__pydantic_fields_set__", {"origin", "unknown"})

    async def scenario() -> None:
        transport = write_harness.transport(chosen)
        try:
            with pytest.raises(RequestRefusedError) as found:
                await transport.send(raw, deadlines())
            assert CANARY not in str(found.value)
            assert found.value.__cause__ is None
            assert found.value.__context__ is None
        finally:
            await transport.aclose()

    run(scenario())
    assert not server.requests
    assert server.connections == 0


def test_tls_failure_precedes_any_write_head(
    write_harness: Harness, tls_materials: dict[str, TlsMaterial]
) -> None:
    server = write_harness.server(respond(), tls=tls_materials["wrong_host"])
    base = settings(server.origin, HttpMethod.POST)
    chosen = TransportSettings(
        **{
            **base.model_dump(),
            "trust_anchor_file": tls_materials["wrong_host"].ca_file,
            "write_targets": base.write_targets,
        }
    )

    async def scenario() -> None:
        transport = write_harness.transport(chosen)
        try:
            with pytest.raises(TransportFault) as found:
                await transport.send(
                    HttpRequest(origin=server.origin, method=HttpMethod.POST, path=PATH),
                    deadlines(),
                )
            assert found.value.phase is FaultPhase.CONNECT
            assert not found.value.request_may_have_been_sent
        finally:
            await transport.aclose()

    run(scenario())
    assert not server.requests


def test_signed_write_fault_never_exposes_synthetic_canary(
    write_harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    server = write_harness.server(read_then_close())
    signer = RequestSigner(
        Ed25519SigningKey(Ed25519PrivateKey.from_private_bytes(bytes(range(32)))),
        Secret(CANARY),
        FixedExchangeTime(),
        3000,
    )
    signed = signer.sign(HttpRequest(origin=server.origin, method=HttpMethod.POST, path=PATH))

    async def scenario() -> None:
        transport = write_harness.transport(settings(server.origin, HttpMethod.POST))
        try:
            with pytest.raises(TransportFault) as found:
                await transport.send(signed, deadlines())
            assert found.value.phase is FaultPhase.READ
            assert CANARY not in str(found.value)
            assert CANARY not in repr(found.value)
        finally:
            await transport.aclose()

    run(scenario())
    assert CANARY not in caplog.text
    assert len(server.requests) == 1
