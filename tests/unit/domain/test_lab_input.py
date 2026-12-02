"""Generated input custody using original P10/P12 constructors and synthetic DATA.

The registration receipt, source pins and authority are explicit synthetic test
records. They prove no native P16 registration, authority issuer, financial
execution, successful strategy or phase acceptance.
"""

import hashlib
import json
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.lab import make_job, make_manifest
from tests.unit.plans.test_catalogue import registration
from tests.unit.plans.test_plan_intent import intent_case
from tests.unit.plans.test_strategy_definition import definition_case
from trader.plans.catalogue import crp3_catalogue_genesis
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.lab_input import (
    GeneratedJobInput,
    GeneratedMarketBinding,
    GeneratedStrategyNamespace,
    decode_generated_job,
)
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RegistrationSource
from trader_domain.lab_vocab import ResultContext
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash

STRATEGY = "crp3_strategy@v1.0#1234abcd"
ECONOMICS = '{"evidence_refs":["original:economic-input"],"order_kind":"MARKET"}'
FINANCE = '{"original_finance_input":{"retained":["BASE","STRESS"]}}'


def original_values(*, trial_ref: str = "trial-original") -> dict[str, Any]:
    """Genuine record producers; the opaque receipt/finance document is synthetic."""
    version, specs, definition = definition_case()
    _versions, _specs, adaptation = crp3_catalogue_genesis(**registration())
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
    context = ResultContext.model_validate(
        template.context.model_dump() | {"data_manifest_hash": manifest.data_manifest_hash}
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
    return {
        "job": job,
        "definition": definition,
        "rule_version": version,
        "strategy": namespace,
        "adaptation": adaptation,
        "manifest": manifest,
        "files": (manifest.files[0],),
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


def test_file_subset_and_later_listing_do_not_claim_complete_window_coverage() -> None:
    values = original_values()
    value = GeneratedJobInput(**values)
    assert len(value.files) == 1
    assert len(value.manifest.files) == 2
    assert value.manifest.epochs[0].listed_from_ns > value.clock_origin_ns
    assert not value.manifest.epochs[0].listed_at(value.clock_origin_ns)
    no_files = GeneratedJobInput(**(values | {"files": ()}))
    assert no_files.files == ()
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
