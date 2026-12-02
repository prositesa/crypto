"""The answer of the risk engine: the verdict, the approved order intent and the AI's view (L0).

Owner document: RISK_PORTFOLIO.md section 2 (``RiskVerdict`` fields and their meaning, RK-10 to
    RK-14), RK-64 (feasibility); TOOLS.md TL-24 (``calculate_risk``: APPROVED, APPROVED_CLIPPED,
    REJECTED); GLOSSARY.md 2.12; the Phase 4 plan of 2026-10-15 (task R2, decisions D-02 and D-03,
    hand-off H5-01 and H5-05); the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md,
    task MV1: the listing segment of a verdict).
Filled in: Phase 4 (AR-P-04), task R2; multi-venue task MV1 added ``RiskVerdict.venue`` (the
    listing segment of the judged intent) and the venue check of ``check_record``.

A ``RiskVerdict`` is APPROVED, APPROVED_CLIPPED (smaller than asked, ``RISK.SIZE_CLIPPED`` plus the
binding code) or REJECTED (D-03: the GLOSSARY and TOOLS names; REDUCED is not a verdict). Its
fields are checked against each other on construction, so a verdict cannot contradict itself: a
rejection names a code that rejects in its book and carries no size; an approval of a
risk-increasing intent carries a size, a leverage, a margin type and a lifetime; an approval of a
risk-reducing intent carries no sizing field (RISK_PORTFOLIO section 2). A verdict names the
listing segment of the intent it judges (``venue``): an approval of one segment never stands for
another, and ``check_record`` refuses a verdict whose segment is not the intent's.

An ``ApprovedOrderIntent`` is what Phase 5 receives for an approved entry: the step-aligned
quantity, the tick-aligned prices, the stop plan, the target leverage and margin type, and the
preconditions of changing them. It is sealed with the hash of its content; ``verify`` refuses one
built by hand whose hash does not match.

``AiRiskView`` is all the AI ever sees of a verdict (D-02): the decision, the codes, the binding
constraint, fractions of equity and R. It has no balance, no amount in a currency and no key
name. No I/O, no clock.
"""

from collections.abc import Mapping
from decimal import Context, Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    Asset,
    MarginType,
    PositionDirection,
    Side,
    Symbol,
)
from trader_domain.risk_codes import CodeKind, RiskCode, catalogue_order, code_kind
from trader_domain.risk_intent import (
    MAX_TAKE_PROFITS,
    AuthorityKind,
    IntentAction,
    IntentEffect,
    IntentOrigin,
    MarginPreference,
    OrderKind,
    ReferenceSymbol,
    RiskBook,
    TimeInForce,
    TradeIntent,
    WorkingType,
    authority_ref_valid,
)
from trader_domain.risk_limits import LeverageCap, LimitSetStatus
from trader_domain.risk_records import (
    UNSEALED,
    ExactDecimal,
    JsonObject,
    ReasonCodes,
    RecordIntegrityError,
    RecordKind,
    RiskCheckRecord,
    Sha256Hex,
    content_hash,
    plain_object,
)
from trader_domain.risk_scope import ScopeKind
from trader_domain.risk_trace import UsedRiskTrace
from trader_domain.venues import InstrumentKey, VenueId, venue_of

_ALIGNMENT: Final = Context(prec=4 * DECIMAL_MAX_DIGITS)
"""Engineering bound, no document id: room for the integer quotient of a quantity and its step."""


class VerdictDecision(StrEnum):
    """The three verdicts (plan decision D-03)."""

    APPROVED = "APPROVED"
    APPROVED_CLIPPED = "APPROVED_CLIPPED"
    REJECTED = "REJECTED"


class SettingPrecondition(StrEnum):
    """What must hold before Phase 5 changes an account setting for an approved entry."""

    FLAT_FOR_MARGIN_TYPE_CHANGE = "FLAT_FOR_MARGIN_TYPE_CHANGE"
    """The margin type of a symbol changes only while it is flat (-4047, -4048)."""
    NO_ISOLATED_LEVERAGE_DECREASE_WITH_POSITION = "NO_ISOLATED_LEVERAGE_DECREASE_WITH_POSITION"
    """Isolated leverage is not lowered while a position is open (-4161)."""


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("must be greater than zero")
    return value


