"""LE2 closed adaptation candidates and the shared ParamSpec (pure L0).

Learning PLAN3.1, C7/C12/C23, LE2. Immutable sorted binding tuples replace mutable
maps inside frozen values. apply_change constructs a candidate plus an audit record;
it does not publish, persist or authenticate anything. Core Class S/AdaptActivator
must validate real gate/evidence/history/UID/config inputs before runtime effect.
L10/L11/L12 lack admitted typed suppliers and are explicitly refused here.
"""

from collections.abc import Mapping
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import ModelId
from trader_domain.brain_pack import RegimeBucket
from trader_domain.canonical_json import content_id
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import Symbol
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_records import LearningRawDecimal, LearningRecordDecimal, Share
from trader_domain.learn_stats import LEARN_CTX
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode
from trader_domain.risk_records import Sha256Hex

D = Decimal
Factor = Annotated[LearningRawDecimal, Field(ge=0, le=1)]
Tercile = Annotated[StrictInt, Field(ge=1, le=3)]
MAX_CHALLENGERS = 8  # C12 maximum; actual configured K must be qualified by Core.
SYMBOL_MAX_NS = 14 * 86_400_000_000_000
IdBody = r"[0-9A-HJKMNP-TV-Z]{26}$"
RuleId = Annotated[Ref, Field(pattern=r"^rv_" + IdBody)]
AdaptId = Annotated[Ref, Field(pattern=r"^ads_" + IdBody)]
ChangeId = Annotated[Ref, Field(pattern=r"^chg_" + IdBody)]
ProposalId = Annotated[Ref, Field(pattern=r"^prp_" + IdBody)]
VersionLabel = Annotated[Ref, Field(pattern=r"^v[0-9]+\.[0-9]+(?:\.[0-9]+)?$")]


class ParamSpec(LabModel):
    """The ONE common numeric spec; existing strategy/trigger grammar is unchanged."""

    name: Ref
    lo: LearningRawDecimal
    hi: LearningRawDecimal
    grid_step: Annotated[LearningRawDecimal, Field(gt=0)]
    default: LearningRawDecimal
    direction_when_raised: Direction
    frequency_proxy: StrictBool

    @model_validator(mode="after")
    def _grid(self) -> Self:
        if self.lo > self.hi or not self.contains(self.default):
            raise ValueError("ParamSpec bounds/default are on the declared grid")
        if self.direction_when_raised is Direction.MIXED:
            raise ValueError("one numeric parameter has a single registered direction")
        return self

    def contains(self, value: Decimal) -> bool:
        checked = ParamValue(name=self.name, value=value)
        return (
            self.lo <= checked.value <= self.hi
            and (
                (Fraction(checked.value) - Fraction(self.lo)) / Fraction(self.grid_step)
            ).denominator
            == 1
        )


class ParamValue(LabModel):
    name: Ref
    value: LearningRawDecimal


class VersionResults(LabModel):
    """M36/LR21 computed result pointers; absent stages remain explicit unknown."""

    backtest_result_ref: Ref | None
    out_of_sample_result_ref: Ref | None
    paper_result_ref: Ref | None
    shadow_result_ref: Ref | None
    live_result_ref: Ref | None


class RuleVersion(LabModel):
    rule_version_id: RuleId
    version_label: VersionLabel
    release_id: Ref
    lineage_id: Ref
    parent_rule_version_id: RuleId | None
    change_class: Literal["MAJOR", "MINOR"]
    params: tuple[ParamValue, ...]
    spec_hash: Sha256Hex
    objective_ref: Ref
    setup_ref: Ref
    universe_ref: Ref
    hypothesis_ref: Ref
    risk_plan_ref: Ref
    invalidation_ref: Ref
    created_utc_ns: Nanoseconds
    evidence_refs: tuple[Ref, ...]
    change_reason: ReasonCode
    change_refs: tuple[Ref, ...]
    created_by_ref: Ref
    results: VersionResults
    risk_characteristics_ref: Ref | None
    supported_regimes: tuple[RegimeBucket, ...]
    known_weakness_refs: tuple[Ref, ...]
    stage_record_refs: tuple[Ref, ...]

    @model_validator(mode="after")
    def _params(self) -> Self:
        names = tuple(x.name for x in self.params)
        if names != tuple(sorted(set(names))):
            raise ValueError("rule parameters are distinct in sorted name order")
        if self.parent_rule_version_id == self.rule_version_id:
            raise ValueError("a rule version cannot parent itself")
        if self.change_class == "MINOR" and self.parent_rule_version_id is None:
            raise ValueError("a minor rule version names its parent")
        if len(set(self.supported_regimes)) != len(self.supported_regimes):
            raise ValueError("supported regimes occur once; empty means unspecified, not all")
        return self


