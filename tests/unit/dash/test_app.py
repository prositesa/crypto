"""Native negative factory and real resource mechanics; no1002/1003 positive claim.

Resource-only Runtime tests adopt genuine original owners without starting the
privileged PairUnix listener. They do not bypass its admission or claim default
provision/TLS/native authority. All worker, pipe, frame and close observations
come from the original owning operations, with synthetic error text only.
"""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from starlette.routing import Mount

from tests.unit.dash.test_http_reads import ASGIHooks, HTTPData, exchange, http_data
from trader_dash import app, core
from trader_dash._device_files import _DeviceFiles
from trader_dash.devices import PORTAL_UID, CustodyHeldError
from trader_dash.pairing import PortalPairingServer
from trader_dash.security import AdmissionReason
from trader_domain import portal_security as original_policy

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import FrameType

    from starlette.types import Message


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")


def resource_runtime(value: HTTPData) -> app._Runtime:
    """Resource phase DATA only: never call/bypass production PairUnix start."""
    runtime = app._Runtime(value.native.path)
    runtime._custody = runtime._original_custody = value.custody
    runtime._client = runtime._original_client = value.native.client
    runtime._pair = runtime._original_pair = PortalPairingServer(value.custody)
    runtime._http = runtime._original_http = app._HTTP(value.security, value.native.client)
    runtime._seal(value.security)
    assert not runtime._pair._started
    return runtime


def test_production_factory_refuses_actual_wrong_uid_before_path_io(tmp_path: Path) -> None:
    if os.getresuid() == (PORTAL_UID,) * 3:
        pytest.skip("requires actual nonportal process; never open real production state")
    application = app.create_app(tmp_path / "core.sock")
    mount = application.router.routes[0]
    assert isinstance(mount, Mount)
    runtime = mount.app
    assert type(runtime) is app._Runtime
    previous = sys.getprofile()
    constructor = _DeviceFiles.__init__.__code__
    opened: list[str] = []

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if event == "call" and frame.f_code is constructor:
            opened.append("CUSTODY_PATH_CONSTRUCTOR_DATA")

    async def run() -> None:
        sys.setprofile(observe)
        try:
            with pytest.raises(CustodyHeldError, match="PORTAL_UID_1002_REQUIRED"):
                async with application.router.lifespan_context(application):
                    pytest.fail("actual wrong UID entered native lifetime")
        finally:
            sys.setprofile(previous)
        assert opened == []
        assert runtime._custody is None
        assert runtime._pair is None
        assert runtime._client is None
        assert runtime._closing
        assert runtime._cleanup is not None
        assert runtime._cleanup.done()

    asyncio.run(run())


def test_resource_only_owned_shutdown_retires_original_consumers_before_custody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            reply = await exchange(value.application, cookie=cookie)
            runtime = resource_runtime(value)
            await runtime.close()
            observed = (
                value.native.client._closed,
                runtime._pair is not None and runtime._pair._closed,
                value.custody._closed,
                runtime._cleanup is not None and runtime._cleanup.done(),
            )
            await runtime.close()
            assert reply.status == 200
            assert observed == (True, True, True, True)
            assert runtime._pair is not None
            assert runtime._pair._clients == {}
            assert runtime._pair._tasks == set()

    asyncio.run(run())


def test_resource_only_shutdown_preserves_actual_asgi_send_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            primary = LookupError("synthetic lifetime caller DATA")

            async def failed(_message: Message) -> None:
                raise primary

            with pytest.raises(LookupError, match="synthetic lifetime caller DATA") as caught:
                await exchange(value.application, cookie=cookie, delivery=failed)
            runtime = resource_runtime(value)
            # The caller phase is explicit DATA; production lifespan wiring is
            # not exercised by this ordinary-UID resource-only component.
            runtime._failure = caught.value
            with pytest.raises(LookupError, match="synthetic lifetime caller DATA") as closed:
                await runtime.close()
            observed = (
                value.native.client._closed,
                runtime._pair is not None and runtime._pair._closed,
                value.custody._closed,
            )
            assert caught.value is closed.value is primary
            assert observed == (True, True, True)

    asyncio.run(run())


