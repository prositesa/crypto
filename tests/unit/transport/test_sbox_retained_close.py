"""Original local RPC completion and cleanup; no installed SafeBox or trading claim.

The client is composed by this test because production has no client constructor.
The actual service supplies its runtime-failure callback and Store lifetime. Public
market/server/vault ports and the request/reply are declared test DATA. The Unix
transport, native frame decoder, rate ticket and original close call remain real.
"""

from __future__ import annotations

import asyncio
import grp
import io
import os
import socket
import struct
import weakref
from dataclasses import replace
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, cast, runtime_checkable

import trader.adapters.base.sbox_client as client_module
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import PIN, declared, expected_order, rig
from tests.unit.execution.test_venue_models import order
from tests.unit.service.test_app import FakeServer, FakeVault, settings_at
from trader.adapters.base.face_context import BeforeSend, OutcomeObserver, RegistryInput
from trader.adapters.base.gate_face import NativeGateData
from trader.adapters.base.sbox_client import (
    ChannelLimits,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
    request_frame,
)
from trader.adapters.base.transport import HttpResponse
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.execution.rate import RateGovernor, VenueRatePolicy, VenueRateSnapshot
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app
from trader.sys.service import execution_bootstrap as bootstrap_module
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, SentAnswer, WriteRequest, encode
from trader_domain.stream_seam import StreamRefusedError
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest

    from trader.adapters.base.transport import (
        Deadlines,
        HttpRequest,
        HttpTransport,
        PatternScrubber,
        StreamSettings,
        TransportKind,
        TransportSettings,
    )
    from trader.sys.service.server import PublicMarketHub
    from trader_domain.clock import Clock
    from trader_domain.health_wire import CoreHealth
    from trader_domain.stream_seam import (
        StreamDeadlines,
        StreamSession,
        StreamTarget,
        StreamTransport,
    )


class _PublicUnavailable:
    """Explicit unsigned public DATA; no key, observation or successful startup."""

    async def send(self, request: HttpRequest, _deadlines: Deadlines) -> HttpResponse:
        assert request.method.value == "GET"
        return HttpResponse(
            status=503, reason="DATA", http_version="1.1", headers=(), body=b"{}", elapsed_ms=0
        )

    async def aclose(self) -> None:
        return


class _NoPublicStream:
    async def connect(self, _target: StreamTarget, _deadlines: StreamDeadlines) -> StreamSession:
        raise StreamRefusedError("PUBLIC_DATA_UNAVAILABLE")

    async def aclose(self) -> None:
        return


class _HeldClose:
    """Keep the original writer's close acknowledgment behind an explicit barrier."""

    def __init__(
        self, original: asyncio.StreamWriter, entered: asyncio.Event, release: asyncio.Event
    ) -> None:
        self.original, self.entered, self.release = original, entered, release
        self.close_calls = self.wait_calls = 0
        self.finished = False
        self.wait_task: weakref.ReferenceType[asyncio.Task[object]] | None = None

    def get_extra_info(self, name: str) -> object:
        return self.original.get_extra_info(name)

    def write(self, data: bytes) -> None:
        self.original.write(data)

    async def drain(self) -> None:
        await self.original.drain()

    def close(self) -> None:
        self.close_calls += 1
        self.original.close()

    async def wait_closed(self) -> None:
        self.wait_calls += 1
        current = asyncio.current_task()
        assert current is not None
        self.wait_task = weakref.ref(current)
        del current
        self.entered.set()
        await self.release.wait()
        await self.original.wait_closed()
        self.finished = True


@runtime_checkable
class _CloseOwner(Protocol):
    """Owner-lifetime API; no future handle, permission or physical proof escapes."""

    async def close(self) -> None: ...

    @property
    def release_ready(self) -> bool: ...