def _not_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise ValueError("must not be negative")
    return value


Positive = Annotated[ExactDecimal, AfterValidator(_positive)]
NotNegative = Annotated[ExactDecimal, AfterValidator(_not_negative)]
_IntentId = Annotated[StrictStr, Field(pattern=r"^ti_[0-9A-HJKMNP-TV-Z]{26}$")]
_Reference = Annotated[StrictStr, Field(pattern=r"^[!-~]{1,128}$")]
_EngineVersion = Annotated[StrictStr, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,31}$")]
_Time = Annotated[StrictInt, Field(ge=0)]
_TradeId = Annotated[StrictStr, Field(pattern=r"^trd_[0-9A-HJKMNP-TV-Z]{26}$")]


class _Answer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class GateReport(_Answer):
    """Recomputed raw-gate evidence; its presence never substitutes for verification."""

    codes: tuple[RiskCode, ...]
    notes: tuple[StrictStr, ...]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.codes != catalogue_order(self.codes):
            raise ValueError("gate codes are distinct and in catalogue order")
        if len(set(self.notes)) != len(self.notes):
            raise ValueError("a gate audit note repeats")
        return self

    @property
    def open(self) -> bool:
        return not self.codes


class LimitUse(_Answer):
    """How much of one limit is used after the intent, in the limit's own unit (a fraction of
    equity for the money limits, a count for ``LIMIT_OPEN_POSITIONS``).

    ``binding_scope`` identifies the venue or aggregate cap; None reads older R2 records.
    """

    code: RiskCode
    used: NotNegative
    limit: NotNegative
    headroom_after: ExactDecimal
    binding_scope: ScopeKind | None = None


_SIZE_FIELDS: Final = (
    "approved_quantity",
    "approved_notional_usd",
    "approved_notional_fraction",
    "effective_leverage",
    "margin_type",
    "margin_asset",
    "valid_until_utc_ns",
)
"""The fields an approval of a risk-increasing intent carries and every other verdict leaves null
(the reservation follows the same rule, but a dry run never has one)."""
_MANAGEMENT_FIELDS: Final = frozenset(
    {"approved_quantity", "effective_leverage", "margin_type", "margin_asset", "valid_until_utc_ns"}
)
"""An approved protection move judges the whole held quantity, without entry sizing."""


