"""Core FULL missing-owner controls, never synthetic promotion acceptance.

LAB/PAPER input reports below are actual controlled original publications. The separate
family DATA deliberately has no family-owner implementation, so it grants no readiness.
Allocation helper cases are DATA-only checks of the unknown/aggregate boundary; no test
here substitutes a healthy boolean or fake PASS port to qualify a production admission.
"""

from collections.abc import Iterator, Mapping
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_paper_report import native_artifact, report_facts, report_measurements
from tests.unit.lab.test_lab_ledger import delivery as component_delivery
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.learn.runtime.test_rule_version_custody import _publish as publish_rule_set
from tests.unit.paper.test_report_publication import Reader, publisher
from tests.unit.paper.test_report_publication import request as paper_publication
from tests.unit.promo import test_lab_source as lab_source_data
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_lab_source import _publish
from tests.unit.promo.test_paper_source import _document as paper_codec_document
from tests.unit.promo.test_paper_source import _included_sources, _with_sources
from tests.unit.promo.test_promo_desk import POLICY
from tests.unit.promo.test_strategy_registration import _definition, _rule
from trader.adapters.paper.first_live import FirstLiveEvidencePublisher, FirstLivePublication
from trader.learn.promote import desk as desk_module
from trader.learn.promote.desk import (
    CoreDeskSourceError,
    CorePromotionDesk,
    _conventions,
    _Evaluation,
    _Operation,
    _sample_passes,
)
from trader.learn.promote.desk_sources import (
    ComparisonBasis,
    CurrentOwnerReceipt,
    DeskOwnerFacts,
    EffectivePolicy,
    ForwardFamily,
    ForwardMember,
    LiveAllocationPlan,
    MissingOwner,
    OwnerReceipt,
    RegisteredStrategy,
    RiskOwnerFacts,
    UnwiredPromotionOwners,
)
from trader.learn.promote.models import (
    AllocationPolicy,
    CoreAuditOwnerSource,
    CorePromotionUnavailable,
    CoreUninitializedPromotionResult,
    ObserveStartInput,
    PolicyEntry,
    PolicyPin,
    PromotionCommand,
    PromotionDecision,
    PromotionInput,
    PromotionNiche,
    PromotionParticipantSnapshot,
    PromotionResult,
    PromotionSnapshot,
    PromotionState,
    SourceDocument,
    SourceKind,
    SourceReference,
)
from trader.learn.promote.paper_source import PaperGateSource
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.writer_thread import WriterThread
from trader_domain import lab_gate, paper_gate
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact, FirstLiveMode
from trader_domain.lab_ledger import TrialDelivery
from trader_domain.lab_records import ReportMetric, ReportRecord, RunSeal
from trader_domain.lab_spec import JobSpec
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import PaperGateArtifact
from trader_domain.promo_alloc import LossEventFlags
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import DeskVerdict, EvaluationTrigger
from trader_domain.promo_gate import e_bh
from trader_domain.promo_pin import DemotionPin, PolicyValue
from trader_domain.promo_stage import LiveSubState, MoveFacts, Stage, upward_move

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    writer = WriterThread(
        core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        ManualClock(10_000),
    )
    try:
        yield writer
    finally:
        writer.close()


def _deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + _WAIT_NS


def _start() -> ObserveStartInput:
    return ObserveStartInput(
        version_id="strategy@v1.0#01234567",
        niche_id="niche:one",
        policy_ref="policy:requested",
        recorded_ns=10_000,
        family_id=None,
        candidate_ids=("strategy@v1.0#01234567",),
        registration_ref=None,
        readiness_ref=None,
        sources=(),
    )


