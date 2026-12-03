"""Generated input custody using original P10/P12 constructors and synthetic DATA.

The registration receipt, source pins and authority are explicit synthetic test
records. They prove no native P16 registration, authority issuer, financial
execution, successful strategy or phase acceptance.
"""

import hashlib
import json
from decimal import Decimal
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.lab import make_job, make_manifest
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_plan_intent import intent_case
from tests.unit.plans.test_strategy_definition import definition_case
from tests.unit.risk.support import make_limits
from trader.plans.catalogue import crp3_catalogue_genesis, rule_definition
from trader_domain.brain_pack import RegimeBucket
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily
from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.lab_input import (
    GeneratedEconomicPublication,
    GeneratedExecutionSeed,
    GeneratedJobInput,
    GeneratedMarketBinding,
    GeneratedStrategyNamespace,
    decode_generated_job,
    generated_plan_intent_ids,
)
from trader_domain.lab_ledger import GridPoint, Registration
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RegistrationSource
from trader_domain.lab_vocab import ResultContext
from trader_domain.learn_adapt import CellKey, ParamValue, RuleVersion
from trader_domain.plan_eval import AdaptCell, CellState, CoverageFacts, PlanContext
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venue_models import VenueCapabilities, VenueScope
from trader_domain.venues import venue_of

STRATEGY = "crp3_strategy@v1.0#1234abcd"
ECONOMICS = '{"evidence_refs":["original:economic-input"],"order_kind":"MARKET"}'
FINANCE = '{"original_finance_input":{"retained":["BASE","STRESS"]}}'
CATALOG = '{"original_catalog_input":{"retained":["without","reinterpretation"]}}'
_ECONOMIC_PUBLICATION = (
    b'{"available_ns":10,"before_event":[10,9,"synthetic:venue","synthetic:epoch",1,'
    b'"synthetic:event"],"economics_json":"{\\"entry_price\\":\\"97\\"}",'
    b'"entry_anchor":"103","source_ref":"synthetic:original-entry-policy"}'
)


