"""LE2 immutable learning records and exact economic shortfall (pure L0).

Learning PLAN LE2/5.1 and LR-11. Raw observations use existing bounded Decimal inputs;
recurring ratios remain normalized fractions. Prec34 display and its explicit residual
never replace observed settlement PnL, commission assets or exchange quantum rules.
C1 is deterministic from supplied facts/policy; missing facts are UNKNOWN. Records and
content identities confer no actor, gate, config, exchange or runtime authority.
"""

from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    StrictBool,
    StrictInt,
    ValidationInfo,
    model_validator,
)

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import ModelId
from trader_domain.brain_outputs import ObjectionLevel, Stance
from trader_domain.brain_pack import RegimeBucket
from trader_domain.brain_used_weights import UsedRoleEvidenceV1
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import Asset, PositionDirection
from trader_domain.initial_risk import linear_initial_risk
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, RecordDecimal, Ref
from trader_domain.learn_stats import LEARN_CTX, native_decimal
from trader_domain.manage_vocab import ExitCategory, Truth
from trader_domain.market_quality import VerdictStatus
from trader_domain.regime_v1 import RegimeGroup
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex
from trader_domain.risk_sizing import KellyPhase
from trader_domain.venues import InstrumentKey, MarginModel, VenueId, margin_model_of, venue_of

D = Decimal


def _native_number(value: object, info: ValidationInfo) -> object:
    if info.mode == "python":
        if type(value) is not Decimal:
            raise ValueError("native learning values require Decimal, never numeric text")
        return native_decimal(value)
    return value


LearningRawDecimal = Annotated[RawDecimal, BeforeValidator(_native_number)]
LearningRecordDecimal = Annotated[RecordDecimal, BeforeValidator(_native_number)]
Positive = Annotated[LearningRawDecimal, Field(gt=0)]
NonNegative = Annotated[LearningRawDecimal, Field(ge=0)]
Share = Annotated[LearningRawDecimal, Field(ge=0, le=1)]
Percent = Annotated[LearningRawDecimal, Field(ge=0, le=100)]
MAX_RATIO_BITS = 8192
MAX_EXECUTION_LEGS = 256
PERCENT_TOTAL = 100
# COIN-M-REMOVED-20261127 and FUTURES-ONLY-BUILD-20261127: only linear USDT/USDC (and Kraken
# PF USD) perpetuals are traded, so the shortfall economics are linear only.
_LINEAR_MODELS = frozenset(
    {
        MarginModel.BINANCE_USDM,
        MarginModel.BYBIT_LINEAR,
        MarginModel.OKX_SWAP,
        MarginModel.KRAKEN_PF,
    }
)


def _ratio_integer(value: int) -> int:
    if value.bit_length() > MAX_RATIO_BITS:
        raise ValueError("exact ratio exceeds its integer allocation bound")
    return value


RatioInteger = Annotated[StrictInt, AfterValidator(_ratio_integer)]


class ExactRatio(LabModel):
    """Normalized bounded rational; plain integers, not a rounded cash amount."""

    numerator: RatioInteger
    denominator: Annotated[RatioInteger, Field(gt=0)]

    @model_validator(mode="after")
    def _normalized(self) -> Self:
        fraction = Fraction(self.numerator, self.denominator)
        if (fraction.numerator, fraction.denominator) != (self.numerator, self.denominator):
            raise ValueError("exact ratio must be normalized with positive denominator")
        return self

    @classmethod
    def of(cls, value: Fraction) -> Self:
        return cls(numerator=value.numerator, denominator=value.denominator)

    def fraction(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)

    def display(self) -> Decimal:
        """Prec34 display only; the residual is recorded separately by shortfall."""
        with localcontext(LEARN_CTX):
            return D(self.numerator) / D(self.denominator)


class EntryLeg(LabModel):
    quantity: Positive
    fill_price: Positive
    arrival_mark: Positive
    exchange_ns: Nanoseconds


class ExitLeg(LabModel):
    quantity: Positive
    fill_price: Positive
    decision_mark: Positive
    exchange_ns: Nanoseconds


class CashEvent(LabModel):
    """Signed funding credit, or signed fee debit (a rebate is a negative fee)."""

    event_ref: Ref
    asset: Asset
    amount: LearningRawDecimal
    at_ns: Nanoseconds
    liquidity: Literal["MAKER", "TAKER", "FUNDING"]


