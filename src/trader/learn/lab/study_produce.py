"""Prepare every original study candidate in one Core FULL.

Original P14 definitions and P16 strategy registrations commit together before
the existing LabCoordinator registers or spools the batch. An explicit forward
request can publish its complete cohort in that same FULL. Research registration
requires no promotion repository, niche or policy. This module creates no
registry, ledger, result, winner or activation. Each returned packet uses the
original GeneratedInputProducer boundary.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.retune import restore_retune_run
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_view import ManifestView
from trader_domain.promotion_family import ForwardCohortMember
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.learn.lab.produce import GeneratedInputProducer, ProducedGeneratedJob
    from trader.store.connection import WriterConnection
    from trader.store.repos.lab import RegisteredBatch
    from trader.store.repos.promotion_family import ForwardCohortRepository, StoredForwardCohort
    from trader_domain.data_manifest import DataManifest, ManifestFile
    from trader_domain.lab_input import (
        GeneratedContextPublication,
        GeneratedEconomicPublication,
        GeneratedExecutionSeed,
        GeneratedFeaturePublication,
        GeneratedMarketBinding,
        RiskSourcePublication,
    )
    from trader_domain.lab_spec import RegistrationSource
    from trader_domain.learn_adapt import AdaptationSet, CellKey, RuleVersion
    from trader_domain.plan_intent import PlanAuthority
    from trader_domain.strategy_definition import CodeRuleDefinition


class GeneratedStudyInputError(ValueError):
    """The original whole study, owner or admitted recipe allocation is unavailable."""


@dataclass(frozen=True, slots=True)
class GeneratedStudyCandidate:
    """Original caller-produced rule DATA; native strategy identities are not inputs.

    The immutable definition-retention source belongs to this candidate's
    original adaptation publication and survives reuse by later study cohorts.
    It is not replaced with the new study's plan/grid source.
    """

    candidate_id: str
    definition: CodeRuleDefinition
    adaptation: AdaptationSet
    rule_versions: tuple[RuleVersion, ...]
    source_ref: str
    source_json: bytes
    parent_strategy_version_id: str | None


@dataclass(frozen=True, slots=True)
class ExistingGeneratedStudyCandidate:
    """Original native registration and selected retained set, without new rule DATA."""

    candidate_id: str
    strategy_version_id: str
    adapt_set_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class GeneratedStudyRecipe:
    """The existing producer operands shared by this original registered-source grid.

    This is an in-process argument bundle, without a second wire format or
    defaults. Each actual packet still passes GeneratedJobInput once through
    the original producer after native registration and provenance recovery.
    """

    family_rule_spec: RegistrationSource
    manifest: DataManifest
    files: tuple[ManifestFile, ...]
    event_files: tuple[ManifestFile, ...]
    event_streams: tuple[tuple[str, ...], ...]
    chunk_catalog_json: str
    archive_cache_bytes: int
    archive_max_file_bytes: int
    archive_max_line_bytes: int
    selected_cell: CellKey
    max_projections: int
    max_plans: int
    max_rule_observations: int
    max_setups: int
    max_risk_publications: int
    max_risk_publication_bytes: int
    markets: tuple[GeneratedMarketBinding, ...]
    authority: PlanAuthority
    economics_json: str
    finance_json: str
    risk_limit_set_json: str
    plan_context_json: str
    context_publications: tuple[GeneratedContextPublication, ...]
    economic_publications: tuple[GeneratedEconomicPublication, ...]
    feature_publications: tuple[GeneratedFeaturePublication, ...]
    risk_publications: tuple[RiskSourcePublication, ...]
    execution_seed: GeneratedExecutionSeed
    max_recipe_bytes: int
    max_episode_source_bytes: int | None = None


@dataclass(frozen=True, slots=True)
class GeneratedForwardCohort:
    """Explicit original forward-publication facts, separate from research input."""

    niche_id: str
    policy_ref: str
    champion_version_id: str | None


@dataclass(frozen=True, slots=True)
class ProducedGeneratedStudy:
    """Committed native packets and optional cohort; the Lab batch is registered later."""

    batch: RegisteredBatch
    jobs: tuple[ProducedGeneratedJob, ...]
    cohort: StoredForwardCohort | None


class GeneratedStudyInputProducer:
    """Use the sole Core owner and pending producer; forward publication is explicit."""

    def __init__(
        self, inputs: GeneratedInputProducer, cohorts: ForwardCohortRepository | None = None
    ) -> None:
        if cohorts is not None and inputs.owner is not cohorts.owner:
            raise GeneratedStudyInputError("GENERATED_STUDY_ORIGINAL_CORE_OWNER_REQUIRED")
        self.inputs, self.cohorts, self.owner = inputs, cohorts, inputs.owner

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise GeneratedStudyInputError("GENERATED_STUDY_ORIGINAL_DEADLINE_REQUIRED")
        if self.owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("GENERATED_STUDY_ORIGINAL_DEADLINE_ENDED")

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        # Cancellation settles this same admitted FULL. Its original native
        # receipt can then be recovered by an explicit identical request.
        task = asyncio.create_task(self.owner.run(operation))
        cancelled = False
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError:
                if task.cancelled():
                    raise
                cancelled = True
            else:
                if cancelled:
                    raise asyncio.CancelledError
                return result

    def _produce_candidate(
        self,
        writer: WriterConnection,
        batch: RegisteredBatch,
        candidate: GeneratedStudyCandidate | ExistingGeneratedStudyCandidate,
        recipe: GeneratedStudyRecipe,
        deadline_ns: int,
    ) -> ProducedGeneratedJob:
        if isinstance(candidate, ExistingGeneratedStudyCandidate):
            return self.inputs.produce_existing_pending(
                writer,
                batch,
                candidate.candidate_id,
                strategy_version_id=candidate.strategy_version_id,
                adapt_set_id=candidate.adapt_set_id,
                recipe=recipe,
                deadline_ns=deadline_ns,
            )
        return self.inputs.produce_pending(
            writer,
            batch,
            candidate.candidate_id,
            definition=candidate.definition,
            family_rule_spec=recipe.family_rule_spec,
            adaptation=candidate.adaptation,
            rule_versions=candidate.rule_versions,
            source_ref=candidate.source_ref,
            source_json=candidate.source_json,
            parent_strategy_version_id=candidate.parent_strategy_version_id,
            manifest=recipe.manifest,
            files=recipe.files,
            event_files=recipe.event_files,
            event_streams=recipe.event_streams,
            chunk_catalog_json=recipe.chunk_catalog_json,
            archive_cache_bytes=recipe.archive_cache_bytes,
            archive_max_file_bytes=recipe.archive_max_file_bytes,
            archive_max_line_bytes=recipe.archive_max_line_bytes,
            selected_cell=recipe.selected_cell,
            max_projections=recipe.max_projections,
            max_plans=recipe.max_plans,
            max_rule_observations=recipe.max_rule_observations,
            max_setups=recipe.max_setups,
            max_risk_publications=recipe.max_risk_publications,
            max_risk_publication_bytes=recipe.max_risk_publication_bytes,
            max_episode_source_bytes=recipe.max_episode_source_bytes,
            markets=recipe.markets,
            authority=recipe.authority,
            economics_json=recipe.economics_json,
            finance_json=recipe.finance_json,
            risk_limit_set_json=recipe.risk_limit_set_json,
            plan_context_json=recipe.plan_context_json,
            context_publications=recipe.context_publications,
            economic_publications=recipe.economic_publications,
            feature_publications=recipe.feature_publications,
            risk_publications=recipe.risk_publications,
            execution_seed=recipe.execution_seed,
            max_recipe_bytes=recipe.max_recipe_bytes,
            deadline_ns=deadline_ns,
        )

    async def produce(
        self,
        batch: RegisteredBatch,
        *,
        candidates: tuple[GeneratedStudyCandidate | ExistingGeneratedStudyCandidate, ...],
        recipe: GeneratedStudyRecipe,
        max_total_recipe_bytes: int,
        deadline_ns: int,
        forward_cohort: GeneratedForwardCohort | None = None,
    ) -> ProducedGeneratedStudy:
        """Commit the exact original plan roster before a caller starts its Lab batch.

        The whole retained plan/grid/baseline reconstructs the existing JobSpecs.
        Candidates keep that plan order even though P12 stores jobs by trial_ref.
        Failed or unselected future trials remain members; no outcomes are inputs.
        No transaction is held across spooling, worker execution or any file I/O.
        """
        self._deadline(deadline_ns)
        cohorts = self.cohorts
        if forward_cohort is not None and cohorts is None:
            raise GeneratedStudyInputError("GENERATED_STUDY_FORWARD_COHORT_REPOSITORY_REQUIRED")
        if type(max_total_recipe_bytes) is not int or not 0 < max_total_recipe_bytes <= INT64_MAX:
            raise GeneratedStudyInputError("GENERATED_STUDY_TOTAL_RECIPE_ALLOCATION_REQUIRED")
        original = restore_retune_run(batch)
        source = batch.source
        if source is None:
            raise GeneratedStudyInputError("GENERATED_STUDY_ORIGINAL_SOURCE_REQUIRED")
        if tuple(candidate.candidate_id for candidate in candidates) != original.plan.candidate_ids:
            raise GeneratedStudyInputError("GENERATED_STUDY_WHOLE_ORIGINAL_ORDERED_ROSTER_REQUIRED")
        for candidate in candidates:
            self._deadline(deadline_ns)
            if (
                isinstance(candidate, GeneratedStudyCandidate)
                and ManifestView(candidate.adaptation, RiskBook.BACKTEST).version(
                    original.plan.lineage_id, RiskBook.BACKTEST
                )
                != candidate.definition.rule_version_id
            ):
                raise GeneratedStudyInputError(
                    "GENERATED_STUDY_ORIGINAL_CANDIDATE_SELECTION_REQUIRED"
                )

        def operation(writer: WriterConnection) -> ProducedGeneratedStudy:
            self._deadline(deadline_ns)
            with writer.transaction():
                jobs: list[ProducedGeneratedJob] = []
                remaining = max_total_recipe_bytes
                for candidate in candidates:
                    self._deadline(deadline_ns)
                    produced = self._produce_candidate(
                        writer, batch, candidate, recipe, deadline_ns
                    )
                    selected = ManifestView(produced.recipe.adaptation, RiskBook.BACKTEST).version(
                        original.plan.lineage_id, RiskBook.BACKTEST
                    )
                    if selected != produced.recipe.rule_version.rule_version_id:
                        raise GeneratedStudyInputError(
                            "GENERATED_STUDY_ORIGINAL_REGISTERED_SELECTION_REQUIRED"
                        )
                    remaining -= len(produced.input_bytes)
                    if remaining < 0:
                        raise GeneratedStudyInputError(
                            "GENERATED_STUDY_TOTAL_RECIPE_ALLOCATION_EXCEEDED"
                        )
                    jobs.append(produced)
                cohort = None
                if forward_cohort is not None and cohorts is not None:
                    cohort = cohorts.publish_retune_pending(
                        writer,
                        source=source,
                        niche_id=forward_cohort.niche_id,
                        policy_ref=forward_cohort.policy_ref,
                        champion_version_id=forward_cohort.champion_version_id,
                        members=tuple(
                            ForwardCohortMember(
                                candidate_id=job.recipe.job.trial_ref,
                                strategy_version_id=job.registration.registration.strategy_version_id,
                            )
                            for job in jobs
                        ),
                        deadline_ns=deadline_ns,
                    )
                self._deadline(deadline_ns)
            return ProducedGeneratedStudy(batch, tuple(jobs), cohort)

        return await self._run(operation)
