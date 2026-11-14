"""Public watchdog through real ASGI/Unix Core and original current health.

Ordinary Linux UID expectations are DATA, supplied by the existing finite HTTP
fixture. These controls grant no1001/1002/1003, installed cohort or TLS proof.
The actual HealthState and an unstarted real MarketHub produce every positive.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import sys
from collections.abc import Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import BaseModel
from pydantic_core import SchemaValidator

from tests.unit.dash import test_http_reads as reads
from tests.unit.marketdata.hubrig import HubRig, make_hub
from tests.unit.service.test_app import make_ports
from trader.marketdata.session import MarketHub
from trader.sys.service import app as service_app
from trader.sys.service import server
from trader_dash import app, core
from trader_dash.devices import CustodyHeldError
from trader_dash.security import AdmissionRefusedError, PortalSecurity
from trader_domain import canonical_json as canonical_source
from trader_domain import health_wire as wire
from trader_domain.canonical_json import canonical_bytes
from trader_domain.market_quality import aggregate_global, excluded_verdict

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from types import CodeType, FrameType, FunctionType

    from starlette.types import Message, Receive, Scope, Send


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")

HOST = ((b"host", b"172.31.0.2:8443"),)


@dataclass(frozen=True)
class Probe:
    method: str = "GET"
    target: str = "/healthz"
    body: bytes = b""
    headers: tuple[tuple[bytes, bytes], ...] = HOST
    scheme: str = "https"
    client: str | None = "172.31.0.1"


@dataclass(frozen=True)
class HealthData:
    http: reads.HTTPData
    rig: HubRig
    state: service_app.HealthState


def health_producers() -> tuple[HubRig, service_app.HealthState]:
    """Call synchronously: make_hub's owned Clock setup uses asyncio.run."""
    rig = make_hub()
    ports = make_ports([], clock=rig.clock, vault_state="KEY_MISSING")
    return rig, service_app.HealthState(ports)


@asynccontextmanager
async def health_data(
    tmp_path: Path,
    patch: pytest.MonkeyPatch,
    rig: HubRig,
    state: service_app.HealthState,
) -> AsyncIterator[HealthData]:
    async with reads.http_data(tmp_path, patch) as value:
        native = value.native.service
        previous_hub, previous_health = native._hub, native._health
        native._hub, native._health = rig.hub, state.read
        try:
            assert type(native) is server.CoreServer
            assert type(native._hub) is MarketHub
            assert getattr(native._health, "__self__", None) is state
            yield HealthData(value, rig, state)
        finally:
            native._hub, native._health = previous_hub, previous_health
        assert native._hub is previous_hub
        assert native._health is previous_health


async def probe(
    value: HealthData,
    options: Probe | None = None,
    *,
    delivery: Send | None = None,
    receiver: Receive | None = None,
) -> reads.Result:
    options = Probe() if options is None else options
    path, _separator, query = options.target.partition("?")
    sent: list[Message] = []
    consumed = False

    async def receive() -> Message:
        nonlocal consumed
        if receiver is not None:
            return await receiver()
        if consumed:
            return {"type": "http.disconnect"}
        consumed = True
        return {"type": "http.request", "body": options.body, "more_body": False}

    async def send(message: Message) -> None:
        if delivery is not None:
            await delivery(message)
        sent.append(message)

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": options.method,
        "scheme": options.scheme,
        "path": path,
        "raw_path": path.encode("ascii"),
        "root_path": "",
        "query_string": query.encode("ascii"),
        "headers": list(options.headers),
        "client": None if options.client is None else (options.client, 53000),
        "server": ("172.31.0.2", 8443),
    }
    await value.http.application(scope, receive, send)
    return reads.Result(sent)


@dataclass
class HealthTrace:
    requests: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    health_calls: int = 0
    hub_calls: int = 0


@contextmanager
def original_health_trace(
    value: HealthData,
    hook: Callable[[FrameType, str, object], None] | None = None,
) -> Iterator[HealthTrace]:
    """Observe original synchronous producers, not a replacement health reply."""
    previous = sys.getprofile()
    read_code = service_app.HealthState.read.__code__
    hub_code = MarketHub.health.__code__
    native_code = server.CoreServer._public_request.__code__
    trace = HealthTrace()

    def observe(frame: FrameType, event: str, result: object) -> None:
        owner = frame.f_locals.get("self")
        if frame.f_code is native_code and owner is value.http.native.service:
            native = frame.f_locals.get("request")
            if type(native) is wire.HealthRequest and native.request_id not in trace.requests:
                trace.requests.append(native.request_id)
        if frame.f_code is read_code and owner is value.state:
            if event == "call":
                trace.health_calls += 1
            elif event == "return" and type(result) is wire.CoreHealth:
                trace.states.append(result.service_state)
        if frame.f_code is hub_code and owner is value.rig.hub and event == "call":
            trace.hub_calls += 1
        if hook is not None:
            hook(frame, event, result)

    sys.setprofile(observe)
    try:
        yield trace
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