class ShortfallInput(LabModel):
    margin_model: MarginModel
    side: PositionDirection
    settlement_asset: Asset
    contract_multiplier: Positive
    planned_entry: Positive
    planned_stop: Positive
    decision_mark: Positive
    entries: Annotated[tuple[EntryLeg, ...], Field(min_length=1, max_length=MAX_EXECUTION_LEGS)]
    exits: Annotated[tuple[ExitLeg, ...], Field(min_length=1, max_length=MAX_EXECUTION_LEGS)]
    fees: Annotated[tuple[CashEvent, ...] | None, Field(max_length=MAX_EXECUTION_LEGS)]
    funding: Annotated[tuple[CashEvent, ...] | None, Field(max_length=MAX_EXECUTION_LEGS)]
    observed_net_pnl: LearningRawDecimal | None
    observed_ledger_ref: Ref | None

    @model_validator(mode="after")
    def _complete_closed_position(self) -> Self:
        if self.side is PositionDirection.FLAT:
            raise ValueError("shortfall needs LONG or SHORT")
        if self.planned_entry == self.planned_stop:
            raise ValueError("planned risk unit must be positive")
        if self.side is PositionDirection.LONG and self.planned_stop >= self.planned_entry:
            raise ValueError("a long planned stop is on the loss side")
        if self.side is PositionDirection.SHORT and self.planned_stop <= self.planned_entry:
            raise ValueError("a short planned stop is on the loss side")
        if self.margin_model not in _LINEAR_MODELS:
            raise ValueError("linear contracts only: coin-margined contracts are not traded")
        if self.margin_model is not MarginModel.OKX_SWAP and self.contract_multiplier != 1:
            raise ValueError("base-sized linear contracts have multiplier one")
        incoming = sum((Fraction(leg.quantity) for leg in self.entries), Fraction())
        outgoing = sum((Fraction(leg.quantity) for leg in self.exits), Fraction())
        if incoming != outgoing:
            raise ValueError("a closed trade has equal exact entry and exit quantities")
        events = (*(self.fees or ()), *(self.funding or ()))
        if len({event.event_ref for event in events}) != len(events):
            raise ValueError("cash events are distinct, never counted twice")
        if any(event.asset != self.settlement_asset for event in events):
            raise ValueError("a foreign cash asset needs an observed conversion, never guessed FX")
        if any(event.liquidity == "FUNDING" for event in self.fees or ()) or any(
            event.liquidity != "FUNDING" for event in self.funding or ()
        ):
            raise ValueError("fee and funding events have their explicit native kinds")
        if (self.observed_net_pnl is None) != (self.observed_ledger_ref is None):
            raise ValueError("observed net PnL and its ledger reference occur together")
        return self


class Shortfall(LabModel):
    risk_unit: ExactRatio
    gross_pnl: ExactRatio
    signal: ExactRatio
    entry_delay: ExactRatio
    entry_spread_impact: ExactRatio
    exit_cost: ExactRatio
    fee_r: ExactRatio | None
    funding_r: ExactRatio | None
    economic_net_r: ExactRatio | None
    display_residual: ExactRatio | None
    observed_net_r: ExactRatio | None
    settlement_difference_r: ExactRatio | None

    def terms(self) -> tuple[ExactRatio, ...] | None:
        if self.fee_r is None or self.funding_r is None:
            return None
        return (
            self.signal,
            self.entry_delay,
            self.entry_spread_impact,
            self.exit_cost,
            self.fee_r,
            self.funding_r,
        )

    @model_validator(mode="after")
    def _identity(self) -> Self:
        terms = self.terms()
        if terms is None:
            if self.economic_net_r is not None or self.display_residual is not None:
                raise ValueError("missing cash facts leave economic net and residual unknown")
        else:
            exact = sum((term.fraction() for term in terms), Fraction())
            display = sum((Fraction(term.display()) for term in terms), Fraction())
            if self.economic_net_r is None or self.economic_net_r.fraction() != exact:
                raise ValueError("economic net equals the exact component sum")
            if self.display_residual is None or self.display_residual.fraction() != exact - display:
                raise ValueError("display residual bridges the displayed terms to the exact sum")
        if self.risk_unit.fraction() <= 0:
            raise ValueError("risk unit is positive")
        if self.observed_net_r is None or self.economic_net_r is None:
            if self.settlement_difference_r is not None:
                raise ValueError("settlement difference requires both observed and economic net")
        elif self.settlement_difference_r is None or self.settlement_difference_r.fraction() != (
            self.observed_net_r.fraction() - self.economic_net_r.fraction()
        ):
            raise ValueError("observed ledger net remains separate from idealized economics")
        return self