class RiskVerdict(_Answer):
    """The engine's verdict on one intent (RISK_PORTFOLIO section 2; plan task R2).

    Fractions are of the base equity; ``worst_case_loss_r`` is in R; ``approved_notional_usd`` and
    ``liq_price_estimate`` are amounts and never reach the AI (``AiRiskView``). ``venue`` is the
    listing segment of the judged intent (multi-venue task MV1). A missing limit set is recorded
    as null metadata for a reduction or rejection; an approved entry always names its set.
    """

    intent_id: _IntentId
    book: RiskBook
    venue: ContractVenue
    effect: IntentEffect
    decision: VerdictDecision
    reason_codes: ReasonCodes
    binding_constraint: RiskCode | None
    approved_quantity: Positive | None
    approved_notional_usd: Positive | None
    approved_notional_fraction: Positive | None
    effective_leverage: LeverageCap | None
    margin_type: MarginPreference | None
    margin_asset: Asset | None
    max_loss_fraction: NotNegative | None
    worst_case_loss_r: NotNegative | None
    risk_reward_net: ExactDecimal | None
    liq_price_estimate: Positive | None
    liq_distance_fraction: ExactDecimal | None
    liq_required_fraction: ExactDecimal | None
    cvar_contribution_fraction: ExactDecimal | None
    utilization: tuple[LimitUse, ...]
    limit_set_hash: Sha256Hex | None
    limit_set_status: LimitSetStatus | None
    valid_until_utc_ns: _Time | None
    inputs_hash: Sha256Hex
    derived_hash: Sha256Hex | None
    engine_version: _EngineVersion
    dry_run: StrictBool
    reservation_id: _Reference | None
    binding_scope: ScopeKind | None = None
    management_action: Literal[IntentAction.MOVE_PROTECTION] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    policy_hash: Sha256Hex | None = Field(default=None, exclude_if=lambda value: value is None)
    gates: GateReport | None = Field(default=None, exclude_if=lambda value: value is None)
    used_risk_trace: UsedRiskTrace | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = [*self._code_problems(), *self._size_problems()]
        if self.gates is not None:
            if not set(self.gates.codes) <= set(self.reason_codes):
                problems.append("the verdict retains every raw gate refusal")
            if self.decision is not VerdictDecision.REJECTED and not self.gates.open:
                problems.append("an approval requires open raw gates")
        if (self.limit_set_hash is None) != (self.limit_set_status is None):
            problems.append("the limit-set hash and status are present or absent together")
        if (
            self.effect is IntentEffect.RISK_INCREASING
            and self.decision is not VerdictDecision.REJECTED
            and self.limit_set_hash is None
        ):
            problems.append("an approved risk-increasing verdict requires its limit set")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _kinds(self, code: RiskCode) -> frozenset[CodeKind]:
        return code_kind(code, live=self.book is RiskBook.LIVE)

    def _code_problems(self) -> list[str]:
        decision = self.decision
        kinds = [self._kinds(code) for code in self.reason_codes]
        if decision is VerdictDecision.REJECTED:
            if not any(CodeKind.R in kind for kind in kinds):
                return ["a rejection names a code that rejects in its book"]
            return []
        allowed = {CodeKind.I} if decision is VerdictDecision.APPROVED else {CodeKind.I, CodeKind.C}
        problems = []
        if any(not kind & allowed for kind in kinds):
            problems.append(f"{decision.value} carries a code that only rejects")
        if decision is VerdictDecision.APPROVED_CLIPPED:
            binding = self.binding_constraint
            if RiskCode.SIZE_CLIPPED not in self.reason_codes:
                problems.append("a clipped approval carries RISK.SIZE_CLIPPED")
            if (
                binding is None
                or binding not in self.reason_codes
                or CodeKind.C not in (self._kinds(binding))
            ):
                problems.append("a clipped approval names its binding clip code")
            if self.effect is not IntentEffect.RISK_INCREASING:
                problems.append("only a risk-increasing intent is clipped")
        return problems

    def _size_problems(self) -> list[str]:
        sized = (
            self.decision is not VerdictDecision.REJECTED
            and self.effect is IntentEffect.RISK_INCREASING
        )
        management = self.management_action is not None
        required = _MANAGEMENT_FIELDS if management else frozenset(_SIZE_FIELDS)
        problems = []
        for name in _SIZE_FIELDS:
            needed = sized and name in required
            if (getattr(self, name) is None) == needed:
                problems.append(f"{name} is {'required' if needed else 'null'} for this verdict")
        if self.reservation_id is not None and (self.dry_run or not sized or management):
            problems.append("only an approved entry that is not a dry run holds a reservation")
        if management and self.effect is not IntentEffect.RISK_INCREASING:
            problems.append("an executable management action increases risk")
        if management and self.decision is VerdictDecision.APPROVED_CLIPPED:
            problems.append("a protection move judges the whole held quantity and is never clipped")
        return problems

    @property
    def verdict_hash(self) -> str:
        """The SHA-256 of the canonical verdict: the verdict's id in records and approvals."""
        return canonical_sha256(self.to_record())

    def to_record(self) -> JsonObject:
        """The canonical JSON object, preserving R2 hashes when no new scope is recorded."""
        fields = self.model_dump()
        if self.binding_scope is None:
            del fields["binding_scope"]
        if self.management_action is None:
            fields.pop("management_action", None)
        for use in fields["utilization"]:
            if use["binding_scope"] is None:
                del use["binding_scope"]
        return plain_object(fields)

    @classmethod
    def from_record(cls, record: Mapping[str, object]) -> Self:
        """Read a verdict back from ``to_record`` (every check runs again)."""
        return cls.model_validate(record)