def original_values(*, trial_ref: str = "trial-original") -> dict[str, Any]:
    """Genuine record producers; the opaque receipt/finance document is synthetic."""
    version, specs, definition = definition_case()
    registration_values = registration()
    _versions, _specs, adaptation = crp3_catalogue_genesis(**registration_values)
    named_cell = CellKey(
        lineage_id=definition.lineage_id,
        family=ContractFamily.CRYPTO_PERPETUAL,
        regime_bucket=RegimeBucket.RANGE_NORMAL,
    )
    selected_cell = next(key for key in registration_values["regime_policy"] if key == named_cell)
    base = make_manifest()
    second = ManifestFile(
        name="bars/second.csv",
        sha256=hashlib.sha256(b"second original archive file\n").hexdigest(),
        size_bytes=len(b"second original archive file\n"),
        epoch_ids=base.files[0].epoch_ids,
        start_ns=base.files[0].start_ns,
        end_ns=base.files[0].end_ns,
    )
    manifest = DataManifest(
        epochs=base.epochs,
        files=tuple(sorted((*base.files, second), key=lambda item: item.name)),
        universes=base.universes,
        labels=base.labels,
    )
    template = make_job()
    limits = make_limits()
    context = ResultContext.model_validate(
        template.context.model_dump()
        | {
            "data_manifest_hash": manifest.data_manifest_hash,
            "limit_set_hash": limits.content_hash,
        }
    )
    experiment = ExperimentSpec.model_validate(
        template.experiment.model_dump()
        | {
            "rule_spec_sha256": definition.content_sha256(),
            "param_spec_sha256": content_hash(specs),
        }
    )
    job = JobSpec(
        experiment=experiment,
        trial_ref=trial_ref,
        parameters_sha256=content_hash(version.params),
        shard=template.shard,
        context=context,
    )
    receipt_data = canonical_bytes(
        {
            "fixture": "synthetic original P16 registration receipt",
            "strategy_version_id": STRATEGY,
            "original_native_fields": {"retained": ["without", "reinterpretation"]},
        }
    )
    receipt = RegistrationSource(
        kind="STRATEGY_REGISTRATION",
        ref=STRATEGY,
        document_json=receipt_data.decode("ascii"),
        sha256=hashlib.sha256(receipt_data).hexdigest(),
    )
    namespace = GeneratedStrategyNamespace(
        strategy_version_id=STRATEGY,
        definition_sha256=definition.content_sha256(),
        job_sha256=job.digest(),
        registration=receipt,
    )
    _plan, authority, _inputs, _ids = intent_case()
    family_data = definition.content_bytes()
    family = RegistrationSource(
        kind="CODE_RULE_DEFINITION",
        ref=definition.lineage_id,
        document_json=family_data.decode("ascii"),
        sha256=hashlib.sha256(family_data).hexdigest(),
    )
    scope = VenueScope(
        book=RiskBook.BACKTEST,
        venue_id=venue_of(manifest.epochs[0].key.segment),
        segment=manifest.epochs[0].key.segment,
    )
    context_data = TypeAdapter(PlanContext).dump_json(
        PlanContext(
            cell=AdaptCell(CellState.OFF, adaptation.adapt_set_id),
            cost=None,
            coverage=CoverageFacts((), frozenset(), "SYNTHETIC_UNIT", "SYNTHETIC_UNIT"),
        )
    )
    return {
        "registered_batch_id": hashlib.sha256(b"synthetic declared generated batch").hexdigest(),
        "job": job,
        "definition": definition,
        "family_rule_spec": family,
        "rule_version": version,
        "strategy": namespace,
        "adaptation": adaptation,
        "selected_cell": selected_cell,
        "manifest": manifest,
        "files": (manifest.files[0],),
        "event_files": (manifest.files[1],),
        "event_streams": ((manifest.files[1].name,),),
        "chunk_catalog_json": CATALOG,
        "archive_cache_bytes": 4_096,
        "archive_max_file_bytes": 2_048,
        "archive_max_line_bytes": 1_024,
        "max_projections": 64,
        "max_plans": 16,
        "max_rule_observations": 64,
        "max_setups": 16,
        "max_risk_publications": 64,
        "max_risk_publication_bytes": 4_096,
        "markets": (
            GeneratedMarketBinding(
                key=manifest.epochs[0].key,
                reference_symbol=manifest.epochs[0].key.symbol,
                timeframes=(Timeframe.H1,),
            ),
        ),
        "authority": authority,
        "economics_json": ECONOMICS,
        "finance_json": FINANCE,
        "risk_limit_set_json": canonical_bytes(limits.to_record()).decode("ascii"),
        "plan_context_json": canonical_bytes(loads_strict(context_data)).decode("ascii"),
        "context_publications": (),
        "economic_publications": (),
        "feature_publications": (),
        "risk_publications": (),
        "execution_seed": GeneratedExecutionSeed(
            source_ref="synthetic-unit-execution-config",
            scope=scope,
            capabilities=VenueCapabilities(scope=scope),
            max_slippage_bps=Decimal(0),
            gtd_s=900,
            gtx_ttl_s=900,
            resting_allowed=False,
            remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
            protection_window_ns=10,
            attempt=0,
            slice=0,
            revision=0,
        ),
        "clock_origin_ns": job.experiment.window.start_ns,
    }


