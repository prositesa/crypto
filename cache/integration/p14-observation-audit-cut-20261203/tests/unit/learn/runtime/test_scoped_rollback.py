"""Actual Store rollback/ACK custody; controlled component writes attest no native UID."""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn import test_learn_admission as admission
from tests.unit.learn import test_learn_gate as kernel
from tests.unit.learn import test_learn_rollback as rollback
from tests.unit.learn.runtime import test_gate_runtime as gate_cases
from tests.unit.learn.runtime.test_adapt_runtime import (
    deadline,
    genesis,
    genesis_event,
    original_row,
)
from tests.unit.learn.runtime.test_gate_runtime import owner
from trader.config.vocab import ActorKind
from trader.learn.adapt.activate import AdaptActivator, evidence_from_gate, gate_reference
from trader.learn.adapt.book import AdaptBook
from trader.learn.adapt.models import AdaptControl, HumanPin
from trader.learn.adapt.rollback import RollbackHeldError
from trader.learn.gate.models import (
    GateInput,
    GateResult,
    MonitorInput,
    PaperInput,
    RegisterInput,
    ReplayInput,
    run_identity,
)
from trader.learn.gate.runtime import ChangeGate
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import outbox_pending
from trader.store.repos.learn_adapt import GateRunRef, LearnAdaptRepository
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.clock import ManualClock
from trader_domain.learn_adapt import (
    SYMBOL_MAX_NS,
    ChampionBinding,
    ParamChange,
    ParamValue,
    SymbolChange,
    apply_change,
)
from trader_domain.learn_admission import AdmissionFacts
from trader_domain.learn_gate import DAY_NS
from trader_domain.learn_stage import EvidenceBook, ReplayResult, Stage
from trader_domain.learn_vocab import Direction, FreezeMode, LearnLayer
from trader_domain.risk_records import plain_object

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_adapt import AdaptSnapshot, ScopedRollbackPublication
    from trader_domain.learn_adapt import AdaptationSet, AdaptCandidate, Proposal, RuleVersion

__all__ = ["owner"]
D = Decimal
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _gate_reference(result: GateResult) -> GateRunRef:
    return GateRunRef(result.run.run_id, result.run_revision, result.run.digest())


def _component_publish(
    repo: LearnAdaptRepository,
    manifest: AdaptationSet,
    rules: tuple[RuleVersion, ...],
    event: dict[str, object],
    version: int,
    *,
    row: bytes | None = None,
) -> None:
    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            repo._publication_pending(
                writer,
                manifest=manifest,
                original_row=original_row(manifest, version=version) if row is None else row,
                event=plain_object(event),
                rule_versions=rules,
            )

    repo.owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _effect_event(
    before: AdaptationSet,
    candidate: AdaptCandidate,
    proposal: Proposal,
    registered: GateResult,
    control: AdaptControl,
    sequence: int,
) -> dict[str, object]:
    gate = _gate_reference(registered)
    return {
        "event_id": candidate.record.change_id,
        "sequence": sequence,
        "kind": candidate.record.kind.value,
        "control": control.model_dump(mode="json"),
        "gate": {"run_id": gate.run_id, "revision": gate.revision, "state_hash": gate.state_hash},
        "proposal": proposal.model_dump(mode="json"),
        "change": candidate.record.model_dump(mode="json"),
        "scope": registered.run.entry.candidate.scope.model_dump(mode="json"),
        "before_set_id": before.adapt_set_id,
        "after_set_id": candidate.manifest.adapt_set_id,
        "after_config_version": sequence,
    }


