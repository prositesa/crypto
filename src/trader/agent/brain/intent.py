"""Pure B16 projection of an accepted ordinary FINAL into the existing L0 intent.

This module chooses no listing, price, trigger occurrence, budget, execution expiry or book.
Those are original Core inputs. A mapped result retains the same decision and the execution
owner's captured terms because TradeIntent does not represent entry TTL or holding duration.
It is structural input for the existing Risk/Intake path, never approval to submit an order.
Conditional triggers, a price zone and unsupported entry forms need the original plan owner.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from trader_domain.brain_outputs import (
    DecisionAction,
    DecisionV1,
    DecisionV2,
    EntryKind,
    EntryTimeInForce,
)
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily, decimal_text
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import AuthorityKind as RegisteredKind
from trader_domain.guard_wire import RegisteredAuthority
from trader_domain.risk_intent import (
    NEW_TRADE,
    NO_TARGET,
    AuthorityKind,
    AuthorityScope,
    IntentAction,
    IntentOrigin,
    OrderKind,
    RiskBook,
    SizingBasis,
    TimeInForce,
    TradeIntent,
    WorkingType,
)
from trader_domain.venues import InstrumentKey


class IntentHold(StrEnum):
    """An input the pure projection cannot truthfully supply or represent."""

    ENTRY_TERMS_UNAVAILABLE = "BRAIN_ENTRY_TERMS_UNAVAILABLE"
    ENTRY_TERMS_MISMATCH = "BRAIN_ENTRY_TERMS_MISMATCH"
    CONDITIONAL_PLAN_REQUIRED = "BRAIN_CONDITIONAL_PLAN_REQUIRED"
    PRICE_ZONE_REQUIRES_PLAN = "BRAIN_PRICE_ZONE_REQUIRES_PLAN"
    ENTRY_KIND_UNSUPPORTED = "BRAIN_ENTRY_KIND_UNSUPPORTED"
    ENTRY_TIF_UNSUPPORTED = "BRAIN_ENTRY_TIF_UNSUPPORTED"
    REFERENCE_SYMBOL_MISMATCH = "BRAIN_REFERENCE_SYMBOL_MISMATCH"
    LISTING_FAMILY_UNKNOWN = "BRAIN_LISTING_FAMILY_UNKNOWN"
    REGISTERED_AUTHORITY_MISMATCH = "BRAIN_REGISTERED_AUTHORITY_MISMATCH"
    BOOK_MISMATCH = "BRAIN_BOOK_MISMATCH"


@dataclass(frozen=True, slots=True, kw_only=True)
class CoreIntentMetadata:
    """Actual Core metadata, routing and registered authority, supplied by their owners.

    ``trigger_ref`` names the original entry occurrence. It must distinguish different
    decisions: the program's IntentKey intentionally excludes decision_id and timestamps.
    The optional ratios are Core analysis; there is no fallback to model-stated ratios.
    """

    book: RiskBook
    strategy_version_id: str
    decision_id: str
    opportunity_id: str | None
    trigger_ref: str
    instrument: InstrumentKey
    reference_symbol: str
    contract_family: ContractFamily
    created_utc_ns: int
    margin_type_pref: MarginType | None
    evidence_refs: tuple[str, ...]
    risk_reward: Decimal | None
    expected_value_r: Decimal | None


@dataclass(frozen=True, slots=True, kw_only=True)
class CoreIntentInputs(CoreIntentMetadata):
    """Core metadata plus the financial book owner's actual registered authority."""

    registered_authority: RegisteredAuthority


@dataclass(frozen=True, slots=True, kw_only=True)
class CapturedEntryTerms:
    """Original terms supplied by the existing execution/management owners.

    Absolute expiry and the monotonic dispatch cap are captured by that owner, not calculated
    from the model-call deadline or renewed here. This DATA does not claim a durable P11
    profile: the consumer must retain its actual entry-origin artifact before PRIMARY FULL.
    """

    decision_id: str
    entry_ttl_min: int
    valid_for_min: int
    max_hold_min: int
    entry_expires_utc_ns: int
    dispatch_deadline_mono_ns: int


