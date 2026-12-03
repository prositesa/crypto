"""Original PAPER Store/model reads with retained caller lifetime; no portal acceptance.

Public financial inputs are DATA. The native positive control uses the original
Core/PAPER/Clock composition and loopback exchange producer. No Store, permission,
financial reply, stable epoch or native-role observation is synthesized by the adapter.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager
from threading import Event, get_ident
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import valid_bootstrap
from tests.unit.paper import rig
from tests.unit.paper.test_financial_root import FinancialRig, financial_rig
from tests.unit.service.test_native_paper_initial_state import actual_initial_case
from tests.unit.service.test_native_paper_initial_state import (
    initial_inputs as initial_inputs,  # noqa: PLC0414 -- Original composition fixture.
)
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.settings import build_settings
from trader.learn.memory.native_store import original_owner_job
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.paper_reads import PaperReadOwner
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.paper_financial import encode_financial

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterable
    from concurrent.futures import Future
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import PaperRepository
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.paper_reads import PaperReadResult
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Writer custody")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _settings() -> Settings:
    return build_settings(valid_bootstrap(), ())


def _seed(value: FinancialRig) -> None:
    asyncio.run(value.r.venue._genesis(value.r.market.capture_clock()))


def _census(paper: PaperRepository) -> tuple[object, ...]:
    def read(writer: WriterConnection) -> tuple[object, ...]:
        return (
            AuditLog(writer, paper.owner.clock).head(),
            tuple(
                writer.query("SELECT seq,kind,event_id,audit_seq FROM event_outbox ORDER BY seq")
            ),
            tuple(writer.query("SELECT * FROM paper_order ORDER BY client_id")),
            tuple(writer.query("SELECT * FROM paper_fill ORDER BY book,venue,symbol,trade_id")),
        )

    return paper.owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@asynccontextmanager
async def _reader(
    paper: PaperRepository, settings: Settings | None = None
) -> AsyncIterator[PaperReadOwner]:
    value = PaperReadOwner(_settings() if settings is None else settings, paper)
    try:
        yield value
    finally:
        await value.reap()
        assert value.physical_reaped


@asynccontextmanager
async def _blocked_writer(owner: WriterThread) -> AsyncIterator[Event]:
    entered, release = Event(), Event()

    def hold(_writer: WriterConnection) -> None:
        entered.set()
        assert release.wait(_WAIT_S), "actual writer hold was not released"

    blocked = asyncio.get_running_loop().run_in_executor(None, owner.call, hold)
    try:
        assert await asyncio.to_thread(entered.wait, _WAIT_S)
        yield release
    finally:
        release.set()
        await blocked


class HeldFinancialRead:
    def __init__(
        self, paper: PaperRepository, patch: pytest.MonkeyPatch, *, error: Exception | None = None
    ) -> None:
        self.entered, self.release, self.finished = Event(), Event(), Event()
        original = paper.financial_cut

        def read() -> PaperFinancialCut | None:
            self.entered.set()
            try:
                assert self.release.wait(_WAIT_S), "actual financial read was not released"
                result = original()
                if error is not None:
                    raise error
                return result
            finally:
                self.finished.set()

        patch.setattr(paper, "financial_cut", read)


@pytest.mark.asyncio
async def test_genuine_native_composition_returns_only_original_cut_and_batches(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with actual_initial_case(initial_inputs, monkeypatch) as case:
        settings = initial_inputs[2]
        paper, clock = case.paper, case.paper.owner.clock
        scope = case.financial.policy.instruments[0].profile.capabilities.scope
        deadline = clock.monotonic_ns() + _WAIT_NS
        original = await original_owner_job(
            paper.owner, clock, paper.financial_cut, deadline_ns=deadline
        )
        assert original is not None
        batches = await asyncio.to_thread(
            paper.result_batches, scope, after=0, limit=1, deadline_ns=deadline
        )
        before = await asyncio.to_thread(_census, paper)
        async with _reader(paper, settings) as reader:
            cut, actual = await reader.read(scope, after=0, limit=1, deadline_ns=deadline)
            assert cut is not None
            assert encode_financial(cut) == encode_financial(original)
            assert actual == batches
            assert await asyncio.to_thread(_census, paper) == before


def test_reentrant_public_reads_queue_one_writer_job_and_use_sequential_budgets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "same-job") as value:
        _seed(value)
        paper, owner = value.r.repo, value.r.owner
        before = _census(paper)
        original_sync, original_submit = paper._sync, owner._submit_work
        original_batches = paper.result_batches
        submissions: list[Future[object]] = []
        visits: list[tuple[int, WriterConnection, object | None]] = []
        between: list[object | None] = []

        def sync(writer: WriterConnection, scopes: Iterable[VenueScope]) -> None:
            assert owner.audit_connection_is_owned(writer)
            visits.append((get_ident(), writer, writer._active_read_budget()))
            original_sync(writer, scopes)

        def submit(operation: Callable[[WriterConnection], object]) -> Future[object]:
            result = original_submit(operation)
            submissions.append(result)
            return result

        def batches(
            scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
        ) -> tuple[PaperResultBatch, ...]:
            between.append(owner.call(lambda writer: writer._active_read_budget()))
            return original_batches(scope, after=after, limit=limit, deadline_ns=deadline_ns)

        async def scenario() -> None:
            settings = _settings()
            async with _reader(paper, settings) as reader:
                key = next(
                    key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
                )
                assert reader._jobs._clock is owner.clock
                assert reader._jobs._wait_ms == settings.get(key)
                with monkeypatch.context() as patch:
                    patch.setattr(owner, "_submit_work", submit)
                    patch.setattr(paper, "_sync", sync)
                    patch.setattr(paper, "result_batches", batches)
                    result = await reader.read(
                        value.r.settings.scope,
                        after=0,
                        limit=1,
                        deadline_ns=owner.clock.monotonic_ns() + _WAIT_NS,
                    )
                assert result[0] is not None
                assert result[1]
                assert len(submissions) == 1
                assert len(visits) == 2
                assert visits[0][0] == visits[1][0]
                assert visits[0][1] is visits[1][1]
                assert all(row[2] is not None for row in visits)
                assert visits[0][2] is not visits[1][2]
                assert between == [None]

        asyncio.run(scenario())
        assert _census(paper) == before
        assert owner.call(lambda writer: writer._active_read_budget()) is None


def test_known_none_and_missing_financial_owner_are_distinct_original_results(
    tmp_path: Path,
) -> None:
    async def empty() -> None:
        with financial_rig(tmp_path / "known-none") as value:
            async with _reader(value.r.repo) as reader:
                result = await reader.read(
                    value.r.settings.scope,
                    after=0,
                    limit=1,
                    deadline_ns=value.r.clock.monotonic_ns() + _WAIT_NS,
                )
                assert result == (None, ())

    async def unavailable() -> None:
        with rig(tmp_path / "missing-financial") as value:
            async with _reader(value.repo) as reader:
                with pytest.raises(RepositoryError) as refused:
                    await reader.read(
                        value.settings.scope,
                        after=0,
                        limit=1,
                        deadline_ns=value.clock.monotonic_ns() + _WAIT_NS,
                    )
                assert refused.value.args == ("PAPER_FINANCIAL_NOT_BOUND",)

    asyncio.run(empty())
    asyncio.run(unavailable())


def test_registered_caller_wait_retains_queued_job_and_drains_original_completion(
    tmp_path: Path,
) -> None:
    with financial_rig(tmp_path / "registered-wait") as value:
        _seed(value)
        before = _census(value.r.repo)

        async def scenario() -> None:
            async with _reader(value.r.repo) as reader, _blocked_writer(value.r.owner) as release:
                deadline = value.r.clock.monotonic_ns() + _WAIT_NS
                async with asyncio.timeout(_WAIT_S):
                    with pytest.raises(TimeoutError):
                        await reader.read(
                            value.r.settings.scope, after=0, limit=1, deadline_ns=deadline
                        )
                assert not release.is_set()
                assert reader.pending
                assert reader.uncollected
                assert not value.r.owner.closed
                with pytest.raises(RuntimeError) as busy:
                    await reader.read(
                        value.r.settings.scope, after=0, limit=1, deadline_ns=deadline
                    )
                assert busy.value.args == ("RETAINED_COMPLETION_UNCOLLECTED",)
                release.set()
                result = await reader.quiesce()
                assert result is not None
                assert result[0] is not None
                assert result[1]
                assert reader.release_ready

        asyncio.run(scenario())
        assert _census(value.r.repo) == before


def test_queued_expiry_keeps_original_clock_deadline_and_never_enters_financial_port(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "queued-expiry") as value:
        _seed(value)
        owner, clock = value.r.owner, value.r.clock
        assert isinstance(clock, ManualClock)
        before = _census(value.r.repo)
        original_submit, original_financial = owner._submit_work, value.r.repo.financial_cut
        queued = Event()
        reads: list[bool] = []

        def submit(operation: Callable[[WriterConnection], object]) -> Future[object]:
            result = original_submit(operation)
            queued.set()
            return result

        def financial() -> PaperFinancialCut | None:
            reads.append(True)
            return original_financial()

        async def scenario() -> None:
            async with _reader(value.r.repo) as reader, _blocked_writer(owner) as release:
                deadline = clock.monotonic_ns() + _WAIT_NS
                with monkeypatch.context() as patch:
                    patch.setattr(owner, "_submit_work", submit)
                    patch.setattr(value.r.repo, "financial_cut", financial)
                    pending = asyncio.create_task(
                        reader.read(
                            value.r.settings.scope,
                            after=0,
                            limit=1,
                            deadline_ns=deadline,
                        )
                    )
                    try:
                        assert await asyncio.to_thread(queued.wait, _WAIT_S)
                        clock.advance_ns(deadline - clock.monotonic_ns())
                        release.set()
                        with pytest.raises(TimeoutError) as expired:
                            await pending
                        assert expired.value.args == ("PAPER_READ_ORIGINAL_DEADLINE_EXPIRED",)
                        assert reads == []
                    finally:
                        release.set()
                        pending.cancel()
                        await asyncio.gather(pending, return_exceptions=True)

        asyncio.run(scenario())
        assert _census(value.r.repo) == before


def test_cancelled_caller_retains_late_original_audit_error_and_actual_pool_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "cancel-late-error") as value:
        _seed(value)
        before = _census(value.r.repo)
        failure = AuditIntegrityError("controlled original late audit failure")
        hold = HeldFinancialRead(value.r.repo, monkeypatch, error=failure)

        async def scenario() -> None:
            async with _reader(value.r.repo) as reader:
                pending = asyncio.create_task(
                    reader.read(
                        value.r.settings.scope,
                        after=0,
                        limit=1,
                        deadline_ns=value.r.clock.monotonic_ns() + _WAIT_NS,
                    )
                )
                try:
                    assert await asyncio.to_thread(hold.entered.wait, _WAIT_S)
                    pending.cancel("original-paper-read-cancel")
                    with pytest.raises(asyncio.CancelledError) as cancelled:
                        await pending
                    assert cancelled.value.args == ("original-paper-read-cancel",)
                    assert reader.pending
                    assert reader.uncollected
                    hold.release.set()
                    with pytest.raises(AuditIntegrityError) as late:
                        await reader.quiesce()
                    assert late.value is failure
                    assert hold.finished.is_set()
                finally:
                    hold.release.set()
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)

        asyncio.run(scenario())
        assert _census(value.r.repo) == before
        assert value.r.owner.call(lambda writer: writer._active_read_budget()) is None


def test_actual_current_close_withholds_a_genuine_completed_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "current-close") as value:
        _seed(value)
        before = _census(value.r.repo)
        hold = HeldFinancialRead(value.r.repo, monkeypatch)

        async def scenario() -> None:
            async with _reader(value.r.repo) as reader:
                deadline = value.r.clock.monotonic_ns() + _WAIT_NS
                pending = asyncio.create_task(
                    reader.read(
                        value.r.settings.scope,
                        after=0,
                        limit=1,
                        deadline_ns=deadline,
                    )
                )
                closing: asyncio.Task[PaperReadResult | None] | None = None
                try:
                    assert await asyncio.to_thread(hold.entered.wait, _WAIT_S)
                    closing = asyncio.create_task(reader.close(deadline_ns=deadline))
                    await asyncio.sleep(0)
                    hold.release.set()
                    with pytest.raises(RuntimeError) as closed:
                        await pending
                    assert closed.value.args == ("PAPER_READ_CLOSED",)
                    assert await closing is None
                    assert hold.finished.is_set()
                finally:
                    hold.release.set()
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
                    if closing is not None:
                        await closing

        asyncio.run(scenario())
        assert _census(value.r.repo) == before


def test_original_clock_expiry_after_genuine_financial_read_prevents_batches_and_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "late-deadline") as value:
        _seed(value)
        clock, paper = value.r.clock, value.r.repo
        assert isinstance(clock, ManualClock)
        before = _census(paper)
        original = paper.financial_cut
        completed: list[bool] = []
        deadline = clock.monotonic_ns() + _WAIT_NS

        def expire() -> PaperFinancialCut | None:
            result = original()
            completed.append(True)
            clock.advance_ns(deadline - clock.monotonic_ns())
            return result

        monkeypatch.setattr(paper, "financial_cut", expire)

        async def scenario() -> None:
            async with _reader(paper) as reader:
                with pytest.raises(TimeoutError) as expired:
                    await reader.read(
                        value.r.settings.scope, after=0, limit=1, deadline_ns=deadline
                    )
                assert expired.value.args == ("PAPER_READ_ORIGINAL_DEADLINE_EXPIRED",)
                assert completed == [True]

        asyncio.run(scenario())
        assert _census(paper) == before
        assert value.r.owner.call(lambda writer: writer._active_read_budget()) is None


def test_actual_financial_sql_is_interrupted_by_its_original_clock_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "sql-progress") as value:
        _seed(value)
        paper, owner, clock = value.r.repo, value.r.owner, value.r.clock
        assert isinstance(clock, ManualClock)
        before = _census(paper)
        original, original_mono = paper.financial_cut, clock.monotonic_ns
        active, finished = False, False
        checks = 0
        deadline = clock.monotonic_ns() + _WAIT_NS

        def observed_clock() -> int:
            nonlocal checks
            if active:
                checks += 1
                if checks == 2:
                    clock.advance_ns(deadline - original_mono())
            return original_mono()

        def physical(writer: WriterConnection) -> None:
            nonlocal active, finished
            active = True
            try:
                writer.query(
                    "WITH RECURSIVE original_read(n) AS "
                    "(VALUES(1) UNION ALL SELECT n+1 FROM original_read WHERE n<1000000) "
                    "SELECT sum(n) FROM original_read"
                )
                finished = True
            finally:
                active = False

        def financial() -> PaperFinancialCut | None:
            result = original()
            owner.call(physical)
            return result

        monkeypatch.setattr(clock, "monotonic_ns", observed_clock)
        monkeypatch.setattr(paper, "financial_cut", financial)

        async def scenario() -> None:
            async with _reader(paper) as reader:
                with pytest.raises(TimeoutError) as expired:
                    await reader.read(
                        value.r.settings.scope, after=0, limit=1, deadline_ns=deadline
                    )
                assert expired.value.args == ("PAPER_READ_ORIGINAL_DEADLINE_EXPIRED",)
                assert checks == 2
                assert not finished

        asyncio.run(scenario())
        assert _census(paper) == before
        assert owner.call(lambda writer: writer._active_read_budget()) is None
        assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_actual_borrowed_writer_retirement_keeps_native_error_and_drains_before_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with financial_rig(tmp_path / "writer-retirement") as value:
        _seed(value)
        paper, owner = value.r.repo, value.r.owner
        before = _census(paper)
        hold = HeldFinancialRead(paper, monkeypatch)
        retiring = Event()
        original_close = owner._reader.close

        def observed_close() -> None:
            assert owner.closed
            retiring.set()
            original_close()

        monkeypatch.setattr(owner._reader, "close", observed_close)

        async def scenario() -> None:
            async with _reader(paper) as reader:
                pending = asyncio.create_task(
                    reader.read(
                        value.r.settings.scope,
                        after=0,
                        limit=1,
                        deadline_ns=value.r.clock.monotonic_ns() + _WAIT_NS,
                    )
                )
                closing: asyncio.Task[None] | None = None
                try:
                    assert await asyncio.to_thread(hold.entered.wait, _WAIT_S)
                    closing = asyncio.create_task(asyncio.to_thread(owner.close))
                    assert await asyncio.to_thread(retiring.wait, _WAIT_S)
                    hold.release.set()
                    with pytest.raises(WriterClosedError) as refused:
                        await pending
                    assert refused.value.args == ("WRITER_CLOSED",)
                    await closing
                    assert hold.finished.is_set()
                finally:
                    hold.release.set()
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
                    if closing is not None:
                        await closing

        asyncio.run(scenario())
        value.restart()
        assert _census(value.r.repo) == before