class CellKey(LabModel):
    lineage_id: Ref
    family: ContractFamily
    regime_bucket: RegimeBucket | Literal["UNKNOWN"]

    def ordering_key(self) -> tuple[str, str, str]:
        return self.lineage_id, self.family.value, self.regime_bucket


class RuleState(StrEnum):
    ACTIVE = "ACTIVE"
    THROTTLED = "THROTTLED"
    OFF = "OFF"
    PROBATION = "PROBATION"
    RETIRED = "RETIRED"


STATE_FACTOR: Final[Mapping[RuleState, Decimal]] = MappingProxyType(
    {
        RuleState.ACTIVE: D(1),
        RuleState.THROTTLED: D("0.5"),
        RuleState.OFF: D(0),
        RuleState.PROBATION: D("0.5"),
        RuleState.RETIRED: D(0),
    }
)
# PLAN 5.4 exactly (LE6 follows it): every legal rule-state move with its direction. THROTTLED
# recovers straight to ACTIVE; OFF recovers only to half-size PROBATION (C14); RETIRED is final
# (a retired lineage returns only as a new version). A missing pair is not a 5.4 transition: it
# classifies as LOOSEN (G1, like an unregistered key) and apply_change refuses it.
RULE_STATE_TRANSITIONS: Final[Mapping[tuple[RuleState, RuleState], Direction]] = MappingProxyType(
    {
        (RuleState.ACTIVE, RuleState.THROTTLED): Direction.TIGHTEN,
        (RuleState.ACTIVE, RuleState.OFF): Direction.TIGHTEN,
        (RuleState.ACTIVE, RuleState.RETIRED): Direction.TIGHTEN,
        (RuleState.THROTTLED, RuleState.ACTIVE): Direction.LOOSEN,
        (RuleState.THROTTLED, RuleState.OFF): Direction.TIGHTEN,
        (RuleState.THROTTLED, RuleState.RETIRED): Direction.TIGHTEN,
        (RuleState.OFF, RuleState.PROBATION): Direction.LOOSEN,
        (RuleState.OFF, RuleState.RETIRED): Direction.TIGHTEN,
        (RuleState.PROBATION, RuleState.ACTIVE): Direction.LOOSEN,
        (RuleState.PROBATION, RuleState.OFF): Direction.TIGHTEN,
        (RuleState.PROBATION, RuleState.RETIRED): Direction.TIGHTEN,
    }
)


class CellBinding(LabModel):
    cell: CellKey
    state: RuleState
    m_state: Factor
    m_regime: Factor

    @model_validator(mode="after")
    def _discrete(self) -> Self:
        if self.m_state != STATE_FACTOR[self.state] or self.m_regime not in (D(0), D("0.5"), D(1)):
            raise ValueError("state/regime factors use their exact discrete sets")
        return self


class ChampionBinding(LabModel):
    lineage_id: Ref
    rule_version_id: RuleId


class ChallengerBinding(LabModel):
    """Registered challengers of one lineage; a lineage without any is simply not listed."""

    lineage_id: Ref
    rule_version_ids: Annotated[tuple[RuleId, ...], Field(min_length=1, max_length=MAX_CHALLENGERS)]

    @model_validator(mode="after")
    def _unique(self) -> Self:
        if self.rule_version_ids != tuple(sorted(set(self.rule_version_ids))):
            raise ValueError("challenger versions occur once in sorted order")
        return self


class ExecBinding(LabModel):
    family: ContractFamily
    tercile: Tercile
    m: Factor

    @model_validator(mode="after")
    def _discrete(self) -> Self:
        if self.m not in (D("0.5"), D(1)):
            raise ValueError("execution factor is 0.5 or 1")
        return self


class SymbolThrottle(LabModel):
    symbol: Symbol
    m: Factor
    until_ns: Nanoseconds

    @model_validator(mode="after")
    def _discrete(self) -> Self:
        if self.m not in (D(0), D("0.5"), D(1)):
            raise ValueError("symbol factor is 0, 0.5 or 1")
        return self