class _FramedTestGate:
    """Actual framing seam; production profile/software admission stay out of scope."""

    def __init__(self, client: SignedVenueClient) -> None:
        self.client = client
        self.requests: list[bytes] = []
        self.decoded: list[GateOutcome] = []

    async def write(
        self,
        request: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        data, request_id = request_frame(request)
        self.requests.append(data)

        def observed(outcome: GateOutcome) -> None:
            self.decoded.append(outcome)
            if on_outcome is not None:
                on_outcome(outcome)

        return await self.client._exchange(
            data,
            request_id,
            ImagePeerPin(PeerMode.UID, 1010),
            ChannelLimits(100, 1000, 65536),
            deadline_ns,
            send_by_ns=send_by_ns,
            before_send=before_send,
            on_outcome=observed,
        )


def _check_fixture_peer(writer: asyncio.StreamWriter, _pin: ImagePeerPin) -> None:
    """Verify this real same-UID fixture peer, not the installed SafeBox identity."""
    peer = cast("socket.socket | None", writer.get_extra_info("socket"))
    assert peer is not None
    raw = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("=iII"))
    _pid, uid, _gid = struct.unpack("=iII", raw)
    assert uid == os.geteuid()


async def _join_original[T](
    task: asyncio.Task[T], errors: list[BaseException], *, cancelled_expected: bool = False
) -> None:
    """Observe an original test task without cancelling its real cleanup on timeout."""
    try:
        await asyncio.wait_for(asyncio.shield(task), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except asyncio.CancelledError as error:
        if not cancelled_expected or not task.cancelled():
            errors.append(error)
    except BaseException as error:  # noqa: BLE001 -- Preserve independent original errors while cleanup continues.
        errors.append(error)


def test_original_reply_and_close_remain_owned_when_caller_is_cancelled(  # noqa: C901, PLR0915 -- One original service and RPC lifecycle, including independent cleanup.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cancelled observer leaves the original close with a real drain owner."""

    async def scenario() -> None:  # noqa: C901, PLR0915 -- Keep service callback, real frame, cancellation and every independent cleanup in one witness.
        settings = settings_at(tmp_path / "service")
        monkeypatch.setattr(type(settings.bootstrap), "tool_socket_path", lambda _config: None)
        monkeypatch.setattr(grp, "getgrnam", lambda _name: SimpleNamespace(gr_gid=os.getegid()))
        actual = app.production_ports(settings, app.KeyDescriptor(None), app.JsonLog(io.StringIO()))
        events: list[str] = []

        def server_factory(
            hub: PublicMarketHub,
            health: Callable[[], CoreHealth],
            *,
            path: Path,
            socket_gid: int,
            allowed_uids: frozenset[int],
        ) -> FakeServer:
            del hub  # Explicit server DATA port; no market or native availability claim.
            assert path.is_absolute()
            assert socket_gid == os.getegid()
            assert allowed_uids <= {0, 1002, 1003}
            return FakeServer(events, health)

        def http_factory(
            _kind: TransportKind,
            _settings: TransportSettings,
            _clock: Clock,
            _scrubber: PatternScrubber,
        ) -> HttpTransport:
            return _PublicUnavailable()

        def stream_factory(
            _settings: StreamSettings, _clock: Clock, _scrubber: PatternScrubber
        ) -> StreamTransport:
            return _NoPublicStream()

        monkeypatch.setattr(bootstrap_module, "create_transport", http_factory)
        monkeypatch.setattr(bootstrap_module, "create_stream_transport", stream_factory)
        ports = replace(
            actual,
            server_factory=server_factory,
            vault=FakeVault(events, "KEY_MISSING"),
            execution=None,
            protection=None,
            brain_factory=None,
        )
        store = ports.store
        assert type(store) is ExecutionStoreRuntime
        bootstrap = ports.bootstrap
        assert type(bootstrap) is ProductionExecutionBootstrap
        alive, stop = asyncio.Event(), asyncio.Event()
        original_heartbeat = app.Heartbeat.write

        def heartbeat(owner: app.Heartbeat, health: CoreHealth) -> None:
            original_heartbeat(owner, health)
            alive.set()

        monkeypatch.setattr(app.Heartbeat, "write", heartbeat)
        service = asyncio.create_task(app.run_service(settings, ports, stop=stop))
        entered, release, server_done = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original_open = asyncio.open_unix_connection
        writers: list[_HeldClose] = []
        received: list[bytes] = []
        server_errors: list[BaseException] = []
        callbacks: list[BaseException] = []
        listener: asyncio.AbstractServer | None = None
        operation: asyncio.Task[object] | None = None
        draining: asyncio.Task[None] | None = None
        lifetime: _CloseOwner | None = None
        failure: BaseException | None = None
        cleanup_errors: list[BaseException] = []
        retained_before_release = False
        drain_waited = False
        held_before_release = False
        callback_stopped_service = False
        native: NativeGateData | None = None
        gate: _FramedTestGate | None = None
        governor: RateGovernor | None = None
        rate_snapshot: VenueRateSnapshot | None = None
        proposed = order(envelope=declared())

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                size = struct.unpack("!I", await reader.readexactly(4))[0]
                request = await reader.readexactly(size)
                received.append(request)
                outer = loads_strict(request)
                assert isinstance(outer, dict)
                payload = outer["payload"]
                assert isinstance(payload, dict)
                request_id = payload["request_id"]
                assert isinstance(request_id, str)
                result = GateOutcome(
                    request_id=request_id,
                    outcome=GateOutcomeKind.SENT,
                    sent=SentAnswer(
                        status=429,
                        rate_headers={"X-MBX-USED-WEIGHT-1M": "10", "Retry-After": "1"},
                        body="{}",
                        sign_ts=1,
                    ),
                    refusal=None,
                    not_ready=None,
                    fault_phase=None,
                )
                reply = canonical_bytes(
                    {"v": 1, "verb": "gate.write", "payload": loads_strict(encode(result))}
                )
                writer.write(struct.pack("!I", len(reply)) + reply)
                await writer.drain()
                assert await reader.read() == b""
            except BaseException as error:  # noqa: BLE001 -- Retain an independent original server failure for cleanup.
                server_errors.append(error)
            finally:
                writer.close()
                await writer.wait_closed()
                server_done.set()

        async def open_held(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            reader, original = await original_open(path)
            held = _HeldClose(original, entered, release)
            writers.append(held)
            return reader, cast("asyncio.StreamWriter", held)

        try:
            await asyncio.wait_for(alive.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            # Actual closure bound by run_service, not a replacement callback.
            handler = bootstrap._runtime_failure_port
            assert callable(handler)

            def observed(error: BaseException) -> None:
                callbacks.append(error)
                handler(error)

            client = SignedVenueClient(
                ports.clock,
                profile_source=None,
                live_lock=None,
                on_retirement_failure=observed,
            )
            gate = _FramedTestGate(client)
            data = rig(proposed, expected_order())
            deadline = ports.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            assert data.contexts.value is not None
            data.contexts.value = replace(data.contexts.value, send_by_ns=deadline)
            governor = RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(100, 1.0, 100, 1.0)}, ports.clock, WeightBudget
            )
            rates = GovernorRateSource(governor)
            face = BinanceTradeFace(
                proposed.scope,
                ports.clock,
                rows=WRITE_TABLE,
                gate=gate,
                registry=RegistryInput(data.registry, PIN),
                contexts=data.contexts,
                rates=rates,
            )
            native = NativeGateData(gate, ports.clock)
            face.bind_native_data(native)
            path = tmp_path / "original-close.sock"
            listener = await asyncio.start_unix_server(server, path=str(path))
            monkeypatch.setattr(client_module, "_SOCKET_PATH", str(path))
            monkeypatch.setattr(SignedVenueClient, "_check_peer", staticmethod(_check_fixture_peer))
            monkeypatch.setattr(asyncio, "open_unix_connection", open_held)
            operation = asyncio.create_task(
                face.submit_order(data.token, proposed, deadline_ns=deadline)
            )
            await asyncio.wait_for(entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert len(gate.decoded) == 1
            assert operation.cancel("original caller cancelled during close")
            scheduled = asyncio.Event()
            asyncio.get_running_loop().call_soon(scheduled.set)
            await scheduled.wait()
            assert len(writers) == 1
            reference = writers[0].wait_task
            continuation = None if reference is None else reference()
            retained_before_release = continuation is not None and not continuation.done()
            del continuation
            if isinstance(client, _CloseOwner):
                lifetime = client
                draining = asyncio.create_task(lifetime.close())
                scheduled = asyncio.Event()
                asyncio.get_running_loop().call_soon(scheduled.set)
                await scheduled.wait()
                drain_waited = not draining.done()
                held_before_release = not lifetime.release_ready
            callback_stopped_service = stop.is_set()
        except BaseException as error:  # noqa: BLE001 -- Preserve the original witness failure through independent cleanup.
            failure = error
        finally:
            release.set()
            if operation is not None:
                await _join_original(operation, cleanup_errors, cancelled_expected=True)
            if draining is not None:
                await _join_original(draining, cleanup_errors)
            if governor is not None:
                rate_snapshot = governor.snapshot(VenueId.BINANCE)
            for held in (writer for writer in writers if not writer.finished):
                try:
                    await held.original.wait_closed()
                except BaseException as error:  # noqa: BLE001 -- Test-only cleanup of the original baseline writer, never a second close.
                    cleanup_errors.append(error)
            if listener is not None:
                try:
                    await asyncio.wait_for(server_done.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    listener.close()
                    await listener.wait_closed()
                except BaseException as error:  # noqa: BLE001 -- Retain independent fixture listener failure.
                    cleanup_errors.append(error)
            stop.set()
            try:
                assert (
                    await asyncio.wait_for(
                        asyncio.shield(service), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    == 0
                )
            except BaseException as error:  # noqa: BLE001 -- Retain actual service and borrower-disposal failure.
                cleanup_errors.append(error)

        retained = [*(() if failure is None else (failure,)), *server_errors, *cleanup_errors]
        if retained:
            raise BaseExceptionGroup("original close witness and cleanup failures", retained)
        assert gate is not None
        assert native is not None
        assert received == gate.requests
        assert len(received) == 1
        result = native.take(proposed.dispatch_key)
        assert result is not None
        assert result[1] == gate.decoded[0]
        assert rate_snapshot is not None
        assert rate_snapshot.open_tickets == 0
        assert rate_snapshot.weight.own_in_window == 1
        assert rate_snapshot.weight.throttled_until_mono_ns is not None
        assert len(writers) == 1
        assert writers[0].close_calls == writers[0].wait_calls == 1
        assert store._closed
        # Observe actual cancellation callback semantics without inventing a HALT.
        assert not callback_stopped_service
        assert all(isinstance(error, asyncio.CancelledError) for error in callbacks)
        print(  # noqa: T201 -- Finite original lifetime facts only; no request/reply or exception text.
            "P6_ORIGINAL_CLOSE",
            {
                "drain_owner_present": lifetime is not None,
                "original_continuation_retained": retained_before_release,
                "drain_waited": drain_waited,
                "held_before_release": held_before_release,
                "close_finished": writers[0].finished,
                "callback_count": len(callbacks),
                "service_callback_stopped": callback_stopped_service,
                "store_closed": store._closed,
            },
        )
        assert lifetime is not None, "client has no original RPC drain owner"
        assert retained_before_release
        assert drain_waited
        assert held_before_release
        assert writers[0].finished
        assert lifetime.release_ready

    asyncio.run(scenario())
