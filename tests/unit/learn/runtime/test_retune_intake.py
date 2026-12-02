"""Controlled sealed P12 fixtures through real FULL Store and ChangeGate, S0 only.

These are integration controls for intake custody, idempotency and missing evidence. The
synthetic completed deliveries are not a real backtest, native PAPER run or phase acceptance.
"""

import hashlib
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab import HASH_A, HASH_B, make_context
from tests.unit.lab.test_lab_ledger import delivery, policy
from tests.unit.learn.runtime.test_gate_runtime import policies as p14_policies
from tests.unit.plans.test_strategy_definition import definition_case
from trader.learn.gate.intake import RetuneIntake, RetuneOrigin
from trader.learn.gate.models import GateInput, GatePolicies, GateResult, RegisterInput
from trader.learn.retune import RetuneRuntimeError, prepare_retune_batch
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import FailedTrial, GridPoint, Registration
from trader_domain.lab_result_document import BatchResultDocument
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_gate import LabJudgement, LabVerdict, RetuneGatePolicy, StudyNumbers
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGridPolicy, retune_grid
from trader_domain.lab_retune_grid_codec import (
    candidate_params_sha256,
    grid_sha256,
)
from trader_domain.lab_retune_plan import RetuneStudyPlan, plan_retune_study
from trader_domain.lab_retune_schedule import NS_PER_DAY, RetuneSchedulePolicy
from trader_domain.lab_retune_study import CandidateEvaluation, reduce_study
from trader_domain.lab_spec import ExperimentSpec, JobSpec, TimeWindow
from trader_domain.lab_vocab import Origin
from trader_domain.learn_adapt import ParamChange, ParamSpec, ParamValue
from trader_domain.learn_stage import EvidenceBook, Stage
from trader_domain.learn_vocab import Direction
from trader_domain.risk_records import JsonObject, content_hash
from trader_lab.retune_result import build_retune_study_document

D = Decimal
SLOT_NS = 1_767_488_400_000_000_000
REGISTERED_NS = SLOT_NS + NS_PER_DAY
BEFORE_HASH = "ef" * 32
# Explicit synthetic read allocations; production callers supply their admitted job budgets.
ORIGIN_MAX_RECORDS = 2
ORIGIN_MAX_BYTES = 1_048_576