def shortfall(value: ShortfallInput) -> Shortfall:
    """PLAN5.1, exact quantity-weighted linear terms; missing cash stays unknown."""
    data = ShortfallInput.model_validate(value)
    sign = 1 if data.side is PositionDirection.LONG else -1
    multiplier = Fraction(data.contract_multiplier)
    total = sum((Fraction(leg.quantity) for leg in data.entries), Fraction())
    risk = linear_initial_risk(
        planned_entry=data.planned_entry,
        initial_stop=data.planned_stop,
        quantity=total,
        contract_multiplier=data.contract_multiplier,
    )
    decision = Fraction(data.decision_mark)
    arrival = sum(
        (Fraction(x.quantity) * Fraction(x.arrival_mark) for x in data.entries), Fraction()
    )
    filled_in = sum(
        (Fraction(x.quantity) * Fraction(x.fill_price) for x in data.entries), Fraction()
    )
    exit_decision = sum(
        (Fraction(x.quantity) * Fraction(x.decision_mark) for x in data.exits), Fraction()
    )
    filled_out = sum(
        (Fraction(x.quantity) * Fraction(x.fill_price) for x in data.exits), Fraction()
    )
    scale = sign * multiplier / risk
    signal = scale * (exit_decision - total * decision)
    delay = -scale * (arrival - total * decision)
    spread = -scale * (filled_in - arrival)
    exit_cost = scale * (filled_out - exit_decision)
    gross = sign * multiplier * (filled_out - filled_in)
    fees = (
        None
        if data.fees is None
        else -sum((Fraction(x.amount) for x in data.fees), Fraction()) / risk
    )
    funding = (
        None
        if data.funding is None
        else sum((Fraction(x.amount) for x in data.funding), Fraction()) / risk
    )
    terms = (signal, delay, spread, exit_cost, fees, funding)
    net = None if fees is None or funding is None else gross / risk + fees + funding
    residual = None
    if net is not None:
        residual = net - sum(
            (Fraction(ExactRatio.of(x).display()) for x in terms if x is not None), Fraction()
        )
    observed = None if data.observed_net_pnl is None else Fraction(data.observed_net_pnl) / risk
    difference = None if observed is None or net is None else observed - net
    return Shortfall(
        risk_unit=ExactRatio.of(risk),
        gross_pnl=ExactRatio.of(gross),
        signal=ExactRatio.of(signal),
        entry_delay=ExactRatio.of(delay),
        entry_spread_impact=ExactRatio.of(spread),
        exit_cost=ExactRatio.of(exit_cost),
        fee_r=None if fees is None else ExactRatio.of(fees),
        funding_r=None if funding is None else ExactRatio.of(funding),
        economic_net_r=None if net is None else ExactRatio.of(net),
        display_residual=None if residual is None else ExactRatio.of(residual),
        observed_net_r=None if observed is None else ExactRatio.of(observed),
        settlement_difference_r=None if difference is None else ExactRatio.of(difference),
    )


class CauseCode(StrEnum):
    SLIPPAGE = "SLIPPAGE"
    LATE_ENTRY = "LATE_ENTRY"
    STOP_TOO_TIGHT = "STOP_TOO_TIGHT"
    STOP_TOO_WIDE = "STOP_TOO_WIDE"
    EARLY_EXIT = "EARLY_EXIT"
    EXECUTION_FAILURE = "EXECUTION_FAILURE"
    DATA_QUALITY = "DATA_QUALITY"
    WRONG_REGIME = "WRONG_REGIME"
    BAD_POSITION_SIZE = "BAD_POSITION_SIZE"
    RISK_ERROR = "RISK_ERROR"
    EXCESSIVE_LEVERAGE = "EXCESSIVE_LEVERAGE"
    OVERTRADING = "OVERTRADING"
    NEWS = "NEWS"
    NORMAL_LOSS = "NORMAL_LOSS"
    TREND_REVERSAL = "TREND_REVERSAL"
    ABNORMAL_VOLATILITY = "ABNORMAL_VOLATILITY"
    UNKNOWN = "UNKNOWN"