@dataclass(frozen=True, slots=True)
class HeldIntent:
    """No intent is produced; keep this reason with the original decision."""

    reason: IntentHold


@dataclass(frozen=True, slots=True)
class NoTrade:
    """An actual NO_TRADE decision has no entry or invented Risk verdict."""

    decision: DecisionV1 | DecisionV2


@dataclass(frozen=True, slots=True)
class MappedDecision:
    """L0 input plus all original terms its schema cannot carry; not financial authority."""

    intent: TradeIntent
    decision: DecisionV1 | DecisionV2
    entry_terms: CapturedEntryTerms


def intent_of(
    decision: DecisionV2,
    *,
    core: CoreIntentInputs,
    entry_terms: CapturedEntryTerms | None,
) -> MappedDecision | HeldIntent | NoTrade:
    """Map the immediate, single-price LIMIT/GTX subset without executing or approving it.

    Existing L0 validation rejects malformed Core fields. A technically valid but unsupported
    decision returns a typed HOLD rather than losing its trigger, price-zone or duration.
    """
    if decision.action is DecisionAction.NO_TRADE:
        return NoTrade(decision)
    if entry_terms is None:
        return HeldIntent(IntentHold.ENTRY_TERMS_UNAVAILABLE)
    reason = _unsupported(decision, core, entry_terms)
    if reason is not None:
        return HeldIntent(reason)
    authority = core.registered_authority
    body = _request_fields(decision, core)
    body.update(
        authority_ref=core.decision_id,
        authority_kind=AuthorityKind.PLAN,
        authority_valid_until_utc_ns=authority.valid_until_utc_ns,
        authority_scope=AuthorityScope(
            symbols=authority.symbols,
            clusters=(),
            families=authority.families,
            excluded_symbols=authority.excluded_symbols,
            sides=tuple(PositionDirection(side.value) for side in authority.sides),
        ),
    )
    intent = TradeIntent.model_validate(body)
    return MappedDecision(intent, decision, entry_terms)


def preview_intent_of(
    decision: DecisionV1,
    *,
    core: CoreIntentMetadata,
    entry_terms: CapturedEntryTerms | None,
) -> MappedDecision | HeldIntent | NoTrade:
    """Read-only actual EARLY proposal for the original current-book Risk dry run.

    The original V1 object is retained. No authority is supplied or promoted,
    including when the metadata subclass also carries a registered authority.
    A genuine NO_BRAIN_AUTHORITY rejection is an ordinary Risk result.
    """
    if decision.action is DecisionAction.NO_TRADE:
        return NoTrade(decision)
    if entry_terms is None:
        return HeldIntent(IntentHold.ENTRY_TERMS_UNAVAILABLE)
    reason = _unsupported_plan(decision, core, entry_terms)
    if reason is not None:
        return HeldIntent(reason)
    intent = TradeIntent.model_validate(_request_fields(decision, core))
    return MappedDecision(intent, decision, entry_terms)


def _request_fields(
    decision: DecisionV1 | DecisionV2, core: CoreIntentMetadata
) -> dict[str, object]:
    """One monetary projection; authority stays absent until the financial path adds it."""
    return {
        "book": core.book,
        "origin": IntentOrigin.AI,
        "strategy_version_id": core.strategy_version_id,
        "decision_id": core.decision_id,
        "opportunity_id": core.opportunity_id,
        "venue": core.instrument.segment,
        "symbol": core.instrument.symbol,
        "reference_symbol": core.reference_symbol,
        "action": IntentAction(decision.action.value),
        "trade_ref": NEW_TRADE,
        "target_ref": NO_TARGET,
        "trigger_ref": core.trigger_ref,
        "leg": 0,
        "order_kind": OrderKind.LIMIT,
        "entry_price": decision.entry.price,
        "time_in_force": TimeInForce.GTX,
        "sizing": {
            "basis": SizingBasis(decision.sizing.basis.value),
            "value": decision.sizing.value,
        },
        "reduce_fraction": None,
        "leverage_request": decision.leverage_request,
        "margin_type_pref": core.margin_type_pref,
        "protection": _protection(decision),
        "invalidation_price": decision.invalidation.price or None,
        "timeframe": Timeframe(decision.horizon.timeframe.value),
        "raw_confidence": decimal_text(Decimal(decision.probability_pct) / Decimal(100)),
        "risk_reward": core.risk_reward,
        "expected_value_r": core.expected_value_r,
        "evidence_refs": core.evidence_refs,
        "authority_ref": None,
        "authority_kind": None,
        "authority_valid_until_utc_ns": None,
        "authority_scope": None,
        "created_utc_ns": core.created_utc_ns,
    }


