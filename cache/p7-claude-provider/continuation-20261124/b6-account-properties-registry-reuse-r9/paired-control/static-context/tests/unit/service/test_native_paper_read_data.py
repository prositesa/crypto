"""Genuine committed PAPER reads remain DATA, never a stale configuration grant."""

import asyncio
import sys
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from types import CodeType, MappingProxyType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.service.test_native_paper_initial_state import (
    InitialCase,
    InitialInputs,
    actual_initial_case,
    fresh_public_peer_then_quiet,
    hold_original_publish,
    initial_inputs,
    physical_census,
)
from trader.risk.memory_store import BookSnapshot, InvalidCommit
from trader.risk.native_paper import NativePaperWork, NativePaperWorkKind
from trader.risk.paper_config import NativePaperConfigurationOwner, PaperConfigurationUnavailable
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.paper import PaperRepository
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook

FUNCTIONAL_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
__all__ = ["initial_inputs"]


@dataclass
class _Active:
    case: InitialCase
    snapshot: BookSnapshot
    configured: NativePaperConfigurationOwner


@asynccontextmanager
async def _active_case(
    initial: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[_Active]:
    async with actual_initial_case(initial, monkeypatch) as case:
        try:
            await fresh_public_peer_then_quiet(case)
            restored = await case.runtime.restore_initial_risk()
            assert len(restored) == 2
            snapshot = case.owner.read(RiskBook.PAPER)
            assert snapshot is not None
            configured = case.owner.paper_configuration(RiskBook.PAPER)
            assert type(configured) is NativePaperConfigurationOwner
            assert (
                await configured.activate_initial_async()
            ).availability is PaperConfigAvailability.ACTIVE
            yield _Active(case, snapshot, configured)
        except BaseException as error:
            if case.runtime._failure is error:
                case.close_error = error
            raise


async def _stage(case: InitialCase, ready: asyncio.Event, subject: asyncio.Task[object]) -> None:
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    while not ready.is_set():
        if subject.done():
            subject.result()  # Preserve the original subject error instead of masking setup.
            pytest.fail("original subject ended before its required stage")
        assert case.paper.owner.clock.monotonic_ns() < deadline, (
            "functional setup stage unavailable"
        )
        await asyncio.sleep(0.002)


async def _issued_read(case: InitialCase, subject: asyncio.Task[object]) -> NativePaperWork:
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    while not case.owner._works:
        if subject.done():
            subject.result()
            pytest.fail("READ returned before original work registration was observable")
        assert case.paper.owner.clock.monotonic_ns() < deadline, "original READ was not issued"
        await asyncio.sleep(0.002)
    (work,) = case.owner._works
    assert type(work) is NativePaperWork
    assert work._kind is NativePaperWorkKind.READ
    assert work._task is subject
    assert case.owner._works[work] is work._capture
    return work


@asynccontextmanager
async def _held_writer(case: InitialCase) -> AsyncIterator[None]:
    loop = asyncio.get_running_loop()
    entered, release = asyncio.Event(), threading.Event()

    def hold(writer: WriterConnection) -> None:
        assert writer is case.paper.owner._writer
        assert not writer.transaction_active
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_SECONDS), "bounded original Writer gate expired"

    task = asyncio.create_task(case.paper.owner.run(hold))
    try:
        await _stage(case, entered, task)
        yield
    finally:
        release.set()
        await task


@contextmanager
def _returned_read_gate() -> Iterator[tuple[asyncio.Event, threading.Event]]:
    """Hold only the actual completed worker return, not a replacement or value."""
    original = PaperRepository._capture_native_work
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(before) if name is None)
    loop = asyncio.get_running_loop()
    entered, release = asyncio.Event(), threading.Event()
    calls = 0

    def returned(actual: CodeType, _offset: int, _value: object) -> None:
        nonlocal calls
        assert actual is code
        calls += 1
        assert calls == 1, "one actual original READ only"
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_SECONDS), "bounded actual READ return gate expired"

    monitor.use_tool_id(tool, "actual-paper-read-return")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield entered, release
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert PaperRepository._capture_native_work is original
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


def _source_bytes(source: NativePaperSourceV2) -> bytes:
    return canonical_bytes(source.model_dump(mode="json"))