def _actual_gate(
    owner: WriterThread,
    base: AdaptationSet,
    *,
    registration: RegisterInput | None = None,
    prefix: str = "scoped",
) -> GateResult:
    original = gate_cases.registration() if registration is None else registration
    payload = RegisterInput(**(original.model_dump() | {"before_hash": base.digest()}))
    source = gate_cases.original(
        payload,
        input_id=prefix + "-register",
        run_id=run_identity(payload.prereg, payload.variant_ref),
        at_ns=payload.prereg.registered_ns,
        source=EvidenceBook.PAPER,
    )
    gate_cases.persist(owner, source)
    gate = ChangeGate(LearnTrainingRepository(owner))
    registered = gate.consume(source.input_id, operation_id=prefix + "-register")
    run = registered.run
    replay = gate_cases.original(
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
        input_id=prefix + "-replay",
        run_id=run.run_id,
        at_ns=gate_cases.OPEN_NS,
        source=EvidenceBook.HYPOTHETICAL,
    )
    gate_cases.persist(owner, replay)
    screened = gate.consume(replay.input_id, operation_id=prefix + "-screen")
    shadow = gate_cases.shadow_input(screened, input_id=prefix + "-shadow")
    gate_cases.persist(owner, shadow)
    studied = gate.consume(shadow.input_id, operation_id=prefix + "-study")
    paper = gate_cases.original(
        PaperInput(
            kind="PAPER",
            episodes=tuple(kernel.paper(days=(110, 111))),
            overlap_lags=0,
            slippage=kernel.GOOD_SLIP,
            predicted_trades_per_day=D(30),
            protection_incidents=0,
            admission=AdmissionFacts(**(admission.FACTS | {"now_ns": gate_cases.PAPER_CUT})),
            before_hash=base.digest(),
        ),
        input_id=prefix + "-paper",
        run_id=studied.run.run_id,
        at_ns=gate_cases.PAPER_CUT,
        source=EvidenceBook.PAPER,
    )
    gate_cases.persist(owner, paper)
    result = gate.consume(paper.input_id, operation_id=prefix + "-paper")
    assert result.run.stage.stage is Stage.S3_PROBATION
    assert result.run.status == "READY"
    return result


@dataclass(frozen=True, slots=True)
class _World:
    owner: WriterThread
    repository: LearnAdaptRepository
    activator: AdaptActivator
    base: AdaptationSet
    applied: AdaptCandidate
    later: AdaptationSet
    monitored: GateResult
    before: AdaptSnapshot


