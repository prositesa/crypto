"""Real fixed descriptors and study codecs; resources are unit-test observations only.

The declared roster contains original failed trials and no financial source.
MEASURED below means completed unavailable DATA, never a Report or phase pass.
"""

from __future__ import annotations

import hashlib
import os
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.lab.test_lab_spool import registered
from tests.unit.lab.test_worker import admission, observations
from trader.learn.lab.process import WorkerPipeConsumer
from trader_domain.clock import ManualClock
from trader_domain.cost_model import CostPolicy
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_splits import CpcvSpec
from trader_domain.lab_study_measurements import (
    RetuneBootstrapPolicy,
    StudyMeasurementAllocation,
    StudyMeasurementInput,
    StudyMeasurementSpec,
    decode_study_measurement_delivery,
)
from trader_domain.lab_worker import BacktestMode, WorkerOutput, WorkerRequest
from trader_lab import study_worker, worker
from trader_lab.bundle import emit_worker_output

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from typing import Never


def inputs(*, projection_bytes: int = 4096) -> tuple[StudyMeasurementSpec, StudyMeasurementInput]:
    batch = registered()
    spec = StudyMeasurementSpec(
        batch=batch, measurement_code_version=batch.jobs[0].context.code_version
    )
    packet = StudyMeasurementInput(
        subject_sha256=spec.digest(),
        outcomes=tuple(
            FailedTrial(job=job, outcome="FAILED", reason="declared fixture failure")
            for job in batch.jobs
        ),
        sources=(),
        cpcv_policy=CpcvSpec(
            groups=2, test_groups=1, min_groups=2, max_hold_ns=1, feature_lookback_ns=1
        ),
        cscv_windows=(batch.registration.experiment.window,),
        bootstrap_policy=RetuneBootstrapPolicy(
            draws=1000,
            alpha=Decimal("0.05"),
            min_block_length=1,
            max_block_length=10,
            purpose="original-study-worker-control",
            max_observations=32,
        ),
        cost_policy=CostPolicy(
            policy_ref="original-cost-control",
            stress_multiple=Decimal(2),
            max_row_age_ns=1000,
            own_decay_ns=1000,
            impact_y=Decimal(1),
        ),
        allocation=StudyMeasurementAllocation(
            max_bundle_bytes=1_048_576,
            max_total_bundle_bytes=8_388_608,
            max_records_per_bundle=4096,
            max_total_records=32768,
            max_finance_wire_bytes=1_048_576,
            max_total_finance_wire_bytes=8_388_608,
            max_total_finance_snapshots=32,
            max_episode_references=4096,
            max_fold_cells=4096,
            max_cpcv_paths=4096,
            max_shortfall_source_bytes=1_048_576,
            max_bootstrap_draws=1000,
            max_resampled_points=32768,
            max_projection_bytes=projection_bytes,
        ),
    )
    return spec, packet


@contextmanager
def descriptors(
    tmp_path: Path,
    spec: StudyMeasurementSpec,
    packet: StudyMeasurementInput,
    *,
    max_output_bytes: int = 1_048_576,
) -> Iterator[tuple[WorkerRequest, int]]:
    subject_path, recipe_path = tmp_path / "study.subject", tmp_path / "study.recipe"
    subject_path.write_bytes(spec.canonical_bytes())
    recipe_path.write_bytes(packet.canonical_bytes())
    with ExitStack() as stack:
        subject = os.open(subject_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, subject)
        recipe = os.open(recipe_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, recipe)
        read_end, write_end = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        stack.callback(os.close, read_end)
        stack.callback(os.close, write_end)
        yield (
            WorkerRequest(
                job_fd=subject,
                recipe_fd=recipe,
                output_fd=write_end,
                job_sha256=spec.digest(),
                recipe_sha256=packet.digest(),
                deadline_utc_ns=spec.batch.deadline_utc_ns,
                deadline_mono_ns=1_000_000_000,
                delivery_deadline_mono_ns=2_000_000_000,
                max_job_bytes=1_048_576,
                max_recipe_bytes=8_388_608,
                max_output_bytes=max_output_bytes,
                max_events=32,
                max_cases=32,
                bar_capacity=60,
                mode=BacktestMode.REFERENCE,
                reference_risk_fraction=None,
                resources=admission(),
                task_kind="STUDY_MEASUREMENTS",
            ),
            read_end,
        )


def _forbidden_work(*_args: object, **_kwargs: object) -> Never:
    pytest.fail("work ran before original independent admission")


