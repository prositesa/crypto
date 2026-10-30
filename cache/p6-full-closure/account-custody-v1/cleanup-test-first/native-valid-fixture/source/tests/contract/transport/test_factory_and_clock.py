"""The factory, the injected clock, and the abort/write handshake of the stdlib worker."""

import threading

import pytest

from tests.contract.transport.conftest import deadlines, get, run, settings_for
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    HttpTransport,
    StdlibHttpTransport,
    TransportFault,
    TransportKind,
    create_transport,
)
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.base.transport.stdlib_transport import _Job
from trader.adapters.base.transport.wire import prepare_request
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock

ORIGIN = "http://127.0.0.1:9"


def test_the_factory_builds_the_requested_implementation() -> None:
    async def go() -> tuple[HttpTransport, HttpTransport]:
        settings = settings_for(ORIGIN)
        stdlib = create_transport(TransportKind.STDLIB, settings, SystemClock())
        httpx2 = create_transport(TransportKind.HTTPX2, settings, SystemClock())
        await stdlib.aclose()
        await httpx2.aclose()
        return stdlib, httpx2

    stdlib, httpx2 = run(go())
    assert isinstance(stdlib, StdlibHttpTransport)
    assert isinstance(httpx2, Httpx2Transport)


def test_both_implementations_satisfy_the_protocol_statically() -> None:
    """Checked by mypy: an assignment to the protocol type is the whole test."""
    settings = settings_for(ORIGIN)

    async def go() -> None:
        first: HttpTransport = StdlibHttpTransport(settings, SystemClock())
        second: HttpTransport = Httpx2Transport(settings, SystemClock())
        await first.aclose()
        await second.aclose()

    run(go())


def new_job(total_ms: int, start_ns: int = 0) -> _Job:
    prepared = prepare_request(get(ORIGIN), settings_for(ORIGIN))
    return _Job(prepared, deadlines(total_ms=total_ms), start_ns)


def test_the_stdlib_deadline_follows_the_injected_clock_not_the_host_clock() -> None:
    clock = ManualClock(start_utc_ns=0, start_monotonic_ns=0)
    transport = StdlibHttpTransport(settings_for(ORIGIN), clock)
    job = new_job(total_ms=1_000)
    assert transport._remaining_s(job) == pytest.approx(1.0)
    clock.advance_ns(400 * NS_PER_MS)
    assert transport._remaining_s(job) == pytest.approx(0.6)
    clock.advance_ns(600 * NS_PER_MS)
    with pytest.raises(TransportFault) as caught:
        transport._remaining_s(job)
    assert caught.value.fault_class is FaultClass.TIMEOUT
    run(transport.aclose())


def test_an_abort_before_the_write_forbids_the_write_and_reports_connect() -> None:
    job = new_job(total_ms=1_000)
    assert job.abort() is FaultPhase.CONNECT
    assert job.begin_write() is False
    assert job.phase is FaultPhase.CONNECT


def test_a_write_that_began_before_the_abort_is_reported_as_write() -> None:
    job = new_job(total_ms=1_000)
    assert job.begin_write() is True
    assert job.abort() is FaultPhase.WRITE
    assert job.abort() is FaultPhase.WRITE  # idempotent


def race_once() -> tuple[bool, FaultPhase]:
    """One round: the worker claims the write while the caller aborts. (worker won, phase read)."""
    job = new_job(total_ms=1_000)
    barrier = threading.Barrier(2, timeout=5)
    won: list[bool] = []

    def worker() -> None:
        barrier.wait()
        won.append(job.begin_write())

    thread = threading.Thread(target=worker)
    thread.start()
    barrier.wait()
    phase = job.abort()
    thread.join(5)
    return won[0], phase


def test_racing_the_abort_against_the_write_never_reports_not_sent_after_a_write() -> None:
    """Under a real race the caller reads CONNECT if and only if the worker was refused."""
    outcomes = [race_once() for _ in range(500)]
    assert [o for o in outcomes if o[0] != (o[1] is FaultPhase.WRITE)] == []
