"""Real Store/FS custody and original ModelChannel lifetime composition.

The native rule/strategy registration and recipe files are real. ScriptedRoot is
the original P12 UNIX transport fixture, with synthetic diagnostics and no UID,
financial execution, report, order or phase-acceptance claim.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import nullcontext, suppress
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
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
    FileLabDiagnostics,
    immutable_recipe,
    open_registered_inputs,
)
from trader.learn.lab.runtime import LabBacktestRuntime, LabBacktestRuntimeError
from trader.learn.lab.spool import FileLabSpool
from trader.learn.retune import RetuneStudyRuntime
from trader.learn.retune_execution import (
    open_generated_retune_execution,
    stage_generated_retune,
)
from trader.store.repos.lab import LabRepository
from trader.sys.service import model_channel as channel
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from trader.learn.lab.produce import ProducedGeneratedJob
    from trader.learn.lab.study_produce import ProducedGeneratedStudy
    from trader.learn.retune import RetuneRun
    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.clock import Clock
    from trader_domain.lab_worker import WorkerRequest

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


async def test_original_full_finishes_before_ready_recipes_and_any_admission(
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


async def test_publication_failure_keeps_original_registration_and_exact_retry(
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


async def test_missing_persisted_recipe_refuses_before_runtime_admission(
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
        ):
            pytest.fail("missing original bytes must not admit a runtime")
    assert diagnostics.read_admission(run.batch.batch_id, request.job_sha256) is None
    assert spool.failures(run.batch.batch_id) == ()


async def test_expired_original_production_deadline_creates_no_registration_or_recipe(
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


@pytest.mark.parametrize("unknown", [False, True])
async def test_original_runtime_returns_durable_partial_and_preserves_unknown(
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


def assert_cancelled_original(native: LabBacktestRuntime, spool: FileLabSpool) -> None:
    assert native.release_ready
    result = native.result
    assert result is not None
    assert result.failure.outcome == "ABORTED"
    assert result.after is not None
    assert result.after.cleanup_complete
    assert spool.failures(native.batch.batch_id) == (result.failure,)


async def test_cancellation_settles_original_close_before_recipe_lifetime_ends(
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