def test_fixed_study_dispatch_reaches_original_assembler_and_same_pipe_consumer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, packet = inputs()
    monkeypatch.setattr(worker, "observe_resources", observations)
    with descriptors(tmp_path, spec, packet) as (request, read_end):
        output = worker.run_worker(request, ManualClock(0), lambda: False)
        assert output.status == "MEASURED"
        assert output.task_kind == "STUDY_MEASUREMENTS"
        assert output.job_verified
        assert output.recipe_verified
        assert output.error_type is None
        assert output.study_measurements_wire is not None
        delivered = decode_study_measurement_delivery(
            output.study_measurements_wire.encode("ascii"),
            spec=spec,
            packet=packet,
            max_bytes=request.max_output_bytes,
        )
        assert len(delivered.outcomes) == 2
        assert len(delivered.measurement.source_unavailable) == 2
        assert delivered.measurement.candidates == ()
        assert delivered.measurement.compiled_sources == ()
        assert {row.reason for row in delivered.measurement.source_unavailable} == {
            "RETUNE_REGISTRATION_SOURCE_REQUIRED"
        }
        assert output.completed_cases_wire == "[]"
        assert output.finance_wire is output.financial_bundle_wire is None
        assert output.study_unpublished_sha256 is None
        assert output.study_unpublished_bytes is None
        emit_worker_output(
            request.output_fd,
            output.canonical_bytes() + b"\n",
            max_bytes=request.max_output_bytes,
            deadline_mono_ns=request.delivery_deadline_mono_ns,
            clock=ManualClock(0),
        )
        with WorkerPipeConsumer(
            request,
            os.dup(read_end),
            None,
            max_stderr_bytes=4096,
            cleanup_deadline_mono_ns=request.delivery_deadline_mono_ns,
        ) as consumer:
            consumer.on_readable(consumer.filenos[0])
            capture = consumer.snapshot()
            assert capture.output_bound
            assert capture.output == output
            assert capture.errors == ()
    assert WorkerOutput.from_bytes(output.canonical_bytes()) == output


def test_declared_projection_and_exact_outer_encoding_budget_precede_work(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, packet = inputs(projection_bytes=1_048_576)
    monkeypatch.setattr(worker, "observe_resources", observations)
    monkeypatch.setattr(study_worker, "execute_study_measurements", _forbidden_work)
    with descriptors(tmp_path, spec, packet, max_output_bytes=10000) as (request, _):
        output = worker.run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert output.phase == "DECODE"
    assert output.error_type == "StudyOutputAllocationError"
    assert output.study_measurements_wire is None


@pytest.mark.parametrize("stop", ["cancel", "mono", "utc"])
def test_original_processing_stops_never_run_study_computation(
    stop: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, packet = inputs()
    monkeypatch.setattr(worker, "observe_resources", observations)
    monkeypatch.setattr(study_worker, "execute_study_measurements", _forbidden_work)
    with descriptors(tmp_path, spec, packet) as (request, _):
        clock = ManualClock(0)
        if stop == "mono":
            clock.advance_ns(request.deadline_mono_ns)
        if stop == "utc":
            clock.step_utc_ns(request.deadline_utc_ns)
        output = worker.run_worker(request, clock, lambda: stop == "cancel")
    assert output.status == ("CANCELLED" if stop == "cancel" else "TIMED_OUT")
    assert not output.job_verified
    assert not output.recipe_verified
    assert output.study_measurements_wire is None


def test_pending_actual_projection_remains_unpublished_and_not_a_measured_ack(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, packet = inputs(projection_bytes=128)
    monkeypatch.setattr(worker, "observe_resources", observations)
    with descriptors(tmp_path, spec, packet) as (request, _):
        output = worker.run_worker(request, ManualClock(0), lambda: False)
        assert output.status == "ERROR"
        assert output.error_type == "StudyMeasurementStoppedError"
        assert output.study_measurements_wire is not None
        delivered = decode_study_measurement_delivery(
            output.study_measurements_wire.encode("ascii"),
            spec=spec,
            packet=packet,
            max_bytes=request.max_output_bytes,
        )
    assert delivered.measurement.source_unavailable == ()
    assert output.study_unpublished_sha256 is not None
    assert output.study_unpublished_bytes is not None
    assert output.study_unpublished_bytes > 128
    assert (
        output.study_unpublished_sha256
        != hashlib.sha256(delivered.measurement.canonical_bytes()).hexdigest()
    )


def test_selected_study_output_cannot_bind_an_original_trial_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, packet = inputs()
    monkeypatch.setattr(worker, "observe_resources", observations)
    with descriptors(tmp_path, spec, packet) as (request, read_end):
        output = worker.run_worker(request, ManualClock(0), lambda: False)
        assert output.status == "MEASURED"
        emit_worker_output(
            request.output_fd,
            output.canonical_bytes() + b"\n",
            max_bytes=request.max_output_bytes,
            deadline_mono_ns=request.delivery_deadline_mono_ns,
            clock=ManualClock(0),
        )
        trial_request = request.model_copy(update={"task_kind": None})
        with WorkerPipeConsumer(
            trial_request,
            os.dup(read_end),
            None,
            max_stderr_bytes=4096,
            cleanup_deadline_mono_ns=request.delivery_deadline_mono_ns,
        ) as consumer:
            consumer.on_readable(consumer.filenos[0])
            capture = consumer.snapshot()
    assert not capture.output_bound
    assert "LAB_WORKER_OUTPUT_BINDING" in capture.errors


def test_changed_subject_binding_is_refused_before_original_study_work(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, packet = inputs()
    packet = StudyMeasurementInput.model_validate(
        {**packet.model_dump(mode="python"), "subject_sha256": "f" * 64}, strict=True
    )
    monkeypatch.setattr(worker, "observe_resources", observations)
    monkeypatch.setattr(study_worker, "execute_study_measurements", _forbidden_work)
    with descriptors(tmp_path, spec, packet) as (request, _):
        output = worker.run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert output.job_verified
    assert not output.recipe_verified
    assert output.study_measurements_wire is None
