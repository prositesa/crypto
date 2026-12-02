"""The first-version manual form and its translation to the original TradeIntent (P17 FN6).

This is a pure input boundary, with no account access, readiness, reservation, dispatch or clock.
The caller supplies the actual listing, limits and durable request context. It must retain the
original context on a retry, durably bind the UUID to ``request_sha256`` before any effect, and
route the resulting intent through the existing RiskGate/IntentIntake/ExecEngine. A mapping is
never a permission to trade; even a manual entry still requires fresh external-brain health.

MAKER-ENTRY-LIVE-20261127 explicitly preserves the user's manual order choice. Limit retains its
chosen time in force. Market becomes the original MARKET intent: the original Risk/Exec planner
obtains current facts and builds a protected LIMIT IOC inside its slippage and PERCENT_PRICE
bounds, or refuses missing facts. This leaf never fabricates a current quote or a price cap.
STOP forms require the original TriggerEngine registration/fire path; this mapper cannot turn
a placement into an executable entry.

Sizes and protection reuse the original intent models. Quantity/step/min-notional, current
PERCENT_PRICE, freshness, slippage, leverage selection, ownership, rate, LIVE and safe-box checks
remain with their original owners. No browser-computed quantity or caller-supplied approval is
accepted here. A Close is the original risk-reducing MARKET intent, with no entry slippage cap.
"""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import Final, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.canonical_json import CanonicalJsonError, canonical_sha256, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue, decimal_text
from trader_domain.exchange_models import PositionDirection, Symbol
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import (
    MAX_INTENT_JSON_CHARS,
    NEW_TRADE,
    NO_TARGET,
    IntentAction,
    IntentOrigin,
    IntentTimeframe,
    Leverage,
    MarginPreference,
    NonNegativeInt,
    OrderKind,
    PriceText,
    ProtectionSpec,
    ReferenceSymbol,
    RiskBook,
    Side,
    SizingSpec,
    StopSpec,
    StrategyVersionId,
    TargetRef,
    TimeInForce,
    TradeIntent,
    TradeRef,
)
from trader_domain.risk_limits import RiskLimitSet

_UUID_VERSION: Final = 4
_SETTLEMENT_ASSETS: Final = frozenset({"USDT", "USDC"})


class ManualOrderChoice(StrEnum):
    """The first-version choices; TP/SL is the original entry protection block."""

    LIMIT = "LIMIT"
    MARKET = "MARKET"
    STOP_LIMIT = "STOP_LIMIT"
    STOP_MARKET = "STOP_MARKET"
    CLOSE = "CLOSE"
    CANCEL = "CANCEL"


_ENTRIES: Final = frozenset(
    {
        ManualOrderChoice.LIMIT,
        ManualOrderChoice.MARKET,
        ManualOrderChoice.STOP_LIMIT,
        ManualOrderChoice.STOP_MARKET,
    }
)
_CONDITIONAL: Final = frozenset({ManualOrderChoice.STOP_LIMIT, ManualOrderChoice.STOP_MARKET})
_LIMIT_PRICE: Final = frozenset({ManualOrderChoice.LIMIT, ManualOrderChoice.STOP_LIMIT})


class ManualOrderForm(BaseModel):
    """Closed public form: every field is explicit, including each inapplicable null.

    The human requests a size using the original ``SizingSpec``; only RiskEngine determines the
    actual quantity. The form cannot set a book, origin, strategy, trade id, time or authority.
    ``target_order_id`` is DATA: the runtime must establish its actual manual entry ownership.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    request_id: StrictStr
    choice: ManualOrderChoice
    venue: ContractVenue
    symbol: Symbol
    side: Side | None
    price: PriceText | None
    time_in_force: TimeInForce | None
    trigger: StopSpec | None
    sizing: SizingSpec | None
    protection: ProtectionSpec | None
    leverage_request: Leverage | None
    margin_type_pref: MarginPreference | None
    timeframe: IntentTimeframe | None
    target_order_id: TargetRef | None

    @field_validator("request_id")
    @classmethod
    def canonical_uuid(cls, value: str) -> str:
        """A client-generated canonical UUID4, without minting entropy here."""
        parsed = UUID(value)
        if parsed.version != _UUID_VERSION or str(parsed) != value:
            raise ValueError("manual request_id must be canonical UUID4 text")
        return value

    @model_validator(mode="after")
    def form_shape(self) -> Self:
        entry = self.choice in _ENTRIES
        fields = (self.side, self.sizing, self.protection, self.timeframe)
        if entry and any(value is None for value in fields):
            raise ValueError("an entry needs side, sizing, protection and timeframe")
        if not entry and any(
            value is not None for value in (*fields, self.leverage_request, self.margin_type_pref)
        ):
            raise ValueError("close and cancel carry no entry options")
        if (self.price is not None) != (self.choice in _LIMIT_PRICE):
            raise ValueError("only Limit and Stop-Limit carry a limit price")
        if (self.time_in_force is not None) != (self.choice is ManualOrderChoice.LIMIT):
            raise ValueError("a Limit carries the user's chosen time in force")
        if (self.trigger is not None) != (self.choice in _CONDITIONAL):
            raise ValueError("only a Stop form carries its conditional trigger")
        if (self.target_order_id is not None) != (self.choice is ManualOrderChoice.CANCEL):
            raise ValueError("only Cancel names an order")
        if self.target_order_id == NO_TARGET:
            raise ValueError("Cancel must name an entry")
        protection = self.protection
        if protection is not None and (protection.stop is None or protection.trailing is not None):
            raise ValueError("a manual entry needs a fixed stop; trailing is a later feature")
        return self


class ManualIntentContext(BaseModel):
    """Metadata from the original Core owner, retained with the first request.

    For an entry, trade_ref is NEW and leg is zero; otherwise they name the actual existing
    trade/action. The owner resolves reference_symbol from its coin map and strategy_version_id
    from its registered manual strategy. These fields grant no execution authority.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    book: RiskBook
    strategy_version_id: StrategyVersionId
    reference_symbol: ReferenceSymbol
    trade_ref: TradeRef
    target_ref: TargetRef
    leg: NonNegativeInt
    created_utc_ns: NonNegativeInt