@pytest.mark.parametrize("successor", ["stable", "clock", "market"])
def test_actual_committed_read_keeps_data_but_never_rebases_configuration(  # noqa: PLR0915 -- Keep one complete genuine lifetime and its DATA/grant oracles together.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, successor: str
) -> None:
    """A volatile successor (a clock invalidation or a market publication) during the READ
    keeps the same financial content, so the Task's configuration observation is recorded
    on the READ's own Root (never rebased) and stays ACTIVE (PRICE-MOVES-LIMIT-ORDERS-20261119;
    a real financial change is refused in the next test). Mutant: restore the Root pointer
    comparison or the dropped-observation branch and the clock/market rows turn RED."""

    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case, configured = active.case, active.configured
            ready, resume = asyncio.Event(), asyncio.Event()
            census = await physical_census(case)

            async def reader() -> tuple[
                NativePaperSourceV2, NativePaperSourceV2, PaperConfigAvailability, bool
            ]:
                prior = await case.owner.capture_source_async(active.snapshot.stamp)
                assert configured.capture().availability is PaperConfigAvailability.ACTIVE
                ready.set()
                await resume.wait()
                result = await case.owner.capture_source_async(active.snapshot.stamp)
                return (
                    result,
                    prior,
                    configured.capture().availability,
                    asyncio.current_task() in configured._observations,
                )

            task = asyncio.create_task(reader())
            try:
                await _stage(case, ready, task)
                async with _held_writer(case):
                    resume.set()
                    work = await _issued_read(case, task)
                    before = work._before
                    if successor == "clock":
                        case.clock.service.invalidate()
                    elif successor == "market":
                        async with case.wiring.paper_runtime(case.clock):
                            current = case.owner._capture_root()
                            assert current.market is not before.market
                    current = case.owner._capture_root()
                    assert current.head == before.head
                    assert current.books is before.books
                    assert current.receipts is before.receipts
                    assert current.contexts is before.contexts
                    assert current.records is before.records
                    if successor == "clock":
                        assert current.clock is not before.clock
                        assert current.market is before.market
                    elif successor == "stable":
                        assert current is before
                result, prior, availability, observed = await task
                assert _source_bytes(result) == _source_bytes(prior)
                assert result.reservation_ledger == active.snapshot.ledger
                assert availability is PaperConfigAvailability.ACTIVE
                assert observed is True
                assert not case.owner._closed
                assert case.runtime.repository is case.owner
                assert not case.owner._works
                assert not case.runtime._job.uncollected
                assert await physical_census(case) == census
            finally:
                resume.set()
                if not task.done():
                    await task

    run_async(scenario())