def empty_health(reply: reads.Result, status: int) -> None:
    assert reply.status == status
    assert reply.body == b""
    assert reply.headers[b"cache-control"] == b"no-store"
    assert reply.headers[b"content-length"] == b"0"
    assert b"set-cookie" not in reply.headers
    assert len([row for row in reply.messages if row["type"] == "http.response.start"]) == 1


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_unpaired_watchdog_health_reaches_real_current_core_without_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            before = value.http.observation()
            with original_health_trace(value) as trace:
                reply = await probe(value, Probe(method=method))
            empty_health(reply, 200)
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
            assert trace.states == ["RUNNING"]
            assert value.http.observation() == before
            assert rig.events == []
            assert value.http.native.client._cleanup is None
            assert not value.http.native.client._busy

    asyncio.run(run())


def test_each_probe_rereads_original_lifecycle_without_caching_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            before = value.http.observation()
            with original_health_trace(value) as trace:
                empty_health(await probe(value), 503)
                state.service_state = "RUNNING"
                empty_health(await probe(value), 200)
                state.service_state = "STOPPING"
                empty_health(await probe(value, Probe(method="HEAD")), 503)
                state.service_state = "RUNNING"
                empty_health(await probe(value), 200)
            assert trace.states == ["STARTING", "RUNNING", "STOPPING", "RUNNING"]
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 4
            assert len(set(trace.requests)) == 4
            assert value.http.observation() == before
            assert rig.events == []

    asyncio.run(run())


@pytest.mark.parametrize("client", ["172.31.0.1", "203.0.113.7"])
def test_public_watchdog_does_not_admit_unpaired_private_reads_or_disable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            before = value.http.observation()
            with original_health_trace(value) as trace:
                empty_health(await probe(value, Probe(client=client)), 200)
                private = await probe(value, Probe(target=reads.PATH, client=client))
                write = await probe(
                    value,
                    Probe(method="POST", target=reads.PATH + "/disable", client=client),
                )
            assert private.status == write.status == 403
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
            assert value.http.observation() == before

    asyncio.run(run())


def malformed_probe(fault: str) -> Probe:
    return {
        "host": Probe(headers=((b"host", b"foreign.invalid:8443"),)),
        "missing_host": Probe(headers=()),
        "duplicate_host": Probe(headers=(*HOST, *HOST)),
        "duplicate_cookie": Probe(headers=(*HOST, (b"cookie", b"a"), (b"cookie", b"b"))),
        "query": Probe(target="/healthz?detail=1"),
        "body": Probe(body=b"foreign-health-body"),
        "length": Probe(headers=(*HOST, (b"content-length", b"1"))),
        "transfer": Probe(headers=(*HOST, (b"transfer-encoding", b"chunked"))),
        "method": Probe(method="POST"),
        "scheme": Probe(scheme="http"),
        "client": Probe(client=None),
        "header_name": Probe(headers=(*HOST, (b"invalid header", b"data"))),
    }[fault]