async def failed_owned_pair_worker(pair: PortalPairingServer, primary: BaseException) -> None:
    async def fail() -> None:
        raise primary

    worker = asyncio.create_task(fail())
    pair._tasks.add(worker)
    worker.add_done_callback(pair._done)
    result = await asyncio.gather(worker, return_exceptions=True)
    assert len(result) == 1
    assert result[0] is primary


def test_original_pair_worker_error_is_observed_and_holds_resource_http_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            healthy = await exchange(value.application, cookie=cookie)
            runtime = resource_runtime(value)
            primary = LookupError("synthetic owned worker DATA")
            assert runtime._pair is not None
            await failed_owned_pair_worker(runtime._pair, primary)
            observer = asyncio.create_task(runtime._observe())
            runtime._observer = observer
            result = await asyncio.gather(observer, return_exceptions=True)
            with pytest.raises(LookupError, match="synthetic owned worker DATA") as caught:
                await runtime.close()
            observed = (
                runtime._failure,
                runtime._http is not None and runtime._http._closed,
                runtime._pair._closed,
                value.custody._closed,
            )
            assert healthy.status == 200
            assert len(result) == 1
            assert result[0] is primary
            assert caught.value is primary
            # Pair close rethrows its unknown failure: custody stays owned/HELD,
            # even if the listener happened to be unstarted in this DATA case.
            assert observed == (primary, True, True, False)

    asyncio.run(run())


def test_cancelled_shutdown_joins_actual_client_cleanup_before_retiring_custody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as value:
            cookie, _csrf = await value.pair()
            entered, release = asyncio.Event(), asyncio.Event()
            original = core._close_exchange

            async def hold(writer: asyncio.StreamWriter | None, endpoint: core._Endpoint) -> None:
                await original(writer, endpoint)
                entered.set()
                await release.wait()

            runtime = resource_runtime(value)
            reading = closing = None
            with monkeypatch.context() as leaf:
                leaf.setattr(core, "_close_exchange", hold)
                try:
                    reading = asyncio.create_task(exchange(value.application, cookie=cookie))
                    async with asyncio.timeout(5):
                        await entered.wait()
                    with original_close_entry(runtime) as closing_started:
                        closing = asyncio.create_task(runtime.close())
                        async with asyncio.timeout(5):
                            await closing_started.wait()
                        closing.cancel()
                        release.set()
                        with pytest.raises(asyncio.CancelledError):
                            await closing
                    await runtime.close()
                finally:
                    release.set()
                    if reading is not None:
                        reading.cancel()
                        await asyncio.gather(reading, return_exceptions=True)
                    if closing is not None:
                        await asyncio.gather(closing, return_exceptions=True)
            assert value.native.client._cleanup is None
            assert value.custody._closed
            assert runtime._pair is not None
            assert runtime._pair._closed
            assert runtime._cleanup is not None
            assert runtime._cleanup.done()

    asyncio.run(run())


@contextmanager
def original_close_entry(runtime: app._Runtime) -> Iterator[asyncio.Event]:
    entered = asyncio.Event()
    previous = sys.getprofile()
    code = app._Runtime.close.__code__

    def observe(frame: FrameType, event: str, _arg: object) -> None:
        if event == "call" and frame.f_code is code and frame.f_locals.get("self") is runtime:
            entered.set()

    sys.setprofile(observe)
    try:
        yield entered
    finally:
        sys.setprofile(previous)
    assert sys.getprofile() is previous


