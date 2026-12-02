"""Real Store custody with controlled source records; not supplier/native acceptance.

0007 is registered only in this isolated fixture while the shared migration registry remains
with its owner. Replay inputs below are explicit unit fixtures; a missing P12 input stays HOLD.
"""

import hashlib
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.learn import test_learn_admission as admission
from tests.unit.learn import test_learn_gate as kernel
from tests.unit.learn import test_learn_rollback as rollback
from tests.unit.learn import test_learn_stage as ladder
from trader.learn.gate.models import (
    AdmissionInput,
    BudgetState,
    FeatureUse,
    GateInput,
    GatePolicies,
    GateResult,
    MonitorInput,
    PaperInput,
    ProbationInput,
    RegisterInput,
    ReplayInput,
    ShadowInput,
    run_identity,
)
from trader.learn.gate.runtime import ChangeGate
from trader.store import WriterConnection, core_database_settings
from trader.store import migrate as migration_module
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock
from trader_domain.learn_adapt import ParamChange
from trader_domain.learn_admission import AdmissionFacts
from trader_domain.learn_gate import DAY_NS, GridPoint, PairedEpisode
from trader_domain.learn_queue import ProposalSource, QueueEntry
from trader_domain.learn_stage import EvidenceBook, ProbationRecord, ReplayResult, Stage

D = Decimal
OPEN_NS = 100 * DAY_NS
REGISTERED_NS = OPEN_NS - 1
STUDY_CUT = 104 * DAY_NS + 120
PAPER_CUT = 111 * DAY_NS + 120
BEFORE_HASH = "ef" * 32


@pytest.fixture
def owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[WriterThread]:
    registered = migration_module._MIGRATIONS["core.db"]
    monkeypatch.setitem(
        migration_module._MIGRATIONS, "core.db", (*registered, (7, "0007_learn.sql"))
    )
    data = tmp_path / "data"
    data.mkdir()
    current = WriterThread(core_database_settings(data), ManualClock(REGISTERED_NS))
    try:
        yield current
    finally:
        current.close()


def policies(*, estimate: bool = False) -> GatePolicies:
    return GatePolicies(
        gate=kernel.policy(),
        stage=ladder.POLICY,
        admission=admission.POLICY,
        rollback=rollback.POLICY,
        specs=(kernel.INTERIOR.spec,),
        trigger_features=(
            FeatureUse(name="entry.signal", classification="ESTIMATE" if estimate else "OBSERVED"),
        ),
        epoch_days=90,
    ).bind()


def registration(
    *,
    estimate: bool = False,
    tighten: bool = False,
    book: str = "PAPER",
) -> RegisterInput:
    rules = policies(estimate=estimate)
    change = (
        ParamChange(**(ladder.CHANGE.model_dump() | {"new": D("0.6")}))
        if tighten
        else ladder.CHANGE
    )
    prereg = ladder.prereg(
        policy_hash=rules.content_hash,
        book=book,
        scope=change,
        after=change.new,
    )
    candidate = admission.candidate(change, scope=admission.scope(prereg.lineage_id))
    entry = QueueEntry(
        proposal_id="prp_" + ("1" if tighten else "0") * 26,
        source=ProposalSource.WEEKLY_SCHEDULE,
        source_ref="weekly-original",
        proposer=ladder.PROPOSER,
        candidate=candidate,
        received_ns=REGISTERED_NS,
        plateau_score=None,
        evidence_end_ns=None,
    )
    return RegisterInput(
        kind="REGISTER",
        entry=entry,
        prereg=prereg,
        variant_ref=ladder.NEW_RULE,
        policies=rules,
        before_hash=BEFORE_HASH,
        window_close_ns=106 * DAY_NS,
    )


def original(
    payload: RegisterInput
    | ReplayInput
    | ShadowInput
    | PaperInput
    | ProbationInput
    | MonitorInput
    | AdmissionInput,
    *,
    input_id: str,
    run_id: str,
    at_ns: int,
    source: EvidenceBook,
) -> GateInput:
    return GateInput(
        input_id=input_id,
        run_id=run_id,
        source_event_id="original:" + input_id,
        source_sha256=hashlib.sha256(payload.canonical_bytes()).hexdigest(),
        recorded_ns=at_ns,
        source=source,
        original_refs=("chg-a", "original:" + input_id),
        payload=payload,
    )


