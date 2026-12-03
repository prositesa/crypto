"""Original durable protocol outcomes remain recoverable after execution expiry.

The existing FIFO fixture's PID/ACK DATA is not native worker or isolation proof.
These controls exercise original transport diagnostics, actual file barriers,
retained callbacks and physical pool joins. They never execute a new LAB job.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import suppress
from threading import Event
from typing import TYPE_CHECKING, NoReturn, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_process import (
    ALLOCATION,
    RECIPE,
    WAIT_NS,
    OwnerPortFixture,
    transport_storage,
)
from tests.unit.lab.test_lab_runtime import run
from tests.unit.lab.test_lab_spool import registered
from trader.learn.lab.process import (
    AdmissionRequest,
    BacktestDeadlines,
    CancellationSignal,
    FailedBacktestRun,
    FileLabDiagnostics,
    LabAdmissionHeldError,
    LabBacktestTransport,
    immutable_recipe,
)
from trader.sys.service import lab_runtime as factory_module
from trader.sys.service.lab_runtime import make_backtest_recovery
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.lab.process import DiagnosticArtifact
    from trader.learn.lab.runtime import LabBacktestRecovery
    from trader.sys.service.retained_job import RetainedJob

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def no_root_owner(*_args: object, **_kwargs: object) -> NoReturn:
    pytest.fail("recovery must not construct a Root owner or start an execution")


def saved_lifecycle(
    tmp_path: Path, *, admitted: bool = True
) -> tuple[FileLabDiagnostics, ManualClock, FailedBacktestRun]:
    spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    owner = OwnerPortFixture(clock, lambda: None)
    with (
        immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe,
        CancellationSignal() as cancellation,
    ):
        if not admitted:
            cancellation.cancel()
        original = LabBacktestTransport(
            spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
        ).run(
            batch.batch_id,
            batch.jobs[0].digest(),
            recipe,
            BacktestDeadlines(WAIT_NS, 2 * WAIT_NS, 3 * WAIT_NS),
            cancellation,
        )
    assert owner.closed
    assert original.before_durable
    assert original.failure_durable
    assert original.after is not None
    assert original.before.admission_attempted is admitted
    assert original.after.cleanup_complete is admitted
    assert bool(owner.admissions) is admitted
    return evidence, clock, original


def expire_all_execution_deadlines(clock: ManualClock, original: FailedBacktestRun) -> None:
    old = original.before
    delta = (
        max(
            old.deadline_utc_ns - clock.now_utc_ns(),
            old.deadline_ns - clock.monotonic_ns(),
            old.delivery_deadline_ns - clock.monotonic_ns(),
            old.cleanup_deadline_ns - clock.monotonic_ns(),
        )
        + 1
    )
    clock.advance_ns(delta)
    assert clock.now_utc_ns() > old.deadline_utc_ns
    assert clock.monotonic_ns() > old.cleanup_deadline_ns


def recovery_for(
    evidence: FileLabDiagnostics, clock: ManualClock, original: FailedBacktestRun
) -> LabBacktestRecovery:
    return make_backtest_recovery(
        evidence,
        clock,
        batch_id=original.before.batch_id,
        job_sha256=original.failure.job.digest(),
        deadline_ns=clock.monotonic_ns() + WAIT_NS,
        wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def assert_reader_joined(reader: LabBacktestRecovery) -> None:
    job = cast("RetainedJob[FailedBacktestRun | None] | None", reader._job)
    assert job is not None
    assert job.physical_reaped
    assert not job.uncollected
    assert all(not thread.is_alive() for thread in job._pool._threads)
    assert reader.reader_released


async def cancelled_close_observer(reader: LabBacktestRecovery) -> None:
    closing = reader._closing
    assert closing is not None
    observer = asyncio.create_task(reader.close())
    await asyncio.sleep(0)  # One loop handoff, not a polling wait.
    observer.cancel()
    with pytest.raises(asyncio.CancelledError):
        await observer
    assert reader._closing is closing
    assert not closing.done()


@pytest.mark.parametrize("admitted", [True, False])
def test_original_completed_lifecycle_survives_all_execution_deadlines_without_new_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, admitted: bool
) -> None:
    evidence, clock, original = saved_lifecycle(tmp_path, admitted=admitted)
    paths = tuple(evidence.directory.iterdir())
    original_bytes = {path: path.read_bytes() for path in paths}
    expire_all_execution_deadlines(clock, original)
    monkeypatch.setattr(factory_module, "ModelChannelBacktestOwner", no_root_owner)

    async def scenario() -> None:
        reader = recovery_for(evidence, clock, original)
        result = await reader.run()
        assert result is reader.result
        assert result is not None
        assert result.recovered
        assert result.before.canonical_bytes() == original.before.canonical_bytes()
        assert result.after == original.after
        assert result.failure == original.failure
        assert result.capture == original.capture
        assert result.retired == original.retired
        assert not result.failure_durable  # Only the original caller may publish its spool row.
        assert reader.error is None
        assert_reader_joined(reader)
        assert reader.release_ready
        assert await reader.close() is result
        with pytest.raises(RuntimeError, match="ONE_INVOCATION_ONLY"):
            await reader.run()

    run(scenario())
    assert {path: path.read_bytes() for path in paths} == original_bytes


def test_admission_without_original_cleanup_stays_held_after_expiry_and_reader_join(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    admission = AdmissionRequest(
        batch_id=batch.batch_id,
        job=batch.jobs[0],
        recipe_sha256=hashlib.sha256(RECIPE).hexdigest(),
        deadline_utc_ns=batch.deadline_utc_ns,
        deadline_ns=WAIT_NS,
        delivery_deadline_ns=2 * WAIT_NS,
        cleanup_deadline_ns=3 * WAIT_NS,
    )
    assert evidence.claim_admission(admission)
    clock.advance_ns(batch.deadline_utc_ns + 1)
    monkeypatch.setattr(factory_module, "ModelChannelBacktestOwner", no_root_owner)

    async def scenario() -> None:
        reader = make_backtest_recovery(
            evidence,
            clock,
            batch_id=batch.batch_id,
            job_sha256=batch.jobs[0].digest(),
            deadline_ns=clock.monotonic_ns() + WAIT_NS,
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        unread = make_backtest_recovery(
            evidence,
            clock,
            batch_id=batch.batch_id,
            job_sha256=batch.jobs[0].digest(),
            deadline_ns=clock.monotonic_ns() + WAIT_NS,
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert await unread.close() is None
        assert unread.reader_released
        assert not unread.release_ready  # Closing a reader is not observing original custody.
        with pytest.raises(LabAdmissionHeldError) as first:
            await reader.run()
        with pytest.raises(LabAdmissionHeldError) as closing:
            await reader.close()
        assert first.value is closing.value
        assert reader.error is first.value
        assert first.value.admission == admission
        assert first.value.before is None
        assert first.value.cleanup is None
        assert first.value.retired is None
        assert reader.result is None
        assert_reader_joined(reader)
        assert not reader.release_ready

    run(scenario())
    assert evidence.read_admission(batch.batch_id, batch.jobs[0].digest()) == admission


@pytest.mark.parametrize("observer", ["cancel", "timeout"])
def test_observer_can_leave_while_original_recovery_and_cleanup_are_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, observer: str
) -> None:
    evidence, clock, original = saved_lifecycle(tmp_path)
    expire_all_execution_deadlines(clock, original)
    original_publish = FileLabDiagnostics.publish
    entered, release = Event(), Event()
    held_once = False

    def held_publish(self: FileLabDiagnostics, artifact: DiagnosticArtifact) -> None:
        nonlocal held_once
        if self is evidence and not held_once:
            held_once = True
            entered.set()
            if not release.wait(3 * WAIT):
                raise TimeoutError("functional recovery barrier was not released")
        original_publish(self, artifact)

    monkeypatch.setattr(FileLabDiagnostics, "publish", held_publish)
    monkeypatch.setattr(factory_module, "ModelChannelBacktestOwner", no_root_owner)

    async def scenario() -> None:
        reader = recovery_for(evidence, clock, original)
        pending = asyncio.create_task(reader.run())
        try:
            assert await asyncio.to_thread(entered.wait, WAIT)
            if observer == "cancel":
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            else:
                with pytest.raises(TimeoutError):
                    await pending
            released_before = reader.reader_released
            available_before = reader.release_ready
            assert not released_before
            assert not available_before
            await cancelled_close_observer(reader)
            release.set()
            result = await reader.close()
            assert result is not None
            assert result is reader.result
            assert result.before == original.before
            assert result.after == original.after
            assert result.capture == original.capture
            assert reader.error is None
            assert reader.release_ready
            assert_reader_joined(reader)
        finally:
            release.set()
            with suppress(LabAdmissionHeldError, OSError):
                await reader.close()

    run(scenario())


def test_completed_original_result_survives_same_quantum_caller_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence, clock, original = saved_lifecycle(tmp_path)
    expire_all_execution_deadlines(clock, original)
    original_recover = FileLabDiagnostics.recover
    monkeypatch.setattr(factory_module, "ModelChannelBacktestOwner", no_root_owner)

    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        pending: asyncio.Task[FailedBacktestRun | None]

        def complete_then_cancel(
            self: FileLabDiagnostics, batch_id: str, job_sha256: str
        ) -> FailedBacktestRun | None:
            result = original_recover(self, batch_id, job_sha256)
            loop.call_soon_threadsafe(pending.cancel)
            return result

        monkeypatch.setattr(FileLabDiagnostics, "recover", complete_then_cancel)
        reader = recovery_for(evidence, clock, original)
        pending = asyncio.create_task(reader.run())
        with pytest.raises(asyncio.CancelledError):
            await pending
        result = await reader.close()
        assert result is not None
        assert result is reader.result
        assert result.capture == original.capture
        assert result.after == original.after
        assert reader.error is None
        assert reader.release_ready
        assert_reader_joined(reader)

    run(scenario())


def test_failed_identical_publication_barrier_remains_visible_and_can_be_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence, clock, original = saved_lifecycle(tmp_path)
    expire_all_execution_deadlines(clock, original)
    original_publish = FileLabDiagnostics.publish
    failure = OSError("original durability barrier failure")
    refuse_once = True

    def fail_once(self: FileLabDiagnostics, artifact: DiagnosticArtifact) -> None:
        nonlocal refuse_once
        if self is evidence and refuse_once:
            refuse_once = False
            raise failure
        original_publish(self, artifact)

    monkeypatch.setattr(FileLabDiagnostics, "publish", fail_once)
    monkeypatch.setattr(factory_module, "ModelChannelBacktestOwner", no_root_owner)

    async def scenario() -> None:
        failed = recovery_for(evidence, clock, original)
        with pytest.raises(OSError, match="original durability barrier failure") as operation:
            await failed.run()
        with pytest.raises(OSError, match="original durability barrier failure") as closing:
            await failed.close()
        assert operation.value is closing.value is failure
        assert failed.error is failure
        assert_reader_joined(failed)
        assert not failed.release_ready
        retry = recovery_for(evidence, clock, original)
        result = await retry.run()
        assert result is not None
        assert result.before == original.before
        assert result.after == original.after
        assert result.capture == original.capture
        assert retry.release_ready
        assert_reader_joined(retry)

    run(scenario())


@pytest.mark.parametrize("expired_reader", [False, True])
def test_missing_lifecycle_is_not_execution_and_reader_budget_is_independent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, expired_reader: bool
) -> None:
    _spool, evidence = transport_storage(tmp_path)
    batch, clock = registered(), ManualClock(0)
    clock.advance_ns(batch.deadline_utc_ns + 1)
    monkeypatch.setattr(factory_module, "ModelChannelBacktestOwner", no_root_owner)

    async def scenario() -> None:
        reader = make_backtest_recovery(
            evidence,
            clock,
            batch_id=batch.batch_id,
            job_sha256=batch.jobs[0].digest(),
            deadline_ns=clock.monotonic_ns() + (0 if expired_reader else WAIT_NS),
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        if expired_reader:
            with pytest.raises(TimeoutError, match="RETAINED_DEADLINE_EXPIRED") as first:
                await reader.run()
            with pytest.raises(TimeoutError, match="RETAINED_DEADLINE_EXPIRED") as closing:
                await reader.close()
            assert first.value is closing.value
            assert reader.error is first.value
            assert not reader.release_ready
        else:
            assert await reader.run() is None
            assert await reader.close() is None
            assert reader.error is None
            assert reader.release_ready
        assert reader.result is None
        assert_reader_joined(reader)

    run(scenario())
    assert tuple(evidence.directory.iterdir()) == ()
