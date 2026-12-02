"""Worker policy/protocol controls, not physical UID/network isolation acceptance.

OS resource capture is deliberately synthetic in execution controls. Real regular input
descriptors, actual production recorded codecs/kernels and real FIFO transport are used.
The privileged launcher/service and native isolation proof remain separate obligations.
"""

import errno
import hashlib
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_recorded_job import packet
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.plan_eval import DecisionKind
from trader_domain.risk_evaluate import decide
from trader_domain.risk_ports import GateAnswer
from trader_lab import __main__ as entrypoint
from trader_lab import runner as runner_module
from trader_lab import worker as worker_module
from trader_lab.bundle import emit_worker_output
from trader_lab.runner import BacktestMode, KernelResult, RecordedPlanReplay, RunnerBinding
from trader_lab.worker import (
    ObservedLimit,
    ObservedResources,
    ResourceAdmission,
    WorkerOutput,
    WorkerRequest,
    run_worker,
)


def admission() -> ResourceAdmission:
    return ResourceAdmission(
        uid=12345,
        gid=12345,
        address_space_bytes=1 << 30,
        cpu_seconds=10,
        open_files=64,
        file_size_bytes=0,
        processes=1,
    )


def observations() -> ObservedResources:
    policy = admission()
    limits = (
        ("AS", policy.address_space_bytes),
        ("CPU", policy.cpu_seconds),
        ("NOFILE", policy.open_files),
        ("FSIZE", policy.file_size_bytes),
        ("NPROC", policy.processes),
        ("CORE", 0),
    )
    return ObservedResources(
        uid=policy.uid,
        euid=policy.uid,
        gid=policy.gid,
        egid=policy.gid,
        limits=tuple(
            ObservedLimit.model_validate({"name": name, "soft": value, "hard": value})
            for name, value in limits
        ),
    )


@contextmanager
def descriptors(tmp_path: Path) -> Iterator[tuple[WorkerRequest, int]]:
    value, operands = packet()
    assert operands.intent.sizing is not None
    job, recipe = value.job.canonical_bytes(), value.canonical_bytes()
    job_path, recipe_path = tmp_path / "job.json", tmp_path / "recipe.json"
    job_path.write_bytes(job)
    recipe_path.write_bytes(recipe)
    with ExitStack() as stack:
        job_fd = os.open(job_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, job_fd)
        recipe_fd = os.open(recipe_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, recipe_fd)
        read_fd, output_fd = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        stack.callback(os.close, read_fd)
        stack.callback(os.close, output_fd)
        yield (
            WorkerRequest(
                job_fd=job_fd,
                recipe_fd=recipe_fd,
                output_fd=output_fd,
                job_sha256=value.job.digest(),
                recipe_sha256=hashlib.sha256(recipe).hexdigest(),
                deadline_utc_ns=10 * PROCESSING_DEADLINE,
                deadline_mono_ns=PROCESSING_DEADLINE,
                delivery_deadline_mono_ns=20 * PROCESSING_DEADLINE,
                max_job_bytes=len(job),
                max_recipe_bytes=len(recipe),
                max_output_bytes=1_000_000,
                max_events=32,
                max_cases=4,
                bar_capacity=60,
                mode=BacktestMode.REFERENCE,
                reference_risk_fraction=Decimal(operands.intent.sizing.value),
                resources=admission(),
            ),
            read_fd,
        )


def test_actual_recorded_kernels_return_visible_incomplete_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    with descriptors(tmp_path) as (request, _):
        output = run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "INCOMPLETE"
    assert output.job_verified
    assert output.recipe_verified
    assert output.error_type is None
    assert output.execution_wire is not None
    assert output.remaining_bindings is not None
    assert RunnerBinding.FINANCIAL_UPDATES in output.remaining_bindings
    assert RunnerBinding.PLAN_TO_INTENT in output.remaining_bindings
    completed = TypeAdapter(tuple[KernelResult, ...]).validate_json(
        output.completed_cases_wire, strict=True
    )
    assert len(completed) == 1
    assert output.recorded_plans_wire is not None
    recorded = TypeAdapter(RecordedPlanReplay).validate_json(
        output.recorded_plans_wire, strict=True
    )
    assert tuple(row.kind for row in recorded.decisions) == (DecisionKind.FIRE,)
    assert WorkerOutput.from_bytes(output.canonical_bytes()) == output


