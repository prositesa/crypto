"""Produce original generated BACKTEST inputs on the existing Core writer.

The P14 definition publication and P16 strategy registrar share one original
FULL transaction. They retain LAB DATA without installing an AdaptBook or
changing a current configuration. P12 owns subsequent dispatch and execution.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.repos.learn_adapt import LearnAdaptRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_input import GeneratedJobInput, GeneratedStrategyNamespace
from trader_domain.lab_spec import RegistrationSource
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_adapt import RuleVersion
from trader_domain.learn_view import ManifestView
from trader_domain.strategy_definition import CodeRuleDefinition

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.learn.lab.study_produce import GeneratedStudyRecipe
    from trader.learn.promote.strategy_registration import StrategyRegistrationReceipt
    from trader.store.connection import WriterConnection
    from trader.store.repos.lab import RegisteredBatch
    from trader.store.repos.strategy import StrategyRepository
    from trader_domain.data_manifest import DataManifest, ManifestFile
    from trader_domain.lab_input import (
        GeneratedContextPublication,
        GeneratedEconomicPublication,
        GeneratedExecutionSeed,
        GeneratedFeaturePublication,
        GeneratedMarketBinding,
        RiskSourcePublication,
    )
    from trader_domain.lab_spec import JobSpec
    from trader_domain.learn_adapt import AdaptationSet, CellKey
    from trader_domain.plan_intent import PlanAuthority


class GeneratedInputError(ValueError):
    """Original registration, input bindings or admitted allocations are missing."""


@dataclass(frozen=True, slots=True)
class ProducedGeneratedJob:
    batch_id: str
    recipe: GeneratedJobInput
    input_bytes: bytes
    input_sha256: str
    registration: StrategyRegistrationReceipt


class GeneratedInputProducer:
    """Use the sole native strategy registrar and its existing Core owner."""

    def __init__(self, strategies: StrategyRepository) -> None:
        self.strategies = strategies
        self.owner = strategies.owner
        self.definitions = LearnAdaptRepository(self.owner)

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_DEADLINE_REQUIRED")
        if self.owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("GENERATED_INPUT_DEADLINE_EXPIRED")

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        # An admitted FULL may finish during cancellation. Keep its actual job
        # alive through completion; the immutable native registration is then
        # recoverable by its original content identity on a later request.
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

    @staticmethod
    def _original_definition(
        receipt: StrategyRegistrationReceipt, version: RuleVersion
    ) -> CodeRuleDefinition:
        """Restore actual registry metadata without replacing it with a later request."""
        body = loads_strict(receipt.definition_bytes)
        if type(body) is not dict:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_DEFINITION_REQUIRED")
        registration = receipt.registration
        return CodeRuleDefinition.model_validate_json(
            canonical_bytes(
                body
                | {
                    "strategy_id": registration.strategy_id,
                    "major": registration.major,
                    "minor": registration.minor,
                    "rule_version_id": version.rule_version_id,
                    "change_class": version.change_class,
                }
            ),
            strict=True,
        )

    # Original source operands and independent admission bounds remain explicit.
    async def produce(  # noqa: PLR0913
        self,
        batch: RegisteredBatch,
        trial_ref: str,
        *,
        definition: CodeRuleDefinition,
        family_rule_spec: RegistrationSource,
        adaptation: AdaptationSet,
        rule_versions: tuple[RuleVersion, ...],
        source_ref: str,
        source_json: bytes,
        parent_strategy_version_id: str | None,
        manifest: DataManifest,
        files: tuple[ManifestFile, ...],
        event_files: tuple[ManifestFile, ...],
        event_streams: tuple[tuple[str, ...], ...],
        chunk_catalog_json: str,
        archive_cache_bytes: int,
        archive_max_file_bytes: int,
        archive_max_line_bytes: int,
        selected_cell: CellKey,
        max_projections: int,
        max_plans: int,
        max_rule_observations: int,
        max_setups: int,
        max_risk_publications: int,
        max_risk_publication_bytes: int,
        markets: tuple[GeneratedMarketBinding, ...],
        authority: PlanAuthority,
        economics_json: str,
        finance_json: str,
        risk_limit_set_json: str,
        plan_context_json: str,
        context_publications: tuple[GeneratedContextPublication, ...],
        economic_publications: tuple[GeneratedEconomicPublication, ...],
        feature_publications: tuple[GeneratedFeaturePublication, ...],
        risk_publications: tuple[RiskSourcePublication, ...],
        execution_seed: GeneratedExecutionSeed,
        max_recipe_bytes: int,
        deadline_ns: int,
        max_episode_source_bytes: int | None = None,
    ) -> ProducedGeneratedJob:
        """Retain one candidate on the original Core FULL transaction."""

        def register(writer: WriterConnection) -> ProducedGeneratedJob:
            with writer.transaction():
                return self.produce_pending(
                    writer,
                    batch,
                    trial_ref,
                    definition=definition,
                    family_rule_spec=family_rule_spec,
                    adaptation=adaptation,
                    rule_versions=rule_versions,
                    source_ref=source_ref,
                    source_json=source_json,
                    parent_strategy_version_id=parent_strategy_version_id,
                    manifest=manifest,
                    files=files,
                    event_files=event_files,
                    event_streams=event_streams,
                    chunk_catalog_json=chunk_catalog_json,
                    archive_cache_bytes=archive_cache_bytes,
                    archive_max_file_bytes=archive_max_file_bytes,
                    archive_max_line_bytes=archive_max_line_bytes,
                    selected_cell=selected_cell,
                    max_projections=max_projections,
                    max_plans=max_plans,
                    max_rule_observations=max_rule_observations,
                    max_setups=max_setups,
                    max_risk_publications=max_risk_publications,
                    max_risk_publication_bytes=max_risk_publication_bytes,
                    max_episode_source_bytes=max_episode_source_bytes,
                    markets=markets,
                    authority=authority,
                    economics_json=economics_json,
                    finance_json=finance_json,
                    risk_limit_set_json=risk_limit_set_json,
                    plan_context_json=plan_context_json,
                    context_publications=context_publications,
                    economic_publications=economic_publications,
                    feature_publications=feature_publications,
                    risk_publications=risk_publications,
                    execution_seed=execution_seed,
                    max_recipe_bytes=max_recipe_bytes,
                    deadline_ns=deadline_ns,
                )

        return await self._run(register)

    def produce_pending(  # noqa: PLR0913
        self,
        writer: WriterConnection,
        batch: RegisteredBatch,
        trial_ref: str,
        *,
        definition: CodeRuleDefinition,
        family_rule_spec: RegistrationSource,
        adaptation: AdaptationSet,
        rule_versions: tuple[RuleVersion, ...],
        source_ref: str,
        source_json: bytes,
        parent_strategy_version_id: str | None,
        manifest: DataManifest,
        files: tuple[ManifestFile, ...],
        event_files: tuple[ManifestFile, ...],
        event_streams: tuple[tuple[str, ...], ...],
        chunk_catalog_json: str,
        archive_cache_bytes: int,
        archive_max_file_bytes: int,
        archive_max_line_bytes: int,
        selected_cell: CellKey,
        max_projections: int,
        max_plans: int,
        max_rule_observations: int,
        max_setups: int,
        max_risk_publications: int,
        max_risk_publication_bytes: int,
        markets: tuple[GeneratedMarketBinding, ...],
        authority: PlanAuthority,
        economics_json: str,
        finance_json: str,
        risk_limit_set_json: str,
        plan_context_json: str,
        context_publications: tuple[GeneratedContextPublication, ...],
        economic_publications: tuple[GeneratedEconomicPublication, ...],
        feature_publications: tuple[GeneratedFeaturePublication, ...],
        risk_publications: tuple[RiskSourcePublication, ...],
        execution_seed: GeneratedExecutionSeed,
        max_recipe_bytes: int,
        deadline_ns: int,
        max_episode_source_bytes: int | None = None,
    ) -> ProducedGeneratedJob:
        """Bind an original batch member to its actual native registration.

        The caller owns this pending FULL; no job or transaction is opened here.
        The composition owner starts this batch through LabCoordinator before
        dispatch. P12's descriptor consumer independently reads that durable
        registration. No FIRE, financial result or future replay context is an
        input here. Source documents precede registration and contain no minted
        strategy identifier, avoiding a circular registration preimage.
        """
        self._deadline(deadline_ns)
        if type(max_recipe_bytes) is not int or not 0 < max_recipe_bytes <= INT64_MAX:
            raise GeneratedInputError("GENERATED_INPUT_RECIPE_ALLOCATION_REQUIRED")
        job = next((item for item in batch.jobs if item.trial_ref == trial_ref), None)
        if job is None:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_BATCH_MEMBER_REQUIRED")

        self.definitions.retain_definition_set_pending(
            writer,
            adaptation,
            rule_versions,
            source_ref=source_ref,
            source_json=source_json,
            deadline_ns=deadline_ns,
        )
        receipt = self.strategies.register_pending(
            writer,
            definition,
            adapt_set_id=adaptation.adapt_set_id,
            parent_strategy_version_id=parent_strategy_version_id,
            deadline_ns=deadline_ns,
        )
        original = receipt.registration.rule_source
        provenance = self.definitions.rule_version_provenance_pending(
            writer,
            set_id=original.adapt_set_id,
            rule_id=original.rule_version_id,
            deadline_ns=deadline_ns,
        )
        if provenance is None:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_RULE_UNAVAILABLE")
        version = RuleVersion.from_bytes(provenance.rule_version_json)
        return self._build_packet(
            batch,
            job,
            receipt,
            version,
            adaptation,
            family_rule_spec=family_rule_spec,
            manifest=manifest,
            files=files,
            event_files=event_files,
            event_streams=event_streams,
            chunk_catalog_json=chunk_catalog_json,
            archive_cache_bytes=archive_cache_bytes,
            archive_max_file_bytes=archive_max_file_bytes,
            archive_max_line_bytes=archive_max_line_bytes,
            selected_cell=selected_cell,
            max_projections=max_projections,
            max_plans=max_plans,
            max_rule_observations=max_rule_observations,
            max_setups=max_setups,
            max_risk_publications=max_risk_publications,
            max_risk_publication_bytes=max_risk_publication_bytes,
            max_episode_source_bytes=max_episode_source_bytes,
            markets=markets,
            authority=authority,
            economics_json=economics_json,
            finance_json=finance_json,
            risk_limit_set_json=risk_limit_set_json,
            plan_context_json=plan_context_json,
            context_publications=context_publications,
            economic_publications=economic_publications,
            feature_publications=feature_publications,
            risk_publications=risk_publications,
            execution_seed=execution_seed,
            max_recipe_bytes=max_recipe_bytes,
            deadline_ns=deadline_ns,
        )

    def produce_existing_pending(
        self,
        writer: WriterConnection,
        batch: RegisteredBatch,
        trial_ref: str,
        *,
        strategy_version_id: str,
        adapt_set_id: str,
        recipe: GeneratedStudyRecipe,
        deadline_ns: int,
    ) -> ProducedGeneratedJob:
        """Read original registration and selected set within the caller's existing FULL.

        Configuration and retained DATA sources keep their original custody.
        This path issues no registration, definition retention, clock or effect.
        """
        self._deadline(deadline_ns)
        if type(recipe.max_recipe_bytes) is not int or not 0 < recipe.max_recipe_bytes <= INT64_MAX:
            raise GeneratedInputError("GENERATED_INPUT_RECIPE_ALLOCATION_REQUIRED")
        job = next((item for item in batch.jobs if item.trial_ref == trial_ref), None)
        if job is None:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_BATCH_MEMBER_REQUIRED")
        receipt = self.strategies.read_pending(
            writer, version_id=strategy_version_id, deadline_ns=deadline_ns
        )
        if receipt is None:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_REGISTRATION_UNAVAILABLE")
        original = receipt.registration.rule_source
        provenance = self.definitions.rule_version_provenance_pending(
            writer,
            set_id=original.adapt_set_id,
            rule_id=original.rule_version_id,
            deadline_ns=deadline_ns,
        )
        if provenance is None:
            raise GeneratedInputError("GENERATED_INPUT_ORIGINAL_RULE_UNAVAILABLE")
        version = RuleVersion.from_bytes(provenance.rule_version_json)
        self._deadline(deadline_ns)
        writer.check_read_budget()
        selected = self.definitions.set_pending(writer, adapt_set_id)
        writer.check_read_budget()
        self._deadline(deadline_ns)
        if selected is None:
            raise GeneratedInputError("GENERATED_INPUT_SELECTED_ADAPTATION_UNAVAILABLE")
        adaptation, rules = selected
        selected_version = next(
            (item for item in rules if item.rule_version_id == original.rule_version_id), None
        )
        if selected_version is None:
            raise GeneratedInputError("GENERATED_INPUT_SELECTED_RULE_UNAVAILABLE")
        if selected_version.canonical_bytes() != provenance.rule_version_json:
            raise GeneratedInputError("GENERATED_INPUT_SELECTED_RULE_MISMATCH")
        if (
            ManifestView(adaptation, job.context.book).version(version.lineage_id, job.context.book)
            != version.rule_version_id
        ):
            raise GeneratedInputError("GENERATED_INPUT_SELECTED_RULE_NOT_SELECTED")
        return self._build_packet(
            batch,
            job,
            receipt,
            version,
            adaptation,
            family_rule_spec=recipe.family_rule_spec,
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

    def _build_packet(  # noqa: PLR0913 -- Original packet operands and admission allocations remain independent typed inputs.
        self,
        batch: RegisteredBatch,
        job: JobSpec,
        receipt: StrategyRegistrationReceipt,
        version: RuleVersion,
        adaptation: AdaptationSet,
        *,
        family_rule_spec: RegistrationSource,
        manifest: DataManifest,
        files: tuple[ManifestFile, ...],
        event_files: tuple[ManifestFile, ...],
        event_streams: tuple[tuple[str, ...], ...],
        chunk_catalog_json: str,
        archive_cache_bytes: int,
        archive_max_file_bytes: int,
        archive_max_line_bytes: int,
        selected_cell: CellKey,
        max_projections: int,
        max_plans: int,
        max_rule_observations: int,
        max_setups: int,
        max_risk_publications: int,
        max_risk_publication_bytes: int,
        markets: tuple[GeneratedMarketBinding, ...],
        authority: PlanAuthority,
        economics_json: str,
        finance_json: str,
        risk_limit_set_json: str,
        plan_context_json: str,
        context_publications: tuple[GeneratedContextPublication, ...],
        economic_publications: tuple[GeneratedEconomicPublication, ...],
        feature_publications: tuple[GeneratedFeaturePublication, ...],
        risk_publications: tuple[RiskSourcePublication, ...],
        execution_seed: GeneratedExecutionSeed,
        max_recipe_bytes: int,
        deadline_ns: int,
        max_episode_source_bytes: int | None = None,
    ) -> ProducedGeneratedJob:
        """Construct and bound the one original generated packet for either custody path."""
        self._deadline(deadline_ns)
        registration_bytes = receipt.registration.canonical_bytes()
        namespace = GeneratedStrategyNamespace(
            strategy_version_id=receipt.registration.strategy_version_id,
            definition_sha256=receipt.registration.content_sha256,
            job_sha256=job.digest(),
            registration=RegistrationSource(
                kind="STRATEGY_REGISTRATION",
                ref=receipt.registration.strategy_version_id,
                document_json=registration_bytes.decode("ascii"),
                sha256=hashlib.sha256(registration_bytes).hexdigest(),
            ),
        )
        recipe = GeneratedJobInput(
            registered_batch_id=batch.batch_id,
            registered_batch_source=batch.source,
            job=job,
            definition=self._original_definition(receipt, version),
            family_rule_spec=family_rule_spec,
            rule_version=version,
            strategy=namespace,
            adaptation=adaptation,
            manifest=manifest,
            files=files,
            event_files=event_files,
            event_streams=event_streams,
            chunk_catalog_json=chunk_catalog_json,
            archive_cache_bytes=archive_cache_bytes,
            archive_max_file_bytes=archive_max_file_bytes,
            archive_max_line_bytes=archive_max_line_bytes,
            selected_cell=selected_cell,
            max_projections=max_projections,
            max_plans=max_plans,
            max_rule_observations=max_rule_observations,
            max_setups=max_setups,
            max_risk_publications=max_risk_publications,
            max_risk_publication_bytes=max_risk_publication_bytes,
            max_episode_source_bytes=max_episode_source_bytes,
            markets=markets,
            authority=authority,
            economics_json=economics_json,
            finance_json=finance_json,
            risk_limit_set_json=risk_limit_set_json,
            plan_context_json=plan_context_json,
            context_publications=context_publications,
            economic_publications=economic_publications,
            feature_publications=feature_publications,
            risk_publications=risk_publications,
            execution_seed=execution_seed,
            clock_origin_ns=job.experiment.window.start_ns,
        )
        data = recipe.canonical_bytes()
        if len(data) > max_recipe_bytes:
            raise GeneratedInputError("GENERATED_INPUT_RECIPE_ALLOCATION_EXCEEDED")
        self._deadline(deadline_ns)
        return ProducedGeneratedJob(
            batch.batch_id, recipe, data, hashlib.sha256(data).hexdigest(), receipt
        )