type Owner = tuple[WriterThread, ManualClock, Path]


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[Owner]:
    data = tmp_path / "data"
    data.mkdir()
    clock = ManualClock(REGISTERED_NS)
    writer = WriterThread(
        core_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        yield writer, clock, data
    finally:
        writer.close()


def gate_policies(specs: tuple[ParamSpec, ...] | None = None) -> GatePolicies:
    original = p14_policies()
    return GatePolicies(
        gate=original.gate,
        stage=original.stage,
        admission=original.admission,
        rollback=original.rollback,
        specs=(
            ParamSpec(
                name="entry.z_min",
                lo=D("0.1"),
                hi=D("0.9"),
                grid_step=D("0.1"),
                default=D("0.5"),
                direction_when_raised=Direction.TIGHTEN,
                frequency_proxy=False,
            ),
        )
        if specs is None
        else specs,
        trigger_features=original.trigger_features,
        epoch_days=original.epoch_days,
    ).bind()


def origin(
    writer: WriterThread,
    *,
    completed: bool = True,
    failed_candidate: bool = False,
    wrong_parameter_hash: bool = False,
    document_fault: str | None = None,
    baseline_parameters: tuple[ParamValue, ...] | None = None,
) -> tuple[RetuneOrigin, tuple[ParamChange, ...]]:
    if baseline_parameters is None:
        axis = RetuneAxis("entry.z_min", D("0.5"), D("0.1"), D("0.4"), D("0.6"))
    else:
        _, specs, _ = definition_case()
        spec = next(row for row in specs if row.name == "m_v")
        current = next(row.value for row in baseline_parameters if row.name == spec.name)
        axis = RetuneAxis(spec.name, current, spec.grid_step, spec.lo, spec.hi)
    grid = retune_grid((axis,))
    plan = plan_retune_study(
        lineage_id="crp1_retune_intake",
        at_ns=SLOT_NS,
        last_run_ns=SLOT_NS - 7 * NS_PER_DAY,
        new_trades=100,
        throttle=False,
        axes=(axis,),
        design=RetuneStudyDesign(),
        schedule_policy=RetuneSchedulePolicy(),
        grid_policy=RetuneGridPolicy(),
    )
    assert isinstance(plan, RetuneStudyPlan)
    gate_policy = RetuneGatePolicy(
        stress_multiple=D(2),
        min_pbo_candidates=3,
        pbo_max=D("0.2"),
        paired_lcb_above=D(0),
    )
    result = reduce_study(
        plan,
        grid,
        tuple(
            CandidateEvaluation(
                candidate_id=candidate.candidate_id,
                j=D("0.2"),
                paired_lcb=D("0.01"),
                cost_multiple=D(2),
                lab=LabJudgement(verdict=LabVerdict.PASS, reasons=()),
            )
            for candidate in grid.candidates
        ),
        StudyNumbers(pbo=D("0.1"), candidate_count=3, no_edge=False, cost_multiple=D(2)),
        gate_policy,
    )
    selected = result.proposals[0]
    context = make_context()
    experiment = ExperimentSpec(
        experiment_ref=plan.study_id,
        hypothesis="controlled intake fixture",
        rule_spec_sha256=HASH_A,
        param_spec_sha256=HASH_B
        if baseline_parameters is None
        else content_hash(definition_case()[1]),
        grid_sha256=grid_sha256(grid),
        universe_rule_sha256=HASH_B,
        window=TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        split_plan_sha256=HASH_A,
        models=context.models,
        seeds=(context.seed,),
        success_keys=("retune.proposals",),
        origin=Origin.LAB,
    )
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=context,
        shard=0,
        statistical_policy=policy(),
        deadline_utc_ns=REGISTERED_NS + NS_PER_DAY,
        baseline_parameters=baseline_parameters,
    )
    if wrong_parameter_hash:
        # Negative seam only: retain a valid sealed/committed P12 job whose parameter
        # reference uses the incompatible P15 pair-list representation.
        candidate = next(
            row for row in grid.candidates if row.candidate_id == selected.candidate_id
        )
        changed_jobs = tuple(
            JobSpec(
                experiment=job.experiment,
                trial_ref=job.trial_ref,
                parameters_sha256=candidate_params_sha256(candidate),
                shard=job.shard,
                context=job.context,
            )
            if job.trial_ref == selected.candidate_id
            else job
            for job in batch.jobs
        )
        batch = RegisteredBatch(
            registration=Registration(
                experiment=experiment,
                grid=tuple(
                    GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256)
                    for job in changed_jobs
                ),
            ),
            jobs=changed_jobs,
            policy=batch.policy,
            deadline_utc_ns=batch.deadline_utc_ns,
            source=batch.source,
        )
    jobs = batch.jobs
    repository = LabRepository(writer)
    repository.register(batch)
    completed_rows = tuple(delivery(job) for job in jobs)
    outcomes = tuple(
        FailedTrial(job=row.job, outcome="FAILED", reason="controlled worker failure")
        if failed_candidate and row.job.trial_ref == selected.candidate_id
        else row
        for row in completed_rows
    )
    if completed:
        assert batch.source is not None
        result_document = None
        if document_fault == "registration":
            # An actual retained registration document is not a study-result document.
            result_document = BatchResultDocument.for_inputs(
                batch_id=batch.batch_id,
                source=batch.source,
                outcomes=outcomes,
                document=batch.source,
            )
        elif document_fault != "missing":
            result_document = build_retune_study_document(
                batch_id="0" * 64 if document_fault == "batch" else batch.batch_id,
                registration_source=batch.source,
                jobs=batch.jobs,
                outcomes=outcomes,
                result=result,
            )
        repository.ingest(
            batch.batch_id,
            outcomes,
            result_document=result_document,
        )
    source = RetuneOrigin.from_committed(
        repository,
        batch_id=batch.batch_id,
        candidate_id=selected.candidate_id,
        policy=gate_policy,
        max_records=ORIGIN_MAX_RECORDS,
        max_bytes=ORIGIN_MAX_BYTES,
    )
    changes = tuple(
        ParamChange(
            rule_version_id="rv_" + "0" * 26,
            new_rule_version_id="rv_" + "1" * 26,
            new_version_label="v1.1",
            name=change.name,
            old=change.before,
            new=change.after,
            predicted_frequency_before=None,
            predicted_frequency_after=None,
        )
        for change in selected.changes
    )
    return source, changes