class AdaptationSet(LabModel):
    schema_version: Literal[1] = 1
    adapt_set_id: AdaptId
    release_id: Ref
    parent_ads_id: AdaptId | None
    champions: tuple[ChampionBinding, ...]
    challengers: tuple[ChallengerBinding, ...]
    cells: tuple[CellBinding, ...]
    m_exec: tuple[ExecBinding, ...]
    symbol_throttles: tuple[SymbolThrottle, ...]
    brain_weights_ref: Annotated[Ref, Field(pattern=r"^ws_" + IdBody)]
    brain_calibration_ref: Annotated[Ref, Field(pattern=r"^cs_" + IdBody)]
    routing_ref: Ref
    cost_model_version: Ref
    created_utc_ns: Nanoseconds
    change_ids: tuple[ChangeId, ...]

    @model_validator(mode="after")
    def _bindings(self) -> Self:
        keys: tuple[tuple[object, ...], ...] = (
            tuple(x.lineage_id for x in self.champions),
            tuple(x.lineage_id for x in self.challengers),
            tuple(x.cell.ordering_key() for x in self.cells),
            tuple((x.family.value, x.tercile) for x in self.m_exec),
            tuple(x.symbol for x in self.symbol_throttles),
        )
        for key in keys:
            if len(set(key)) != len(key):
                raise ValueError("manifest bindings are distinct")
        # Separate comparisons keep the key domains typed and deterministic.
        if (
            tuple(x.lineage_id for x in self.champions)
            != tuple(sorted(x.lineage_id for x in self.champions))
            or tuple(x.lineage_id for x in self.challengers)
            != tuple(sorted(x.lineage_id for x in self.challengers))
            or tuple(x.cell.ordering_key() for x in self.cells)
            != tuple(sorted(x.cell.ordering_key() for x in self.cells))
            or tuple((x.family.value, x.tercile) for x in self.m_exec)
            != tuple(sorted((x.family.value, x.tercile) for x in self.m_exec))
            or tuple(x.symbol for x in self.symbol_throttles)
            != tuple(sorted(x.symbol for x in self.symbol_throttles))
        ):
            raise ValueError("manifest bindings have canonical key order")
        if (
            len(set(self.change_ids)) != len(self.change_ids)
            or self.parent_ads_id == self.adapt_set_id
        ):
            raise ValueError("manifest ancestry and change identities do not repeat")
        champions = {x.lineage_id: x.rule_version_id for x in self.champions}
        if any(champions.get(x.lineage_id) in x.rule_version_ids for x in self.challengers):
            raise ValueError("the incumbent is not its own challenger")
        return self


class EvidenceSnapshot(LabModel):
    snapshot_id: Annotated[Ref, Field(pattern=r"^evs_" + IdBody)]
    release_id: Ref
    n: Nanoseconds
    n_eff: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    statistic: LearningRecordDecimal | None
    threshold: LearningRecordDecimal | None
    e_value: Annotated[LearningRecordDecimal, Field(ge=0)] | None
    alpha_j: Share | None
    j: Nanoseconds | None
    cs_lower: LearningRecordDecimal | None
    cs_upper: LearningRecordDecimal | None
    concentration_report_ref: Ref | None
    excluded_counts: tuple[tuple[Ref, Nanoseconds], ...]
    window_start_ns: Nanoseconds
    window_end_ns: Nanoseconds

    @model_validator(mode="after")
    def _window(self) -> Self:
        if self.window_end_ns < self.window_start_ns:
            raise ValueError("evidence window is ordered")
        if (
            self.cs_lower is not None
            and self.cs_upper is not None
            and self.cs_lower > self.cs_upper
        ):
            raise ValueError("confidence bounds are ordered")
        names = tuple(key for key, _ in self.excluded_counts)
        if names != tuple(sorted(set(names))):
            raise ValueError("excluded counts use distinct sorted reasons")
        return self


class Proposer(LabModel):
    kind: Literal["CODE", "AI", "HUMAN"]
    provider: ProviderId | None
    model: ModelId | None
    cli_version: Ref | None
    episode_ref: Ref | None
    actor_ref: Ref

    @model_validator(mode="after")
    def _provenance(self) -> Self:
        ai = (self.provider, self.model, self.cli_version, self.episode_ref)
        if self.kind == "AI" and any(x is None for x in ai):
            raise ValueError("an AI proposal records provider/model/CLI/episode provenance")
        if self.kind != "AI" and any(x is not None for x in ai):
            raise ValueError("CODE/HUMAN never impersonate an AI episode")
        return self


class ParamChange(LabModel):
    kind: Literal["PARAM"] = "PARAM"
    rule_version_id: RuleId
    new_rule_version_id: RuleId
    new_version_label: VersionLabel
    name: Ref
    old: LearningRawDecimal
    new: LearningRawDecimal
    predicted_frequency_before: Annotated[LearningRawDecimal, Field(gt=0)] | None
    predicted_frequency_after: Annotated[LearningRawDecimal, Field(ge=0)] | None