class StopPlan(_Answer):
    """The protective stop of an approved entry: a STOP_MARKET whose trigger lies on the tick,
    rounded toward the entry; it closes the position, or a given quantity."""

    order_type: Literal["STOP_MARKET"]
    trigger_price: Positive
    working_type: WorkingType
    close_position: StrictBool
    quantity: Positive | None

    @model_validator(mode="after")
    def _closes_something(self) -> Self:
        if self.close_position == (self.quantity is not None):
            raise ValueError("a stop closes the position or a quantity, not both")
        return self


class TakeProfitPlan(_Answer):
    """One take-profit level of an approved entry: a TAKE_PROFIT_MARKET of a quantity."""

    order_type: Literal["TAKE_PROFIT_MARKET"]
    trigger_price: Positive
    quantity: Positive


def _aligned(value: Decimal, step: Decimal) -> bool:
    """True when ``value`` is a whole number of ``step`` (exact, explicit context)."""
    try:
        return _ALIGNMENT.remainder(value, step) == 0
    except ArithmeticError:
        return False


_ORDER_SIDES: Final = frozenset({Side.BUY, Side.SELL})


class ApprovalProvenance(_Answer):
    """Sealed Amendment 8 facts binding a dispatch to its independently checked snapshot."""

    origin: IntentOrigin
    reference_symbol: ReferenceSymbol
    authority_ref: _Reference | None
    authority_kind: AuthorityKind | None
    declared_stop: Positive
    worst_entry_price: Positive
    ceiling_set_sha256: Sha256Hex
    guard_snapshot_sha256: Sha256Hex
    guard_facts_seq: Annotated[StrictInt, Field(ge=0)]
    mark_event_ms: Annotated[StrictInt, Field(ge=0)]
    bracket_sha256: Sha256Hex

    @model_validator(mode="after")
    def _authority_matches_origin(self) -> Self:
        if self.origin is IntentOrigin.AI:
            if not authority_ref_valid(self.authority_ref, self.authority_kind):
                raise ValueError("AI approval provenance needs a matching brain authority")
        elif self.authority_ref is not None or self.authority_kind is not None:
            raise ValueError("manual approval provenance carries no brain authority")
        return self