C1_CODES = tuple(CauseCode)[:13]


class AutopsyPolicy(LabModel):
    """Required caller-owned LR thresholds; these are not new registered config defaults."""

    policy_hash: Sha256Hex
    slip_excess_fraction: Share
    late_entry_extension_r: NonNegative
    stop_min_atr: NonNegative
    stop_max_atr: Positive
    early_exit_r: NonNegative
    overtrading_excess_fraction: NonNegative
    news_window_ns: Nanoseconds
    good_process_score: Share
    loss_overrun_r: NonNegative
    good_loss_causes: tuple[CauseCode, ...]

    @model_validator(mode="after")
    def _policy(self) -> Self:
        if self.stop_min_atr > self.stop_max_atr:
            raise ValueError("autopsy stop interval is ordered")
        if len(set(self.good_loss_causes)) != len(self.good_loss_causes):
            raise ValueError("good-loss causes occur once")
        return self


class C1Facts(LabModel):
    """Measured comparisons, not AI verdicts; None never means a clean check."""

    actual_slippage_r: LearningRawDecimal | None
    model_slippage_r: NonNegative | None
    late_entry_extension_r: LearningRawDecimal | None
    stop_distance_atr: NonNegative | None
    left_on_table_r: LearningRawDecimal | None
    execution_incidents: Nanoseconds | None
    data_quality_incident: Truth
    expected_regime: RegimeGroup | None
    observed_regime: RegimeGroup
    realised_risk: NonNegative | None
    approved_risk: NonNegative | None
    risk_errors: Nanoseconds | None
    actual_leverage: Positive | None
    approved_leverage: Positive | None
    trade_count: Nanoseconds | None
    baseline_trade_count: Positive | None
    nearest_news_distance_ns: Nanoseconds | None


class CauseCheck(LabModel):
    cause: CauseCode
    incident: Truth


class C1Report(LabModel):
    checks: tuple[CauseCheck, ...]

    @model_validator(mode="after")
    def _catalogue(self) -> Self:
        if tuple(check.cause for check in self.checks) != C1_CODES:
            raise ValueError("C1 checks cover the exact ordered catalogue")
        return self

    @property
    def all_clean(self) -> bool:
        return all(check.incident is Truth.FALSE for check in self.checks)


def c1_causes(facts: C1Facts, policy: AutopsyPolicy) -> C1Report:
    """Code comparisons from LR70/LE2; unbound C2 evidence remains UNKNOWN."""
    f = C1Facts.model_validate(facts)
    p = AutopsyPolicy.model_validate(policy)

    def known(*, value: bool | None) -> Truth:
        return Truth.UNKNOWN if value is None else Truth.TRUE if value else Truth.FALSE

    slip = (
        None
        if f.actual_slippage_r is None or f.model_slippage_r is None
        else (
            Fraction(f.actual_slippage_r)
            > Fraction(f.model_slippage_r) * (1 + Fraction(p.slip_excess_fraction))
        )
    )
    regime = (
        None
        if f.expected_regime in (None, RegimeGroup.UNKNOWN)
        or f.observed_regime is RegimeGroup.UNKNOWN
        else f.expected_regime != f.observed_regime
    )
    values = (
        known(value=slip),
        known(
            value=None
            if f.late_entry_extension_r is None
            else f.late_entry_extension_r > p.late_entry_extension_r
        ),
        known(value=None if f.stop_distance_atr is None else f.stop_distance_atr < p.stop_min_atr),
        known(value=None if f.stop_distance_atr is None else f.stop_distance_atr > p.stop_max_atr),
        known(value=None if f.left_on_table_r is None else f.left_on_table_r >= p.early_exit_r),
        known(value=None if f.execution_incidents is None else f.execution_incidents > 0),
        f.data_quality_incident,
        known(value=regime),
        known(
            value=None
            if f.realised_risk is None or f.approved_risk is None
            else f.realised_risk > f.approved_risk
        ),
        known(value=None if f.risk_errors is None else f.risk_errors > 0),
        known(
            value=None
            if f.actual_leverage is None or f.approved_leverage is None
            else f.actual_leverage > f.approved_leverage
        ),
        known(
            value=None
            if f.trade_count is None or f.baseline_trade_count is None
            else Fraction(f.trade_count)
            > Fraction(f.baseline_trade_count) * (1 + Fraction(p.overtrading_excess_fraction))
        ),
        known(
            value=None
            if f.nearest_news_distance_ns is None
            else f.nearest_news_distance_ns <= p.news_window_ns
        ),
    )
    return C1Report(
        checks=tuple(
            CauseCheck(cause=cause, incident=value)
            for cause, value in zip(C1_CODES, values, strict=True)
        )
    )