def test_actual_issued_read_still_refuses_each_changed_financial_component(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            task = None
            try:
                async with _held_writer(case):
                    task = asyncio.create_task(
                        case.owner.capture_source_async(active.snapshot.stamp)
                    )
                    work = await _issued_read(case, task)
                    original = case.owner._capture_root()
                    changes = (
                        replace(original, head="f" * 64 if original.head != "f" * 64 else "e" * 64),
                        replace(original, books=MappingProxyType(dict(original.books))),
                        replace(original, receipts=MappingProxyType(dict(original.receipts))),
                        replace(original, contexts=MappingProxyType(dict(original.contexts))),
                        replace(original, records=(*original.records, b"unissued-record")),
                    )
                    for changed in changes:
                        with monkeypatch.context() as patch:
                            patch.setattr(case.owner, "_root", changed)
                            with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
                                work.check(caller=False)
                        work.check(caller=False)
                    with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
                        work.check(caller=True)  # This parent is not the actual reader Task.
                    epoch = case.owner._configuration
                    with monkeypatch.context() as patch:
                        patch.setattr(case.owner, "_configuration", object())
                        with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
                            work.check(caller=False)
                    assert case.owner._configuration is epoch
                    work.check(caller=False)
                    for name in ("_owner", "_backend"):
                        with monkeypatch.context() as patch:
                            patch.setattr(work, name, object())
                            with pytest.raises(
                                InvalidCommit, match="immutable work capture changed"
                            ):
                                work.check(caller=False)
                        work.check(caller=False)
                    with monkeypatch.context() as patch:
                        patch.setattr(work, "_accounted_root", original)
                        with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
                            work.check(caller=False)
                    work.check(caller=False)
                result = await task
                assert result.reservation_ledger == active.snapshot.ledger
                assert not case.owner._closed
            finally:
                if task is not None and not task.done():
                    await task

    run_async(scenario())


def test_actual_physical_read_return_and_publication_cut_custody_remain_strict(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            with pytest.raises(InvalidCommit, match="restrictive READ horizon expired"):
                await case.owner.capture_source_async(
                    active.snapshot.stamp,
                    deadline_ns=case.paper.owner.clock.monotonic_ns() - 1,
                )
            assert not case.owner._closed
            assert not case.owner._works
            with _returned_read_gate() as (entered, release):
                task = asyncio.create_task(case.owner.capture_source_async(active.snapshot.stamp))
                try:
                    await _stage(case, entered, task)
                    work = await _issued_read(case, task)
                    result = case.paper._native_returns[work]
                    assert type(result) is NativePaperSourceV2
                    for name in ("_risk_publication", "_financial_cut"):
                        with monkeypatch.context() as patch:
                            patch.setattr(case.paper, name, object())
                            with pytest.raises(
                                RepositoryConflictError, match="COMPLETED_WORK_CHANGED"
                            ):
                                work._backend._current(work)
                        work._backend._current(work)
                    with pytest.raises(RepositoryError, match="ACTUAL_WRITER_RETURN_REQUIRED"):
                        work._backend._returned(work, result.model_copy())
                    work._backend._returned(work, result)
                    with pytest.raises(
                        PaperConfigurationUnavailable, match="read task/root was replaced"
                    ):
                        active.configured.observe_native_read(work, result)
                finally:
                    release.set()
                    if not task.done():
                        await task
            assert not case.owner._closed

    run_async(scenario())


def test_actual_clock_successor_does_not_hide_a_foreign_configuration_epoch(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            with _returned_read_gate() as (entered, release):
                task = asyncio.create_task(case.owner.capture_source_async(active.snapshot.stamp))
                try:
                    await _stage(case, entered, task)
                    work = await _issued_read(case, task)
                    proof = case.paper._configuration_read_scopes[work]
                    case.clock.service.invalidate()
                    with monkeypatch.context() as patch:
                        patch.setitem(
                            case.paper._configuration_read_scopes,
                            work,
                            replace(proof, epoch=object()),
                        )
                        release.set()
                        with pytest.raises(
                            PaperConfigurationUnavailable, match="read task/root was replaced"
                        ):
                            await task
                finally:
                    release.set()
                    if not task.done():
                        await task

    run_async(scenario())


def test_actual_state_publication_keeps_its_financial_root_guard_not_a_clock_pointer(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The STATE Work is judged by financial content (SIMPLIFY-SELF-TAMPER-FENCES-20261119,
    PRICE-MOVES-LIMIT-ORDERS-20261119): a changed financial Root refuses it, a new clock
    publication (invalidated, then calibrated again) while its FULL is queued does not, and the
    original FULL then commits once without revoking the runtime.

    Mutant: restore the Root pointer refusal and the clock rows turn RED; drop a financial
    field from the comparison and the financial row turns RED.
    """

    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            await fresh_public_peer_then_quiet(case)
            census = await physical_census(case)
            with hold_original_publish() as (entered, release):
                task = asyncio.create_task(case.runtime.restore_initial_risk())
                try:
                    await _stage(case, entered, task)
                    (work,) = case.owner._works
                    assert work._kind is NativePaperWorkKind.STATE
                    before = case.owner._capture_root()
                    with monkeypatch.context() as patch:
                        patch.setattr(
                            case.owner,
                            "_root",
                            replace(before, books=MappingProxyType(dict(before.books))),
                        )
                        with pytest.raises(InvalidCommit, match="lifetime/root/task changed"):
                            work.check(caller=False)
                    case.clock.service.invalidate()
                    assert case.owner._capture_root().clock is not before.clock
                    work.check(caller=False)
                    calibrated = await case.clock.service.calibrate_adapter()
                    assert calibrated.usable_for_signing
                    work.check(caller=False)
                    release.set()
                    states = await task
                finally:
                    release.set()
                    if not task.done():
                        await task
            assert states
            assert work._physical_commit is not None
            assert work._accounted_root is not None
            assert not case.owner._closed
            assert await physical_census(case) != census

    run_async(scenario())
