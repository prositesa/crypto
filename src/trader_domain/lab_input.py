"""Original inputs for P12's generated execution route, without recorded answers.

Registry receipts, authority and source pins are supplied DATA. This boundary
binds their declared identities and preserves their bytes; it does not register
a strategy, grant authority, inspect current code or compute execution results.
The original P10 and Lab financial constructors own their financial grammar.
"""

import hashlib
from typing import Literal, Self

from pydantic import StrictStr, model_validator

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import AdaptationSet, RuleVersion
from trader_domain.plan_intent import PLAN_ECONOMIC_FIELDS, PlanAuthority
from trader_domain.plan_vocab import BarFrame
from trader_domain.risk_intent import RiskBook, StrategyVersionId
from trader_domain.risk_records import Sha256Hex, content_hash
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venues import InstrumentKey


class GeneratedMarketBinding(LabModel):
    key: InstrumentKey
    reference_symbol: Ref
    timeframes: tuple[Timeframe, ...]

    @model_validator(mode="after")
    def _aggregate_frames(self) -> Self:
        accepted = {frame.value for frame in BarFrame if frame not in (BarFrame.NONE, BarFrame.M1)}
        if len(set(self.timeframes)) != len(self.timeframes) or any(
            frame.value not in accepted for frame in self.timeframes
        ):
            raise ValueError("generated aggregate frames are distinct native frames above 1m")
        return self


class GeneratedStrategyNamespace(LabModel):
    strategy_version_id: StrategyVersionId
    definition_sha256: Sha256Hex
    job_sha256: Sha256Hex
    registration: RegistrationSource

    @model_validator(mode="after")
    def _original_registration(self) -> Self:
        if (
            self.registration.kind != "STRATEGY_REGISTRATION"
            or self.registration.ref != self.strategy_version_id
        ):
            raise ValueError("generated strategy retains its original registration reference")
        return self


def _economic_fields(text: str) -> dict[str, object]:
    raw = text.encode("utf-8")
    value = loads_strict(raw)
    if (
        not isinstance(value, dict)
        or canonical_bytes(value) != raw
        or set(value) - PLAN_ECONOMIC_FIELDS
    ):
        raise ValueError("generated economics retain a canonical P10 economic object")
    return dict(value)


class GeneratedJobInput(LabModel):
    format: Literal["P12_GENERATED_V1"] = "P12_GENERATED_V1"
    job: JobSpec
    definition: CodeRuleDefinition
    rule_version: RuleVersion
    strategy: GeneratedStrategyNamespace
    adaptation: AdaptationSet
    manifest: DataManifest
    files: tuple[ManifestFile, ...]
    markets: tuple[GeneratedMarketBinding, ...]
    authority: PlanAuthority
    economics_json: StrictStr
    finance_json: StrictStr
    clock_origin_ns: Nanoseconds

    @model_validator(mode="after")
    def _original_inputs(self) -> Self:
        if self.job.context.book is not RiskBook.BACKTEST:
            raise ValueError("generated execution retains an original BACKTEST job")
        definition_hash = self.definition.content_sha256()
        if (
            definition_hash != self.job.experiment.rule_spec_sha256
            or definition_hash != self.strategy.definition_sha256
            or self.strategy.job_sha256 != self.job.digest()
        ):
            raise ValueError("generated definition and strategy namespace bind the exact job")
        version = self.rule_version
        if (
            version.rule_version_id != self.definition.rule_version_id
            or version.lineage_id != self.definition.lineage_id
            or version.change_class != self.definition.change_class
            or version.params != self.definition.param_values
            or content_hash(version.params) != self.job.parameters_sha256
        ):
            raise ValueError("generated rule version retains all original selected parameters")
        spec_hash = content_hash(self.definition.param_specs)
        if version.spec_hash != spec_hash or self.job.experiment.param_spec_sha256 != spec_hash:
            raise ValueError(
                "generated rule version and job retain the whole original registration"
            )
        if self.manifest.data_manifest_hash != self.job.context.data_manifest_hash or not set(
            self.manifest.labels
        ) <= set(self.job.context.labels):
            raise ValueError("generated market manifest matches the original result context")
        if len({item.name for item in self.files}) != len(self.files) or any(
            item not in self.manifest.files for item in self.files
        ):
            raise ValueError(
                "generated files are an exact distinct subset of the original manifest"
            )
        epochs = {epoch.key for epoch in self.manifest.epochs}
        if (
            len({market.key for market in self.markets}) != len(self.markets)
            or len({market.reference_symbol for market in self.markets}) != len(self.markets)
            or any(market.key not in epochs for market in self.markets)
        ):
            raise ValueError("generated market bindings retain actual declared epoch keys")
        if self.clock_origin_ns != self.job.experiment.window.start_ns:
            raise ValueError("generated replay clock starts at the original job window")
        self.economic_fields()
        return self

    def economic_fields(self) -> dict[str, object]:
        """Decode detached original P10 body values; missing values remain missing."""
        return _economic_fields(self.economics_json)


def decode_generated_job(
    data: bytes,
    *,
    expected_job: JobSpec,
    expected_sha256: str,
    max_bytes: int,
) -> GeneratedJobInput:
    """Read one admitted wire against Core's original job, hash and byte allocation."""
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("generated byte allocation is an explicit nonnegative integer")
    if type(data) is not bytes or len(data) > max_bytes:
        raise ValueError("generated input exceeds its admitted byte allocation")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("generated input differs from its original supplied digest")
    value = GeneratedJobInput.from_bytes(data)
    if value.canonical_bytes() != data or value.job != expected_job:
        raise ValueError("generated canonical input retains the exact original JobSpec")
    return value