def persist(owner: WriterThread, source: GateInput) -> None:
    """Controlled source fixture through the original writer/audit, no alternate connection."""

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            head = AuditLog(writer, owner.clock).append_pending(
                "CONTROLLED_GATE_SOURCE",
                {"input_id": source.input_id, "input": loads_strict(source.canonical_bytes())},
                AuditContext("SYSTEM", "test.learn.gate"),
            )
            writer.execute(
                "INSERT INTO learn_gate_input(input_id,input_json,audit_seq) VALUES(?,?,?)",
                (source.input_id, source.canonical_bytes().decode("ascii"), head.sequence),
            )

    owner.call(write)


def start(owner: WriterThread, *, estimate: bool = False, book: str = "PAPER") -> GateResult:
    payload = registration(estimate=estimate, book=book)
    source = original(
        payload,
        input_id="registered",
        run_id=run_identity(payload.prereg, payload.variant_ref),
        at_ns=REGISTERED_NS,
        source=EvidenceBook(book),
    )
    persist(owner, source)
    return ChangeGate(LearnTrainingRepository(owner)).consume("registered", operation_id="register")


def replay(owner: WriterThread, result: GateResult) -> GateResult:
    run = result.run
    source = original(
        ReplayInput(
            kind="REPLAY",
            batch_id="11" * 32,
            job_sha256="22" * 32,
            seal_sha256="33" * 32,
            result=ReplayResult(
                result_sha256="44" * 32,
                prereg_hash=run.prereg.prereg_hash,
                variant_ref=run.variant_ref,
                pairing_key=run.prereg.pairing_key,
                policy_hash=run.policies.content_hash,
                cost_multiple=D(2),
                paired_mean_d=D("0.1"),
                own_expectancy=D("0.2"),
            ),
        ),
        input_id="replay",
        run_id=run.run_id,
        at_ns=OPEN_NS,
        source=EvidenceBook.HYPOTHETICAL,
    )
    persist(owner, source)
    return ChangeGate(LearnTrainingRepository(owner)).consume("replay", operation_id="screen")


def shadow_input(result: GateResult, *, count: int = 120, input_id: str = "shadow") -> GateInput:
    rows = tuple(
        sorted(
            (
                PairedEpisode(**(row.model_dump() | {"at_ns": row.at_ns + OPEN_NS}))
                for row in kernel.study()
            ),
            key=lambda row: (row.at_ns, row.episode_ref),
        )
    )[:count]
    return original(
        ShadowInput(
            kind="SHADOW",
            episodes=rows,
            overlap_lags=0,
            grid_point=GridPoint(spec=result.run.policies.specs[0], value=result.run.prereg.after),
            neighbour_centres=kernel.CENTRES,
            long_mean=kernel.LONG_MEAN,
            recent_mean=kernel.RECENT_MEAN,
        ),
        input_id=input_id,
        run_id=result.run.run_id,
        at_ns=STUDY_CUT,
        source=EvidenceBook.HYPOTHETICAL,
    )


def studied(owner: WriterThread, *, book: str = "PAPER") -> GateResult:
    result = replay(owner, start(owner, book=book))
    source = shadow_input(result)
    persist(owner, source)
    result = ChangeGate(LearnTrainingRepository(owner)).consume("shadow", operation_id="study")
    assert result.run.stage.stage is Stage.S2_PAPER
    return result


def probation(owner: WriterThread) -> GateResult:
    result = studied(owner)
    facts = AdmissionFacts(**(admission.FACTS | {"now_ns": PAPER_CUT}))
    source = original(
        PaperInput(
            kind="PAPER",
            episodes=tuple(kernel.paper(days=(110, 111))),
            overlap_lags=0,
            slippage=kernel.GOOD_SLIP,
            predicted_trades_per_day=D(30),
            protection_incidents=0,
            admission=facts,
            before_hash=BEFORE_HASH,
        ),
        input_id="paper",
        run_id=result.run.run_id,
        at_ns=PAPER_CUT,
        source=EvidenceBook.PAPER,
    )
    persist(owner, source)
    result = ChangeGate(LearnTrainingRepository(owner)).consume("paper", operation_id="paper")
    assert result.run.stage.stage is Stage.S3_PROBATION
    assert result.run.admission is not None
    assert result.run.admission.admitted
    return result


