"""Original inputs for P12's generated execution route, without recorded answers.

Registry receipts, authority and source pins are supplied DATA. This boundary
binds their declared identities and preserves their bytes; it does not register
a strategy, grant authority, inspect current code or compute execution results.
The original P10 and Lab financial constructors own their financial grammar.
"""

import hashlib
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StrictInt, StrictStr, TypeAdapter, model_validator

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.latency_model import Profile
from trader_domain.learn_adapt import AdaptationSet, CellKey, RuleVersion
from trader_domain.native_wire import native_wire
from trader_domain.plan_eval import PlanContext, TriggerEvent
from trader_domain.plan_intent import PLAN_ECONOMIC_FIELDS, PlanAuthority, PlanIntentIds
from trader_domain.plan_vocab import BarFrame
from trader_domain.replay_events import ReplayEvent, event_order_key
from trader_domain.replay_merge import OrderKey
from trader_domain.risk_evaluate import AggregateContext, DerivedInputs, EvaluationPolicy
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import RiskBook, StrategyVersionId
from trader_domain.risk_records import ExactDecimal, Sha256Hex, content_hash, plain_object
from trader_domain.risk_replay import encode_derived_inputs, encode_evaluation_policy
from trader_domain.risk_state import RiskObservation
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_domain.venue_models import VenueCapabilities, VenueScope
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


class GeneratedFeaturePublication(LabModel):
    """An original native TriggerEvent publication, without a second event grammar."""

    before_event: OrderKey
    source_ref: Ref
    available_ns: Nanoseconds
    kind: Literal[
        "LastTrade",
        "BookTop",
        "MarkUpdate",
        "BarUpdate",
        "StreamGap",
        "FactUpdate",
        "StateUpdate",
        "GuardUpdate",
        "ClockTick",
    ]
    event_json: StrictStr

    @classmethod
    def capture(
        cls, *, before_event: OrderKey, source_ref: str, available_ns: int, event: TriggerEvent
    ) -> Self:
        """Retain one original native event and its publication coordinates."""
        return cls.model_validate(
            {
                "before_event": before_event,
                "source_ref": source_ref,
                "available_ns": available_ns,
                "kind": type(event).__name__,
                "event_json": native_wire(TypeAdapter(type(event)), event),
            }
        )


class GeneratedContextPublication(LabModel):
    """A native context observed at its actual boundary, including dynamic G8 operands."""

    before_event: OrderKey
    source_ref: Ref
    available_ns: Nanoseconds
    context_json: StrictStr

    @classmethod
    def capture(
        cls, *, before_event: OrderKey, source_ref: str, available_ns: int, context: PlanContext
    ) -> Self:
        return cls(
            before_event=before_event,
            source_ref=source_ref,
            available_ns=available_ns,
            context_json=native_wire(TypeAdapter(PlanContext), context),
        )


class GeneratedEconomicPublication(LabModel):
    """Original Core entry selection and policy terms at a native market boundary."""

    before_event: OrderKey
    source_ref: Ref
    available_ns: Nanoseconds
    entry_anchor: Annotated[ExactDecimal, Field(gt=0)]
    economics_json: StrictStr

    def economic_fields(self) -> dict[str, object]:
        return _economic_fields(self.economics_json)


class RiskSourcePublication(LabModel):
    """Original native snapshots; their codecs and internal observation times survive."""

    before_event: OrderKey
    source_ref: Ref
    available_ns: Nanoseconds
    inputs_json: StrictStr
    policy_json: StrictStr
    observation_json: StrictStr | None
    derived_json: StrictStr | None
    aggregate_json: StrictStr | None

    @classmethod
    def capture(  # noqa: PLR0913 -- Original native operands and their publication coordinates.
        cls,
        *,
        before_event: OrderKey,
        source_ref: str,
        available_ns: int,
        inputs: RiskInputs,
        policy: EvaluationPolicy,
        observation: RiskObservation | None,
        derived: DerivedInputs | None,
        aggregate: AggregateContext | None,
    ) -> Self:
        """Retain actual native operands without creating or renewing observations."""
        return cls(
            before_event=before_event,
            source_ref=source_ref,
            available_ns=available_ns,
            inputs_json=canonical_bytes(plain_object(inputs)).decode("ascii"),
            policy_json=encode_evaluation_policy(policy).decode("ascii"),
            observation_json=None
            if observation is None
            else canonical_bytes(plain_object(observation)).decode("ascii"),
            derived_json=None
            if derived is None
            else encode_derived_inputs(derived).decode("ascii"),
            aggregate_json=None
            if aggregate is None
            else canonical_bytes(aggregate.to_record()).decode("ascii"),
        )


class GeneratedExecutionSeed(LabModel):
    """Original execution configuration, before an intent/price/clock exists."""

    source_ref: Ref
    scope: VenueScope
    capabilities: VenueCapabilities
    max_slippage_bps: Annotated[ExactDecimal, Field(ge=0)]
    gtd_s: Annotated[StrictInt, Field(gt=0)]
    gtx_ttl_s: Annotated[StrictInt, Field(gt=0)]
    resting_allowed: StrictBool
    remainder_policy: RemainderPolicy
    protection_window_ns: Annotated[StrictInt, Field(gt=0)]
    attempt: Annotated[StrictInt, Field(ge=0, le=99)]
    slice: Nanoseconds
    revision: Nanoseconds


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