def _component_control(repo: LearnAdaptRepository, control: AdaptControl) -> None:
    current = asyncio.run(repo.capture(deadline_ns=deadline(repo.owner)))
    event = plain_object(
        {
            "event_id": content_id("chg_", {"component-control": control.digest()}),
            "sequence": current.event_sequence + 1,
            "kind": "COMPONENT_CONTROL",
            "control": control.model_dump(mode="json"),
        }
    )

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            context = AuditContext("SYSTEM", "unit.component-control")
            audit = AuditLog(writer, repo.clock).append_pending(
                "ADAPT_CONTROL",
                {"adaptation_event": event},
                context,
            )
            writer.execute(
                "INSERT INTO learn_adapt_event(event_id,sequence,kind,event_json,audit_seq) "
                "VALUES(?,?,?,?,?)",
                (
                    str(event["event_id"]),
                    current.event_sequence + 1,
                    "COMPONENT_CONTROL",
                    canonical_bytes(event).decode("ascii"),
                    audit.sequence,
                ),
            )
            outbox_pending(writer, repo.clock, context, "ADAPT_CONTROL", event, audit.sequence)

    repo.owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _world(
    owner: WriterThread,
    *,
    freeze: FreezeMode | None = FreezeMode.HOLD,
    pin: bool = False,
    soft: bool = False,
    cost_request: bool = False,
) -> _World:
    repository = LearnAdaptRepository(owner)
    registration = gate_cases.registration()
    change = registration.entry.candidate.changes[0]
    assert isinstance(change, ParamChange)
    base_rule = data.changed(
        data.version(),
        lineage_id=registration.prereg.lineage_id,
        params=(ParamValue(name=change.name, value=change.old),),
    )
    initial = genesis()
    base = data.changed(
        initial,
        champions=(
            ChampionBinding(
                lineage_id=base_rule.lineage_id, rule_version_id=base_rule.rule_version_id
            ),
        ),
        cells=tuple(
            data.changed(binding, cell=data.changed(binding.cell, lineage_id=base_rule.lineage_id))
            for binding in initial.cells
        ),
    )
    control = AdaptControl(freeze=FreezeMode.OFF, baseline_set_id=base.adapt_set_id)
    initial_event = dict(genesis_event(base)) | {"control": control.model_dump(mode="json")}
    _component_publish(repository, base, (base_rule,), initial_event, 1)
    registered = _actual_gate(owner, base)
    run = registered.run
    effect_ns = gate_cases.PAPER_CUT
    proposal = data.proposal(
        run.entry.candidate.changes[0],
        LearnLayer.RULE_PARAM,
        Direction.LOOSEN,
        before_hash=base.digest(),
        proposer=run.entry.proposer,
        policy_hash=run.policies.content_hash,
        evidence=evidence_from_gate(run, base.release_id),
        gate_verdict_ref=gate_reference(_gate_reference(registered)),
        effect_ns=effect_ns,
        cooldown_until_ns=effect_ns,
        probation_until_ns=effect_ns + run.policies.stage.probation_min_days * DAY_NS,
    )
    applied = apply_change(base, proposal, specs=run.policies.specs, versions=(base_rule,))
    assert applied.new_rule_version is not None
    rules = (base_rule, applied.new_rule_version)
    _component_publish(
        repository,
        applied.manifest,
        rules,
        _effect_event(base, applied, proposal, registered, control, 2),
        2,
    )
    unrelated_proposal = data.proposal(
        SymbolChange(symbol="BTCUSDT", old=D(1), new=D("0.5"), until_ns=effect_ns + SYMBOL_MAX_NS),
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
        proposal_id="prp_" + "2" * 26,
        before_hash=applied.manifest.digest(),
        effect_ns=effect_ns,
        cooldown_until_ns=effect_ns,
        probation_until_ns=effect_ns,
        gate_verdict_ref=None,
    )
    unrelated = apply_change(applied.manifest, unrelated_proposal)
    foreign_event = _effect_event(
        applied.manifest, unrelated, unrelated_proposal, registered, control, 3
    )
    foreign_event.pop("gate")
    foreign_event.pop("scope")
    foreign_event["kind"] = "COMPONENT_INDEPENDENT_TIGHTEN"
    _component_publish(
        repository,
        unrelated.manifest,
        rules,
        foreign_event,
        3,
    )
    monitored_ns = effect_ns + DAY_NS
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(monitored_ns - clock.now_utc_ns())
    trigger = rollback.facts(
        change_ref=applied.record.change_id,
        scope_probation_loosens=(applied.record.change_id,),
        all_probation_loosens=(applied.record.change_id,),
        execution_changes_in_probation=(),
        cost_ratio=D(2) if cost_request else D(1),
        paired_cs_upper_r=D("0.2") if soft else D("-0.01"),
        cusum_throttle=rollback.cusum(rollback.H_THROTTLE, rollback.H_THROTTLE)
        if soft
        else rollback.cusum(rollback.H_THROTTLE, D(1)),
    )
    monitor = gate_cases.original(
        MonitorInput(
            kind="MONITOR", proposal_id=run.proposal_id, variant_ref=run.variant_ref, facts=trigger
        ),
        input_id="scoped-hard",
        run_id=run.run_id,
        at_ns=monitored_ns,
        source=EvidenceBook.PAPER,
    )
    monitor = GateInput(
        **(
            monitor.model_dump()
            | {"original_refs": (applied.record.change_id, monitor.source_event_id)}
        )
    )
    LearnTrainingRepository(owner).retain_gate_input(
        monitor.input_id,
        monitor.source_event_id,
        monitor.payload.canonical_bytes(),
        monitor.canonical_bytes(),
        deadline_ns=deadline(owner),
    )
    monitored = ChangeGate(LearnTrainingRepository(owner)).consume(
        monitor.input_id, operation_id="scoped-hard"
    )
    assert monitored.run.status == "ROLLBACK_REQUIRED"
    assert monitored.run.pending_actions
    pins = (
        (HumanPin(scope=run.entry.candidate.scope, until_ns=monitored_ns + 7 * DAY_NS),)
        if pin
        else ()
    )
    _component_control(
        repository, AdaptControl(freeze=freeze, baseline_set_id=base.adapt_set_id, pins=pins)
    )
    book = AdaptBook(repository)
    before = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    book.install(before)
    return _World(
        owner,
        repository,
        AdaptActivator(repository, book),
        base,
        applied,
        unrelated.manifest,
        monitored,
        before,
    )


def _identity(world: _World, operation: str) -> str:
    gate = _gate_reference(world.monitored)
    return content_id(
        "chg_",
        {
            "operation": operation,
            "rollback_gate": {
                "run_id": gate.run_id,
                "revision": gate.revision,
                "state_hash": gate.state_hash,
            },
        },
    )