@pytest.mark.parametrize("stop", ["cancel", "mono", "utc", "error"])
def test_cancellation_deadline_and_failure_keep_real_completed_risk_and_plan_results(
    stop: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    with descriptors(tmp_path) as (request, _):
        clock = ManualClock(0)
        cancelled = False
        original = decide

        def after_risk(*args: Any, **kwargs: Any) -> GateAnswer:
            nonlocal cancelled
            answer = original(*args, **kwargs)
            if stop == "cancel":
                cancelled = True
            elif stop == "mono":
                clock.advance_ns(request.deadline_mono_ns)
            elif stop == "utc":
                clock.step_utc_ns(request.deadline_utc_ns)
            return answer

        def failed_dispatch(*_args: Any, **_kwargs: Any) -> None:
            raise ValueError("synthetic downstream dispatch failure after the real risk result")

        monkeypatch.setattr(runner_module, "decide", after_risk)
        if stop == "error":
            monkeypatch.setattr(runner_module, "plan_dispatch", failed_dispatch)
        output = run_worker(request, clock, lambda: cancelled)
    assert (
        output.status
        == {"cancel": "CANCELLED", "mono": "TIMED_OUT", "utc": "TIMED_OUT", "error": "ERROR"}[stop]
    )
    completed = TypeAdapter(tuple[KernelResult, ...]).validate_json(
        output.completed_cases_wire, strict=True
    )
    assert len(completed) == 1
    assert output.recorded_plans_wire is not None
    recorded = TypeAdapter(RecordedPlanReplay).validate_json(
        output.recorded_plans_wire, strict=True
    )
    assert tuple(row.kind for row in recorded.decisions) == (DecisionKind.FIRE,)
    assert output.deadline_mono_ns == PROCESSING_DEADLINE
    assert output.deadline_utc_ns == 10 * PROCESSING_DEADLINE
    assert output.remaining_bindings is None
    assert (
        output.error_type
        == {
            "cancel": "RunnerCancelledError",
            "mono": "RunnerDeadlineError",
            "utc": "RunnerDeadlineError",
            "error": "ValueError",
        }[stop]
    )


@pytest.mark.parametrize("fault", ["job_digest", "recipe_digest", "allocation", "readonly"])
def test_input_descriptor_and_independent_raw_hash_failures_are_visible(
    fault: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    with descriptors(tmp_path) as (request, _):
        changes: dict[str, object] = {}
        if fault == "job_digest":
            changes["job_sha256"] = "0" * 64
        elif fault == "recipe_digest":
            changes["recipe_sha256"] = "0" * 64
        elif fault == "allocation":
            changes["max_recipe_bytes"] = request.max_recipe_bytes - 1
        else:
            with (tmp_path / "job.json").open("rb+") as writable:
                changed = WorkerRequest.model_validate(
                    request.model_dump() | {"job_fd": writable.fileno()}
                )
                output = run_worker(changed, ManualClock(0), lambda: False)
            assert output.status == "ERROR"
            assert not output.job_verified
            return
        changed = WorkerRequest.model_validate(request.model_dump() | changes)
        output = run_worker(changed, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert not output.recipe_verified
    assert output.execution_wire is None
    assert output.remaining_bindings is None
    assert output.completed_cases_wire == "[]"


def test_original_expired_lifetime_and_real_resource_mismatch_prevent_execution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    with descriptors(tmp_path) as (request, _):
        output = run_worker(request, ManualClock(request.deadline_utc_ns), lambda: False)
    assert output.status == "TIMED_OUT"
    assert not output.job_verified
    with descriptors(tmp_path) as (request, _):
        wrong_uid = ObservedResources.model_validate(observations().model_dump() | {"euid": 0})
        monkeypatch.setattr(worker_module, "observe_resources", lambda: wrong_uid)
        output = run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert output.phase == "OBSERVE"
    assert output.resources == wrong_uid
    assert output.execution_wire is None


def test_unlimited_native_resource_is_not_a_finite_admitted_limit() -> None:
    observed = observations()
    unlimited = ObservedLimit(name="AS", soft=-1, hard=-1)
    changed = ObservedResources.model_validate(
        observed.model_dump() | {"limits": (unlimited, *observed.limits[1:])}
    )
    with pytest.raises(ValueError, match="unlimited"):
        admission().require_observed(changed)


def test_fifo_delivery_is_canonical_bounded_and_has_an_independent_absolute_deadline(
    tmp_path: Path,
) -> None:
    data = canonical_bytes({"status": "INCOMPLETE"}) + b"\n"
    with descriptors(tmp_path) as (request, read_fd):
        clock = ManualClock(0, request.deadline_mono_ns)
        emit_worker_output(
            request.output_fd,
            data,
            max_bytes=len(data),
            deadline_mono_ns=request.delivery_deadline_mono_ns,
            clock=clock,
        )
        assert os.read(read_fd, len(data)) == data
        with pytest.raises(TimeoutError, match="delivery deadline"):
            emit_worker_output(
                request.output_fd,
                data,
                max_bytes=len(data),
                deadline_mono_ns=request.deadline_mono_ns,
                clock=clock,
            )
        with pytest.raises(ValueError, match="bounded"):
            emit_worker_output(
                request.output_fd,
                data,
                max_bytes=len(data) - 1,
                deadline_mono_ns=request.delivery_deadline_mono_ns,
                clock=clock,
            )
    destination = tmp_path / "not-a-pipe"
    with destination.open("wb") as stream, pytest.raises(ValueError, match="pipe"):
        emit_worker_output(
            stream.fileno(), data, max_bytes=len(data), deadline_mono_ns=100, clock=ManualClock(0)
        )
    assert destination.read_bytes() == b""


def test_entrypoint_closes_owned_fds_and_does_not_exit_as_a_finished_backtest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with descriptors(tmp_path) as (original, read_fd):
        owned = tuple(
            os.dup(fd) for fd in (original.job_fd, original.recipe_fd, original.output_fd)
        )
        request = WorkerRequest.model_validate(
            original.model_dump()
            | {"job_fd": owned[0], "recipe_fd": owned[1], "output_fd": owned[2]}
        )
        output = WorkerOutput(
            job_sha256=request.job_sha256,
            recipe_sha256=request.recipe_sha256,
            deadline_utc_ns=request.deadline_utc_ns,
            deadline_mono_ns=request.deadline_mono_ns,
            delivery_deadline_mono_ns=request.delivery_deadline_mono_ns,
            status="INCOMPLETE",
            phase="EXECUTE",
            job_verified=True,
            recipe_verified=True,
            resources=observations(),
            execution_wire=None,
            completed_cases_wire="[]",
            recorded_plans_wire=None,
            remaining_bindings=None,
            error_type=None,
        )
        monkeypatch.setattr(entrypoint, "_request", lambda _argv: request)
        monkeypatch.setattr(entrypoint, "SystemClock", lambda: ManualClock(0))
        monkeypatch.setattr(entrypoint, "run_worker", lambda *_args: output)
        assert entrypoint.main([]) == entrypoint.EXIT_INCOMPLETE
        received = os.read(read_fd, request.max_output_bytes)
        assert received == output.canonical_bytes() + b"\n"
        for descriptor in owned:
            with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as error:
                os.fstat(descriptor)
            assert error.value.errno == errno.EBADF