class LossClass(StrEnum):
    GOOD_LOSS = "GOOD_LOSS"
    BAD_LOSS = "BAD_LOSS"


def loss_class(
    *,
    process_score: Decimal | None,
    realised_r: Decimal,
    planned_loss_r: Decimal,
    primary_cause: CauseCode,
    checks: C1Report,
    policy: AutopsyPolicy,
) -> LossClass:
    """LR-11 conservative truth table; missing process/C1 evidence cannot be GOOD."""
    p = AutopsyPolicy.model_validate(policy)
    report = C1Report.model_validate(checks)
    # Reuse the strict record boundary, never coerce corrupt native numbers or enums.
    inputs = LossInputs(
        process_score=process_score,
        realised_r=realised_r,
        planned_loss_r=planned_loss_r,
        primary_cause=primary_cause,
    )
    good = (
        inputs.process_score is not None
        and inputs.process_score >= p.good_process_score
        and (
            Fraction(inputs.realised_r)
            >= -Fraction(inputs.planned_loss_r) - Fraction(p.loss_overrun_r)
        )
        and report.all_clean
        and inputs.primary_cause in p.good_loss_causes
    )
    return LossClass.GOOD_LOSS if good else LossClass.BAD_LOSS


class LossInputs(LabModel):
    process_score: Share | None
    realised_r: LearningRecordDecimal
    planned_loss_r: NonNegative
    primary_cause: CauseCode


class TrainingOrigin(StrEnum):
    RULE = "RULE"
    BRAIN_PLAN = "BRAIN_PLAN"
    FAST_PATH = "FAST_PATH"
    MANUAL = "MANUAL"


class TradeIdentity(LabModel):
    trade_id: Ref
    book: RiskBook
    venue: VenueId
    key: InstrumentKey
    family: ContractFamily
    side: PositionDirection
    origin: TrainingOrigin
    lineage_id: Ref | None
    strategy_version_id: Ref | None
    rule_version: Ref | None
    plan_id: Ref | None
    plan_family_id: Ref | None
    decision_id: Ref | None
    trade_intent_id: Ref
    limit_set_hash: Sha256Hex
    adapt_set_id: Ref
    brain_weight_snapshot_hash: Sha256Hex
    fill_model_version: Ref
    cost_model_version: Ref
    cluster_id: Ref

    @model_validator(mode="after")
    def _identity(self) -> Self:
        InstrumentKey(self.key.segment, self.key.symbol)
        if venue_of(self.key.segment) is not self.venue or self.side is PositionDirection.FLAT:
            raise ValueError("trade identity has the actual venue and non-flat direction")
        if self.origin is not TrainingOrigin.MANUAL and (self.plan_id is None) == (
            self.plan_family_id is None
        ):
            raise ValueError("an automated example names exactly one plan or plan family")
        return self


class TradeTiming(LabModel):
    trigger_event_t: Nanoseconds
    decision_ns: Nanoseconds
    order_send_ns: Nanoseconds
    first_fill_t: Nanoseconds
    exit_trigger_t: Nanoseconds
    last_fill_t: Nanoseconds
    holding_s: NonNegative
    entry_to_stop_window_ms: NonNegative | None


class FrozenContext(LabModel):
    regime_entry: RegimeBucket | Literal["UNKNOWN"]
    regime_exit: RegimeBucket | Literal["UNKNOWN"]
    bocpd_alarm: Truth
    session: Ref
    sigma_1h: NonNegative | None
    atr14: NonNegative | None
    spread_bps: NonNegative | None
    depth_half_percent: NonNegative | None
    imbalance: LearningRawDecimal | None
    btc_shock_state: Ref
    funding: LearningRawDecimal | None
    oi_change: LearningRawDecimal | None
    event_window: Truth
    dq_verdict: VerdictStatus
    liquidity_tercile: Annotated[StrictInt, Field(ge=1, le=3)] | None
    pack_hash: Sha256Hex


