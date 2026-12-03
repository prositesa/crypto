"""Original Store DATA joins, with no readiness/Risk/HUMAN or gate acceptance claim."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_gate import PROMO
from tests.unit.lab.test_lab_ledger import jobs as lab_jobs
from tests.unit.lab.test_lab_ledger import policy as lab_policy
from tests.unit.lab.test_lab_ledger import registration as lab_registration
from tests.unit.learn import test_adapt as data
from tests.unit.learn.runtime.test_adapt_runtime import genesis
from tests.unit.promo.async_support import run_case
from tests.unit.promo.test_forward_cohort import original_candidates, repository, runtime
from tests.unit.promo.test_promotion_policy import _config
from tests.unit.promo.test_strategy_registration import _definition, _rule
from trader.adapters.paper.first_live import FirstLiveEvidencePublisher, FirstLivePublication
from trader.learn.promote.desk_sources import ForwardFamily, MissingOwner, RegisteredStrategy
from trader.learn.promote.models import (
    ObserveStartInput,
    PromotionInput,
    SourceDocument,
    SourceKind,
    SourceReference,
)
from trader.learn.promote.original_owners import OriginalOwnersError, OriginalPromotionOwners
from trader.learn.promote.policy_source import PolicyMember
from trader.store.audit_db import AuditLog
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.repos.lab_gate import LabGateRepository
from trader.store.repos.learn_adapt import LearnAdaptRepository
from trader.store.repos.promotion import PromotionRepository
from trader.store.repos.promotion_policy import PromotionPolicyRepository
from trader.store.repos.strategy import StrategyRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact, FirstLiveMode
from trader_domain.lab_gate import LabGateLimits, LabPromoValues
from trader_domain.lab_gate_report import LabGateBindings, LabGatePolicySnapshot
from trader_domain.lab_ledger import FailedTrial, Registration
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY, RetuneAxis, retune_grid
from trader_domain.lab_retune_grid_codec import grid_payload
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_spec import ExperimentSpec, RegistrationSource
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import PaperReportWindow
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import EvaluationTrigger
from trader_domain.promotion_family import ForwardCohortMember

if TYPE_CHECKING:
    from trader.learn.promote.desk_sources import DeskOwnerFacts
    from trader.learn.promote.models import PromotionCommand
    from trader.learn.promote.policy_source import StoredPromotionPolicy
    from trader.store.connection import WriterConnection
    from trader.store.repos.lab import LabTrialOrigin
    from trader.store.repos.promotion_family import StoredForwardCohort

__all__ = ["runtime"]
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
BOUND = 262_144


@dataclass(frozen=True)
class OriginalCase:
    request: ObserveStartInput
    documents: tuple[SourceDocument, ...]
    family: StoredForwardCohort
    policy: StoredPromotionPolicy


def adapter(store: ExecutionStoreRuntime) -> OriginalPromotionOwners:
    return OriginalPromotionOwners(
        store.core_writer,
        max_definition_bytes=BOUND,
        max_audit_rows=4096,
        max_origin_records=64,
        max_origin_bytes=BOUND,
    )


def document(
    store: ExecutionStoreRuntime, kind: SourceKind, artifact_id: str, sequence: int
) -> SourceDocument:
    def read(writer: WriterConnection) -> SourceDocument:
        ((action, actor, digest),) = writer.query(
            "SELECT action,actor,payload_hash FROM audit_log WHERE seq=?", (sequence,)
        )
        assert type(action) is type(actor) is type(digest) is str
        payload = AuditLog(writer, store.clock).payload(sequence)
        return SourceDocument(
            reference=SourceReference(
                kind=kind,
                artifact_id=artifact_id,
                audit_sequence=sequence,
                payload_sha256=digest,
            ),
            action=action,
            actor=actor,
            payload_json=canonical_bytes(payload).decode("ascii"),
        )

    return store.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def original_grid(
    store: ExecutionStoreRuntime, *, large: bool
) -> tuple[RegistrationSource, tuple[ForwardCohortMember, ...]]:
    if not large:
        return await original_candidates(store)
    # Original native 4-axis generation yields the approved full81; these are DATA fixtures.
    grid = retune_grid(
        tuple(
            RetuneAxis(name, Decimal(2), Decimal(1), Decimal(1), Decimal(3))
            for name in ("a", "b", "c", "n")
        )
    )
    plan = RetuneStudyPlan(
        lineage_id="lineage",
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=400 * 86_400_000_000_000,
        design=RetuneStudyDesign(),
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    raw = canonical_bytes(
        {"format": "retune-source-v1", "plan": plan.to_payload(), "grid": grid_payload(grid)}
    )
    source = RegistrationSource(
        kind="RETUNE_STUDY",
        ref=plan.study_id,
        document_json=raw.decode("ascii"),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    specs = tuple(
        data.changed(data.spec(), name=name, lo=Decimal(1), hi=Decimal(3), default=Decimal(2))
        for name in ("a", "b", "c")
    )
    rules = tuple(
        data.changed(
            _rule(),
            rule_version_id="rv_" + str(index).zfill(26),
            params=parameters_for_candidate(candidate),
            spec_hash=canonical_sha256(tuple(spec.model_dump() for spec in specs)),
        )
        for index, candidate in enumerate(grid.candidates)
    )
    # Retention keeps every definition as DATA. P14's active challenger roster
    # stays empty rather than exceeding its independent eight-member bound.
    manifest = data.changed(genesis(), challengers=())
    await LearnAdaptRepository(store.core_writer).retain_definition_set(
        manifest, rules, source_ref=source.ref, source_json=raw, deadline_ns=WAIT_NS
    )
    found = []
    native = StrategyRepository(store.core_writer, max_definition_bytes=BOUND)
    for candidate, rule in zip(grid.candidates, rules, strict=True):
        registered = await native.register(
            _definition(rule, param_specs=specs),
            adapt_set_id=manifest.adapt_set_id,
            parent_strategy_version_id=None,
            deadline_ns=WAIT_NS,
        )
        found.append(
            ForwardCohortMember(
                candidate_id=candidate.candidate_id,
                strategy_version_id=registered.registration.strategy_version_id,
            )
        )
    return source, tuple(found)


async def case(
    store: ExecutionStoreRuntime, *, large: bool = False, subset_policy: bool = False
) -> OriginalCase:
    source, members = await original_grid(store, large=large)
    ids = tuple(sorted(member.strategy_version_id for member in members))
    identities = tuple(
        PolicyMember(version_id=version, niche_id="niche-original") for version in ids
    )
    policies = PromotionPolicyRepository(
        store.core_writer, max_definition_bytes=BOUND, max_audit_rows=4096
    )
    policy = await policies.publish(
        members=identities[:1] if subset_policy else identities, deadline_ns=WAIT_NS
    )
    family = await repository(store.core_writer).publish_retune(
        source=source,
        niche_id="niche-original",
        policy_ref=policy.reference.artifact_id,
        champion_version_id=None,
        members=members,
        deadline_ns=WAIT_NS,
    )
    documents = (
        document(store, SourceKind.FAMILY, family.artifact.family_id, family.audit.sequence),
        document(store, SourceKind.POLICY, policy.reference.artifact_id, policy.audit.sequence),
        *(
            document(
                store,
                SourceKind.STRATEGY,
                member.strategy_version_id,
                member.registration_audit_sequence,
            )
            for member in family.artifact.registered_members
        ),
    )
    request = ObserveStartInput(
        version_id=ids[0],
        niche_id="niche-original",
        policy_ref=policy.reference.artifact_id,
        recorded_ns=store.clock.now_utc_ns(),
        family_id=family.artifact.family_id,
        candidate_ids=ids,
        registration_ref=ids[0],
        readiness_ref=None,
        sources=tuple(source.reference for source in documents),
    )
    return OriginalCase(request, documents, family, policy)


def read(
    store: ExecutionStoreRuntime,
    original: OriginalCase,
    *,
    request: PromotionCommand | None = None,
    monkeypatch: pytest.MonkeyPatch | None = None,
) -> DeskOwnerFacts:
    owners, command = adapter(store), original.request if request is None else request
    repository = PromotionRepository(store.core_writer)
    owner = repository.owner
    deadline = store.clock.monotonic_ns() + WAIT_NS

    def admitted(writer: WriterConnection) -> DeskOwnerFacts:
        with writer.transaction():
            snapshot = repository.capture_pending(
                writer, command.version_id, command.niche_id, deadline_ns=deadline
            )
            before = writer.query("SELECT COUNT(*) FROM audit_log")
            if monkeypatch is None:
                facts = owners.read(
                    writer,
                    snapshot,
                    command,
                    original.documents,
                    operation_id="original-owner-read",
                    deadline_ns=deadline,
                )
            else:

                def forbidden(*_args: object, **_kwargs: object) -> None:
                    pytest.fail("original-owner reader opened a nested Writer job")

                with monkeypatch.context() as patch:
                    patch.setattr(WriterThread, "call", forbidden)
                    patch.setattr(WriterThread, "run", forbidden)
                    facts = owners.read(
                        writer,
                        snapshot,
                        command,
                        original.documents,
                        operation_id="original-owner-read",
                        deadline_ns=deadline,
                    )
            assert writer.transaction_active
            assert writer.query("SELECT COUNT(*) FROM audit_log") == before
            return facts

    return owner.call(admitted, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def _case_test_actual_native_registry_cohort_current_policy_join_without_jobs_or_paper_gate(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = await case(runtime)
    facts = read(runtime, original, monkeypatch=monkeypatch)
    assert isinstance(facts.registry, RegisteredStrategy)
    assert isinstance(facts.family, ForwardFamily)
    assert not isinstance(facts.policy, MissingOwner)
    native = await StrategyRepository(runtime.core_writer, max_definition_bytes=BOUND).read(
        original.request.version_id, deadline_ns=WAIT_NS
    )
    assert native is not None
    assert facts.registry.spec_sha256 == native.registration.content_sha256
    assert facts.registry.spec_sha256 != _rule().spec_hash
    assert facts.registry.lineage_ref == "lineage"
    assert (
        tuple(member.strategy.version_id for member in facts.family.members)
        == original.request.candidate_ids
    )
    assert all(member.paper_reference is None for member in facts.family.members)
    assert facts.registry.lab_origin is None
    assert facts.registry.lab_reference is None
    assert facts.policy.producer_policy_sha256 == original.policy.artifact.semantic.policy_sha256
    assert all(
        isinstance(value, MissingOwner)
        for value in (
            facts.readiness,
            facts.observe,
            facts.shadow,
            facts.risk,
            facts.authority,
            facts.approval,
            facts.probation,
        )
    )
    settings, clock = runtime.core_writer.settings, runtime.clock
    runtime.close()
    reopened = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        reopened.open_writer(settings, wait_for_dead_holder=True)
        assert read(reopened, original) == facts
    finally:
        reopened.close()


def test_actual_native_registry_cohort_current_policy_join_without_jobs_or_paper_gate(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_case(
        _case_test_actual_native_registry_cohort_current_policy_join_without_jobs_or_paper_gate(
            runtime, monkeypatch
        )
    )


async def _case_test_native_full81_survives_request_and_owner_projection_without_winner_filter(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime, large=True)
    assert len(original.request.candidate_ids) == RETUNE_GRID_POLICY.max_candidates
    assert len(original.documents) > 32
    facts = read(runtime, original)
    assert isinstance(facts.family, ForwardFamily)
    assert (
        tuple(member.strategy.version_id for member in facts.family.members)
        == original.request.candidate_ids
    )
    assert len(facts.family.members) == len(original.family.artifact.registered_members)
    assert isinstance(facts.risk, MissingOwner)


def test_native_full81_survives_request_and_owner_projection_without_winner_filter(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_native_full81_survives_request_and_owner_projection_without_winner_filter(
            runtime
        )
    )


async def _case_test_missing_original_member_source_is_whole_family_missing_not_smaller_family(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    removed = original.documents[-1]
    documents = original.documents[:-1]
    changed = replace(
        original,
        documents=documents,
        request=ObserveStartInput.model_validate(
            {**dict(original.request), "sources": tuple(item.reference for item in documents)},
            strict=True,
        ),
    )
    assert removed.reference.kind is SourceKind.STRATEGY
    facts = read(runtime, changed)
    assert isinstance(facts.family, MissingOwner)
    assert facts.family.name == "FORWARD_FAMILY_MEMBER_OWNER"


def test_missing_original_member_source_is_whole_family_missing_not_smaller_family(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_missing_original_member_source_is_whole_family_missing_not_smaller_family(
            runtime
        )
    )


async def _case_test_native_subset_policy_cannot_relabel_whole_cohort(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime, subset_policy=True)
    with pytest.raises(OriginalOwnersError, match="POLICY_WHOLE_COHORT_REQUIRED"):
        read(runtime, original)


def test_native_subset_policy_cannot_relabel_whole_cohort(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(_case_test_native_subset_policy_cannot_relabel_whole_cohort(runtime))


async def _case_test_current_settings_change_preserves_actual_registration_but_policy_is_missing(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    _config(runtime, "promo.persistence_windows", '"2"')
    facts = read(runtime, original)
    assert isinstance(facts.registry, RegisteredStrategy)
    assert isinstance(facts.family, ForwardFamily)
    assert isinstance(facts.policy, MissingOwner)
    assert isinstance(facts.readiness, MissingOwner)


def test_current_settings_change_preserves_actual_registration_but_policy_is_missing(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_current_settings_change_preserves_actual_registration_but_policy_is_missing(
            runtime
        )
    )


async def _case_test_original_firstlive_unknown_publisher_remains_unknown_and_has_no_regrade(
    runtime: ExecutionStoreRuntime,
) -> None:
    original = await case(runtime)
    publisher = FirstLiveEvidencePublisher(
        runtime.core_writer, None, None, stage_source=None, actor="SYSTEM"
    )
    receipt = await publisher.publish(
        FirstLivePublication(
            artifact_id="original-owner-observe",
            version_id=original.request.version_id,
            niche_id=original.request.niche_id,
            mode=FirstLiveMode.OBSERVE,
            window=PaperReportWindow(
                window_ref="original-owner-window",
                from_utc_ns=0,
                through_utc_ns=100,
                as_of_ns=100,
                available_ns=None,
                matured_ns=None,
                complete_history=None,
                coverage_reason="native-source-unavailable",
            ),
        ),
        deadline_ns=WAIT_NS,
    )
    source = document(runtime, SourceKind.OBSERVE, receipt.artifact_id, receipt.audit_sequence)
    documents = (*original.documents, source)
    command = PromotionInput(
        version_id=original.request.version_id,
        niche_id=original.request.niche_id,
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.OBSERVE_TO_PAPER,
        policy_ref=original.request.policy_ref,
        recorded_ns=100,
        family_id=original.family.artifact.family_id,
        candidate_ids=original.request.candidate_ids,
        sources=tuple(item.reference for item in documents),
    )
    facts = read(runtime, replace(original, documents=documents), request=command)
    assert isinstance(facts.observe, MissingOwner)
    native = FirstLiveEvidenceArtifact.from_bytes(source.payload_json.encode("ascii"))
    assert native.status is ReadinessStatus.UNKNOWN
    assert native.batch is None
    assert native.stage_assignment is None
    assert native.evaluation is None
    assert (
        document(runtime, SourceKind.OBSERVE, receipt.artifact_id, receipt.audit_sequence) == source
    )


def test_original_firstlive_unknown_publisher_remains_unknown_and_has_no_regrade(
    runtime: ExecutionStoreRuntime,
) -> None:
    run_case(
        _case_test_original_firstlive_unknown_publisher_remains_unknown_and_has_no_regrade(runtime)
    )


async def _case_test_lab_from_another_research_study_keeps_native_unknown_and_independent_origin(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
    wrong_original_trial: bool,
) -> None:
    original = await case(runtime)
    native = await StrategyRepository(runtime.core_writer, max_definition_bytes=BOUND).read(
        original.request.version_id, deadline_ns=WAIT_NS
    )
    assert native is not None
    research = lab_registration()
    experiment = ExperimentSpec.model_validate(
        {
            **dict(research.experiment),
            "rule_spec_sha256": native.registration.content_sha256,
        },
        strict=True,
    )
    research = Registration(experiment=experiment, grid=research.grid)
    jobs = lab_jobs(research)
    lab = LabRepository(runtime.core_writer)
    batch = lab.register(
        RegisteredBatch(
            registration=research,
            jobs=jobs,
            policy=lab_policy(),
            deadline_utc_ns=9_000_000_000_000_000_000,
        )
    )
    lab.ingest(
        batch.batch_id,
        tuple(FailedTrial(job=job, outcome="FAILED", reason="unit-native-unknown") for job in jobs),
    )
    trial = jobs[0].trial_ref
    assert experiment.experiment_ref != original.family.artifact.request.source.ref
    assert trial not in {
        member.candidate_id for member in original.family.artifact.registered_members
    }
    publication = LabGateRepository(
        runtime.core_writer,
        max_origin_records=64,
        max_origin_bytes=BOUND,
        max_payload_bytes=BOUND,
        max_audit_rows=4096,
    ).publish_trial(
        batch.batch_id,
        trial,
        LabGatePolicySnapshot(
            promo=LabPromoValues(**PROMO),
            limits=LabGateLimits(max_drawdown_fraction=Decimal("0.1")),
            policy_ref=original.request.policy_ref,
            policy_sha256=original.policy.artifact.semantic.policy_sha256,
            evaluator_ref="unit-original-lab-kernel",
        ),
        LabGateBindings(
            candidate_version=original.request.version_id,
            candidate_spec_sha256=native.registration.content_sha256,
            niche_ref=original.request.niche_id,
        ),
    )
    source = document(
        runtime, SourceKind.LAB_GATE, publication.document.artifact_id, publication.audit.sequence
    )
    documents = (*original.documents, source)
    changed = replace(
        original,
        documents=documents,
        request=ObserveStartInput.model_validate(
            {**dict(original.request), "sources": tuple(item.reference for item in documents)},
            strict=True,
        ),
    )
    if wrong_original_trial:
        # Return another actual persisted owner result to expose a coordinate
        # mix-up. No receipt, origin fields or positive report is fabricated.
        native_pending = LabRepository.origin_for_pending

        def other_trial(
            owner: LabRepository,
            writer: WriterConnection,
            batch_id: str,
            trial_ref: str,
            *,
            max_records: int,
            max_bytes: int,
            deadline_ns: int,
        ) -> LabTrialOrigin:
            assert trial_ref == trial
            return native_pending(
                owner,
                writer,
                batch_id,
                jobs[1].trial_ref,
                max_records=max_records,
                max_bytes=max_bytes,
                deadline_ns=deadline_ns,
            )

        monkeypatch.setattr(LabRepository, "origin_for_pending", other_trial)
        with pytest.raises(OriginalOwnersError, match="LAB_ORIGIN_MISMATCH"):
            read(runtime, changed, monkeypatch=monkeypatch)
        return
    facts = read(runtime, changed, monkeypatch=monkeypatch)
    assert isinstance(facts.registry, RegisteredStrategy)
    assert facts.registry.lab_reference == source.reference
    assert facts.registry.lab_origin == publication.document.snapshot.origin
    assert facts.registry.lab_origin is not publication.document.snapshot.origin
    assert facts.registry.lab_origin.seal is None
    assert facts.registry.lab_origin.job.context.hypothetical is True
    assert publication.document.status.value == "UNKNOWN"
    assert isinstance(facts.risk, MissingOwner)


@pytest.mark.parametrize("wrong_original_trial", [False, True])
def test_lab_from_another_research_study_keeps_native_unknown_and_independent_origin(
    runtime: ExecutionStoreRuntime,
    monkeypatch: pytest.MonkeyPatch,
    wrong_original_trial: bool,
) -> None:
    run_case(
        _case_test_lab_from_another_research_study_keeps_native_unknown_and_independent_origin(
            runtime, monkeypatch, wrong_original_trial
        )
    )
