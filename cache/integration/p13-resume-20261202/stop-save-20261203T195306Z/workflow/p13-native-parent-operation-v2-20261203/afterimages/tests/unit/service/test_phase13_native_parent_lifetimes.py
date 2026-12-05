"""Original public-runtime lifetime controls; these confer no PAPER/SHADOW mode authority."""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_default_paper_bootstrap as bootstrap_cases
from tests.unit.service import test_default_paper_full_path as full_path
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.shadow import RUN, Sink, study
from tests.unit.shadow import clock as shadow_clock
from tests.unit.shadow import engine as shadow_engine
from trader.adapters.base.transport import create_transport
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.transport_spy import IncompleteTraceError, TransportSpy
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.phase13_exit import MAX_COUNT
from trader_domain.phase13_exit_facts import RequestOrigin

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.adapters.base.transport import (
        HttpTransport,
        Scrubber,
        TransportKind,
        TransportSettings,
    )
    from trader.adapters.binance.market_client import BinanceMarketClient
    from trader.adapters.paper.transport_spy import NativeSpySession
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader_domain.clock import Clock
    from trader_domain.market_models import StreamHost
    from trader_domain.risk_inputs import InstrumentRiskListing


PAPER = RequestOrigin.PAPER
SHADOW = RequestOrigin.SHADOW


@dataclass(frozen=True)
class _PublicCase:
    initial: InitialInputs
    spy: TransportSpy
    patch: pytest.MonkeyPatch
    deadline: int
    clock: SystemClock


@asynccontextmanager
async def _public_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[_PublicCase]:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        clock = rig.clock
        assert isinstance(clock, SystemClock)
        peer.serve_rest(rig)
        async with input_cases._offloop_actual_core(tmp_path, clock) as (
            settings,
            store,
            _core,
        ):
            spy = TransportSpy(max_requests=MAX_COUNT)
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            original_runtime = ProductionExecutionBootstrap.runtime

            def observed_runtime(
                owner: ProductionExecutionBootstrap,
                clock: Clock,
                *,
                coinm_host: StreamHost | None = None,
            ) -> AbstractAsyncContextManager[MarketRuntime]:
                assert clock is rig.clock is store.clock
                return original_runtime(
                    owner, clock, coinm_host=coinm_host, transport_spy=spy
                )

            with monkeypatch.context() as patch, full_path._one_listed_contract(rig):
                patch.setattr(ProductionExecutionBootstrap, "runtime", observed_runtime)
                yield _PublicCase((rig, streams, settings, store), spy, patch, deadline, clock)


async def _read_public(public: MarketRuntime) -> InstrumentRiskListing:
    # R3 is public on the actual bundle.market implementation beside MarketRest.
    # It accepts no H argument and keeps its original read/budget policy.
    market = cast("BinanceMarketClient", public.rest)
    return await market.fetch_instrument_risk(ContractVenue.USD_M)


async def _settle_owned[T](
    task: asyncio.Task[T], *, primary: BaseException | None = None
) -> None:
    cancelled_here = not task.done()
    if cancelled_here:
        task.cancel()
    failures: list[BaseException] = []
    await bootstrap_cases._join_startup_witness_task(
        task,
        failures,
        cancelled_expected=cancelled_here or task.cancelled(),
    )
    retained = [error for error in failures if error is not primary]
    if retained:
        raise BaseExceptionGroup("original owned control task retirement", retained)


def _paper_unknown(spy: TransportSpy) -> None:
    audit = spy.audit_requests(WRITE_TABLE)
    assert not audit.observed(PAPER)
    assert audit.for_origin(PAPER).non_allowlisted is None


@pytest.mark.parametrize("inherited", [True, False], ids=["created-inside", "preexisting"])
def test_original_reader_task_uses_its_creating_context_not_the_last_role(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inherited: bool
) -> None:
    async def scenario() -> None:
        async with _public_case(tmp_path, monkeypatch) as case:
            rig = case.initial[0]
            release = asyncio.Event()
            public_slot: list[MarketRuntime] = []
            reader: asyncio.Task[InstrumentRiskListing] | None = None
            observed: list[InstrumentRiskListing] = []

            async def original_reader() -> InstrumentRiskListing:
                await release.wait()
                return await _read_public(public_slot[0])

            if not inherited:
                # This Task captures no parent scope. Later binding cannot lend it one.
                reader = asyncio.create_task(original_reader())

            async def actual_lifetime(original_deadline: int) -> InstrumentRiskListing:
                nonlocal reader
                assert original_deadline == case.deadline
                if inherited:
                    # The Task exists before runtime entry and the physical binding.
                    reader = asyncio.create_task(original_reader())
                try:
                    async with full_path._default_runtime(case.initial, case.patch) as (
                        _owner,
                        public,
                    ):
                        public_slot.append(public)
                        before = len(case.spy.requests)
                        release.set()
                        assert reader is not None
                        result = await reader
                        observed.append(result)
                        if inherited:
                            newly_recorded = case.spy.requests[before:]
                            assert newly_recorded
                            assert all(row.origin is PAPER for row in newly_recorded)
                        return result
                finally:
                    release.set()
                    if reader is not None:
                        await _settle_owned(reader, primary=sys.exception())

            operation = case.spy.native_operation(
                PAPER,
                clock=case.clock,
                deadline_ns=case.deadline,
                operation=actual_lifetime,
            )
            if inherited:
                assert await operation.run() is observed[0]
                assert case.spy.audit_requests(WRITE_TABLE).observed(PAPER)
                assert operation.error is None
            else:
                with pytest.raises(IncompleteTraceError):
                    await operation.run()
                _paper_unknown(case.spy)
            assert operation.result is observed[0]

    run_async(scenario())