class RoleBrainRecord(LabModel):
    role: Role
    provider: ProviderId
    model: ModelId
    cli_version: Ref
    stance: Stance
    probability_up: Percent | None
    probability_flat: Percent | None
    probability_down: Percent | None
    p_tp_first_pct: Percent | None
    objection_level: ObjectionLevel
    stated_ev_r: LearningRecordDecimal | None
    confidence_pct: Percent | None
    weight_in_force: Share | None
    latency_ns: Nanoseconds | None
    dissent: StrictBool
    self_critique_answer_refs: tuple[Ref, ...]
    original_output_ref: Ref
    used_weight_evidence: UsedRoleEvidenceV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _weight_source(self) -> Self:
        """Keep native advisory/per-horizon evidence without inventing a scalar.

        The complete before-ENTRY bundle retains both forecast horizons and their
        native pool/snapshot values. This row names the original role evidence;
        it neither chooses one horizon nor authenticates the bundle's custody.
        """
        evidence = self.used_weight_evidence
        if evidence is None:
            if self.weight_in_force is None:
                raise ValueError("a non-scalar role weight needs original USED role evidence")
            return self
        if self.weight_in_force is not None:
            raise ValueError("native advisory or per-horizon evidence has no single scalar weight")
        if (evidence.role, evidence.provider, evidence.model_id) != (
            self.role,
            self.provider,
            self.model,
        ):
            raise ValueError("USED weight evidence describes the same role, provider and model")
        if self.role is Role.FORECASTER:
            if evidence.numeric_weight_semantics != "PER_HORIZON_FORECAST_POOL":
                raise ValueError("a forecaster retains its separate original per-horizon pools")
        elif self.role in (Role.BULL, Role.BEAR, Role.RISK, Role.FINAL):
            if evidence.numeric_weight_semantics != "NOT_APPLICABLE":
                raise ValueError("an advisory role has no original numeric voting weight")
        else:
            raise ValueError("this role has no recorded non-scalar weight semantics")
        return self

    @model_validator(mode="after")
    def _probabilities(self) -> Self:
        parts = (self.probability_up, self.probability_flat, self.probability_down)
        if any(x is None for x in parts):
            if not all(x is None for x in parts):
                raise ValueError("a probability vector is complete or unknown")
        elif sum((Fraction(x) for x in parts if x is not None), Fraction()) != PERCENT_TOTAL:
            raise ValueError("probabilities sum to 100; confidence remains a separate record")
        return self


class MultiplierRecord(LabModel):
    name: Ref
    value: Share
    source_ref: Ref


class FrozenPlan(LabModel):
    trigger_spec_hash: Sha256Hex
    planned_entry: Positive
    planned_stop: Positive
    planned_tps: tuple[Positive, ...]
    invalidation_spec_hash: Sha256Hex
    valid_until_ns: Nanoseconds
    planned_r: LearningRecordDecimal
    requested_risk_fraction: Share
    approved_risk_fraction: Share
    multiplier_chain: tuple[MultiplierRecord, ...]
    kelly_phase: KellyPhase
    kelly_state_ref: Ref

    @model_validator(mode="after")
    def _chain(self) -> Self:
        names = tuple(item.name for item in self.multiplier_chain)
        if len(set(names)) != len(names) or "m_learn" not in names:
            raise ValueError("the recorded multiplier chain has distinct keys including m_learn")
        return self


def fill_vwap(legs: tuple[EntryLeg, ...] | tuple[ExitLeg, ...]) -> Fraction:
    """The one price at which the legs' total quantity has the same economics as the legs.

    Quantity-weighted, as in the linear shortfall. Kept as an exact ratio: a VWAP of unequal
    legs is often recurring (1 at 100 and 2 at 101 is 302/3).
    """
    if not legs:
        raise ValueError("a VWAP needs at least one fill")
    quantity = sum((Fraction(leg.quantity) for leg in legs), Fraction())
    return sum((Fraction(leg.quantity) * Fraction(leg.fill_price) for leg in legs), Fraction()) / (
        quantity
    )