def test_generated_input_retains_full_parameters_and_original_documents() -> None:
    value = GeneratedJobInput(**original_values())
    wire = value.canonical_bytes()
    decoded = decode_generated_job(
        wire,
        expected_job=value.job,
        expected_sha256=hashlib.sha256(wire).hexdigest(),
        max_bytes=len(wire),
    )
    assert decoded == value
    assert decoded.format == "P12_GENERATED_V1"
    assert [(row.name, str(row.value)) for row in decoded.rule_version.params] == [
        ("arm_bars", "2"),
        ("clv_min", "0.6"),
        ("hold_max_bars", "60"),
        ("k_f", "0.25"),
        ("kappa", "3"),
        ("m_v", "1.5"),
        ("n", "20"),
        ("n_x", "10"),
        ("s_atr", "2"),
    ]
    assert decoded.rule_version.params == decoded.definition.param_values
    assert decoded.job.parameters_sha256 == content_hash(decoded.rule_version.params)
    assert decoded.strategy.registration == value.strategy.registration
    assert decoded.strategy.registration.document_json == value.strategy.registration.document_json
    assert decoded.strategy.strategy_version_id == "crp3_strategy@v1.0#1234abcd"
    assert decoded.finance_json == FINANCE
    assert decoded.economics_json == ECONOMICS
    assert decoded.family_rule_spec == value.family_rule_spec
    assert decoded.event_files == value.event_files
    assert decoded.event_files[0].name == "bars/second.csv"
    assert decoded.chunk_catalog_json == CATALOG
    assert decoded.archive_cache_bytes == 4_096
    assert decoded.archive_max_file_bytes == 2_048
    assert decoded.archive_max_line_bytes == 1_024
    assert decoded.selected_cell == value.selected_cell


def test_absent_registered_batch_source_keeps_the_legacy_generated_wire() -> None:
    values = original_values()
    legacy = GeneratedJobInput(**values)
    explicit_none = GeneratedJobInput(
        **(values | {"registered_batch_source": None, "max_episode_source_bytes": None})
    )
    wire = legacy.canonical_bytes()
    payload = loads_strict(wire)
    assert isinstance(payload, dict)
    assert "registered_batch_source" not in payload
    assert "max_episode_source_bytes" not in payload
    assert explicit_none.canonical_bytes() == wire
    assert legacy.registered_batch_source is None
    assert legacy.max_episode_source_bytes is None
    assert legacy.registered_batch_id == values["registered_batch_id"]


@pytest.mark.parametrize("allocation", [0, -1, True, 1.5, "4096"])
def test_episode_source_allocation_is_an_independent_positive_native_integer(
    allocation: Any,
) -> None:
    with pytest.raises(ValidationError):
        GeneratedJobInput(**(original_values() | {"max_episode_source_bytes": allocation}))


def test_positive_episode_source_allocation_survives_the_original_canonical_wire() -> None:
    value = GeneratedJobInput(
        **(
            original_values()
            | {
                "max_episode_source_bytes": 4096,
                "max_risk_publication_bytes": 8192,
            }
        )
    )
    data = value.canonical_bytes()
    original = decode_generated_job(
        data,
        expected_job=value.job,
        expected_sha256=hashlib.sha256(data).hexdigest(),
        max_bytes=len(data),
    )
    assert original.max_episode_source_bytes == 4096
    assert original.max_risk_publication_bytes == 8192


def test_original_opaque_batch_source_roundtrips_inside_the_existing_hash_and_byte_limit() -> None:
    values = original_values()
    original = canonical_bytes({"retained": ["original", {"publication": 7}]})
    source = RegistrationSource(
        kind="SYNTHETIC_ORIGINAL_BATCH_SOURCE",
        ref="synthetic:original-batch-source",
        document_json=original.decode("ascii"),
        sha256=hashlib.sha256(original).hexdigest(),
    )
    legacy = GeneratedJobInput(**values)
    value = GeneratedJobInput(**(values | {"registered_batch_source": source}))
    wire = value.canonical_bytes()
    digest = hashlib.sha256(wire).hexdigest()
    decoded = decode_generated_job(
        wire, expected_job=value.job, expected_sha256=digest, max_bytes=len(wire)
    )
    assert decoded.registered_batch_source == source
    assert decoded.registered_batch_source is not None
    assert decoded.registered_batch_source.document_json.encode("ascii") == original
    assert decoded.registered_batch_source.sha256 == hashlib.sha256(original).hexdigest()
    assert decoded.registered_batch_id == legacy.registered_batch_id
    assert digest != hashlib.sha256(legacy.canonical_bytes()).hexdigest()
    with pytest.raises(ValueError, match="admitted byte allocation"):
        decode_generated_job(
            wire,
            expected_job=value.job,
            expected_sha256=digest,
            max_bytes=len(legacy.canonical_bytes()),
        )
    with pytest.raises(ValueError, match="original supplied digest"):
        decode_generated_job(
            wire,
            expected_job=value.job,
            expected_sha256=hashlib.sha256(legacy.canonical_bytes()).hexdigest(),
            max_bytes=len(wire),
        )