def test_registration_is_durable_and_recovers_after_the_original_writer_restarts(
    owner: WriterThread,
) -> None:
    result = start(owner)
    assert result.run.stage.stage is Stage.S0_PROPOSED
    assert result.epoch.pending_run_id == result.run.run_id
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        gate = ChangeGate(LearnTrainingRepository(reopened))
        assert gate.recover(result.run.run_id) == result.run
        assert gate.consume("registered", operation_id="register") == result
    finally:
        reopened.close()


def test_a_committed_operation_returns_its_exact_result_without_a_second_budget_step(
    owner: WriterThread,
) -> None:
    result = studied(owner)
    again = ChangeGate(LearnTrainingRepository(owner)).consume("shadow", operation_id="study")
    assert again.canonical_bytes() == result.canonical_bytes()
    assert result.epoch.budget.tests == result.epoch.budget.discoveries == 1
    assert result.epoch.pending_run_id is None


def test_a_shared_operation_id_cannot_name_another_original_input(owner: WriterThread) -> None:
    registered = start(owner)
    replayed = replay(owner, registered)
    persist(owner, shadow_input(replayed))
    with pytest.raises(RepositoryConflictError, match="OPERATION_CONFLICT"):
        ChangeGate(LearnTrainingRepository(owner)).consume("shadow", operation_id="register")


def test_stale_writer_cas_refuses_without_appending_a_run_or_advancing_the_epoch(
    owner: WriterThread,
) -> None:
    result = start(owner)
    repo = LearnTrainingRepository(owner)
    with pytest.raises(RepositoryConflictError, match="CAS_LOST"):
        repo.gate_commit(
            operation_id="stale",
            request_sha256="ab" * 32,
            run_id=result.run.run_id,
            expected_run_revision=0,
            run_json=result.run.canonical_bytes(),
            epoch_key=result.run.epoch_key,
            expected_epoch_revision=0,
            epoch_json=result.epoch.canonical_bytes(),
            result_json=result.canonical_bytes(),
        )
    assert repo.gate_operation("stale") is None
    assert ChangeGate(repo).recover(result.run.run_id) == result.run


def test_missing_original_p12_supplier_keeps_s0_without_inventing_replay_statistics(
    owner: WriterThread,
) -> None:
    result = start(owner)
    gate = ChangeGate(LearnTrainingRepository(owner))
    with pytest.raises(RepositoryError, match="ORIGINAL_GATE_INPUT_UNAVAILABLE"):
        gate.consume("missing-p12", operation_id="screen")
    assert gate.recover(result.run.run_id).stage.stage is Stage.S0_PROPOSED


def test_repeated_s1_looks_extend_the_original_prefix_and_spend_one_test_only(
    owner: WriterThread,
) -> None:
    result = replay(owner, start(owner))
    partial = shadow_input(result, count=40, input_id="partial")
    persist(owner, partial)
    gate = ChangeGate(LearnTrainingRepository(owner))
    waiting = gate.consume("partial", operation_id="partial")
    assert waiting.run.stage.stage is Stage.S1_SHADOW
    assert waiting.epoch.budget == BudgetState(alpha=D("0.10"), tests=0, discoveries=0)
    persist(owner, shadow_input(result))
    passed = gate.consume("shadow", operation_id="full")
    assert passed.run.stage.stage is Stage.S2_PAPER
    assert passed.epoch.budget.tests == 1


def test_estimate_floor_comes_from_the_registered_static_feature_catalogue(
    owner: WriterThread,
) -> None:
    result = replay(owner, start(owner, estimate=True))
    persist(owner, shadow_input(result))
    measured = ChangeGate(LearnTrainingRepository(owner)).consume("shadow", operation_id="study")
    assert measured.run.study is not None
    assert measured.run.study.min_obs == 200
    assert measured.run.stage.stage is Stage.S1_SHADOW
    assert measured.epoch.budget.tests == 0


