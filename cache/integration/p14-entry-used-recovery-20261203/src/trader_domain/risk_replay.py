"""Versioned, pure stored decision context (R10 D7).

This is a fresh-decision replay contract, not an R11 store or a prior-reuse cache.
Its hash binds the complete pre-decision state, policy, quantized statistics and
audit coordinates. It does not alter legacy RiskCheckRecord bytes or seals.
Guard/ceiling snapshots retain their existing canonical wire bytes. EWMA's
derived float is reconstructed by RiskMethod's factory and is never serialized.

The frozen v1 API represents its original legacy policy fields only. Configured
paper fee models and KR12 settlement operands require the explicit outer v2 declaration and complete
evaluation_policy(); the inner decision.policy remains a legacy projection.

The user's FAST hard limits (Phase 10 task OP2, ``EvaluationPolicy.fast_limits``) and the
partial-depth age of the gate settings (``GatePolicy.partial_depth_max_age_ns``) are v2 operands
too: the frozen v1 schema cannot hold them (its gate settings refuse the age; a v1 context of a
FAST decision replays without the limits and so never matches its answer), and v2 stores both in
its outer model, left out when None, so every earlier context keeps its bytes and its hash.

A decision on an AGGREGATE scope (multi-venue task MV14b) stores the scope in the outer v2
model too (``aggregate``: its record, ``aggregate_states``: its state slots as models, as the
decision's own pre-state is kept), so its replay decides both layers again. A decision without
one stores neither, so every earlier context keeps its bytes and its hash.
"""

from contextlib import suppress
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    StrictBool,
    StrictInt,
    StrictStr,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import PositionDirection
from trader_domain.financial_job_scope import once_by_bytes_detached
from trader_domain.guard_wire import CeilingView, GuardFacts, decode, encode
from trader_domain.paper_config import paper_fee_model_from_record, paper_fee_model_record
from trader_domain.risk_book import BookTerms
from trader_domain.risk_ceilings import (
    PaperNativeGuardFacts,
    guard_snapshot_hash,
    native_guard_from_record,
    native_guard_record,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    AggregateContext,
    DerivedInputs,
    EvaluationPolicy,
    GatePolicy,
    InstrumentDerived,
)
from trader_domain.risk_evaluate import evaluate as evaluate_stored
from trader_domain.risk_inputs import (
    FundingSample,
    GuardLeverageBound,
    GuardOrigin,
    LiveCapitalAllocation,
    NativePaperDataSource,
    RiskInputs,
)
from trader_domain.risk_intent import LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import METHOD_KEYS, FastLimits, RiskLimitSet, RiskMethod
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import (
    ExactDecimal,
    JsonObject,
    RiskCheckRecord,
    Sha256Hex,
    content_hash,
    plain_object,
)
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import (
    AtrEstimate,
    CorrelationMatrix,
    CvarModel,
    ScenarioSet,
    VolEstimate,
    VolQuality,
)
from trader_domain.risk_verdict import check_record
from trader_domain.risk_verify import verify_approval
from trader_domain.settlement import SettlementLimits
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey

CONTEXT_VERSION: Final = 1
NonnegativeInt = Annotated[StrictInt, Field(ge=0)]