class ApprovedOrderIntent(_Answer):
    """An approved entry, ready for Phase 5 (plan task R2, hand-off H5-01): frozen and sealed.

    ``quantity_step`` and ``price_tick`` are the filters it was rounded to, so the alignment is
    checked here. ``reduce_only`` is false: an entry never reduces.
    """

    intent_id: _IntentId
    verdict_hash: Sha256Hex
    book: RiskBook
    symbol: Symbol
    venue: ContractVenue
    family: ContractFamily
    side: Side
    quantity: Positive
    quantity_step: Positive
    order_kind: OrderKind
    entry_price: Positive | None
    price_tick: Positive
    time_in_force: TimeInForce | None
    stop: StopPlan
    take_profits: Annotated[tuple[TakeProfitPlan, ...], Field(max_length=MAX_TAKE_PROFITS)]
    reduce_only: Literal[False]
    target_leverage: LeverageCap
    target_margin_type: MarginPreference
    margin_asset: Asset
    preconditions: tuple[SettingPrecondition, ...]
    limit_set_hash: Sha256Hex
    inputs_hash: Sha256Hex
    reservation_id: _Reference | None
    valid_until_utc_ns: _Time
    provenance: ApprovalProvenance | None = None
    used_risk_trace: UsedRiskTrace | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    approval_hash: Annotated[StrictStr, Field(pattern=r"^(?:[0-9a-f]{64})?$")] = UNSEALED

    @model_validator(mode="after")
    def _well_formed(self) -> Self:
        problems = [
            *self._identity_problems(),
            *self._alignment_problems(),
            *self._provenance_problems(),
        ]
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _identity_problems(self) -> list[str]:
        problems: list[str] = []
        if not self.family.is_known:
            problems.append("an approved entry has a known family")
        if self.side not in _ORDER_SIDES:
            problems.append("an approved entry buys or sells")
        limit = self.order_kind is OrderKind.LIMIT
        if (self.entry_price is not None) != limit or (self.time_in_force is not None) != limit:
            problems.append("a LIMIT entry has a price and a time in force, a MARKET one neither")
        if len(set(self.preconditions)) != len(self.preconditions):
            problems.append("a precondition is listed once")
        return problems

    def _provenance_problems(self) -> list[str]:
        provenance = self.provenance
        if provenance is None:
            # R2 records predate the ceiling guard; R9's independent verifier requires it.
            return []
        problems = []
        if self.order_kind is not OrderKind.LIMIT:
            problems.append("an approval with guard provenance is a priced LIMIT")
        if self.target_margin_type is not MarginType.ISOLATED:
            problems.append("an approval with guard provenance uses isolated margin")
        if self.entry_price != provenance.worst_entry_price:
            problems.append("the approved entry price matches its provenance")
        sign = 1 if self.side is Side.BUY else -1
        declared = Fraction(provenance.declared_stop)
        if sign * (Fraction(provenance.worst_entry_price) - declared) <= 0:
            problems.append("the declared stop is on the loss side of the entry")
        if sign * (Fraction(self.stop.trigger_price) - declared) < 0:
            problems.append("the attached stop is at least as tight as the declared stop")
        return problems

    def _alignment_problems(self) -> list[str]:
        prices = [self.stop.trigger_price, *(level.trigger_price for level in self.take_profits)]
        if self.entry_price is not None:
            prices.append(self.entry_price)
        quantities = [self.quantity, *(level.quantity for level in self.take_profits)]
        if self.stop.quantity is not None:
            quantities.append(self.stop.quantity)
        problems: list[str] = []
        if not all(_aligned(price, self.price_tick) for price in prices):
            problems.append("a price is not on the tick")
        if not all(_aligned(amount, self.quantity_step) for amount in quantities):
            problems.append("a quantity is not on the step")
        if sum((Fraction(level.quantity) for level in self.take_profits), Fraction(0)) > Fraction(
            self.quantity
        ):
            problems.append("the take-profit levels close more than the entry")
        return problems

    @property
    def key(self) -> InstrumentKey:
        """The instrument the approved entry trades: its listing segment and symbol."""
        return InstrumentKey(self.venue, self.symbol)

    @property
    def venue_id(self) -> VenueId:
        """The venue (the account) the approved entry is sent to."""
        return venue_of(self.venue)

    def computed_hash(self) -> str:
        """The hash of every field but ``approval_hash``."""
        fields = self.model_dump(exclude={"approval_hash"})
        if self.provenance is None:
            del fields["provenance"]
        return canonical_sha256(plain_object(fields))

    def sealed(self) -> Self:
        """This approval with ``approval_hash`` set to the hash of its content."""
        return self.model_copy(update={"approval_hash": self.computed_hash()})

    def verify(self) -> None:
        """Refuse an approval that is unsealed, built by hand with a hash that does not match its
        content, or changed after sealing (also past the field checks).

        Raises:
            RecordIntegrityError: the approval does not match its hash or its own rules.
        """
        if self.approval_hash == UNSEALED or self.approval_hash != self.computed_hash():
            raise RecordIntegrityError("the approved order intent does not match its hash")
        try:
            type(self).model_validate(self.model_dump())
        except ValueError:
            raise RecordIntegrityError("the approved order intent breaks its own rules") from None