def test_resource_shutdown_retains_send_primary_and_distinct_real_cleanup_secondary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        primary = LookupError("synthetic original send DATA")
        secondary = OSError("synthetic original cleanup DATA")
        read_error: OSError | None = None
        closed_error: LookupError | None = None
        original: pytest.ExceptionInfo[LookupError]
        observed: tuple[object, ...] = ()
        delivered: list[Message] = []

        async def capture(message: Message) -> None:
            delivered.append(message)

        # The original borrowed fixture also re-observes its retained failed
        # cleanup Task. Record that same failure; never clear/detach the Task.
        async def subject() -> None:
            nonlocal read_error, closed_error, observed, original
            async with http_data(tmp_path, monkeypatch) as value:
                cookie, _csrf = await value.pair()

                async def failed_send(_message: Message) -> None:
                    raise primary

                with pytest.raises(LookupError, match="synthetic original send DATA") as original:
                    await exchange(value.application, cookie=cookie, delivery=failed_send)
                close = core._close_exchange

                async def cleanup(
                    writer: asyncio.StreamWriter | None, endpoint: core._Endpoint
                ) -> None:
                    await close(writer, endpoint)
                    raise secondary

                with monkeypatch.context() as leaf:
                    leaf.setattr(core, "_close_exchange", cleanup)
                    try:
                        await exchange(value.application, cookie=cookie, delivery=capture)
                    except OSError as error:
                        read_error = error
                runtime = resource_runtime(value)
                runtime._failure = original.value  # Actual caller error; resource-phase DATA only.
                try:
                    await runtime.close()
                except LookupError as error:
                    closed_error = error
                observed = (
                    runtime._pair is not None and runtime._pair._closed,
                    value.custody._closed,
                    value.native.client._cleanup is not None,
                    runtime._cleanup is not None and runtime._cleanup.done(),
                )

        with pytest.raises(OSError, match="synthetic original cleanup DATA") as fixture:
            await subject()
        response = next(row for row in delivered if row["type"] == "http.response.start")
        assert response["status"] == 503
        assert dict(response["headers"])[b"cache-control"] == b"no-store"
        assert original.value is primary
        assert read_error is secondary
        assert fixture.value is secondary
        assert closed_error is primary
        assert primary.__cause__ is secondary
        # Unknown consumer close is not retirement: custody remains owned/HELD.
        assert observed == (True, False, True, True)

    asyncio.run(run())


def runtime_data(value: HTTPData) -> tuple[app._Runtime, HTTPData]:
    """Exact original resource composition, no production native-start bypass."""
    runtime = resource_runtime(value)
    return runtime, replace(value, application=app._framework(runtime))


@pytest.mark.parametrize("boundary", ["body", "send"])
def test_runtime_retires_actual_http_before_original_custody_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as original:
            runtime, value = runtime_data(original)
            cookie, _csrf = await value.pair()
            entered, release = asyncio.Event(), asyncio.Event()
            facts: list[tuple[object, ...]] = []
            previous = sys.getprofile()
            origin = app._Operation.original.__code__
            reading: asyncio.Task[object] | None = None

            async def receive() -> Message:
                entered.set()
                await release.wait()
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message: Message) -> None:
                if message["type"] == "http.response.body":
                    entered.set()
                    await release.wait()

            def at_original_close(frame: FrameType, event: str, _result: object) -> None:
                if (
                    event == "return"
                    and frame.f_code is origin
                    and frame.f_locals.get("self") is app._CUSTODY_CLOSE
                ):
                    facts.append(
                        (
                            reading is not None and reading.done(),
                            value.native.client._operation is None,
                            value.native.client._cleanup is None,
                            value.native.client._busy,
                        )
                    )

            hooks = ASGIHooks(receive=receive) if boundary == "body" else ASGIHooks(send=send)
            closing = None
            sys.setprofile(at_original_close)
            try:
                reading = asyncio.create_task(
                    exchange(value.application, cookie=cookie, delivery=hooks)
                )
                async with asyncio.timeout(5):
                    await entered.wait()
                closing = asyncio.create_task(runtime.close())
                await closing
            finally:
                release.set()
                if reading is not None:
                    reading.cancel()
                    await asyncio.gather(reading, return_exceptions=True)
                if closing is not None:
                    await asyncio.gather(closing, return_exceptions=True)
                sys.setprofile(previous)
            closed = (runtime._operation, value.custody._closed, value.native.client._cleanup)
            assert facts == [(True, True, True, False)]
            assert closed == (None, True, None)
            assert runtime._pair is not None
            assert not runtime._pair._started

    asyncio.run(run())