def test_probation_exit_is_durable_after_code_computes_the_alarm_and_both_floors(
    owner: WriterThread,
) -> None:
    result = probation(owner)
    run = result.run
    end = PAPER_CUT + 5 * DAY_NS
    source = original(
        ProbationInput(
            kind="PROBATION",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            record=ProbationRecord(
                prereg_hash=run.prereg.prereg_hash,
                variant_ref=run.variant_ref,
                start_ns=PAPER_CUT,
                end_ns=end,
                book_trades=50,
                alarms=0,
            ),
            facts=rollback.facts(),
        ),
        input_id="probation",
        run_id=run.run_id,
        at_ns=end,
        source=EvidenceBook.PAPER,
    )
    persist(owner, source)
    completed = ChangeGate(LearnTrainingRepository(owner)).consume(
        "probation", operation_id="probation"
    )
    assert completed.run.stage.stage is Stage.S4_ACTIVE
    assert completed.run.status == "READY"
    assert len(completed.run.evidence) == 4


def test_a_measured_hard_rollback_survives_another_missing_fact(owner: WriterThread) -> None:
    result = probation(owner)
    run = result.run
    source = original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            facts=rollback.facts(paired_cs_upper_r=D("-0.01"), cost_ratio=None),
        ),
        input_id="monitor",
        run_id=run.run_id,
        at_ns=PAPER_CUT + DAY_NS,
        source=EvidenceBook.PAPER,
    )
    persist(owner, source)
    monitored = ChangeGate(LearnTrainingRepository(owner)).consume(
        "monitor", operation_id="monitor"
    )
    assert monitored.run.status == "ROLLBACK_REQUIRED"
    assert monitored.run.rollback is not None
    assert monitored.run.rollback.rollback_refs == ("chg-a",)
    assert monitored.run.rollback.missing


@pytest.mark.parametrize("missing_cost", [False, True])
def test_clear_or_partial_monitor_cannot_acknowledge_an_unapplied_hard_rollback(
    owner: WriterThread,
    missing_cost: bool,
) -> None:
    result = probation(owner)
    run = result.run
    hard = original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            facts=rollback.facts(paired_cs_upper_r=D("-0.01")),
        ),
        input_id="hard",
        run_id=run.run_id,
        at_ns=PAPER_CUT + DAY_NS,
        source=EvidenceBook.PAPER,
    )
    persist(owner, hard)
    gate = ChangeGate(LearnTrainingRepository(owner))
    requested = gate.consume("hard", operation_id="hard")
    later = original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            facts=rollback.facts(**({"cost_ratio": None} if missing_cost else {})),
        ),
        input_id="later",
        run_id=run.run_id,
        at_ns=PAPER_CUT + 2 * DAY_NS,
        source=EvidenceBook.PAPER,
    )
    persist(owner, later)
    retained = gate.consume("later", operation_id="later")
    assert retained.run.status == "ROLLBACK_REQUIRED"
    assert retained.run.stage.stage is Stage.S3_PROBATION
    assert retained.run.rollback == requested.run.rollback
    assert retained.run.pending_actions == requested.run.pending_actions
    pending = retained.run.pending_actions[0]
    assert pending.input_id == hard.input_id
    assert pending.source_event_id == hard.source_event_id
    assert pending.source_sha256 == hard.source_sha256
    assert GateInput.from_bytes(LearnTrainingRepository(owner).gate_input(pending.input_id)) == hard


def test_tightening_is_ready_at_s0_without_waiting_for_an_outstanding_loosen_study(
    owner: WriterThread,
) -> None:
    waiting = start(owner)
    payload = registration(tighten=True)
    source = original(
        payload,
        input_id="tight-register",
        run_id=run_identity(payload.prereg, payload.variant_ref),
        at_ns=REGISTERED_NS,
        source=EvidenceBook.PAPER,
    )
    persist(owner, source)
    gate = ChangeGate(LearnTrainingRepository(owner))
    registered = gate.consume("tight-register", operation_id="tight-register")
    facts = AdmissionFacts(**(admission.FACTS | {"now_ns": OPEN_NS}))
    persist(
        owner,
        original(
            AdmissionInput(kind="ADMISSION", facts=facts, before_hash=BEFORE_HASH),
            input_id="tight-admit",
            run_id=registered.run.run_id,
            at_ns=OPEN_NS,
            source=EvidenceBook.PAPER,
        ),
    )
    ready = gate.consume("tight-admit", operation_id="tight-admit")
    assert ready.run.status == "READY"
    assert ready.run.stage.stage is Stage.S0_PROPOSED
    assert ready.run.evidence == ()
    assert ready.run.study is None
    assert ready.epoch.budget.tests == 0
    assert ready.epoch.pending_run_id == waiting.run.run_id


