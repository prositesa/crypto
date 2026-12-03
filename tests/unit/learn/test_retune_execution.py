"""Real Store/FS custody and original ModelChannel lifetime composition.

The native rule/strategy registration and recipe files are real. ScriptedRoot is
the original P12 UNIX transport fixture, with synthetic diagnostics and no UID,
financial execution, report, order or phase-acceptance claim.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_process import OwnerPortFixture
from tests.unit.lab.test_lab_runtime_recovery import (
    assert_reader_joined,
    expire_all_execution_deadlines,
    no_root_owner,
)
from tests.unit.lab.test_lab_spool import make_spool
from tests.unit.learn.runtime.test_generated_study_producer import (
    original_study,
    persisted_recipe,
    producer,
    runtime,
)
from tests.unit.sys.service.test_backtest_channel import (
    CONTROL,
    STDERR,
    ScriptedRoot,
    fixture_request,
)
from trader.learn.lab.jobs import LabCoordinator
from trader.learn.lab.model_channel import ChannelBudget
from trader.learn.lab.process import (
    AdmissionRequest,
    BacktestDeadlines,
    CancellationSignal,
    FileLabDiagnostics,
    LabAdmissionHeldError,
    LabBacktestTransport,
    immutable_recipe,
    open_registered_inputs,
)
from trader.learn.lab.runtime import (
    LabBacktestRecovery,
    LabBacktestRuntime,
    LabBacktestRuntimeError,
)
from trader.learn.lab.spool import FileLabSpool
from trader.learn.retune import RetuneStudyRuntime
from trader.learn.retune_execution import (
    RetuneRecoveryCancelledError,
    RetuneRecoveryError,
    open_generated_retune_execution,
    recover_generated_retune,
    stage_generated_retune,
)
from trader.store.repos.lab import LabRepository
from trader.sys.service import lab_runtime as runtime_module
from trader.sys.service import model_channel as channel
from trader.sys.service.retained_job import RetainedJob
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.lab_worker import WorkerRequest

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from trader.learn.lab.process import DiagnosticArtifact, FailedBacktestRun
    from trader.learn.lab.produce import ProducedGeneratedJob
    from trader.learn.lab.study_produce import ProducedGeneratedStudy
    from trader.learn.retune import RetuneRun
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.clock import Clock
    from trader_domain.lab_ledger import FailedTrial

__all__ = ["runtime"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_RECIPE_BYTES = 1_048_576
_TOTAL_BYTES = 3_145_728


def storage(
    runtime: ExecutionStoreRuntime, root: Path
) -> tuple[FileLabSpool, FileLabDiagnostics, RetuneStudyRuntime]:
    spool_path, diagnostic_path = root / "spool", root / "diagnostics"
    spool_path.mkdir(mode=0o700)
    diagnostic_path.mkdir(mode=0o700)
    spool = make_spool(spool_path, lambda _: None)
    studies = RetuneStudyRuntime(LabCoordinator(LabRepository(runtime.core_writer), spool))
    return spool, FileLabDiagnostics(diagnostic_path, max_bytes=2_097_152), studies


async def staged(
    runtime: ExecutionStoreRuntime, root: Path
) -> tuple[FileLabSpool, FileLabDiagnostics, RetuneStudyRuntime, ProducedGeneratedStudy, RetuneRun]:
    spool, diagnostics, studies = storage(runtime, root)
    batch, _plan, candidates, recipe = original_study()
    produced, run = await stage_generated_retune(
        producer(runtime),
        studies,
        spool,
        batch,
        candidates=candidates,
        recipe=recipe,
        max_total_recipe_bytes=_TOTAL_BYTES,
        deadline_ns=_WAIT_NS,
    )
    return spool, diagnostics, studies, produced, run


def original_request(
    spool: FileLabSpool, packet: ProducedGeneratedJob, clock: Clock
) -> WorkerRequest:
    assert isinstance(clock, ManualClock)
    with spool.open_recipe(
        packet.batch_id,
        packet.recipe.job.digest(),
        expected_sha256=packet.input_sha256,
        max_recipe_bytes=_RECIPE_BYTES,
    ) as descriptor:
        data = os.read(descriptor, _RECIPE_BYTES)
    with (
        immutable_recipe(
            data, expected_sha256=packet.input_sha256, max_bytes=_RECIPE_BYTES
        ) as recipe,
        open_registered_inputs(
            spool,
            packet.batch_id,
            packet.recipe.job.digest(),
            recipe,
            max_recipe_bytes=_RECIPE_BYTES,
        ) as inputs,
    ):
        return fixture_request(inputs, clock)


def fixture_clock(runtime: ExecutionStoreRuntime) -> ManualClock:
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    return clock


async def _case_original_full_finishes_before_ready_recipes_and_any_admission(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, diagnostics, studies = storage(runtime, tmp_path)
    batch, plan, candidates, recipe = original_study()
    original = FileLabSpool.publish_recipe
    publications: list[str] = []

    def observed_publish(
        current: FileLabSpool,
        batch_id: str,
        job_sha256: str,
        data: bytes,
        *,
        expected_sha256: str,
        max_recipe_bytes: int,
    ) -> None:
        assert not runtime.core_writer.call(
            lambda writer: writer.transaction_active,
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        progress = studies.coordinator.repository.get(batch_id)
        assert progress.batch == batch
        assert progress.result is None
        assert progress.stages == ("SPOOLED",)
        assert diagnostics.read_admission(batch_id, job_sha256) is None
        original(
            current,
            batch_id,
            job_sha256,
            data,
            expected_sha256=expected_sha256,
            max_recipe_bytes=max_recipe_bytes,
        )
        publications.append(job_sha256)

    monkeypatch.setattr(FileLabSpool, "publish_recipe", observed_publish)
    produced, run = await stage_generated_retune(
        producer(runtime),
        studies,
        spool,
        batch,
        candidates=candidates,
        recipe=recipe,
        max_total_recipe_bytes=_TOTAL_BYTES,
        deadline_ns=_WAIT_NS,
    )
    assert run.plan == plan
    assert run.committed is None
    assert run.baseline_parameters is not None
    assert len(run.baseline_parameters) == 9
    assert publications == [packet.recipe.job.digest() for packet in produced.jobs]
    for packet in produced.jobs:
        assert persisted_recipe(spool, packet, _RECIPE_BYTES) == packet.input_bytes
    assert spool.failures(batch.batch_id) == ()


def test_original_full_finishes_before_ready_recipes_and_any_admission(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_original_full_finishes_before_ready_recipes_and_any_admission(
            runtime, tmp_path, monkeypatch
        )
    )


async def _case_publication_failure_keeps_original_registration_and_exact_retry(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, diagnostics, studies = storage(runtime, tmp_path)
    batch, _plan, candidates, recipe = original_study()
    original = FileLabSpool.publish_recipe
    published: list[tuple[str, bytes]] = []

    def interrupted_publish(
        current: FileLabSpool,
        batch_id: str,
        job_sha256: str,
        data: bytes,
        *,
        expected_sha256: str,
        max_recipe_bytes: int,
    ) -> None:
        if published:
            raise OSError("synthetic original filesystem publication failure")
        original(
            current,
            batch_id,
            job_sha256,
            data,
            expected_sha256=expected_sha256,
            max_recipe_bytes=max_recipe_bytes,
        )
        published.append((job_sha256, data))

    monkeypatch.setattr(FileLabSpool, "publish_recipe", interrupted_publish)
    with pytest.raises(OSError, match="filesystem publication failure"):
        await stage_generated_retune(
            producer(runtime),
            studies,
            spool,
            batch,
            candidates=candidates,
            recipe=recipe,
            max_total_recipe_bytes=_TOTAL_BYTES,
            deadline_ns=_WAIT_NS,
        )
    resumed = studies.resume(batch.batch_id)
    assert resumed.committed is None
    ((first_sha, first_bytes),) = published
    first_path = spool.directory / batch.batch_id / (first_sha + ".recipe")
    first_inode = first_path.stat().st_ino
    for job in batch.jobs:
        assert diagnostics.read_admission(batch.batch_id, job.digest()) is None
    monkeypatch.setattr(FileLabSpool, "publish_recipe", original)
    produced, restored = await stage_generated_retune(
        producer(runtime),
        studies,
        spool,
        batch,
        candidates=candidates,
        recipe=recipe,
        max_total_recipe_bytes=_TOTAL_BYTES,
        deadline_ns=_WAIT_NS,
    )
    assert restored == resumed
    assert first_path.read_bytes() == first_bytes
    assert first_path.stat().st_ino == first_inode
    for packet in produced.jobs:
        assert persisted_recipe(spool, packet, _RECIPE_BYTES) == packet.input_bytes


def test_publication_failure_keeps_original_registration_and_exact_retry(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_publication_failure_keeps_original_registration_and_exact_retry(
            runtime, tmp_path, monkeypatch
        )
    )


async def _case_missing_persisted_recipe_refuses_before_runtime_admission(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    spool, diagnostics, studies, produced, run = await staged(runtime, tmp_path)
    packet = produced.jobs[0]
    request = original_request(spool, packet, runtime.clock)
    path = spool.directory / run.batch.batch_id / (request.job_sha256 + ".recipe")
    path.unlink()
    resumed = studies.resume(run.batch.batch_id)
    with pytest.raises(FileNotFoundError):
        async with open_generated_retune_execution(
            resumed,
            spool,
            diagnostics,
            runtime.clock,
            model_path=tmp_path / "absent-original-root.sock",
            request=request,
            budget=ChannelBudget(CONTROL, STDERR, 3 * _WAIT_NS),
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            make_runtime=runtime_module.make_backtest_runtime,
        ):
            pytest.fail("missing original bytes must not admit a runtime")
    assert diagnostics.read_admission(run.batch.batch_id, request.job_sha256) is None
    assert spool.failures(run.batch.batch_id) == ()


def test_missing_persisted_recipe_refuses_before_runtime_admission(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    asyncio.run(_case_missing_persisted_recipe_refuses_before_runtime_admission(runtime, tmp_path))


async def _case_expired_original_production_deadline_creates_no_registration_or_recipe(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    spool, _diagnostics, studies = storage(runtime, tmp_path)
    batch, _plan, candidates, recipe = original_study()
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
        await stage_generated_retune(
            producer(runtime),
            studies,
            spool,
            batch,
            candidates=candidates,
            recipe=recipe,
            max_total_recipe_bytes=_TOTAL_BYTES,
            deadline_ns=runtime.clock.monotonic_ns(),
        )
    assert studies.coordinator.repository.recovery_boundary() is None
    assert tuple(spool.directory.iterdir()) == ()


def test_expired_original_production_deadline_creates_no_registration_or_recipe(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    asyncio.run(
        _case_expired_original_production_deadline_creates_no_registration_or_recipe(
            runtime, tmp_path
        )
    )


async def _case_original_runtime_returns_durable_partial_and_preserves_unknown(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    unknown: bool,
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)
    spool, diagnostics, studies, produced, run = await staged(runtime, tmp_path)
    packet = produced.jobs[0]
    request = original_request(spool, packet, runtime.clock)
    root = ScriptedRoot(
        tmp_path / "original-model.sock",
        fixture_clock(runtime),
        request,
        proof_change={"worker_pid": 9999} if unknown else None,
    )
    serving = asyncio.create_task(root.serve())
    native: LabBacktestRuntime | None = None
    try:
        expectation = pytest.raises(LabBacktestRuntimeError) if unknown else nullcontext()
        with expectation as caught:
            async with open_generated_retune_execution(
                run,
                spool,
                diagnostics,
                runtime.clock,
                model_path=root.path,
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * _WAIT_NS),
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                make_runtime=runtime_module.make_backtest_runtime,
            ) as native:
                await native.run()
        await serving
        assert native is not None
        if unknown:
            assert caught is not None
            assert native.error is caught.value
        result = native.result
        assert result is not None
        assert result.failure_durable
        assert result.after is not None
        assert result.after.cleanup_complete is not unknown
        assert native.release_ready is not unknown
        assert spool.failures(run.batch.batch_id) == (result.failure,)
        assert studies.resume(run.batch.batch_id).committed is None
        assert root.calls == ["open_job", "job_started", "retire", "retired"]
        assert native.request is request
        if not unknown:
            reopened_spool = make_spool(spool.directory, lambda _: None)
            async with open_generated_retune_execution(
                studies.resume(run.batch.batch_id),
                reopened_spool,
                diagnostics,
                runtime.clock,
                model_path=root.path,
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * _WAIT_NS),
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                make_runtime=runtime_module.make_backtest_runtime,
            ) as reopened:
                recovered = await reopened.run()
            assert recovered.recovered
            assert recovered.failure == result.failure
            assert root.calls == ["open_job", "job_started", "retire", "retired"]
    finally:
        if native is not None:
            with suppress(LabBacktestRuntimeError):
                await native.close()
        serving.cancel()
        await asyncio.gather(serving, return_exceptions=True)


@pytest.mark.parametrize("unknown", [False, True])
def test_original_runtime_returns_durable_partial_and_preserves_unknown(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    unknown: bool,
) -> None:
    asyncio.run(
        _case_original_runtime_returns_durable_partial_and_preserves_unknown(
            runtime, tmp_path, monkeypatch, unknown=unknown
        )
    )


def assert_cancelled_original(native: LabBacktestRuntime, spool: FileLabSpool) -> None:
    assert native.release_ready
    result = native.result
    assert result is not None
    assert result.failure.outcome == "ABORTED"
    assert result.after is not None
    assert result.after.cleanup_complete
    assert spool.failures(native.batch.batch_id) == (result.failure,)


async def _case_cancellation_settles_original_close_before_recipe_lifetime_ends(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)
    admitted, release, closing = asyncio.Event(), asyncio.Event(), asyncio.Event()
    original_send = channel._Control.send_rights
    original_close = LabBacktestRuntime.close

    async def held_output(
        control: channel._Control,
        record: dict[str, object],
        descriptors: Sequence[int],
        deadline_ns: int,
    ) -> None:
        await original_send(control, record, descriptors, deadline_ns)
        if record["op"] == "job_started":
            admitted.set()
            await release.wait()

    async def observed_close(current: LabBacktestRuntime) -> object:
        closing.set()
        return await original_close(current)

    monkeypatch.setattr(channel._Control, "send_rights", held_output)
    monkeypatch.setattr(LabBacktestRuntime, "close", observed_close)
    spool, diagnostics, _studies, produced, run = await staged(runtime, tmp_path)
    request = original_request(spool, produced.jobs[0], runtime.clock)
    original_deadline = request.deadline_mono_ns
    root = ScriptedRoot(tmp_path / "original-model.sock", fixture_clock(runtime), request)
    serving = asyncio.create_task(root.serve())
    observed: list[LabBacktestRuntime] = []

    async def execute() -> None:
        async with open_generated_retune_execution(
            run,
            spool,
            diagnostics,
            runtime.clock,
            model_path=root.path,
            request=request,
            budget=ChannelBudget(CONTROL, STDERR, 3 * _WAIT_NS),
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            make_runtime=runtime_module.make_backtest_runtime,
        ) as native:
            observed.append(native)
            await native.run()

    pending = asyncio.create_task(execute())
    try:
        await asyncio.wait_for(admitted.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        pending.cancel()
        await asyncio.wait_for(closing.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not pending.done()
        pending.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await pending
        await serving
        (native,) = observed
        assert_cancelled_original(native, spool)
        assert native.request is request
        assert request.deadline_mono_ns == original_deadline
    finally:
        release.set()
        await asyncio.gather(pending, return_exceptions=True)
        for native in observed:
            with suppress(LabBacktestRuntimeError):
                await native.close()
        serving.cancel()
        await asyncio.gather(serving, return_exceptions=True)


def test_cancellation_settles_original_close_before_recipe_lifetime_ends(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_cancellation_settles_original_close_before_recipe_lifetime_ends(
            runtime, tmp_path, monkeypatch
        )
    )


@dataclass(frozen=True, slots=True)
class SavedRetuneRecovery:
    spool: FileLabSpool
    diagnostics: FileLabDiagnostics
    run: RetuneRun
    request: WorkerRequest
    original: FailedBacktestRun
    clock: ManualClock
    other_recipe_sha256: str


async def saved_retune_lifecycle(runtime: ExecutionStoreRuntime, root: Path) -> SavedRetuneRecovery:
    """The original 007 transport lifecycle with actual registered P15 inputs.

    Only its existing FIFO protocol owner supplies synthetic PID/ACK DATA. No
    Root service, worker, native isolation or financial acceptance is fabricated.
    """
    spool, diagnostics, _studies, produced, run = await staged(runtime, root)
    packet = produced.jobs[0]
    clock = fixture_clock(runtime)
    owner = OwnerPortFixture(clock, lambda: None)
    try:
        with (
            immutable_recipe(
                packet.input_bytes,
                expected_sha256=packet.input_sha256,
                max_bytes=_RECIPE_BYTES,
            ) as recipe,
            CancellationSignal() as cancellation,
        ):
            original = LabBacktestTransport(
                spool, diagnostics, owner, clock, max_recipe_bytes=_RECIPE_BYTES
            ).run(
                run.batch.batch_id,
                packet.recipe.job.digest(),
                recipe,
                BacktestDeadlines(_WAIT_NS, 2 * _WAIT_NS, 3 * _WAIT_NS),
                cancellation,
            )
        assert owner.opened is not None
        request = owner.opened.consumer.request
    finally:
        owner.close()
    assert owner.closed
    assert original.before_durable
    assert original.failure_durable
    assert original.after is not None
    assert original.after.cleanup_complete
    return SavedRetuneRecovery(
        spool, diagnostics, run, request, original, clock, produced.jobs[1].input_sha256
    )


async def _case_recovery_after_all_worker_deadlines_joins_before_actual_failure_ack(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = await saved_retune_lifecycle(runtime, tmp_path)
    expire_all_execution_deadlines(case.clock, case.original)
    original_request_bytes = case.request.canonical_bytes()
    original_files = {path: path.read_bytes() for path in case.diagnostics.directory.iterdir()}
    original_run = LabBacktestRecovery.run
    original_record = FileLabSpool.record_failure
    readers: list[LabBacktestRecovery] = []
    publications: list[str] = []

    async def observe_reader(reader: LabBacktestRecovery) -> FailedBacktestRun | None:
        readers.append(reader)
        return await original_run(reader)

    def original_ack(current: FileLabSpool, batch_id: str, failure: FailedTrial) -> None:
        assert current is case.spool
        (reader,) = readers
        assert_reader_joined(reader)
        assert reader.result is not None
        assert not reader.result.failure_durable
        original_record(current, batch_id, failure)
        publications.append(batch_id)

    monkeypatch.setattr(LabBacktestRecovery, "run", observe_reader)
    monkeypatch.setattr(FileLabSpool, "record_failure", original_ack)
    monkeypatch.setattr(FileLabSpool, "open_recipe", no_root_owner)
    monkeypatch.setattr(runtime_module, "ModelChannelBacktestOwner", no_root_owner)
    read_deadline = case.clock.monotonic_ns() + _WAIT_NS
    result = await recover_generated_retune(
        case.run,
        case.spool,
        case.diagnostics,
        case.clock,
        request=case.request,
        read_deadline_ns=read_deadline,
        wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        make_recovery=runtime_module.make_backtest_recovery,
    )
    assert result is not None
    assert result.failure_durable
    assert result.recovered
    assert result.failure == case.original.failure
    assert result.before == case.original.before
    assert result.after == case.original.after
    assert result.capture == case.original.capture
    assert result.retired == case.original.retired
    assert publications == [case.run.batch.batch_id]
    assert readers[0].deadline_ns == read_deadline
    assert case.request.canonical_bytes() == original_request_bytes
    assert {
        path: path.read_bytes() for path in case.diagnostics.directory.iterdir()
    } == original_files


def test_recovery_after_all_worker_deadlines_joins_before_actual_failure_ack(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_recovery_after_all_worker_deadlines_joins_before_actual_failure_ack(
            runtime, tmp_path, monkeypatch
        )
    )


async def _case_recovery_none_requires_an_observed_empty_lifecycle(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    expired_read: bool,
) -> None:
    spool, diagnostics, _studies, produced, run = await staged(runtime, tmp_path)
    request = original_request(spool, produced.jobs[0], runtime.clock)
    monkeypatch.setattr(FileLabSpool, "open_recipe", no_root_owner)
    monkeypatch.setattr(runtime_module, "ModelChannelBacktestOwner", no_root_owner)
    deadline_ns = runtime.clock.monotonic_ns() + (0 if expired_read else _WAIT_NS)
    if expired_read:
        with pytest.raises(RetuneRecoveryError) as caught:
            await recover_generated_retune(
                run,
                spool,
                diagnostics,
                runtime.clock,
                request=request,
                read_deadline_ns=deadline_ns,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                make_recovery=runtime_module.make_backtest_recovery,
            )
        assert any(isinstance(error, TimeoutError) for error in caught.value.causes)
        assert caught.value.result is None
        assert caught.value.reader.deadline_ns == deadline_ns
        assert_reader_joined(caught.value.reader)
        assert not caught.value.reader.release_ready
    else:
        assert (
            await recover_generated_retune(
                run,
                spool,
                diagnostics,
                runtime.clock,
                request=request,
                read_deadline_ns=deadline_ns,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                make_recovery=runtime_module.make_backtest_recovery,
            )
            is None
        )
    assert tuple(diagnostics.directory.iterdir()) == ()
    assert spool.failures(run.batch.batch_id) == ()


@pytest.mark.parametrize("expired_read", [False, True])
def test_recovery_none_requires_an_observed_empty_lifecycle(
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    expired_read: bool,
) -> None:
    asyncio.run(
        _case_recovery_none_requires_an_observed_empty_lifecycle(
            runtime, tmp_path, monkeypatch, expired_read
        )
    )


async def _case_recovery_held_admission_remains_unknown_after_the_original_reader_joins(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, diagnostics, _studies, produced, run = await staged(runtime, tmp_path)
    request = original_request(spool, produced.jobs[0], runtime.clock)
    admission = AdmissionRequest(
        batch_id=run.batch.batch_id,
        job=produced.jobs[0].recipe.job,
        recipe_sha256=request.recipe_sha256,
        deadline_utc_ns=request.deadline_utc_ns,
        deadline_ns=request.deadline_mono_ns,
        delivery_deadline_ns=request.delivery_deadline_mono_ns,
        cleanup_deadline_ns=3 * _WAIT_NS,
    )
    assert diagnostics.claim_admission(admission)
    clock = fixture_clock(runtime)
    clock.advance_ns(request.deadline_utc_ns + 1)
    monkeypatch.setattr(FileLabSpool, "open_recipe", no_root_owner)
    monkeypatch.setattr(runtime_module, "ModelChannelBacktestOwner", no_root_owner)
    with pytest.raises(RetuneRecoveryError) as caught:
        await recover_generated_retune(
            run,
            spool,
            diagnostics,
            clock,
            request=request,
            read_deadline_ns=clock.monotonic_ns() + _WAIT_NS,
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            make_recovery=runtime_module.make_backtest_recovery,
        )
    held = [error for error in caught.value.causes if isinstance(error, LabAdmissionHeldError)]
    assert len(held) == 1
    assert held[0].admission == admission
    assert caught.value.result is None
    assert_reader_joined(caught.value.reader)
    assert not caught.value.reader.release_ready
    assert diagnostics.read_admission(run.batch.batch_id, request.job_sha256) == admission
    assert spool.failures(run.batch.batch_id) == ()


def test_recovery_held_admission_remains_unknown_after_the_original_reader_joins(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_recovery_held_admission_remains_unknown_after_the_original_reader_joins(
            runtime, tmp_path, monkeypatch
        )
    )


async def _case_recovery_retains_original_data_when_the_supplied_recipe_binding_differs(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    case = await saved_retune_lifecycle(runtime, tmp_path)
    # The other SHA belongs to an actual different registered candidate's recipe.
    assert case.other_recipe_sha256 != case.request.recipe_sha256
    external_request = WorkerRequest.model_validate(
        case.request.model_dump() | {"recipe_sha256": case.other_recipe_sha256}
    )
    before = case.spool.failures(case.run.batch.batch_id)
    with pytest.raises(RetuneRecoveryError) as caught:
        await recover_generated_retune(
            case.run,
            case.spool,
            case.diagnostics,
            case.clock,
            request=external_request,
            read_deadline_ns=case.clock.monotonic_ns() + _WAIT_NS,
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            make_recovery=runtime_module.make_backtest_recovery,
        )
    assert any(isinstance(error, ValueError) for error in caught.value.causes)
    assert caught.value.result is not None
    assert not caught.value.result.failure_durable
    assert caught.value.result.before == case.original.before
    assert_reader_joined(caught.value.reader)
    assert case.spool.failures(case.run.batch.batch_id) == before


def test_recovery_retains_original_data_when_the_supplied_recipe_binding_differs(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    asyncio.run(
        _case_recovery_retains_original_data_when_the_supplied_recipe_binding_differs(
            runtime, tmp_path
        )
    )


async def _case_recovery_retries_the_original_failure_directory_barrier_before_claiming_durability(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = await saved_retune_lifecycle(runtime, tmp_path)
    expire_all_execution_deadlines(case.clock, case.original)
    directory = (case.spool.directory / case.run.batch.batch_id).stat()
    original_fsync = os.fsync
    failure = OSError("original spool directory barrier failed")

    def failed_barrier(descriptor: int) -> None:
        actual = os.fstat(descriptor)
        if (actual.st_dev, actual.st_ino) == (directory.st_dev, directory.st_ino):
            raise failure
        original_fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", failed_barrier)
        with pytest.raises(RetuneRecoveryError) as caught:
            await recover_generated_retune(
                case.run,
                case.spool,
                case.diagnostics,
                case.clock,
                request=case.request,
                read_deadline_ns=case.clock.monotonic_ns() + _WAIT_NS,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                make_recovery=runtime_module.make_backtest_recovery,
            )
    assert failure in caught.value.causes
    assert caught.value.result is not None
    assert not caught.value.result.failure_durable
    assert_reader_joined(caught.value.reader)
    recovered = await recover_generated_retune(
        case.run,
        case.spool,
        case.diagnostics,
        case.clock,
        request=case.request,
        read_deadline_ns=case.clock.monotonic_ns() + _WAIT_NS,
        wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        make_recovery=runtime_module.make_backtest_recovery,
    )
    assert recovered is not None
    assert recovered.failure_durable
    assert recovered.failure == case.original.failure
    assert recovered.before == case.original.before


def test_recovery_retries_the_original_failure_directory_barrier_before_claiming_durability(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_recovery_retries_the_original_failure_directory_barrier_before_claiming_durability(
            runtime, tmp_path, monkeypatch
        )
    )


async def _case_repeated_cancellation_retains_the_late_completed_result_after_actual_join(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = await saved_retune_lifecycle(runtime, tmp_path)
    expire_all_execution_deadlines(case.clock, case.original)
    original_publish, original_close = FileLabDiagnostics.publish, LabBacktestRecovery.close
    entered, release = Event(), Event()
    closing = asyncio.Event()
    held_once = False

    def held_publish(current: FileLabDiagnostics, artifact: DiagnosticArtifact) -> None:
        nonlocal held_once
        if current is case.diagnostics and not held_once:
            held_once = True
            entered.set()
            if not release.wait(3 * FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                raise TimeoutError("functional original reader barrier was not released")
        original_publish(current, artifact)

    async def observed_close(reader: LabBacktestRecovery) -> FailedBacktestRun | None:
        closing.set()
        return await original_close(reader)

    monkeypatch.setattr(FileLabDiagnostics, "publish", held_publish)
    monkeypatch.setattr(LabBacktestRecovery, "close", observed_close)
    read_deadline = case.clock.monotonic_ns() + _WAIT_NS
    pending = asyncio.create_task(
        recover_generated_retune(
            case.run,
            case.spool,
            case.diagnostics,
            case.clock,
            request=case.request,
            read_deadline_ns=read_deadline,
            wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            make_recovery=runtime_module.make_backtest_recovery,
        )
    )
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        pending.cancel()
        await asyncio.wait_for(closing.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not pending.done()
        pending.cancel()
        release.set()
        with pytest.raises(RetuneRecoveryCancelledError) as caught:
            await pending
        assert isinstance(caught.value, asyncio.CancelledError)
        assert any(isinstance(error, asyncio.CancelledError) for error in caught.value.causes)
        assert caught.value.result is not None
        assert caught.value.result.failure_durable
        assert caught.value.result.before == case.original.before
        assert caught.value.result.after == case.original.after
        assert caught.value.reader.deadline_ns == read_deadline
        assert_reader_joined(caught.value.reader)
        assert caught.value.reader.release_ready
    finally:
        release.set()
        await asyncio.gather(pending, return_exceptions=True)


def test_repeated_cancellation_retains_the_late_completed_result_after_actual_join(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_repeated_cancellation_retains_the_late_completed_result_after_actual_join(
            runtime, tmp_path, monkeypatch
        )
    )


async def _case_recovery_keeps_independent_pool_cleanup_and_failure_publication_errors(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = await saved_retune_lifecycle(runtime, tmp_path)
    original_reap, original_fsync = RetainedJob.reap, os.fsync
    cleanup = OSError("original reader cleanup report failed after join")
    publication = OSError("original failure publication barrier failed")
    directory = (case.spool.directory / case.run.batch.batch_id).stat()

    async def failed_after_join(current: RetainedJob[object]) -> None:
        await original_reap(current)
        raise cleanup

    def failed_barrier(descriptor: int) -> None:
        actual = os.fstat(descriptor)
        if (actual.st_dev, actual.st_ino) == (directory.st_dev, directory.st_ino):
            raise publication
        original_fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(RetainedJob, "reap", failed_after_join)
        patch.setattr(os, "fsync", failed_barrier)
        with pytest.raises(RetuneRecoveryError) as caught:
            await recover_generated_retune(
                case.run,
                case.spool,
                case.diagnostics,
                case.clock,
                request=case.request,
                read_deadline_ns=case.clock.monotonic_ns() + _WAIT_NS,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                make_recovery=runtime_module.make_backtest_recovery,
            )
    assert cleanup in caught.value.causes
    assert publication in caught.value.causes
    assert caught.value.result is not None
    assert not caught.value.result.failure_durable
    assert caught.value.result.before == case.original.before
    assert_reader_joined(caught.value.reader)
    assert not caught.value.reader.release_ready


def test_recovery_keeps_independent_pool_cleanup_and_failure_publication_errors(
    runtime: ExecutionStoreRuntime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asyncio.run(
        _case_recovery_keeps_independent_pool_cleanup_and_failure_publication_errors(
            runtime, tmp_path, monkeypatch
        )
    )