def _counts(owner: WriterThread) -> tuple[int, ...]:
    row = owner.call(
        lambda writer: writer.query(
            "SELECT (SELECT COUNT(*) FROM promotion_record),"
            "(SELECT COUNT(*) FROM promotion_state),"
            "(SELECT COUNT(*) FROM promotion_niche),"
            "(SELECT COUNT(*) FROM stage_history),"
            "(SELECT COUNT(*) FROM evidence_snapshot)"
        )[0],
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    counts = []
    for value in row:
        assert type(value) is int
        counts.append(value)
    return tuple(counts)


async def _case_test_cold_observe_missing_owners_is_durable_without_an_invented_state(
    tmp_path: Path,
) -> None:
    settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    clock = ManualClock(10_000)
    owner = WriterThread(settings, clock)
    request = _start()
    try:
        repository = PromotionRepository(owner)
        desk = CorePromotionDesk(repository, UnwiredPromotionOwners())
        result = await desk.start_observe(
            request,
            operation_id="cold:one",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=_deadline(owner),
        )
        assert isinstance(result, CoreUninitializedPromotionResult)
        assert result.kind == "CORE_UNINITIALIZED_HOLD_V2"
        assert result.revision == result.niche_revision == 0
        assert result.reason == "PROMOTION_OWNERS_UNAVAILABLE"
        assert result.missing_owners == (
            "EFFECTIVE_POLICY_OWNER",
            "FORWARD_FAMILY_OWNER",
            "OBSERVE_READINESS_OWNER",
            "STRATEGY_REGISTRY_OWNER",
        )
        assert result.context.kind == "CORE_CONTEXT_V2"
        assert result.context.current_owners == ()
        assert result.context.allocation is None
        assert result.context.missing_owners == (
            "EFFECTIVE_POLICY_OWNER",
            "FORWARD_FAMILY_OWNER",
            "FRESH_P6_RISK_OWNER",
            "HUMAN_PROMOTION_APPROVAL_OWNER",
            "LIVE_AUTHORITY_OWNER",
            "OBSERVE_EVIDENCE_OWNER",
            "OBSERVE_READINESS_OWNER",
            "PROBATION_OUTCOMES_OWNER",
            "SHADOW_EVIDENCE_OWNER",
            "STRATEGY_REGISTRY_OWNER",
        )
        assert _counts(owner) == (1, 0, 0, 0, 0)
        assert (
            await repository.stage_assignment(
                request.version_id, request.niche_id, deadline_ns=_deadline(owner)
            )
            is None
        )
    finally:
        owner.close()
    reopened = WriterThread(settings, clock)
    try:
        recovered = PromotionRepository(reopened)
        assert await recovered.operation("cold:one", deadline_ns=_deadline(reopened)) == result
        replay = await CorePromotionDesk(recovered, UnwiredPromotionOwners()).start_observe(
            request,
            operation_id="cold:one",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=_deadline(reopened),
        )
        assert replay == result
        assert _counts(reopened) == (1, 0, 0, 0, 0)
        assert (
            reopened.call(
                lambda writer: AuditLog(writer, clock).verify().sequence,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == result.audit_sequence
        )
    finally:
        reopened.close()


def test_cold_observe_missing_owners_is_durable_without_an_invented_state(
    tmp_path: Path,
) -> None:
    run_case(_case_test_cold_observe_missing_owners_is_durable_without_an_invented_state(tmp_path))


def _audit_document(owner: WriterThread, reference: SourceReference) -> SourceDocument:
    rows = owner.call(
        lambda writer: writer.query(
            "SELECT action,actor,payload_json FROM audit_log WHERE seq=?",
            (reference.audit_sequence,),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    action, actor, payload = rows[0]
    assert type(action) is str
    assert type(actor) is str
    assert type(payload) is str
    return SourceDocument(reference=reference, action=action, actor=actor, payload_json=payload)


def _family_data(owner: WriterThread) -> SourceReference:
    return _owner_data(owner, SourceKind.FAMILY, "family:unqualified").reference


def _owner_data(owner: WriterThread, kind: SourceKind, artifact_id: str) -> SourceDocument:
    payload = {"unqualified_test_data": "missing original owner", "artifact_id": artifact_id}
    record = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNQUALIFIED_OWNER_DATA", payload, AuditContext("SYSTEM", "negative.desk.control")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    reference = SourceReference(
        kind=kind,
        artifact_id=artifact_id,
        audit_sequence=record.sequence,
        payload_sha256=canonical_sha256(payload),
    )
    return _audit_document(owner, reference)


def _no_evaluate(*_args: object, **_kwargs: object) -> None:
    pytest.fail("CoreDesk must consume original verdicts without running a gate evaluator")


async def _case_test_actual_unknown_publications_do_not_supply_missing_owner_authority(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, source_kind: SourceKind
) -> None:
    if source_kind is SourceKind.LAB_GATE:
        stored, _context = _publish(owner, missing=True)
        assert stored.document.status.value == "UNKNOWN"
        digest = owner.call(
            lambda writer: writer.query(
                "SELECT payload_hash FROM audit_log WHERE seq=?", (stored.audit.sequence,)
            )[0][0],
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert type(digest) is str
        reference = SourceReference(
            kind=SourceKind.LAB_GATE,
            artifact_id=stored.document.artifact_id,
            audit_sequence=stored.audit.sequence,
            payload_sha256=digest,
        )
        version, gate = "strategy@v1.0#01234567", Gate.LAB_TO_PAPER
    else:
        receipt = await publisher(Reader(), owner).publish(
            paper_publication(), deadline_ns=_deadline(owner)
        )
        reference = SourceReference(
            kind=SourceKind.PAPER_GATE,
            artifact_id=receipt.artifact_id,
            audit_sequence=receipt.audit_sequence,
            payload_sha256=receipt.payload_sha256,
        )
        original = PaperGateArtifact.from_bytes(
            _audit_document(owner, reference).payload_json.encode("ascii")
        )
        assert original.status.value == "UNKNOWN"
        version, gate = "brk_vol@v1.2#9f3a1c22", Gate.PAPER_TO_SHADOW
    family = _family_data(owner)
    request = PromotionInput(
        version_id=version,
        niche_id="niche:one",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=gate,
        policy_ref="policy:one",
        recorded_ns=10_000,
        family_id="family:unqualified",
        candidate_ids=(version,),
        sources=(family, reference),
    )
    monkeypatch.setattr(lab_gate, "evaluate", _no_evaluate)
    monkeypatch.setattr(paper_gate, "evaluate_paper_gate", _no_evaluate)
    repository = PromotionRepository(owner)
    result = await CorePromotionDesk(repository, UnwiredPromotionOwners()).evaluate(
        request,
        operation_id="unknown:one",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=_deadline(owner),
    )
    assert isinstance(result, CoreUninitializedPromotionResult)
    assert result.reason == "PROMOTION_OWNERS_UNAVAILABLE"
    assert _counts(owner) == (1, 0, 0, 0, 0)
    assert (
        await repository.stage_assignment(version, "niche:one", deadline_ns=_deadline(owner))
        is None
    )


@pytest.mark.parametrize("source_kind", [SourceKind.LAB_GATE, SourceKind.PAPER_GATE])
def test_actual_unknown_publications_do_not_supply_missing_owner_authority(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, source_kind: SourceKind
) -> None:
    run_case(
        _case_test_actual_unknown_publications_do_not_supply_missing_owner_authority(
            owner, monkeypatch, source_kind
        )
    )


def _allocation_policy() -> AllocationPolicy:
    return AllocationPolicy(
        controlled_live_cap=Decimal(1),
        full_live_cap=Decimal(1),
        champion_share=Decimal("0.7"),
        max_concurrent_challengers=3,
    )


def _paper_state() -> PromotionState:
    return PromotionState(
        version_id="strategy@v1.0#01234567",
        niche_id="niche:one",
        stage=Stage.PAPER,
        stage_entered_ns=1_000,
        policy_ref="policy:already-applied",
        allocation_applied=Decimal(1),
        alloc_policy_in_force=_allocation_policy(),
        persistence_count=3,
        previous_counted_ns=8_000,
    )


def _evaluation(owner: WriterThread, snapshot: PromotionSnapshot) -> _Evaluation:
    desk = CorePromotionDesk(PromotionRepository(owner), UnwiredPromotionOwners())
    request = _start()
    facts = owner.call(
        lambda writer: desk.owners.read(
            writer, snapshot, request, (), operation_id="data:only", deadline_ns=_deadline(owner)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    return _Evaluation(
        request, snapshot, (), facts, 10_000, _Operation(desk, "data:only", _deadline(owner))
    )


def _policy_data(
    evaluation: _Evaluation, values: Mapping[str, PolicyValue], *, min_n_floor: int | None
) -> desk_module._Policy:
    entries = tuple(PolicyEntry.of(key, values[key]) for key in sorted(values))
    source = EffectivePolicy(
        OwnerReceipt(
            SourceReference(
                kind=SourceKind.POLICY,
                artifact_id=evaluation.request.policy_ref,
                audit_sequence=1,
                payload_sha256="1" * 64,
            ),
            1_000,
        ),
        evaluation.request.policy_ref,
        entries,
        entries,
        evaluation.request.policy_ref,
        "1" * 64,
        None,
        min_n_floor=min_n_floor,
    )
    return CorePromotionDesk._policy(evaluation, source)


def test_missing_owners_preserve_original_policy_allocation_and_reset_only_persistence(
    owner: WriterThread,
) -> None:
    state = _paper_state()
    niche = PromotionNiche(niche_id="niche:one", challenger_ids=(state.version_id,))
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=1,
            niche_revision=1,
            state=state,
            niche=niche,
        ),
    )
    result = evaluation.operation.desk._hold(
        evaluation, "PROMOTION_OWNERS_UNAVAILABLE", ("EFFECTIVE_POLICY_OWNER",)
    )
    assert isinstance(result, PromotionDecision)
    assert result.record.verdict.value == "HOLD"
    assert result.record.policy_ref == "policy:requested"
    assert result.state == state.model_copy(update={"persistence_count": 0})
    assert result.state.policy_ref == "policy:already-applied"
    assert result.state.allocation_applied == Decimal(1)
    assert result.state.previous_counted_ns == 8_000
    assert result.niche == niche
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_sequential_stage_windows_keep_conventions_without_claiming_a_twin_pass() -> None:
    observe = ComparisonBasis(
        1_000,
        2_000,
        "cost:one",
        "fill:one",
        "calibration:one",
        "samples:one",
        "UTC",
        "net-R",
        None,
    )
    paper = replace(observe, from_utc_ns=3_000, through_utc_ns=4_000)
    shadow = replace(observe, from_utc_ns=5_000, through_utc_ns=6_000)
    assert observe != paper
    assert paper != shadow
    assert _conventions(observe) == _conventions(paper) == _conventions(shadow)
    assert _conventions(replace(shadow, cost_model_version="cost:other")) != _conventions(paper)
    # Pair equality remains stage-local; an older PAPER window is not a SHADOW twin.
    assert paper != shadow
    assert replace(paper, from_utc_ns=5_000, through_utc_ns=6_000) == shadow


def test_champion_replacement_pins_active_values_with_incumbent_pins_only(
    owner: WriterThread,
) -> None:
    # Controlled pin DATA, no Core positive admission or actual-owner claim.
    candidate = _paper_state()
    candidate_pin = PolicyPin.of(
        DemotionPin(
            "policy:candidate",
            {"promo.cooldown_s.after_demotion": Decimal(100)},
            1_000,
            200_000_000_000,
        )
    )
    candidate = candidate.model_copy(update={"pins": (candidate_pin,), "last_demotion_ns": 1_000})
    incumbent_pin = PolicyPin.of(
        DemotionPin(
            "policy:incumbent",
            {
                "promo.cooldown_s.after_demotion": Decimal(30),
                "promo.min_dwell_s.SHADOW": Decimal(15),
            },
            1_000,
            200_000_000_000,
        )
    )
    champion = candidate.model_copy(
        update={
            "version_id": "champion@v1.0#89abcdef",
            "stage": Stage.CONTROLLED_LIVE,
            "sub_state": LiveSubState.ACTIVE,
            "pins": (incumbent_pin,),
        }
    )
    niche = PromotionNiche(
        niche_id="niche:one",
        champion_id=champion.version_id,
        challenger_ids=(candidate.version_id,),
    )
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=1,
            niche_revision=1,
            state=candidate,
            niche=niche,
            participants=(
                PromotionParticipantSnapshot(
                    version_id=champion.version_id, revision=2, state=champion
                ),
            ),
        ),
    )
    active = {
        **POLICY,
        "promo.cooldown_s.after_demotion": Decimal(20),
        "promo.min_dwell_s.SHADOW": Decimal(10),
    }
    entries = tuple(PolicyEntry.of(key, active[key]) for key in sorted(active))
    source = EffectivePolicy(
        OwnerReceipt(
            SourceReference(
                kind=SourceKind.POLICY,
                artifact_id="policy:active",
                audit_sequence=1,
                payload_sha256="b" * 64,
            ),
            1_000,
        ),
        "policy:active",
        entries,
        entries,
        "policy:active",
        "b" * 64,
        None,
        min_n_floor=30,
    )
    effective = CorePromotionDesk._policy(evaluation, source)
    assert effective.effective.values["promo.cooldown_s.after_demotion"] == Decimal(100)
    evaluation = replace(evaluation, policy=effective)
    demoted = CorePromotionDesk._demoted_champion(evaluation, champion)
    assert demoted is not None
    assert demoted.stage.value == "SHADOW"
    assert demoted.last_demotion_ns == 10_000
    assert demoted.pins[:-1] == (incumbent_pin,)
    pin = demoted.pins[-1].native()
    assert pin.policy_ref == "policy:active"
    assert pin.values["promo.cooldown_s.after_demotion"] == Decimal(30)
    assert pin.values["promo.min_dwell_s.SHADOW"] == Decimal(15)
    assert pin.horizon_ns == 30_000_010_000
    assert _counts(owner) == (0, 0, 0, 0, 0)


async def _case_test_original_ebh_receives_every_registered_failed_report_without_winner_filtering(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Actual P13 FULL reports; the controlled registry/family DATA grants no admission.
    versions = ("brk_vol@v1.2#9f3a1c22", "brk_vol@v1.3#9f3a1c22")
    documents: list[SourceDocument] = []
    members: list[ForwardMember] = []
    for index, version in enumerate(versions):
        runtime = publisher(Reader(), owner)
        base = paper_publication()
        bindings = base.bindings.model_copy(update={"version_id": version})
        base = replace(base, artifact_id=f"paper:failed:{index}", bindings=bindings)
        measured = report_measurements(
            replace(report_facts(), e_value=Decimal(0)), bindings, runtime.build(base).sources
        )
        receipt = await runtime.publish(
            replace(base, measurements=measured), deadline_ns=_deadline(owner)
        )
        reference = SourceReference(
            kind=SourceKind.PAPER_GATE,
            artifact_id=receipt.artifact_id,
            audit_sequence=receipt.audit_sequence,
            payload_sha256=receipt.payload_sha256,
        )
        source = _audit_document(owner, reference)
        assert (
            PaperGateArtifact.from_bytes(source.payload_json.encode("ascii")).status.value == "FAIL"
        )
        registration = _owner_data(owner, SourceKind.STRATEGY, version)
        documents.extend((source, registration))
        registry = RegisteredStrategy(
            OwnerReceipt(registration.reference, 1_000),
            version,
            "niche:one",
            "lineage:one",
            "2" * 64,
            Stage.LAB,
            1_000,
            None,
            None,
            None,
            reference,
        )
        members.append(ForwardMember(registry, reference))
    family_source = _owner_data(owner, SourceKind.FAMILY, "family:unqualified")
    documents.append(family_source)
    request = PromotionInput(
        version_id=versions[0],
        niche_id="niche:one",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.PAPER_TO_SHADOW,
        policy_ref="policy:one",
        recorded_ns=10_000,
        family_id="family:unqualified",
        candidate_ids=versions,
        sources=tuple(item.reference for item in documents),
    )
    state = _paper_state().model_copy(update={"version_id": versions[0]})
    other = state.model_copy(update={"version_id": versions[1]})
    niche = PromotionNiche(niche_id="niche:one", challenger_ids=versions)
    evaluation = replace(
        _evaluation(
            owner,
            PromotionSnapshot(
                revision=1,
                niche_revision=1,
                state=state,
                niche=niche,
                participants=(
                    PromotionParticipantSnapshot(version_id=versions[1], revision=1, state=other),
                ),
            ),
        ),
        request=request,
        sources=tuple(documents),
    )
    values = POLICY
    entries = tuple(PolicyEntry.of(key, values[key]) for key in sorted(values))
    policy = CorePromotionDesk._policy(
        evaluation,
        EffectivePolicy(
            OwnerReceipt(
                SourceReference(
                    kind=SourceKind.POLICY,
                    artifact_id="policy:one",
                    audit_sequence=1,
                    payload_sha256="1" * 64,
                ),
                1_000,
            ),
            "policy:one",
            entries,
            entries,
            "policy:one",
            "1" * 64,
            None,
            min_n_floor=500,
        ),
    )
    family = ForwardFamily(
        OwnerReceipt(family_source.reference, 1_000),
        "family:unqualified",
        "niche:one",
        None,
        tuple(members),
    )
    observed: list[dict[str, Decimal]] = []

    def select(values: Mapping[str, Decimal], alpha: Decimal, cap: int) -> frozenset[str]:
        observed.append(dict(values))
        return e_bh(values, alpha, cap)

    monkeypatch.setattr(desk_module, "e_bh", select)
    monkeypatch.setattr(paper_gate, "evaluate_paper_gate", _no_evaluate)
    candidate, selected = CorePromotionDesk._cohort(evaluation, policy, family)
    assert candidate is not None
    assert candidate.status.value == "FAIL"
    assert selected == frozenset()
    assert observed == [{"brk_vol@v1.2#9f3a1c22": Decimal(0), "brk_vol@v1.3#9f3a1c22": Decimal(0)}]
    absent_report = replace(family, members=(members[0], replace(members[1], paper_reference=None)))
    candidate, selected = CorePromotionDesk._cohort(evaluation, policy, absent_report)
    assert candidate is None
    assert selected == frozenset()
    assert tuple(member.strategy.version_id for member in absent_report.members) == versions
    assert observed == [{"brk_vol@v1.2#9f3a1c22": Decimal(0), "brk_vol@v1.3#9f3a1c22": Decimal(0)}]
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_original_ebh_receives_every_registered_failed_report_without_winner_filtering(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_original_ebh_receives_every_registered_failed_report_without_winner_filtering(
            owner, monkeypatch
        )
    )


@pytest.mark.parametrize(
    ("candidate", "expected"), [(Decimal("0.2"), Decimal("0.2")), (Decimal("0.7"), None)]
)
def test_asymmetric_champion_weight_never_becomes_the_challenger_share(
    owner: WriterThread, candidate: Decimal, expected: Decimal | None
) -> None:
    # Controlled DATA only: this private boundary supplies no original owner/admission.
    state = _paper_state()
    champion = state.model_copy(
        update={
            "version_id": "champion@v1.0#89abcdef",
            "stage": Stage.CONTROLLED_LIVE,
            "sub_state": LiveSubState.ACTIVE,
            "allocation_applied": Decimal(1),
        }
    )
    niche = PromotionNiche(
        niche_id="niche:one", champion_id=champion.version_id, challenger_ids=(state.version_id,)
    )
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=1,
            niche_revision=1,
            state=state,
            niche=niche,
            participants=(
                PromotionParticipantSnapshot(
                    version_id=champion.version_id, revision=1, state=champion
                ),
            ),
        ),
    )
    evaluation = replace(
        evaluation,
        policy=_policy_data(
            evaluation,
            {
                **POLICY,
                "promo.alloc.CONTROLLED_LIVE.cap_fraction": Decimal(1),
                "promo.alloc.FULL_LIVE.cap_fraction": Decimal(1),
                "promo.handover.champion_share": Decimal("0.7"),
            },
            min_n_floor=30,
        ),
    )
    receipt = CurrentOwnerReceipt(
        CoreAuditOwnerSource(
            reference=SourceReference(
                kind=SourceKind.RISK,
                artifact_id="data:unqualified",
                audit_sequence=1,
                payload_sha256="a" * 64,
            )
        ),
        10_000,
        evaluation.operation.deadline_ns,
        "UNKNOWN",
        None,
        original_projection_json="{}",
        original_projection_sha256="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
    )
    plan = LiveAllocationPlan(
        "ENTER_PROBATION",
        state.version_id,
        "niche:one",
        "policy:requested",
        champion.version_id,
        "data:unqualified-rung",
        candidate,
        Decimal("0.7"),
    )
    risk = RiskOwnerFacts(
        receipt,
        "niche:one",
        ReadinessStatus.UNKNOWN,
        LossEventFlags(
            daily_latch=False,
            weekly_latch=False,
            breach_grace=False,
            breach_action=False,
            loss_state=False,
            warn_zone=False,
        ),
        Decimal(1),
        Decimal(1),
        (),
        plan,
    )
    result = CorePromotionDesk._live_allocation(
        evaluation, niche, risk, Decimal(1), completing=False
    )
    if expected is None:
        assert result is None  # .7 + .7 exceeds the original aggregate bound.
    else:
        assert result is not None
        share, changes = result
        assert share == expected  # Preserve the supplied .2; never invent a .3 complement.
        assert len(changes) == 1
        assert changes[0].state.allocation_applied == Decimal("0.7")
        assert changes[0].state.stage.value == "CONTROLLED_LIVE"
        assert changes[0].state.sub_state is LiveSubState.ACTIVE
    assert (
        CorePromotionDesk._live_allocation(
            evaluation, niche, replace(risk, allocation=None), Decimal(1), completing=False
        )
        is None
    )
    assert _counts(owner) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize(("count", "eligible"), [(Decimal(80), False), (Decimal(500), True)])
def test_native_paper_pass_still_requires_the_current_independent_floor(
    owner: WriterThread, count: Decimal, eligible: bool
) -> None:
    # Original producer DATA/evaluator, no mocked PASS and no production admission.
    artifact = native_artifact(replace(report_facts(), n_eff=count))
    assert artifact.status.value == "PASS"
    assert artifact.facts is not None
    assert artifact.facts.n_eff == count
    evaluation = _evaluation(
        owner, PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)
    )
    policy = _policy_data(
        evaluation,
        POLICY,
        min_n_floor=500,
    )
    assert _sample_passes(artifact.facts.n_eff, policy) is eligible
    assert _sample_passes(None, policy) is False
    assert _counts(owner) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("floor", [True, 0, -1, Decimal(500)])
