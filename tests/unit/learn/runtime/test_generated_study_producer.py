"""Actual whole-grid FULL with explicit optional forward publication; no UID claim.

The production Store, P14 retainer, P16 registrar and native cohort repository
are used directly. Rule/set IDs and the retained THROTTLE plan are explicit
synthetic DATA. Every accepted strategy ID comes from the actual registrar.
Market/authority/opaque finance inputs retain the component fixture's disclosed
scope; these tests claim no trigger, financial, forward-gate or phase acceptance.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_spool import make_spool
from tests.unit.learn.runtime.test_generated_input_producer import producer_case, runtime
from tests.unit.plans.test_strategy_definition import definition_case
from trader.learn.lab.jobs import LabCoordinator
from trader.learn.lab.produce import GeneratedInputProducer
from trader.learn.lab.study_produce import (
    ExistingGeneratedStudyCandidate,
    GeneratedForwardCohort,
    GeneratedStudyCandidate,
    GeneratedStudyInputError,
    GeneratedStudyInputProducer,
    GeneratedStudyRecipe,
)
from trader.learn.retune import prepare_retune_batch, restore_retune_run
from trader.plans.catalogue import rule_definition
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import require_full
from trader.store.repos.lab import LabRepository
from trader.store.repos.learn_adapt import LearnAdaptRepository
from trader.store.repos.promotion_family import ForwardCohortError, ForwardCohortRepository
from trader.store.repos.strategy import StrategyRepository, StrategyStoreError
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.lab_input import decode_generated_job
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, retune_grid
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_jobs import parameters_for_candidate
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_spec import ExperimentSpec, TimeWindow
from trader_domain.learn_adapt import AdaptationSet, ChampionBinding, RuleVersion
from trader_domain.risk_records import content_hash

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.lab.produce import ProducedGeneratedJob
    from trader.learn.lab.spool import FileLabSpool
    from trader.learn.lab.study_produce import ProducedGeneratedStudy
    from trader.store.repos.lab import RegisteredBatch
    from trader_domain.lab_spec import JobSpec
    from trader_domain.risk_records import JsonObject
    from trader_domain.strategy_definition import CodeRuleDefinition

__all__ = ["runtime"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_RECIPE_BYTES = 1_048_576
_TOTAL_BYTES = 3_145_728


def original_definition_document(
    definition: CodeRuleDefinition, adaptation: AdaptationSet, version: RuleVersion
) -> bytes:
    """An explicit pre-mint hypothesis/definition intake, independent of any study."""
    return canonical_bytes(
        {
            "fixture": "synthetic original LAB definition intake",
            "hypothesis_ref": version.hypothesis_ref,
            "definition": loads_strict(definition.content_bytes()),
            "rule_version": loads_strict(version.canonical_bytes()),
            "adaptation": loads_strict(adaptation.canonical_bytes()),
        }
    )


def original_study() -> tuple[
    RegisteredBatch, RetuneStudyPlan, tuple[GeneratedStudyCandidate, ...], GeneratedStudyRecipe
]:
    """Build actual P15 jobs from the full P10 family and the original shared operands."""
    template, operands = producer_case()
    baseline, specs, family = definition_case()
    grid = retune_grid(
        (RetuneAxis("clv_min", Decimal("0.6"), Decimal("0.1"), Decimal("0.4"), Decimal("0.8")),)
    )
    plan = RetuneStudyPlan(
        lineage_id=family.lineage_id,
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=34_560_000_000_000_000,
        design=RetuneStudyDesign(),
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
        source_event_ref="synthetic:original-throttle-study-input",
    )
    experiment = ExperimentSpec.model_validate(
        template.registration.experiment.model_dump()
        | {
            "experiment_ref": plan.study_id,
            "rule_spec_sha256": family.content_sha256(),
            "param_spec_sha256": content_hash(specs),
            "grid_sha256": grid_sha256(grid),
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=template.jobs[0].context,
        shard=0,
        statistical_policy=template.policy,
        deadline_utc_ns=template.deadline_utc_ns,
        baseline_parameters=baseline.params,
    )
    members: list[GeneratedStudyCandidate] = []
    source_refs = (
        "synthetic:original-lower-clv-hypothesis",
        "synthetic:original-status-quo-clv-hypothesis",
        "synthetic:original-upper-clv-hypothesis",
    )
    for index, candidate in enumerate(grid.candidates, start=1):
        version = RuleVersion.model_validate(
            baseline.model_dump()
            | {
                "rule_version_id": "rv_" + str(index).zfill(26),
                "params": parameters_for_candidate(candidate, baseline.params),
            }
        )
        adaptation = AdaptationSet.model_validate(
            operands["adaptation"].model_dump()
            | {
                "adapt_set_id": "ads_" + str(index).zfill(26),
                "champions": (
                    ChampionBinding(
                        lineage_id=version.lineage_id, rule_version_id=version.rule_version_id
                    ),
                ),
            }
        )
        definition = rule_definition(
            version,
            specs,
            strategy_id=family.strategy_id,
            major=family.major,
            minor=family.minor,
            source_pins=family.source_pins,
            n=20,
            timeframe=family.timeframe,
            side=family.side,
        )
        members.append(
            GeneratedStudyCandidate(
                candidate_id=candidate.candidate_id,
                definition=definition,
                adaptation=adaptation,
                rule_versions=(version,),
                source_ref=source_refs[index - 1],
                source_json=original_definition_document(definition, adaptation, version),
                parent_strategy_version_id=None,
            )
        )
    shared = dict(operands)
    for name in (
        "definition",
        "adaptation",
        "rule_versions",
        "source_ref",
        "source_json",
        "parent_strategy_version_id",
    ):
        del shared[name]
    return (
        batch,
        plan,
        tuple(members),
        GeneratedStudyRecipe(**shared, max_recipe_bytes=_RECIPE_BYTES),
    )


def later_batch(batch: RegisteredBatch) -> RegisteredBatch:
    original = restore_retune_run(batch)
    assert original.baseline_parameters is not None
    plan = replace(
        original.plan,
        window_end_ns=original.plan.window_end_ns + 86_400_000_000_000,
        source_event_ref="synthetic:next-original-throttle-study-input",
    )
    experiment = ExperimentSpec.model_validate(
        batch.registration.experiment.model_dump()
        | {
            "experiment_ref": plan.study_id,
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    return prepare_retune_batch(
        plan=plan,
        grid=original.grid,
        experiment=experiment,
        context=batch.jobs[0].context,
        shard=batch.jobs[0].shard,
        statistical_policy=batch.policy,
        deadline_utc_ns=batch.deadline_utc_ns,
        baseline_parameters=original.baseline_parameters,
    )


def cohort_repository(runtime: ExecutionStoreRuntime) -> ForwardCohortRepository:
    return ForwardCohortRepository(
        runtime.core_writer,
        max_definition_bytes=262_144,
        max_payload_bytes=1_048_576,
        max_audit_rows=1000,
    )


def producer(runtime: ExecutionStoreRuntime) -> GeneratedStudyInputProducer:
    original = GeneratedInputProducer(
        StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    )
    return GeneratedStudyInputProducer(original, cohort_repository(runtime))


async def produce_study(
    runtime: ExecutionStoreRuntime,
    batch: RegisteredBatch,
    candidates: tuple[GeneratedStudyCandidate, ...],
    recipe: GeneratedStudyRecipe,
    *,
    champion_version_id: str | None = None,
    max_total_recipe_bytes: int = _TOTAL_BYTES,
) -> ProducedGeneratedStudy:
    return await producer(runtime).produce(
        batch,
        candidates=candidates,
        recipe=recipe,
        forward_cohort=GeneratedForwardCohort(
            niche_id="synthetic:original-study-niche",
            policy_ref="synthetic:original-study-policy",
            champion_version_id=champion_version_id,
        ),
        max_total_recipe_bytes=max_total_recipe_bytes,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )


def counts(runtime: ExecutionStoreRuntime) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        (row,) = writer.query(
            "SELECT (SELECT COUNT(*) FROM learn_adapt_set),"
            "(SELECT COUNT(*) FROM strategy_version),(SELECT COUNT(*) FROM config),"
            "(SELECT COUNT(*) FROM learn_adapt_event),(SELECT COUNT(*) FROM event_outbox),"
            "(SELECT COUNT(*) FROM promotion_state),(SELECT COUNT(*) FROM promotion_record),"
            "(SELECT COUNT(*) FROM lab_registration),(SELECT COUNT(*) FROM lab_batch),"
            "(SELECT COUNT(*) FROM lab_trial_event),(SELECT COUNT(*) FROM audit_log)"
        )
        result: list[int] = []
        for value in row:
            assert type(value) is int
            result.append(value)
        return tuple(result)

    return runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def source_payload(runtime: ExecutionStoreRuntime, sequence: int) -> JsonObject:
    return runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).payload(sequence),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def assert_original_packet(
    packet: ProducedGeneratedJob,
    candidate: GeneratedStudyCandidate,
    original_job: JobSpec,
    clv_min: str,
) -> None:
    registration = packet.registration.registration
    assert packet.recipe.job == original_job
    assert packet.recipe.job.trial_ref == candidate.candidate_id
    assert packet.recipe.strategy.job_sha256 == original_job.digest()
    assert packet.recipe.definition == candidate.definition
    assert packet.registration.definition_bytes == candidate.definition.content_bytes()
    assert registration.strategy_version_id == (
        candidate.definition.strategy_id + "@v1.0#" + candidate.definition.content_sha256()[:8]
    )
    assert packet.recipe.strategy.strategy_version_id == registration.strategy_version_id
    assert packet.recipe.strategy.registration.document_json.encode("ascii") == (
        registration.canonical_bytes()
    )
    assert packet.recipe.rule_version == candidate.rule_versions[0]
    assert packet.recipe.adaptation == candidate.adaptation
    assert registration.rule_source.adapt_set_id == candidate.adaptation.adapt_set_id
    assert packet.recipe.job.parameters_sha256 == content_hash(candidate.rule_versions[0].params)
    assert [(row.name, str(row.value)) for row in packet.recipe.rule_version.params] == [
        ("arm_bars", "2"),
        ("clv_min", clv_min),
        ("hold_max_bars", "60"),
        ("k_f", "0.25"),
        ("kappa", "3"),
        ("m_v", "1.5"),
        ("n", "20"),
        ("n_x", "10"),
        ("s_atr", "2"),
    ]
    assert packet.input_bytes == packet.recipe.canonical_bytes()
    assert packet.input_sha256 == hashlib.sha256(packet.input_bytes).hexdigest()
    assert (
        decode_generated_job(
            packet.input_bytes,
            expected_job=original_job,
            expected_sha256=packet.input_sha256,
            max_bytes=_RECIPE_BYTES,
        )
        == packet.recipe
    )


def assert_original_retention(
    runtime: ExecutionStoreRuntime,
    candidates: tuple[GeneratedStudyCandidate, ...],
    saved: ProducedGeneratedStudy,
    before_sequence: int,
) -> None:
    cohort = saved.cohort

    def original(writer: WriterConnection) -> None:
        require_full(writer)
        audit = AuditLog(writer, runtime.clock)
        for packet, candidate in zip(saved.jobs, candidates, strict=True):
            registration = packet.registration.registration
            source = registration.rule_source
            payload = audit.payload(source.original_audit_sequence)
            assert canonical_bytes(payload["original_source"]) == candidate.source_json
            assert payload["source_ref"] == candidate.source_ref
            assert payload["source_sha256"] == hashlib.sha256(candidate.source_json).hexdigest()
            assert source.original_audit_sequence < registration.audit_sequence
            if cohort is not None:
                assert registration.audit_sequence < cohort.audit.sequence
        assert writer.query(
            "SELECT action FROM audit_log WHERE seq>? ORDER BY seq", (before_sequence,)
        ) == [
            ("RULE_DEFINITIONS_RETAINED",),
            ("STRATEGY_REGISTERED",),
            ("RULE_DEFINITIONS_RETAINED",),
            ("STRATEGY_REGISTERED",),
            ("RULE_DEFINITIONS_RETAINED",),
            ("STRATEGY_REGISTERED",),
        ] + ([("FORWARD_COHORT_REGISTERED_V1",)] if cohort is not None else [])
        assert writer.query("SELECT COUNT(*) FROM lab_batch") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM lab_registration") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM config") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM learn_adapt_event") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM promotion_state") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM promotion_record") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM lab_trial_event") == [(0,)]
        audit.verify()

    runtime.core_writer.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def persisted_recipe(
    spool: FileLabSpool, packet: ProducedGeneratedJob, max_recipe_bytes: int
) -> bytes:
    with spool.open_recipe(
        packet.batch_id,
        packet.recipe.job.digest(),
        expected_sha256=packet.input_sha256,
        max_recipe_bytes=max_recipe_bytes,
    ) as descriptor:
        return os.read(descriptor, max_recipe_bytes)


async def test_research_without_forward_repository_starts_the_original_registered_lab(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    batch, plan, candidates, recipe = original_study()
    before = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    inputs = GeneratedInputProducer(
        StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    )
    saved = await GeneratedStudyInputProducer(inputs).produce(
        batch,
        candidates=candidates,
        recipe=recipe,
        max_total_recipe_bytes=_TOTAL_BYTES,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )
    assert saved.cohort is None
    assert saved.batch == batch
    assert tuple(packet.recipe.job.trial_ref for packet in saved.jobs) == plan.candidate_ids
    original_jobs = {job.trial_ref: job for job in batch.jobs}
    strategies = StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    for packet, candidate, value in zip(saved.jobs, candidates, ("0.5", "0.6", "0.7"), strict=True):
        assert_original_packet(packet, candidate, original_jobs[candidate.candidate_id], value)
        assert (
            await strategies.read(
                packet.registration.registration.strategy_version_id, deadline_ns=_WAIT_NS
            )
            == packet.registration
        )
    assert len({packet.registration.registration.strategy_version_id for packet in saved.jobs}) == 3
    assert_original_retention(runtime, candidates, saved, before.sequence)
    directory = tmp_path / "research-spool"
    directory.mkdir(mode=0o700)
    retired: list[RegisteredBatch] = []
    spool = make_spool(directory, retired.append)
    repository = LabRepository(runtime.core_writer)
    coordinator = LabCoordinator(repository, spool)
    assert await asyncio.to_thread(coordinator.start, saved.batch) == batch
    progress = await asyncio.to_thread(repository.get, batch.batch_id)
    assert progress.batch == batch
    assert progress.batch.source == batch.source
    assert progress.batch.deadline_utc_ns == batch.deadline_utc_ns
    assert progress.result is None
    assert progress.stages == ("SPOOLED",)
    assert await asyncio.to_thread(spool.batch, batch.batch_id) == batch
    for packet in saved.jobs:
        await asyncio.to_thread(
            spool.publish_recipe,
            packet.batch_id,
            packet.recipe.job.digest(),
            packet.input_bytes,
            expected_sha256=packet.input_sha256,
            max_recipe_bytes=recipe.max_recipe_bytes,
        )
        assert (
            await asyncio.to_thread(persisted_recipe, spool, packet, recipe.max_recipe_bytes)
            == packet.input_bytes
        )
    assert retired == []
    current = await LearnAdaptRepository(runtime.core_writer).capture(deadline_ns=_WAIT_NS)
    assert current.manifest is None
    assert current.config_version == 0
    assert current.event_sequence == 0


async def test_explicit_forward_request_requires_its_repository_before_any_full(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, _plan, candidates, recipe = original_study()
    inputs = GeneratedInputProducer(
        StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    )
    before = counts(runtime)
    with pytest.raises(
        GeneratedStudyInputError, match="GENERATED_STUDY_FORWARD_COHORT_REPOSITORY_REQUIRED"
    ):
        await GeneratedStudyInputProducer(inputs).produce(
            batch,
            candidates=candidates,
            recipe=recipe,
            forward_cohort=GeneratedForwardCohort(
                niche_id="synthetic:explicit-forward-study-niche",
                policy_ref="synthetic:explicit-forward-study-policy",
                champion_version_id=None,
            ),
            max_total_recipe_bytes=_TOTAL_BYTES,
            deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
        )
    assert counts(runtime) == before


async def test_mixed_original_native_and_new_candidates_keep_their_retained_sources(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, _plan, candidates, recipe = original_study()
    inputs = GeneratedInputProducer(
        StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    )
    research = GeneratedStudyInputProducer(inputs)
    original = await research.produce(
        batch,
        candidates=candidates,
        recipe=recipe,
        max_total_recipe_bytes=_TOTAL_BYTES,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )
    last = candidates[2]
    family = last.definition
    new = replace(
        last,
        definition=rule_definition(
            last.rule_versions[0],
            family.param_specs,
            strategy_id="mixed_crp3_strategy",
            major=family.major,
            minor=family.minor,
            source_pins=family.source_pins,
            n=20,
            timeframe=family.timeframe,
            side=family.side,
        ),
    )
    assert original_definition_document(new.definition, new.adaptation, new.rule_versions[0]) == (
        last.source_json
    )
    retained = tuple(
        ExistingGeneratedStudyCandidate(
            candidate_id=packet.recipe.job.trial_ref,
            strategy_version_id=packet.registration.registration.strategy_version_id,
            adapt_set_id=packet.recipe.adaptation.adapt_set_id,
        )
        for packet in original.jobs[:2]
    )
    mixed: tuple[GeneratedStudyCandidate | ExistingGeneratedStudyCandidate, ...] = (*retained, new)
    next_batch = later_batch(batch)
    before = counts(runtime)
    head = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    saved = await research.produce(
        next_batch,
        candidates=mixed,
        recipe=recipe,
        max_total_recipe_bytes=_TOTAL_BYTES,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )
    assert saved.cohort is None
    assert counts(runtime) == (before[0], before[1] + 1, *before[2:-1], before[-1] + 1)
    assert tuple(packet.recipe.job.trial_ref for packet in saved.jobs) == tuple(
        candidate.candidate_id for candidate in candidates
    )
    jobs = {job.trial_ref: job for job in next_batch.jobs}
    for packet, candidate, value in zip(
        saved.jobs, (*candidates[:2], new), ("0.5", "0.6", "0.7"), strict=True
    ):
        assert_original_packet(packet, candidate, jobs[candidate.candidate_id], value)
    for old, current, candidate in zip(original.jobs, saved.jobs, candidates, strict=True):
        source = old.registration.registration.rule_source
        assert current.registration.registration.rule_source == source
        assert current.recipe.job.digest() != old.recipe.job.digest()
        payload = source_payload(runtime, source.original_audit_sequence)
        assert canonical_bytes(payload["original_source"]) == candidate.source_json
        assert payload["source_ref"] == candidate.source_ref
    assert tuple(packet.registration for packet in saved.jobs[:2]) == tuple(
        packet.registration for packet in original.jobs[:2]
    )
    assert saved.jobs[2].registration.registration.strategy_version_id != (
        original.jobs[2].registration.registration.strategy_version_id
    )
    assert runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT action FROM audit_log WHERE seq>? ORDER BY seq", (head.sequence,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    ) == [("STRATEGY_REGISTERED",)]
    after = counts(runtime)
    assert (
        await research.produce(
            next_batch,
            candidates=mixed,
            recipe=recipe,
            max_total_recipe_bytes=_TOTAL_BYTES,
            deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
        )
        == saved
    )
    assert counts(runtime) == after
    snapshot = await LearnAdaptRepository(runtime.core_writer).capture(deadline_ns=_WAIT_NS)
    assert snapshot.manifest is None
    assert snapshot.config_version == 0
    assert snapshot.event_sequence == 0


async def test_actual_whole_grid_commits_before_the_original_lab_registration(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, plan, candidates, recipe = original_study()
    before = runtime.core_writer.call(
        lambda writer: AuditLog(writer, runtime.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    saved = await produce_study(runtime, batch, candidates, recipe)
    cohort = saved.cohort
    assert cohort is not None
    assert saved.batch == batch
    assert tuple(packet.recipe.job.trial_ref for packet in saved.jobs) == plan.candidate_ids
    assert tuple(member.candidate_id for member in cohort.artifact.registered_members) == (
        plan.candidate_ids
    )
    assert cohort.artifact.request.source == batch.source
    assert cohort.payload_sha256 == hashlib.sha256(cohort.artifact.canonical_bytes()).hexdigest()
    assert (
        await cohort_repository(runtime).read_at(cohort.audit.sequence, deadline_ns=_WAIT_NS)
        == cohort
    )
    original_jobs = {job.trial_ref: job for job in batch.jobs}
    strategies = StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    for packet, candidate, value in zip(saved.jobs, candidates, ("0.5", "0.6", "0.7"), strict=True):
        assert packet.batch_id == batch.batch_id
        assert_original_packet(packet, candidate, original_jobs[candidate.candidate_id], value)
        assert (
            await strategies.read(
                packet.registration.registration.strategy_version_id, deadline_ns=_WAIT_NS
            )
            == packet.registration
        )
    assert len({packet.registration.registration.strategy_version_id for packet in saved.jobs}) == 3
    restored = restore_retune_run(batch)
    assert restored.plan == plan
    assert restored.baseline_parameters == definition_case()[0].params
    assert_original_retention(runtime, candidates, saved, before.sequence)
    registered = await asyncio.to_thread(LabRepository(runtime.core_writer).register, saved.batch)
    assert registered == batch
    (stored,) = runtime.core_writer.call(
        lambda writer: writer.query(
            "SELECT audit_seq,batch_json FROM lab_batch WHERE batch_id=?", (batch.batch_id,)
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert type(stored[0]) is int
    assert stored[0] > cohort.audit.sequence
    assert stored[1] == batch.canonical_bytes().decode("ascii")
    current = await LearnAdaptRepository(runtime.core_writer).capture(deadline_ns=_WAIT_NS)
    assert current.manifest is None
    assert current.config_version == 0
    assert current.event_sequence == 0


async def test_middle_actual_parent_refusal_rolls_back_all_pending_originals(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, _plan, candidates, recipe = original_study()
    rejected = (
        candidates[0],
        replace(candidates[1], parent_strategy_version_id="unregistered_parent@v1.0#01234567"),
        candidates[2],
    )
    before = counts(runtime)
    with pytest.raises(StrategyStoreError, match="STRATEGY_REGISTERED_PARENT_UNAVAILABLE"):
        await produce_study(runtime, batch, rejected, recipe)
    assert counts(runtime) == before
    definitions = LearnAdaptRepository(runtime.core_writer)
    for candidate in candidates:
        assert (
            await definitions.read_set(candidate.adaptation.adapt_set_id, deadline_ns=_WAIT_NS)
            is None
        )
    saved = await produce_study(runtime, batch, candidates, recipe)
    assert len(saved.jobs) == 3


async def unrelated_registration(runtime: ExecutionStoreRuntime) -> ProducedGeneratedJob:
    """Get the rejected champion reference from an actual separate native registration."""
    batch, operands = producer_case()
    original = operands["definition"]
    definition = rule_definition(
        operands["rule_versions"][0],
        original.param_specs,
        strategy_id="separate_crp3_strategy",
        major=original.major,
        minor=original.minor,
        source_pins=original.source_pins,
        n=20,
        timeframe=original.timeframe,
        side=original.side,
    )
    return await GeneratedInputProducer(
        StrategyRepository(runtime.core_writer, max_definition_bytes=262_144)
    ).produce(
        batch,
        "trial-selected",
        **(operands | {"definition": definition}),
        max_recipe_bytes=_RECIPE_BYTES,
        deadline_ns=_WAIT_NS,
    )


async def test_actual_wrong_champion_refuses_the_cohort_and_rolls_back_every_study_member(
    runtime: ExecutionStoreRuntime,
) -> None:
    outsider = await unrelated_registration(runtime)
    batch, _plan, candidates, recipe = original_study()
    before = counts(runtime)
    with pytest.raises(ForwardCohortError, match="FORWARD_COHORT_CURRENT_CHAMPION_MISMATCH"):
        await produce_study(
            runtime,
            batch,
            candidates,
            recipe,
            champion_version_id=outsider.registration.registration.strategy_version_id,
        )
    assert counts(runtime) == before
    assert (
        await StrategyRepository(runtime.core_writer, max_definition_bytes=262_144).read(
            outsider.registration.registration.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == outsider.registration
    )
    definitions = LearnAdaptRepository(runtime.core_writer)
    for candidate in candidates:
        assert (
            await definitions.read_set(candidate.adaptation.adapt_set_id, deadline_ns=_WAIT_NS)
            is None
        )


@pytest.mark.parametrize("change", ["missing", "reordered", "selection"])
async def test_the_original_whole_ordered_roster_and_selected_manifest_are_required(
    runtime: ExecutionStoreRuntime, change: str
) -> None:
    batch, _plan, candidates, recipe = original_study()
    if change == "missing":
        supplied = candidates[:1] + candidates[2:]
    elif change == "reordered":
        supplied = tuple(reversed(candidates))
    else:
        supplied = (
            candidates[0],
            replace(candidates[1], adaptation=candidates[0].adaptation),
            candidates[2],
        )
    before = counts(runtime)
    with pytest.raises(
        GeneratedStudyInputError,
        match=r"GENERATED_STUDY_(WHOLE_ORIGINAL_ORDERED_ROSTER|ORIGINAL_CANDIDATE_SELECTION)_REQUIRED",
    ):
        await produce_study(runtime, batch, supplied, recipe)
    assert counts(runtime) == before


async def test_total_recipe_byte_exhaustion_rolls_back_the_original_pending_full(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, _plan, candidates, recipe = original_study()
    before = counts(runtime)
    with pytest.raises(
        GeneratedStudyInputError, match="GENERATED_STUDY_TOTAL_RECIPE_ALLOCATION_EXCEEDED"
    ):
        await produce_study(runtime, batch, candidates, recipe, max_total_recipe_bytes=1)
    assert counts(runtime) == before


async def test_later_study_keeps_original_candidate_sources_and_native_receipts(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, _plan, candidates, recipe = original_study()
    first = await produce_study(runtime, batch, candidates, recipe)
    first_cohort = first.cohort
    assert first_cohort is not None
    second_batch = later_batch(batch)
    before = counts(runtime)
    second = await produce_study(runtime, second_batch, candidates, recipe)
    second_cohort = second.cohort
    assert second_cohort is not None
    after = counts(runtime)
    assert after[:-1] == before[:-1]
    assert after[-1] == before[-1] + 1
    assert second.batch.source is not None
    assert first.batch.source is not None
    assert second.batch.source != first.batch.source
    assert second.batch.source.ref != first.batch.source.ref
    assert second_cohort.artifact.family_id != first_cohort.artifact.family_id
    assert second_cohort.artifact.request.source == second.batch.source
    assert second_cohort.audit.sequence > first_cohort.audit.sequence
    for old, new, candidate in zip(first.jobs, second.jobs, candidates, strict=True):
        assert new.registration == old.registration
        assert new.recipe.rule_version == old.recipe.rule_version
        assert new.recipe.definition == old.recipe.definition
        assert new.recipe.job.experiment.window == second_batch.registration.experiment.window
        assert new.recipe.job.digest() != old.recipe.job.digest()
        assert new.recipe.strategy.job_sha256 == new.recipe.job.digest()
        assert new.recipe.adaptation == candidate.adaptation
        sequence = new.registration.registration.rule_source.original_audit_sequence
        payload = source_payload(runtime, sequence)
        assert canonical_bytes(payload["original_source"]) == candidate.source_json
        assert payload["source_ref"] == candidate.source_ref
    assert (
        await cohort_repository(runtime).read_at(first_cohort.audit.sequence, deadline_ns=_WAIT_NS)
        == first_cohort
    )


def same_semantics_new_metadata(
    candidates: tuple[GeneratedStudyCandidate, ...],
) -> tuple[GeneratedStudyCandidate, ...]:
    replacements: list[GeneratedStudyCandidate] = []
    refs = (
        "synthetic:alternative-lower-definition-intake",
        "synthetic:alternative-status-quo-definition-intake",
        "synthetic:alternative-upper-definition-intake",
    )
    for index, original in enumerate(candidates, start=11):
        version = RuleVersion.model_validate(
            original.rule_versions[0].model_dump()
            | {"rule_version_id": "rv_" + str(index).zfill(26)}
        )
        adaptation = AdaptationSet.model_validate(
            original.adaptation.model_dump()
            | {
                "adapt_set_id": "ads_" + str(index).zfill(26),
                "champions": (
                    ChampionBinding(
                        lineage_id=version.lineage_id, rule_version_id=version.rule_version_id
                    ),
                ),
            }
        )
        family = original.definition
        definition = rule_definition(
            version,
            family.param_specs,
            strategy_id=family.strategy_id,
            major=family.major,
            minor=family.minor,
            source_pins=family.source_pins,
            n=20,
            timeframe=family.timeframe,
            side=family.side,
        )
        assert definition.content_bytes() == original.definition.content_bytes()
        replacements.append(
            GeneratedStudyCandidate(
                candidate_id=original.candidate_id,
                definition=definition,
                adaptation=adaptation,
                rule_versions=(version,),
                source_ref=refs[index - 11],
                source_json=original_definition_document(definition, adaptation, version),
                parent_strategy_version_id=None,
            )
        )
    return tuple(replacements)


async def test_native_semantic_replay_cannot_select_new_rule_metadata_as_its_original(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, _plan, candidates, recipe = original_study()
    first = await produce_study(runtime, batch, candidates, recipe)
    first_cohort = first.cohort
    assert first_cohort is not None
    new_metadata = same_semantics_new_metadata(candidates)
    before = counts(runtime)
    with pytest.raises(
        GeneratedStudyInputError, match="GENERATED_STUDY_ORIGINAL_REGISTERED_SELECTION_REQUIRED"
    ):
        await produce_study(runtime, later_batch(batch), new_metadata, recipe)
    assert counts(runtime) == before
    for candidate in new_metadata:
        assert (
            await LearnAdaptRepository(runtime.core_writer).read_set(
                candidate.adaptation.adapt_set_id, deadline_ns=_WAIT_NS
            )
            is None
        )
    assert (
        await cohort_repository(runtime).read_at(first_cohort.audit.sequence, deadline_ns=_WAIT_NS)
        == first_cohort
    )


async def test_whole_packet_and_cohort_replay_survive_the_actual_writer_restart(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    batch, _plan, candidates, recipe = original_study()
    first = await produce_study(runtime, batch, candidates, recipe)
    first_cohort = first.cohort
    assert first_cohort is not None
    before = counts(runtime)
    assert await produce_study(runtime, batch, candidates, recipe) == first
    assert counts(runtime) == before
    original_writer = runtime.core_writer
    await asyncio.to_thread(runtime.close)
    assert original_writer.closed
    restarted = ExecutionStoreRuntime(
        ManualClock(200), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        await asyncio.to_thread(
            restarted.open_writer, core_database_settings(tmp_path), wait_for_dead_holder=True
        )
        after_startup = counts(restarted)
        replay = await produce_study(restarted, batch, candidates, recipe)
        replay_cohort = replay.cohort
        assert replay_cohort is not None
        assert replay == first
        assert tuple(packet.input_bytes for packet in replay.jobs) == tuple(
            packet.input_bytes for packet in first.jobs
        )
        assert replay_cohort.published_utc_ns == 100
        assert replay_cohort.artifact.registered_utc_ns == 100
        assert restarted.clock.now_utc_ns() == 200
        assert (
            await cohort_repository(restarted).read_at(
                first_cohort.audit.sequence, deadline_ns=_WAIT_NS
            )
            == first_cohort
        )
        assert counts(restarted) == after_startup
    finally:
        await asyncio.to_thread(restarted.close)