class ApprovedProtectionIntent(_Answer):
    """A sealed widening of protection on the WHOLE existing position (G14).

    This is a management effect. It carries no entry order, account-setting
    precondition or new risk reservation. ``held_quantity`` and the held account
    settings bind the precise position that passed all risk checks. A fresh
    recheck is necessary if that position changes before dispatch.
    """

    action: Literal[IntentAction.MOVE_PROTECTION] = IntentAction.MOVE_PROTECTION
    intent_id: _IntentId
    verdict_hash: Sha256Hex
    book: RiskBook
    symbol: Symbol
    venue: ContractVenue
    family: ContractFamily
    trade_ref: _TradeId
    position_side: PositionDirection
    held_quantity: Positive
    quantity_step: Positive
    price_tick: Positive
    stop: StopPlan
    take_profits: Annotated[tuple[TakeProfitPlan, ...], Field(max_length=MAX_TAKE_PROFITS)]
    held_leverage: LeverageCap
    held_margin_type: MarginPreference
    margin_asset: Asset
    limit_set_hash: Sha256Hex
    inputs_hash: Sha256Hex
    valid_until_utc_ns: _Time
    provenance: ApprovalProvenance
    approval_hash: Annotated[StrictStr, Field(pattern=r"^(?:[0-9a-f]{64})?$")] = UNSEALED

    @model_validator(mode="after")
    def _well_formed(self) -> Self:
        problems = []
        if not self.family.is_known:
            problems.append("an approved protection move has a known family")
        if self.position_side is PositionDirection.FLAT:
            problems.append("an approved protection move belongs to a held LONG or SHORT position")
        if self.held_margin_type is not MarginType.ISOLATED:
            problems.append("an approved protection move keeps isolated margin")
        if self.stop.working_type is not WorkingType.MARK_PRICE:
            problems.append("an approved protection move uses a mark-triggered stop")
        if not self.stop.close_position and self.stop.quantity != self.held_quantity:
            problems.append("the protection stop covers exactly the whole held quantity")
        if (
            self.position_side is PositionDirection.LONG
            and self.stop.trigger_price < self.provenance.declared_stop
        ) or (
            self.position_side is PositionDirection.SHORT
            and self.stop.trigger_price > self.provenance.declared_stop
        ):
            problems.append("the protection stop is at least as tight as its declared provenance")
        prices = (self.stop.trigger_price, *(level.trigger_price for level in self.take_profits))
        quantities = (self.held_quantity, *(level.quantity for level in self.take_profits))
        if not all(_aligned(price, self.price_tick) for price in prices):
            problems.append("a protection price is not on the tick")
        if not all(_aligned(quantity, self.quantity_step) for quantity in quantities):
            problems.append("a protection quantity is not on the step")
        if sum((Fraction(level.quantity) for level in self.take_profits), Fraction(0)) > Fraction(
            self.held_quantity
        ):
            problems.append("the take-profit levels close more than the held quantity")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def key(self) -> InstrumentKey:
        """The instrument of this position management approval."""
        return InstrumentKey(self.venue, self.symbol)

    @property
    def venue_id(self) -> VenueId:
        """The venue account holding the managed position."""
        return venue_of(self.venue)

    def computed_hash(self) -> str:
        """The exact management payload, excluding only its own seal."""
        return content_hash(plain_object(self.model_dump(exclude={"approval_hash"})))

    def sealed(self) -> Self:
        """Bind the exact held position, protection, verdict and cited facts."""
        return self.model_copy(update={"approval_hash": self.computed_hash()})

    def verify(self) -> None:
        """Refuse tampering and invalid hand-built management approvals."""
        if self.approval_hash == UNSEALED or self.approval_hash != self.computed_hash():
            raise RecordIntegrityError("the approved protection intent does not match its hash")
        try:
            type(self).model_validate(self.model_dump())
        except ValueError:
            raise RecordIntegrityError(
                "the approved protection intent breaks its own rules"
            ) from None


class LimitHeadroom(_Answer):
    """The room one limit leaves after the intent, in the limit's own unit (a fraction of equity
    for the money limits)."""

    code: RiskCode
    headroom: ExactDecimal