def test_runtime_never_cancels_or_awaits_its_own_http_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as original:
            runtime, value = runtime_data(original)
            cookie, _csrf = await value.pair()
            observed: list[tuple[object, ...]] = []

            async def self_close(_message: Message) -> None:
                try:
                    await runtime.close()
                finally:
                    observed.append((runtime._cleanup, value.custody._closed))

            with pytest.raises(app.PortalHTTPHeldError):
                await exchange(value.application, cookie=cookie, delivery=self_close)
            await runtime.close()
            assert observed == [(None, False)]
            assert runtime._operation is None
            assert value.custody._closed

    asyncio.run(run())


@pytest.mark.parametrize("field_name", ["_http", "_client", "_pair", "_custody"])
def test_runtime_rejects_genuine_foreign_owner_then_restores_original_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field_name: str
) -> None:
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir(mode=0o700)
    right.mkdir(mode=0o700)

    async def run() -> None:
        async with (
            http_data(left, monkeypatch) as original,
            http_data(right, monkeypatch) as foreign,
        ):
            runtime, value = runtime_data(original)
            other, other_value = runtime_data(foreign)
            cookie, _csrf = await value.pair()
            foreign.custody.issue_pairing()  # Genuine extra issuance keeps tokens distinct.
            foreign_cookie, _other_csrf = await other_value.pair()
            first = await exchange(value.application, cookie=cookie)
            before = (value.observation(), foreign.observation())
            with monkeypatch.context() as mutation:
                mutation.setattr(runtime, field_name, getattr(other, field_name))
                response = await exchange(value.application, cookie=foreign_cookie)
                after = (value.observation(), foreign.observation())
            restored = await exchange(value.application, cookie=cookie)
            untouched = await exchange(other_value.application, cookie=foreign_cookie)
            assert cookie != foreign_cookie
            assert response.status == 503
            assert before == after
            assert restored.status == untouched.status == 200
            assert restored.body == first.body
            assert runtime._operation is None

    asyncio.run(run())


@pytest.mark.parametrize("field_name", ["_http", "_client", "_pair", "_custody"])
def test_runtime_cleanup_uses_retained_originals_and_leaves_foreign_owners_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field_name: str
) -> None:
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir(mode=0o700)
    right.mkdir(mode=0o700)

    async def run() -> None:
        async with (
            http_data(left, monkeypatch) as original,
            http_data(right, monkeypatch) as foreign,
        ):
            runtime, value = runtime_data(original)
            other, other_value = runtime_data(foreign)
            cookie, _csrf = await value.pair()
            foreign.custody.issue_pairing()
            foreign_cookie, _other_csrf = await other_value.pair()
            await exchange(value.application, cookie=cookie)
            before = foreign.observation()
            with monkeypatch.context() as mutation:
                mutation.setattr(runtime, field_name, getattr(other, field_name))
                with pytest.raises(app.PortalHTTPHeldError):
                    await runtime.close()
                after = foreign.observation()
                originals = (
                    original.custody._closed,
                    original.native.client._closed,
                    runtime._original_pair is not None and runtime._original_pair._closed,
                )
                others = (
                    foreign.custody._closed,
                    foreign.native.client._closed,
                    other._pair is not None and other._pair._closed,
                )
            healthy = await exchange(other_value.application, cookie=foreign_cookie)
            assert before == after
            assert originals == (True, True, True)
            assert others == (False, False, False)
            assert healthy.status == 200

    asyncio.run(run())