def test_file_subset_and_later_listing_do_not_claim_complete_window_coverage() -> None:
    values = original_values()
    value = GeneratedJobInput(**values)
    assert len(value.files) == 1
    assert len(value.manifest.files) == 2
    assert value.manifest.epochs[0].listed_from_ns > value.clock_origin_ns
    assert not value.manifest.epochs[0].listed_at(value.clock_origin_ns)
    no_files = GeneratedJobInput(**(values | {"files": (), "event_files": (), "event_streams": ()}))
    assert no_files.files == ()
    assert no_files.event_files == ()
    assert no_files.manifest == value.manifest


def test_economic_subset_stays_detached_and_missing_values_are_never_filled() -> None:
    value = GeneratedJobInput(**original_values())
    fields = value.economic_fields()
    assert fields == {"evidence_refs": ["original:economic-input"], "order_kind": "MARKET"}
    refs = fields["evidence_refs"]
    assert isinstance(refs, list)
    refs.append("consumer-local")
    assert value.economic_fields() == {
        "evidence_refs": ["original:economic-input"],
        "order_kind": "MARKET",
    }
    assert "entry_price" not in value.economic_fields()
    assert "now_utc_ns" not in value.economic_fields()
    assert value.economics_json == ECONOMICS


@pytest.mark.parametrize(
    "economics",
    [
        '{"order_kind": "MARKET"}',
        '["MARKET"]',
        '{"now_utc_ns":0}',
        '{"order_kind":0,"order_kind":1}',
    ],
)
def test_external_economics_uses_only_the_existing_canonical_p10_body(economics: str) -> None:
    with pytest.raises(ValidationError):
        GeneratedJobInput(**(original_values() | {"economics_json": economics}))


def test_another_original_job_namespace_cannot_be_attached_to_this_input() -> None:
    values = original_values()
    other = original_values(trial_ref="trial-other")
    with pytest.raises(ValidationError, match="namespace bind the exact job"):
        GeneratedJobInput(**(values | {"strategy": other["strategy"]}))


def test_generated_namespace_keeps_actual_strategy_id_syntax_and_receipt_reference() -> None:
    source = GeneratedJobInput(**original_values())
    with pytest.raises(ValidationError, match="strategy version id"):
        GeneratedStrategyNamespace(
            strategy_version_id=source.rule_version.rule_version_id,
            definition_sha256=source.strategy.definition_sha256,
            job_sha256=source.strategy.job_sha256,
            registration=source.strategy.registration,
        )
    other_id = "another_strategy@v1.0#1234abcd"
    other_data = canonical_bytes(
        {"fixture": "another synthetic original P16 receipt", "strategy_version_id": other_id}
    )
    other_receipt = RegistrationSource(
        kind="STRATEGY_REGISTRATION",
        ref=other_id,
        document_json=other_data.decode("ascii"),
        sha256=hashlib.sha256(other_data).hexdigest(),
    )
    with pytest.raises(ValidationError, match="original registration reference"):
        GeneratedStrategyNamespace(
            strategy_version_id=STRATEGY,
            definition_sha256=source.strategy.definition_sha256,
            job_sha256=source.strategy.job_sha256,
            registration=other_receipt,
        )