class CellChange(LabModel):
    kind: Literal["CELL"] = "CELL"
    cell: CellKey
    field: Literal["STATE", "REGIME"]
    old: Factor
    new: Factor
    old_state: RuleState | None
    new_state: RuleState | None

    @model_validator(mode="after")
    def _state(self) -> Self:
        if (self.field == "STATE") != (self.new_state is not None) or (self.field == "STATE") != (
            self.old_state is not None
        ):
            raise ValueError("only a state change carries its exact new state")
        if (
            self.old_state is not None
            and self.new_state is not None
            and (
                self.old != STATE_FACTOR[self.old_state] or self.new != STATE_FACTOR[self.new_state]
            )
        ):
            raise ValueError("a state change carries the exact factors of its two states")
        return self


class ExecChange(LabModel):
    kind: Literal["EXEC"] = "EXEC"
    family: ContractFamily
    tercile: Tercile
    old: Factor
    new: Factor


class SymbolChange(LabModel):
    kind: Literal["SYMBOL"] = "SYMBOL"
    symbol: Symbol
    old: Factor
    new: Factor
    until_ns: Nanoseconds


class RefChange(LabModel):
    """Closed reference slots; their actual supplier/gate semantics remain Core-owned."""

    kind: Literal["REF"] = "REF"
    slot: Literal["WEIGHTS", "CALIBRATION", "ROUTING", "COST", "CHAMPION"]
    lineage_id: Ref | None
    old: Ref
    new: Ref

    @model_validator(mode="after")
    def _lineage(self) -> Self:
        if (self.slot == "CHAMPION") != (self.lineage_id is not None):
            raise ValueError("only a champion reference is lineage-scoped")
        return self


type ChangePayload = Annotated[
    ParamChange | CellChange | ExecChange | SymbolChange | RefChange, Field(discriminator="kind")
]

# Numeric parameter directions live in ParamSpec. Unknown keys always fail toward LOOSEN.
DIRECTION_REGISTER: Final[Mapping[str, Direction]] = MappingProxyType(
    {
        "WEIGHTS": Direction.NEUTRAL,
        "ROUTING": Direction.NEUTRAL,
        "CALIBRATION": Direction.LOOSEN,
        "COST": Direction.LOOSEN,
        "CHAMPION": Direction.LOOSEN,
    }
)


class Proposal(LabModel):
    proposal_id: ProposalId
    release_id: Ref
    before_hash: Sha256Hex
    layer: LearnLayer
    payload: ChangePayload
    declared_direction: Direction
    kind: ChangeKind
    reason_code: ReasonCode
    evidence: EvidenceSnapshot
    proposer: Proposer
    gate_verdict_ref: Ref | None
    human_confirmation_ref: Ref | None
    approver_ref: Ref
    effect_ns: Nanoseconds
    cooldown_until_ns: Nanoseconds
    probation_until_ns: Nanoseconds
    armed_trigger_refs: tuple[Ref, ...]
    freeze: FreezeMode | None
    policy_hash: Sha256Hex


class ChangeRecord(LabModel):
    change_id: ChangeId
    release_id: Ref
    proposal_id: ProposalId
    kind: ChangeKind
    layer: LearnLayer
    scope: ChangePayload
    direction: Direction
    before_hash: Sha256Hex
    after_hash: Sha256Hex
    reason_code: ReasonCode
    evidence: EvidenceSnapshot
    stage: Literal["CANDIDATE"] = "CANDIDATE"
    proposer: Proposer
    approver_ref: Ref
    effect_ns: Nanoseconds
    cooldown_until_ns: Nanoseconds
    probation_until_ns: Nanoseconds
    armed_trigger_refs: tuple[Ref, ...]
    freeze: FreezeMode
    policy_hash: Sha256Hex
    gate_verdict_ref: Ref | None
    human_confirmation_ref: Ref | None


def _param_direction(payload: ParamChange, specs: tuple[ParamSpec, ...]) -> Direction:
    p = ParamChange.model_validate(payload)
    lookup = {x.name: ParamSpec.model_validate(x) for x in specs}
    if len(lookup) != len(specs):
        raise ValueError("ParamSpec names are unique")
    spec = lookup.get(p.name)
    if p.old == p.new:
        result = Direction.NEUTRAL
    elif spec is None:
        result = Direction.LOOSEN
    elif p.new > p.old or spec.direction_when_raised is Direction.NEUTRAL:
        result = spec.direction_when_raised
    else:
        result = (
            Direction.LOOSEN
            if spec.direction_when_raised is Direction.TIGHTEN
            else Direction.TIGHTEN
        )
    return result


def _factor_direction(payload: CellChange | ExecChange | SymbolChange) -> Direction:
    checked = type(payload).model_validate(payload)
    if (
        isinstance(checked, CellChange)
        and checked.old_state is not None
        and checked.new_state is not None
    ):
        # Only a STATE change carries states; its direction is the 5.4 row, never the factors.
        return RULE_STATE_TRANSITIONS.get((checked.old_state, checked.new_state), Direction.LOOSEN)
    return (
        Direction.TIGHTEN
        if checked.new < checked.old
        else Direction.LOOSEN
        if checked.new > checked.old
        else Direction.NEUTRAL
    )


