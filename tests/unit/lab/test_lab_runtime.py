"""Actual async Core/thread/Unix pipe ownership with an explicitly scripted peer.

The peer's PID/UID DATA is not a native privileged worker or isolation proof.
The original transport, journal, pipe consumer and retained job all execute.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from contextlib import ExitStack, suppress
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_process import (
    ALLOCATION,
    RECIPE,
    WAIT_NS,
    transport_storage,
)
from tests.unit.lab.test_lab_spool import registered
from tests.unit.sys.service.test_backtest_channel import (
    CONTROL,
    STDERR,
    ScriptedRoot,
    fixture_request,
)
from trader.learn.lab.model_channel import ChannelBudget
from trader.learn.lab.process import (
    FailedBacktestRun,
    LabAdmissionHeldError,
    LabBacktestTransport,
    immutable_recipe,
    open_registered_inputs,
)
from trader.learn.lab.runtime import LabBacktestRuntime, LabBacktestRuntimeError
from trader.sys.service import model_channel as channel
from trader.sys.service.lab_runtime import make_backtest_runtime
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Awaitable, Sequence
    from pathlib import Path

    from trader.sys.service.retained_job import RetainedJob

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def run(scenario: Awaitable[None]) -> None:
    async def bounded() -> None:
        await asyncio.wait_for(scenario, 3 * WAIT)

    asyncio.run(bounded())


def assert_pool_joined(runtime: LabBacktestRuntime) -> None:
    job = cast("RetainedJob[None] | None", runtime._job)
    assert job is not None
    assert job.physical_reaped
    assert not job.uncollected
    assert job._pool._threads
    assert all(not worker.is_alive() for worker in job._pool._threads)
    assert runtime._signal_closed
    assert runtime._recipe_closed


async def assert_close_observer_can_leave_without_discarding_custody(
    runtime: LabBacktestRuntime,
) -> None:
    lease = runtime._recipe_fd
    assert lease is not None
    assert os.fstat(lease).st_size == len(RECIPE)
    available = runtime.release_ready
    assert not available
    closing = runtime._closing
    assert closing is not None
    assert not closing.done()
    observer = asyncio.create_task(runtime.close())
    await asyncio.sleep(0)  # One event-loop handoff, not a polling wait.
    observer.cancel()
    with pytest.raises(asyncio.CancelledError):
        await observer
    assert runtime._closing is closing
    assert not closing.done()


def test_real_async_caller_uses_original_channel_and_recovery_does_not_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)

    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with ExitStack() as producer:
            recipe = producer.enter_context(
                immutable_recipe(
                    RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
                )
            )
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            root = ScriptedRoot(tmp_path / "model.sock", clock, request)
            serving = asyncio.create_task(root.serve())
            runtime = make_backtest_runtime(
                spool,
                evidence,
                clock,
                model_path=root.path,
                batch=batch,
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
                recipe=recipe,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            try:
                available = runtime.release_ready
                assert not available
                result = await runtime.run()
                await serving
                assert isinstance(result, FailedBacktestRun)
                assert result.failure.outcome == "FAILED"
                assert result.after is not None
                assert result.after.cleanup_complete
                assert runtime.request is request
                assert runtime.result is result
                assert runtime.error is None
                assert runtime.release_ready
                assert_pool_joined(runtime)
                assert await runtime.close() is result
                with pytest.raises(RuntimeError, match="ONE_INVOCATION_ONLY"):
                    await runtime.run()
                recovered = make_backtest_runtime(
                    spool,
                    evidence,
                    clock,
                    model_path=root.path,
                    batch=batch,
                    request=request,
                    budget=runtime.budget,
                    recipe=recipe,
                    wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                try:
                    saved = await recovered.run()  # The original peer listener has closed.
                finally:
                    with suppress(LabBacktestRuntimeError):
                        await recovered.close()
                assert saved.recovered
                assert saved.failure == result.failure
                assert recovered.release_ready
                assert_pool_joined(recovered)
                assert root.calls == ["open_job", "job_started", "retire", "retired"]
                assert spool.failures(batch.batch_id) == (result.failure,)
            finally:
                serving.cancel()
                await asyncio.gather(serving, return_exceptions=True)
                with suppress(LabBacktestRuntimeError):
                    await runtime.close()

    run(scenario())


def test_caller_and_close_cancellation_retain_recipe_job_and_original_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)
    original_send = channel._Control.send_rights

    async def scenario() -> None:
        admitted, release = asyncio.Event(), asyncio.Event()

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

        monkeypatch.setattr(channel._Control, "send_rights", held_output)
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with ExitStack() as producer:
            recipe = producer.enter_context(
                immutable_recipe(
                    RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
                )
            )
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            root = ScriptedRoot(tmp_path / "model.sock", clock, request)
            serving = asyncio.create_task(root.serve())
            runtime = make_backtest_runtime(
                spool,
                evidence,
                clock,
                model_path=root.path,
                batch=batch,
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
                recipe=recipe,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            try:
                pending = asyncio.create_task(runtime.run())
                await admitted.wait()
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                assert runtime._signal is not None
                assert runtime._signal.requested
                # Close the producer's actual context while transport remains
                # blocked; the caller owns a distinct kernel recipe reference.
                producer.close()
                await assert_close_observer_can_leave_without_discarding_custody(runtime)
                release.set()
                result = await runtime.close()
                await serving
                assert result is not None
                assert result.failure.outcome == "ABORTED"
                assert result.capture.retirement_reason == "CANCELLED"
                assert result.after is not None
                assert result.after.cleanup_complete
                assert runtime.result is result
                assert runtime.release_ready
                assert_pool_joined(runtime)
                assert root.calls == ["open_job", "job_started", "retire", "retired"]
            finally:
                release.set()
                with suppress(LabBacktestRuntimeError):
                    await runtime.close()
                serving.cancel()
                await asyncio.gather(serving, return_exceptions=True)

    run(scenario())


def test_unknown_original_retirement_retains_actual_partial_and_independent_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(channel, "_root_peer", lambda _connection, _path: None)

    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe:
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            root = ScriptedRoot(
                tmp_path / "model.sock", clock, request, proof_change={"worker_pid": 9999}
            )
            serving = asyncio.create_task(root.serve())
            runtime = make_backtest_runtime(
                spool,
                evidence,
                clock,
                model_path=root.path,
                batch=batch,
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
                recipe=recipe,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            try:
                with pytest.raises(LabBacktestRuntimeError) as failed:
                    await runtime.run()
                await serving
                assert runtime.error is failed.value
                assert runtime.result is failed.value.result
                result = runtime.result
                assert result is not None
                assert result.capture.output is not None
                assert result.retired is None
                assert result.after is not None
                assert not result.after.cleanup_complete
                assert not runtime.release_ready
                assert_pool_joined(runtime)
                owner = failed.value.owner
                assert owner is runtime._owner
                assert owner is not None
                assert not owner.disposal_ready
                with pytest.raises(LabBacktestRuntimeError) as repeated:
                    await runtime.close()
                assert repeated.value is failed.value
                with pytest.raises(LabAdmissionHeldError):
                    # The original journal remains authoritative; no synthetic ACK/relaunch.
                    LabBacktestTransport(
                        spool, evidence, owner, clock, max_recipe_bytes=ALLOCATION
                    ).recover(batch.batch_id, request.job_sha256)
            finally:
                serving.cancel()
                await asyncio.gather(serving, return_exceptions=True)
                with suppress(LabBacktestRuntimeError):
                    await runtime.close()

    run(scenario())