class ExecutionRecord(LabModel):
    shortfall_input: ShortfallInput
    entry_vwap: ExactRatio
    exit_vwap: ExactRatio
    rejects: tuple[Ref, ...]
    latency_segment_refs: tuple[Ref, ...]
    protection_incident_refs: tuple[Ref, ...] | None

    @model_validator(mode="after")
    def _bound_vwaps(self) -> Self:
        data = self.shortfall_input
        if self.entry_vwap.fraction() != fill_vwap(
            data.entries
        ) or self.exit_vwap.fraction() != fill_vwap(data.exits):
            raise ValueError("recorded VWAPs are the exact quantity-weighted fills of the legs")
        return self


class TradePath(LabModel):
    mfe_r: LearningRecordDecimal | None
    mfe_at_ns: Nanoseconds | None
    mae_r: LearningRecordDecimal | None
    mae_at_ns: Nanoseconds | None
    barrier_label: Literal["TP_FIRST", "STOP_FIRST", "NONE", "UNKNOWN"]
    post_exit_1h_r: LearningRecordDecimal | None
    post_exit_4h_r: LearningRecordDecimal | None
    post_exit_24h_r: LearningRecordDecimal | None
    path_complete: StrictBool


class TradeOutcome(LabModel):
    observed_pnl: LearningRawDecimal | None
    observed_pnl_asset: Asset | None
    gross_r: LearningRecordDecimal | None
    net_r: LearningRecordDecimal | None
    shortfall: Shortfall
    exit_reason: ExitCategory
    loss_class: LossClass | None
    causes: tuple[CauseCode, ...]
    quality_flags: tuple[Ref, ...]
    excluded_from_learning: StrictBool


class TrainingExample(LabModel):
    schema_version: Literal[1] = 1
    example_id: Annotated[Ref, Field(pattern=r"^tex_[0-9A-HJKMNP-TV-Z]{26}$")]
    release_id: Ref
    identity: TradeIdentity
    timing: TradeTiming
    context: FrozenContext
    brains: tuple[RoleBrainRecord, ...]
    plan: FrozenPlan
    execution: ExecutionRecord
    path: TradePath
    outcome: TradeOutcome

    def _check_observed_returns(self) -> None:
        data = self.execution.shortfall_input
        outcome = self.outcome
        result = outcome.shortfall
        asset = None if data.observed_net_pnl is None else data.settlement_asset
        if outcome.observed_pnl != data.observed_net_pnl or outcome.observed_pnl_asset != asset:
            raise ValueError("observed outcome cash and asset bind the actual ledger amount")
        gross_r = ExactRatio.of(result.gross_pnl.fraction() / result.risk_unit.fraction()).display()
        if outcome.gross_r != gross_r:
            raise ValueError("gross R binds the exact observed-fill economic computation")
        observed_r = None if result.observed_net_r is None else result.observed_net_r.display()
        if outcome.net_r != observed_r:
            raise ValueError(
                "net R is the observed ledger return, never a substituted economic net"
            )

    @model_validator(mode="after")
    def _bound_observations(self) -> Self:
        identity = self.identity
        data = self.execution.shortfall_input
        if (
            margin_model_of(identity.key.segment) is not data.margin_model
            or identity.side is not data.side
        ):
            raise ValueError("execution data belongs to the native instrument and direction")
        if (
            self.plan.planned_entry != data.planned_entry
            or self.plan.planned_stop != data.planned_stop
        ):
            raise ValueError("shortfall risk uses the frozen planned entry and stop")
        if self.outcome.shortfall != shortfall(data):
            raise ValueError("recorded shortfall must equal its exact execution inputs")
        self._check_observed_returns()
        roles = tuple(item.role for item in self.brains)
        if len(set(roles)) != len(roles):
            raise ValueError("each brain role occurs once in a training example")
        must_exclude = (
            identity.origin is TrainingOrigin.MANUAL
            or bool(self.outcome.quality_flags)
            or (self.context.dq_verdict not in (VerdictStatus.PASS, VerdictStatus.WARN))
            or data.fees is None
            or data.funding is None
            or data.observed_net_pnl is None
            or (self.execution.protection_incident_refs is None)
        )
        if must_exclude and not self.outcome.excluded_from_learning:
            raise ValueError(
                "manual, incomplete or quality-tainted examples remain recorded but excluded"
            )
        return self