async def _component_rollback(
    world: _World, *, operation: str = "original-rollback"
) -> AdaptSnapshot:
    gate = _gate_reference(world.monitored)
    event_id = _identity(world, operation)
    horizon = deadline(world.owner)

    def prepare(
        writer: WriterConnection, current: AdaptSnapshot, raw: bytes
    ) -> ScopedRollbackPublication:
        return world.activator._prepare_rollback(
            writer,
            current,
            raw,
            gate=gate,
            event_id=event_id,
            deadline_ns=horizon,
        )

    def write(writer: WriterConnection) -> AdaptSnapshot:
        with writer.transaction():
            world.repository.scoped_rollback_pending(
                writer,
                expected=world.before,
                gate=gate,
                event_id=event_id,
                prepare=prepare,
                deadline_ns=horizon,
            )
        return world.repository._capture(writer)

    return await world.owner.run(write)


def _counts(world: _World) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        result = []
        for sql in (
            "SELECT COUNT(*) FROM learn_adapt_set",
            "SELECT COUNT(*) FROM learn_adapt_event",
            "SELECT COUNT(*) FROM config",
            "SELECT COUNT(*) FROM learn_gate_state",
            "SELECT COUNT(*) FROM learn_gate_epoch",
            "SELECT COUNT(*) FROM learn_gate_operation",
            "SELECT COUNT(*) FROM audit_log",
            "SELECT COUNT(*) FROM event_outbox",
        ):
            value = writer.query(sql)[0][0]
            assert type(value) is int
            result.append(value)
        return tuple(result)

    return world.owner.call(read)


def _assert_original_ack(world: _World, *, operation: str = "original-rollback") -> None:
    event_id = _identity(world, operation)
    event = asyncio.run(world.repository.event(event_id, deadline_ns=deadline(world.owner)))
    assert event is not None
    pending = world.monitored.run.pending_actions[0]
    ack = event["rollback_ack"]
    assert isinstance(ack, dict)
    assert ack["run_id"] == world.monitored.run.run_id
    assert ack["run_revision"] == world.monitored.run_revision
    assert ack["ack_revision"] == world.monitored.run_revision + 1
    assert ack["action_digest"] == pending.digest()
    assert ack["input_id"] == pending.input_id
    assert ack["source_event_id"] == pending.source_event_id
    assert ack["source_sha256"] == pending.source_sha256
    assert ack["decision"] == pending.model_dump(mode="json")["decision"]
    assert ack["applied_targets"] == [world.applied.record.change_id]
    assert ack["held"] == []
    assert ack["complete"] is True
    run = ChangeGate(LearnTrainingRepository(world.owner)).recover(world.monitored.run.run_id)
    assert run.pending_actions == ()
    assert run.status == "REFUSED"
    saved = LearnTrainingRepository(world.owner).gate_operation(event_id)
    assert saved is not None

    def verify(writer: WriterConnection) -> None:
        (publication,) = writer.query(
            "SELECT audit_seq FROM learn_adapt_event WHERE event_id=?", (event_id,)
        )
        sequence = publication[0]
        assert type(sequence) is int
        assert AuditLog(writer, world.owner.clock).payload(sequence)["adaptation_event"] == event
        assert writer.query("SELECT audit_seq FROM config ORDER BY version DESC LIMIT 1") == [
            (sequence,)
        ]
        (gate_ack,) = writer.query(
            "SELECT audit_seq FROM learn_gate_operation WHERE operation_id=?", (event_id,)
        )
        ack_sequence = gate_ack[0]
        assert type(ack_sequence) is int
        payload = AuditLog(writer, world.owner.clock).payload(ack_sequence)
        assert payload["operation_id"] == event_id
        assert payload["run_revision"] == world.monitored.run_revision + 1

    world.owner.call(verify)


def test_scoped_rollback_preserves_later_unrelated_effect_and_commits_original_ack(
    owner: WriterThread,
) -> None:
    world = _world(owner)
    current = asyncio.run(_component_rollback(world))
    assert current.manifest is not None
    assert current.manifest.champions == world.base.champions
    assert current.manifest.symbol_throttles == world.later.symbol_throttles
    assert current.manifest.m_exec == world.later.m_exec
    assert current.manifest.adapt_set_id != world.base.adapt_set_id
    assert current.manifest.parent_ads_id == world.later.adapt_set_id
    assert current.config_version == world.before.config_version + 1
    _assert_original_ack(world)