@pytest.mark.parametrize("target", ["client", "error", "headers"])
def test_runtime_source_hold_uses_original_fixed_headers_without_foreign_delegate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as original:
            runtime, value = runtime_data(original)
            cookie, _csrf = await value.pair()
            first = await exchange(value.application, cookie=cookie)
            calls: list[str] = []
            sent: list[Message] = []
            failure = None

            async def changed(*_args: object) -> None:
                calls.append("FOREIGN_DELEGATE_DATA")

            def headers(_kind: object) -> tuple[tuple[str, str], ...]:
                calls.append("FOREIGN_HEADERS_DATA")
                return ()

            async def capture(message: Message) -> None:
                sent.append(message)

            before = value.observation()
            with monkeypatch.context() as mutation:
                if target == "client":
                    mutation.setattr(core.PortalCoreClient, "read", changed)
                elif target == "error":
                    mutation.setattr(app, "_error", changed)
                else:
                    mutation.setattr(original_policy, "response_headers", headers)
                try:
                    await exchange(value.application, cookie=cookie, delivery=capture)
                except app.PortalHTTPHeldError as error:
                    failure = error
                after = value.observation()
            restored = await exchange(value.application, cookie=cookie)
            start = next(row for row in sent if row["type"] == "http.response.start")
            assert failure is None
            assert start["status"] == 503
            assert dict(start["headers"])[b"cache-control"] == b"no-store"
            assert (
                dict(start["headers"])[b"content-security-policy"]
                == original_policy.CONTENT_SECURITY_POLICY.encode()
            )
            assert calls == []
            assert before == after
            assert value.security.events()[-1].status == 503
            assert restored.body == first.body
            assert runtime._operation is None

    asyncio.run(run())


@pytest.mark.parametrize("operand", ["headers", "body"])
def test_runtime_source_hold_never_consumes_replaced_safe_response_operands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operand: str
) -> None:
    async def run() -> None:
        async with http_data(tmp_path, monkeypatch) as original:
            runtime, value = runtime_data(original)
            cookie, _csrf = await value.pair()
            first = await exchange(value.application, cookie=cookie)
            expected_headers, expected_body = app._SAFE_HEADERS, app._SAFE_BODY
            substituted_headers = ((b"x-foreign-data", b"PUBLIC-DATA"),)
            substituted_body = b"X" * len(expected_body)
            calls: list[str] = []
            sent: list[Message] = []
            previous = sys.getprofile()
            read_code = core.PortalCoreClient.read.__code__

            def observe(frame: FrameType, event: str, _arg: object) -> None:
                if (
                    event == "call"
                    and frame.f_code is read_code
                    and frame.f_locals.get("self") is value.native.client
                ):
                    calls.append("ORIGINAL_PRIVATE_CORE_READ")

            async def capture(message: Message) -> None:
                sent.append(message)

            before, events_before = value.observation(), value.security.events()
            with monkeypatch.context() as mutation:
                if operand == "headers":
                    mutation.setattr(app, "_SAFE_HEADERS", substituted_headers)
                else:
                    mutation.setattr(app, "_SAFE_BODY", substituted_body)
                sys.setprofile(observe)
                try:
                    outcome = await asyncio.gather(
                        exchange(value.application, cookie=cookie, delivery=capture),
                        return_exceptions=True,
                    )
                    after, events_after = value.observation(), value.security.events()
                    ownership = (runtime._operation, value.native.client._cleanup)
                finally:
                    sys.setprofile(previous)
            restored = await exchange(value.application, cookie=cookie)
            await runtime.close()
            closed = (value.custody._closed, value.native.client._closed)
        assert_retained_safe_response(sent, expected_headers, expected_body, substituted_body)
        assert len(outcome) == 1
        assert not isinstance(outcome[0], BaseException)
        assert calls == []
        assert before == after
        assert len(events_after) == len(events_before) + 1
        assert events_after[-1].code is AdmissionReason.OWNER_HELD
        assert events_after[-1].status == 503
        assert ownership == (None, None)
        assert restored.status == first.status == 200
        assert restored.body == first.body
        assert closed == (True, True)
        assert sys.getprofile() is previous

    asyncio.run(run())


def assert_retained_safe_response(
    sent: list[Message],
    expected_headers: tuple[tuple[bytes, bytes], ...],
    expected_body: bytes,
    substituted_body: bytes,
) -> None:
    starts = [row for row in sent if row["type"] == "http.response.start"]
    bodies = [row for row in sent if row["type"] == "http.response.body"]
    assert len(substituted_body) == len(expected_body)
    assert len(starts) == len(bodies) == 1
    assert starts[0]["status"] == 503
    assert tuple(starts[0]["headers"]) == expected_headers
    assert bodies[0]["body"] == expected_body
    assert b"x-foreign-data" not in dict(starts[0]["headers"])
    assert bodies[0]["body"] != substituted_body