def _unsupported(
    decision: DecisionV2, core: CoreIntentInputs, terms: CapturedEntryTerms
) -> IntentHold | None:
    if core.book is not decision.book:
        return IntentHold.BOOK_MISMATCH
    reason = _unsupported_plan(decision, core, terms)
    if reason is not None:
        return reason
    if not _authority_matches(decision, core):
        return IntentHold.REGISTERED_AUTHORITY_MISMATCH
    return None


def _unsupported_plan(
    decision: DecisionV1 | DecisionV2, core: CoreIntentMetadata, terms: CapturedEntryTerms
) -> IntentHold | None:
    entry = decision.entry
    checks = (
        (bool(decision.triggers), IntentHold.CONDITIONAL_PLAN_REQUIRED),
        (entry.order_kind is not EntryKind.LIMIT, IntentHold.ENTRY_KIND_UNSUPPORTED),
        (entry.time_in_force is not EntryTimeInForce.GTX, IntentHold.ENTRY_TIF_UNSUPPORTED),
        (
            not Decimal(entry.price_low) == Decimal(entry.price) == Decimal(entry.price_high),
            IntentHold.PRICE_ZONE_REQUIRES_PLAN,
        ),
        (not _terms_match(decision, core, terms), IntentHold.ENTRY_TERMS_MISMATCH),
        (core.reference_symbol != decision.symbol, IntentHold.REFERENCE_SYMBOL_MISMATCH),
        (not core.contract_family.is_known, IntentHold.LISTING_FAMILY_UNKNOWN),
    )
    return next((reason for refused, reason in checks if refused), None)


def _terms_match(
    decision: DecisionV1 | DecisionV2, core: CoreIntentMetadata, terms: CapturedEntryTerms
) -> bool:
    return (
        terms.decision_id == core.decision_id
        and terms.entry_ttl_min == decision.entry.ttl_min
        and terms.valid_for_min == decision.valid_for_min
        and terms.max_hold_min == decision.horizon.max_hold_min
        and terms.entry_expires_utc_ns > 0
        and terms.dispatch_deadline_mono_ns > 0
    )


def _authority_matches(decision: DecisionV2, core: CoreIntentInputs) -> bool:
    """Keep the registered copy; a model's declaration never becomes that registration."""
    statement = decision.authority
    actual = core.registered_authority
    return (
        statement is not None
        and actual.kind is RegisteredKind.PLAN
        and actual.symbols == statement.symbols
        and actual.families == statement.families
        and actual.excluded_symbols == statement.excluded_symbols
        and actual.exclude_venues == statement.exclude_venues
        and actual.sides == statement.sides
        and actual.size_factor == Decimal(statement.size_factor)
        and actual.valid_until_utc_ns == statement.valid_until_utc_ms * 1_000_000
        and core.instrument.venue not in actual.exclude_venues
    )


def _protection(decision: DecisionV1 | DecisionV2) -> dict[str, object]:
    return {
        "stop": {
            "trigger_price": decision.stop.price,
            "working_type": WorkingType(decision.stop.working_type.value),
        },
        "take_profits": [
            {
                "trigger_price": level.price,
                "fraction_of_position": decimal_text(Decimal(level.fraction_pct) / Decimal(100)),
            }
            for level in decision.take_profits
        ],
        "trailing": None,
    }