def test_raw_utc_backstep_keeps_the_original_full_rollback_and_raw_timestamp(
    owner: WriterThread,
) -> None:
    world = _world(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    raw_utc_ns = world.later.created_utc_ns - 1
    monotonic_ns = clock.monotonic_ns()
    clock.step_utc_ns(raw_utc_ns - clock.now_utc_ns())
    assert clock.now_utc_ns() < world.monitored.run.pending_actions[0].recorded_ns
    assert clock.monotonic_ns() == monotonic_ns

    committed = asyncio.run(_component_rollback(world))

    assert committed.manifest is not None
    assert committed.manifest.created_utc_ns == raw_utc_ns
    assert committed.manifest.champions == world.base.champions
    assert committed.manifest.symbol_throttles == world.later.symbol_throttles
    event = asyncio.run(
        world.repository.event(_identity(world, "original-rollback"), deadline_ns=deadline(owner))
    )
    assert event is not None
    changes = event["changes"]
    assert isinstance(changes, list)
    assert len(changes) == 1
    assert isinstance(changes[0], dict)
    assert changes[0]["effect_ns"] == raw_utc_ns
    assert clock.monotonic_ns() == monotonic_ns
    _assert_original_ack(world)


@pytest.mark.parametrize("freeze", [FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE, None])
def test_full_or_unknown_freeze_preserves_the_pending_original_action(
    owner: WriterThread, freeze: FreezeMode | None
) -> None:
    world = _world(owner, freeze=freeze)
    before = _counts(world)
    with pytest.raises(RollbackHeldError, match="ADAPT_ROLLBACK_FROZEN"):
        asyncio.run(_component_rollback(world))
    assert _counts(world) == before
    run = ChangeGate(LearnTrainingRepository(owner)).recover(world.monitored.run.run_id)
    assert run.pending_actions == world.monitored.run.pending_actions
    assert run.status == "ROLLBACK_REQUIRED"


def test_hard_rollback_still_acts_under_an_actual_stored_pin(owner: WriterThread) -> None:
    world = _world(owner, pin=True)
    current = asyncio.run(_component_rollback(world))
    assert current.manifest is not None
    assert current.manifest.champions == world.base.champions
    _assert_original_ack(world)


def test_pin_arriving_after_soft_request_holds_without_acknowledging_it(
    owner: WriterThread,
) -> None:
    world = _world(owner, pin=True, soft=True)
    before = _counts(world)
    with pytest.raises(RollbackHeldError, match="HUMAN_PIN_SUSPENDS_SOFT_ACTION"):
        asyncio.run(_component_rollback(world))
    assert _counts(world) == before
    assert (
        ChangeGate(LearnTrainingRepository(owner))
        .recover(world.monitored.run.run_id)
        .pending_actions
        == world.monitored.run.pending_actions
    )


def test_duplicate_original_request_cannot_inverse_twice_or_advance_epoch_budget(
    owner: WriterThread,
) -> None:
    world = _world(owner)
    first = asyncio.run(_component_rollback(world))
    before = _counts(world)
    epoch_before = LearnTrainingRepository(owner).gate_capture(
        world.monitored.run.run_id, world.monitored.run.epoch_key
    )[1]
    second = asyncio.run(_component_rollback(world))
    assert second == first
    assert _counts(world) == before
    assert (
        LearnTrainingRepository(owner).gate_capture(
            world.monitored.run.run_id, world.monitored.run.epoch_key
        )[1]
        == epoch_before
    )
    _assert_original_ack(world)


def test_sqlite_failure_of_ack_rolls_back_set_pointer_event_and_ack_together(
    owner: WriterThread,
) -> None:
    world = _world(owner)
    before = _counts(world)
    owner.call(
        lambda writer: writer.execute(
            "CREATE TEMP TRIGGER scoped_ack_rollback BEFORE INSERT ON learn_gate_state BEGIN "
            "SELECT RAISE(ABORT,'original scoped ACK rollback'); END"
        )
    )
    try:
        with pytest.raises(sqlite3.IntegrityError, match="original scoped ACK rollback"):
            asyncio.run(_component_rollback(world))
        assert _counts(world) == before
        assert asyncio.run(world.repository.capture(deadline_ns=deadline(owner))) == world.before
        assert (
            ChangeGate(LearnTrainingRepository(owner))
            .recover(world.monitored.run.run_id)
            .pending_actions
            == world.monitored.run.pending_actions
        )
    finally:
        owner.call(lambda writer: writer.execute("DROP TRIGGER scoped_ack_rollback"))
    asyncio.run(_component_rollback(world))
    _assert_original_ack(world)


def test_cancel_after_actual_full_retains_effect_ack_and_installs_the_committed_view(
    owner: WriterThread,
) -> None:
    world = _world(owner)

    async def scenario() -> None:
        committed, release = asyncio.Event(), asyncio.Event()

        async def original_write() -> AdaptSnapshot:
            snapshot = await _component_rollback(world)
            committed.set()
            await release.wait()
            return snapshot

        publication = asyncio.create_task(world.activator._complete(original_write()))
        try:
            await asyncio.wait_for(committed.wait(), timeout=WAIT_S)
            publication.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(publication, timeout=WAIT_S)
        finally:
            release.set()
            if not publication.done():
                await asyncio.wait_for(publication, timeout=WAIT_S)
        assert world.activator.book.view is not None
        assert world.activator.book.view.stored.manifest is not None
        assert world.activator.book.view.stored.manifest.champions == world.base.champions
        assert [task for task in asyncio.all_tasks() if task is not asyncio.current_task()] == []

    asyncio.run(scenario())
    _assert_original_ack(world)


def test_original_database_reopen_preserves_the_scoped_effect_and_idempotent_ack(
    owner: WriterThread,
) -> None:
    world = _world(owner)
    expected = asyncio.run(_component_rollback(world))
    before = _counts(world)
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        repository = LearnAdaptRepository(reopened)
        book = AdaptBook(repository)
        book.install(asyncio.run(repository.capture(deadline_ns=deadline(reopened))))
        restored = replace(
            world, owner=reopened, repository=repository, activator=AdaptActivator(repository, book)
        )
        assert asyncio.run(_component_rollback(restored)) == expected
        assert _counts(restored) == before
        _assert_original_ack(restored)
    finally:
        reopened.close()


def test_clear_input_after_actual_ack_cannot_reopen_the_rolled_back_variant(
    owner: WriterThread,
) -> None:
    world = _world(owner)
    asyncio.run(_component_rollback(world))
    _assert_original_ack(world)
    original = world.monitored.run
    clear = gate_cases.original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=original.proposal_id,
            variant_ref=original.variant_ref,
            facts=rollback.facts(
                change_ref=world.applied.record.change_id,
                scope_probation_loosens=(world.applied.record.change_id,),
                all_probation_loosens=(world.applied.record.change_id,),
                execution_changes_in_probation=(),
            ),
        ),
        input_id="scoped-clear-after-ack",
        run_id=original.run_id,
        at_ns=world.monitored.run.pending_actions[0].recorded_ns,
        source=EvidenceBook.PAPER,
    )
    clear = GateInput(
        **(
            clear.model_dump()
            | {"original_refs": (world.applied.record.change_id, clear.source_event_id)}
        )
    )
    LearnTrainingRepository(owner).retain_gate_input(
        clear.input_id,
        clear.source_event_id,
        clear.payload.canonical_bytes(),
        clear.canonical_bytes(),
        deadline_ns=deadline(owner),
    )
    result = ChangeGate(LearnTrainingRepository(owner)).consume(
        clear.input_id, operation_id=clear.input_id
    )
    assert result.run.status == "REFUSED"
    assert result.run.pending_actions == ()


