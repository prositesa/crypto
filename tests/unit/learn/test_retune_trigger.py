"""Forced-trigger semantics through original Store publications and registration.

Gate references and the original publication component are controlled synthetic inputs.
These tests do not establish public activation, automatic THROTTLE writing, calendar
completeness, concurrent reservation, an executed backtest or phase acceptance.
"""

import asyncio
from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import deadline, owner, seed_component
from tests.unit.store.test_lab import batch as original_lab_batch
from trader.config.vocab import ActorKind
from trader.learn import retune_trigger
from trader.learn.adapt.activate import AdaptActivator, gate_reference
from trader.learn.adapt.book import AdaptBook
from trader.learn.retune import prepare_retune_batch
from trader.learn.retune_trigger import (
    NewPlanCandidate,
    RetuneHistoryIncompleteError,
    produce_forced_retune,
)
from trader.store import WriterConnection
from trader.store.repos.lab import BatchProgress, LabRepository, RegisteredBatch
from trader.store.repos.learn_adapt import GateRunRef, LearnAdaptRepository
from trader.store.repos.learn_events import LearnEvent, LearnEventCut, LearnEventsRepository
from trader.store.writer_thread import WriterThread
from trader_domain.brain_pack import RegimeBucket
from trader_domain.canonical_json import content_id, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGrid, RetuneGridPolicy, retune_grid
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_schedule import NS_PER_DAY, RetuneReason, RetuneSchedulePolicy
from trader_domain.lab_spec import ExperimentSpec, TimeWindow
from trader_domain.learn_adapt import CellChange, RuleState, apply_change
from trader_domain.learn_admission import AdmissionScope
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode
from trader_domain.risk_records import plain_object

__all__ = ["owner"]

D = Decimal
EFFECT_NS = 1_767_488_400_000_000_000  # 2026-01-04T01:00:00Z, original injected UTC.
AXES = (RetuneAxis("entry.z_min", D("0.5"), D("0.1"), D("0.4"), D("0.6")),)


def _cut(owner: WriterThread) -> LearnEventCut:
    return asyncio.run(LearnEventsRepository(owner).capture(deadline_ns=deadline(owner)))