def test_decoder_rejects_hash_expected_job_noncanonical_wire_and_byte_shortfall() -> None:
    original = GeneratedJobInput(**original_values())
    wire = original.canonical_bytes()
    other = GeneratedJobInput(**original_values(trial_ref="trial-other"))
    with pytest.raises(ValueError, match="original supplied digest"):
        decode_generated_job(
            wire, expected_job=original.job, expected_sha256="0" * 64, max_bytes=len(wire)
        )
    with pytest.raises(ValueError, match="exact original JobSpec"):
        decode_generated_job(
            wire,
            expected_job=other.job,
            expected_sha256=hashlib.sha256(wire).hexdigest(),
            max_bytes=len(wire),
        )
    with pytest.raises(ValueError, match="byte allocation"):
        decode_generated_job(
            b"not JSON", expected_job=original.job, expected_sha256="0" * 64, max_bytes=1
        )
    with pytest.raises(ValueError, match="byte allocation"):
        decode_generated_job(
            wire,
            expected_job=original.job,
            expected_sha256=hashlib.sha256(wire).hexdigest(),
            max_bytes=len(wire) - 1,
        )
    pretty = json.dumps(loads_strict(wire), indent=2).encode("ascii")
    with pytest.raises(ValueError, match="exact original JobSpec"):
        decode_generated_job(
            pretty,
            expected_job=original.job,
            expected_sha256=hashlib.sha256(pretty).hexdigest(),
            max_bytes=len(pretty),
        )


def test_market_frames_are_explicit_and_a_generated_job_cannot_change_book() -> None:
    values = original_values()
    market = values["markets"][0]
    with pytest.raises(ValidationError, match="timeframes"):
        GeneratedMarketBinding(key=market.key, reference_symbol=market.reference_symbol)  # type: ignore[call-arg]
    with pytest.raises(ValidationError, match="above 1m"):
        GeneratedMarketBinding(
            key=market.key, reference_symbol=market.reference_symbol, timeframes=(Timeframe.M1,)
        )
    job = values["job"]
    paper_context = ResultContext.model_validate(
        job.context.model_dump() | {"book": RiskBook.PAPER}
    )
    paper_job = JobSpec(
        experiment=job.experiment,
        trial_ref=job.trial_ref,
        parameters_sha256=job.parameters_sha256,
        shard=job.shard,
        context=paper_context,
    )
    with pytest.raises(ValidationError, match="original BACKTEST job"):
        GeneratedJobInput(**(values | {"job": paper_job}))


def selected_candidates() -> tuple[GeneratedJobInput, ...]:
    """Two explicitly registered native candidate records, with synthetic namespace DATA.

    This consumer fixture does not generate a retune grid or claim its hash/order
    algorithm. Original P15 retune controls remain with that producer's owner.
    """
    values = original_values()
    original: CodeRuleDefinition = values["definition"]
    spec = next(row for row in original.param_specs if row.name == "m_v")
    baseline = {row.name: row for row in original.param_values}
    experiment, template = values["job"].experiment, values["job"]
    candidates = []
    for trial_ref, selected in (
        ("selected-125", Decimal("1.25")),
        ("selected-175", Decimal("1.75")),
    ):
        assert spec.contains(selected)
        params = (
            baseline["arm_bars"],
            baseline["clv_min"],
            baseline["hold_max_bars"],
            baseline["k_f"],
            baseline["kappa"],
            ParamValue(name="m_v", value=selected),
            baseline["n"],
            baseline["n_x"],
            baseline["s_atr"],
        )
        version = RuleVersion.model_validate(
            values["rule_version"].model_dump() | {"params": params}
        )
        definition = rule_definition(
            version,
            original.param_specs,
            strategy_id=original.strategy_id,
            major=original.major,
            minor=original.minor,
            source_pins=original.source_pins,
            n=20,
            timeframe=original.timeframe,
            side=original.side,
        )
        point = GridPoint(trial_ref=trial_ref, parameters_sha256=content_hash(version.params))
        job = JobSpec(
            experiment=experiment,
            trial_ref=point.trial_ref,
            parameters_sha256=point.parameters_sha256,
            context=template.context,
            shard=template.shard,
        )
        candidates.append((point, job, version, definition))
    registration = Registration(experiment=experiment, grid=tuple(row[0] for row in candidates))
    registration.require_jobs(tuple(row[1] for row in candidates))
    result = []
    for _point, job, version, definition in candidates:
        namespace = GeneratedStrategyNamespace(
            strategy_version_id=values["strategy"].strategy_version_id,
            definition_sha256=definition.content_sha256(),
            job_sha256=job.digest(),
            registration=values["strategy"].registration,
        )
        result.append(
            GeneratedJobInput(
                **(
                    values
                    | {
                        "job": job,
                        "definition": definition,
                        "rule_version": version,
                        "strategy": namespace,
                        "clock_origin_ns": job.experiment.window.start_ns,
                    }
                )
            )
        )
    return tuple(result)