def test_independent_floor_requires_the_actual_positive_integer(
    owner: WriterThread, floor: PolicyValue
) -> None:
    evaluation = _evaluation(
        owner, PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)
    )
    with pytest.raises(CoreDeskSourceError, match=r"SYS\.POLICY_INCOMPLETE"):
        _policy_data(
            evaluation,
            POLICY,
            min_n_floor=cast("int", floor),
        )
    with pytest.raises(CoreDeskSourceError, match=r"SYS\.POLICY_INCOMPLETE"):
        _policy_data(
            evaluation,
            POLICY,
            min_n_floor=None,
        )


def test_live_challenger_cap_uses_actual_admitted_participants_outside_nomination_family(
    owner: WriterThread,
) -> None:
    candidate = _paper_state().model_copy(update={"stage": Stage.SHADOW})
    versions = ("challenger_a@v1.0#12345678", "challenger_b@v1.0#23456789")
    participants = tuple(
        PromotionParticipantSnapshot(
            version_id=version,
            revision=1,
            state=candidate.model_copy(
                update={
                    "version_id": version,
                    "stage": Stage.CONTROLLED_LIVE,
                    "sub_state": LiveSubState.PROBATION,
                    "allocation_applied": Decimal("0.01"),
                }
            ),
        )
        for version in versions
    )
    niche = PromotionNiche(
        niche_id="niche:one", challenger_ids=tuple(sorted((candidate.version_id, *versions)))
    )
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=1,
            niche_revision=1,
            state=candidate,
            niche=niche,
            participants=participants,
        ),
    )
    # Nomination has only one member, while two already admitted challengers occupy the cap.
    assert evaluation.request.candidate_ids == ("strategy@v1.0#01234567",)
    policy = _policy_data(
        evaluation,
        {**POLICY, "promo.max_concurrent_challengers": 2},
        min_n_floor=30,
    )
    assert CorePromotionDesk._challenger_room(evaluation, niche, policy) is False
    available = replace(
        evaluation,
        snapshot=evaluation.snapshot.model_copy(update={"participants": participants[:1]}),
    )
    assert CorePromotionDesk._challenger_room(available, niche, policy) is True
    unknown = replace(
        evaluation,
        snapshot=evaluation.snapshot.model_copy(
            update={
                "participants": (
                    PromotionParticipantSnapshot(version_id=versions[0], revision=0, state=None),
                )
            }
        ),
    )
    assert CorePromotionDesk._challenger_room(unknown, niche, policy) is False
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_incumbent_current_tighten_bounds_actual_handover_plan_immediately(
    owner: WriterThread,
) -> None:
    old_policy = _allocation_policy().model_copy(update={"controlled_live_cap": Decimal("0.10")})
    old = _paper_state().model_copy(
        update={
            "version_id": "champion@v1.0#89abcdef",
            "stage": Stage.CONTROLLED_LIVE,
            "sub_state": LiveSubState.ACTIVE,
            "allocation_applied": Decimal("0.10"),
            "alloc_policy_in_force": old_policy,
        }
    )
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=0,
            niche_revision=0,
            state=None,
            niche=None,
        ),
    )
    active = {
        **POLICY,
        "promo.alloc.CONTROLLED_LIVE.cap_fraction": Decimal("0.02"),
        "promo.alloc.FULL_LIVE.cap_fraction": Decimal(1),
        "promo.handover.champion_share": Decimal("0.7"),
    }
    evaluation = replace(
        evaluation,
        policy=_policy_data(
            evaluation,
            active,
            min_n_floor=30,
        ),
    )
    receipt = CurrentOwnerReceipt(
        CoreAuditOwnerSource(
            reference=SourceReference(
                kind=SourceKind.RISK,
                artifact_id="data:unqualified",
                audit_sequence=1,
                payload_sha256="a" * 64,
            )
        ),
        10_000,
        evaluation.operation.deadline_ns,
        "UNKNOWN",
        None,
        original_projection_json="{}",
        original_projection_sha256="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
    )
    risk = RiskOwnerFacts(
        receipt,
        "niche:one",
        ReadinessStatus.UNKNOWN,
        LossEventFlags(
            daily_latch=False,
            weekly_latch=False,
            breach_grace=False,
            breach_action=False,
            loss_state=False,
            warn_zone=False,
        ),
        Decimal(1),
        Decimal(1),
        (),
        None,
    )
    assert CorePromotionDesk._handover_champion(evaluation, old, risk, Decimal("0.05")) is None
    tightened = CorePromotionDesk._handover_champion(evaluation, old, risk, Decimal("0.014"))
    assert tightened is not None
    assert tightened.allocation_applied == Decimal("0.014")
    assert tightened.alloc_policy_in_force is not None
    assert tightened.alloc_policy_in_force.controlled_live_cap == Decimal("0.02")
    assert tightened.stage.value == "CONTROLLED_LIVE"
    assert _counts(owner) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize(
    ("count", "reason", "first_live_calls"),
    [
        (Decimal(80), "INDEPENDENT_SAMPLE_FLOOR_NOT_MET", 0),
        (Decimal(500), "FIRST_LIVE_EVIDENCE_UNKNOWN", 1),
    ],
)
def test_completion_consumes_original_paper_cohort_then_stops_before_activation(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    count: Decimal,
    reason: str,
    first_live_calls: int,
) -> None:
    # Controlled original codec DATA, explicitly no actual publication/owner authority.
    # No current owner returns PASS: the matching-floor case reaches actual first-live
    # MissingOwner and must HOLD there. Both paths prohibit allocation/activation.
    artifact = _with_sources(
        native_artifact(replace(report_facts(), n_eff=count)), _included_sources()
    )
    assert artifact.status.value == "PASS"
    source = paper_codec_document(artifact)
    version = "brk_vol@v1.2#9f3a1c22"
    registration = _owner_data(owner, SourceKind.STRATEGY, version)
    family_source = _owner_data(owner, SourceKind.FAMILY, "family:unqualified")
    registry = RegisteredStrategy(
        OwnerReceipt(registration.reference, 1_000),
        version,
        "niche:one",
        "lineage:one",
        "2" * 64,
        Stage.LAB,
        1_000,
        None,
        None,
        None,
        source.reference,
    )
    family = ForwardFamily(
        OwnerReceipt(family_source.reference, 1_000),
        "family:unqualified",
        "niche:one",
        None,
        (ForwardMember(registry, source.reference),),
    )
    state = _paper_state().model_copy(
        update={
            "version_id": version,
            "stage": Stage.CONTROLLED_LIVE,
            "sub_state": LiveSubState.PROBATION,
            "allocation_applied": Decimal("0.01"),
        }
    )
    niche = PromotionNiche(niche_id="niche:one", challenger_ids=(version,))
    request = PromotionInput(
        version_id=version,
        niche_id="niche:one",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.CONTROLLED_LIVE_TO_FULL_LIVE,
        policy_ref="policy:one",
        recorded_ns=10_000,
        family_id="family:unqualified",
        candidate_ids=(version,),
        sources=(registration.reference, family_source.reference, source.reference),
    )
    evaluation = _evaluation(
        owner, PromotionSnapshot(revision=1, niche_revision=1, state=state, niche=niche)
    )
    evaluation = replace(
        evaluation,
        request=request,
        sources=(registration, family_source, source),
        owners=replace(evaluation.owners, registry=registry, family=family),
    )
    policy = _policy_data(evaluation, POLICY, min_n_floor=500)
    evaluation = replace(evaluation, policy=policy)
    desk = evaluation.operation.desk
    selected_inputs: list[dict[str, Decimal]] = []
    first_live_inputs: list[Decimal | None] = []
    actual_first_live = desk._first_live

    def select(values: Mapping[str, Decimal], alpha: Decimal, cap: int) -> frozenset[str]:
        selected_inputs.append(dict(values))
        return e_bh(values, alpha, cap)

    def first_live(
        current: _Evaluation, effective: desk_module._Policy, paper: PaperGateSource
    ) -> bool:
        assert paper.artifact.facts is not None
        first_live_inputs.append(paper.artifact.facts.n_eff)
        return actual_first_live(current, effective, paper)

    def no_activation(*_args: object) -> None:
        pytest.fail("completion must stop before ACTIVE or live loss/allocation changes")

    monkeypatch.setattr(desk_module, "e_bh", select)
    monkeypatch.setattr(desk, "_first_live", first_live)
    monkeypatch.setattr(desk, "_activate", no_activation)
    monkeypatch.setattr(paper_gate, "evaluate_paper_gate", _no_evaluate)
    # No risk DATA is fabricated to get here: the completion evidence gate precedes
    # any downstream current-owner/risk consumption and must return first.
    unavailable_risk = cast("RiskOwnerFacts", None)
    decision = desk._probation(evaluation, state, niche, policy, unavailable_risk)
    assert isinstance(decision, PromotionDecision)
    assert decision.record.reason == reason
    assert decision.record.verdict.value == "HOLD"
    assert decision.state.sub_state is LiveSubState.PROBATION
    assert decision.state.allocation_applied == Decimal("0.01")
    assert decision.niche == niche
    assert selected_inputs == [{"brk_vol@v1.2#9f3a1c22": Decimal(20)}]
    assert len(first_live_inputs) == first_live_calls
    assert _counts(owner) == (0, 0, 0, 0, 0)