class _Stored(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class _Method(_Stored):
    """Exact declared registry fields, validated by the existing typed factory."""

    values: JsonObject

    @classmethod
    def of(cls, method: RiskMethod) -> Self:
        method = RiskMethod.model_validate(method.model_dump())
        declared = method.model_dump(exclude={"ewma_lambda"})
        return cls(values=plain_object({key: declared[name] for key, name in METHOD_KEYS.items()}))

    def restore(self) -> RiskMethod:
        if set(self.values) != set(METHOD_KEYS):
            raise ValueError("stored method has exactly the declared method keys")
        return RiskMethod.from_values(self.values)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        self.restore()
        return self


class _Stress(_Stored):
    coin: StrictStr
    side: PositionDirection
    move: ExactDecimal


def _stress_rows(terms: BookTerms | DerivedInputs) -> tuple[_Stress, ...]:
    return tuple(
        _Stress(coin=coin, side=side, move=move)
        for (coin, side), move in sorted(terms.stress_moves.items())
    )


def _stress_map(rows: tuple[_Stress, ...]) -> dict[tuple[str, PositionDirection], ExactDecimal]:
    keys = [(row.coin, row.side) for row in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("stored stress rows repeat a coin and side")
    return {(row.coin, row.side): row.move for row in rows}


class _BookTerms(_Stored):
    max_account_age_ns: NonnegativeInt
    max_price_age_ns: NonnegativeInt
    stress: tuple[_Stress, ...]
    clusters: tuple[tuple[StrictStr, ...], ...]

    @classmethod
    def of(cls, terms: BookTerms) -> Self:
        return cls(
            max_account_age_ns=terms.max_account_age_ns,
            max_price_age_ns=terms.max_price_age_ns,
            stress=_stress_rows(terms),
            clusters=tuple(sorted(tuple(sorted(group)) for group in terms.clusters)),
        )

    def restore(self) -> BookTerms:
        return BookTerms(
            max_account_age_ns=self.max_account_age_ns,
            max_price_age_ns=self.max_price_age_ns,
            stress_moves=_stress_map(self.stress),
            clusters=self.clusters,
        )


class _Gates(_Stored):
    instrument_max_age_ns: NonnegativeInt
    depth_snapshot_max_age_ns: NonnegativeInt
    operating_max_age_ns: NonnegativeInt | None
    fee_max_age_ns: NonnegativeInt | None
    bracket_max_age_ns: NonnegativeInt | None
    schedule_max_age_ns: NonnegativeInt | None
    integrity_enabled: StrictBool
    integrity_max_age_ns: NonnegativeInt | None

    def restore(self) -> GatePolicy:
        return GatePolicy(
            instrument_max_age_ns=self.instrument_max_age_ns,
            depth_snapshot_max_age_ns=self.depth_snapshot_max_age_ns,
            operating_max_age_ns=self.operating_max_age_ns,
            fee_max_age_ns=self.fee_max_age_ns,
            bracket_max_age_ns=self.bracket_max_age_ns,
            schedule_max_age_ns=self.schedule_max_age_ns,
            integrity_enabled=self.integrity_enabled,
            integrity_max_age_ns=self.integrity_max_age_ns,
        )


class _Policy(_Stored):
    method: _Method
    book_terms: _BookTerms
    intent_ttl_ns: NonnegativeInt
    verdict_max_age_ns: NonnegativeInt
    max_guard_age_ns: NonnegativeInt
    authority_margin_ns: NonnegativeInt
    stop_slippage_bps: ExactDecimal
    entry_slippage_bps: ExactDecimal
    funding_intervals: NonnegativeInt
    funding: tuple[FundingSample, ...]
    live_stage: LiveStage
    reference_equity: ExactDecimal | None
    gate_codes: tuple[RiskCode, ...]
    downward_multipliers: tuple[ExactDecimal, ...]
    ceiling_wire: StrictStr | None
    guard_wire: StrictStr | None
    guard_leverage: GuardLeverageBound | None
    fence_margin: ExactDecimal
    fast: StrictBool
    dry_run: StrictBool
    reservation_id: StrictStr | None
    venue_terms: VenueMarginTerms | None
    engine_version: StrictStr
    swing_price: ExactDecimal | None
    open_move: ExactDecimal | None
    gate_policy: _Gates | None
    guard_origin: GuardOrigin | None
    capture_used_risk: StrictBool = Field(default=False, exclude_if=lambda value: not value)

    @classmethod
    def of(cls, policy: EvaluationPolicy) -> Self:
        return cls(
            method=_Method.of(policy.method),
            book_terms=_BookTerms.of(policy.book_terms),
            intent_ttl_ns=policy.intent_ttl_ns,
            verdict_max_age_ns=policy.verdict_max_age_ns,
            max_guard_age_ns=policy.max_guard_age_ns,
            authority_margin_ns=policy.authority_margin_ns,
            stop_slippage_bps=policy.stop_slippage_bps,
            entry_slippage_bps=policy.entry_slippage_bps,
            funding_intervals=policy.funding_intervals,
            funding=tuple(sorted(policy.funding, key=lambda item: item.key)),
            live_stage=policy.live_stage,
            reference_equity=policy.reference_equity,
            gate_codes=policy.gate_codes,
            downward_multipliers=policy.downward_multipliers,
            ceiling_wire=None if policy.ceiling is None else encode(policy.ceiling).decode("ascii"),
            guard_wire=None if policy.guard is None else encode(policy.guard).decode("ascii"),
            guard_leverage=policy.guard_leverage,
            fence_margin=policy.fence_margin,
            fast=policy.fast,
            dry_run=policy.dry_run,
            reservation_id=policy.reservation_id,
            venue_terms=policy.venue_terms,
            engine_version=policy.engine_version,
            swing_price=policy.swing_price,
            open_move=policy.open_move,
            gate_policy=None
            if policy.gate_policy is None
            else _Gates.model_validate(policy.gate_policy.canonical()),
            guard_origin=policy.guard_origin,
            capture_used_risk=policy.capture_used_risk,
        )

    def restore(self) -> EvaluationPolicy:
        return EvaluationPolicy(
            method=self.method.restore(),
            book_terms=self.book_terms.restore(),
            intent_ttl_ns=self.intent_ttl_ns,
            verdict_max_age_ns=self.verdict_max_age_ns,
            max_guard_age_ns=self.max_guard_age_ns,
            authority_margin_ns=self.authority_margin_ns,
            stop_slippage_bps=self.stop_slippage_bps,
            entry_slippage_bps=self.entry_slippage_bps,
            funding_intervals=self.funding_intervals,
            funding=self.funding,
            live_stage=self.live_stage,
            reference_equity=self.reference_equity,
            gate_codes=self.gate_codes,
            downward_multipliers=self.downward_multipliers,
            ceiling=None
            if self.ceiling_wire is None
            else decode(CeilingView, self.ceiling_wire.encode("ascii")),
            guard=None
            if self.guard_wire is None
            else decode(GuardFacts, self.guard_wire.encode("ascii")),
            guard_leverage=self.guard_leverage,
            fence_margin=self.fence_margin,
            fast=self.fast,
            dry_run=self.dry_run,
            reservation_id=self.reservation_id,
            venue_terms=self.venue_terms,
            engine_version=self.engine_version,
            swing_price=self.swing_price,
            open_move=self.open_move,
            gate_policy=None if self.gate_policy is None else self.gate_policy.restore(),
            guard_origin=self.guard_origin,
            capture_used_risk=self.capture_used_risk,
        )

    @model_validator(mode="after")
    def _valid(self) -> Self:
        self.restore()
        return self


class _Volatility(_Stored):
    coin: StrictStr
    quality: VolQuality
    sigma_now: ExactDecimal | None
    sigma_ref: ExactDecimal | None
    sigma_1h: ExactDecimal | None
    sigma_1d: ExactDecimal | None
    sigma_floor: ExactDecimal
    floored: StrictBool
    readings: NonnegativeInt

    def restore(self) -> VolEstimate:
        return VolEstimate(
            coin=self.coin,
            quality=self.quality,
            sigma_now=self.sigma_now,
            sigma_ref=self.sigma_ref,
            sigma_1h=self.sigma_1h,
            sigma_1d=self.sigma_1d,
            sigma_floor=self.sigma_floor,
            floored=self.floored,
            readings=self.readings,
        )


class _Atr(_Stored):
    quality: VolQuality
    atr: ExactDecimal | None
    bars: NonnegativeInt

    def restore(self) -> AtrEstimate:
        return AtrEstimate(quality=self.quality, atr=self.atr, bars=self.bars)


class _Instrument(_Stored):
    key: InstrumentKey
    volatility: _Volatility
    atr: _Atr

    @classmethod
    def of(cls, row: InstrumentDerived) -> Self:
        vol, atr = row.volatility, row.atr
        return cls(
            key=row.key,
            volatility=_Volatility(
                coin=vol.coin,
                quality=vol.quality,
                sigma_now=vol.sigma_now,
                sigma_ref=vol.sigma_ref,
                sigma_1h=vol.sigma_1h,
                sigma_1d=vol.sigma_1d,
                sigma_floor=vol.sigma_floor,
                floored=vol.floored,
                readings=vol.readings,
            ),
            atr=_Atr(quality=atr.quality, atr=atr.atr, bars=atr.bars),
        )

    def restore(self) -> InstrumentDerived:
        return InstrumentDerived(
            key=self.key, volatility=self.volatility.restore(), atr=self.atr.restore()
        )


class _Scenarios(_Stored):
    coins: tuple[StrictStr, ...]
    days: tuple[StrictInt, ...]
    moves: tuple[tuple[ExactDecimal, ...], ...]
    sigmas: dict[StrictStr, ExactDecimal]
    short_history: tuple[StrictStr, ...]

    def restore(self) -> ScenarioSet:
        return ScenarioSet(
            coins=self.coins,
            days=self.days,
            moves=self.moves,
            sigmas=self.sigmas,
            short_history=self.short_history,
        )


class _Correlation(_Stored):
    first: StrictStr
    second: StrictStr
    rho: ExactDecimal


class _Matrix(_Stored):
    coins: tuple[StrictStr, ...]
    groups: dict[StrictStr, StrictStr]
    pairs: tuple[_Correlation, ...]

    def restore(self) -> CorrelationMatrix:
        keys = [(row.first, row.second) for row in self.pairs]
        if len(set(keys)) != len(keys):
            raise ValueError("stored correlation rows repeat a pair")
        return CorrelationMatrix(
            coins=self.coins,
            groups=self.groups,
            values={(row.first, row.second): row.rho for row in self.pairs},
        )


class _Derived(_Stored):
    instruments: tuple[_Instrument, ...]
    scenarios: _Scenarios
    matrix: _Matrix
    method: _Method
    scenario_set_hash: Sha256Hex
    stress: tuple[_Stress, ...]

    @classmethod
    def of(cls, derived: DerivedInputs) -> Self:
        model = derived.cvar_model
        scenarios, matrix = model.scenarios, model.matrix
        return cls(
            instruments=tuple(
                _Instrument.of(row) for row in sorted(derived.instruments, key=lambda row: row.key)
            ),
            scenarios=_Scenarios(
                coins=scenarios.coins,
                days=scenarios.days,
                moves=scenarios.moves,
                sigmas=dict(scenarios.sigmas),
                short_history=scenarios.short_history,
            ),
            matrix=_Matrix(
                coins=matrix.coins,
                groups=dict(matrix.groups),
                pairs=tuple(
                    _Correlation(first=a, second=b, rho=rho)
                    for (a, b), rho in sorted(matrix.values.items())
                ),
            ),
            method=_Method.of(model.method),
            scenario_set_hash=derived.scenario_set_hash,
            stress=_stress_rows(derived),
        )

    def restore(self) -> DerivedInputs:
        return DerivedInputs(
            instruments=tuple(row.restore() for row in self.instruments),
            cvar_model=CvarModel(
                scenarios=self.scenarios.restore(),
                matrix=self.matrix.restore(),
                method=self.method.restore(),
            ),
            scenario_set_hash=self.scenario_set_hash,
            stress_moves=_stress_map(self.stress),
        )

    @model_validator(mode="after")
    def _valid(self) -> Self:
        self.restore()
        return self


class _Payload(_Stored):
    version: Annotated[StrictInt, Field(ge=CONTEXT_VERSION, le=CONTEXT_VERSION)]
    intent: TradeIntent
    inputs: RiskInputs
    limits: RiskLimitSet
    pre_state: RiskState
    policy: _Policy
    derived: _Derived
    record_prev_hash: Sha256Hex
    record_at_utc_ns: NonnegativeInt

    @model_validator(mode="after")
    def _legacy_inputs_only(self) -> Self:
        if self.inputs.native_paper is not None:
            raise ValueError("native PAPER inputs require decision context v3")
        return self


class ReplayedDecision(_Stored):
    context_hash: Sha256Hex
    answer: GateAnswer
    record: RiskCheckRecord


class DecisionContext(_Stored):
    """Canonical content-addressed fresh-decision envelope, schema version 1.

    The caller retains/cites context_hash independently; the hash is integrity,
    not source authentication. No prior answer is silently serialized or reused.
    All dependencies are stored explicitly, including rejected/unknown facts.
    R11 must persist this context before acting and link it to the audit chain.
    """

    payload: _Payload
    context_hash: Sha256Hex

    @model_validator(mode="after")
    def _hash_matches(self) -> Self:
        if self.context_hash != content_hash(self.payload):
            raise ValueError("stored decision context hash does not match its payload")
        return self

    @classmethod
    def capture(  # noqa: PLR0913 - every decision dependency and audit coordinate is explicit
        cls,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        pre_state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        *,
        record_prev_hash: str,
        record_at_utc_ns: int,
    ) -> Self:
        """Validate/store a complete entry context without computing statistics or a decision."""
        if (
            policy.settlement_limits is not None
            or policy.settlement_total_loss_fraction is not None
        ):
            raise ValueError("v1 cannot store configured settlement policy; use v2")
        if policy.live_ladder is not None:
            raise ValueError("v1 cannot store capital allocation policy; use v2")
        if policy.fast_limits is not None:
            raise ValueError("v1 cannot store the FAST limits; use v2 or v3")
        payload = _Payload.model_validate(
            plain_object(
                {
                    "version": CONTEXT_VERSION,
                    "intent": intent,
                    "inputs": inputs.canonical_snapshot(),
                    "limits": limits,
                    "pre_state": pre_state,
                    "derived": _Derived.of(derived),
                    "policy": _Policy.of(policy),
                    "record_prev_hash": record_prev_hash,
                    "record_at_utc_ns": record_at_utc_ns,
                }
            )
        )
        return cls(payload=payload, context_hash=content_hash(payload))

    def to_bytes(self) -> bytes:
        """Revalidate even forged/mutated nested models, then use the one canonical encoder."""
        validated = type(self).model_validate(plain_object(self))
        return canonical_bytes(plain_object(validated))

    @classmethod
    def from_bytes(cls, data: bytes, *, expected_context_hash: str) -> Self:
        """Read strict canonical bytes and require the caller's independently retained hash."""
        context = cls.model_validate(loads_strict(data))
        if context.context_hash != expected_context_hash:
            raise ValueError("stored context differs from the cited decision context")
        if context.to_bytes() != data:
            raise ValueError("stored context bytes are not canonical")
        return context

    def replay(self) -> ReplayedDecision:
        """Evaluate only the validated stored originals; no bars, clock, I/O or prior lookup."""
        context = type(self).from_bytes(self.to_bytes(), expected_context_hash=self.context_hash)
        data = context.payload
        answer = evaluate_stored(
            data.intent,
            data.inputs,
            data.limits,
            data.pre_state,
            data.derived.restore(),
            data.policy.restore(),
        )
        record = check_record(
            data.intent,
            answer.verdict,
            prev_hash=data.record_prev_hash,
            at_utc_ns=data.record_at_utc_ns,
        )
        return ReplayedDecision(context_hash=context.context_hash, answer=answer, record=record)


CONTEXT_V2_VERSION: Final = 2
_V2_HASH: Final[TypeAdapter[str]] = TypeAdapter(Sha256Hex)
type _PayloadKindV2 = Literal["NONE", "ENTRY", "PROTECTION"]


def _v2_wire[WireT](record_type: type[WireT], wire: str | None) -> WireT | None:
    if wire is None:
        return None
    restored = decode(record_type, wire.encode("ascii"))
    if encode(restored).decode("ascii") != wire:
        raise ValueError("v2 supplier wire is not canonical")
    return restored


def _v2_answer_kind(answer: GateAnswer) -> tuple[_PayloadKindV2, str | None]:
    if answer.approval is not None:
        answer.approval.verify()
        return "ENTRY", answer.approval.approval_hash
    if answer.protection_approval is not None:
        answer.protection_approval.verify()
        return "PROTECTION", answer.protection_approval.approval_hash
    return "NONE", None


class _PayloadV2(_Stored):
    """Exact v1 decision originals composed with separately supplied v2 evidence."""

    version: Annotated[StrictInt, Field(ge=CONTEXT_V2_VERSION, le=CONTEXT_V2_VERSION)]
    decision: _Payload
    original_ceiling_wire: StrictStr | None
    original_guard_wire: StrictStr | None
    expected_answer: GateAnswer
    expected_answer_sha256: Sha256Hex
    expected_payload_kind: _PayloadKindV2
    expected_payload_sha256: Sha256Hex | None
    release_sha256: Sha256Hex
    paper_fee_model: JsonObject | None = Field(default=None, exclude_if=lambda value: value is None)
    aggregate: JsonObject | None = Field(default=None, exclude_if=lambda value: value is None)
    aggregate_states: tuple[RiskState, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    settlement_limits: SettlementLimits | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    settlement_total_loss_fraction: Annotated[ExactDecimal, Field(gt=0, lt=1)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    fast_limits: FastLimits | None = Field(default=None, exclude_if=lambda value: value is None)
    partial_depth_max_age_ns: NonnegativeInt | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    live_ladder: LiveCapitalAllocation | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    def aggregate_context(self) -> AggregateContext | None:
        """The AGGREGATE scope the decision was judged on, or None (one venue)."""
        if self.aggregate is None:
            return None
        return AggregateContext.from_record(self.aggregate, states=self.aggregate_states or ())

    @model_validator(mode="after")
    def _v2_metadata_matches(self) -> Self:
        if self.paper_fee_model is not None:
            paper_fee_model_from_record(self.paper_fee_model)
        if (self.aggregate is None) != (self.aggregate_states is None):
            raise ValueError("an AGGREGATE scope is stored with its state slots, or not at all")
        self.aggregate_context()
        _v2_wire(CeilingView, self.original_ceiling_wire)
        _v2_wire(GuardFacts, self.original_guard_wire)
        _v2_wire(CeilingView, self.decision.policy.ceiling_wire)
        _v2_wire(GuardFacts, self.decision.policy.guard_wire)
        kind, digest = _v2_answer_kind(self.expected_answer)
        if (
            self.expected_answer_sha256 != content_hash(self.expected_answer)
            or self.expected_payload_kind != kind
            or self.expected_payload_sha256 != digest
        ):
            raise ValueError("v2 expected answer metadata does not match its complete answer")
        return self


def _v2_references(data: _PayloadV2) -> tuple[str | None, str | None, int | None]:
    ceiling = _v2_wire(CeilingView, data.original_ceiling_wire)
    guard = _v2_wire(GuardFacts, data.original_guard_wire)
    ceiling_hash = None
    if ceiling is not None:
        # A malformed original claim is retained but cannot become a typed citation.
        with suppress(ValidationError):
            ceiling_hash = _V2_HASH.validate_python(ceiling.sha256, strict=True)
    guard_hash = (
        None
        if data.original_guard_wire is None
        else sha256(data.original_guard_wire.encode("ascii")).hexdigest()
    )
    sequence = None if guard is None or guard.facts_seq < 0 else guard.facts_seq
    return ceiling_hash, guard_hash, sequence


def _v2_paper_fee_model(policy: EvaluationPolicy) -> JsonObject | None:
    selected, at = policy.paper_fee_selection, policy.paper_fee_effective_at_utc_ns
    if selected is None and at is None:
        return None
    if selected is None or at is None:
        raise ValueError("v2 fee model needs its original selection and local effect together")
    return paper_fee_model_record(selected, at)


def _v2_check_bindings(
    data: _PayloadV2, answer: GateAnswer, derived: DerivedInputs, policy: EvaluationPolicy
) -> None:
    """The evidence an executable answer cites, and its independent verification on the same
    originals (with the stored AGGREGATE scope, when there is one)."""
    approval = answer.approval or answer.protection_approval
    if approval is None:
        return
    ceiling_hash, guard_hash, sequence = _v2_references(data)
    guard = _v2_wire(GuardFacts, data.original_guard_wire)
    provenance = approval.provenance
    if (
        policy.dry_run
        or data.original_ceiling_wire is None
        or data.original_guard_wire is None
        or data.original_ceiling_wire != data.decision.policy.ceiling_wire
        or data.original_guard_wire != data.decision.policy.guard_wire
        or ceiling_hash is None
        or guard_hash is None
        or sequence is None
        or guard is None
        or guard.ceiling_set_sha256 != ceiling_hash
        or provenance is None
        or provenance.ceiling_set_sha256 != ceiling_hash
        or provenance.guard_snapshot_sha256 != guard_hash
        or provenance.guard_facts_seq != sequence
    ):
        raise ValueError("v2 executable evidence binding is incomplete or mismatched")
    verification_policy = (
        policy
        if answer.protection_approval is None
        else replace(policy, dry_run=False, reservation_id=None)
    )
    originals = data.decision
    if not verify_approval(
        originals.intent,
        originals.inputs,
        originals.limits,
        originals.pre_state,
        derived,
        verification_policy,
        answer,
        aggregate=data.aggregate_context(),
    ):
        raise ValueError("v2 independent approval verification failed")


class DecisionContextV2(_Stored):
    """Pure stored originals and complete expected answer, with external replay anchors.

    The release hash is an opaque supplied reference, not measured artifact or
    producer authority. Context/record construction grants no persistence or
    dispatch authority. Minimal exits and collection faults need no full context.
    """

    payload: _PayloadV2
    context_hash: Sha256Hex

    @model_validator(mode="after")
    def _v2_hash_matches(self) -> Self:
        if self.context_hash != content_hash(self.payload):
            raise ValueError("v2 decision context hash does not match its payload")
        return self

    @classmethod
    def capture(  # noqa: PLR0913 - every original and external audit/release input is explicit
        cls,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        pre_state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        *,
        original_ceiling: CeilingView | None,
        original_guard: GuardFacts | None,
        expected_answer: GateAnswer,
        release_sha256: str,
        record_prev_hash: str,
        record_at_utc_ns: int,
        aggregate: AggregateContext | None = None,
    ) -> Self:
        """Capture/re-evaluate supplied originals; refuse a fabricated expected answer.
        ``aggregate`` is the decision's AGGREGATE scope (task MV14b), stored and replayed."""
        original = DecisionContext.capture(
            intent,
            inputs,
            limits,
            pre_state,
            derived,
            replace(
                policy,
                settlement_limits=None,
                settlement_total_loss_fraction=None,
                live_ladder=None,
                fast_limits=None,
                gate_policy=None
                if policy.gate_policy is None
                else replace(policy.gate_policy, partial_depth_max_age_ns=None),
            ),
            record_prev_hash=record_prev_hash,
            record_at_utc_ns=record_at_utc_ns,
        )
        expected = GateAnswer.model_validate(
            plain_object(expected_answer.model_dump(warnings="error"))
        )
        kind, digest = _v2_answer_kind(expected)
        payload = _PayloadV2.model_validate(
            plain_object(
                {
                    "version": CONTEXT_V2_VERSION,
                    "decision": original.payload,
                    "original_ceiling_wire": None
                    if original_ceiling is None
                    else encode(original_ceiling).decode("ascii"),
                    "original_guard_wire": None
                    if original_guard is None
                    else encode(original_guard).decode("ascii"),
                    "expected_answer": expected,
                    "expected_answer_sha256": content_hash(expected),
                    "expected_payload_kind": kind,
                    "expected_payload_sha256": digest,
                    "release_sha256": release_sha256,
                    "paper_fee_model": _v2_paper_fee_model(policy),
                    "live_ladder": policy.live_ladder,
                    "aggregate": None if aggregate is None else aggregate.to_record(),
                    "aggregate_states": None if aggregate is None else aggregate.states,
                    "settlement_limits": policy.settlement_limits,
                    "settlement_total_loss_fraction": policy.settlement_total_loss_fraction,
                    "fast_limits": policy.fast_limits,
                    "partial_depth_max_age_ns": None
                    if policy.gate_policy is None
                    else policy.gate_policy.partial_depth_max_age_ns,
                }
            )
        )
        context = cls(payload=payload, context_hash=content_hash(payload))
        context._checked_answer()
        return context

    def to_bytes(self) -> bytes:
        """Revalidate all nested plain values and emit exact canonical context bytes."""
        validated = type(self).model_validate(plain_object(self.model_dump(warnings="error")))
        return canonical_bytes(plain_object(validated))

    @classmethod
    def from_bytes(cls, data: bytes, *, expected_context_hash: str) -> Self:
        """Require independently retained H2 and canonical bytes; perform no evaluation."""
        expected = _V2_HASH.validate_python(expected_context_hash, strict=True)
        context = cls.model_validate(loads_strict(data))
        if context.context_hash != expected:
            raise ValueError("v2 context differs from the external context reference")
        if context.to_bytes() != data:
            raise ValueError("v2 context bytes are not canonical")
        return context

    def evaluation_policy(self) -> EvaluationPolicy:
        """Restore complete v2 math operands; this grants no native source custody."""
        policy = replace(
            self.payload.decision.policy.restore(),
            settlement_limits=self.payload.settlement_limits,
            settlement_total_loss_fraction=self.payload.settlement_total_loss_fraction,
            live_ladder=self.payload.live_ladder,
            fast_limits=self.payload.fast_limits,
        )
        gates = policy.gate_policy
        if self.payload.partial_depth_max_age_ns is not None:
            if gates is None:
                raise ValueError("a stored partial-depth age belongs to stored gate settings")
            policy = replace(
                policy,
                gate_policy=replace(
                    gates, partial_depth_max_age_ns=self.payload.partial_depth_max_age_ns
                ),
            )
        if self.payload.paper_fee_model is None:
            return policy
        selected, at = paper_fee_model_from_record(self.payload.paper_fee_model)
        return replace(
            policy,
            paper_fee_selection=selected,
            paper_fee_effective_at_utc_ns=at,
        )

    def _checked_answer(self) -> GateAnswer:
        data = self.payload
        originals = data.decision
        derived, policy = originals.derived.restore(), self.evaluation_policy()
        answer = GateAnswer.model_validate(
            plain_object(
                evaluate_stored(
                    originals.intent,
                    originals.inputs,
                    originals.limits,
                    originals.pre_state,
                    derived,
                    policy,
                    aggregate=data.aggregate_context(),
                )
            )
        )
        if canonical_bytes(plain_object(answer)) != canonical_bytes(
            plain_object(data.expected_answer)
        ):
            raise ValueError("v2 actual complete answer differs from its expected answer")
        if content_hash(answer) != data.expected_answer_sha256 or _v2_answer_kind(answer) != (
            data.expected_payload_kind,
            data.expected_payload_sha256,
        ):
            raise ValueError("v2 actual answer metadata differs from its expected metadata")
        _v2_check_bindings(data, answer, derived, policy)
        return answer

    def _record(self, answer: GateAnswer) -> RiskCheckRecord:
        ceiling_hash, guard_hash, sequence = _v2_references(self.payload)
        data = self.payload.decision
        return check_record(
            data.intent,
            answer.verdict,
            prev_hash=data.record_prev_hash,
            at_utc_ns=data.record_at_utc_ns,
            ceiling_set_sha256=ceiling_hash,
            guard_facts_sha256=guard_hash,
            facts_seq=sequence,
            decision_context_sha256=self.context_hash,
        )

    def cited_record(self) -> RiskCheckRecord:
        """Revalidate/re-evaluate before pure record creation; never commit or dispatch."""
        context = type(self).model_validate(plain_object(self.model_dump(warnings="error")))
        return context._record(context._checked_answer())  # noqa: SLF001 - fresh same-class instance

    def replay(
        self,
        *,
        expected_context_hash: str,
        expected_release_sha256: str,
        expected_record_bytes: bytes,
    ) -> ReplayedDecision:
        """Match independent context/release/record anchors and re-evaluate all originals."""
        context = type(self).from_bytes(
            self.to_bytes(), expected_context_hash=expected_context_hash
        )
        return DecisionContextV2._replay_checked(
            context,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
        )

    def _replay_checked(
        self, *, expected_release_sha256: str, expected_record_bytes: bytes
    ) -> ReplayedDecision:
        """Only an uninterrupted fresh byte decode calls this internal stage directly."""
        context = self
        release = _V2_HASH.validate_python(expected_release_sha256, strict=True)
        if release != context.payload.release_sha256:
            raise ValueError("v2 context differs from the external release reference")
        if type(expected_record_bytes) is not bytes:
            raise ValueError("v2 external record must be canonical bytes")
        external = RiskCheckRecord.from_json(expected_record_bytes)
        if external.to_json().encode("ascii") != expected_record_bytes:
            raise ValueError("v2 external record bytes are not canonical")
        answer = context._checked_answer()
        record = context._record(answer)
        if record.to_json().encode("ascii") != expected_record_bytes:
            raise ValueError("v2 reconstructed record differs from the external record")
        return ReplayedDecision(context_hash=context.context_hash, answer=answer, record=record)


CONTEXT_V3_VERSION: Final = 3


class _DecisionV3(_Stored):
    version: Literal[3]
    intent: TradeIntent
    inputs: RiskInputs
    limits: RiskLimitSet
    pre_state: RiskState
    policy: _Policy
    derived: _Derived
    record_prev_hash: Sha256Hex
    record_at_utc_ns: NonnegativeInt


class _PayloadV3(_Stored):
    version: Literal[3]
    decision: _DecisionV3
    native_paper: NativePaperDataSource
    original_ceiling_wire: StrictStr | None
    original_guard_record: JsonObject
    guard_record: JsonObject
    expected_answer: GateAnswer
    expected_answer_sha256: Sha256Hex
    expected_payload_kind: _PayloadKindV2
    expected_payload_sha256: Sha256Hex | None
    release_sha256: Sha256Hex
    paper_fee_model: JsonObject | None
    aggregate: JsonObject | None
    aggregate_states: tuple[RiskState, ...] | None
    settlement_limits: SettlementLimits | None
    settlement_total_loss_fraction: Annotated[ExactDecimal, Field(gt=0, lt=1)] | None
    fast_limits: FastLimits | None = Field(default=None, exclude_if=lambda value: value is None)
    partial_depth_max_age_ns: NonnegativeInt | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    live_ladder: LiveCapitalAllocation | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    def aggregate_context(self) -> AggregateContext | None:
        if self.aggregate is None:
            return None
        return AggregateContext.from_record(self.aggregate, states=self.aggregate_states or ())

    @model_validator(mode="after")
    def _native_bindings(self) -> Self:
        inputs = self.decision.inputs
        if (
            self.decision.intent.book is not RiskBook.PAPER
            or inputs.book is not RiskBook.PAPER
            or inputs.native_paper != self.native_paper
            or self.decision.policy.guard_wire is not None
        ):
            raise ValueError("v3 requires the complete same-cut PAPER inputs")
        # The two records must be equal; one derivation then stands for both (the same
        # record derives the same facts), and native_guard_from_record already refuses a
        # record that is not the canonical record of its own derivation.
        if self.original_guard_record != self.guard_record:
            raise ValueError("v3 native guard and account sources differ")
        guard = native_guard_from_record(self.guard_record)
        if native_guard_record(guard) != self.guard_record or self.guard_record.get(
            "source"
        ) != plain_object(self.native_paper):
            raise ValueError("v3 native guard and account sources differ")
        if (self.aggregate is None) != (self.aggregate_states is None):
            raise ValueError("v3 aggregate context requires its exact state slots")
        self.aggregate_context()
        if self.paper_fee_model is not None:
            paper_fee_model_from_record(self.paper_fee_model)
        _v2_wire(CeilingView, self.original_ceiling_wire)
        _v2_wire(CeilingView, self.decision.policy.ceiling_wire)
        kind, digest = _v2_answer_kind(self.expected_answer)
        if (
            self.expected_answer_sha256 != content_hash(self.expected_answer)
            or self.expected_payload_kind != kind
            or self.expected_payload_sha256 != digest
        ):
            raise ValueError("v3 expected answer metadata changed")
        return self


class _PolicyMemo:
    """The frozen policy one exact payload object was derived into (POLICY-ONCE-PER-CONTEXT).

    It carries no identity of its own in model equality, copies share it, and it is used only
    while the context still holds that same payload object.
    """

    __slots__ = ("payload", "policy")

    def __init__(self, payload: object, policy: EvaluationPolicy) -> None:
        self.payload, self.policy = payload, policy

    def __copy__(self) -> "_PolicyMemo":
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> "_PolicyMemo":
        return self

    def __eq__(self, other: object) -> bool:
        return other is None or isinstance(other, _PolicyMemo)

    def __hash__(self) -> int:
        return 0


class DecisionContextV3(_Stored):
    """Exact native PAPER calculation evidence; grants no runtime source custody."""

    payload: _PayloadV3
    context_hash: Sha256Hex
    _policy: _PolicyMemo | None = PrivateAttr(default=None)

    @model_validator(mode="after")
    def _hash_matches(self) -> Self:
        if self.context_hash != content_hash(self.payload):
            raise ValueError("v3 decision context hash does not match its payload")
        return self

    @classmethod
    def capture(  # noqa: PLR0913 - original complete context capture ABI
        cls,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        pre_state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        *,
        original_ceiling: CeilingView | None,
        original_guard: GuardFacts | PaperNativeGuardFacts | None,
        expected_answer: GateAnswer,
        release_sha256: str,
        record_prev_hash: str,
        record_at_utc_ns: int,
        aggregate: AggregateContext | None = None,
        verify_answer: bool = True,
    ) -> Self:
        if inputs.native_paper is None or type(policy.guard) is not PaperNativeGuardFacts:
            raise ValueError("v3 requires original native PAPER account and guard facts")
        if type(original_guard) is not PaperNativeGuardFacts:
            raise ValueError("v3 requires its original native guard citation")
        original_policy = replace(
            policy,
            guard=None,
            settlement_limits=None,
            settlement_total_loss_fraction=None,
            live_ladder=None,
            fast_limits=None,
            gate_policy=None
            if policy.gate_policy is None
            else replace(policy.gate_policy, partial_depth_max_age_ns=None),
        )
        decision = _DecisionV3.model_validate_json(
            canonical_bytes(
                plain_object(
                    {
                        "version": CONTEXT_V3_VERSION,
                        "intent": intent,
                        "inputs": inputs.canonical_snapshot(),
                        "limits": limits,
                        "pre_state": pre_state,
                        "derived": _Derived.of(derived),
                        "policy": _Policy.of(original_policy),
                        "record_prev_hash": record_prev_hash,
                        "record_at_utc_ns": record_at_utc_ns,
                    }
                )
            )
        )
        expected = GateAnswer.model_validate(plain_object(expected_answer))
        kind, digest = _v2_answer_kind(expected)
        payload = _PayloadV3(
            version=CONTEXT_V3_VERSION,
            decision=decision,
            native_paper=inputs.native_paper,
            original_ceiling_wire=None
            if original_ceiling is None
            else encode(original_ceiling).decode("ascii"),
            original_guard_record=native_guard_record(original_guard),
            guard_record=native_guard_record(policy.guard),
            expected_answer=expected,
            expected_answer_sha256=content_hash(expected),
            expected_payload_kind=kind,
            expected_payload_sha256=digest,
            release_sha256=release_sha256,
            paper_fee_model=_v2_paper_fee_model(policy),
            live_ladder=policy.live_ladder,
            aggregate=None if aggregate is None else aggregate.to_record(),
            aggregate_states=None if aggregate is None else aggregate.states,
            settlement_limits=policy.settlement_limits,
            settlement_total_loss_fraction=policy.settlement_total_loss_fraction,
            fast_limits=policy.fast_limits,
            partial_depth_max_age_ns=None
            if policy.gate_policy is None
            else policy.gate_policy.partial_depth_max_age_ns,
        )
        context = cls(payload=payload, context_hash=content_hash(payload))
        if verify_answer:
            context.checked_answer()
        return context

    def to_bytes(self) -> bytes:
        validated = type(self).model_validate_json(
            canonical_bytes(plain_object(self.model_dump(warnings="error")))
        )
        return canonical_bytes(plain_object(validated))

    @classmethod
    def from_bytes(cls, data: bytes, *, expected_context_hash: str) -> Self:
        expected = _V2_HASH.validate_python(expected_context_hash, strict=True)
        context = cls.model_validate_json(canonical_bytes(loads_strict(data)))
        if context.context_hash != expected or context.to_bytes() != data:
            raise ValueError("v3 context canonical bytes or external reference changed")
        return context

    def evaluation_policy(self) -> EvaluationPolicy:
        """POLICY-ONCE-PER-CONTEXT-20261121 (measured DIAG-NATIVE-CLAIM2-dc22ea40-B: the TX1
        entry lease, publication and claim each rebuilt this policy on the same retained
        context, every time decoding the guard record's native source again; one 2.3 s loop
        block on trader-test aged the quality verdict to 3.1 s and expired the approval): the
        frozen policy of this exact payload object is derived once per context instance and
        reused while the instance still holds that same payload. A copy derives its own."""
        held = self._policy
        if held is not None and held.payload is self.payload:
            return held.policy
        policy = self._evaluation_policy_full()
        self._policy = _PolicyMemo(self.payload, policy)
        return policy

    def _evaluation_policy_full(self) -> EvaluationPolicy:
        data = self.payload
        policy = replace(
            data.decision.policy.restore(),
            guard=native_guard_from_record(data.guard_record),
            live_ladder=data.live_ladder,
            settlement_limits=data.settlement_limits,
            settlement_total_loss_fraction=data.settlement_total_loss_fraction,
            fast_limits=data.fast_limits,
        )
        gates = policy.gate_policy
        if data.partial_depth_max_age_ns is not None:
            if gates is None:
                raise ValueError("a stored partial-depth age belongs to stored gate settings")
            policy = replace(
                policy,
                gate_policy=replace(gates, partial_depth_max_age_ns=data.partial_depth_max_age_ns),
            )
        if data.paper_fee_model is None:
            return policy
        selected, at = paper_fee_model_from_record(data.paper_fee_model)
        return replace(policy, paper_fee_selection=selected, paper_fee_effective_at_utc_ns=at)

    def checked_answer(self) -> GateAnswer:
        data = self.payload
        original = data.decision
        policy, derived = self.evaluation_policy(), original.derived.restore()
        answer = evaluate_stored(
            original.intent,
            original.inputs,
            original.limits,
            original.pre_state,
            derived,
            policy,
            aggregate=data.aggregate_context(),
        )
        if canonical_bytes(plain_object(answer)) != canonical_bytes(
            plain_object(data.expected_answer)
        ):
            raise ValueError("v3 actual complete answer differs from its expected answer")
        if content_hash(answer) != data.expected_answer_sha256 or _v2_answer_kind(answer) != (
            data.expected_payload_kind,
            data.expected_payload_sha256,
        ):
            raise ValueError("v3 actual answer metadata differs from its expected metadata")
        approval = answer.approval or answer.protection_approval
        if approval is not None:
            ceiling_hash, guard_hash, sequence = self._references()
            provenance = approval.provenance
            if (
                policy.dry_run
                or data.original_ceiling_wire != original.policy.ceiling_wire
                or ceiling_hash is None
                or provenance is None
                or provenance.ceiling_set_sha256 != ceiling_hash
                or provenance.guard_snapshot_sha256 != guard_hash
                or provenance.guard_facts_seq != sequence
            ):
                raise ValueError("v3 executable native evidence binding is incomplete")
            checked = (
                policy
                if answer.protection_approval is None
                else replace(policy, dry_run=False, reservation_id=None)
            )
            if not verify_approval(
                original.intent,
                original.inputs,
                original.limits,
                original.pre_state,
                derived,
                checked,
                answer,
                aggregate=data.aggregate_context(),
            ):
                raise ValueError("v3 independent approval verification failed")
        return answer

    def _references(self) -> tuple[str | None, str, int]:
        ceiling = _v2_wire(CeilingView, self.payload.original_ceiling_wire)
        guard = native_guard_from_record(self.payload.original_guard_record)
        ceiling_hash = None
        if ceiling is not None:
            with suppress(ValidationError):
                ceiling_hash = _V2_HASH.validate_python(ceiling.sha256, strict=True)
        return ceiling_hash, guard_snapshot_hash(guard), guard.facts_seq

    def record_for_answer(self, answer: GateAnswer) -> RiskCheckRecord:
        ceiling_hash, guard_hash, sequence = self._references()
        original = self.payload.decision
        return check_record(
            original.intent,
            answer.verdict,
            prev_hash=original.record_prev_hash,
            at_utc_ns=original.record_at_utc_ns,
            ceiling_set_sha256=ceiling_hash,
            guard_facts_sha256=guard_hash,
            facts_seq=sequence,
            decision_context_sha256=self.context_hash,
        )

    def cited_record(self) -> RiskCheckRecord:
        context = type(self).from_bytes(self.to_bytes(), expected_context_hash=self.context_hash)
        return context.record_for_answer(context.checked_answer())

    def replay(
        self,
        *,
        expected_context_hash: str,
        expected_release_sha256: str,
        expected_record_bytes: bytes,
    ) -> ReplayedDecision:
        context = type(self).from_bytes(
            self.to_bytes(), expected_context_hash=expected_context_hash
        )
        return DecisionContextV3._replay_checked(
            context,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
        )

    def _replay_checked(
        self, *, expected_release_sha256: str, expected_record_bytes: bytes
    ) -> ReplayedDecision:
        """Only an uninterrupted fresh byte decode calls this internal stage directly."""
        context = self
        if (
            _V2_HASH.validate_python(expected_release_sha256, strict=True)
            != context.payload.release_sha256
        ):
            raise ValueError("v3 context differs from the external release reference")
        if type(expected_record_bytes) is not bytes:
            raise ValueError("v3 external record must be canonical bytes")
        external = RiskCheckRecord.from_json(expected_record_bytes)
        if external.to_json().encode("ascii") != expected_record_bytes:
            raise ValueError("v3 external record bytes are not canonical")
        answer = context.checked_answer()
        record = context.record_for_answer(answer)
        if record.to_json().encode("ascii") != expected_record_bytes:
            raise ValueError("v3 reconstructed record differs from the external record")
        return ReplayedDecision(context_hash=context.context_hash, answer=answer, record=record)


def decode_decision_context(
    data: bytes, *, expected_context_hash: str
) -> DecisionContextV2 | DecisionContextV3:
    """Decode only explicit complete-context versions; never retry a malformed version.

    DECODE-ONCE-PER-JOB-20261122: inside one job (a Writer publish job or one synchronous
    risk judge) each exact (bytes, expected hash) pair is fully decoded and checked once;
    every caller gets an independent deep copy of that checked context (it holds mutable
    JSON objects). Measured DIAG-PATHNEXT-b0096a03-B: one decision job decoded the same
    context bytes five times (``from_bytes`` x5). Outside a job each call is the full decode.
    """
    if type(data) is not bytes:
        raise ValueError("decision context requires canonical bytes")
    if type(expected_context_hash) is not str:
        return _decode_decision_context_full(data, expected_context_hash=expected_context_hash)
    return once_by_bytes_detached(
        "decision_context/" + expected_context_hash,
        data,
        lambda: _decode_decision_context_full(data, expected_context_hash=expected_context_hash),
        deepcopy,
    )


def _decode_decision_context_full(
    data: bytes, *, expected_context_hash: str
) -> DecisionContextV2 | DecisionContextV3:
    """The original complete decode and check of one context byte value."""
    record = loads_strict(data)
    if not isinstance(record, dict) or not isinstance(record.get("payload"), dict):
        raise TypeError("decision context envelope is malformed")
    version = record["payload"].get("version")
    if type(version) is not int:
        raise ValueError("decision context version must be explicit")
    if version == CONTEXT_V2_VERSION:
        return DecisionContextV2.from_bytes(data, expected_context_hash=expected_context_hash)
    if version == CONTEXT_V3_VERSION:
        return DecisionContextV3.from_bytes(data, expected_context_hash=expected_context_hash)
    raise ValueError("only complete decision context v2/v3 can be decoded")


def _decode_replayed_context(
    data: bytes,
    *,
    expected_context_hash: str,
    expected_release_sha256: str,
    expected_record_bytes: bytes,
) -> tuple[DecisionContextV2 | DecisionContextV3, ReplayedDecision]:
    """Reconstruct bytes and check every external anchor before returning this fresh graph.

    No caller-owned model, callback, await or cross-call memoized approval enters
    the interval between decoding and replay. Public model replay still rebuilds
    its potentially mutated caller graph before entering the same checked stage.
    """
    context = decode_decision_context(data, expected_context_hash=expected_context_hash)
    result = context._replay_checked(  # noqa: SLF001 - fresh decoder-owned graph, no external call
        expected_release_sha256=expected_release_sha256,
        expected_record_bytes=expected_record_bytes,
    )
    return context, result


def capture_decision_context(  # noqa: PLR0913 - original complete context capture ABI
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    pre_state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    *,
    original_ceiling: CeilingView | None,
    original_guard: GuardFacts | PaperNativeGuardFacts | None,
    expected_answer: GateAnswer,
    release_sha256: str,
    record_prev_hash: str,
    record_at_utc_ns: int,
    aggregate: AggregateContext | None = None,
    verify_answer: bool = True,
) -> DecisionContextV2 | DecisionContextV3:
    """Capture native PAPER as v3 and preserve every ordinary v2 operand and byte.

    ``verify_answer=False`` (native v3 only; ONE-EVALUATION-AND-YIELD-20261121) skips the
    capture-time re-evaluation for an executable answer whose commit replays these exact
    bytes before any write and refuses any other answer or record; v2 always verifies.
    """
    if inputs.native_paper is not None:
        return DecisionContextV3.capture(
            intent,
            inputs,
            limits,
            pre_state,
            derived,
            policy,
            original_ceiling=original_ceiling,
            original_guard=original_guard,
            expected_answer=expected_answer,
            release_sha256=release_sha256,
            record_prev_hash=record_prev_hash,
            record_at_utc_ns=record_at_utc_ns,
            aggregate=aggregate,
            verify_answer=verify_answer,
        )
    if original_guard is not None and not isinstance(original_guard, GuardFacts):
        raise ValueError("ordinary v2 context requires its original legacy guard")
    return DecisionContextV2.capture(
        intent,
        inputs,
        limits,
        pre_state,
        derived,
        policy,
        original_ceiling=original_ceiling,
        original_guard=original_guard,
        expected_answer=expected_answer,
        release_sha256=release_sha256,
        record_prev_hash=record_prev_hash,
        record_at_utc_ns=record_at_utc_ns,
        aggregate=aggregate,
    )
