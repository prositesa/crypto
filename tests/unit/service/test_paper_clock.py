"""Actual PAPER owner/clock/service, declared unsigned HTTP DATA, real task cleanup."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_runtime import _financial, _started
from trader.adapters.base.transport import HttpResponse
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.settings import BinanceReadSettings
from trader.admin.ctl.clock_service import BinanceNativeClockParts, _BinanceClockService
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock_service import ClockRefreshResult

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.adapters.base.transport import Deadlines, HttpRequest
    from trader.store.repos.paper import PaperRepository
    from trader_domain.clock import Clock


class _PublicClockTransport:
    """Explicit server bodies; no network, credentials, Root or exchange proof."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.requests = 0
        self.closed = False
        self.hold_response = False
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.interrupt_send: BaseException | None = None

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        del deadlines
        assert not self.closed
        assert request.path == "/fapi/v1/time"
        assert request.query == ()
        assert not any(name.lower() == "x-mbx-apikey" for name, _ in request.headers)
        self.requests += 1
        self.entered.set()
        if self.interrupt_send is not None:
            raise self.interrupt_send
        if self.hold_response:
            await self.release.wait()
        return HttpResponse(
            status=200,
            reason="OK",
            http_version="HTTP/1.1",
            headers=(("content-type", "application/json"),),
            body=json.dumps({"serverTime": self.clock.now_utc_ns() // 1_000_000 + 200}).encode(
                "ascii"
            ),
            elapsed_ms=0,
            body_available_mono_ns=self.clock.monotonic_ns(),
        )

    async def aclose(self) -> None:
        self.closed = True


class _Session:
    def __init__(self, transport: _SessionTransport) -> None:
        self.transport = transport
        self.closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        assert not self.closed
        return await self.transport.send(request, deadlines)

    async def aclose(self) -> None:
        self.transport.close_entered.set()
        if self.transport.interrupt_close is not None:
            raise self.transport.interrupt_close
        if self.transport.hold_close:
            await self.transport.release_close.wait()
        if self.transport.fail_close:
            failure = RuntimeError("DECLARED_ORIGINAL_SESSION_CLOSE_FAILURE")
            self.transport.close_failures.append(failure)
            raise failure
        self.closed = True


class _SessionTransport(_PublicClockTransport):
    def __init__(self, clock: Clock) -> None:
        super().__init__(clock)
        self.sessions: list[_Session] = []
        self.hold_close = False
        self.fail_close = False
        self.close_entered = asyncio.Event()
        self.release_close = asyncio.Event()
        self.interrupt_close: BaseException | None = None
        self.close_failures: list[BaseException] = []

    def open_session(self, origin: str) -> _Session:
        assert origin == "https://clock.example.invalid"
        session = _Session(self)
        self.sessions.append(session)
        return session


@contextmanager
def parts(
    directory: Path, *, sessions: bool = False
) -> Iterator[tuple[PaperRepository, BinanceNativeClockParts, _PublicClockTransport]]:
    directory.mkdir(parents=True, exist_ok=True)
    with _financial(directory) as (paper, original_config):
        clock = paper.owner.clock
        transport = _SessionTransport(clock) if sessions else _PublicClockTransport(clock)
        settings = BinanceReadSettings(
            futures_origin="https://clock.example.invalid",
            clock_policy=original_config.policy,
            sync_clock_on_connect=False,
        )
        native = BinanceNativeClockParts(
            settings=settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(settings, clock),
        )
        yield paper, native, transport


def released(bundle: NativePaperClockBundle) -> bool:
    return bundle.release_ready


def session_closed(transport: _SessionTransport) -> bool:
    return transport.sessions[0].closed


def test_original_started_owner_and_fresh_unsigned_probe_preserve_financial_root(
    tmp_path: Path,
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            bundle: NativePaperClockBundle | None = None
            try:
                with pytest.raises(RuntimeError, match="STARTUP_NOT_OBSERVED"):
                    NativePaperClockBundle(parts=native, runtime=runtime)
                assert transport.requests == 0
                repository = await _started(runtime)
                original_digest = repository._digest
                bundle = NativePaperClockBundle(parts=native, runtime=runtime)
                service, reader = bundle.service, bundle.exchange_time
                assert bundle.repository is repository
                assert service is bundle.service
                assert service.exchange_time is reader is bundle.exchange_time
                assert service.clock_refused is native._handler
                assert native._client._signer is None
                assert not repository.clock_source().capture().snapshot.samples
                assert transport.requests == 0
                assert await service.refresh_once() is ClockRefreshResult.INSTALLED
                assert len(repository.clock_source().capture().snapshot.samples) == 1
                assert transport.requests == 1
                assert repository._digest == original_digest
                assert not transport.closed
                with pytest.raises(TypeError, match="UNBOUND_PROVIDER"):
                    NativePaperClockBundle(parts=native, runtime=runtime)
                assert transport.requests == 1
            finally:
                if bundle is not None:
                    await bundle.quiesce()
                await runtime.close()

        asyncio.run(scenario())


def test_retained_reader_and_service_are_revoked_when_bundle_closes(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(runtime)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            reader, service = bundle.exchange_time, bundle.service
            try:
                bundle.close()
                for operation in (
                    reader.estimate,
                    reader.corrected_utc_ns,
                    reader.signing_timestamp_ms,
                ):
                    with pytest.raises(RuntimeError, match="LIFETIME_CLOSED"):
                        operation()
                with pytest.raises(RuntimeError, match="LIFETIME_CLOSED"):
                    await service.refresh_once()
                assert transport.requests == 0
                assert not transport.closed
                await bundle.quiesce()
                assert bundle.release_ready
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_another_real_runtime_cannot_borrow_foreign_parts_clock(tmp_path: Path) -> None:
    with (
        parts(tmp_path / "one") as (_, foreign, _),
        parts(tmp_path / "two") as (
            paper,
            native,
            transport,
        ),
    ):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            try:
                await _started(runtime)
                with pytest.raises(TypeError, match="ORIGINAL_FINANCIAL_OWNER"):
                    NativePaperClockBundle(parts=foreign, runtime=runtime)
                assert foreign._cell._owner is None
                assert foreign._provider._owner is None
                assert transport.requests == 0
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_replacing_observed_runtime_result_with_another_real_repository_is_refused(
    tmp_path: Path,
) -> None:
    with (
        parts(tmp_path / "one") as (paper, native, transport),
        parts(tmp_path / "two") as (
            other_paper,
            other_native,
            _,
        ),
    ):

        async def scenario() -> None:
            settings = settings_at(tmp_path)
            runtime = NativePaperRuntime(settings, paper, native.clock_config)
            other = NativePaperRuntime(settings, other_paper, other_native.clock_config)
            original = await _started(runtime)
            foreign = await _started(other)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            reader = bundle.exchange_time
            try:
                runtime.repository = foreign
                with pytest.raises(RuntimeError, match="STARTUP_NOT_OBSERVED"):
                    reader.estimate()
                assert transport.requests == 0
            finally:
                runtime.repository = original
                await bundle.quiesce()
                await runtime.close()
                await other.close()

        asyncio.run(scenario())


def test_class_replacement_cannot_define_its_own_original_runtime_method(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            repository = await _started(runtime)
            try:
                with monkeypatch.context() as patch:
                    patch.setattr(
                        NativePaperRuntime,
                        "require_started_repository",
                        lambda _self: repository,
                    )
                    patch.setattr(
                        NativePaperRuntime, "require_current_metadata", lambda _self: None
                    )
                    with pytest.raises(RuntimeError, match="ORIGINAL_RUNTIME_METHOD_REQUIRED"):
                        NativePaperClockBundle(parts=native, runtime=runtime)
                assert native._cell._owner is None
                assert native._provider._owner is None
                assert transport.requests == 0
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_callback_shaped_runtime_method_cannot_replace_original_lifetime_proof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            repository = await _started(runtime)
            try:
                with monkeypatch.context() as patch:
                    patch.setattr(runtime, "require_started_repository", lambda: repository)
                    with pytest.raises(RuntimeError, match="ORIGINAL_RUNTIME_METHOD_REQUIRED"):
                        NativePaperClockBundle(parts=native, runtime=runtime)
                assert native._cell._owner is None
                assert native._provider._owner is None
                assert transport.requests == 0
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_cancelled_probe_retains_actual_send_and_cannot_resurrect_invalidated_clock(
    tmp_path: Path,
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            repository = await _started(runtime)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            original_digest = repository._digest
            transport.hold_response = True
            observer = asyncio.create_task(bundle.service.refresh_once())
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await transport.entered.wait()
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                assert not released(bundle)
                assert not runtime._closed
                assert not paper.owner.closed
                assert not transport.closed
                cleanup = asyncio.create_task(bundle.quiesce())
                await asyncio.sleep(0.001)
                assert not cleanup.done()
                transport.release.set()
                await cleanup
                assert released(bundle)
                assert repository._digest == original_digest
                assert repository.clock_source().capture().snapshot.invalidated
                assert not repository.clock_source().capture().snapshot.samples
            finally:
                transport.release.set()
                await bundle.quiesce()
                await runtime.close()

        asyncio.run(scenario())


def test_calibration_cancellation_waits_for_actual_original_session_close(tmp_path: Path) -> None:
    with parts(tmp_path, sessions=True) as (paper, native, transport):
        assert type(transport) is _SessionTransport

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(runtime)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            transport.hold_close = True
            observer = asyncio.create_task(bundle.service.calibrate_adapter())
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await transport.close_entered.wait()
                assert len(transport.sessions) == 1
                assert not session_closed(transport)
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                cleanup = asyncio.create_task(bundle.quiesce())
                await asyncio.sleep(0.001)
                assert not cleanup.done()
                assert not released(bundle)
                assert not transport.closed
                assert not paper.owner.closed
                transport.release_close.set()
                await cleanup
                assert session_closed(transport)
                assert released(bundle)
            finally:
                transport.release_close.set()
                await bundle.quiesce()
                await runtime.close()

        asyncio.run(scenario())


def test_failed_original_session_close_is_not_reported_as_physical_retirement(
    tmp_path: Path,
) -> None:
    with parts(tmp_path, sessions=True) as (paper, native, transport):
        assert type(transport) is _SessionTransport

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(runtime)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            transport.fail_close = True
            try:
                with pytest.raises(RuntimeError, match="DECLARED_ORIGINAL_SESSION_CLOSE_FAILURE"):
                    await bundle.service.calibrate_adapter()
                assert not bundle.release_ready
                assert not transport.sessions[0].closed
                assert not transport.closed
                assert not paper.owner.closed
                with pytest.raises(RuntimeError, match="PHYSICAL_RETIREMENT_UNCONFIRMED"):
                    await bundle.quiesce()
                assert not bundle.release_ready
            finally:
                # Explicit fixture recovery of the SAME opened resource. This
                # is no product retry/permission or invented successful close.
                transport.fail_close = False
                for loan in bundle._loans.values():
                    for session in loan.sessions:
                        await session.aclose()
                bundle._retire_completed()
                assert all(session.closed for session in transport.sessions)
                await runtime.close()

        asyncio.run(scenario())


def _native_interrupt_child(directory: Path, kind: str, phase: str) -> None:  # noqa: PLR0915 - one actual owner/loop lifetime and physical recovery stay in the same isolated child
    """Real native owner in a child; an interrupt must return to its observer."""
    original: BaseException = SystemExit(23) if kind == "system_exit" else KeyboardInterrupt()
    with parts(directory, sessions=True) as (paper, native, transport):
        assert type(transport) is _SessionTransport

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(directory), paper, native.clock_config)
            await _started(runtime)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            if phase in {"send", "send_close_failure"}:
                transport.interrupt_send = original
                transport.fail_close = phase == "send_close_failure"
            else:
                assert phase == "close"
                transport.interrupt_close = original
            try:
                with pytest.raises(type(original)) as caught:
                    await bundle.service.calibrate_adapter()
                assert caught.value is original
                assert bundle._closed
                assert bundle._quiescing is not None
                assert bundle._quiescing.done()
                assert not runtime._closed
                assert not paper.owner.closed
                assert not transport.closed
                assert len(transport.sessions) == 1
                if phase == "send":
                    assert transport.sessions[0].closed
                    assert bundle.release_ready
                else:
                    assert not transport.sessions[0].closed
                    assert not bundle.release_ready
                    assert bundle._close_failure is not None
                    assert all(task.done() for task in bundle._loans)
                    if phase == "send_close_failure":
                        assert bundle._close_failure is transport.close_failures[0]
                        assert any(
                            loan.interrupt is original
                            and loan.close_failures == transport.close_failures
                            for loan in bundle._loans.values()
                        )
                sys.stdout.write("ORIGINAL_OBSERVER_SAME_INTERRUPT_AFTER_OWNED_CLEANUP\n")
                sys.stdout.flush()
            finally:
                # The failed close branch deliberately retains physical debt.
                # Recover only the SAME actual fixture resources before disposal.
                transport.interrupt_send = None
                transport.interrupt_close = None
                transport.fail_close = False
                for loan in bundle._loans.values():
                    for session in loan.sessions:
                        await session.aclose()
                bundle._retire_completed()
                assert all(session.closed for session in transport.sessions)
                assert not bundle._loans
                await runtime.close()

        asyncio.run(scenario())
    sys.stdout.write("ORIGINAL_LOOP_RETURNED\n")
    sys.stdout.flush()


@pytest.mark.parametrize("kind", ["system_exit", "keyboard_interrupt"])
@pytest.mark.parametrize("phase", ["send", "close", "send_close_failure"])
def test_native_process_interrupt_reaches_original_observer_after_actual_cleanup(
    tmp_path: Path, kind: str, phase: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    script = (
        "import sys\nfrom pathlib import Path\n"
        "root = Path(sys.argv[1])\n"
        "sys.path[:0] = [str(root / 'src'), str(root)]\n"
        "from tests.unit.service.test_paper_clock import _native_interrupt_child\n"
        "_native_interrupt_child(Path(sys.argv[2]), sys.argv[3], sys.argv[4])\n"
    )
    with subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            script,
            str(root),
            str(tmp_path),
            kind,
            phase,
        ],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        start_new_session=True,
    ) as child:
        try:
            stdout, stderr = child.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000 * 10)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            stdout, stderr = child.communicate()
            pytest.fail(f"native interrupt child timed out:\n{stdout}\n{stderr}")
        assert child.returncode == 0, (child.returncode, stdout, stderr)
        assert "ORIGINAL_OBSERVER_SAME_INTERRUPT_AFTER_OWNED_CLEANUP" in stdout
        assert "ORIGINAL_LOOP_RETURNED" in stdout
        assert not stderr, stderr


def test_consumed_service_invalidate_cannot_be_replaced_at_the_original_class(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            repository = await _started(runtime)
            bundle = NativePaperClockBundle(parts=native, runtime=runtime)
            service = bundle.service
            try:
                assert await service.refresh_once() is ClockRefreshResult.INSTALLED
                assert not repository.clock_source().capture().snapshot.invalidated
                with monkeypatch.context() as patch:
                    patch.setattr(_BinanceClockService, "invalidate", lambda _self: None)
                    with pytest.raises(RuntimeError, match="ORIGINAL_SERVICE_METHOD_REQUIRED"):
                        service.invalidate()
                assert not repository.clock_source().capture().snapshot.invalidated
                assert transport.requests == 1
                service.invalidate()
                assert repository.clock_source().capture().snapshot.invalidated
            finally:
                await bundle.quiesce()
                await runtime.close()

        asyncio.run(scenario())