def test_partial_effect_receipt_keeps_cost_request_pending_and_prevents_second_inverse(
    owner: WriterThread,
) -> None:
    world = _world(owner, cost_request=True)
    first = asyncio.run(_component_rollback(world))
    assert first.manifest is not None
    assert first.manifest.champions == world.base.champions
    event_id = _identity(world, "original-rollback")
    event = asyncio.run(world.repository.event(event_id, deadline_ns=deadline(owner)))
    assert event is not None
    ack = event["rollback_ack"]
    assert isinstance(ack, dict)
    assert ack["applied_targets"] == [world.applied.record.change_id]
    assert ack["held"] == ["ADAPT_ROLLBACK_COST_MODEL_SUPPLIER_UNAVAILABLE"]
    assert ack["complete"] is False
    saved = LearnTrainingRepository(owner).gate_operation(event_id)
    assert saved is not None
    pending = GateResult.from_bytes(saved[1])
    assert pending.run.pending_actions == world.monitored.run.pending_actions
    assert pending.run.status == "ROLLBACK_REQUIRED"
    before = _counts(world)
    retry = replace(world, monitored=pending, before=first)
    with pytest.raises(RollbackHeldError, match="COST_MODEL_SUPPLIER_UNAVAILABLE"):
        asyncio.run(_component_rollback(retry, operation="original-cost-still-unavailable"))
    assert _counts(world) == before
    assert asyncio.run(world.repository.capture(deadline_ns=deadline(owner))) == first