def test_two_selected_full_parameter_definitions_share_only_the_original_family_hash() -> None:
    first, second = selected_candidates()
    assert len(first.definition.param_values) == 9
    assert len(first.definition.param_specs) == 8
    assert first.family_rule_spec == second.family_rule_spec
    assert first.job.experiment.rule_spec_sha256 == second.job.experiment.rule_spec_sha256
    assert first.definition.content_sha256() != second.definition.content_sha256()
    for value in (first, second):
        assert value.definition.content_sha256() != value.family_rule_spec.sha256
        assert value.definition.content_sha256() == value.strategy.definition_sha256
        assert value.family_rule_spec.sha256 == value.job.experiment.rule_spec_sha256
        assert value.job.parameters_sha256 == content_hash(value.rule_version.params)
        assert next(row.value for row in value.rule_version.params if row.name == "n") == 20
        wire = value.canonical_bytes()
        assert (
            decode_generated_job(
                wire,
                expected_job=value.job,
                expected_sha256=hashlib.sha256(wire).hexdigest(),
                max_bytes=len(wire),
            )
            == value
        )


def test_a_changed_nonparameter_semantic_is_not_the_original_family() -> None:
    value = selected_candidates()[0]
    changed = CodeRuleDefinition.model_validate(
        value.definition.model_dump() | {"n_choices": (10, 20)}
    )
    namespace = GeneratedStrategyNamespace(
        strategy_version_id=value.strategy.strategy_version_id,
        definition_sha256=changed.content_sha256(),
        job_sha256=value.job.digest(),
        registration=value.strategy.registration,
    )
    with pytest.raises(ValidationError, match="same original family semantics"):
        GeneratedJobInput(**(dict(value) | {"definition": changed, "strategy": namespace}))


def test_an_unsupported_original_family_kind_is_not_assigned_a_guessed_grammar() -> None:
    values = original_values()
    original = values["family_rule_spec"]
    other = RegistrationSource(
        kind="ANOTHER_ORIGINAL_RULE_KIND",
        ref=original.ref,
        document_json=original.document_json,
        sha256=original.sha256,
    )
    with pytest.raises(ValidationError, match="family rule source kind is unsupported"):
        GeneratedJobInput(**(values | {"family_rule_spec": other}))


@pytest.mark.parametrize("duplicate", [False, True])
def test_event_files_are_original_distinct_manifest_references(duplicate: bool) -> None:
    values = original_values()
    selected: tuple[ManifestFile, ...]
    if duplicate:
        selected = (values["event_files"][0],) * 2
    else:
        original = values["event_files"][0]
        selected = (
            ManifestFile.model_validate(
                original.model_dump() | {"name": "events/not-listed.jsonl"}
            ),
        )
    with pytest.raises(ValidationError, match="event files are an exact distinct subset"):
        GeneratedJobInput(**(values | {"event_files": selected}))


@pytest.mark.parametrize(
    "field",
    [
        "family_rule_spec",
        "event_files",
        "event_streams",
        "chunk_catalog_json",
        "archive_cache_bytes",
        "archive_max_file_bytes",
        "archive_max_line_bytes",
        "selected_cell",
        "risk_limit_set_json",
        "plan_context_json",
        "feature_publications",
        "risk_publications",
        "execution_seed",
    ],
)
def test_original_family_and_archive_inputs_are_mandatory(field: str) -> None:
    values = original_values()
    del values[field]
    with pytest.raises(ValidationError, match=field):
        GeneratedJobInput(**values)