@pytest.mark.parametrize(
    ("fault", "status"),
    [
        ("host", 400),
        ("missing_host", 400),
        ("duplicate_host", 400),
        ("duplicate_cookie", 400),
        ("query", 400),
        ("body", 400),
        ("length", 400),
        ("transfer", 400),
        ("method", 405),
        ("scheme", 400),
        ("client", 400),
        ("header_name", 400),
    ],
)
def test_health_metadata_refusals_precede_any_native_health_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str, status: int
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            with original_health_trace(value) as trace:
                reply = await probe(value, malformed_probe(fault))
            assert reply.status == status
            assert reply.headers[b"cache-control"] == b"no-store"
            assert trace.requests == trace.states == []
            assert trace.health_calls == trace.hub_calls == 0
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def corrupt_frame(raw: bytes, fault: str) -> bytes:
    if fault == "oversize":
        return (wire.MAX_FRAME_BYTES + 1).to_bytes(wire.FRAME_HEADER_BYTES, "big")
    if fault == "truncated":
        return raw[:-1]
    if fault == "trailing":
        return raw + b"x"
    body = json.loads(raw[wire.FRAME_HEADER_BYTES :])
    if fault == "request_id":
        body["request_id"] = "0" * 32 if body["request_id"] != "0" * 32 else "1" * 32
    elif fault == "version":
        body["v"] = 2
    elif fault == "state":
        body["health"]["service_state"] = "FOREIGN"
    elif fault == "error":
        return wire.encode_reply(
            wire.ErrorReply(v=1, request_id=body["request_id"], verb="error", code="UNAVAILABLE")
        )
    payload = canonical_bytes(body)
    if fault == "noncanonical":
        payload = payload.replace(b"{", b"{ ", 1)
    return len(payload).to_bytes(wire.FRAME_HEADER_BYTES, "big") + payload


@pytest.mark.parametrize(
    "fault",
    [
        "request_id",
        "version",
        "state",
        "error",
        "noncanonical",
        "oversize",
        "truncated",
        "trailing",
    ],
)
def test_original_core_health_wire_corruption_never_becomes_empty_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            installed: list[str] = []
            code = server.CoreServer._send.__code__
            with monkeypatch.context() as changed:

                def at_send(frame: FrameType, event: str, _result: object) -> None:
                    if event != "call" or frame.f_code is not code or installed:
                        return
                    if frame.f_locals.get("self") is not value.http.native.service:
                        return
                    if type(frame.f_locals.get("reply")) is not wire.HealthReply:
                        return
                    writer = frame.f_locals["writer"]
                    assert isinstance(writer, asyncio.StreamWriter)
                    original = writer.write

                    def altered(raw: bytes) -> None:
                        installed.append("ACTUAL_HEALTH_FRAME")
                        original(corrupt_frame(raw, fault))

                    changed.setattr(writer, "write", altered)

                with original_health_trace(value, at_send) as trace:
                    reply = await probe(value)
            empty_health(reply, 503)
            assert installed == ["ACTUAL_HEALTH_FRAME"]
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
            assert trace.states == ["RUNNING"]
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_real_health_producer_error_is_empty503_and_genuine_producer_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            calls: list[str] = []
            before = value.http.observation()

            def failed_grade() -> None:
                calls.append("ORIGINAL_HEALTH_STORE_READ")
                raise RuntimeError("private synthetic store failure DATA")

            with monkeypatch.context() as changed:
                changed.setattr(state.ports.store, "grade", failed_grade)
                with original_health_trace(value) as trace:
                    reply = await probe(value)
            empty_health(reply, 503)
            assert calls == ["ORIGINAL_HEALTH_STORE_READ"]
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
            assert trace.states == []
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


@pytest.mark.parametrize("target", ["health_http_request", "health_http_state", "decode_reply"])
def test_changed_defining_health_source_refuses_with_zero_foreign_calls_then_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            calls: list[str] = []
            before = value.http.observation()

            def foreign(*_args: object, **_kwargs: object) -> str:
                calls.append("FOREIGN_HEALTH_SOURCE_DATA")
                return "RUNNING"

            with monkeypatch.context() as changed:
                changed.setattr(wire, target, foreign)
                with original_health_trace(value) as trace:
                    reply = await probe(value)
            empty_health(reply, 503)
            assert calls == []
            assert trace.requests == []
            assert trace.health_calls == trace.hub_calls == 0
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


async def original_health_frame(value: HealthData) -> tuple[bytes, str]:
    frames: list[bytes] = []
    code = wire.encode_reply.__code__

    def encoded(frame: FrameType, event: str, result: object) -> None:
        if frame.f_code is not code or event != "return" or type(result) is not bytes:
            return
        if type(frame.f_locals.get("value")) is wire.HealthReply:
            frames.append(result)

    with original_health_trace(value, encoded) as trace:
        empty_health(await probe(value), 200)
    assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
    assert len(frames) == 1
    reply = wire.decode_reply(frames[0])
    assert type(reply) is wire.HealthReply
    assert wire.health_http_state(frames[0], reply.request_id) == "RUNNING"
    return frames[0], reply.request_id