def test_live_admission_retry_keeps_the_original_passed_paper_verdict_and_book(
    owner: WriterThread,
) -> None:
    result = studied(owner, book="LIVE")
    blocked = AdmissionFacts(**(admission.FACTS | {"now_ns": PAPER_CUT, "daily_latch": True}))
    paper_source = original(
        PaperInput(
            kind="PAPER",
            episodes=tuple(kernel.paper(days=(110, 111))),
            overlap_lags=0,
            slippage=kernel.GOOD_SLIP,
            predicted_trades_per_day=D(30),
            protection_incidents=0,
            admission=blocked,
            before_hash=BEFORE_HASH,
        ),
        input_id="paper",
        run_id=result.run.run_id,
        at_ns=PAPER_CUT,
        source=EvidenceBook.PAPER,
    )
    persist(owner, paper_source)
    gate = ChangeGate(LearnTrainingRepository(owner))
    waiting = gate.consume("paper", operation_id="paper")
    assert waiting.run.stage.stage is Stage.S2_PAPER
    assert waiting.run.paper is not None
    assert waiting.run.paper.passed
    assert waiting.run.admission is not None
    assert not waiting.run.admission.admitted
    paper_bytes = waiting.run.paper.canonical_bytes()
    later = PAPER_CUT + DAY_NS
    fresh = original(
        AdmissionInput(
            kind="ADMISSION",
            facts=AdmissionFacts(**(admission.FACTS | {"now_ns": later})),
            before_hash=BEFORE_HASH,
        ),
        input_id="live-admission",
        run_id=result.run.run_id,
        at_ns=later,
        source=EvidenceBook.LIVE,
    )
    persist(owner, fresh)
    ready = gate.consume("live-admission", operation_id="live-admission")
    assert ready.run.stage.stage is Stage.S3_PROBATION
    assert ready.run.status == "READY"
    evidence = ready.run.evidence[-1]
    assert evidence.source is EvidenceBook.PAPER
    assert evidence.verdict.canonical_bytes() == paper_bytes
    assert ready.run.paper == waiting.run.paper
    assert ready.run.variant_ref == waiting.run.variant_ref


def test_cost_raise_without_execution_rollback_targets_stays_pending_after_clear(
    owner: WriterThread,
) -> None:
    result = probation(owner)
    run = result.run
    raised = original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            facts=rollback.facts(cost_ratio=D(2), execution_changes_in_probation=()),
        ),
        input_id="cost-raise",
        run_id=run.run_id,
        at_ns=PAPER_CUT + DAY_NS,
        source=EvidenceBook.PAPER,
    )
    persist(owner, raised)
    gate = ChangeGate(LearnTrainingRepository(owner))
    requested = gate.consume("cost-raise", operation_id="cost-raise")
    assert requested.run.status == "ROLLBACK_REQUIRED"
    assert requested.run.rollback is not None
    assert requested.run.rollback.raise_cost_model
    assert requested.run.rollback.rollback_refs == ()
    cleared = original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            facts=rollback.facts(execution_changes_in_probation=()),
        ),
        input_id="cost-clear",
        run_id=run.run_id,
        at_ns=PAPER_CUT + 2 * DAY_NS,
        source=EvidenceBook.PAPER,
    )
    persist(owner, cleared)
    retained = gate.consume("cost-clear", operation_id="cost-clear")
    assert retained.run.status == "ROLLBACK_REQUIRED"
    assert retained.run.pending_actions == requested.run.pending_actions
    assert retained.run.pending_actions[0].input_id == raised.input_id
    assert retained.run.rollback == requested.run.rollback
