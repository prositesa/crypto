"""Original Store/FULL registration custody, without execution or native UID claims.

The real P14 retainer and P16 registrar run on ExecutionStoreRuntime's sole Core
writer and production migrations. P10 supplies the definition and all nine rule
parameters. Source pins, market archive, authority and opaque finance operands are
synthetic DATA; these controls establish no financial or phase acceptance.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import fields
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab import make_job
from tests.unit.lab.test_archive_reader import _inputs as archive_inputs
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_plan_intent import intent_case
from tests.unit.plans.test_strategy_definition import definition_case
from tests.unit.risk.support import make_limits
from trader.learn.adapt.book import AdaptBook
from trader.learn.lab.produce import GeneratedInputError, GeneratedInputProducer
from trader.learn.lab.study_produce import GeneratedStudyRecipe
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.migrate import require_full
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.repos.learn_adapt import AdaptConflictError, LearnAdaptRepository
from trader.store.repos.strategy import StrategyRepository, StrategyStoreError
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.brain_pack import RegimeBucket
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.lab_input import (
    GeneratedExecutionSeed,
    GeneratedMarketBinding,
    decode_generated_job,
)
from trader_domain.lab_ledger import GridPoint, Registration, StatisticalPolicy
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RegistrationSource
from trader_domain.lab_vocab import ResultContext
from trader_domain.learn_adapt import CellKey, ChallengerBinding, ParamValue, RuleVersion
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.venue_models import VenueCapabilities, VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.learn.lab.produce import ProducedGeneratedJob

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_DEFINITION_BYTES = 262_144
_RECIPE_BYTES = 1_048_576


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    current = ExecutionStoreRuntime(ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        current.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        yield current
    finally:
        current.close()


def producer_case() -> tuple[RegisteredBatch, dict[str, Any]]:
    """Original constructor inputs: a real full-vector selection and synthetic context."""
    baseline, specs, family = definition_case()
    versions, _specs, adaptation = crp3_catalogue_genesis(**registration())
    assert versions == (baseline,)
    selected = RuleVersion.model_validate(
        baseline.model_dump()
        | {
            "params": tuple(
                ParamValue(
                    name=item.name,
                    value=Decimal("0.7") if item.name == "clv_min" else item.value,
                )
                for item in baseline.params
            )
        }
    )
    definition = rule_definition(
        selected,
        specs,
        strategy_id=family.strategy_id,
        major=family.major,
        minor=family.minor,
        source_pins=family.source_pins,
        n=20,
        timeframe=family.timeframe,
        side=family.side,
    )
    _stored, manifest, catalog = archive_inputs()
    template = make_job()
    limits = make_limits()
    context = ResultContext.model_validate(
        template.context.model_dump()
        | {
            "data_manifest_hash": manifest.data_manifest_hash,
            "limit_set_hash": limits.content_hash,
        }
    )
    points = (
        GridPoint(trial_ref="trial-baseline", parameters_sha256=content_hash(baseline.params)),
        GridPoint(trial_ref="trial-selected", parameters_sha256=content_hash(selected.params)),
    )
    experiment = ExperimentSpec.model_validate(
        template.experiment.model_dump()
        | {
            "experiment_ref": "synthetic-generated-study",
            "rule_spec_sha256": family.content_sha256(),
            "param_spec_sha256": content_hash(specs),
            "grid_sha256": content_hash(points),
        }
    )
    batch = RegisteredBatch(
        registration=Registration(experiment=experiment, grid=points),
        jobs=tuple(
            JobSpec(
                experiment=experiment,
                trial_ref=point.trial_ref,
                parameters_sha256=point.parameters_sha256,
                shard=0,
                context=context,
            )
            for point in points
        ),
        policy=StatisticalPolicy(minimum_candidates=2, cash_dominance_max=Decimal("0.5")),
        deadline_utc_ns=9_000_000_000_000_000_000,
    )
    original_source = canonical_bytes(
        {
            "fixture": "synthetic original generated-study source",
            "batch": loads_strict(batch.canonical_bytes()),
            "selected_rule": loads_strict(selected.canonical_bytes()),
            "family_sha256": family.content_sha256(),
        }
    )
    _plan, authority, _operands, _ids = intent_case()
    key = manifest.epochs[0].key
    scope = VenueScope(book=RiskBook.BACKTEST, venue_id=venue_of(key.segment), segment=key.segment)
    return batch, {
        "definition": definition,
        "family_rule_spec": RegistrationSource(
            kind="CODE_RULE_DEFINITION",
            ref="family:" + family.content_sha256(),
            document_json=family.content_bytes().decode("ascii"),
            sha256=family.content_sha256(),
        ),
        "adaptation": adaptation,
        "rule_versions": (selected,),
        "source_ref": "synthetic-generated-batch:" + batch.batch_id,
        "source_json": original_source,
        "parent_strategy_version_id": None,
        "manifest": manifest,
        "files": (manifest.files[1],),
        "event_files": (manifest.files[0],),
        "event_streams": ((manifest.files[0].name,),),
        "chunk_catalog_json": catalog.canonical_bytes().decode("ascii"),
        "archive_cache_bytes": 67_108_864,
        "archive_max_file_bytes": 16_777_216,
        "archive_max_line_bytes": 1_048_576,
        "max_projections": 64,
        "max_plans": 16,
        "max_rule_observations": 64,
        "max_setups": 16,
        "max_risk_publications": 64,
        "max_risk_publication_bytes": 1_048_576,
        "max_episode_source_bytes": None,
        "selected_cell": CellKey(
            lineage_id=definition.lineage_id,
            family=ContractFamily.CRYPTO_PERPETUAL,
            regime_bucket=RegimeBucket.RANGE_NORMAL,
        ),
        "markets": (
            GeneratedMarketBinding(
                key=manifest.epochs[0].key,
                reference_symbol=manifest.epochs[0].key.symbol,
                timeframes=(Timeframe.H1,),
            ),
        ),
        "authority": authority,
        "economics_json": '{"evidence_refs":["synthetic:economics"],"order_kind":"MARKET"}',
        "finance_json": '{"fixture":"opaque synthetic finance input; no codec claim"}',
        "risk_limit_set_json": canonical_bytes(limits.to_record()).decode("ascii"),
        "plan_context_json": '{"fixture":"opaque synthetic PlanContext; not executed"}',
        "context_publications": (),
        "economic_publications": (),
        "feature_publications": (),
        "risk_publications": (),
        "execution_seed": GeneratedExecutionSeed(
            source_ref="synthetic:unexecuted-execution-configuration",
            scope=scope,
            capabilities=VenueCapabilities(scope=scope),
            max_slippage_bps=Decimal(5),
            gtd_s=900,
            gtx_ttl_s=900,
            resting_allowed=False,
            remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
            protection_window_ns=1_000_000_000,
            attempt=0,
            slice=0,
            revision=0,
        ),
    }


def repository(
    runtime: ExecutionStoreRuntime, *, bound: int = _DEFINITION_BYTES
) -> StrategyRepository:
    return StrategyRepository(runtime.core_writer, max_definition_bytes=bound)


async def registered_batch(
    runtime: ExecutionStoreRuntime, batch: RegisteredBatch
) -> RegisteredBatch:
    return await asyncio.to_thread(LabRepository(runtime.core_writer).register, batch)


async def produce(
    runtime: ExecutionStoreRuntime,
    batch: RegisteredBatch,
    inputs: dict[str, Any],
    *,
    bound: int = _DEFINITION_BYTES,
    trial_ref: str = "trial-selected",
) -> ProducedGeneratedJob:
    return await GeneratedInputProducer(repository(runtime, bound=bound)).produce(
        batch,
        trial_ref,
        **inputs,
        max_recipe_bytes=_RECIPE_BYTES,
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )


def counts(runtime: ExecutionStoreRuntime) -> tuple[int, ...]:
    def read(writer: WriterConnection) -> tuple[int, ...]:
        (row,) = writer.query(
            "SELECT (SELECT COUNT(*) FROM learn_adapt_set),"
            "(SELECT COUNT(*) FROM strategy_version),(SELECT COUNT(*) FROM config),"
            "(SELECT COUNT(*) FROM learn_adapt_event),(SELECT COUNT(*) FROM event_outbox),"
            "(SELECT COUNT(*) FROM promotion_state),(SELECT COUNT(*) FROM promotion_record),"
            "(SELECT COUNT(*) FROM audit_log)"
        )
        values: list[int] = []
        for value in row:
            assert type(value) is int
            values.append(value)
        return tuple(values)

    return runtime.core_writer.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def original_batch_source() -> RegistrationSource:
    data = canonical_bytes(
        {"fixture": "synthetic original opaque batch source", "retained": "x" * 4096}
    )
    return RegistrationSource(
        kind="SYNTHETIC_ORIGINAL_BATCH_SOURCE",
        ref="synthetic:original-registered-batch-source",
        document_json=data.decode("ascii"),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def assert_selected_recipe(
    result: ProducedGeneratedJob, batch: RegisteredBatch, inputs: dict[str, Any]
) -> None:
    selected = batch.jobs[1]
    receipt = result.registration
    registration_record = receipt.registration
    recipe = result.recipe
    assert result.batch_id == batch.batch_id
    assert recipe.registered_batch_id == batch.batch_id
    assert recipe.registered_batch_source == batch.source
    assert recipe.max_episode_source_bytes == inputs.get("max_episode_source_bytes")
    assert recipe.job == selected
    assert selected.trial_ref == "trial-selected"
    assert recipe.strategy.job_sha256 == selected.digest()
    assert recipe.strategy.job_sha256 != batch.jobs[0].digest()
    assert recipe.definition == inputs["definition"]
    assert receipt.definition_bytes == inputs["definition"].content_bytes()
    assert registration_record.strategy_version_id == (
        "crp3_strategy@v1.0#" + inputs["definition"].content_sha256()[:8]
    )
    assert registration_record.origin_stage == "LAB"
    assert recipe.strategy.strategy_version_id == registration_record.strategy_version_id
    assert recipe.strategy.registration.kind == "STRATEGY_REGISTRATION"
    assert recipe.strategy.registration.ref == registration_record.strategy_version_id
    assert recipe.strategy.registration.document_json.encode("ascii") == (
        registration_record.canonical_bytes()
    )
    assert (
        recipe.strategy.registration.sha256
        == hashlib.sha256(registration_record.canonical_bytes()).hexdigest()
    )
    assert [(item.name, str(item.value)) for item in recipe.rule_version.params] == [
        ("arm_bars", "2"),
        ("clv_min", "0.7"),
        ("hold_max_bars", "60"),
        ("k_f", "0.25"),
        ("kappa", "3"),
        ("m_v", "1.5"),
        ("n", "20"),
        ("n_x", "10"),
        ("s_atr", "2"),
    ]
    assert recipe.rule_version == inputs["rule_versions"][0]
    assert recipe.rule_version.params == recipe.definition.param_values
    assert selected.parameters_sha256 == content_hash(recipe.rule_version.params)
    assert recipe.family_rule_spec == inputs["family_rule_spec"]
    assert recipe.family_rule_spec.sha256 == selected.experiment.rule_spec_sha256
    assert recipe.family_rule_spec.sha256 != recipe.definition.content_sha256()
    assert recipe.event_files == inputs["event_files"]
    assert recipe.event_streams == inputs["event_streams"]
    assert recipe.chunk_catalog_json == inputs["chunk_catalog_json"]
    assert recipe.archive_cache_bytes == 67_108_864
    assert recipe.authority == inputs["authority"]
    assert recipe.finance_json == inputs["finance_json"]
    for name in (
        "risk_limit_set_json",
        "plan_context_json",
        "feature_publications",
        "risk_publications",
        "execution_seed",
    ):
        assert getattr(recipe, name) == inputs[name]
    assert recipe.job.context.limit_set_hash == make_limits().content_hash
    assert result.input_bytes == recipe.canonical_bytes()
    assert result.input_sha256 == hashlib.sha256(result.input_bytes).hexdigest()
    assert (
        decode_generated_job(
            result.input_bytes,
            expected_job=selected,
            expected_sha256=result.input_sha256,
            max_bytes=_RECIPE_BYTES,
        )
        == recipe
    )
    with pytest.raises(ValueError, match="exact original JobSpec"):
        decode_generated_job(
            result.input_bytes,
            expected_job=batch.jobs[0],
            expected_sha256=result.input_sha256,
            max_bytes=_RECIPE_BYTES,
        )


async def test_original_full_registration_retains_selected_job_definition_and_rule_source(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    definitions = LearnAdaptRepository(runtime.core_writer)
    book = AdaptBook(definitions)
    before = runtime.core_writer.call(lambda writer: AuditLog(writer, runtime.clock).head())
    result = await produce(runtime, batch, inputs)
    assert_selected_recipe(result, batch, inputs)
    receipt, recipe = result.registration, result.recipe
    registration_record = receipt.registration
    assert (
        await repository(runtime).read(
            registration_record.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == receipt
    )
    assert await definitions.read_set(inputs["adaptation"].adapt_set_id, deadline_ns=_WAIT_NS) == (
        inputs["adaptation"],
        inputs["rule_versions"],
    )

    def original(writer: WriterConnection) -> None:
        require_full(writer)
        source = registration_record.rule_source
        assert writer.query(
            "SELECT definition_bytes,registration_json FROM strategy_version "
            "WHERE strategy_version_id=?",
            (registration_record.strategy_version_id,),
        ) == [
            (
                recipe.definition.content_bytes(),
                registration_record.canonical_bytes().decode("ascii"),
            )
        ]
        assert writer.query(
            "SELECT s.audit_seq,a.row_hash,a.ts_utc_ns FROM learn_adapt_set s "
            "JOIN audit_log a ON a.seq=s.audit_seq WHERE s.adapt_set_id=?",
            (recipe.adaptation.adapt_set_id,),
        ) == [(source.original_audit_sequence, source.original_record_hash, source.original_utc_ns)]
        assert source.rule_version_id == recipe.rule_version.rule_version_id
        assert (
            source.rule_version_sha256
            == hashlib.sha256(recipe.rule_version.canonical_bytes()).hexdigest()
        )
        audit = AuditLog(writer, runtime.clock)
        payload = audit.payload(source.original_audit_sequence)
        assert canonical_bytes(payload["original_source"]) == inputs["source_json"]
        assert payload["source_ref"] == inputs["source_ref"]
        assert payload["source_sha256"] == hashlib.sha256(inputs["source_json"]).hexdigest()
        assert canonical_bytes(payload["rule_versions"]) == canonical_bytes(
            tuple(rule.model_dump() for rule in inputs["rule_versions"])
        )
        assert writer.query(
            "SELECT action FROM audit_log WHERE seq>? ORDER BY seq", (before.sequence,)
        ) == [
            ("RULE_DEFINITIONS_RETAINED",),
            ("STRATEGY_REGISTERED",),
        ]
        assert writer.query("SELECT COUNT(*) FROM config") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM learn_adapt_event") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM promotion_state") == [(0,)]
        assert writer.query("SELECT COUNT(*) FROM promotion_record") == [(0,)]
        audit.verify()

    runtime.core_writer.call(original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert tuple(event.kind for event in runtime.outbox.read(after=0, limit=10)) == (
        "RULE_DEFINITIONS_RETAINED",
    )
    current = await definitions.capture(deadline_ns=_WAIT_NS)
    assert current.manifest is None
    assert current.config_version == 0
    assert current.event_sequence == 0
    assert book.view is None


async def test_real_registration_bound_failure_rolls_back_the_same_full_then_retries(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    before = counts(runtime)
    assert len(inputs["definition"].content_bytes()) > 1
    with pytest.raises(StrategyStoreError, match="STRATEGY_DEFINITION_SIZE_OR_STORAGE_REFUSED"):
        await produce(runtime, batch, inputs, bound=1)
    assert counts(runtime) == before
    assert (
        await LearnAdaptRepository(runtime.core_writer).read_set(
            inputs["adaptation"].adapt_set_id, deadline_ns=_WAIT_NS
        )
        is None
    )
    assert LabRepository(runtime.core_writer).get(batch.batch_id).result is None
    committed = await produce(runtime, batch, inputs)
    assert (
        await repository(runtime).read(
            committed.registration.registration.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == committed.registration
    )


async def test_retry_and_actual_writer_reopen_keep_original_bytes_receipt_and_audit(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    batch, inputs = producer_case()
    source = original_batch_source()
    batch = RegisteredBatch(**(dict(batch) | {"source": source}))
    batch = await registered_batch(runtime, batch)
    first = await produce(runtime, batch, inputs)
    assert first.recipe.registered_batch_source == source
    before = counts(runtime)
    assert await produce(runtime, batch, inputs) == first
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
        restored = await asyncio.to_thread(LabRepository(restarted.core_writer).get, batch.batch_id)
        assert restored.batch == batch
        assert restored.result is None
        after_startup = counts(restarted)
        replay = await produce(restarted, restored.batch, inputs)
        assert replay == first
        assert replay.input_bytes == first.input_bytes
        assert replay.recipe.registered_batch_source == restored.batch.source == source
        assert (
            replay.registration.registration.rule_source
            == first.registration.registration.rule_source
        )
        assert replay.registration.registration.registered_utc_ns == 100
        assert restarted.clock.now_utc_ns() == 200
        assert counts(restarted) == after_startup
        assert await LearnAdaptRepository(restarted.core_writer).read_set(
            inputs["adaptation"].adapt_set_id, deadline_ns=_WAIT_NS
        ) == (inputs["adaptation"], inputs["rule_versions"])
    finally:
        await asyncio.to_thread(restarted.close)


async def test_different_original_source_and_absent_batch_member_cannot_rewrite_custody(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    before = counts(runtime)
    with pytest.raises(GeneratedInputError, match="GENERATED_INPUT_ORIGINAL_BATCH_MEMBER_REQUIRED"):
        await produce(runtime, batch, inputs, trial_ref="not-a-registered-member")
    assert counts(runtime) == before
    original = await produce(runtime, batch, inputs)
    committed = counts(runtime)
    different_source = canonical_bytes({"fixture": "another original study document"})
    with pytest.raises(AdaptConflictError, match="ADAPT_DEFINITION_SET_SOURCE_CONFLICT"):
        await produce(runtime, batch, inputs | {"source_json": different_source})
    assert counts(runtime) == committed
    assert (
        await repository(runtime).read(
            original.registration.registration.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == original.registration
    )


async def test_recipe_admission_failure_rolls_back_native_registration_and_definition(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    before = counts(runtime)
    with pytest.raises(GeneratedInputError, match="GENERATED_INPUT_RECIPE_ALLOCATION_EXCEEDED"):
        await GeneratedInputProducer(repository(runtime)).produce(
            batch,
            "trial-selected",
            **inputs,
            max_recipe_bytes=1,
            deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
        )
    assert counts(runtime) == before
    assert (
        await LearnAdaptRepository(runtime.core_writer).read_set(
            inputs["adaptation"].adapt_set_id, deadline_ns=_WAIT_NS
        )
        is None
    )
    assert_selected_recipe(await produce(runtime, batch, inputs), batch, inputs)


async def test_original_batch_source_bytes_share_the_actual_core_recipe_admission_budget(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    inputs = inputs | {"max_episode_source_bytes": 32768}
    source = original_batch_source()
    batch = RegisteredBatch(**(dict(batch) | {"source": source}))
    batch = await registered_batch(runtime, batch)
    first = await produce(runtime, batch, inputs)
    assert first.recipe.registered_batch_source == batch.source == source
    assert first.recipe.max_episode_source_bytes == 32768
    assert first.input_sha256 == hashlib.sha256(first.input_bytes).hexdigest()
    before = counts(runtime)
    current = GeneratedInputProducer(repository(runtime))
    with pytest.raises(GeneratedInputError, match="GENERATED_INPUT_RECIPE_ALLOCATION_EXCEEDED"):
        await current.produce(
            batch,
            "trial-selected",
            **inputs,
            max_recipe_bytes=len(first.input_bytes) - 1,
            deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
        )
    assert counts(runtime) == before
    exact = await current.produce(
        batch,
        "trial-selected",
        **inputs,
        max_recipe_bytes=len(first.input_bytes),
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )
    assert exact.input_bytes == first.input_bytes
    assert exact.registration == first.registration
    assert counts(runtime) == before
    existing = await produce_existing(
        runtime,
        batch,
        inputs,
        strategy_version_id=first.registration.registration.strategy_version_id,
        adapt_set_id=inputs["adaptation"].adapt_set_id,
    )
    assert existing.input_bytes == first.input_bytes
    assert existing.recipe.max_episode_source_bytes == 32768


async def test_content_replay_keeps_original_definition_identity_metadata(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    first = await produce(runtime, batch, inputs)
    before = counts(runtime)
    definition = inputs["definition"]
    later = type(definition).model_validate(dict(definition) | {"change_class": "MINOR"})
    assert later.content_bytes() == definition.content_bytes()
    replay = await produce(runtime, batch, inputs | {"definition": later})
    assert replay == first
    assert replay.recipe.definition.change_class == "MAJOR"
    assert counts(runtime) == before


def stored_recipe(inputs: dict[str, Any]) -> GeneratedStudyRecipe:
    operands: dict[str, Any] = {
        field.name: _RECIPE_BYTES if field.name == "max_recipe_bytes" else inputs[field.name]
        for field in fields(GeneratedStudyRecipe)
    }
    return GeneratedStudyRecipe(**operands)


async def produce_existing(
    runtime: ExecutionStoreRuntime,
    batch: RegisteredBatch,
    inputs: dict[str, Any],
    *,
    strategy_version_id: str,
    adapt_set_id: str,
    trial_ref: str = "trial-selected",
) -> ProducedGeneratedJob:
    current = GeneratedInputProducer(repository(runtime))
    recipe = stored_recipe(inputs)
    deadline_ns = runtime.clock.monotonic_ns() + _WAIT_NS

    def read(writer: WriterConnection) -> ProducedGeneratedJob:
        with writer.transaction():
            return current.produce_existing_pending(
                writer,
                batch,
                trial_ref,
                strategy_version_id=strategy_version_id,
                adapt_set_id=adapt_set_id,
                recipe=recipe,
                deadline_ns=deadline_ns,
            )

    return await runtime.core_writer.run(read)


async def test_existing_pending_preserves_original_receipt_source_counts_and_timestamp(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    original = await produce(runtime, batch, inputs)
    receipt = original.registration
    assert isinstance(runtime.clock, ManualClock)
    runtime.clock.advance_ns(50)
    before = counts(runtime)

    recovered = await produce_existing(
        runtime,
        batch,
        inputs,
        strategy_version_id=receipt.registration.strategy_version_id,
        adapt_set_id=inputs["adaptation"].adapt_set_id,
    )

    assert recovered == original
    assert_selected_recipe(recovered, batch, inputs)
    assert recovered.registration.registration.rule_source == receipt.registration.rule_source
    assert recovered.registration.registration.registered_utc_ns == 100
    assert runtime.clock.now_utc_ns() == 150
    assert counts(runtime) == before
    assert (
        await repository(runtime).read(
            receipt.registration.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == receipt
    )


@pytest.mark.parametrize("missing", ["registration", "set", "batch-member"])
async def test_existing_pending_requires_real_registered_ids_and_original_batch_member(
    runtime: ExecutionStoreRuntime, missing: str
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    original = await produce(runtime, batch, inputs)
    before = counts(runtime)
    strategy_id = original.registration.registration.strategy_version_id
    selected_id = inputs["adaptation"].adapt_set_id
    expected = {
        "registration": "ORIGINAL_REGISTRATION_UNAVAILABLE",
        "set": "SELECTED_ADAPTATION_UNAVAILABLE",
        "batch-member": "ORIGINAL_BATCH_MEMBER_REQUIRED",
    }[missing]

    with pytest.raises(GeneratedInputError, match=expected):
        await produce_existing(
            runtime,
            batch,
            inputs,
            strategy_version_id="missing-original-registration"
            if missing == "registration"
            else strategy_id,
            adapt_set_id="ads_" + "9" * 26 if missing == "set" else selected_id,
            trial_ref="not-a-registered-member" if missing == "batch-member" else "trial-selected",
        )

    assert counts(runtime) == before


@pytest.mark.parametrize("include_original", [False, True])
async def test_existing_pending_requires_the_original_rule_in_the_actual_selected_set(
    runtime: ExecutionStoreRuntime, include_original: bool
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    original = await produce(runtime, batch, inputs)
    other_rules, _specs, other = crp3_catalogue_genesis(
        **registration(
            rule_version_id="rv_" + "8" * 26,
            adapt_set_id="ads_" + "8" * 26,
        )
    )
    if include_original:
        other = type(other).model_validate(
            dict(other)
            | {
                "challengers": (
                    ChallengerBinding(
                        lineage_id=inputs["definition"].lineage_id,
                        rule_version_ids=(inputs["rule_versions"][0].rule_version_id,),
                    ),
                ),
            }
        )
        other_rules = (*other_rules, *inputs["rule_versions"])
    await LearnAdaptRepository(runtime.core_writer).retain_definition_set(
        other,
        other_rules,
        source_ref="synthetic-other-retained-data-set",
        source_json=b'{"fixture":"independent source for another retained DATA set"}',
        deadline_ns=runtime.clock.monotonic_ns() + _WAIT_NS,
    )
    before = counts(runtime)
    expected = "SELECTED_RULE_NOT_SELECTED" if include_original else "SELECTED_RULE_UNAVAILABLE"

    with pytest.raises(GeneratedInputError, match=expected):
        await produce_existing(
            runtime,
            batch,
            inputs,
            strategy_version_id=original.registration.registration.strategy_version_id,
            adapt_set_id=other.adapt_set_id,
        )

    assert counts(runtime) == before
    assert (
        await repository(runtime).read(
            original.registration.registration.strategy_version_id, deadline_ns=_WAIT_NS
        )
        == original.registration
    )


async def test_existing_pending_keeps_the_original_full_parameter_vector_bound_to_its_job(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    original = await produce(runtime, batch, inputs)
    before = counts(runtime)

    with pytest.raises(ValueError, match="all original selected parameters"):
        await produce_existing(
            runtime,
            batch,
            inputs,
            strategy_version_id=original.registration.registration.strategy_version_id,
            adapt_set_id=inputs["adaptation"].adapt_set_id,
            trial_ref="trial-baseline",
        )

    assert counts(runtime) == before


async def test_existing_pending_keeps_the_callers_actual_physical_read_budget(
    runtime: ExecutionStoreRuntime,
) -> None:
    batch, inputs = producer_case()
    batch = await registered_batch(runtime, batch)
    original = await produce(runtime, batch, inputs)
    before = counts(runtime)
    current = GeneratedInputProducer(repository(runtime))
    recipe = stored_recipe(inputs)
    deadline_ns = runtime.clock.monotonic_ns() + _WAIT_NS

    def read(writer: WriterConnection) -> ProducedGeneratedJob:
        expired = False
        result: ProducedGeneratedJob | None = None

        def original_budget() -> None:
            if expired:
                raise TimeoutError("original caller read budget expired")

        def exercise_original_budget() -> None:
            nonlocal expired, result
            with writer.read_budget(original_budget):
                result = current.produce_existing_pending(
                    writer,
                    batch,
                    "trial-selected",
                    strategy_version_id=original.registration.registration.strategy_version_id,
                    adapt_set_id=inputs["adaptation"].adapt_set_id,
                    recipe=recipe,
                    deadline_ns=deadline_ns,
                )
                expired = True
                writer.check_read_budget()

        with writer.transaction():
            with pytest.raises(TimeoutError, match="original caller read budget expired"):
                exercise_original_budget()
            assert result is not None
            return result

    recovered = await runtime.core_writer.run(read)

    assert recovered == original
    assert counts(runtime) == before