async def _bootstrap_component(
    owner: WriterThread,
    *,
    values: Mapping[str, PolicyValue] = POLICY,
) -> tuple[_Evaluation, RegisteredStrategy, ForwardFamily, desk_module._Policy]:
    # Actual original P14 publication/registrar. Family/policy are component DATA;
    # The helper executes no stage effect or financial/HUMAN admission.
    rule, manifest = _rule(), genesis()
    definition = _definition(rule)
    publish_rule_set(owner, manifest, (rule,))
    receipt = await StrategyRepository(owner, max_definition_bytes=262_144).register(
        definition,
        adapt_set_id=manifest.adapt_set_id,
        parent_strategy_version_id=None,
        deadline_ns=_deadline(owner),
    )
    original = receipt.registration
    digest = owner.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?",
            (original.audit_sequence,),
        )[0][0],
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    registration = _audit_document(
        owner,
        SourceReference(
            kind=SourceKind.STRATEGY,
            artifact_id=original.strategy_version_id,
            audit_sequence=original.audit_sequence,
            payload_sha256=digest,
        ),
    )
    policy_document = _owner_data(owner, SourceKind.POLICY, "policy:one")
    family_document = _owner_data(owner, SourceKind.FAMILY, "family:unqualified")
    registry = RegisteredStrategy(
        OwnerReceipt(registration.reference, original.registered_utc_ns),
        original.strategy_version_id,
        "niche:one",
        definition.lineage_id,
        original.content_sha256,
        Stage.LAB,
        original.registered_utc_ns,
        None,
        None,
        None,
        None,
    )
    family = ForwardFamily(
        OwnerReceipt(family_document.reference, 10_000),
        "family:unqualified",
        "niche:one",
        None,
        (ForwardMember(registry, None),),
    )
    request = ObserveStartInput(
        version_id=original.strategy_version_id,
        niche_id="niche:one",
        policy_ref="policy:one",
        recorded_ns=10_000,
        family_id="family:unqualified",
        candidate_ids=(original.strategy_version_id,),
        registration_ref=original.strategy_version_id,
        readiness_ref=None,
        sources=(registration.reference, policy_document.reference, family_document.reference),
    )
    evaluation = replace(
        _evaluation(owner, PromotionSnapshot(revision=0, niche_revision=0, state=None, niche=None)),
        request=request,
        sources=(registration, policy_document, family_document),
    )
    policy_source = replace(
        _policy_data(evaluation, values, min_n_floor=30).source,
        receipt=OwnerReceipt(policy_document.reference, 10_000),
    )
    policy = CorePromotionDesk._policy(evaluation, policy_source)
    evaluation = replace(
        evaluation,
        policy=policy,
        owners=replace(evaluation.owners, registry=registry, family=family, policy=policy_source),
    )
    return evaluation, registry, family, policy