def classify_change(
    payload: ChangePayload,
    specs: tuple[ParamSpec, ...] = (),
    register: Mapping[str, Direction] = DIRECTION_REGISTER,
) -> Direction:
    """No external declared label can turn an unregistered change into NEUTRAL."""
    if isinstance(payload, ParamChange):
        result = _param_direction(payload, specs)
    elif isinstance(payload, CellChange | ExecChange | SymbolChange):
        result = _factor_direction(payload)
    elif isinstance(payload, RefChange):
        checked = RefChange.model_validate(payload)
        result = (
            Direction.NEUTRAL
            if checked.old == checked.new
            else register.get(checked.slot, Direction.LOOSEN)
        )
        if type(result) is not Direction:
            raise TypeError("direction register contains native Direction values")
    else:
        raise TypeError("change payload must be an admitted native type")
    return result


def _layer_of(payload: ChangePayload) -> LearnLayer:
    if isinstance(payload, ParamChange):
        return LearnLayer.RULE_PARAM
    if isinstance(payload, CellChange):
        return LearnLayer.RULE_STATE if payload.field == "STATE" else LearnLayer.REGIME_PREFERENCE
    if isinstance(payload, ExecChange):
        return LearnLayer.COST_MODEL
    if isinstance(payload, SymbolChange):
        return LearnLayer.SYMBOL_THROTTLE
    return {
        "WEIGHTS": LearnLayer.BRAIN_WEIGHT,
        "CALIBRATION": LearnLayer.BRAIN_CALIBRATION,
        "ROUTING": LearnLayer.ROUTING,
        "COST": LearnLayer.COST_MODEL,
        "CHAMPION": LearnLayer.STRATEGY_VERSION,
    }[payload.slot]


def build_parameter_rule_version(  # noqa: PLR0913 -- Original version identity, selection and provenance are independent inputs.
    *,
    rule_version_id: RuleId,
    version_label: VersionLabel,
    change_class: Literal["MAJOR", "MINOR"],
    parent: RuleVersion,
    parameters: tuple[ParamValue, ...],
    release_id: Ref,
    created_utc_ns: Nanoseconds,
    evidence_refs: tuple[Ref, ...],
    change_reason: ReasonCode,
    change_refs: tuple[Ref, ...],
    created_by_ref: Ref,
) -> RuleVersion:
    """Construct candidate DATA with original parent semantics and unknown stage results.

    Callers supply the actual identity, admitted parameter selection and source
    provenance. This constructor publishes no manifest, activation or effect.
    """
    return RuleVersion(
        rule_version_id=rule_version_id,
        version_label=version_label,
        release_id=release_id,
        lineage_id=parent.lineage_id,
        parent_rule_version_id=parent.rule_version_id,
        params=parameters,
        change_class=change_class,
        spec_hash=parent.spec_hash,
        objective_ref=parent.objective_ref,
        setup_ref=parent.setup_ref,
        universe_ref=parent.universe_ref,
        hypothesis_ref=parent.hypothesis_ref,
        risk_plan_ref=parent.risk_plan_ref,
        invalidation_ref=parent.invalidation_ref,
        created_utc_ns=created_utc_ns,
        evidence_refs=evidence_refs,
        change_reason=change_reason,
        change_refs=change_refs,
        created_by_ref=created_by_ref,
        results=VersionResults(
            backtest_result_ref=None,
            out_of_sample_result_ref=None,
            paper_result_ref=None,
            shadow_result_ref=None,
            live_result_ref=None,
        ),
        risk_characteristics_ref=None,
        supported_regimes=parent.supported_regimes,
        known_weakness_refs=parent.known_weakness_refs,
        stage_record_refs=(),
    )