def test_nested_actual_shadow_restores_the_original_parent_read_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _public_case(tmp_path, monkeypatch) as case:
            rig = case.initial[0]

            async def actual_lifetime(original_deadline: int) -> InstrumentRiskListing:
                assert original_deadline == case.deadline
                async with full_path._default_runtime(case.initial, case.patch) as (
                    owner,
                    public,
                ):
                    capture = owner.native_http_observation()
                    assert capture is not None
                    clock, sink = shadow_clock(), Sink()
                    shadow = shadow_engine(sink, clock)
                    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

                    async def actual_shadow(original_shadow_deadline: int) -> int:
                        try:
                            assert await shadow.start(
                                study(), clock, RUN, deadline_ns=original_shadow_deadline
                            )
                            return len(shadow.snapshot("champion").orders)
                        finally:
                            await shadow.close(clock, deadline_ns=original_shadow_deadline)

                    nested = capture.operation(
                        SHADOW, clock=clock, deadline_ns=deadline, operation=actual_shadow
                    )
                    assert await nested.run() == 0
                    assert len(sink.batches[0].registrations) == 2
                    before = len(case.spy.requests)
                    result = await _read_public(public)
                    after_shadow = case.spy.requests[before:]
                    assert after_shadow
                    assert all(row.origin is PAPER for row in after_shadow)
                    return result

            operation = case.spy.native_operation(
                PAPER,
                clock=case.clock,
                deadline_ns=case.deadline,
                operation=actual_lifetime,
            )
            result = await operation.run()
            assert operation.result is result
            audit = case.spy.audit_requests(WRITE_TABLE)
            assert audit.observed(PAPER)
            assert audit.observed(SHADOW)
            assert audit.for_origin(SHADOW).requests == 0
            assert audit.for_origin(SHADOW).non_allowlisted == 0

    run_async(scenario())


def test_actual_local_shadow_without_a_native_binding_keeps_its_result_unknown() -> None:
    async def scenario() -> None:
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        spy = TransportSpy(max_requests=MAX_COUNT)

        async def actual_shadow(original_deadline: int) -> int:
            try:
                assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
                return len(shadow.snapshot("champion").orders)
            finally:
                await shadow.close(clock, deadline_ns=original_deadline)

        operation = spy.native_operation(
            SHADOW, clock=clock, deadline_ns=deadline, operation=actual_shadow
        )
        with pytest.raises(IncompleteTraceError):
            await operation.run()
        assert operation.result == 0
        assert len(sink.batches[0].registrations) == 2
        assert not spy.audit_requests(WRITE_TABLE).observed(SHADOW)

    run_async(scenario())


@pytest.mark.parametrize("cancelled", [False, True], ids=["failure", "original-cancellation"])
def test_original_body_exception_identity_survives_actual_resource_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancelled: bool
) -> None:
    async def scenario() -> None:
        async with _public_case(tmp_path, monkeypatch) as case:
            rig = case.initial[0]
            failure = (
                asyncio.CancelledError("declared original body cancellation")
                if cancelled
                else RuntimeError("declared original body failure")
            )
            captures: list[NativeSpySession] = []

            async def original_body(original_deadline: int) -> None:
                assert original_deadline == case.deadline
                async with full_path._default_runtime(case.initial, case.patch) as (
                    owner,
                    public,
                ):
                    capture = owner.native_http_observation()
                    assert capture is not None
                    captures.append(capture)
                    await _read_public(public)
                    raise failure

            operation = case.spy.native_operation(
                PAPER,
                clock=case.clock,
                deadline_ns=case.deadline,
                operation=original_body,
            )
            with pytest.raises(type(failure)) as caught:
                await operation.run()
            assert caught.value is failure
            assert operation.error is failure
            assert operation.result is None
            assert captures[0].resource_retired
            _paper_unknown(case.spy)

    run_async(scenario())