def register(
    writer: WriterThread,
    clock: ManualClock,
    source: RetuneOrigin,
    changes: tuple[ParamChange, ...],
    *,
    deadline_ns: int | None = None,
) -> GateResult:
    return RetuneIntake(LearnTrainingRepository(writer), LabRepository(writer)).register(
        source,
        candidate_id=source.delivery.job.trial_ref,
        changes=changes,
        policies=gate_policies(
            None if source.baseline_parameters is None else definition_case()[1]
        ),
        before_hash=BEFORE_HASH,
        window_open_ns=REGISTERED_NS + NS_PER_DAY,
        window_close_ns=REGISTERED_NS + 6 * NS_PER_DAY,
        input_id="retune-input",
        operation_id="retune-register",
        deadline_ns=(
            clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            if deadline_ns is None
            else deadline_ns
        ),
    )


def test_original_committed_proposal_enters_s0_and_keeps_source_refs(owner: Owner) -> None:
    writer, clock, _ = owner
    source, changes = origin(writer)
    result = register(writer, clock, source, changes)
    assert result.run.stage.stage is Stage.S0_PROPOSED
    assert result.run.status == "WAITING"
    assert result.run.evidence == ()
    assert result.run.study is None
    assert result.run.paper is None
    assert result.run.admission is None
    stored = GateInput.from_bytes(LearnTrainingRepository(writer).gate_input("retune-input"))
    assert isinstance(stored.payload, RegisterInput)
    assert stored.source is EvidenceBook.HYPOTHETICAL
    assert stored.source_sha256 == hashlib.sha256(source.source_json).hexdigest()
    assert stored.recorded_ns == stored.payload.prereg.registered_ns == REGISTERED_NS
    assert stored.payload.entry.source_ref == source.result.result_id
    assert set(stored.original_refs) == {
        source.plan.study_id,
        source.result.result_id,
        source.delivery.job.trial_ref,
        source.batch_id,
        source.delivery.job.digest(),
        source.delivery.seal.sha256,
        source.source_event_id,
        (
            f"{source.ingest_audit.database_name}:{source.ingest_audit.sequence}:"
            f"{source.ingest_audit.row_hash}"
        ),
    }

    def original_retention(connection: WriterConnection) -> JsonObject:
        rows = connection.query(
            "SELECT audit_seq FROM learn_gate_input WHERE input_id=?", ("retune-input",)
        )
        sequence = rows[0][0]
        assert type(sequence) is int
        return AuditLog(connection, clock).payload(sequence)

    retention = writer.call(original_retention)
    assert canonical_bytes(retention["original_source"]) == source.source_json
    committed = LabRepository(writer).get(source.batch_id).result
    assert committed is not None
    assert committed.result_document is not None
    assert source.result_data == committed.result_document.document.document_json.encode("utf-8")


@pytest.mark.parametrize("wrong_hash", [False, True])
def test_actual_job_factory_hash_registers_and_pair_list_hash_is_refused(
    owner: Owner, wrong_hash: bool
) -> None:
    writer, clock, _ = owner
    if wrong_hash:
        with pytest.raises(RetuneRuntimeError, match="SOURCE_JOB_BINDING_MISMATCH"):
            origin(writer, wrong_parameter_hash=True)
        with pytest.raises(RepositoryError, match="ORIGINAL_GATE_INPUT_UNAVAILABLE"):
            LearnTrainingRepository(writer).gate_input("retune-input")
    else:
        source, changes = origin(writer)
        candidate = next(
            row
            for row in source.grid.candidates
            if row.candidate_id == source.delivery.job.trial_ref
        )
        assert source.delivery.job.parameters_sha256 != candidate_params_sha256(candidate)
        result = register(writer, clock, source, changes)
        assert result.run.stage.stage is Stage.S0_PROPOSED
        assert result.run.status == "WAITING"


@pytest.mark.parametrize("state", ["uncommitted", "failed", "missing_document"])
def test_uncommitted_failed_or_documentless_candidate_cannot_become_a_gate_input(
    owner: Owner, state: str
) -> None:
    writer, _, _ = owner
    with pytest.raises(RepositoryError, match="RETUNE_COMMITTED"):
        origin(
            writer,
            completed=state != "uncommitted",
            failed_candidate=state == "failed",
            document_fault="missing" if state == "missing_document" else None,
        )
    with pytest.raises(RepositoryError, match="ORIGINAL_GATE_INPUT_UNAVAILABLE"):
        LearnTrainingRepository(writer).gate_input("retune-input")