def _param_version(
    payload: ParamChange,
    specs: tuple[ParamSpec, ...],
    versions: tuple[RuleVersion, ...],
    *,
    provenance: Proposal,
) -> RuleVersion:
    checked_specs = tuple(ParamSpec.model_validate(x) for x in specs)
    checked_versions = tuple(RuleVersion.model_validate(x) for x in versions)
    if len({x.name for x in checked_specs}) != len(checked_specs) or len(
        {x.rule_version_id for x in checked_versions}
    ) != len(checked_versions):
        raise ValueError("spec and version suppliers have unique identities")
    spec = next((x for x in checked_specs if x.name == payload.name), None)
    version = next(
        (x for x in checked_versions if x.rule_version_id == payload.rule_version_id), None
    )
    if (
        spec is None
        or version is None
        or not spec.contains(payload.old)
        or not spec.contains(payload.new)
    ):
        raise ValueError("parameter change requires its actual version and grid bounds")
    current = next((x for x in version.params if x.name == payload.name), None)
    if (
        current is None
        or current.value != payload.old
        or payload.new_rule_version_id == payload.rule_version_id
        or payload.new_version_label == version.version_label
    ):
        raise ValueError("parameter old value and new version identity must bind exactly")
    delta = abs(Fraction(payload.new) - Fraction(payload.old))
    if delta > Fraction(spec.grid_step) or delta > abs(Fraction(payload.old)) / 5:
        raise ValueError("parameter change exceeds one grid step or 20 percent relative")
    before, after = payload.predicted_frequency_before, payload.predicted_frequency_after
    if spec.frequency_proxy and (before is None or after is None):
        raise ValueError("a frequency proxy needs its explicit paired prediction")
    if (before is None) != (after is None) or (
        before is not None
        and after is not None
        and Fraction(after) > Fraction(before) * Fraction(3, 2)
    ):
        raise ValueError("predicted frequency increase exceeds 50 percent or is incomplete")
    return build_parameter_rule_version(
        rule_version_id=payload.new_rule_version_id,
        version_label=payload.new_version_label,
        change_class="MINOR",
        parent=version,
        parameters=tuple(
            ParamValue(name=x.name, value=payload.new if x.name == payload.name else x.value)
            for x in version.params
        ),
        release_id=provenance.release_id,
        created_utc_ns=provenance.effect_ns,
        evidence_refs=(provenance.evidence.snapshot_id,),
        change_reason=provenance.reason_code,
        change_refs=(provenance.proposal_id,),
        created_by_ref=provenance.proposer.actor_ref,
    )


class AdaptCandidate(LabModel):
    manifest: AdaptationSet
    record: ChangeRecord
    new_rule_version: RuleVersion | None


def _cell_update(current: AdaptationSet, payload: CellChange) -> tuple[CellBinding, ...]:
    found = next((x for x in current.cells if x.cell == payload.cell), None)
    if (
        found is None
        or (found.m_state if payload.field == "STATE" else found.m_regime) != payload.old
    ):
        raise ValueError("cell old value is absent or stale")
    if payload.field == "STATE":
        if payload.new_state is None or found.state is not payload.old_state:
            raise ValueError("cell old state is stale or new state is absent")
        if found.state is RuleState.RETIRED:
            raise ValueError("retired lineages need a new major version, not a state resurrection")
        if (found.state, payload.new_state) not in RULE_STATE_TRANSITIONS:
            raise ValueError("rule state moves only along the PLAN 5.4 transitions")
        changed = CellBinding(
            cell=found.cell, state=payload.new_state, m_state=payload.new, m_regime=found.m_regime
        )
    else:
        changed = CellBinding(
            cell=found.cell, state=found.state, m_state=found.m_state, m_regime=payload.new
        )
        if Fraction(payload.new) - Fraction(payload.old) > Fraction(1, 2):
            raise ValueError("regime recovery moves at most one level")
    return tuple(changed if x.cell == payload.cell else x for x in current.cells)


def _exec_update(current: AdaptationSet, payload: ExecChange) -> tuple[ExecBinding, ...]:
    found = next(
        (x for x in current.m_exec if (x.family, x.tercile) == (payload.family, payload.tercile)),
        None,
    )
    if found is None or found.m != payload.old:
        raise ValueError("execution old value is absent or stale")
    changed = ExecBinding(family=payload.family, tercile=payload.tercile, m=payload.new)
    return tuple(changed if x == found else x for x in current.m_exec)


def _symbol_in_force(throttle: SymbolThrottle | None, now_ns: int) -> Decimal:
    """PLAN3.1 L7: the map lists throttles only; absent or expired means no throttle (one)."""
    if throttle is None or now_ns >= throttle.until_ns:
        return D(1)
    return throttle.m


def _symbol_update(
    current: AdaptationSet, p: Proposal, payload: SymbolChange
) -> tuple[SymbolThrottle, ...]:
    found = next((x for x in current.symbol_throttles if x.symbol == payload.symbol), None)
    in_force = _symbol_in_force(found, p.effect_ns)
    if payload.old != in_force:
        raise ValueError("symbol old value is stale; an absent or expired throttle is one")
    # Only a throttle actually in force (m < 1, not yet expired) can be shortened; an m = 1 entry
    # or an expired one restricts nothing, so a new throttle over it is a plain addition.
    shortened = found is not None and in_force < 1 and payload.until_ns < found.until_ns
    if classify_change(payload) is Direction.LOOSEN or shortened:
        raise ValueError("per-symbol learned LOOSEN or shortened throttle is forbidden")
    if in_force == 1 and payload.new == 1:
        raise ValueError("an unthrottled symbol changes only by adding a throttle")
    if payload.until_ns <= p.effect_ns or payload.until_ns - p.effect_ns > SYMBOL_MAX_NS:
        raise ValueError("symbol throttle must expire within 14 days")
    changed = SymbolThrottle(symbol=payload.symbol, m=payload.new, until_ns=payload.until_ns)
    others = tuple(x for x in current.symbol_throttles if x.symbol != payload.symbol)
    return tuple(sorted((*others, changed), key=lambda x: x.symbol))