def test_owner_initialization_refuses_changed_header_donor_before_foreign_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    native: list[str] = []
    owners: list[app._Runtime] = []
    constructor = app._Runtime.__init__.__code__
    effects = (_DeviceFiles.__init__.__code__, core._Endpoint.open.__code__)
    previous = sys.getprofile()

    def foreign(_kind: object) -> tuple[tuple[str, str], ...]:
        calls.append("FOREIGN_HEADER_DATA")
        return (("X-Foreign-Data", "PUBLIC-DATA"),)

    def observe(frame: FrameType, event: str, _result: object) -> None:
        if event == "call" and frame.f_code in effects:
            native.append("NATIVE_OWNER_EFFECT")
        if event == "call" and frame.f_code is constructor:
            owner = frame.f_locals["self"]
            assert type(owner) is app._Runtime
            owners.append(owner)

    with monkeypatch.context() as mutation:
        mutation.setattr(original_policy, "response_headers", foreign)
        sys.setprofile(observe)
        try:
            with pytest.raises(CustodyHeldError, match="PORTAL_HTTP_DECLARATIONS_HELD"):
                app.create_app(tmp_path / "core.sock")
        finally:
            sys.setprofile(previous)
    restored = app.create_app(tmp_path / "core.sock")
    mount = restored.router.routes[0]
    assert isinstance(mount, Mount)
    assert type(mount.app) is app._Runtime
    assert mount.app._custody is None
    assert calls == []
    assert native == []
    assert len(owners) == 1
    assert vars(owners[0]) == {}
    assert sys.getprofile() is previous


@pytest.mark.parametrize("operand", ["headers", "body"])
def test_owner_initialization_rejects_operand_drift_during_original_header_return(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operand: str
) -> None:
    retained = app._SAFE_RESPONSE
    constructor = app._Runtime.__init__.__code__
    original = original_policy.response_headers.__code__
    effects = (_DeviceFiles.__init__.__code__, core._Endpoint.open.__code__)
    previous = sys.getprofile()
    observed: list[str] = []
    native: list[str] = []
    owners: list[app._Runtime] = []

    with monkeypatch.context() as mutation:

        def at_return(frame: FrameType, event: str, result: object) -> None:
            if event == "call" and frame.f_code in effects:
                native.append("NATIVE_OWNER_EFFECT")
            if event == "call" and frame.f_code is constructor:
                owner = frame.f_locals["self"]
                assert type(owner) is app._Runtime
                owners.append(owner)
            if event != "return" or frame.f_code is not original or observed:
                return
            assert type(result) is tuple
            observed.append("ORIGINAL_HEADER_RETURN")
            function, code, headers, body = retained
            changed_headers: tuple[tuple[bytes, bytes], ...] = headers
            if operand == "headers":
                changed_headers = ((b"x-foreign-data", b"PUBLIC-DATA"),)
            else:
                body = b"X" * len(body)
            # Fault DATA only: no foreign function or current source is adopted.
            mutation.setattr(app, "_SAFE_RESPONSE", (function, code, changed_headers, body))

        sys.setprofile(at_return)
        try:
            with pytest.raises(app.PortalHTTPHeldError):
                app.create_app(tmp_path / "core.sock")
        finally:
            sys.setprofile(previous)
    restored = app.create_app(tmp_path / "core.sock")
    mount = restored.router.routes[0]
    assert isinstance(mount, Mount)
    assert type(mount.app) is app._Runtime
    assert mount.app._custody is None
    assert app._SAFE_RESPONSE is retained
    assert observed == ["ORIGINAL_HEADER_RETURN"]
    assert native == []
    assert len(owners) == 1
    assert vars(owners[0]) == {}
    assert sys.getprofile() is previous
