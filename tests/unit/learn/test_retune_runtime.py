"""Real P15/Core/P12 registration, recorded kernels and FULL restart recovery.

The original recorded fixture and observed resource admission are synthetic.
These controls establish the actual composition and failure accounting, not
physical worker isolation, a complete backtest or strategy eligibility.
"""

import hashlib
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab import make_job
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_lab_ledger import policy
from tests.unit.lab.test_lab_spool import make_spool
from tests.unit.lab.test_recorded_job import packet
from tests.unit.lab.test_worker import descriptors, observations
from tests.unit.plans.test_strategy_definition import definition_case
from tests.unit.store.conftest import clock, data_dir
from tests.unit.store.test_lab import lab_owner
from trader.learn.lab.jobs import LabCoordinator
from trader.learn.lab.spool import FileLabSpool
from trader.learn.retune import (
    RetuneRun,
    RetuneRuntimeError,
    RetuneStudyRuntime,
    prepare_retune_batch,
    restore_retune_run,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos.lab import IngestResult, LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exec_plan import PlanFacts
from trader_domain.lab_ledger import FailedTrial, GridPoint, Registration
from trader_domain.lab_result_document import BatchResultDocument
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_gate import RetuneGatePolicy, StudyNumbers
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGrid, retune_grid
from trader_domain.lab_retune_grid_codec import grid_payload, grid_sha256
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_plan_codec import RetunePlanCodecError
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_retune_study import EvaluationFailure, RetuneStudyResult, reduce_study
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RegistrationSource, TimeWindow
from trader_domain.learn_adapt import ParamSpec, ParamValue
from trader_domain.plan_eval import DecisionKind
from trader_domain.risk_records import content_hash
from trader_lab import worker as worker_module
from trader_lab.job import RecordedJobInput, RecordedRiskInput, recorded_wire
from trader_lab.retune import RetuneExecution, RetuneStudy
from trader_lab.retune_result import build_retune_study_document
from trader_lab.runner import KernelResult, RecordedPlanReplay
from trader_lab.worker import WorkerRequest

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.lab_ledger import CoreMetric, TrialOutcome
    from trader_domain.lab_records import ReportRecord
    from trader_domain.lab_stats import PboEstimate

__all__ = ["clock", "data_dir", "lab_owner"]


def prepared(
    deadline_utc_ns: int, *, expanded: bool = False
) -> tuple[RegisteredBatch, RetuneStudyPlan, RetuneGrid, RecordedJobInput]:
    recording, _ = packet()
    original = recording.parameters[0]
    upper = original.value * 2 if expanded else original.value
    specs = recording.param_specs
    if expanded:
        specs = (
            ParamSpec.model_validate(
                specs[0].model_dump() | {"hi": upper, "grid_step": original.value}
            ),
        )
    grid = retune_grid(
        (
            RetuneAxis(
                original.name,
                original.value,
                original.value,
                original.value,
                upper,
            ),
        )
    )
    plan = RetuneStudyPlan(
        lineage_id="crp1_pump_follow",
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=recording.job.experiment.window.end_ns,
        design=RetuneStudyDesign(),
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    experiment = ExperimentSpec.model_validate(
        recording.job.experiment.model_dump()
        | {
            "experiment_ref": plan.study_id,
            "param_spec_sha256": content_hash(specs),
            "grid_sha256": grid_sha256(grid),
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    recording = RecordedJobInput.model_validate(dict(recording) | {"param_specs": specs})
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=recording.job.context,
        shard=recording.job.shard,
        statistical_policy=policy(),
        deadline_utc_ns=deadline_utc_ns,
    )
    return batch, plan, grid, recording


def full_parameter_batch(
    window_end_ns: int, deadline_utc_ns: int
) -> tuple[RegisteredBatch, tuple[ParamValue, ...]]:
    """Reuse the actual full P10 definition for metadata binding, with no recipe conversion."""
    version, specs, definition = definition_case()
    template = make_job()
    grid = retune_grid(
        (RetuneAxis("m_v", Decimal("1.5"), Decimal("0.25"), Decimal(1), Decimal(3)),)
    )
    plan = RetuneStudyPlan(
        lineage_id=definition.lineage_id,
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=window_end_ns,
        design=RetuneStudyDesign(),
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    experiment = ExperimentSpec.model_validate(
        template.experiment.model_dump()
        | {
            "experiment_ref": plan.study_id,
            "param_spec_sha256": content_hash(specs),
            "grid_sha256": grid_sha256(grid),
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=template.context,
        shard=template.shard,
        statistical_policy=policy(),
        deadline_utc_ns=deadline_utc_ns,
        baseline_parameters=definition.param_values,
    )
    return batch, version.params


def test_full_p10_parameter_baseline_is_retained_by_the_original_full_writer_and_restart(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    batch, baseline = full_parameter_batch(
        clock.now_utc_ns(),
        clock.now_utc_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
    )
    repository = LabRepository(lab_owner)
    repository.register(batch)
    persisted = repository.get(batch.batch_id)
    assert persisted.batch.source is not None
    source_json = persisted.batch.source.document_json.encode("ascii")
    payload = loads_strict(source_json)
    assert isinstance(payload, dict)
    assert set(payload) == {"format", "plan", "grid", "baseline_parameters"}
    assert canonical_bytes(payload["baseline_parameters"]) == canonical_bytes(
        tuple(row.model_dump() for row in baseline)
    )
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(restarted).get(batch.batch_id)
        restored = restore_retune_run(recovered.batch, recovered.result)
        assert restored.baseline_parameters == baseline
        assert restored.batch.source is not None
        assert restored.batch.source.document_json.encode("ascii") == source_json
        assert restored.batch.deadline_utc_ns == batch.deadline_utc_ns
        assert recovered.cursor == persisted.cursor
        assert recovered.result is None
        assert recovered.stages == ()
        original = next(
            job for job in restored.batch.jobs if job.trial_ref == restored.plan.status_quo_id
        )
        assert original.parameters_sha256 == content_hash(baseline)
        assert len(baseline) == 9
        assert next(row.value for row in baseline if row.name == "n") == 20
    finally:
        restarted.close()


def test_absent_parameter_baseline_preserves_the_original_source_wire_and_batch_identity() -> None:
    batch, plan, grid, _recording = prepared(10 * PROCESSING_DEADLINE)
    explicit_none = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=batch.registration.experiment,
        context=batch.jobs[0].context,
        shard=batch.jobs[0].shard,
        statistical_policy=batch.policy,
        deadline_utc_ns=batch.deadline_utc_ns,
        baseline_parameters=None,
    )
    assert explicit_none.canonical_bytes() == batch.canonical_bytes()
    assert batch.source is not None
    assert batch.source.document_json.encode("ascii") == canonical_bytes(
        {"format": "retune-source-v1", "plan": plan.to_payload(), "grid": grid_payload(grid)}
    )
    assert restore_retune_run(batch).baseline_parameters is None


def recipe_for(
    batch: RegisteredBatch,
    grid: RetuneGrid,
    recording: RecordedJobInput,
    job: JobSpec,
) -> RecordedJobInput:
    candidate = next(row for row in grid.candidates if row.candidate_id == job.trial_ref)
    cases: list[RecordedRiskInput] = []
    for row in recording.cases:
        execution = TypeAdapter(PlanFacts).validate_json(row.execution_wire, strict=True)
        # The same original UTC event has a different replay-clock origin in the
        # retained study window; no intent or risk-decision fact is manufactured.
        execution = replace(
            execution,
            now_mono_ns=execution.now_utc_ns - batch.registration.experiment.window.start_ns,
        )
        cases.append(
            RecordedRiskInput.model_validate(
                row.model_dump()
                | {"execution_wire": recorded_wire(TypeAdapter(PlanFacts), execution)}
            )
        )
    return RecordedJobInput.model_validate(
        dict(recording)
        | {
            "job": job,
            "parameters": parameters_for_candidate(candidate),
            "cases": tuple(cases),
        }
    )


@contextmanager
def requests_for(
    spool: FileLabSpool,
    batch: RegisteredBatch,
    grid: RetuneGrid,
    recording: RecordedJobInput,
    template: WorkerRequest,
    directory: Path,
) -> Iterator[tuple[WorkerRequest, ...]]:
    requests: list[WorkerRequest] = []
    with ExitStack() as stack:
        for job in batch.jobs:
            job_fd = stack.enter_context(spool.open_job(batch.batch_id, job.digest()))
            recipe = recipe_for(batch, grid, recording, job).canonical_bytes()
            recipe_path = directory / (job.digest() + ".recipe")
            recipe_path.write_bytes(recipe)
            recipe_path.chmod(0o600)
            recipe_fd = os.open(recipe_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            stack.callback(os.close, recipe_fd)
            requests.append(
                WorkerRequest.model_validate(
                    template.model_dump()
                    | {
                        "job_fd": job_fd,
                        "recipe_fd": recipe_fd,
                        "job_sha256": job.digest(),
                        "recipe_sha256": hashlib.sha256(recipe).hexdigest(),
                        "max_job_bytes": len(job.canonical_bytes()),
                        "max_recipe_bytes": len(recipe),
                        "deadline_utc_ns": batch.deadline_utc_ns,
                    }
                )
            )
        yield tuple(requests)


def original_spool(tmp_path: Path, retired: list[str]) -> FileLabSpool:
    root = tmp_path / "retune-spool"
    root.mkdir(mode=0o700)
    return make_spool(root, lambda batch: retired.append(batch.batch_id))


def _record_failed_study_document(
    spool: FileLabSpool,
    run: RetuneRun,
    execution: RetuneExecution,
    policy: RetuneGatePolicy,
) -> tuple[RetuneStudyResult, BatchResultDocument]:
    """Retain the original failure roster and form its one L0 study document."""
    batch = run.batch
    failures: list[EvaluationFailure] = []
    for outcome in execution.outcomes:
        assert isinstance(outcome, FailedTrial)
        spool.record_failure(batch.batch_id, outcome)
        failures.append(EvaluationFailure(candidate_id=outcome.job.trial_ref, code=outcome.reason))
    assert spool.failures(batch.batch_id) == execution.outcomes
    result = reduce_study(
        run.plan,
        run.grid,
        tuple(failures),
        StudyNumbers(pbo=None, candidate_count=0, no_edge=None, cost_multiple=Decimal(2)),
        policy,
    )
    assert batch.source is not None
    document = build_retune_study_document(
        batch_id=batch.batch_id,
        registration_source=batch.source,
        jobs=batch.jobs,
        outcomes=execution.outcomes,
        result=result,
    )
    return result, document


def _assert_retune_restart(  # noqa: PLR0913 -- Original restart inputs.
    *,
    data_dir: Path,
    clock: ManualClock,
    spool: FileLabSpool,
    batch: RegisteredBatch,
    plan: RetuneStudyPlan,
    grid: RetuneGrid,
    execution: RetuneExecution,
    committed: IngestResult,
    result: RetuneStudyResult,
    retired: list[str],
) -> None:
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered_repository = LabRepository(restarted)

        def retire_committed(registered: RegisteredBatch) -> None:
            assert recovered_repository.get(registered.batch_id).result == committed
            retired.append(registered.batch_id)

        recovered_spool = make_spool(spool.directory, retire_committed)
        recovered_runtime = RetuneStudyRuntime(
            LabCoordinator(recovered_repository, recovered_spool)
        )
        resumed = recovered_runtime.resume(batch.batch_id)
        assert (resumed.plan, resumed.grid, resumed.batch.source) == (plan, grid, batch.source)
        assert resumed.batch.deadline_utc_ns == batch.deadline_utc_ns
        assert resumed.committed == committed
        assert recovered_runtime.read_result(batch.batch_id, policy=result.policy) == result
        assert recovered_spool.failures(batch.batch_id) == execution.outcomes
        recovered = recovered_runtime.recover()
        assert len(recovered) == 1
        assert recovered[0].committed == committed
        assert retired == [batch.batch_id]
        assert not (spool.directory / batch.batch_id).exists()
        assert recovered_repository.get(batch.batch_id).stages == ("SPOOLED", "DONE", "RETIRED")
        assert len(recovered_repository.trial_keys()) == 1
        audit = restarted.call(
            lambda writer: AuditLog(writer, clock).head(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert recovered_runtime.recover() == ()
        assert recovered_runtime.start(batch).committed == committed
        assert retired == [batch.batch_id]
        assert not (spool.directory / batch.batch_id).exists()
        assert (
            restarted.call(
                lambda writer: AuditLog(writer, clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == audit
        )
    finally:
        restarted.close()


@dataclass
class _OriginalFailureCompletion:
    """Observe the actual initial FULL facts and retain the original failure document."""

    batch: RegisteredBatch
    outcomes: "tuple[TrialOutcome, ...]"
    document: BatchResultDocument
    metrics: "list[tuple[CoreMetric, ...]]" = field(default_factory=list)

    def __call__(
        self,
        *,
        batch: RegisteredBatch,
        outcomes: "tuple[TrialOutcome, ...]",
        metrics: "tuple[CoreMetric, ...]",
        reports: "tuple[ReportRecord, ...]",
        pbo: "PboEstimate | None",
    ) -> BatchResultDocument:
        assert batch == self.batch
        assert outcomes == self.outcomes
        assert len(metrics) == len(batch.jobs)
        assert all(row.global_trials == len(batch.jobs) for row in metrics)
        assert reports == ()
        assert pbo is None
        self.metrics.append(metrics)
        return self.document

    def assert_original_replay(
        self,
        runtime: RetuneStudyRuntime,
        committed: IngestResult,
        result: RetuneStudyResult,
        policy: RetuneGatePolicy,
        after_commit: "Callable[[], None]",
    ) -> None:
        assert self.metrics == [committed.metrics]
        with pytest.raises(RuntimeError, match="after actual FULL commit"):
            runtime.finish(
                self.batch.batch_id,
                self.outcomes,
                result_document=self.document,
                after_commit=after_commit,
            )
        assert runtime.resume(self.batch.batch_id).committed == committed
        assert self.metrics == [committed.metrics]
        assert committed.result_document == self.document
        assert runtime.read_result(self.batch.batch_id, policy=policy) == result
        assert result.proposals == ()
        assert (committed.completed, committed.failed, committed.global_trial_count) == (0, 1, 1)
        assert all(row.dsr_global is None for row in committed.metrics)


def test_actual_worker_failure_commit_restart_and_original_spool_recovery(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    retired: list[str] = []
    spool = original_spool(tmp_path, retired)
    repository = LabRepository(lab_owner)
    runtime = RetuneStudyRuntime(LabCoordinator(repository, spool))
    with descriptors(tmp_path) as (template, _):
        batch, plan, grid, recording = prepared(template.deadline_utc_ns)
        started = runtime.start(batch)
        assert (started.plan, started.grid) == (plan, grid)
        assert started.committed is None
        assert spool.batch(batch.batch_id) == batch
        assert repository.get(batch.batch_id).stages == ("SPOOLED",)
        gate_policy = RetuneGatePolicy(
            stress_multiple=Decimal(2),
            min_pbo_candidates=16,
            pbo_max=Decimal(1) / 5,
            paired_lcb_above=Decimal(0),
        )
        with pytest.raises(RetuneRuntimeError, match="RETUNE_COMMITTED_GRID_REQUIRED"):
            runtime.read_result(
                batch.batch_id,
                policy=gate_policy,
            )
        with requests_for(spool, batch, grid, recording, template, tmp_path) as requests:
            execution = RetuneStudy(
                batch.registration,
                batch.jobs,
                ManualClock(0),
                deadline_utc_ns=batch.deadline_utc_ns,
                deadline_mono_ns=template.deadline_mono_ns,
            ).run(requests, cancelled=lambda: False)
        assert len(execution.worker_outputs) == len(execution.outcomes) == len(batch.jobs) == 1
        observed = execution.worker_outputs[0]
        assert observed.status == "INCOMPLETE"
        assert observed.job_verified
        assert observed.recipe_verified
        assert observed.error_type is None
        assert observed.execution_wire is not None
        cases = TypeAdapter(tuple[KernelResult, ...]).validate_json(
            observed.completed_cases_wire, strict=True
        )
        assert len(cases) == 1
        assert observed.recorded_plans_wire is not None
        plans = TypeAdapter(RecordedPlanReplay).validate_json(
            observed.recorded_plans_wire, strict=True
        )
        assert tuple(item.kind for item in plans.decisions) == (DecisionKind.FIRE,)
        assert observed.deadline_utc_ns == batch.deadline_utc_ns
        assert observed.deadline_mono_ns == PROCESSING_DEADLINE
        assert observed.delivery_deadline_mono_ns == template.delivery_deadline_mono_ns
        result, result_document = _record_failed_study_document(
            spool, started, execution, gate_policy
        )

    completion = _OriginalFailureCompletion(started.batch, execution.outcomes, result_document)

    def interrupted_after_commit() -> None:
        raise RuntimeError("synthetic stop after actual FULL commit")

    with pytest.raises(RuntimeError, match="after actual FULL commit"):
        runtime.finish(
            batch.batch_id,
            execution.outcomes,
            result_completion=completion,
            after_commit=interrupted_after_commit,
        )
    committed = repository.get(batch.batch_id).result
    assert committed is not None
    completion.assert_original_replay(
        runtime, committed, result, gate_policy, interrupted_after_commit
    )
    assert retired == []
    assert spool.batch(batch.batch_id).deadline_utc_ns == batch.deadline_utc_ns
    assert repository.get(batch.batch_id).stages == ("SPOOLED",)
    lab_owner.close()
    assert lab_owner.closed
    _assert_retune_restart(
        data_dir=data_dir,
        clock=clock,
        spool=spool,
        batch=batch,
        plan=plan,
        grid=grid,
        execution=execution,
        committed=committed,
        result=result,
        retired=retired,
    )


def test_cancelled_registered_grid_counts_every_aborted_candidate_in_the_original_ledger(
    lab_owner: WriterThread, tmp_path: Path
) -> None:
    retired: list[str] = []
    spool = original_spool(tmp_path, retired)
    repository = LabRepository(lab_owner)
    runtime = RetuneStudyRuntime(LabCoordinator(repository, spool))
    with descriptors(tmp_path) as (template, _):
        batch, _, grid, recording = prepared(template.deadline_utc_ns, expanded=True)
        assert len(batch.jobs) == 2
        runtime.start(batch)
        with requests_for(spool, batch, grid, recording, template, tmp_path) as requests:
            execution = RetuneStudy(
                batch.registration,
                batch.jobs,
                ManualClock(0),
                deadline_utc_ns=batch.deadline_utc_ns,
                deadline_mono_ns=template.deadline_mono_ns,
            ).run(requests, cancelled=lambda: True)
            assert all(os.lseek(request.job_fd, 0, os.SEEK_CUR) == 0 for request in requests)
            assert all(os.lseek(request.recipe_fd, 0, os.SEEK_CUR) == 0 for request in requests)
        assert execution.worker_outputs == ()
        assert all(
            isinstance(item, FailedTrial) and item.outcome == "ABORTED"
            for item in execution.outcomes
        )
        for item in execution.outcomes:
            assert isinstance(item, FailedTrial)
            spool.record_failure(batch.batch_id, item)
        finished = runtime.finish(batch.batch_id, execution.outcomes)
    assert finished.committed is not None
    assert finished.committed.result_document is None
    with pytest.raises(RetuneRuntimeError, match="RETUNE_COMMITTED_RESULT_DOCUMENT_REQUIRED"):
        runtime.read_result(
            batch.batch_id,
            policy=RetuneGatePolicy(
                stress_multiple=Decimal(2),
                min_pbo_candidates=16,
                pbo_max=Decimal("0.2"),
                paired_lcb_above=Decimal(0),
            ),
        )
    assert (
        finished.committed.completed,
        finished.committed.failed,
        finished.committed.global_trial_count,
    ) == (0, 2, 2)
    assert len(repository.trial_keys()) == 2
    assert finished.batch.deadline_utc_ns == template.deadline_utc_ns
    assert retired == [batch.batch_id]
    assert not (spool.directory / batch.batch_id).exists()


def changed_source(
    batch: RegisteredBatch,
    *,
    kind: str | None = None,
    ref: str | None = None,
    document: dict[str, Any] | None = None,
) -> RegisteredBatch:
    original = batch.source
    assert original is not None
    text = original.document_json if document is None else canonical_bytes(document).decode("ascii")
    source = RegistrationSource(
        kind=original.kind if kind is None else kind,
        ref=original.ref if ref is None else ref,
        document_json=text,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    assert RegistrationSource.from_bytes(source.canonical_bytes()) == source
    return RegisteredBatch.model_validate(batch.model_dump() | {"source": source})


@pytest.mark.parametrize("fault", ["kind", "ref", "plan", "jobs", "window"])
def test_self_consistent_wrong_source_is_refused_by_the_p15_consumer_before_registration(
    fault: str, lab_owner: WriterThread, tmp_path: Path
) -> None:
    retired: list[str] = []
    spool = original_spool(tmp_path, retired)
    repository = LabRepository(lab_owner)
    runtime = RetuneStudyRuntime(LabCoordinator(repository, spool))
    batch, plan, _, _ = prepared(10 * PROCESSING_DEADLINE)
    expected: type[ValueError] = RetuneRuntimeError
    if fault == "kind":
        bad = changed_source(batch, kind="OTHER_ORIGINAL_DOCUMENT")
        message = "RETUNE_REGISTRATION_SOURCE_REQUIRED"
    elif fault == "ref":
        bad = changed_source(batch, ref="another-original-study")
        message = "RETUNE_SOURCE_EXPERIMENT_MISMATCH"
    elif fault == "plan":
        assert batch.source is not None
        document = loads_strict(batch.source.document_json.encode("ascii"))
        assert isinstance(document, dict)
        document["plan"] = replace(plan, lineage_id="crp1_other").to_payload()
        bad = changed_source(batch, document=document)
        expected = RetunePlanCodecError
        message = "bytes hold study"
    else:
        job = batch.jobs[0]
        if fault == "jobs":
            changed = JobSpec.model_validate(job.model_dump() | {"parameters_sha256": "0" * 64})
            message = "RETUNE_SOURCE_JOB_BINDING_MISMATCH"
        else:
            window = job.experiment.window
            experiment = ExperimentSpec.model_validate(
                job.experiment.model_dump()
                | {"window": TimeWindow(start_ns=window.start_ns + 1, end_ns=window.end_ns)}
            )
            changed = JobSpec.model_validate(job.model_dump() | {"experiment": experiment})
            expected = ValueError
            message = "original study, grid and window"
        registration = Registration(
            experiment=changed.experiment,
            grid=(
                GridPoint(trial_ref=changed.trial_ref, parameters_sha256=changed.parameters_sha256),
            ),
        )
        bad = RegisteredBatch.model_validate(
            batch.model_dump() | {"registration": registration, "jobs": (changed,)}
        )
    # The generic metadata DTO is valid; only the actual P15 association rejects it.
    assert RegisteredBatch.from_bytes(bad.canonical_bytes()) == bad
    with pytest.raises(expected, match=message):
        runtime.start(bad)
    assert repository.progress() == ()
    assert retired == []
    assert tuple(spool.directory.iterdir()) == ()


def test_restore_without_retained_source_cannot_create_an_in_memory_only_run() -> None:
    batch, _, _, _ = prepared(10 * PROCESSING_DEADLINE)
    missing = RegisteredBatch.model_validate(batch.model_dump() | {"source": None})
    with pytest.raises(RetuneRuntimeError, match="RETUNE_REGISTRATION_SOURCE_REQUIRED"):
        restore_retune_run(missing)