@pytest.mark.parametrize("allocation", [0, -1, True, 1.5, "4096"])
def test_archive_cache_allocation_is_an_explicit_positive_integer(allocation: object) -> None:
    with pytest.raises(ValidationError, match="archive_cache_bytes"):
        GeneratedJobInput(**(original_values() | {"archive_cache_bytes": allocation}))


def test_event_channel_order_is_original_metadata_not_filename_sort_order() -> None:
    values = original_values()
    files = tuple(reversed(values["manifest"].files))
    streams = (tuple(item.name for item in files),)
    value = GeneratedJobInput(**(values | {"event_files": files, "event_streams": streams}))
    assert value.event_streams == streams
    assert value.event_streams[0] != tuple(sorted(value.event_streams[0]))


@pytest.mark.parametrize("fault", ["missing", "unknown", "duplicate", "empty"])
def test_event_channels_cover_original_files_once_without_inventing_groups(fault: str) -> None:
    values = original_values()
    name = values["event_files"][0].name
    streams = {
        "missing": (),
        "unknown": (("events/unknown.jsonl",),),
        "duplicate": ((name,), (name,)),
        "empty": ((name,), ()),
    }[fault]
    with pytest.raises(ValidationError, match="event channels cover every declared event file"):
        GeneratedJobInput(**(values | {"event_streams": streams}))


@pytest.mark.parametrize("field", ["archive_max_file_bytes", "archive_max_line_bytes"])
@pytest.mark.parametrize("allocation", [0, -1, True, 1.5, "64"])
def test_original_archive_read_caps_are_explicit_positive_integers(
    field: str, allocation: object
) -> None:
    with pytest.raises(ValidationError, match=field):
        GeneratedJobInput(**(original_values() | {field: allocation}))


@pytest.mark.parametrize(("line", "file"), [(2_049, 2_048), (1_024, 4_097)])
def test_original_archive_read_caps_fit_the_admitted_cache(line: int, file: int) -> None:
    with pytest.raises(ValidationError, match="line <= file <= cache"):
        GeneratedJobInput(
            **(original_values() | {"archive_max_line_bytes": line, "archive_max_file_bytes": file})
        )
    bounded = GeneratedJobInput(
        **(
            original_values()
            | {
                "archive_max_line_bytes": 4_096,
                "archive_max_file_bytes": 4_096,
            }
        )
    )
    assert bounded.archive_max_line_bytes == bounded.archive_max_file_bytes == 4_096


@pytest.mark.parametrize("wrong", ["lineage", "membership"])
def test_selected_cell_is_the_original_named_cell_for_the_definition(wrong: str) -> None:
    values = original_values()
    selected = values["selected_cell"]
    changes = (
        {"lineage_id": "another_lineage"} if wrong == "lineage" else {"regime_bucket": "UNKNOWN"}
    )
    other = CellKey.model_validate(selected.model_dump() | changes)
    with pytest.raises(ValidationError, match="selected cell belongs to its original adaptation"):
        GeneratedJobInput(**(values | {"selected_cell": other}))
    packet = GeneratedJobInput(**values)
    assert packet.selected_cell == selected
    assert packet.selected_cell.lineage_id == packet.definition.lineage_id
    assert any(row.cell == packet.selected_cell for row in packet.adaptation.cells)