def _published_effect(
    owner: WriterThread, *, state: bool = True
) -> tuple[LearnEvent, LearnEventCut]:
    """Publish the original component transaction; synthetic gate admission stays explicit."""
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(EFFECT_NS - clock.now_utc_ns())
    manifest = seed_component(owner)
    repository = LearnAdaptRepository(owner)
    current = asyncio.run(repository.capture(deadline_ns=deadline(owner)))
    assert current.event_json is not None
    previous_event = loads_strict(current.event_json)
    assert isinstance(previous_event, dict)
    cell = manifest.cells[0]
    payload = CellChange(
        cell=cell.cell,
        field="STATE" if state else "REGIME",
        old=cell.m_state if state else cell.m_regime,
        new=D("0.5"),
        old_state=cell.state if state else None,
        new_state=RuleState.THROTTLED if state else None,
    )
    gate = GateRunRef(run_id="a" * 64, revision=1, state_hash="b" * 64)
    proposal = data.proposal(
        payload,
        LearnLayer.RULE_STATE if state else LearnLayer.REGIME_PREFERENCE,
        Direction.TIGHTEN,
        proposal_id=content_id("prp_", {"fixture": "original forced effect", "state": state}),
        before_hash=manifest.digest(),
        kind=ChangeKind.THROTTLE if state else ChangeKind.EFFECT,
        reason_code=ReasonCode.DECAY_THROTTLE if state else ReasonCode.REGIME_DOWN,
        gate_verdict_ref=gate_reference(gate),
        effect_ns=EFFECT_NS,
        cooldown_until_ns=EFFECT_NS,
        probation_until_ns=EFFECT_NS,
        freeze=FreezeMode.HOLD,
    )
    candidate = apply_change(manifest, proposal)
    bucket = cell.cell.regime_bucket
    assert isinstance(bucket, RegimeBucket)
    scope = AdmissionScope(
        lineage_id=cell.cell.lineage_id, family=cell.cell.family, regime_bucket=bucket
    )
    event_json = plain_object(
        {
            "event_id": candidate.record.change_id,
            "sequence": current.event_sequence + 1,
            "kind": candidate.record.kind.value,
            "control": previous_event["control"],
            "gate": {
                "run_id": gate.run_id,
                "revision": gate.revision,
                "state_hash": gate.state_hash,
            },
            "proposal": proposal.model_dump(mode="json"),
            "change": candidate.record.model_dump(mode="json"),
            "scope": scope.model_dump(mode="json"),
            "before_set_id": manifest.adapt_set_id,
            "after_set_id": candidate.manifest.adapt_set_id,
            "after_config_version": current.config_version + 1,
        }
    )
    activator = AdaptActivator(repository, AdaptBook(repository))
    original_row = activator._row(
        candidate.manifest,
        current.config_version + 1,
        actor=ActorKind.SYSTEM,
        rationale=candidate.record.reason_code.value,
        evidence_refs=(
            proposal.proposal_id,
            proposal.evidence.snapshot_id,
            candidate.record.change_id,
        ),
    )
    # Publication happens later than the original effect; no recorded fact is rewritten.
    clock.advance_ns(NS_PER_DAY)

    def publish(writer: WriterConnection) -> None:
        with writer.transaction():
            repository._publication_pending(
                writer,
                manifest=candidate.manifest,
                original_row=original_row,
                event=event_json,
                rule_version_json=None,
            )

    owner.call(publish, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    cut = _cut(owner)
    page = asyncio.run(
        LearnEventsRepository(owner).read(
            cut=cut,
            after_sequence=0,
            limit=4,
            max_event_bytes=1_048_576,
            max_total_bytes=2_097_152,
            deadline_ns=deadline(owner),
        )
    )
    return next(row for row in page.events if row.event_id == candidate.record.change_id), cut


def _produce(
    owner: WriterThread,
    event: LearnEvent,
    cut: LearnEventCut,
    *,
    axes: Iterable[RetuneAxis] = AXES,
    max_history_batches: int = 8,
    deadline_ns: int | None = None,
) -> NewPlanCandidate | BatchProgress | None:
    return produce_forced_retune(
        event,
        cut=cut,
        repository=LabRepository(owner),
        axes=axes,
        design=RetuneStudyDesign(),
        grid_policy=RetuneGridPolicy(),
        schedule_policy=RetuneSchedulePolicy(),
        max_history_batches=max_history_batches,
        deadline_ns=deadline(owner) if deadline_ns is None else deadline_ns,
    )


def _register(
    owner: WriterThread,
    candidate: NewPlanCandidate,
    *,
    legacy: bool = False,
    lineage_id: str | None = None,
) -> RegisteredBatch:
    plan = candidate.plan
    if legacy:
        plan = replace(plan, source_event_ref=None)
    if lineage_id is not None:
        plan = replace(plan, lineage_id=lineage_id)
    original = original_lab_batch()
    experiment = ExperimentSpec.model_validate(
        original.registration.experiment.model_dump()
        | {
            "experiment_ref": plan.study_id,
            "grid_sha256": grid_sha256(candidate.grid),
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    batch = prepare_retune_batch(
        plan=plan,
        grid=candidate.grid,
        experiment=experiment,
        context=original.jobs[0].context,
        shard=original.jobs[0].shard,
        statistical_policy=original.policy,
        deadline_utc_ns=original.deadline_utc_ns,
    )
    return LabRepository(owner).register(batch)


def test_original_state_effect_creates_a_forced_plan_without_calendar_or_count_facts(
    owner: WriterThread,
) -> None:
    event, cut = _published_effect(owner)
    result = _produce(owner, event, cut)
    assert isinstance(result, NewPlanCandidate)
    assert event.published_utc_ns > EFFECT_NS
    assert cut.observed_utc_ns > EFFECT_NS
    assert result.plan.window_end_ns == EFFECT_NS
    assert result.plan.reason is RetuneReason.THROTTLE
    assert result.plan.slot_start_ns is None
    assert result.plan.source_event_ref == event.event_id
    assert result.event is event
    assert result.registration_boundary is None
    assert LabRepository(owner).progress() == ()


def test_original_registered_pending_batch_is_resumed_before_axes_and_unrelated_later_writes(
    owner: WriterThread,
) -> None:
    event, initial = _published_effect(owner)
    candidate = _produce(owner, event, initial)
    assert isinstance(candidate, NewPlanCandidate)
    batch = _register(owner, candidate)
    repository = LabRepository(owner)
    repository.stage(batch.batch_id, "SPOOLED")
    cut = _cut(owner)
    _register(owner, candidate, legacy=True, lineage_id="crp1_unrelated")
    result = _produce(owner, event, cut, axes=())
    assert isinstance(result, BatchProgress)
    assert result.batch == batch
    assert result.result is None
    assert result.stages == ("SPOOLED",)


def test_retired_registration_still_consumes_its_original_event_for_current_resume(
    owner: WriterThread,
) -> None:
    event, initial = _published_effect(owner)
    candidate = _produce(owner, event, initial)
    assert isinstance(candidate, NewPlanCandidate)
    batch = _register(owner, candidate)
    repository = LabRepository(owner)
    repository.stage(batch.batch_id, "SPOOLED")
    repository.ingest(
        batch.batch_id,
        tuple(
            FailedTrial(job=job, outcome="FAILED", reason="controlled failure")
            for job in batch.jobs
        ),
    )
    repository.stage(batch.batch_id, "DONE")
    repository.stage(batch.batch_id, "RETIRED")
    result = _produce(owner, event, _cut(owner), axes=())
    assert isinstance(result, BatchProgress)
    assert result.batch == batch
    assert result.result is not None
    assert result.stages == ("SPOOLED", "DONE", "RETIRED")


def test_legacy_source_without_event_reference_does_not_invent_an_association(
    owner: WriterThread,
) -> None:
    event, initial = _published_effect(owner)
    candidate = _produce(owner, event, initial)
    assert isinstance(candidate, NewPlanCandidate)
    legacy = _register(owner, candidate, legacy=True)
    result = _produce(owner, event, _cut(owner))
    assert isinstance(result, NewPlanCandidate)
    assert result.plan.source_event_ref == event.event_id
    assert result.plan.study_id != legacy.registration.experiment.experiment_ref


def test_source_cut_limits_registration_membership_without_claiming_atomic_reservation(
    owner: WriterThread,
) -> None:
    event, cut = _published_effect(owner)
    candidate = _produce(owner, event, cut)
    assert isinstance(candidate, NewPlanCandidate)
    batch = _register(owner, candidate)
    result = _produce(owner, event, cut)
    assert isinstance(result, NewPlanCandidate)
    assert result.plan == candidate.plan
    # The existing owner separately provides exact batch idempotency.
    assert LabRepository(owner).register(batch) == batch
    assert len(LabRepository(owner).progress()) == 1


def test_an_exhausted_registration_allocation_does_not_mean_an_unconsumed_event(
    owner: WriterThread,
) -> None:
    event, initial = _published_effect(owner)
    candidate = _produce(owner, event, initial)
    assert isinstance(candidate, NewPlanCandidate)
    _register(owner, candidate, legacy=True, lineage_id="crp1_first")
    _register(owner, candidate, legacy=True, lineage_id="crp1_second")
    with pytest.raises(RetuneHistoryIncompleteError, match="HISTORY_ALLOCATION_EXHAUSTED"):
        _produce(owner, event, _cut(owner), max_history_batches=1)


def test_future_registrations_do_not_expand_a_forced_event_original_cut_budget(
    owner: WriterThread,
) -> None:
    event, initial = _published_effect(owner)
    candidate = _produce(owner, event, initial)
    assert isinstance(candidate, NewPlanCandidate)
    legacy = _register(owner, candidate, legacy=True, lineage_id="crp1_first")
    LabRepository(owner).stage(legacy.batch_id, "SPOOLED")
    cut = _cut(owner)
    before = _produce(owner, event, cut, max_history_batches=1)
    assert isinstance(before, NewPlanCandidate)
    assert before.registration_boundary is not None
    assert before.registration_boundary.audit_sequence < cut.audit.sequence

    _register(owner, candidate, legacy=True, lineage_id="crp1_later")
    after = _produce(owner, event, cut, max_history_batches=1)

    assert after == before


def test_a_regime_effect_is_not_a_state_transition_to_throttled(owner: WriterThread) -> None:
    event, cut = _published_effect(owner, state=False)
    assert _produce(owner, event, cut, axes=()) is None
    assert LabRepository(owner).progress() == ()


def test_original_monotonic_budget_is_checked_before_work_and_after_grid(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    event, cut = _published_effect(owner)
    with pytest.raises(TimeoutError, match="RETUNE_TRIGGER_DEADLINE_EXPIRED"):
        _produce(owner, event, cut, deadline_ns=owner.clock.monotonic_ns())
    expires = deadline(owner)
    original_grid = retune_grid

    def grid_spending_original_budget(
        axes: Iterable[RetuneAxis], policy: RetuneGridPolicy
    ) -> RetuneGrid:
        grid = original_grid(axes, policy)
        clock = owner.clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(expires - clock.monotonic_ns())
        return grid

    monkeypatch.setattr(retune_trigger, "retune_grid", grid_spending_original_budget)
    with pytest.raises(TimeoutError, match="RETUNE_TRIGGER_DEADLINE_EXPIRED"):
        _produce(owner, event, cut, deadline_ns=expires)
