"""Real recorded-worker integration; synthetic resource facts are not OS acceptance."""

import os
from asyncio import CancelledError
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_recorded_job import packet
from tests.unit.lab.test_worker import descriptors, observations
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import FailedTrial, GridPoint, Registration
from trader_domain.lab_spec import JobSpec
from trader_domain.plan_eval import DecisionKind
from trader_domain.risk_evaluate import decide
from trader_domain.risk_ports import GateAnswer
from trader_lab import runner as runner_module
from trader_lab import worker as worker_module
from trader_lab.retune import RetuneCancelledError, RetuneStudy
from trader_lab.runner import KernelResult, RecordedPlanReplay, RunnerBinding
from trader_lab.worker import WorkerRequest


def registration(jobs: tuple[JobSpec, ...]) -> Registration:
    return Registration(
        experiment=jobs[0].experiment,
        grid=tuple(
            sorted(
                (
                    GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)
                    for job in jobs
                ),
                key=lambda point: point.trial_ref,
            )
        ),
    )


def execution(jobs: tuple[JobSpec, ...], request: WorkerRequest, clock: ManualClock) -> RetuneStudy:
    return RetuneStudy(
        registration(jobs),
        jobs,
        clock,
        deadline_utc_ns=request.deadline_utc_ns,
        deadline_mono_ns=request.deadline_mono_ns,
    )


def test_the_study_executes_original_kernels_and_keeps_incomplete_results_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    job = packet()[0].job
    with descriptors(tmp_path) as (request, _):
        study = execution((job,), request, ManualClock(0))
        result = study.run((request,), cancelled=lambda: False)
        # The P12 launcher retains actual descriptor ownership.
        assert os.fstat(request.job_fd).st_size > 0
        assert os.fstat(request.recipe_fd).st_size > 0
        assert len(result.outcomes) == len(result.worker_outputs) == 1
        output = result.worker_outputs[0]
        assert isinstance(result.outcomes[0], FailedTrial)
        assert result.outcomes[0].job == job
        assert result.outcomes[0].outcome == "FAILED"
        assert result.outcomes[0].reason == "P12_WORKER_INCOMPLETE", (
            output.status,
            output.phase,
            output.error_type,
            output.job_verified,
            output.recipe_verified,
        )
        assert output.status == "INCOMPLETE"
        assert output.execution_wire is not None
        assert output.remaining_bindings is not None
        assert RunnerBinding.FINANCIAL_UPDATES in output.remaining_bindings
        cases = TypeAdapter(tuple[KernelResult, ...]).validate_json(
            output.completed_cases_wire, strict=True
        )
        assert len(cases) == 1
        assert output.recorded_plans_wire is not None
        plans = TypeAdapter(RecordedPlanReplay).validate_json(
            output.recorded_plans_wire, strict=True
        )
        assert tuple(row.kind for row in plans.decisions) == (DecisionKind.FIRE,)
        with pytest.raises(ValueError, match="single-use"):
            study.run((request,), cancelled=lambda: False)


def test_cancellation_aborts_the_whole_registered_roster_without_reading_inputs(
    tmp_path: Path,
) -> None:
    job = packet()[0].job
    other = JobSpec.model_validate(
        job.model_dump() | {"trial_ref": job.trial_ref + "-next", "parameters_sha256": "0" * 64}
    )
    jobs = tuple(sorted((job, other), key=lambda item: item.trial_ref))
    with descriptors(tmp_path) as (request, _):
        # The second input deliberately has no substituted recipe: cancellation must
        # prevent it being read, rather than constructing evidence for an unrun job.
        requests = tuple(
            WorkerRequest.model_validate(request.model_dump() | {"job_sha256": item.digest()})
            for item in jobs
        )
        result = execution(jobs, request, ManualClock(0)).run(requests, cancelled=lambda: True)
        assert tuple(row.job for row in result.outcomes) == jobs
        assert all(
            isinstance(row, FailedTrial)
            and row.outcome == "ABORTED"
            and row.reason == "RETUNE_CANCELLED"
            for row in result.outcomes
        )
        assert result.worker_outputs == ()
        assert os.lseek(request.job_fd, 0, os.SEEK_CUR) == 0
        assert os.lseek(request.recipe_fd, 0, os.SEEK_CUR) == 0