async def _case_test_zero_order_bootstrap_reaches_original_approval_without_financial_risk(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evaluation, registry, family, _policy = await _bootstrap_component(
        owner, values={**POLICY, "promo.require_user_approval": True}
    )

    def no_financial_read(*_args: object) -> bool:
        pytest.fail("zero-order OBSERVE start must not read current financial-risk evidence")

    monkeypatch.setattr(desk_module, "_current", no_financial_read)
    assert isinstance(evaluation.owners.risk, MissingOwner)
    assert family.members[0].paper_reference is None
    result = evaluation.operation.desk._qualified(evaluation, registry, family)
    assert isinstance(result, PromotionDecision)
    assert result.record.reason == "APPROVAL_PENDING"
    assert result.state.stage is Stage.LAB
    assert result.state.allocation_applied is None
    assert result.state.alloc_policy_in_force is None
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_zero_order_bootstrap_reaches_original_approval_without_financial_risk(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_zero_order_bootstrap_reaches_original_approval_without_financial_risk(
            owner, monkeypatch
        )
    )


async def _case_test_live_gate_keeps_financial_owner_mandatory_even_before_missing_paper(
    owner: WriterThread,
) -> None:
    evaluation, registry, family, _policy = await _bootstrap_component(owner)
    start = evaluation.request
    assert isinstance(start, ObserveStartInput)
    request = PromotionInput(
        version_id=start.version_id,
        niche_id=start.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.SHADOW_TO_CONTROLLED_LIVE,
        policy_ref=start.policy_ref,
        recorded_ns=start.recorded_ns,
        family_id="family:unqualified",
        candidate_ids=start.candidate_ids,
        sources=start.sources,
    )
    result = evaluation.operation.desk._qualified(
        replace(evaluation, request=request), registry, family
    )
    assert isinstance(result, CorePromotionUnavailable)
    assert result.reason == "PROMOTION_OWNERS_UNAVAILABLE"
    assert result.missing_owners == ("FRESH_P6_RISK_OWNER",)
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_live_gate_keeps_financial_owner_mandatory_even_before_missing_paper(
    owner: WriterThread,
) -> None:
    run_case(_case_test_live_gate_keeps_financial_owner_mandatory_even_before_missing_paper(owner))


async def _observe_approval_component(
    owner: WriterThread,
    *,
    financial_policy: bool,
) -> tuple[_Evaluation, RegisteredStrategy, ForwardFamily, desk_module._Policy]:
    values = POLICY if financial_policy else _without_financial_policy()
    evaluation, registry, family, policy = await _bootstrap_component(
        owner, values={**values, "promo.require_user_approval": True}
    )
    # Original bootstrap needs no fabricated readiness artifact. This control
    # reaches only the missing HUMAN approval branch with component family DATA.
    assert (policy.allocation is not None) is financial_policy
    return evaluation, registry, family, policy


async def _case_test_observe_component_holds_for_actual_approval_switch_without_human_grant(
    owner: WriterThread,
    financial_policy: bool,
) -> None:
    evaluation, registry, family, policy = await _observe_approval_component(
        owner, financial_policy=financial_policy
    )
    state, niche = CorePromotionDesk._initial(evaluation, registry, policy, family)
    result = evaluation.operation.desk._observe(evaluation, state, niche, policy)
    assert isinstance(result, PromotionDecision)
    assert result.record.reason == "APPROVAL_PENDING"
    assert result.state.stage is Stage.LAB
    assert result.state.allocation_applied is None
    assert result.state.alloc_policy_in_force is None
    assert isinstance(evaluation.owners.approval, MissingOwner)
    assert _counts(owner) == (0, 0, 0, 0, 0)


@pytest.mark.parametrize("financial_policy", [False, True])
def test_observe_component_holds_for_actual_approval_switch_without_human_grant(
    owner: WriterThread,
    financial_policy: bool,
) -> None:
    run_case(
        _case_test_observe_component_holds_for_actual_approval_switch_without_human_grant(
            owner, financial_policy
        )
    )


async def _case_qualified_cold_approval_hold_is_durable_readable_and_original_replay_stays_hold(
    owner: WriterThread,
) -> None:
    evaluation, _registry, _family, _policy = await _observe_approval_component(
        owner, financial_policy=False
    )
    request = evaluation.request
    assert isinstance(request, ObserveStartInput)
    original_request = request

    class OriginalComponentOwners:
        # Controlled original DATA only reaches a negative HUMAN gate. This
        # supplies no actual readiness producer/native approval acceptance.
        def read(
            self,
            writer: WriterConnection,
            snapshot: PromotionSnapshot,
            request: PromotionCommand,
            sources: tuple[SourceDocument, ...],
            *,
            operation_id: str,
            deadline_ns: int,
        ) -> DeskOwnerFacts:
            assert owner.audit_connection_is_owned(writer)
            assert writer.transaction_active
            assert snapshot.state is None
            assert request == original_request
            assert sources == evaluation.sources
            assert operation_id == "observe:approval-hold"
            assert deadline_ns == evaluation.operation.deadline_ns
            return evaluation.owners

    repository = PromotionRepository(owner)
    desk = CorePromotionDesk(repository, OriginalComponentOwners())
    result = await desk.start_observe(
        request,
        operation_id="observe:approval-hold",
        expected_revision=0,
        expected_niche_revision=0,
        deadline_ns=_deadline(owner),
    )
    assert isinstance(result, PromotionResult)
    assert result.decision.record.verdict is DeskVerdict.HOLD
    assert result.decision.record.reason == "APPROVAL_PENDING"
    assert result.decision.state.stage is Stage.LAB
    assert result.decision.state.allocation_applied is None
    assert result.decision.state.alloc_policy_in_force is None
    assert result.revision == result.niche_revision == 1
    ((digest,),) = owner.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (result.audit_sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    before = _counts(owner)
    assessment = await repository.approval_assessment(
        audit_sequence=result.audit_sequence, payload_sha256=digest, deadline_ns=_deadline(owner)
    )
    assert assessment is not None
    assert assessment.request == request
    assert assessment.result == result
    assert assessment.snapshot.state == result.decision.state
    assert (
        await desk.start_observe(
            request,
            operation_id="observe:approval-hold",
            expected_revision=0,
            expected_niche_revision=0,
            deadline_ns=_deadline(owner),
        )
        == result
    )
    assert _counts(owner) == before


def test_qualified_cold_approval_hold_is_durable_readable_and_original_replay_stays_hold(
    owner: WriterThread,
) -> None:
    run_case(
        _case_qualified_cold_approval_hold_is_durable_readable_and_original_replay_stays_hold(owner)
    )


def _without_financial_policy() -> dict[str, PolicyValue]:
    financial = {
        "promo.alloc.CONTROLLED_LIVE.cap_fraction",
        "promo.alloc.FULL_LIVE.cap_fraction",
        "promo.handover.champion_share",
    }
    return {key: value for key, value in POLICY.items() if key not in financial}


@pytest.mark.parametrize("stage", [Stage.LAB, Stage.OBSERVE])
def test_zero_order_state_has_explicit_absent_allocation_and_exact_legacy_bytes(
    stage: Stage,
) -> None:
    historical = _paper_state()
    original = canonical_bytes(historical.model_dump(mode="python"))
    assert PromotionState.from_bytes(original).canonical_bytes() == original
    absent = PromotionState.model_validate(
        {
            **historical.model_dump(mode="python"),
            "stage": stage,
            "allocation_applied": None,
            "alloc_policy_in_force": None,
        }
    )
    assert absent.allocation_applied is None
    assert absent.alloc_policy_in_force is None
    assert PromotionState.from_bytes(absent.canonical_bytes()) == absent


@pytest.mark.parametrize("missing", ["allocation_applied", "alloc_policy_in_force"])
def test_live_state_still_requires_actual_applied_share_and_policy(missing: str) -> None:
    fields = {
        **_paper_state().model_dump(mode="python"),
        "stage": Stage.CONTROLLED_LIVE,
        "sub_state": LiveSubState.PROBATION,
        missing: None,
    }
    with pytest.raises(ValidationError, match="LIVE_ALLOCATION_REQUIRED"):
        PromotionState.model_validate(fields)


async def _case_test_missing_live_caps_no_longer_prevent_original_lab_or_approval_hold(
    owner: WriterThread,
) -> None:
    evaluation, registry, family, policy = await _bootstrap_component(
        owner, values={**_without_financial_policy(), "promo.require_user_approval": True}
    )
    assert policy.allocation is None
    assert policy.native.max_concurrent_challengers == 3
    state, _ = CorePromotionDesk._initial(evaluation, registry, policy, family)
    assert state.stage is Stage.LAB
    assert state.allocation_applied is None
    assert state.alloc_policy_in_force is None
    result = evaluation.operation.desk._qualified(evaluation, registry, family)
    assert isinstance(result, PromotionDecision)
    assert result.record.reason == "APPROVAL_PENDING"
    assert result.state.stage is Stage.LAB
    assert result.state.allocation_applied is None
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_missing_live_caps_no_longer_prevent_original_lab_or_approval_hold(
    owner: WriterThread,
) -> None:
    run_case(_case_test_missing_live_caps_no_longer_prevent_original_lab_or_approval_hold(owner))


def _unqualified_risk(owner: WriterThread, evaluation: _Evaluation) -> RiskOwnerFacts:
    # Actual audit-backed UNKNOWN component DATA, never a financial admission.
    source = _owner_data(owner, SourceKind.RISK, "risk:allocation-component")
    receipt = CurrentOwnerReceipt(
        CoreAuditOwnerSource(reference=source.reference),
        10_000,
        evaluation.operation.deadline_ns,
        "UNKNOWN",
        None,
        original_projection_json="{}",
        original_projection_sha256=canonical_sha256({}),
    )
    return RiskOwnerFacts(
        receipt,
        evaluation.request.niche_id,
        ReadinessStatus.UNKNOWN,
        LossEventFlags(
            daily_latch=False,
            weekly_latch=False,
            breach_grace=False,
            breach_action=False,
            loss_state=False,
            warn_zone=False,
        ),
        Decimal(1),
        Decimal(1),
        (),
        None,
    )


def _placement_evaluation(
    owner: WriterThread, state: PromotionState, niche: PromotionNiche, gate: Gate
) -> _Evaluation:
    family = _family_data(owner)
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=1,
            niche_revision=1,
            state=state,
            niche=niche,
        ),
    )
    return replace(
        evaluation,
        request=PromotionInput(
            version_id=state.version_id,
            niche_id=state.niche_id,
            trigger=EvaluationTrigger.EVAL_INTERVAL,
            gate=gate,
            policy_ref=evaluation.request.policy_ref,
            recorded_ns=10_000,
            family_id=family.artifact_id,
            candidate_ids=(state.version_id,),
            sources=(family,),
        ),
    )


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (Stage.OBSERVE, Stage.PAPER),
        (Stage.PAPER, Stage.SHADOW),
    ],
)
def test_nonfinancial_move_data_keeps_relative_book_one_without_a_live_cap(
    owner: WriterThread,
    current: Stage,
    target: Stage,
) -> None:
    # This tests placement after a move has been supplied; UNKNOWN risk DATA
    # cannot pass the separate public _qualified admission, preserved below.
    state = PromotionState.model_validate(
        {
            **_paper_state().model_dump(mode="python"),
            "stage": current,
            "allocation_applied": None if current is Stage.OBSERVE else Decimal(1),
            "alloc_policy_in_force": None,
        }
    )
    niche = PromotionNiche(niche_id=state.niche_id)
    evaluation = _placement_evaluation(
        owner,
        state,
        niche,
        Gate.OBSERVE_TO_PAPER if target is Stage.PAPER else Gate.PAPER_TO_SHADOW,
    )
    policy = _policy_data(evaluation, _without_financial_policy(), min_n_floor=30)
    evaluation = replace(evaluation, policy=policy)
    move = upward_move(current, target, MoveFacts(live_authorized=False, go_live_approved=False))
    assert move.allowed
    result = evaluation.operation.desk._apply_move(
        evaluation, state, niche, policy, _unqualified_risk(owner, evaluation), move
    )
    assert isinstance(result, PromotionDecision)
    assert result.state.stage is target
    assert result.state.allocation_applied == Decimal(1)
    assert result.state.alloc_policy_in_force is None
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_actual_financial_move_holds_when_current_cap_policy_is_absent(
    owner: WriterThread,
) -> None:
    state = PromotionState.model_validate(
        {
            **_paper_state().model_dump(mode="python"),
            "stage": Stage.SHADOW,
            "alloc_policy_in_force": None,
        }
    )
    niche = PromotionNiche(niche_id=state.niche_id)
    evaluation = _placement_evaluation(owner, state, niche, Gate.SHADOW_TO_CONTROLLED_LIVE)
    policy = _policy_data(evaluation, _without_financial_policy(), min_n_floor=30)
    evaluation = replace(evaluation, policy=policy)
    result = evaluation.operation.desk._admit(
        evaluation,
        state,
        niche,
        policy,
        _unqualified_risk(owner, evaluation),
        Stage.CONTROLLED_LIVE,
    )
    assert isinstance(result, PromotionDecision)
    assert result.record.verdict is DeskVerdict.HOLD
    assert result.record.reason == "SYS.POLICY_INCOMPLETE"
    assert result.state.stage is Stage.SHADOW
    assert result.state.alloc_policy_in_force is None