@pytest.mark.parametrize("adapter_kind", ["reply", "request"])
def test_same_adapter_cannot_execute_replaced_native_validator_before_source_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, adapter_kind: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            raw, request_id = await original_health_frame(value)
            before = value.http.observation()
            request_frame = wire.health_http_request(request_id)
            adapter = wire._REPLY if adapter_kind == "reply" else wire._REQUEST
            original = inspect.getattr_static(adapter, "validator")
            assert type(original) is SchemaValidator
            decode = cast("Callable[..., object]", original.validate_json)
            validate = cast("Callable[..., object]", original.validate_python)
            calls: list[str] = []

            class DelegatingValidator:
                def validate_json(self, *arguments: object, **keywords: object) -> object:
                    calls.append("FOREIGN_NATIVE_VALIDATOR_DATA")
                    return decode(*arguments, **keywords)

                def validate_python(self, *arguments: object, **keywords: object) -> object:
                    calls.append("FOREIGN_NATIVE_VALIDATOR_DATA")
                    return validate(*arguments, **keywords)

            with monkeypatch.context() as changed:
                changed.setattr(adapter, "validator", DelegatingValidator())
                assert (wire._REPLY if adapter_kind == "reply" else wire._REQUEST) is adapter
                if adapter_kind == "reply":
                    with pytest.raises(ValueError, match=r"^invalid message$"):
                        wire.health_http_state(raw, request_id)
                else:
                    with pytest.raises(ValueError, match=r"^invalid message$"):
                        wire.health_http_request(request_id)
            assert calls == []
            assert inspect.getattr_static(adapter, "validator") is original
            assert wire.health_http_state(raw, request_id) == "RUNNING"
            assert wire.health_http_request(request_id) == request_frame
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


@pytest.mark.parametrize("target", ["constructor", "getattribute", "metaclass"])
def test_inherited_model_constructor_sources_refuse_before_donor_and_restore_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            request_id = "f" * 32
            raw = wire.health_http_request(request_id)
            before = value.http.observation()
            owner: object = type(wire.HealthRequest) if target == "metaclass" else BaseModel
            name = {
                "constructor": "__init__",
                "getattribute": "__getattribute__",
                "metaclass": "__call__",
            }[target]
            original = inspect.getattr_static(owner, name)
            delegate = cast("Callable[..., object]", original)
            calls: list[str] = []

            def foreign(*arguments: object, **keywords: object) -> object:
                calls.append("FOREIGN_MODEL_CONSTRUCTION_DATA")
                return delegate(*arguments, **keywords)

            with monkeypatch.context() as changed:
                changed.setattr(owner, name, foreign, raising=False)
                with pytest.raises(ValueError, match=r"^invalid message$"):
                    wire.health_http_request(request_id)
            assert calls == []
            assert inspect.getattr_static(owner, name) is original
            assert wire.health_http_request(request_id) == raw
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_source_changed_after_original_cleanup_never_calls_foreign_state_decoder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            calls: list[str] = []
            closed: list[str] = []
            code = core._Endpoint.close.__code__

            def foreign(*_args: object, **_kwargs: object) -> str:
                calls.append("FOREIGN_AFTER_CLEANUP_DATA")
                return "RUNNING"

            with monkeypatch.context() as changed:

                def at_close(frame: FrameType, event: str, _result: object) -> None:
                    if event != "return" or frame.f_code is not code or closed:
                        return
                    endpoint = frame.f_locals.get("self")
                    assert type(endpoint) is core._Endpoint
                    assert endpoint.path == value.http.native.path
                    assert endpoint.directories == []
                    closed.append("ACTUAL_OWNED_FDS_CLOSED")
                    changed.setattr(wire, "health_http_state", foreign)

                with original_health_trace(value, at_close) as trace:
                    reply = await probe(value)
            empty_health(reply, 503)
            assert closed == ["ACTUAL_OWNED_FDS_CLOSED"]
            assert calls == []
            assert trace.states == ["RUNNING"]
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