@pytest.mark.parametrize(
    ("fault", "error", "message"),
    [
        ("batch", ValueError, "LAB_RESULT_DOCUMENT_INPUT_MISMATCH"),
        ("registration", RepositoryError, "RETUNE_STUDY_RESULT_DOCUMENT_REQUIRED"),
    ],
)
def test_external_batch_or_registration_document_cannot_supply_a_gate_proposal(
    owner: Owner, fault: str, error: type[ValueError] | type[RepositoryError], message: str
) -> None:
    writer, _, _ = owner
    with pytest.raises(error, match=message):
        origin(writer, document_fault=fault)
    progress = LabRepository(writer).progress()
    assert len(progress) == 1
    if fault == "batch":
        assert progress[0].result is None
    else:
        assert progress[0].result is not None
    with pytest.raises(RepositoryError, match="ORIGINAL_GATE_INPUT_UNAVAILABLE"):
        LearnTrainingRepository(writer).gate_input("retune-input")


def test_changed_parameter_binding_and_expired_deadline_leave_no_gate_input(owner: Owner) -> None:
    writer, clock, _ = owner
    source, changes = origin(writer)
    changed = ParamChange(**(changes[0].model_dump() | {"new": D("0.7")}))
    with pytest.raises(ValueError, match="exact tested candidate changes"):
        register(writer, clock, source, (changed,))
    with pytest.raises(TimeoutError):
        register(writer, clock, source, changes, deadline_ns=clock.monotonic_ns())
    with pytest.raises(RepositoryError, match="ORIGINAL_GATE_INPUT_UNAVAILABLE"):
        LearnTrainingRepository(writer).gate_input("retune-input")


@pytest.mark.parametrize("full_baseline", [False, True])
def test_registration_replays_once_after_actual_store_restart(
    owner: Owner, full_baseline: bool
) -> None:
    writer, clock, data = owner
    baseline = definition_case()[2].param_values if full_baseline else None
    source, changes = origin(writer, baseline_parameters=baseline)
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    first = register(writer, clock, source, changes, deadline_ns=deadline)
    head = writer.call(lambda connection: AuditLog(connection, clock).head())
    clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000 + 1)
    writer.close()
    restarted = WriterThread(
        core_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = RetuneOrigin.from_committed(
            LabRepository(restarted),
            batch_id=source.batch_id,
            candidate_id=source.delivery.job.trial_ref,
            policy=source.result.policy,
            max_records=ORIGIN_MAX_RECORDS,
            max_bytes=ORIGIN_MAX_BYTES,
        )
        assert recovered.baseline_parameters == baseline
        assert recovered.source_json == source.source_json
        assert register(restarted, clock, recovered, changes, deadline_ns=deadline) == first
        assert restarted.call(lambda connection: AuditLog(connection, clock).head()) == head
    finally:
        restarted.close()


def test_full_original_parameters_are_retained_in_the_committed_proposal_vector(
    owner: Owner,
) -> None:
    writer, clock, _ = owner
    version, specs, definition = definition_case()
    baseline = definition.param_values
    assert baseline == version.params
    assert len(specs) == 8
    assert len(baseline) == 9
    source, changes = origin(writer, baseline_parameters=baseline)
    assert source.baseline_parameters == baseline
    assert changes[0].name == "m_v"
    expected = tuple(
        ParamValue(name=row.name, value=changes[0].new) if row.name == "m_v" else row
        for row in baseline
    )
    assert next(row.value for row in expected if row.name == "n") == D(20)
    result = register(writer, clock, source, changes)
    stored = GateInput.from_bytes(LearnTrainingRepository(writer).gate_input("retune-input"))
    assert isinstance(stored.payload, RegisterInput)
    assert source.delivery.job.parameters_sha256 == content_hash(expected)
    assert stored.payload.entry.candidate.vector_hash == content_hash(expected)
    assert result.run.stage.stage is Stage.S0_PROPOSED
    assert result.run.status == "WAITING"


def test_intake_cannot_join_foreign_core_writer_custody(owner: Owner, tmp_path: Path) -> None:
    writer, clock, _ = owner
    foreign_data = tmp_path / "foreign-data"
    foreign_data.mkdir()
    foreign = WriterThread(
        core_database_settings(foreign_data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        with pytest.raises(RepositoryError, match="SAME_CORE_WRITER_REQUIRED"):
            RetuneIntake(LearnTrainingRepository(writer), LabRepository(foreign))
    finally:
        foreign.close()