def _promoted_out(current: AdaptationSet, lineage: str, new: str) -> tuple[ChallengerBinding, ...]:
    """L9: a promoted challenger leaves the lineage's challenger list (it is now the champion)."""
    kept: list[ChallengerBinding] = []
    for binding in current.challengers:
        remaining = tuple(x for x in binding.rule_version_ids if x != new)
        if binding.lineage_id != lineage or remaining == binding.rule_version_ids:
            kept.append(binding)
        elif remaining:
            kept.append(ChallengerBinding(lineage_id=lineage, rule_version_ids=remaining))
    return tuple(kept)


def _version_updates(current: AdaptationSet, lineage: str, old: str, new: str) -> dict[str, object]:
    incumbent = next((x for x in current.champions if x.lineage_id == lineage), None)
    if incumbent is None or incumbent.rule_version_id != old:
        raise ValueError("a version change belongs to the actual incumbent lineage")
    return {
        "champions": tuple(
            ChampionBinding(lineage_id=x.lineage_id, rule_version_id=new) if x == incumbent else x
            for x in current.champions
        ),
        "challengers": _promoted_out(current, lineage, new),
        "cells": tuple(
            CellBinding(
                cell=x.cell, state=RuleState.PROBATION, m_state=D("0.5"), m_regime=x.m_regime
            )
            if x.cell.lineage_id == lineage and x.state in (RuleState.ACTIVE, RuleState.PROBATION)
            else x
            for x in current.cells
        ),
    }


def _ref_updates(
    current: AdaptationSet, payload: RefChange, versions: tuple[RuleVersion, ...]
) -> dict[str, object]:
    if payload.slot == "CHAMPION":
        checked = tuple(RuleVersion.model_validate(x) for x in versions)
        if len({x.rule_version_id for x in checked}) != len(checked):
            raise ValueError("version suppliers have unique identities")
        version = next((x for x in checked if x.rule_version_id == payload.new), None)
        if version is None or version.lineage_id != payload.lineage_id:
            raise ValueError("champion change binds actual lineage versions")
        return _version_updates(current, version.lineage_id, payload.old, payload.new)
    slots = {
        "WEIGHTS": "brain_weights_ref",
        "CALIBRATION": "brain_calibration_ref",
        "ROUTING": "routing_ref",
        "COST": "cost_model_version",
    }
    slot = slots[payload.slot]
    if getattr(current, slot) != payload.old:
        raise ValueError("reference change old value is stale")
    return {slot: payload.new}


def _payload_updates(
    current: AdaptationSet,
    p: Proposal,
    specs: tuple[ParamSpec, ...],
    versions: tuple[RuleVersion, ...],
) -> tuple[dict[str, object], RuleVersion | None]:
    payload = p.payload
    new_rule = None
    if isinstance(payload, CellChange):
        updates: dict[str, object] = {"cells": _cell_update(current, payload)}
    elif isinstance(payload, ExecChange):
        updates = {"m_exec": _exec_update(current, payload)}
    elif isinstance(payload, SymbolChange):
        updates = {"symbol_throttles": _symbol_update(current, p, payload)}
    elif isinstance(payload, ParamChange):
        new_rule = _param_version(payload, specs, versions, provenance=p)
        updates = _version_updates(
            current, new_rule.lineage_id, payload.rule_version_id, payload.new_rule_version_id
        )
    else:
        updates = _ref_updates(current, payload, versions)
    return updates, new_rule


