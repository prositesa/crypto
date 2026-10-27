"""E7 actual write contracts on both native implementations; synthetic loopback only."""

import base64
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import unquote

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import BaseModel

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
from tests.unit.transport import test_models as model_cases
from trader.adapters.base.transport import (
    Deadlines,
    Ed25519SigningKey,
    FaultPhase,
    HttpMethod,
    HttpRequest,
    HttpResponse,
    HttpTarget,
    HttpTransport,
    PatternScrubber,
    RequestRefusedError,
    RequestSigner,
    Secret,
    SessionTransport,
    TransportFault,
    TransportKind,
    TransportSettings,
)
from trader.adapters.base.transport import httpx2_transport as httpx_implementation
from trader.adapters.base.transport import stdlib_transport as stdlib_implementation
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport, PhaseTracker
from trader.adapters.base.transport.stdlib_transport import StdlibHttpTransport, _Job
from trader.adapters.base.transport.wire import PreparedRequest, prepare_request
from trader_domain.clock import SystemClock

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
    targets = (HttpTarget(origin=origin, method=method, path=path),) if permitted else ()
    return TransportSettings(
        allowed_origins=frozenset({origin}),
        max_response_bytes=65536,
        max_concurrent_requests=1,
        allow_plaintext_loopback=True,
        write_targets=() if stream else targets,
        stream_session_targets=targets if stream else (),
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


@pytest.mark.parametrize("stale", [False, True])
def test_write_uses_fresh_connection_after_a_kept_get(write_harness: Harness, stale: bool) -> None:
    first = keep_alive(
        lambda observed: b"read" if observed.method == "GET" else b"write",
        serve=1 if stale else None,
        then=drop_after_connect() if stale else None,
    )
    server = write_harness.server(by_connection(first, respond(body=b"write")))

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
    caplog.set_level(logging.DEBUG)
    logging.getLogger("e7.capture.probe").debug("SYNTHETIC_DEBUG_CAPTURE_PROBE")
    assert "SYNTHETIC_DEBUG_CAPTURE_PROBE" in caplog.text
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
        chosen = chosen.model_copy(update={"write_targets": (target,)})
    elif fault == "target-extra":
        object.__setattr__(target, "__pydantic_extra__", {"unexpected": CANARY})
        chosen = chosen.model_copy(update={"write_targets": (target,)})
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
    caplog.set_level(logging.DEBUG)
    logging.getLogger("e7.capture.probe").debug("SYNTHETIC_DEBUG_CAPTURE_PROBE")
    assert "SYNTHETIC_DEBUG_CAPTURE_PROBE" in caplog.text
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


class ReusingStdlib(StdlibHttpTransport):
    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        if request.method is not HttpMethod.GET and self._holders:
            holder = next(iter(self._holders))
            prepared = prepare_request(request, self._settings)
            return await self._run(_Job(prepared, deadlines, self._clock.monotonic_ns()), holder)
        return await super().send(request, deadlines)


class ReusingHttpx(Httpx2Transport):
    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        if request.method is HttpMethod.GET or not self._holders:
            return await super().send(request, deadlines)
        holder = next(iter(self._holders))
        prepared = prepare_request(request, self._settings)

        async def exchange(tracker: PhaseTracker, start_ns: int) -> HttpResponse:
            assert holder.client is not None
            return await self._send_on(holder.client, prepared, deadlines, tracker, start_ns)

        return await self._guarded(prepared, deadlines, exchange)


class LateAdmissionStdlib(StdlibHttpTransport):
    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        await super().send(request, deadlines)
        raise RequestRefusedError("synthetic mutation: admission after I/O")


class LateAdmissionHttpx(Httpx2Transport):
    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        await super().send(request, deadlines)
        raise RequestRefusedError("synthetic mutation: admission after I/O")


def _variant(
    harness: Harness,
    monkeypatch: pytest.MonkeyPatch,
    stdlib: type[StdlibHttpTransport],
    httpx: type[Httpx2Transport],
) -> None:
    chosen = stdlib if harness.kind is TransportKind.STDLIB else httpx

    def factory(config: TransportSettings) -> HttpTransport:
        return chosen(config, SystemClock(), PatternScrubber())

    monkeypatch.setattr(harness, "transport", factory)


def test_meta_default_write_grant_is_killed_by_default_witness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert id(TransportSettings.__init__) == id(BaseModel.__init__)
    original = BaseModel.__init__
    target = HttpTarget(origin="https://fapi.binance.com", method=HttpMethod.POST, path=PATH)

    def grant_default(self: TransportSettings, **data: object) -> None:
        data.setdefault("write_targets", (target,))
        original(self, **data)

    monkeypatch.setattr(TransportSettings, "__init__", grant_default)
    with pytest.raises(AssertionError):
        model_cases.test_e7_write_target_defaults_are_empty_and_are_data_not_authority()


def test_meta_live_connection_reuse_is_killed_by_fresh_connection_witness(
    write_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    _variant(write_harness, monkeypatch, ReusingStdlib, ReusingHttpx)
    with pytest.raises(AssertionError):
        test_write_uses_fresh_connection_after_a_kept_get(write_harness, stale=False)
    assert [(row.method, row.connection) for row in write_harness.servers[-1].requests] == [
        ("GET", 1),
        ("POST", 1),
    ]


def test_meta_connect_uncertainty_is_killed_by_not_sent_witness(
    write_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(TransportFault, "request_may_have_been_sent", property(lambda _fault: True))
    with pytest.raises(AssertionError):
        test_connect_refusal_is_not_sent(write_harness)


def test_meta_admission_after_io_is_killed_by_zero_byte_witness(
    write_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    def grant_late(
        raw: HttpRequest, config: TransportSettings, *, keep_alive: bool = False
    ) -> PreparedRequest:
        if raw.method is not HttpMethod.GET:
            target = HttpTarget(origin=raw.origin, method=raw.method, path=raw.path)
            config = config.model_copy(
                update={"write_targets": (target,), "stream_session_targets": ()}
            )
        return prepare_request(raw, config, keep_alive=keep_alive)

    monkeypatch.setattr(stdlib_implementation, "prepare_request", grant_late)
    monkeypatch.setattr(httpx_implementation, "prepare_request", grant_late)
    _variant(write_harness, monkeypatch, LateAdmissionStdlib, LateAdmissionHttpx)
    with pytest.raises(AssertionError):
        test_unlisted_write_is_refused_before_connect(write_harness, "empty")
    assert len(write_harness.servers[-2].requests) == 1
    assert write_harness.servers[-2].requests[0].method == "POST"