@pytest.mark.parametrize("domain", ["utc", "monotonic"])
def test_the_original_expired_deadline_prevents_any_candidate_start(
    domain: str, tmp_path: Path
) -> None:
    job = packet()[0].job
    with descriptors(tmp_path) as (request, _):
        clock = ManualClock(
            request.deadline_utc_ns if domain == "utc" else 0,
            request.deadline_mono_ns if domain == "monotonic" else 0,
        )
        result = execution((job,), request, clock).run((request,), cancelled=lambda: False)
        assert result.worker_outputs == ()
        assert len(result.outcomes) == 1
        outcome = result.outcomes[0]
        assert isinstance(outcome, FailedTrial)
        assert (outcome.outcome, outcome.reason) == ("ABORTED", "RETUNE_DEADLINE")
        assert os.lseek(request.job_fd, 0, os.SEEK_CUR) == 0


@pytest.mark.parametrize("fault", ["hash", "deadline"])
def test_mismatched_job_and_widened_request_budget_are_refused_before_io(
    fault: str, tmp_path: Path
) -> None:
    job = packet()[0].job
    with descriptors(tmp_path) as (request, _):
        updates = (
            {"job_sha256": "0" * 64}
            if fault == "hash"
            else {"deadline_mono_ns": request.deadline_mono_ns + 1}
        )
        changed = WorkerRequest.model_validate(request.model_dump() | updates)
        study = execution((job,), request, ManualClock(0))
        with pytest.raises(ValueError, match=r"JobSpec hash|processing deadline"):
            study.run((changed,), cancelled=lambda: False)
        assert os.lseek(request.job_fd, 0, os.SEEK_CUR) == 0
        assert os.lseek(request.recipe_fd, 0, os.SEEK_CUR) == 0


@pytest.mark.parametrize("stop", ["cancel", "mono", "utc"])
def test_stopping_inside_real_risk_keeps_the_completed_case_and_original_plan(
    stop: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    job = packet()[0].job
    with descriptors(tmp_path) as (request, _):
        clock = ManualClock(0)
        stopped = False

        def after_real_risk(*args: Any, **kwargs: Any) -> GateAnswer:
            nonlocal stopped
            answer = decide(*args, **kwargs)
            if stop == "cancel":
                stopped = True
            elif stop == "mono":
                clock.advance_ns(request.deadline_mono_ns)
            else:
                clock.step_utc_ns(request.deadline_utc_ns)
            return answer

        monkeypatch.setattr(runner_module, "decide", after_real_risk)
        result = execution((job,), request, clock).run((request,), cancelled=lambda: stopped)
    assert len(result.outcomes) == len(result.worker_outputs) == 1
    output = result.worker_outputs[0]
    outcome = result.outcomes[0]
    assert isinstance(outcome, FailedTrial)
    assert outcome.outcome == "ABORTED", (
        output.status,
        output.phase,
        output.error_type,
        output.job_verified,
        output.recipe_verified,
    )
    assert output.status == ("CANCELLED" if stop == "cancel" else "TIMED_OUT")
    cases = TypeAdapter(tuple[KernelResult, ...]).validate_json(
        output.completed_cases_wire, strict=True
    )
    assert len(cases) == 1
    assert output.recorded_plans_wire is not None
    recorded = TypeAdapter(RecordedPlanReplay).validate_json(
        output.recorded_plans_wire, strict=True
    )
    assert tuple(row.kind for row in recorded.decisions) == (DecisionKind.FIRE,)
    assert output.deadline_mono_ns == request.deadline_mono_ns
    assert output.deadline_utc_ns == request.deadline_utc_ns


def test_raised_cancellation_remains_cancellation_and_carries_terminal_jobs(tmp_path: Path) -> None:
    job = packet()[0].job

    def cancel() -> bool:
        raise CancelledError

    with descriptors(tmp_path) as (request, _):
        study = execution((job,), request, ManualClock(0))
        with pytest.raises(RetuneCancelledError) as captured:
            study.run((request,), cancelled=cancel)
    assert isinstance(captured.value.__cause__, CancelledError)
    result = captured.value.result
    assert result.worker_outputs == ()
    assert len(result.outcomes) == 1
    outcome = result.outcomes[0]
    assert isinstance(outcome, FailedTrial)
    assert (outcome.job, outcome.outcome, outcome.reason) == (job, "ABORTED", "RETUNE_CANCELLED")


def test_a_real_recipe_error_remains_visible_and_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    job = packet()[0].job
    with descriptors(tmp_path) as (request, _):
        changed = WorkerRequest.model_validate(request.model_dump() | {"recipe_sha256": "0" * 64})
        result = execution((job,), request, ManualClock(0)).run((changed,), cancelled=lambda: False)
    output = result.worker_outputs[0]
    assert output.status == "ERROR"
    assert output.job_verified
    assert not output.recipe_verified
    assert output.error_type == "ValueError"
    outcome = result.outcomes[0]
    assert isinstance(outcome, FailedTrial)
    assert (outcome.outcome, outcome.reason) == ("FAILED", "P12_WORKER_ERROR")