def test_actual_three_challenger_limit_does_not_depend_on_missing_financial_caps(
    owner: WriterThread,
) -> None:
    candidate = _paper_state().model_copy(update={"stage": Stage.SHADOW})
    versions = tuple(f"challenger_{index}@v1.0#12345678" for index in range(3))
    participants = tuple(
        PromotionParticipantSnapshot(
            version_id=version,
            revision=1,
            state=_paper_state().model_copy(
                update={
                    "version_id": version,
                    "stage": Stage.CONTROLLED_LIVE,
                    "sub_state": LiveSubState.PROBATION,
                    "allocation_applied": Decimal("0.01"),
                }
            ),
        )
        for version in versions
    )
    niche = PromotionNiche(
        niche_id=candidate.niche_id, challenger_ids=tuple(sorted((candidate.version_id, *versions)))
    )
    evaluation = _evaluation(
        owner,
        PromotionSnapshot(
            revision=1,
            niche_revision=1,
            state=candidate,
            niche=niche,
            participants=participants,
        ),
    )
    policy = _policy_data(evaluation, _without_financial_policy(), min_n_floor=30)
    assert policy.allocation is None
    assert policy.native.max_concurrent_challengers == 3
    assert CorePromotionDesk._challenger_room(evaluation, niche, policy) is False
    room = replace(
        evaluation,
        snapshot=evaluation.snapshot.model_copy(
            update={
                "participants": participants[:2],
            }
        ),
    )
    assert CorePromotionDesk._challenger_room(room, niche, policy) is True


