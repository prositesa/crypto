"""CACHE proposal: actual retained protection child versus Runtime retirement.

Inject this test and its helpers into the existing protection test module.  It
does not replace the RuntimeInterrupt/cancellation controls.  No product module
is imported by the static preparation of this file.

The old implementation fails at ``error_observed.wait()``: its error branch
joins full Runtime retirement, which joins the same retained protection child.
Only that failed control permits cancellation of the exact owned child during
bounded teardown.  A passing run never cancels a product Task.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Never

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_read_data as read_cases
from trader.sys.service import paper_protection_source as source_module

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import PaperProtectionOrigin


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
    except BaseException as error:
        return error
    return None


def test_runtime_error_reaps_publisher_before_joining_protection_child(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        # This outer functional bound also covers fixture teardown if a real
        # cleanup regression ignores the release/cancel path below.  Timeout is
        # unconfirmed cleanup and failure, never permission to release a Store.
        async with asyncio.timeout(5 * FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with read_cases._active_case(initial_inputs, monkeypatch) as active:
                case = active.case
                async with case.wiring.paper_runtime(case.clock) as market:
                    producer = case.runtime.bind_native_protection(
                        clock_bundle=case.clock, market=market.native_source
                    )
                    owner = producer._owner
                    original_read_origin = source_module.read_origin
                    original_retire_stage = source_module.retire_stage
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
                        binding: source_module._ProtectionBinding,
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
                        binding: source_module._ProtectionBinding,
                        stage: source_module._ProtectionStage | None,
                    ) -> None:
                        cleanup_tasks.append(asyncio.current_task())
                        cleanup_entered.set()
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await cleanup_release.wait()
                        # Exactly one original call; the real Writer barrier,
                        # loans and pending accounting perform their own cleanup.
                        await original_retire_stage(binding, stage)

                    async def external_close() -> None:
                        close_entered.set()
                        await case.runtime.close()

                    monkeypatch.setattr(source_module, "read_origin", observed_read_origin)
                    monkeypatch.setattr(source_module, "retire_stage", held_retire_stage)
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
                        assert not source_module.has_pending(case.financial)
                        assert case.runtime._job.physical_reaped
                        assert not caller.cancelled()
                        assert not retained.cancelled()
                        assert not failure_cancelled
                        control_passed = True
                    finally:
                        cleanup_release.set()
                        if not control_passed:
                            # Failure-only escape for the old circular wait.
                            # Cancel only the real children owned at this exact
                            # protection boundary, after the control has failed.
                            for child in tuple(owner.pending):
                                if not child.done():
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