def test_return_before_original_runtime_exit_is_unknown_and_ends_inherited_attribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _public_case(tmp_path, monkeypatch) as case:
            rig = case.initial[0]
            context = full_path._default_runtime(case.initial, case.patch)
            opened = False
            release = asyncio.Event()
            reader: asyncio.Task[InstrumentRiskListing] | None = None
            public_slot: list[MarketRuntime] = []
            captures: list[NativeSpySession] = []

            async def late_original_read() -> InstrumentRiskListing:
                await release.wait()
                return await _read_public(public_slot[0])

            async def leave_resource_open(original_deadline: int) -> MarketRuntime:
                nonlocal opened, reader
                assert original_deadline == case.deadline
                owner, public = await context.__aenter__()
                opened = True
                public_slot.append(public)
                capture = owner.native_http_observation()
                assert capture is not None
                captures.append(capture)
                reader = asyncio.create_task(late_original_read())
                return public

            operation = case.spy.native_operation(
                PAPER,
                clock=case.clock,
                deadline_ns=case.deadline,
                operation=leave_resource_open,
            )
            try:
                with pytest.raises(IncompleteTraceError):
                    await operation.run()
                assert operation.result is public_slot[0]
                before_retirement = captures[0].resource_retired
                assert not before_retirement
                before = len(case.spy.requests)
                release.set()
                assert reader is not None
                assert await reader is not None
                # The Task inherited the finished scope object. It cannot revive PAPER
                # attribution after the actual parent operation has ended.
                assert len(case.spy.requests) == before
                _paper_unknown(case.spy)
            finally:
                release.set()
                if reader is not None:
                    await _settle_owned(reader, primary=sys.exception())
                if opened:
                    await context.__aexit__(None, None, None)
            after_retirement = captures[0].resource_retired
            assert after_retirement
            _paper_unknown(case.spy)

    run_async(scenario())


def test_premature_observation_detach_stays_unknown_after_original_owner_retires_resource(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _public_case(tmp_path, monkeypatch) as case:
            rig = case.initial[0]
            captures: list[NativeSpySession] = []
            observed: list[InstrumentRiskListing] = []

            async def detach_before_owned_close(original_deadline: int) -> InstrumentRiskListing:
                assert original_deadline == case.deadline
                async with full_path._default_runtime(case.initial, case.patch) as (
                    owner,
                    public,
                ):
                    capture = owner.native_http_observation()
                    assert capture is not None
                    captures.append(capture)
                    assert not capture.resource_retired
                    capture.close()
                    before = len(case.spy.requests)
                    result = await _read_public(public)
                    observed.append(result)
                    assert len(case.spy.requests) == before
                    return result

            operation = case.spy.native_operation(
                PAPER,
                clock=case.clock,
                deadline_ns=case.deadline,
                operation=detach_before_owned_close,
            )
            with pytest.raises(IncompleteTraceError):
                await operation.run()
            assert operation.result is observed[0]
            # Only the actual Bootstrap else after successful HTTP close produces this.
            assert captures[0].resource_retired
            _paper_unknown(case.spy)

    run_async(scenario())


def test_actual_http_close_failure_retains_original_error_and_never_marks_retired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _public_case(tmp_path, monkeypatch) as case:
            rig = case.initial[0]
            original_closes: list[Callable[[], Awaitable[None]]] = []
            captures: list[NativeSpySession] = []
            close_failure = OSError("declared original public HTTP close failure")

            def failing_close_factory(
                kind: TransportKind,
                settings: TransportSettings,
                clock: Clock,
                scrubber: Scrubber | None = None,
            ) -> HttpTransport:
                assert clock is rig.clock is case.initial[3].clock
                http = create_transport(kind, settings, clock, scrubber)
                original_closes.append(http.aclose)

                async def fail_close() -> None:
                    raise close_failure

                case.patch.setattr(http, "aclose", fail_close)
                return http

            # _declared_peer_inputs delegates this original test consumer after only
            # applying its existing loopback origins/plaintext settings.
            case.patch.setattr(bootstrap_cases, "create_transport", failing_close_factory)

            async def actual_lifetime(original_deadline: int) -> InstrumentRiskListing:
                assert original_deadline == case.deadline
                async with full_path._default_runtime(case.initial, case.patch) as (
                    owner,
                    public,
                ):
                    capture = owner.native_http_observation()
                    assert capture is not None
                    captures.append(capture)
                    return await _read_public(public)

            operation = case.spy.native_operation(
                PAPER,
                clock=case.clock,
                deadline_ns=case.deadline,
                operation=actual_lifetime,
            )
            try:
                with pytest.raises(BaseExceptionGroup) as failure:
                    await operation.run()
                assert failure.value.subgroup(lambda error: error is close_failure) is not None
                assert failure.value.subgroup(IncompleteTraceError) is not None
                assert operation.error is failure.value
                assert operation.result is None
                assert captures
                assert not captures[0].resource_retired
                _paper_unknown(case.spy)
            finally:
                # The failed context has produced its receipt. Retire only the exact
                # original resources kept by this fixture, without claiming owner success.
                failures: list[BaseException] = []
                for original_close in original_closes:
                    try:
                        await original_close()
                    except BaseException as error:  # noqa: BLE001 -- Retire every original owned resource and preserve cancellation/close failures.
                        failures.append(error)
                for capture in captures:
                    capture.close()
                if failures:
                    raise BaseExceptionGroup("original owned HTTP cleanup", failures)
            assert not captures[0].resource_retired
            _paper_unknown(case.spy)

    run_async(scenario())