@pytest.mark.parametrize("target", ["wire", "security"])
def test_drift_at_actual_response_start_stops_without_second_start_or_foreign_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            delivered: list[Message] = []
            calls: list[str] = []

            def foreign(*_args: object, **_kwargs: object) -> str:
                calls.append("FOREIGN_AFTER_SEND_DATA")
                return "RUNNING"

            with monkeypatch.context() as changed:

                async def drift(message: Message) -> None:
                    delivered.append(message)
                    if message["type"] == "http.response.start":
                        if target == "wire":
                            changed.setattr(wire, "health_http_state", foreign)
                        else:
                            changed.setattr(PortalSecurity, "_health_current", foreign)

                with pytest.raises((app.PortalHTTPHeldError, AdmissionRefusedError, ValueError)):
                    await probe(value, delivery=drift)
            assert calls == []
            assert [row["type"] for row in delivered] == ["http.response.start"]
            assert delivered[0]["status"] == 200
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_health_send_primary_survives_current_security_failure_after_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            primary = LookupError("synthetic original health send DATA")

            with monkeypatch.context() as changed:

                async def failed_send(_message: Message) -> None:
                    assert value.http.native.client._cleanup is None
                    changed.setattr(value.http.security, "_policy_values", ("held-DATA", ()))
                    raise primary

                with pytest.raises(LookupError) as caught:
                    await probe(value, delivery=failed_send)
            assert caught.value is primary
            assert "PORTAL_HEALTH_POSTCHECK_HELD" in primary.__notes__
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_cancellation_after_actual_health_read_joins_owned_cleanup_and_restores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            cancelled: list[str] = []
            delivered: list[Message] = []
            code = service_app.HealthState.read.__code__

            def cancel(frame: FrameType, event: str, result: object) -> None:
                if frame.f_code is not code or event != "return" or cancelled:
                    return
                if frame.f_locals.get("self") is not state or type(result) is not wire.CoreHealth:
                    return
                task = value.http.native.client._operation
                assert task is not None
                cancelled.append("ACTUAL_CURRENT_HEALTH_READ")
                task.cancel()

            async def delivered_message(message: Message) -> None:
                delivered.append(message)

            with original_health_trace(value, cancel) as trace:
                task = asyncio.create_task(probe(value, delivery=delivered_message))
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert cancelled == ["ACTUAL_CURRENT_HEALTH_READ"]
            assert trace.states == ["RUNNING"]
            assert all(row.get("status") != 200 for row in delivered)
            assert value.http.native.client._cleanup is None
            assert not value.http.native.client._busy
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_closed_health_owner_never_reuses_previous_running_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            await value.http.native.client.close()
            with original_health_trace(value) as trace:
                reply = await probe(value)
            empty_health(reply, 503)
            assert trace.requests == []
            assert trace.health_calls == trace.hub_calls == 0
            assert value.http.observation() == before
            assert value.http.native.client._closed

    asyncio.run(run())