def _chain_registration(change: ParamChange, *, proposal_body: str) -> RegisterInput:
    original = gate_cases.registration()
    spec = data.changed(original.policies.specs[0], grid_step=D("0.05"))
    policies = type(original.policies)(
        **(original.policies.model_dump() | {"specs": (spec,)})
    ).bind()
    prereg = type(original.prereg)(
        **(
            original.prereg.model_dump()
            | {
                "scope": change,
                "before": change.old,
                "after": change.new,
                "variants": (change.new_rule_version_id,),
                "policy_hash": policies.content_hash,
            }
        )
    )
    candidate = type(original.entry.candidate)(
        **(
            original.entry.candidate.model_dump()
            | {
                "changes": (change,),
                "vector_hash": sha256(canonical_bytes({change.name: change.new})).hexdigest(),
            }
        )
    )
    entry = type(original.entry)(
        **(
            original.entry.model_dump()
            | {
                "proposal_id": "prp_" + proposal_body * 26,
                "candidate": candidate,
            }
        )
    )
    return RegisterInput(
        **(
            original.model_dump()
            | {
                "entry": entry,
                "prereg": prereg,
                "variant_ref": change.new_rule_version_id,
                "policies": policies,
            }
        )
    )


@pytest.mark.parametrize("publication_utc_step", [0, -1], ids=["equal-utc", "backstepped-utc"])
def test_component_chain_reverses_actual_commits_with_equal_effect_utc_and_raw_clock_step(  # noqa: PLR0915 -- One actual two-gate/Store chain exposes the wrong inverse order.
    owner: WriterThread,
    publication_utc_step: int,
) -> None:
    repository = LearnAdaptRepository(owner)
    activator = AdaptActivator(repository, AdaptBook(repository))
    original = gate_cases.registration()
    first_change = data.changed(original.entry.candidate.changes[0], new=D("0.45"))
    assert isinstance(first_change, ParamChange)
    first_registration = _chain_registration(first_change, proposal_body="3")
    base_rule = data.changed(
        data.version(),
        lineage_id=first_registration.prereg.lineage_id,
        params=(ParamValue(name=first_change.name, value=first_change.old),),
    )
    initial = genesis()
    base = data.changed(
        initial,
        champions=(
            ChampionBinding(
                lineage_id=base_rule.lineage_id, rule_version_id=base_rule.rule_version_id
            ),
        ),
        cells=tuple(
            data.changed(x, cell=data.changed(x.cell, lineage_id=base_rule.lineage_id))
            for x in initial.cells
        ),
    )
    control = AdaptControl(freeze=FreezeMode.OFF, baseline_set_id=base.adapt_set_id)
    _component_publish(
        repository,
        base,
        (base_rule,),
        dict(genesis_event(base)) | {"control": control.model_dump(mode="json")},
        1,
    )
    first_gate = _actual_gate(owner, base, registration=first_registration, prefix="chain-a")
    effect_ns = gate_cases.PAPER_CUT
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(effect_ns - clock.now_utc_ns())
    first_proposal = data.proposal(
        first_change,
        LearnLayer.RULE_PARAM,
        Direction.LOOSEN,
        proposal_id=first_gate.run.proposal_id,
        before_hash=base.digest(),
        proposer=first_gate.run.entry.proposer,
        policy_hash=first_gate.run.policies.content_hash,
        evidence=evidence_from_gate(first_gate.run, base.release_id),
        gate_verdict_ref=gate_reference(_gate_reference(first_gate)),
        effect_ns=effect_ns,
        cooldown_until_ns=effect_ns,
        probation_until_ns=effect_ns + 5 * DAY_NS,
    )
    first = apply_change(
        base, first_proposal, specs=first_gate.run.policies.specs, versions=(base_rule,)
    )
    assert first.new_rule_version is not None
    rules = (base_rule, first.new_rule_version)
    _component_publish(
        repository,
        first.manifest,
        rules,
        _effect_event(base, first, first_proposal, first_gate, control, 2),
        2,
        row=activator._row(
            first.manifest,
            2,
            actor=ActorKind.SYSTEM,
            rationale="Original first component step",
            evidence_refs=(first.record.change_id,),
        ),
    )
    second_change = data.changed(
        first_change,
        rule_version_id=first_change.new_rule_version_id,
        new_rule_version_id="rv_" + "2" * 26,
        new_version_label="v1.2",
        old=first_change.new,
        new=D("0.4"),
    )
    second_gate = _actual_gate(
        owner,
        first.manifest,
        registration=_chain_registration(second_change, proposal_body="4"),
        prefix="chain-b",
    )
    # Select legitimate external proposal references to make the old hash tie-break order
    # reverse A first. The literal expected incumbent below is independent of either sort.
    for index in range(32):
        second_proposal = data.proposal(
            second_change,
            LearnLayer.RULE_PARAM,
            Direction.LOOSEN,
            proposal_id=second_gate.run.proposal_id,
            before_hash=first.manifest.digest(),
            proposer=second_gate.run.entry.proposer,
            policy_hash=second_gate.run.policies.content_hash,
            evidence=evidence_from_gate(second_gate.run, base.release_id),
            gate_verdict_ref=gate_reference(_gate_reference(second_gate)),
            approver_ref=f"component-chain:{index}",
            effect_ns=effect_ns,
            cooldown_until_ns=effect_ns,
            probation_until_ns=effect_ns + 5 * DAY_NS,
        )
        second = apply_change(
            first.manifest, second_proposal, specs=second_gate.run.policies.specs, versions=rules
        )
        if first.record.change_id > second.record.change_id:
            break
    else:
        pytest.fail("the bounded fixture proposals did not expose the old hash tie-break")
    assert second.new_rule_version is not None
    assert first.record.effect_ns == second.record.effect_ns
    clock.step_utc_ns(publication_utc_step)
    publication_utc = clock.now_utc_ns()
    _component_publish(
        repository,
        second.manifest,
        (*rules, second.new_rule_version),
        _effect_event(first.manifest, second, second_proposal, second_gate, control, 3),
        3,
        row=activator._row(
            second.manifest,
            3,
            actor=ActorKind.SYSTEM,
            rationale="Original second component step",
            evidence_refs=(second.record.change_id,),
        ),
    )
    assert publication_utc == effect_ns + publication_utc_step
    assert owner.call(
        lambda writer: writer.query("SELECT ts_utc_ns FROM config WHERE version=3")
    ) == [(publication_utc,)]
    recorded_ns = effect_ns + DAY_NS
    clock.step_utc_ns(recorded_ns - clock.now_utc_ns())
    facts = rollback.facts(
        change_ref=second.record.change_id,
        scope_probation_loosens=(first.record.change_id, second.record.change_id),
        all_probation_loosens=(first.record.change_id, second.record.change_id),
        execution_changes_in_probation=(),
        p4_trip_or_latch=True,
    )
    source = gate_cases.original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=second_gate.run.proposal_id,
            variant_ref=second_gate.run.variant_ref,
            facts=facts,
        ),
        input_id="chain-hard-trip",
        run_id=second_gate.run.run_id,
        at_ns=recorded_ns,
        source=EvidenceBook.PAPER,
    )
    source = GateInput(
        **(
            source.model_dump()
            | {
                "original_refs": (
                    first.record.change_id,
                    second.record.change_id,
                    source.source_event_id,
                ),
            }
        )
    )
    training = LearnTrainingRepository(owner)
    training.retain_gate_input(
        source.input_id,
        source.source_event_id,
        source.payload.canonical_bytes(),
        source.canonical_bytes(),
        deadline_ns=deadline(owner),
    )
    monitored = ChangeGate(training).consume(source.input_id, operation_id="chain-hard-trip")
    assert monitored.run.pending_actions[0].decision.rollback_refs == tuple(
        sorted((first.record.change_id, second.record.change_id))
    )
    before = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    world = _World(owner, repository, activator, base, second, second.manifest, monitored, before)

    committed = asyncio.run(_component_rollback(world, operation="reverse-original-chain"))

    assert committed.manifest is not None
    assert committed.manifest.champions == base.champions
    assert committed.manifest.parent_ads_id == second.manifest.adapt_set_id
    event = asyncio.run(
        repository.event(_identity(world, "reverse-original-chain"), deadline_ns=deadline(owner))
    )
    assert event is not None
    ack = event["rollback_ack"]
    assert isinstance(ack, dict)
    assert ack["applied_targets"] == [second.record.change_id, first.record.change_id]
    assert ack["held"] == []
    assert ChangeGate(training).recover(monitored.run.run_id).pending_actions == ()
