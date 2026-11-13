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
from typing import TYPE_CHECKING

import pytest
from starlette.routing import Mount

from tests.unit.dash.test_http_reads import exchange, http_data
from trader_dash import app, core
from trader_dash._device_files import _DeviceFiles
from trader_dash.devices import PORTAL_UID, CustodyHeldError
from trader_dash.pairing import PortalPairingServer

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import FrameType

    from starlette.types import Message

    from tests.unit.dash.test_http_reads import HTTPData

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual ordinary-UID Linux DATA")


def resource_runtime(value: HTTPData) -> app._Runtime:
    """Resource phase DATA only: never call/bypass production PairUnix start."""
    runtime = app._Runtime(value.native.path)
    runtime._custody = value.custody
    runtime._client = value.native.client
    runtime._pair = PortalPairingServer(value.custody)
    runtime._http = app._HTTP(value.security, value.native.client)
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
        read_error = closed_error = None
        observed: tuple[object, ...] = ()
        delivered: list[Message] = []

        async def capture(message: Message) -> None:
            delivered.append(message)

        # The original borrowed fixture also re-observes its retained failed
        # cleanup Task. Record that same failure; never clear/detach the Task.
        with pytest.raises(OSError, match="synthetic original cleanup DATA") as fixture:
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