async def _case_test_legal_observe_to_paper_route_requires_original_lab_before_observe_evidence(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evaluation, registry, family, policy = await _bootstrap_component(
        owner, values=_without_financial_policy()
    )
    start = evaluation.request
    assert isinstance(start, ObserveStartInput)
    request = PromotionInput(
        version_id=start.version_id,
        niche_id=start.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.OBSERVE_TO_PAPER,
        policy_ref=start.policy_ref,
        recorded_ns=start.recorded_ns,
        family_id=family.family_id,
        candidate_ids=start.candidate_ids,
        sources=start.sources,
    )
    evaluation = replace(evaluation, request=request)
    monkeypatch.setattr(CorePromotionDesk, "_forward", _no_evaluate)
    assert evaluation.operation.desk._evidence_failure(
        evaluation, policy, registry, family, Stage.PAPER
    ) == ("ORIGINAL_LAB_GATE_UNKNOWN", ("LAB_GATE_OWNER",))
    assert _counts(owner) == (0, 0, 0, 0, 0)


def test_legal_observe_to_paper_route_requires_original_lab_before_observe_evidence(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_legal_observe_to_paper_route_requires_original_lab_before_observe_evidence(
            owner, monkeypatch
        )
    )


@pytest.mark.parametrize("failed_trial", [False, True])
def test_legal_observe_to_paper_consumes_original_lab_failure_or_unknown_without_recomputing(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    failed_trial: bool,
) -> None:
    # The controlled worker adds an explicit bad report metric before sealing.
    # Its original job/context/S8 stay unchanged, and the original P12 Core
    # publication—not this consumer—obtains FAIL. A failed trial has no report
    # or seal and correctly remains UNKNOWN instead.
    def leaking_delivery(job: JobSpec) -> TrialDelivery:
        original = component_delivery(job)
        records = tuple(
            ReportRecord.model_validate(
                {
                    **record.model_dump(mode="python"),
                    "metrics": tuple(
                        sorted(
                            (
                                *record.metrics,
                                ReportMetric(name="integrity.leakage_flags", value=Decimal(1)),
                            ),
                            key=lambda item: item.name,
                        )
                    ),
                }
            )
            if isinstance(record, ReportRecord)
            else record
            for record in original.records
        )
        return TrialDelivery(
            job=original.job,
            manifest=original.manifest,
            records=records,
            seal=RunSeal.build(original.job, original.manifest, records),
        )

    with monkeypatch.context() as worker_data:
        worker_data.setattr(lab_source_data, "delivery", leaking_delivery)
        stored, context = _publish(owner, failed=failed_trial)
    expected = "UNKNOWN" if failed_trial else "FAIL"
    assert stored.document.status.value == expected
    ((digest,),) = owner.call(
        lambda writer: writer.query(
            "SELECT payload_hash FROM audit_log WHERE seq=?", (stored.audit.sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(digest) is str
    lab = _audit_document(
        owner,
        SourceReference(
            kind=SourceKind.LAB_GATE,
            artifact_id=stored.document.artifact_id,
            audit_sequence=stored.audit.sequence,
            payload_sha256=digest,
        ),
    )
    state = PromotionState.model_validate(
        {
            **_paper_state().model_dump(mode="python"),
            "stage": Stage.OBSERVE,
            "allocation_applied": None,
            "alloc_policy_in_force": None,
        }
    )
    niche = PromotionNiche(niche_id=state.niche_id)
    evaluation = _placement_evaluation(owner, state, niche, Gate.OBSERVE_TO_PAPER)
    request = PromotionInput.model_validate(
        {
            **evaluation.request.model_dump(mode="python"),
            "policy_ref": "policy:one",
            "sources": (*evaluation.request.sources, lab.reference),
        }
    )
    evaluation = replace(evaluation, request=request, sources=(lab,))
    policy = _policy_data(evaluation, _without_financial_policy(), min_n_floor=30)
    policy = replace(
        policy,
        source=replace(
            policy.source,
            producer_policy_sha256=context.policy_sha256,
        ),
    )
    registry_source = _owner_data(owner, SourceKind.STRATEGY, state.version_id)
    registry = RegisteredStrategy(
        OwnerReceipt(registry_source.reference, 10_000),
        state.version_id,
        state.niche_id,
        "controlled:lineage",
        context.candidate_spec_sha256,
        Stage.LAB,
        10_000,
        None,
        lab.reference,
        context.origin,
        None,
    )
    family = ForwardFamily(
        OwnerReceipt(request.sources[0], 10_000),
        request.family_id,
        state.niche_id,
        None,
        (ForwardMember(registry, None),),
    )
    monkeypatch.setattr(lab_gate, "evaluate", _no_evaluate)
    monkeypatch.setattr(CorePromotionDesk, "_forward", _no_evaluate)
    assert evaluation.operation.desk._evidence_failure(
        evaluation, policy, registry, family, Stage.PAPER
    ) == (f"ORIGINAL_LAB_GATE_{expected}", ("LAB_GATE_PASS",))
    assert _counts(owner) == (0, 0, 0, 0, 0)


async def _case_test_actual_native_publication_opaque_reference_survives_core_codec(
    owner: WriterThread,
    kind: SourceKind,
) -> None:
    opaque = f"native/{kind.value}@brk_vol#9f3a1c22"
    request = paper_publication()
    if kind is SourceKind.PAPER_GATE:
        receipt = await publisher(Reader(), owner).publish(
            replace(request, artifact_id=opaque), deadline_ns=_deadline(owner)
        )
    else:
        # A real original FULL UNKNOWN publication, not an invented SourceTuple
        # or a passed FIRSTLIVE result. Missing original owners remain missing.
        mode = FirstLiveMode.OBSERVE if kind is SourceKind.OBSERVE else FirstLiveMode.SHADOW
        native = FirstLiveEvidencePublisher(owner, None, None, stage_source=None, actor="SYSTEM")
        receipt = await native.publish(
            FirstLivePublication(
                opaque,
                "brk_vol@v1.2#9f3a1c22",
                "niche:one",
                mode,
                request.window,
            ),
            deadline_ns=_deadline(owner),
        )
    source = _audit_document(
        owner,
        SourceReference(
            kind=kind,
            artifact_id=receipt.artifact_id,
            audit_sequence=receipt.audit_sequence,
            payload_sha256=receipt.payload_sha256,
        ),
    )
    if kind is SourceKind.PAPER_GATE:
        paper = PaperGateArtifact.from_bytes(source.payload_json.encode("ascii"))
        assert paper.artifact_id == opaque
    else:
        forward = FirstLiveEvidenceArtifact.from_bytes(source.payload_json.encode("ascii"))
        assert forward.artifact_id == opaque
        assert forward.status is ReadinessStatus.UNKNOWN
    assert SourceDocument.from_bytes(source.canonical_bytes()) == source


@pytest.mark.parametrize("kind", [SourceKind.PAPER_GATE, SourceKind.OBSERVE, SourceKind.SHADOW])
def test_actual_native_publication_opaque_reference_survives_core_codec(
    owner: WriterThread,
    kind: SourceKind,
) -> None:
    run_case(_case_test_actual_native_publication_opaque_reference_survives_core_codec(owner, kind))


@pytest.mark.parametrize(
    "kind",
    [
        kind
        for kind in SourceKind
        if kind not in (SourceKind.PAPER_GATE, SourceKind.OBSERVE, SourceKind.SHADOW)
    ],
)
def test_native_evidence_opaque_reference_does_not_widen_other_source_namespaces(
    kind: SourceKind,
) -> None:
    with pytest.raises(ValidationError):
        SourceReference(
            kind=kind,
            artifact_id="native/artifact@version#opaque",
            audit_sequence=1,
            payload_sha256="a" * 64,
        )