class AiRiskView(_Answer):
    """All the AI sees of a verdict (plan decision D-02): fractions of equity and R, never a
    balance, an amount in a currency or a key name."""

    decision: VerdictDecision
    reason_codes: ReasonCodes
    binding_constraint: RiskCode | None
    approved_risk_fraction: NotNegative | None
    approved_notional_fraction: Positive | None
    worst_case_loss_r: NotNegative | None
    effective_leverage: LeverageCap | None
    liq_distance_fraction: ExactDecimal | None
    headroom: tuple[LimitHeadroom, ...]

    @classmethod
    def of(cls, verdict: RiskVerdict) -> Self:
        """The view of ``verdict``: the planned loss fraction is the approved risk fraction."""
        return cls(
            decision=verdict.decision,
            reason_codes=verdict.reason_codes,
            binding_constraint=verdict.binding_constraint,
            approved_risk_fraction=verdict.max_loss_fraction,
            approved_notional_fraction=verdict.approved_notional_fraction,
            worst_case_loss_r=verdict.worst_case_loss_r,
            effective_leverage=verdict.effective_leverage,
            liq_distance_fraction=verdict.liq_distance_fraction,
            headroom=tuple(
                LimitHeadroom(code=use.code, headroom=use.headroom_after)
                for use in verdict.utilization
            ),
        )


class FeasibilityAnswer(_Answer):
    """Whether an opportunity is feasible at the minimum size (RK-64), and why not."""

    feasible: StrictBool
    reason_codes: ReasonCodes
    binding_constraint: RiskCode | None

    @classmethod
    def of(cls, verdict: RiskVerdict) -> Self:
        """The answer of a dry run at the minimum size."""
        return cls(
            feasible=verdict.decision is not VerdictDecision.REJECTED,
            reason_codes=verdict.reason_codes,
            binding_constraint=verdict.binding_constraint,
        )


# Each citation is an independent explicit keyword input, not a bundled provenance grant.
def check_record(  # noqa: PLR0913
    intent: TradeIntent,
    verdict: RiskVerdict,
    *,
    prev_hash: str,
    at_utc_ns: int,
    ceiling_set_sha256: Sha256Hex | None = None,
    guard_facts_sha256: Sha256Hex | None = None,
    facts_seq: int | None = None,
    decision_context_sha256: Sha256Hex | None = None,
) -> RiskCheckRecord:
    """The sealed chain record of one evaluation (RK-10: the verdict replays from it).

    Evidence citations are explicit, independent inputs, never inferred from the
    verdict or policy. None keeps the legacy record bytes. A seal binds supplied
    citations but does not authenticate their sources or complete a replay context.

    Raises:
        ValueError: the verdict is not about this intent, this book or this listing segment.
    """
    if (
        verdict.intent_id != intent.intent_id
        or verdict.book is not intent.book
        or verdict.venue is not intent.venue
    ):
        raise ValueError("the verdict is not about this intent")
    if verdict.management_action is not None and intent.action is not verdict.management_action:
        raise ValueError("the management verdict is not about this intent action")
    if (
        intent.action is IntentAction.MOVE_PROTECTION
        and verdict.effect is IntentEffect.RISK_INCREASING
        and verdict.decision is not VerdictDecision.REJECTED
        and verdict.management_action is None
    ):
        raise ValueError("an approved widening carries its explicit management action")
    return RiskCheckRecord(
        record_kind=RecordKind.RISK_CHECK,
        prev_hash=prev_hash,
        at_utc_ns=at_utc_ns,
        book=intent.book,
        intent_id=intent.intent_id,
        intent=plain_object(intent),
        verdict=verdict.to_record(),
        ceiling_set_sha256=ceiling_set_sha256,
        guard_facts_sha256=guard_facts_sha256,
        facts_seq=facts_seq,
        decision_context_sha256=decision_context_sha256,
    ).sealed()