def test_original_family_requires_selected_parameters_without_guessing_another_grammar() -> None:
    values = original_values()
    original = values["family_rule_spec"]
    record = loads_strict(original.document_json.encode("utf-8"))
    assert isinstance(record, dict)
    del record["param_values"]
    raw = canonical_bytes(record)
    family = RegistrationSource(
        kind=original.kind,
        ref=original.ref,
        document_json=raw.decode("ascii"),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    before = values["job"]
    experiment = ExperimentSpec.model_validate(
        before.experiment.model_dump() | {"rule_spec_sha256": family.sha256}
    )
    job = JobSpec.model_validate(before.model_dump() | {"experiment": experiment})
    original_namespace = values["strategy"]
    namespace = GeneratedStrategyNamespace(
        strategy_version_id=original_namespace.strategy_version_id,
        definition_sha256=original_namespace.definition_sha256,
        job_sha256=job.digest(),
        registration=original_namespace.registration,
    )
    with pytest.raises(ValidationError, match="original family includes its full param_values"):
        GeneratedJobInput(
            **(values | {"job": job, "strategy": namespace, "family_rule_spec": family})
        )


def test_generated_ids_preserve_original_registration_authority_and_occurrence() -> None:
    packet = GeneratedJobInput(**original_values())
    original_packet = packet.canonical_bytes()
    first = generated_plan_intent_ids(packet, occurrence=1)
    retry = generated_plan_intent_ids(packet, occurrence=1)
    assert first == retry
    assert first.strategy_version_id == packet.strategy.strategy_version_id
    assert first.decision_id == packet.authority.reference
    assert first.occurrence == 1
    assert first.opportunity_id is None
    assert packet.canonical_bytes() == original_packet


def test_generated_ids_keep_null_opportunity_across_jobs_and_original_occurrences() -> None:
    first = GeneratedJobInput(**original_values())
    second = GeneratedJobInput(**original_values(trial_ref="another-original-job"))
    ids = (
        generated_plan_intent_ids(first, occurrence=1),
        generated_plan_intent_ids(first, occurrence=2),
        generated_plan_intent_ids(second, occurrence=1),
    )
    assert all(row.opportunity_id is None for row in ids)
    assert all(row.decision_id == first.authority.reference for row in ids)
    assert all(row.strategy_version_id == first.strategy.strategy_version_id for row in ids)
    assert tuple(row.occurrence for row in ids) == (1, 2, 1)
    assert ids[0] == ids[2]


@pytest.mark.parametrize("occurrence", [-1, True])
def test_generated_ids_use_original_plan_intent_occurrence_validation(
    occurrence: int,
) -> None:
    packet = GeneratedJobInput(**original_values())
    with pytest.raises(ValidationError, match="occurrence"):
        generated_plan_intent_ids(packet, occurrence=occurrence)


def test_economic_publication_keeps_the_exact_legacy_anchor_wire() -> None:
    row = GeneratedEconomicPublication.model_validate_json(_ECONOMIC_PUBLICATION, strict=True)
    assert row.entry_anchor == Decimal(103)
    assert row.economic_fields() == {"entry_price": "97"}
    assert row.canonical_bytes() == _ECONOMIC_PUBLICATION


def test_economic_publication_omits_absent_anchor_without_filling_a_price() -> None:
    original = loads_strict(_ECONOMIC_PUBLICATION)
    assert isinstance(original, dict)
    del original["entry_anchor"]
    expected = canonical_bytes(original)
    omitted = GeneratedEconomicPublication.model_validate_json(expected, strict=True)
    explicit_none = GeneratedEconomicPublication.model_validate_json(
        canonical_bytes(original | {"entry_anchor": None}), strict=True
    )
    assert omitted.entry_anchor is None
    assert explicit_none.entry_anchor is None
    assert omitted.canonical_bytes() == expected
    assert explicit_none.canonical_bytes() == expected
    assert "entry_anchor" not in omitted.model_dump(mode="json")
    assert omitted.economic_fields() == {"entry_price": "97"}


@pytest.mark.parametrize("anchor", ["0", "-1"])
def test_supplied_economic_anchor_still_uses_original_positive_decimal_bounds(anchor: str) -> None:
    original = loads_strict(_ECONOMIC_PUBLICATION)
    assert isinstance(original, dict)
    with pytest.raises(ValidationError, match="entry_anchor"):
        GeneratedEconomicPublication.model_validate_json(
            canonical_bytes(original | {"entry_anchor": anchor}), strict=True
        )