class ManualFormCode(StrEnum):
    MALFORMED = "MANUAL.MALFORMED"
    LIVE_ONLY = "MANUAL.LIVE_ONLY"
    INSTRUMENT_MISMATCH = "MANUAL.INSTRUMENT_MISMATCH"
    UNSUPPORTED_PRODUCT = "MANUAL.UNSUPPORTED_PRODUCT"
    CONDITIONAL_ENGINE_REQUIRED = "MANUAL.CONDITIONAL_ENGINE_REQUIRED"
    LIMIT_EXCEEDED = "MANUAL.LIMIT_EXCEEDED"
    PRICE_OFF_TICK = "MANUAL.PRICE_OFF_TICK"
    STOP_SIDE = "MANUAL.STOP_SIDE"
    TAKE_PROFIT_SIDE = "MANUAL.TAKE_PROFIT_SIDE"
    IDENTITY_MISMATCH = "MANUAL.IDENTITY_MISMATCH"


@dataclass(frozen=True, slots=True)
class FormRefusal:
    """A closed reason, never a reflection of the rejected request or exception."""

    code: ManualFormCode


@dataclass(frozen=True, slots=True)
class EffectiveOrder:
    """The mapped order's semantics, not an exchange ACK or risk verdict."""

    kind: OrderKind | None
    tif_effective: TimeInForce | None
    reduce_only: bool


@dataclass(frozen=True, slots=True)
class MappedManualOrder:
    """Input for the original pipeline and durable UUID/content association."""

    request_id: str
    request_sha256: str
    intent: TradeIntent
    effective: EffectiveOrder


def parse_manual_order(data: object) -> ManualOrderForm | FormRefusal:
    """Decode bounded strict JSON; numbers with a fractional part never become floats."""
    if not isinstance(data, bytes) or not data or len(data) > MAX_INTENT_JSON_CHARS:
        return FormRefusal(ManualFormCode.MALFORMED)
    try:
        return ManualOrderForm.model_validate(loads_strict(data))
    except (CanonicalJsonError, ValidationError, ValueError):
        return FormRefusal(ManualFormCode.MALFORMED)


def _entry_refusal(
    form: ManualOrderForm, rules: InstrumentRiskSpec, limits: RiskLimitSet
) -> ManualFormCode | None:
    if (
        rules.family is not ContractFamily.CRYPTO_PERPETUAL
        or rules.quote_asset not in _SETTLEMENT_ASSETS
        or rules.margin_asset not in _SETTLEMENT_ASSETS
    ):
        return ManualFormCode.UNSUPPORTED_PRODUCT
    if form.choice in _CONDITIONAL:
        return ManualFormCode.CONDITIONAL_ENGINE_REQUIRED
    maximum = min(limits.max_leverage, limits.family_limits(rules.family).max_leverage)
    if (
        rules.family not in limits.allowed_families
        or (form.leverage_request is not None and form.leverage_request > maximum)
        or (
            form.margin_type_pref is not None
            and form.margin_type_pref not in limits.allowed_margin_types
        )
    ):
        return ManualFormCode.LIMIT_EXCEEDED
    return _price_refusal(form, rules)


def _price_refusal(form: ManualOrderForm, rules: InstrumentRiskSpec) -> ManualFormCode | None:
    protection = form.protection
    if protection is None or protection.stop is None:
        return ManualFormCode.MALFORMED
    prices = (
        *((form.price,) if form.price is not None else ()),
        protection.stop.trigger_price,
        *(tp.trigger_price for tp in protection.take_profits),
    )
    if any((Fraction(price) / Fraction(rules.tick)).denominator != 1 for price in prices):
        return ManualFormCode.PRICE_OFF_TICK
    if form.price is None:
        # The original RiskGate judges stop side against its own current market facts.
        return None
    long = form.side is PositionDirection.LONG
    stop = protection.stop.trigger_price
    if stop >= form.price if long else stop <= form.price:
        return ManualFormCode.STOP_SIDE
    if any(
        tp.trigger_price <= form.price if long else tp.trigger_price >= form.price
        for tp in protection.take_profits
    ):
        return ManualFormCode.TAKE_PROFIT_SIDE
    return None


