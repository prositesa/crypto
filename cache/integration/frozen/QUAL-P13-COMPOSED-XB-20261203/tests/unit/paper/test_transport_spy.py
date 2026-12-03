"""Synthetic unit observations through the original HTTP/client seams, never native evidence.

No socket, credential, PAPER execution or SHADOW-mode authority is involved. Three separate
controlled transports exercise the actual ReadClient/BinanceMarketClient calls for the roles.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.shadow import RUN, Sink, study
from tests.unit.shadow import clock as shadow_clock
from tests.unit.shadow import engine as shadow_engine
from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    RequestRefusedError,
    Secret,
    TransportClosedError,
    TransportSettings,
)
from trader.adapters.base.transport.wire import session_origin
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.market_client import BinanceMarketClient, ExchangeNow
from trader.adapters.binance.settings import BinanceReadSettings
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.transport_spy import IncompleteTraceError, SpyOperation, TransportSpy
from trader.config.keys import REGISTERED_KEYS
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.phase13_exit import Phase13ExitFacts, evaluate_exit
from trader_domain.phase13_exit_facts import RequestOrigin, SpyRequest
from trader_domain.venue_core import CoreSnapshot

HOST = "https://synthetic.example.invalid"
OTHER_HOST = "https://other.example.invalid"
SERVER_TIME_MS = 1_700_000_000_000
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _settings() -> BinanceReadSettings:
    return BinanceReadSettings(
        futures_origin=HOST,
        connect_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        write_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        read_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        total_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        sync_clock_on_connect=False,
    )


def _response() -> HttpResponse:
    return HttpResponse(
        status=200,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=(),
        body=b'{"serverTime":1700000000000}',
        elapsed_ms=0,
    )


def _run[T](operation: Callable[[], Awaitable[T]]) -> T:
    async def bounded() -> T:
        async with asyncio.timeout(WAIT_SECONDS):
            return await operation()

    return asyncio.run(bounded())


class ControlledTransport:
    """Synthetic original-seam control: no request encoding, socket, task or secret access."""

    def __init__(self, settings: TransportSettings) -> None:
        self.settings = settings
        self.answer = _response()
        self.requests: list[HttpRequest] = []
        self.deadlines: list[Deadlines] = []
        self.entered = asyncio.Event()
        self.release: asyncio.Event | None = None
        self.error: Exception | None = None
        self.close_error: Exception | None = None
        self.cancelled = False
        self.closed = False
        self.close_calls = 0

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        if self.closed:
            raise TransportClosedError("synthetic transport is closed")
        session_origin(request.origin, self.settings)
        self.requests.append(request)
        self.deadlines.append(deadlines)
        self.entered.set()
        if self.release is not None:
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        if self.closed:
            raise TransportClosedError("synthetic request aborted by original close")
        if self.error is not None:
            raise self.error
        return self.answer

    async def aclose(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error
        self.closed = True
        if self.release is not None:
            self.release.set()


def _unknown_external_facts(spy: TransportSpy) -> Phase13ExitFacts:
    return spy.assemble_exit_facts(
        write_rows=WRITE_TABLE,
        twin_collisions=None,
        labels=None,
        setting_keys=None,
        paper_to_account_paths=None,
        gap_replay_goldens_green=None,
    )


@pytest.mark.parametrize("maximum", [0, -1, True])
def test_the_caller_must_supply_a_positive_native_record_limit(maximum: int) -> None:
    with pytest.raises(ValueError, match="max_requests"):
        TransportSpy(max_requests=maximum)


def test_no_request_or_external_observation_remains_unknown() -> None:
    spy = TransportSpy(max_requests=3)
    assert spy.complete
    assert spy.requests == ()
    facts = _unknown_external_facts(spy)
    assert facts.paper_non_get_requests is None
    assert facts.shadow_order_creating_requests is None
    assert facts.shadow_non_allowlisted_requests is None
    assert facts.paper_to_account_paths is None
    assert facts.twin_collisions is None
    assert facts.gap_replay_goldens_green is None
    assert facts.paper_rows_total is None
    assert facts.void_soak_absent is None
    assert evaluate_exit(facts).overall is ReadinessStatus.UNKNOWN


def test_explicit_external_observations_are_forwarded_to_the_original_facts_kernel() -> None:
    spy = TransportSpy(max_requests=1)
    facts = spy.assemble_exit_facts(
        write_rows=WRITE_TABLE,
        twin_collisions=None,
        labels=(CalibrationLabel.UNCALIBRATED, None),
        setting_keys=tuple(key.name for key in REGISTERED_KEYS),
        paper_to_account_paths=1,
        gap_replay_goldens_green=False,
    )
    assert facts.paper_non_get_requests is None
    assert facts.paper_to_account_paths == 1
    assert facts.twin_collisions is None
    assert facts.paper_rows_total == 2
    assert facts.paper_rows_unlabelled == 1
    assert facts.void_soak_absent is True
    assert facts.gap_replay_goldens_green is False
    assert evaluate_exit(facts).overall is ReadinessStatus.FAIL


def test_three_original_market_client_calls_observe_the_roles_without_granting_acceptance() -> None:
    async def scenario() -> None:
        spy = TransportSpy(max_requests=3)
        settings = _settings()
        for role in RequestOrigin:
            native_settings = settings.transport_settings()
            inner = ControlledTransport(native_settings)
            owned = spy.own_transport(inner, origin=role, settings=native_settings)
            clock = ManualClock(start_utc_ns=SERVER_TIME_MS * NS_PER_MS, start_monotonic_ns=0)
            budgets = default_budgets(settings, clock)
            read = ReadClient(
                settings=settings,
                transport=owned,
                budgets=budgets,
                signer=None,
                on_clock_refused=lambda: None,
            )
            market = BinanceMarketClient(
                read,
                budgets=budgets,
                clock=clock,
                exchange_now=lambda: ExchangeNow(now_ms=SERVER_TIME_MS, uncertainty_ms=0),
            )
            try:
                assert await market.fetch_server_time() == SERVER_TIME_MS
                assert inner.deadlines == [settings.deadlines()]
            finally:
                await owned.aclose()
            assert inner.closed
            assert inner.close_calls == 1
        assert spy.complete
        assert spy.requests == tuple(
            SpyRequest(role, "GET", "/fapi/v1/time", policy_allowed=True) for role in RequestOrigin
        )
        audit = spy.audit_requests(WRITE_TABLE)
        assert tuple(row.requests for row in audit.counts) == (1, 1, 1)
        facts = _unknown_external_facts(spy)
        assert facts.paper_non_get_requests == 0
        assert facts.shadow_order_creating_requests == 0
        assert facts.shadow_non_allowlisted_requests == 0
        assert facts.gap_replay_goldens_green is None
        assert facts.paper_rows_total is None
        assert evaluate_exit(facts).overall is ReadinessStatus.UNKNOWN

    _run(scenario)


def test_one_observed_role_does_not_turn_the_missing_roles_into_measured_zero() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        owned = spy.own_transport(inner, origin=RequestOrigin.PAPER, settings=settings)
        try:
            await owned.send(
                HttpRequest(origin=HOST, path="/fapi/v1/time"), _settings().deadlines()
            )
        finally:
            await owned.aclose()
        facts = _unknown_external_facts(spy)
        assert facts.paper_non_get_requests is None
        assert facts.shadow_order_creating_requests is None
        assert facts.shadow_non_allowlisted_requests is None

    _run(scenario)


def test_original_policy_denial_is_recorded_before_io_and_remains_a_failure() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        owned = spy.own_transport(inner, origin=RequestOrigin.SHADOW, settings=settings)
        try:
            with pytest.raises(RequestRefusedError, match="allowed origins"):
                await owned.send(
                    HttpRequest(origin=OTHER_HOST, path="/fapi/v1/time"), _settings().deadlines()
                )
        finally:
            await owned.aclose()
        assert inner.requests == []
        assert spy.requests == (
            SpyRequest(RequestOrigin.SHADOW, "GET", "/fapi/v1/time", policy_allowed=False),
        )
        facts = _unknown_external_facts(spy)
        assert facts.shadow_non_allowlisted_requests == 1
        assert evaluate_exit(facts).overall is ReadinessStatus.FAIL

    _run(scenario)


@pytest.mark.parametrize("path", ["/fapi/v1/a%2Fb", "/fapi/v1/a:b", "/" + "x" * 513])
def test_narrower_spy_path_grammar_never_refuses_original_wire_work(path: str) -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=2)
        inner = ControlledTransport(settings)
        owned = spy.own_transport(inner, origin=RequestOrigin.PAPER, settings=settings)
        try:
            assert (
                await owned.send(HttpRequest(origin=HOST, path=path), _settings().deadlines())
                is inner.answer
            )
            await owned.send(
                HttpRequest(origin=HOST, path="/fapi/v1/time"), _settings().deadlines()
            )
        finally:
            await owned.aclose()
        assert len(inner.requests) == 2
        assert not spy.complete
        assert spy.requests == (
            SpyRequest(RequestOrigin.PAPER, "GET", "/fapi/v1/time", policy_allowed=True),
        )
        with pytest.raises(IncompleteTraceError):
            spy.audit_requests(WRITE_TABLE)
        with pytest.raises(IncompleteTraceError):
            _unknown_external_facts(spy)

    _run(scenario)


def test_overflow_keeps_the_original_operation_and_refuses_a_partial_exit_audit() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        owned = spy.own_transport(inner, origin=RequestOrigin.SHADOW, settings=settings)
        request = HttpRequest(origin=HOST, path="/fapi/v1/time")
        try:
            assert await owned.send(request, _settings().deadlines()) is inner.answer
            assert await owned.send(request, _settings().deadlines()) is inner.answer
        finally:
            await owned.aclose()
        assert len(inner.requests) == 2
        assert len(spy.requests) == 1
        assert not spy.complete
        with pytest.raises(IncompleteTraceError):
            spy.audit_requests(WRITE_TABLE)
        with pytest.raises(IncompleteTraceError):
            _unknown_external_facts(spy)

    _run(scenario)


def test_request_deadlines_and_response_are_preserved_without_accessing_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings().transport_settings()
    request = HttpRequest(
        origin=HOST,
        path="/fapi/v1/time",
        query=(("synthetic_query", Secret("synthetic-query-value")),),
        headers=(("Synthetic-Header", Secret("synthetic-header-value")),),
    )
    deadlines = _settings().deadlines()

    def forbidden_reveal(_secret: Secret) -> str:
        raise AssertionError("the recorder must not reveal query/header secrets")

    monkeypatch.setattr(Secret, "reveal", forbidden_reveal)

    async def scenario() -> None:
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        owned = spy.own_transport(inner, origin=RequestOrigin.CALIBRATION, settings=settings)
        try:
            assert await owned.send(request, deadlines) is inner.answer
        finally:
            await owned.aclose()
        assert inner.requests[0] is request
        assert inner.deadlines[0] is deadlines
        assert spy.requests == (
            SpyRequest(RequestOrigin.CALIBRATION, "GET", "/fapi/v1/time", policy_allowed=True),
        )
        assert "synthetic-query-value" not in repr(spy.requests)
        assert "synthetic-header-value" not in repr(spy.requests)

    _run(scenario)


def test_io_and_close_errors_remain_the_original_visible_errors() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        inner.error = OSError("synthetic I/O failure")
        inner.close_error = RuntimeError("synthetic close failure")
        owned = spy.own_transport(inner, origin=RequestOrigin.CALIBRATION, settings=settings)
        with pytest.raises(OSError, match="synthetic I/O failure") as send_error:
            await owned.send(
                HttpRequest(origin=HOST, path="/fapi/v1/time"), _settings().deadlines()
            )
        assert send_error.value is inner.error
        with pytest.raises(RuntimeError) as close_error:
            await owned.aclose()
        assert close_error.value is inner.close_error
        assert inner.close_calls == 1
        assert spy.requests == (
            SpyRequest(RequestOrigin.CALIBRATION, "GET", "/fapi/v1/time", policy_allowed=True),
        )

    _run(scenario)


def test_cancellation_reaches_the_original_inflight_send_without_an_extra_task() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        inner.release = asyncio.Event()
        owned = spy.own_transport(inner, origin=RequestOrigin.SHADOW, settings=settings)
        try:
            async with asyncio.TaskGroup() as group:
                pending = group.create_task(
                    owned.send(
                        HttpRequest(origin=HOST, path="/fapi/v1/time"), _settings().deadlines()
                    )
                )
                await inner.entered.wait()
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            assert inner.cancelled
        finally:
            await owned.aclose()
        assert spy.requests == (
            SpyRequest(RequestOrigin.SHADOW, "GET", "/fapi/v1/time", policy_allowed=True),
        )

    _run(scenario)


def test_close_delegates_abort_and_idempotence_to_the_owned_original_transport() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        inner.release = asyncio.Event()
        owned = spy.own_transport(inner, origin=RequestOrigin.PAPER, settings=settings)

        async def expect_original_abort() -> None:
            with pytest.raises(TransportClosedError):
                await owned.send(
                    HttpRequest(origin=HOST, path="/fapi/v1/time"), _settings().deadlines()
                )

        async with asyncio.TaskGroup() as group:
            pending = group.create_task(expect_original_abort())
            await inner.entered.wait()
            await owned.aclose()
            await pending
        await owned.aclose()
        assert inner.closed
        assert inner.close_calls == 2

    _run(scenario)


def test_unused_owned_wrapper_and_close_are_not_an_observed_operation() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        await spy.own_transport(inner, origin=RequestOrigin.SHADOW, settings=settings).aclose()
        assert spy.requests == ()
        assert all(row.completed_operations == 0 for row in spy.coverage)
        assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None

    _run(scenario)


def test_actual_local_shadow_operation_observes_zero_http_after_owned_cleanup() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def original_operation(_transport: object, original_deadline: int) -> CoreSnapshot:
            try:
                assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
                return shadow.snapshot("champion")
            finally:
                await shadow.close(clock, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            inner,
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=deadline,
            operation=original_operation,
        )
        result = await observed.run()
        assert result.quantity == 0
        assert result.profile.maker_queue is not None
        assert len(sink.batches[0].registrations) == 2
        assert sink.deadlines == [deadline, deadline]
        assert observed.completed
        assert not observed.pending
        assert observed.result is result
        assert inner.closed
        assert inner.close_calls == 1
        assert inner.requests == []
        facts = _unknown_external_facts(spy)
        assert facts.shadow_order_creating_requests == 0
        assert facts.shadow_non_allowlisted_requests == 0
        assert facts.paper_non_get_requests is None  # Other role operations were not observed.
        assert evaluate_exit(facts).overall is ReadinessStatus.UNKNOWN

    _run(scenario)


def test_pending_and_failed_shadow_operations_remain_unknown_with_original_errors() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        inner.close_error = RuntimeError("synthetic original cleanup error")
        clock, sink = shadow_clock(), Sink()
        sink.block, sink.fail = True, True
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def original_operation(_transport: object, original_deadline: int) -> bool:
            return await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            inner,
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=deadline,
            operation=original_operation,
        )

        async def check_failure() -> None:
            with pytest.raises(ExceptionGroup) as caught:
                await observed.run()
            assert isinstance(caught.value.exceptions[0], OSError)
            assert caught.value.exceptions[1] is inner.close_error

        try:
            async with asyncio.TaskGroup() as group:
                pending = group.create_task(check_failure())
                await sink.entered.wait()
                assert observed.pending
                assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None
                sink.release.set()
                await pending
            assert not observed.completed
            assert all(row.pending_operations == 0 for row in spy.coverage)
            assert observed.error is not None
            assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None
        finally:
            inner.close_error = None
            await inner.aclose()
            await shadow.close(clock, deadline_ns=deadline)

    _run(scenario)


def test_caller_cancellation_retains_actual_shadow_result_and_settled_cleanup() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        clock, sink = shadow_clock(), Sink()
        sink.block = True
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def original_operation(_transport: object, original_deadline: int) -> CoreSnapshot:
            try:
                assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
                return shadow.snapshot("champion")
            finally:
                await shadow.close(clock, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            inner,
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=deadline,
            operation=original_operation,
        )
        async with asyncio.TaskGroup() as group:
            pending = group.create_task(observed.run())
            await sink.entered.wait()
            pending.cancel()
            sink.release.set()
            with pytest.raises(asyncio.CancelledError):
                await pending
        assert observed.completed
        assert not observed.pending
        assert observed.result is not None
        assert observed.result.quantity == 0
        assert len(sink.batches[0].registrations) == 2
        assert inner.closed
        assert inner.close_calls == 1
        assert _unknown_external_facts(spy).shadow_non_allowlisted_requests == 0

    _run(scenario)


@pytest.mark.parametrize("expired", [False, True])
def test_unused_or_expired_handle_closes_owned_resource_without_observing_work(
    expired: bool,
) -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        if expired:
            legacy = spy.own_transport(
                ControlledTransport(settings), origin=RequestOrigin.SHADOW, settings=settings
            )
            try:
                await legacy.send(
                    HttpRequest(origin=HOST, path="/legacy/read"), _settings().deadlines()
                )
            finally:
                await legacy.aclose()
            assert _unknown_external_facts(spy).shadow_non_allowlisted_requests == 0

        async def original_operation(_transport: object, original_deadline: int) -> bool:
            return await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            inner,
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=clock.monotonic_ns() if expired else deadline,
            operation=original_operation,
        )
        if expired:
            with pytest.raises(TimeoutError, match="before admission"):
                await observed.run()
        else:
            await observed.aclose()
        await observed.aclose()
        assert inner.closed
        assert inner.close_calls == 1
        assert not observed.completed
        assert not observed.pending
        assert sink.batches == []
        assert all(row.completed_operations == 0 for row in spy.coverage)
        assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None
        await shadow.close(clock, deadline_ns=deadline)

    _run(scenario)


def test_pre_admission_expiry_preserves_original_close_error_and_owns_retry() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        original_error = RuntimeError("synthetic original close failed")
        inner.close_error = original_error
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def original_operation(_transport: object, original_deadline: int) -> bool:
            return await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            inner,
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=clock.monotonic_ns(),
            operation=original_operation,
        )
        with pytest.raises(ExceptionGroup) as caught:
            await observed.run()
        assert isinstance(caught.value.exceptions[0], TimeoutError)
        assert caught.value.exceptions[1] is original_error
        assert observed.error is caught.value
        assert sink.batches == []
        inner.close_error = None
        await observed.aclose()
        assert inner.closed
        assert inner.close_calls == 2
        assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None
        await shadow.close(clock, deadline_ns=deadline)

    _run(scenario)


def test_paper_trace_loss_does_not_erase_completed_local_shadow_observation() -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def original_operation(_transport: object, original_deadline: int) -> CoreSnapshot:
            try:
                assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
                return shadow.snapshot("champion")
            finally:
                await shadow.close(clock, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            ControlledTransport(settings),
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=deadline,
            operation=original_operation,
        )
        await observed.run()
        paper = spy.own_transport(
            ControlledTransport(settings), origin=RequestOrigin.PAPER, settings=settings
        )
        try:
            await paper.send(
                HttpRequest(origin=HOST, path="/fapi/v1/a%2Fb"), _settings().deadlines()
            )
        finally:
            await paper.aclose()
        assert not spy.complete
        assert len(sink.batches[0].registrations) == 2
        facts = _unknown_external_facts(spy)
        assert facts.paper_non_get_requests is None
        assert facts.shadow_non_allowlisted_requests == 0
        assert facts.shadow_order_creating_requests == 0
        assert evaluate_exit(facts).overall is ReadinessStatus.UNKNOWN

    _run(scenario)


def test_run_collects_concurrent_original_close_failure_before_any_explicit_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        settings = _settings().transport_settings()
        spy = TransportSpy(max_requests=1)
        inner = ControlledTransport(settings)
        original_error = RuntimeError("synthetic concurrent original close failure")
        inner.close_error = original_error
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        run_at_close, retirement_done = asyncio.Event(), asyncio.Event()
        close_arrivals = 0
        original_close = SpyOperation._close_state

        async def ordered_close(
            instance: SpyOperation[CoreSnapshot], *, retry: bool = False
        ) -> tuple[BaseException | None, asyncio.CancelledError | None]:
            nonlocal close_arrivals
            close_arrivals += 1
            if close_arrivals == 1:
                # Only schedule arrivals: public aclose finishes the SAME original close
                # before run collects that result. No result or failure is manufactured.
                run_at_close.set()
                await retirement_done.wait()
            return await original_close(instance, retry=retry)

        monkeypatch.setattr(SpyOperation, "_close_state", ordered_close)

        async def original_operation(_transport: object, original_deadline: int) -> CoreSnapshot:
            try:
                assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
                return shadow.snapshot("champion")
            finally:
                await shadow.close(clock, deadline_ns=original_deadline)

        observed = spy.run_owned_operation(
            inner,
            origin=RequestOrigin.SHADOW,
            settings=settings,
            clock=clock,
            deadline_ns=deadline,
            operation=original_operation,
        )

        async def expect_original_failure() -> None:
            with pytest.raises(RuntimeError, match="concurrent original close failure") as caught:
                await observed.run()
            assert caught.value is original_error

        async with asyncio.TaskGroup() as group:
            running = group.create_task(expect_original_failure())
            await run_at_close.wait()
            with pytest.raises(RuntimeError, match="concurrent original close failure") as caught:
                await observed.aclose()
            assert caught.value is original_error
            inner.close_error = None
            retirement_done.set()
            await running
        assert observed.result is not None
        assert observed.result.quantity == 0
        assert inner.close_calls == 1
        assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None
        await observed.aclose()  # Explicit later retirement cannot erase the failed interval.
        assert inner.closed
        assert inner.close_calls == 2
        assert _unknown_external_facts(spy).shadow_non_allowlisted_requests is None

    _run(scenario)