def apply_change(
    manifest: AdaptationSet,
    proposal: Proposal,
    *,
    specs: tuple[ParamSpec, ...] = (),
    versions: tuple[RuleVersion, ...] = (),
) -> AdaptCandidate:
    """Pure candidate construction only. A reference's shape is never a verified gate."""
    current = AdaptationSet.model_validate(manifest)
    p = Proposal.model_validate(proposal)
    if (
        p.before_hash != current.digest()
        or p.release_id != current.release_id
        or p.evidence.release_id != p.release_id
    ):
        raise ValueError("proposal binds the exact manifest and release")
    if _layer_of(p.payload) is not p.layer:
        raise ValueError("unsupported or mismatched learning capability")
    direction = classify_change(p.payload, specs)
    if direction is not p.declared_direction:
        raise ValueError("declared direction differs from the computed direction")
    if p.freeze in (None, FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE) or (
        p.freeze is FreezeMode.HOLD and direction is not Direction.TIGHTEN
    ):
        raise ValueError("freeze state refuses the candidate")
    human_restore = (
        p.proposer.kind == "HUMAN"
        and p.kind in (ChangeKind.UNDO, ChangeKind.RESTORE)
        and p.human_confirmation_ref is not None
    )
    if (
        direction in (Direction.LOOSEN, Direction.MIXED)
        and p.gate_verdict_ref is None
        and not human_restore
    ):
        raise ValueError("LOOSEN needs a gate reference or a HUMAN undo/restore confirmation")
    if (
        p.effect_ns < current.created_utc_ns
        or p.cooldown_until_ns < p.effect_ns
        or p.probation_until_ns < p.effect_ns
    ):
        raise ValueError("candidate clocks and recorded cooldown/probation bounds are ordered")
    payload = p.payload
    updates, new_rule = _payload_updates(current, p, specs, versions)
    values = {name: getattr(current, name) for name in type(current).model_fields}
    values.update(updates)
    # The id hashes the before digest, which covers change_ids, so it cannot already be listed
    # there (that would be a SHA-256 fixed point); the candidate's own validation below still
    # refuses any repeated change identity.
    identity = {"before": current.digest(), "proposal": p.digest()}
    change_id = content_id("chg_", identity)
    values.update(
        adapt_set_id=content_id("ads_", identity),
        parent_ads_id=current.adapt_set_id,
        created_utc_ns=p.effect_ns,
        change_ids=(*current.change_ids, change_id),
    )
    candidate = AdaptationSet.model_validate(values)
    record = ChangeRecord(
        change_id=change_id,
        release_id=p.release_id,
        proposal_id=p.proposal_id,
        kind=p.kind,
        layer=p.layer,
        scope=payload,
        direction=direction,
        before_hash=current.digest(),
        after_hash=candidate.digest(),
        reason_code=p.reason_code,
        evidence=p.evidence,
        proposer=p.proposer,
        approver_ref=p.approver_ref,
        effect_ns=p.effect_ns,
        cooldown_until_ns=p.cooldown_until_ns,
        probation_until_ns=p.probation_until_ns,
        armed_trigger_refs=p.armed_trigger_refs,
        freeze=p.freeze,
        policy_hash=p.policy_hash,
        gate_verdict_ref=p.gate_verdict_ref,
        human_confirmation_ref=p.human_confirmation_ref,
    )
    return AdaptCandidate(manifest=candidate, record=record, new_rule_version=new_rule)


def m_learn_of(
    manifest: AdaptationSet,
    cell: CellKey,
    symbol: str,
    family: ContractFamily,
    tercile: int,
    *,
    now_ns: int,
) -> Decimal | None:
    """PLAN3.1: m_learn = L5 x L6 x L8 x L7. A missing cell or execution scope is UNKNOWN,
    never a manufactured one; the L7 map lists throttles only, so an absent or expired symbol
    throttle is factor one (expiry only, no learned release)."""
    current = AdaptationSet.model_validate(manifest)
    query = MultiplierQuery(cell=cell, symbol=symbol, family=family, tercile=tercile, now_ns=now_ns)
    if query.cell.family is not query.family:
        raise ValueError("multiplier query uses the cell's actual contract family")
    bound = next((x for x in current.cells if x.cell == query.cell), None)
    execution = next(
        (x for x in current.m_exec if (x.family, x.tercile) == (query.family, query.tercile)), None
    )
    if bound is None or execution is None:
        return None
    throttle = next((x for x in current.symbol_throttles if x.symbol == query.symbol), None)
    symbol_m = _symbol_in_force(throttle, query.now_ns)
    result = (
        Fraction(bound.m_state)
        * Fraction(bound.m_regime)
        * Fraction(execution.m)
        * Fraction(symbol_m)
    )
    # Defensive clamp is not permission to admit an invalid set: validation above rejects it.
    result = min(Fraction(1), max(Fraction(), result))
    with localcontext(LEARN_CTX):
        return D(result.numerator) / D(result.denominator)


class MultiplierQuery(LabModel):
    cell: CellKey
    symbol: Symbol
    family: ContractFamily
    tercile: Tercile
    now_ns: Nanoseconds


def rule_version_updates(
    current: AdaptationSet, lineage: Ref, old: RuleId, new: RuleId
) -> dict[str, object]:
    """Expose the original incumbent/challenger/cell DATA transition without activation."""
    return _version_updates(current, lineage, old, new)