def _intent(form: ManualOrderForm, context: ManualIntentContext) -> TradeIntent:
    entry = form.choice in _ENTRIES
    action = (
        IntentAction.ENTER_LONG if form.side is PositionDirection.LONG else IntentAction.ENTER_SHORT
    )
    if not entry:
        action = (
            IntentAction.CLOSE
            if form.choice is ManualOrderChoice.CLOSE
            else IntentAction.CANCEL_ENTRY
        )
    kind: OrderKind | None = OrderKind.LIMIT if entry else OrderKind.MARKET
    if form.choice is ManualOrderChoice.MARKET:
        kind = OrderKind.MARKET
    if form.choice is ManualOrderChoice.CANCEL:
        kind = None
    return TradeIntent.model_validate(
        {
            "book": context.book,
            "origin": IntentOrigin.MANUAL,
            "strategy_version_id": context.strategy_version_id,
            "decision_id": None,
            "opportunity_id": None,
            "venue": form.venue,
            "symbol": form.symbol,
            "reference_symbol": context.reference_symbol,
            "action": action,
            "trade_ref": context.trade_ref,
            "target_ref": context.target_ref,
            "trigger_ref": "manual:" + form.request_id,
            "leg": context.leg,
            "order_kind": kind,
            "entry_price": None if form.price is None else decimal_text(form.price),
            "time_in_force": form.time_in_force,
            "sizing": form.sizing,
            "reduce_fraction": None,
            "leverage_request": form.leverage_request,
            "margin_type_pref": form.margin_type_pref,
            "protection": form.protection,
            "invalidation_price": None,
            "timeframe": form.timeframe,
            "raw_confidence": None,
            "risk_reward": None,
            "expected_value_r": None,
            "evidence_refs": (),
            "authority_ref": None,
            "authority_kind": None,
            "authority_valid_until_utc_ns": None,
            "authority_scope": None,
            "created_utc_ns": context.created_utc_ns,
        }
    )


def map_form_to_intent(
    form: ManualOrderForm,
    symbol_rules: InstrumentRiskSpec,
    limits_view: RiskLimitSet,
    *,
    context: ManualIntentContext,
) -> MappedManualOrder | FormRefusal:
    """Validate form-only constraints and build original intent DATA, never approval.

    A Stop currently returns CONDITIONAL_ENGINE_REQUIRED: the actual TriggerEngine must own
    registration, cancellation and a fresh full evaluation at fire. No pending executable intent
    is emitted here. The runtime must also durably reject a UUID already bound to other content,
    including another instrument/action; original intent ids alone do not enforce that scope.
    """
    if context.book is not RiskBook.LIVE:
        return FormRefusal(ManualFormCode.LIVE_ONLY)
    if (form.venue, form.symbol) != (symbol_rules.venue, symbol_rules.symbol):
        return FormRefusal(ManualFormCode.INSTRUMENT_MISMATCH)
    entry = form.choice in _ENTRIES
    if entry:
        refusal = _entry_refusal(form, symbol_rules, limits_view)
        if refusal is not None:
            return FormRefusal(refusal)
    expected_target = form.target_order_id if form.choice is ManualOrderChoice.CANCEL else NO_TARGET
    if context.target_ref != expected_target or (context.trade_ref == NEW_TRADE) != entry:
        return FormRefusal(ManualFormCode.IDENTITY_MISMATCH)
    try:
        intent = _intent(form, context)
    except ValidationError:
        return FormRefusal(ManualFormCode.IDENTITY_MISMATCH)
    return MappedManualOrder(
        form.request_id,
        canonical_sha256(
            {"form": form.model_dump(mode="json"), "context": context.model_dump(mode="json")}
        ),
        intent,
        EffectiveOrder(
            OrderKind.LIMIT if entry else intent.order_kind,
            TimeInForce.IOC if form.choice is ManualOrderChoice.MARKET else intent.time_in_force,
            not entry,
        ),
    )


def manual_client_id(intent: TradeIntent, key: DispatchKey, *, revision: int) -> str:
    """Derive MAN using the original actual PRIMARY dispatch key, never a new attempt counter.

    This helper has no ownership/dispatch authority. The engine must supply its original key and
    revision after admission, retain its durable uniqueness, and establish any target's owner.
    """
    if (
        intent.origin is not IntentOrigin.MANUAL
        or intent.book is not RiskBook.LIVE
        or intent.action not in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}
        or key.intent_id != intent.intent_id
        or key.purpose is not DispatchPurpose.PRIMARY
    ):
        raise ValueError("the original manual LIVE entry PRIMARY key is required")
    return client_id(key, ClientIdRole.MAN, BookLetter.LIVE, intent.venue, revision)