def test_transport_primary_retains_cleanup_secondary_and_unknown_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            missing = tmp_path / "missing-DATA"
            missing.mkdir(mode=0o700)
            extra = core.PortalCoreClient(missing / "core.sock")
            secondary = OSError("synthetic post-cleanup health DATA")
            original = core._close_exchange
            closed: list[str] = []

            async def after_cleanup(
                writer: asyncio.StreamWriter | None, endpoint: core._Endpoint
            ) -> None:
                await original(writer, endpoint)
                assert endpoint.directories == []
                closed.append("ACTUAL_DESCRIPTOR_CLEANUP")
                raise secondary

            with monkeypatch.context() as changed:
                changed.setattr(core, "_close_exchange", after_cleanup)
                with pytest.raises(core.PortalCoreRefusedError) as caught:
                    await extra.health()
            assert type(caught.value) is core.PortalCoreRefusedError
            assert caught.value.__cause__ is secondary
            assert closed == ["ACTUAL_DESCRIPTOR_CLEANUP"]
            assert extra._cleanup is not None
            with pytest.raises(core.PortalCoreRefusedError):
                await extra.health()
            with pytest.raises(OSError, match=r"^synthetic post-cleanup health DATA$") as cleanup:
                await extra.close()
            assert cleanup.value is secondary
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_disconnect_before_empty_body_finishes_never_reaches_core(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()

            async def disconnected() -> Message:
                return {"type": "http.disconnect"}

            with original_health_trace(value) as trace:
                reply = await probe(value, receiver=disconnected)
            assert reply.status == 400
            assert trace.requests == []
            assert trace.health_calls == trace.hub_calls == 0
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_health_role_expectation_refuses_before_native_path_without_uid_credit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            opened: list[str] = []
            code = core._Endpoint.open.__code__

            def at_open(frame: FrameType, event: str, _result: object) -> None:
                if event == "call" and frame.f_code is code:
                    opened.append("ACTUAL_PATH_OPEN")

            with monkeypatch.context() as changed:
                changed.setattr(core, "_PORTAL_UID", os.geteuid() + 1)
                with (
                    original_health_trace(value, at_open),
                    pytest.raises(core.PortalCoreRefusedError),
                ):
                    await value.http.native.client.health()
            assert opened == []
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


FRESH_CONSUMER = r"""
import asyncio
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
from trader_domain import health_wire as wire

target = sys.argv[3]
original = getattr(wire, target)
calls = []

def foreign(*args, **kwargs):
    calls.append("FOREIGN_BEFORE_CONSUMER_DATA")
    return "RUNNING"

setattr(wire, target, foreign)
from trader_dash import core

# Expected ordinary UID DATA only, never a1001/1002 role assertion.
core._PORTAL_UID = core._CORE_UID = os.geteuid()
client = core.PortalCoreClient(Path(sys.argv[2]))
opened = []
open_code = core._Endpoint.open.__code__

def observe(frame, event, result):
    if frame.f_code is open_code and event == "call":
        opened.append("NATIVE_PATH_OPEN")

async def run():
    sys.setprofile(observe)
    try:
        try:
            await client.health()
        except ValueError:
            pass
        else:
            raise AssertionError("changed defining source accepted")
    finally:
        sys.setprofile(None)
        setattr(wire, target, original)
    assert calls == [] and opened == []
    state = await client.health()
    await client.close()
    assert state == "RUNNING"
    print(json.dumps({
        "foreign_calls": len(calls),
        "opened_before_refusal": len(opened),
        "restored": state,
    }))

asyncio.run(run())
"""


@pytest.mark.parametrize("target", ["health_http_request", "health_http_state", "decode_reply"])
def test_declaring_source_changed_before_fresh_consumer_import_never_executes_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"
    source_directory = Path(__file__).resolve().parents[3] / "src"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            with original_health_trace(value) as trace:
                child = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-I",
                    "-c",
                    FRESH_CONSUMER,
                    str(source_directory),
                    str(value.http.native.path),
                    target,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    # Only the observer process has a15s cleanup envelope; its
                    # unchanged native Core exchange still owns the original5s.
                    async with asyncio.timeout(15):
                        output, errors = await child.communicate()
                finally:
                    if child.returncode is None:
                        child.kill()
                        await child.communicate()
            assert child.returncode == 0, errors.decode("utf-8", errors="replace")
            assert json.loads(output) == {
                "foreign_calls": 0,
                "opened_before_refusal": 0,
                "restored": "RUNNING",
            }
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
            assert trace.states == ["RUNNING"]
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_foreign_market_family_is_refused_before_unowned_union_validator_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"
    row = wire.MarketRow(symbol="BTC/USDT", snapshot=None, verdict=excluded_verdict("BTC/USDT", 20))
    other = wire.SnapshotReply(
        v=1,
        request_id="native-market-baseline",
        verb="market.snapshot",
        rows=(row,),
        global_verdict=aggregate_global([], [], None, 20),
    )
    original_frame = wire.encode_reply(other)
    assert wire.decode_reply(original_frame) == other
    original_callback = wire.SnapshotReply.unique_rows
    original_code = original_callback.__code__
    payload = json.loads(original_frame[wire.FRAME_HEADER_BYTES :])

    def foreign(_self: wire.SnapshotReply) -> wire.SnapshotReply:
        raise AssertionError("FOREIGN_MARKET_VALIDATOR")

    assert foreign.__code__.co_freevars == original_code.co_freevars == ()

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            installed: list[str] = []
            foreign_calls: list[str] = []
            send_code = server.CoreServer._send.__code__
            with monkeypatch.context() as changed:
                changed.setattr(original_callback, "__code__", foreign.__code__)

                def at_send(frame: FrameType, event: str, _result: object) -> None:
                    if event == "call" and frame.f_code is foreign.__code__:
                        foreign_calls.append("UNOWNED_MARKET_VALIDATOR")
                    if event != "call" or frame.f_code is not send_code or installed:
                        return
                    if frame.f_locals.get("self") is not value.http.native.service:
                        return
                    if type(frame.f_locals.get("reply")) is not wire.HealthReply:
                        return
                    writer = frame.f_locals["writer"]
                    assert isinstance(writer, asyncio.StreamWriter)
                    native_write = writer.write

                    def altered(raw: bytes) -> None:
                        installed.append("CORRELATED_ORIGINAL_MARKET_FAMILY")
                        actual = json.loads(raw[wire.FRAME_HEADER_BYTES :])
                        body = canonical_bytes({**payload, "request_id": actual["request_id"]})
                        native_write(len(body).to_bytes(wire.FRAME_HEADER_BYTES, "big") + body)

                    changed.setattr(writer, "write", altered)

                with original_health_trace(value, at_send) as trace:
                    reply = await probe(value)
            empty_health(reply, 503)
            assert installed == ["CORRELATED_ORIGINAL_MARKET_FAMILY"]
            assert foreign_calls == []
            assert trace.health_calls == trace.hub_calls == len(trace.requests) == 1
            assert value.http.observation() == before
            assert original_callback.__code__ is original_code
            assert wire.decode_reply(original_frame) == other
            empty_health(await probe(value), 200)

    asyncio.run(run())


@contextmanager
def callback_dispatch_trace(code: CodeType) -> Iterator[list[str]]:
    previous = sys.getprofile()
    calls: list[str] = []

    def observe(frame: FrameType, event: str, _result: object) -> None:
        if event == "call" and frame.f_code is code:
            calls.append("CHANGED_CALLBACK_DISPATCH")

    sys.setprofile(observe)
    try:
        yield calls
    finally:
        sys.setprofile(previous)


@pytest.mark.parametrize("target", ["_plain", "_unique_keys"])
def test_same_project_json_callback_code_refuses_before_dispatch_and_restores_health(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    def foreign(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("FOREIGN_PROJECT_JSON_CALLBACK")

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            wire.health_http_check()
            before = value.http.observation()
            callback = cast("FunctionType", inspect.getattr_static(canonical_source, target))
            original_code = callback.__code__
            assert original_code.co_freevars == foreign.__code__.co_freevars == ()
            with monkeypatch.context() as changed:
                changed.setattr(callback, "__code__", foreign.__code__)
                with callback_dispatch_trace(foreign.__code__) as calls:
                    reply = await probe(value)
            empty_health(reply, 503)
            assert calls == []
            assert callback.__code__ is original_code
            assert value.http.observation() == before
            wire.health_http_check()
            empty_health(await probe(value), 200)

    asyncio.run(run())


def test_actual_mapping_instancecheck_code_is_checked_before_project_json_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    def foreign(_cls: type[object], _value: object) -> bool:
        raise AssertionError("FOREIGN_MAPPING_INSTANCECHECK")

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            wire.health_http_check()
            before = value.http.observation()
            callback = cast(
                "FunctionType",
                inspect.getattr_static(type(Mapping), "__instancecheck__"),
            )
            assert inspect.getattr_static(canonical_source, "Mapping") is Mapping
            original_code = callback.__code__
            assert callback.__closure__ is None
            assert original_code.co_freevars == foreign.__code__.co_freevars == ()
            refused = False
            # This stdlib method is shared by unrelated ASGI ABCs. Only the
            # synchronous health source check runs during its temporary fault.
            with callback_dispatch_trace(foreign.__code__) as calls:
                callback.__code__ = foreign.__code__
                try:
                    try:
                        wire.health_http_check()
                    except ValueError:
                        refused = True
                finally:
                    callback.__code__ = original_code
            assert refused
            assert calls == []
            assert value.http.observation() == before
            wire.health_http_check()
            empty_health(await probe(value), 200)

    asyncio.run(run())


def getter_donor_code(*, has_cell: bool) -> CodeType:
    def foreign(_self: object, _name: str) -> object:
        raise AssertionError("FOREIGN_MODEL_GETTER")

    captured: object = None

    def foreign_cell(_self: object, _name: str) -> object:
        if captured is None:
            raise AssertionError("FOREIGN_MODEL_GETTER_CELL")
        raise AssertionError("FOREIGN_MODEL_GETTER_CELL_VALUE")

    return foreign_cell.__code__ if has_cell else foreign.__code__


@pytest.mark.parametrize(
    "fault", ["base_code", "meta_code", "base_cell_replaced", "base_cell_empty"]
)
def test_inherited_python_getter_code_and_closure_refuse_before_dispatch_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            wire.health_http_check()
            before = value.http.observation()
            owner = type(wire.HealthRequest) if fault == "meta_code" else BaseModel
            callback = cast("FunctionType", inspect.getattr_static(owner, "__getattr__"))
            original_code = callback.__code__
            closure = callback.__closure__
            original_content: object = None
            changed_code = getter_donor_code(has_cell=fault != "meta_code")
            if fault != "meta_code":
                assert closure is not None
                assert len(closure) == 1
                original_content = closure[0].cell_contents
                assert original_content is BaseModel
            if fault.endswith("_code"):
                assert len(changed_code.co_freevars) == len(original_code.co_freevars)
            trace_code = changed_code if fault.endswith("_code") else original_code
            refused = False
            with callback_dispatch_trace(trace_code) as calls:
                try:
                    if fault.endswith("_code"):
                        callback.__code__ = changed_code
                    else:
                        assert closure is not None
                        if fault == "base_cell_empty":
                            del closure[0].cell_contents
                        else:
                            closure[0].cell_contents = object()
                    try:
                        wire.health_http_check()
                    except ValueError:
                        refused = True
                finally:
                    callback.__code__ = original_code
                    if closure is not None:
                        closure[0].cell_contents = original_content
            assert refused
            assert calls == []
            assert value.http.observation() == before
            wire.health_http_check()
            empty_health(await probe(value), 200)

    asyncio.run(run())


def changed_health_delegate(*_args: object, **_kwargs: object) -> None:
    """A donor whose entry is counted by the existing original profile observer."""


def install_health_delegate_fault(
    patch: pytest.MonkeyPatch, security: PortalSecurity, target: str, placement: str
) -> None:
    if placement == "code":
        original = cast("FunctionType", inspect.getattr_static(PortalSecurity, target))
        assert original.__code__.co_freevars == changed_health_delegate.__code__.co_freevars == ()
        patch.setattr(original, "__code__", changed_health_delegate.__code__)
    elif placement == "instance":
        patch.setitem(vars(security), target, changed_health_delegate)
    else:
        owner = PortalSecurity if placement == "class" else security
        patch.setattr(owner, target, changed_health_delegate)
    if target == "_refuse":
        # Reach the original held-refusal branch as well as the origin fence.
        # This is the same owner-field refusal trigger as the existing primary test.
        patch.setattr(security, "_policy_values", ("HELD-DATA", ()))


@pytest.mark.parametrize("target", ["_check", "_refuse"])
@pytest.mark.parametrize("placement", ["class", "instance", "code"])
def test_health_post_start_nested_delegate_drift_refuses_without_foreign_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str, placement: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            delivered: list[Message] = []
            with monkeypatch.context() as changed:

                async def drift(message: Message) -> None:
                    delivered.append(message)
                    if message["type"] == "http.response.start":
                        assert value.http.native.client._cleanup is None
                        install_health_delegate_fault(
                            changed, value.http.security, target, placement
                        )

                with (
                    callback_dispatch_trace(changed_health_delegate.__code__) as calls,
                    pytest.raises((AdmissionRefusedError, CustodyHeldError)),
                ):
                    await probe(value, delivery=drift)
            assert calls == []
            assert [message["type"] for message in delivered] == ["http.response.start"]
            assert delivered[0]["status"] == 200
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())


@pytest.mark.parametrize("target", ["_check", "_refuse"])
@pytest.mark.parametrize("placement", ["class", "instance", "code"])
def test_health_primary_send_failure_survives_nested_delegate_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str, placement: str
) -> None:
    rig, state = health_producers()
    state.service_state = "RUNNING"

    async def run() -> None:
        async with health_data(tmp_path, monkeypatch, rig, state) as value:
            empty_health(await probe(value), 200)
            before = value.http.observation()
            primary = LookupError("original health send primary DATA")
            delivered: list[Message] = []
            with monkeypatch.context() as changed:

                async def failed_send(message: Message) -> None:
                    delivered.append(message)
                    assert message["type"] == "http.response.start"
                    assert value.http.native.client._cleanup is None
                    install_health_delegate_fault(changed, value.http.security, target, placement)
                    raise primary

                with (
                    callback_dispatch_trace(changed_health_delegate.__code__) as calls,
                    pytest.raises(LookupError) as caught,
                ):
                    await probe(value, delivery=failed_send)
            assert caught.value is primary
            assert "PORTAL_HEALTH_POSTCHECK_HELD" in primary.__notes__
            assert calls == []
            assert [message["type"] for message in delivered] == ["http.response.start"]
            assert delivered[0]["status"] == 200
            assert value.http.observation() == before
            empty_health(await probe(value), 200)

    asyncio.run(run())