def _family_definition(
    source: RegistrationSource, definition: CodeRuleDefinition, expected_sha256: str
) -> None:
    """Associate a selected definition with the original family bytes, without changing them."""
    if source.sha256 != expected_sha256:
        raise ValueError("generated family rule bytes bind the original experiment")
    if source.kind != "CODE_RULE_DEFINITION":
        raise ValueError("generated family rule source kind is unsupported")
    original = loads_strict(source.document_json.encode("utf-8"))
    if not isinstance(original, dict):
        raise TypeError("generated family rule retains an original semantic object")
    if "param_values" not in original:
        raise ValueError("generated original family includes its full param_values")
    selected = definition.content_record()
    if canonical_bytes(
        {name: value for name, value in selected.items() if name != "param_values"}
    ) != (
        canonical_bytes({name: value for name, value in original.items() if name != "param_values"})
    ):
        raise ValueError("generated candidate retains the same original family semantics")


def _event_streams(streams: tuple[tuple[str, ...], ...], files: tuple[ManifestFile, ...]) -> None:
    names = tuple(name for stream in streams for name in stream)
    if (
        any(not stream for stream in streams)
        or len(names) != len(set(names))
        or set(names) != {item.name for item in files}
    ):
        raise ValueError("generated event channels cover every declared event file exactly once")


class GeneratedJobInput(LabModel):
    format: Literal["P12_GENERATED_V1"] = "P12_GENERATED_V1"
    registered_batch_id: Sha256Hex
    registered_batch_source: RegistrationSource | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    job: JobSpec
    definition: CodeRuleDefinition
    family_rule_spec: RegistrationSource
    rule_version: RuleVersion
    strategy: GeneratedStrategyNamespace
    adaptation: AdaptationSet
    selected_cell: CellKey
    manifest: DataManifest
    files: tuple[ManifestFile, ...]
    event_files: tuple[ManifestFile, ...]
    event_streams: tuple[tuple[Ref, ...], ...]
    chunk_catalog_json: StrictStr
    archive_cache_bytes: Annotated[StrictInt, Field(gt=0)]
    archive_max_file_bytes: Annotated[StrictInt, Field(gt=0)]
    archive_max_line_bytes: Annotated[StrictInt, Field(gt=0)]
    max_projections: Annotated[StrictInt, Field(gt=0)]
    max_plans: Annotated[StrictInt, Field(gt=0)]
    max_rule_observations: Annotated[StrictInt, Field(gt=0)]
    max_setups: Annotated[StrictInt, Field(gt=0)]
    max_risk_publications: Annotated[StrictInt, Field(gt=0)]
    max_risk_publication_bytes: Annotated[StrictInt, Field(gt=0)]
    max_episode_source_bytes: Annotated[StrictInt, Field(gt=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    markets: tuple[GeneratedMarketBinding, ...]
    authority: PlanAuthority
    economics_json: StrictStr
    finance_json: StrictStr
    risk_limit_set_json: StrictStr
    plan_context_json: StrictStr
    context_publications: tuple[GeneratedContextPublication, ...]
    economic_publications: tuple[GeneratedEconomicPublication, ...]
    feature_publications: tuple[GeneratedFeaturePublication, ...]
    risk_publications: tuple[RiskSourcePublication, ...]
    execution_seed: GeneratedExecutionSeed
    clock_origin_ns: Nanoseconds

    @model_validator(mode="after")
    def _original_inputs(self) -> Self:
        if self.job.context.book is not RiskBook.BACKTEST:
            raise ValueError("generated execution retains an original BACKTEST job")
        definition_hash = self.definition.content_sha256()
        if (
            definition_hash != self.strategy.definition_sha256
            or self.strategy.job_sha256 != self.job.digest()
        ):
            raise ValueError("generated definition and strategy namespace bind the exact job")
        _family_definition(
            self.family_rule_spec, self.definition, self.job.experiment.rule_spec_sha256
        )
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
        if self.selected_cell.lineage_id != self.definition.lineage_id or not any(
            row.cell == self.selected_cell for row in self.adaptation.cells
        ):
            raise ValueError("generated selected cell belongs to its original adaptation lineage")
        if self.manifest.data_manifest_hash != self.job.context.data_manifest_hash or not set(
            self.manifest.labels
        ) <= set(self.job.context.labels):
            raise ValueError("generated market manifest matches the original result context")
        for name, selected in (("files", self.files), ("event files", self.event_files)):
            if len({item.name for item in selected}) != len(selected) or any(
                item not in self.manifest.files for item in selected
            ):
                raise ValueError(
                    f"generated {name} are an exact distinct subset of the original manifest"
                )
        _event_streams(self.event_streams, self.event_files)
        if (
            not self.archive_max_line_bytes
            <= self.archive_max_file_bytes
            <= self.archive_cache_bytes
        ):
            raise ValueError("generated archive allocations require line <= file <= cache")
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


def generated_plan_intent_ids(
    packet: GeneratedJobInput, *, profile: Profile, event: ReplayEvent, occurrence: int
) -> PlanIntentIds:
    """Name one virtual opportunity after an actual FIRE, without a registry or clock claim."""
    namespace = packet.strategy
    opportunity = content_id(
        "opp_",
        plain_object(
            {
                "strategy_version_id": namespace.strategy_version_id,
                "definition_sha256": namespace.definition_sha256,
                "job_sha256": namespace.job_sha256,
                "profile": profile.value,
                "event_order_key": event_order_key(event),
                "source_ref": event.source_ref,
                "occurrence": occurrence,
            }
        ),
    )
    return PlanIntentIds(
        strategy_version_id=namespace.strategy_version_id,
        decision_id=packet.authority.reference,
        opportunity_id=opportunity,
        occurrence=occurrence,
    )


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
