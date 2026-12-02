"""Actual Store protection custody; no donated fill, stop, or completion ACK.

The filled positive requires the original QUERY producer to publish an actual
Saved fill and PRIMARY_OBSERVED debt. These controls qualify only the named
initial census and refusal boundaries, and do not claim E12/filled recovery.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Never

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.execution.protection import Cover
from trader.store import Store, core_database_settings
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import paper_protection as defining_protection
from trader.store.repos.base import RepositoryConflictError
from trader.sys.service import (
    paper_protection_records,
    paper_protection_source,
)
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.adapters.binance import BinanceReadSettings
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import PaperProtectionOrigin
    from trader.sys.service.paper_protection import NativePaperProtection

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]


def test_actual_same_writer_protection_census_preserves_initial_history(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            observed = await case.paper.owner.run(
                lambda writer: case.paper._read_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert type(observed) is defining_protection.NativePaperProtectionCensus
            assert observed.publication_id == case.owner.machine_snapshot().publication_id
            assert observed.checkpoints == ()
            assert observed.pending_primary == ()
            assert observed.unresolved_dispatches == ()
            checked = await case.paper.owner.run(
                lambda writer: case.paper._recheck_native_protection_census(
                    writer,
                    deadline_ns=case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
            )
            assert checked == observed
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_origin_refuses_missing_primary_fill_without_writes(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            publication = case.owner.machine_snapshot().publication_id
            with pytest.raises(AuditIntegrityError, match="ORIGINAL_OBSERVATION_REQUIRED"):
                await case.paper.owner.run(
                    lambda writer: case.paper._read_native_protection_origin(
                        writer,
                        publication,
                        0,
                        deadline_ns=case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_capture_refuses_transaction_reader(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)

            def in_transaction(writer: WriterConnection) -> None:
                with (
                    writer.transaction(),
                    pytest.raises(
                        RepositoryConflictError,
                        match="ORIGINAL_COMMITTED_WRITER_REQUIRED",
                    ),
                ):
                    case.paper._read_native_protection_census(
                        writer,
                        deadline_ns=case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )

            await case.paper.owner.run(in_transaction)
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_access_reaches_original_cover_and_financial_source(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Store, runtime and records receivers reach the actual Cover type and financial Source.

    The former joint accessor/tuple/callee donation refusal is retired with its removed fence
    (b3687a650f, SIMPLIFY-SELF-TAMPER-FENCES-20261119); this keeps its plain behaviour part.
    """

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            actor = paper_protection_records.NativePaperProtectionRecords(case.runtime)
            owner = paper_protection_records._cleanup_owned(actor)
            assert (
                await case.paper.owner.run(
                    lambda _writer: case.paper._native_protection_cover_type()
                )
                is Cover
            )
            assert case.runtime._financial_source() is case.financial
            assert (
                paper_protection_records._source_method(owner, "protection_cover_kind")[0]
                is case.financial
            )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_census_expired_physical_budget_is_refusal_not_empty(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            expired = case.paper.owner.clock.monotonic_ns()
            with pytest.raises(RepositoryConflictError, match="PHYSICAL_READ_DEADLINE_EXPIRED"):
                await case.paper.owner.run(
                    lambda writer: case.paper._read_native_protection_census(
                        writer, deadline_ns=expired
                    )
                )
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_missing_origin_retires_source_without_issued_loan(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            case = active.case
            before = await physical_census(case)
            async with case.wiring.paper_runtime(case.clock) as market:
                source = market.native_source
                assert type(source) is BinanceMarketSource
                producer = case.runtime.bind_native_protection(
                    clock_bundle=case.clock, market=source
                )
                loans_before = dict(producer._owner.binding.origins)
                deadline = (
                    case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                with pytest.raises(AuditIntegrityError, match="ORIGINAL_OBSERVATION_REQUIRED"):
                    await producer.protect_primary(
                        case.owner.machine_snapshot().publication_id, 0, deadline_ns=deadline
                    )
                assert producer._owner.binding.origins == loans_before
                assert not paper_protection_source.has_pending(case.financial)
                # Quiescent resource closure does not acknowledge the missing fill.
                await producer.close()
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_actual_protection_data_iteration_obeys_real_clock_on_production_size_rows(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "protection-budget"
    data_dir.mkdir()
    settings = core_database_settings(data_dir).model_copy(
        update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS}
    )
    clock = SystemClock()
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE protection_read_fixture(value INTEGER NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO protection_read_fixture SELECT x FROM n"
            )
        # Fixture DATA, not a fabricated PAPER publication, fill, or authority.
        rows = writer.query(
            "SELECT json_object('value',value) FROM protection_read_fixture ORDER BY value"
        )
        assert len(rows) == 100000
        before = writer._health_snapshot()
        original = TimeoutError("actual protection in-memory read budget")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0
        decoded = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):  # noqa: PT012 -- The actual complete-record iterator/decoder is the subject.
            for row in defining_protection.read_items(writer, rows):
                assert type(row[0]) is str
                assert loads_strict(row[0].encode("ascii")) == {"value": decoded + 1}
                decoded += 1
        assert refused.value is original
        assert calls > 2
        assert 0 < decoded < len(rows)
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        assert writer.query("SELECT count(*) FROM protection_read_fixture") == [(100000,)]
        # A healthy small iteration completes exactly after the refusal retires.
        with writer.read_budget(lambda: None):
            assert tuple(defining_protection.read_items(writer, (1, 2, 3))) == (1, 2, 3)


def test_actual_protection_census_ordering_checks_both_heap_phases_on_real_clock(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "protection-order-budget"
    data_dir.mkdir()
    settings = core_database_settings(data_dir).model_copy(
        update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS}
    )
    clock = SystemClock()
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE protection_key_fixture(value TEXT NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO protection_key_fixture SELECT printf('%08d',x) FROM n"
            )
        rows = writer.query("SELECT value FROM protection_key_fixture ORDER BY value DESC")
        assert len(rows) == 100000
        keys = tuple(str(row[0]) for row in rows)
        before = writer._health_snapshot()
        original = TimeoutError("actual protection ordering deadline")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):
            tuple(defining_protection.ordered_keys(writer, keys))
        assert refused.value is original
        assert calls > 2
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        with writer.read_budget(lambda: None):
            assert tuple(defining_protection.ordered_keys(writer, ("z", "a", "x", "a"))) == (
                "a",
                "a",
                "x",
                "z",
            )
        # Expire after a real build has yielded its first element, so the
        # drain's own checks are independently necessary, too.
        expired = False

        def drain_check() -> None:
            if expired:
                raise original

        with pytest.raises(TimeoutError) as drain_refused, writer.read_budget(drain_check):  # noqa: PT012 -- Expire only after a genuine first heap result.
            ordering = defining_protection.ordered_keys(writer, ("c", "b", "a"))
            assert next(ordering) == "a"
            expired = True
            next(ordering)
        assert drain_refused.value is original
        assert writer.query("SELECT count(*) FROM protection_key_fixture") == [(100000,)]


def _retirement_contains(error: BaseException, expected: BaseException) -> bool:
    """Inspect the actual error tree after the functional boundary."""
    if error is expected:
        return True
    return isinstance(error, BaseExceptionGroup) and any(
        _retirement_contains(child, expected) for child in error.exceptions
    )


async def _retirement_outcome(task: asyncio.Task[None]) -> BaseException | None:
    """Observe an exact test-owned caller; never cancel its retained children."""
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await asyncio.shield(task)
    except BaseException as error:  # noqa: BLE001 -- Return the exact owned caller failure for assertions, including cancellation.
        return error
    return None


def test_runtime_error_reaps_publisher_before_joining_protection_child(  # noqa: C901, PLR0915 -- One genuine pending-child failure, physical join and full lifetime with failure-only cleanup.
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)
    rig = initial_inputs[0]
    original_public_settings = rig.settings

    def functional_public_settings(**overrides: Any) -> BinanceReadSettings:
        values = dict.fromkeys(
            ("connect_ms", "write_ms", "read_ms", "total_ms"), FUNCTIONAL_JOURNAL_WAIT_MS
        )
        values.update(overrides)
        return original_public_settings(**values)

    monkeypatch.setattr(rig, "settings", functional_public_settings)

    async def scenario() -> None:  # noqa: C901, PLR0915 -- The same resource/control lifecycle must retain exact failure and unconditional cleanup.
        # This outer functional bound also covers fixture teardown if a real
        # cleanup regression ignores the release/cancel path below.  Timeout is
        # unconfirmed cleanup and failure, never permission to release a Store.
        async with asyncio.timeout(5 * FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with read_cases._active_case(initial_inputs, monkeypatch) as active:
                case = active.case
                async with case.wiring.paper_runtime(case.clock) as market:
                    source = market.native_source
                    assert isinstance(source, BinanceMarketSource)
                    producer = case.runtime.bind_native_protection(
                        clock_bundle=case.clock, market=source
                    )
                    owner = producer._owner
                    original_read_origin = paper_protection_source.read_origin
                    original_retire_stage = paper_protection_source.retire_stage
                    original_protection_close = type(producer).close
                    protection_close_entered = asyncio.Event()
                    original_error = RuntimeError("injected actual protection Writer failure")
                    error_observed = asyncio.Event()
                    cleanup_entered = asyncio.Event()
                    cleanup_release = asyncio.Event()
                    close_entered = asyncio.Event()
                    read_errors: list[BaseException] = []
                    actual_writers: list[WriterConnection] = []
                    cleanup_tasks: list[asyncio.Task[object] | None] = []
                    failure_cancelled: list[asyncio.Task[None]] = []
                    close_task: asyncio.Task[None] | None = None
                    control_passed = False

                    def fail_on_writer(writer: WriterConnection) -> Never:
                        # This callback runs through the actual Store Writer;
                        # no receipt, actor, root or retirement flag is donated.
                        actual_writers.append(writer)
                        raise original_error

                    def actual_writer_failure() -> object:
                        return case.paper.owner.call(
                            fail_on_writer,
                            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        )

                    async def observed_read_origin(
                        binding: paper_protection_source._ProtectionBinding,
                        publication_id: str,
                        event_ordinal: int,
                        *,
                        deadline_ns: int,
                    ) -> PaperProtectionOrigin:
                        try:
                            await case.runtime._observe(
                                actual_writer_failure,
                                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                                work=None,
                            )
                        except BaseException as error:
                            # protect_primary joins child cleanup before its
                            # outward error.  Observe original propagation here.
                            read_errors.append(error)
                            error_observed.set()
                            raise
                        return await original_read_origin(
                            binding,
                            publication_id,
                            event_ordinal,
                            deadline_ns=deadline_ns,
                        )

                    async def held_retire_stage(
                        binding: paper_protection_source._ProtectionBinding,
                        stage: paper_protection_source._ProtectionStage | None,
                    ) -> None:
                        cleanup_tasks.append(asyncio.current_task())
                        cleanup_entered.set()
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await cleanup_release.wait()
                        # Exactly one original call; the real Writer barrier,
                        # loans and pending accounting perform their own cleanup.
                        await original_retire_stage(binding, stage)

                    async def observed_protection_close(self: NativePaperProtection) -> None:
                        if self is producer:
                            protection_close_entered.set()
                        await original_protection_close(self)

                    async def external_close() -> None:
                        close_entered.set()
                        await case.runtime.close()

                    monkeypatch.setattr(type(producer), "close", observed_protection_close)
                    monkeypatch.setattr(
                        paper_protection_source, "read_origin", observed_read_origin
                    )
                    monkeypatch.setattr(paper_protection_source, "retire_stage", held_retire_stage)
                    deadline = (
                        case.paper.owner.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    )
                    caller = asyncio.create_task(
                        producer.protect_primary(
                            case.owner.machine_snapshot().publication_id,
                            0,
                            deadline_ns=deadline,
                        )
                    )
                    try:
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await error_observed.wait()
                            await cleanup_entered.wait()
                        assert read_errors == [original_error]
                        assert len(actual_writers) == 1
                        assert not actual_writers[0].closed
                        assert case.runtime._job.physical_reaped
                        assert len(owner.pending) == 1
                        retained = next(iter(owner.pending))
                        assert owner.pending[retained] is caller
                        assert cleanup_tasks == [retained]
                        assert not retained.done()
                        assert not caller.done()

                        close_task = asyncio.create_task(external_close())
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await close_entered.wait()
                            await protection_close_entered.wait()
                        # Event.set() does not yield: close has reached its real
                        # retirement join before the observing test resumes.
                        assert not close_task.done()
                        assert not case.runtime._retired
                        assert not case.paper.owner.closed
                        assert not actual_writers[0].closed

                        cleanup_release.set()
                        caller_error = await _retirement_outcome(caller)
                        close_error = await _retirement_outcome(close_task)
                        assert caller_error is original_error
                        assert close_error is not None
                        assert not isinstance(close_error, asyncio.CancelledError)
                        assert not isinstance(close_error, TimeoutError)
                        # Protection.close may conservatively retain a failure
                        # group because it joined this failed pending child.
                        assert _retirement_contains(close_error, original_error)
                        case.close_error = close_error
                        assert case.runtime._failure is original_error
                        assert original_error in owner.failures
                        assert not owner.pending
                        assert not owner.binding.stages
                        assert not owner.binding.origins
                        assert not owner.binding.economic.operations
                        assert not owner.binding.economic.issued
                        assert not paper_protection_source.has_pending(case.financial)
                        assert case.runtime._job.physical_reaped
                        assert not caller.cancelled()
                        assert not retained.cancelled()
                        assert not failure_cancelled
                        control_passed = True
                    finally:
                        cleanup_release.set()
                        if not control_passed:
                            # This line is failure evidence, never a passing assertion.
                            print(  # noqa: T201 -- One finite original-control failure record.
                                "RUNTIME-PROTECTION-CYCLE-FAILED-CONTROL "
                                + repr(
                                    {
                                        "original_writer_error_stored": case.runtime._failure
                                        is original_error,
                                        "writer_operation_calls": len(actual_writers),
                                        "publisher_reaped": case.runtime._job.physical_reaped,
                                        "full_close_entered": protection_close_entered.is_set(),
                                        "original_error_reached_child": error_observed.is_set(),
                                        "pending_protection_children": len(owner.pending),
                                        "runtime_retirement_done": None
                                        if case.runtime._retirement is None
                                        else case.runtime._retirement.done(),
                                        "runtime_fully_retired": case.runtime._retired,
                                    }
                                ),
                                flush=True,
                            )
                            # Failure-only escape for the old circular wait.
                            # Cancel only the real children owned at this exact
                            # protection boundary, after the control has failed.
                            for child, borrower in tuple(owner.pending.items()):
                                if borrower is caller and not child.done():
                                    failure_cancelled.append(child)
                                    child.cancel()
                            if close_task is None:
                                close_task = asyncio.create_task(external_close())
                            # Shield each actual caller and preserve failures.
                            # If this bound expires, cleanup remains unconfirmed;
                            # no task/Writer/Store release is asserted or forged.
                            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                                cleanup_results = await asyncio.gather(
                                    _retirement_outcome(caller),
                                    _retirement_outcome(close_task),
                                )
                            actual_close_error = cleanup_results[1]
                            if actual_close_error is not None and not isinstance(
                                actual_close_error, (TimeoutError, asyncio.CancelledError)
                            ):
                                case.close_error = actual_close_error

    asyncio.run(scenario())
