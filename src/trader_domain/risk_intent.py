"""The Trade Intent the risk engine judges: a strict, frozen schema of decimal strings (L0).

Owner document: GLOSSARY.md 0.5 (decimal strings for money, canonical JSON), 2.11 (the intent
    states), 2.13 (``trade_intent_id`` and the other id formats); TOOLS.md 5.1 (the intent body
    the AI writes); RISK_PORTFOLIO.md RK-11 (the actions and their effect); the Phase 4 plan of
    2026-10-15 (task R2, decisions D-22 and D-26, amendment 3); the multi-venue plan of 2026-10-16
    (.cache/mv-design/PLAN.md section 4.5 and task MV1: the listing segment and the reference
    symbol of an intent, the intent id v2).
Filled in: Phase 4 (AR-P-04), task R2; multi-venue task MV1 added ``venue`` (the listing segment)
    and ``reference_symbol`` to the intent, ``venue`` to the id (version 2) and
    ``TradeIntent.authority_covers``; the chunk-B residual of hand-off H-5 (Phase 4 plan,
    amendment 4) added ``AuthorityKind.LAB_ASSUMED_ARMED`` and ``REGISTERED_KIND``; Phase 10 task
    OP2 (.cache/p10-design/PLAN.md, OP2 item 1, K38 and K39; the learning plan's LE5 line
    "TradeIntent gains adapt_set_id, recorded and NOT an input of trade_intent_id") appended the
    recorded block ``lineage_id``, ``plan_id``, ``budget_class``, ``authority_size_factor``,
    ``not_after_utc_ns``, ``fire_ref_price`` and ``adapt_set_id`` with ``BudgetClass``.

A ``TradeIntent`` is what reaches the engine: the AI's body, completed by Core (book, ids, the
trigger reference and the leg of GLOSSARY 2.13, the brains' authority, and, after the routing step
of the multi-venue plan, the listing segment the intent trades on). The rules, by construction:

* Every price, quantity and fraction is a DECIMAL STRING ("82760.10"), never a JSON number and never
  a float (plan decision D-26): a money field takes a ``str`` only, so a number that a JSON parser
  turned into a ``Decimal`` is refused there too. The three numbers that are recorded only and never
  sized on (``raw_confidence``, ``risk_reward``, ``expected_value_r``) also accept an exact JSON
  number, which ``parse_intent_json`` reads with ``parse_float=Decimal``: a float never exists.
* Every field must be present, also when it is null: nothing has a default ("never a default
  value", plan section 3). Unknown fields are refused, at every level.
* The shape of each action is fixed (``_SHAPES``): an entry has an order, a sizing request and a
  protection block; a reduction has a fraction of the position; a cancel names its order and nothing
  else. A field that has no meaning for the action must be null. What a rule of the engine
  judges (a missing stop is ``RISK.NO_STOP``, a missing or expired authority is
  ``RISK.NO_BRAIN_AUTHORITY``) is NOT refused here: the schema lets it through so that the verdict
  names the code.

The book is where the effects land (D-22: BACKTEST, SIMULATION, PAPER, LIVE); ``origin`` says whose
decision it is: an AI book's entry needs a covering decision of the brains (plan amendment 3),
the user's own manual orders (origin MANUAL) do not, and both pass every other rule.

Where (multi-venue plan 4.1 and 4.5): the brains decide WHAT and WHEN on a coin, named by its
REFERENCE symbol (dash-free: the USD-M USDT perpetual when that segment lists the coin, else the
Bybit one, else ``<COIN>USDT``); code decides WHERE. ``venue`` is the listing segment the intent
trades on and ``symbol`` that segment's own symbol (an OKX ``instId`` such as ``BTC-USDT-SWAP``
included); the brains' authority is checked on ``reference_symbol``, never on the venue symbol.
The same decision routed to two segments is two intents with two ids (``venue`` is part of the
id since version 2; the version 1 id of GLOSSARY 2.13 is retired). No I/O, no clock:
``created_utc_ns`` is given by the caller.

THE RECORDED BLOCK (Phase 10 task OP2): what Core knows of a plan's fire and records with the
intent, never an input of the id (``trigger_ref`` already names the fire): ``lineage_id`` (the
code-rule lineage of the catalogue), ``plan_id`` (``pln_``), ``budget_class`` (NORMAL or FAST),
``authority_size_factor`` (the brains' size factor, in (0, 1]), ``not_after_utc_ns`` (the earlier
of the plan's and the authority's valid_until, K39), ``fire_ref_price`` (the price the trigger
fired on, recorded only) and ``adapt_set_id`` (the learning plan's ``ads_`` set, or ``genesis``).
LEGACY BYTES (as KR1's fields of ``risk_inputs``): these seven fields are the only ones with a
default, None, and a None is left out of the dump, so every intent written before OP2 parses and
hashes exactly as before (every Phase 4 golden byte-identical) and the brains' own body, which
never carries them, is unchanged. None means "not recorded", never a safe value: Core derives
``budget_class`` from ``authority_kind`` (K38: an ARMING, and the lab's assumed arming that stands
for one, draws on the FAST budget; a brain PLAN on the NORMAL one), and the schema refuses a class
that disagrees with the kind, a size factor without an authority, and a ``not_after_utc_ns`` after
the authority's valid_until. The class IN FORCE is always the one of the authority kind
(``TradeIntent.derived_budget_class``), never the record: an ARMING intent that omits the record
draws on the FAST budget all the same (the engine is the last line of defence and does not trust
its producer to fill the field). What a class or a factor does to the size is the engine's
(``risk_evaluate``: the FAST hard limits ``risk.limits.fast.*`` and the clip chain).
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import CONTENT_ID_CHARS, content_id
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    MarginType,
    PositionDirection,
    Symbol,
)
from trader_domain.venues import InstrumentKey

# ---------------------------------------------------------------------------------------------
# Bounds (engineering bounds, no document id, unless stated)
# ---------------------------------------------------------------------------------------------

MAX_TAKE_PROFITS: Final = 3
"""At most three take-profit levels (TOOLS 5.1, ``maxItems`` 3)."""
MAX_EVIDENCE_REFS: Final = 16
"""At most sixteen evidence references (TOOLS 5.1, ``maxItems`` 16)."""
MAX_LEVERAGE_REQUEST: Final = 125
"""The highest leverage the exchange offers on any symbol; a request above it is malformed."""
MAX_REF_CHARS: Final = 128
"""Engineering bound, no document id: the longest trigger, evidence or authority reference."""
MAX_SCOPE_SYMBOLS: Final = 1024
"""Engineering bound, no document id: the most symbols one authority scope lists (the universe was
823 pairs on 2026-10-15)."""
MAX_SCOPE_CLUSTERS: Final = 64
"""Engineering bound, no document id: the most named clusters in one authority scope."""
MAX_INTENT_JSON_CHARS: Final = 65_536
"""Engineering bound, no document id: a longer intent document is refused before it is parsed."""
INTENT_ID_PREFIX: Final = "ti_"
INTENT_ID_CHARS: Final = CONTENT_ID_CHARS
"""GLOSSARY 2.13: ``ti_`` + the first 26 characters of the Crockford base32 of the SHA-256."""
INTENT_ID_VERSION: Final = 2
"""The ``v`` member of the canonical id object (GLOSSARY 2.13). Version 2 (multi-venue task MV1)
adds ``venue``, the listing segment; version 1 had no venue and is retired."""
REFERENCE_SYMBOL_SEPARATOR: Final = "-"
"""The character a reference symbol never holds (multi-venue plan 4.1: dash-free, so an OKX
``instId`` never reaches a brain, a plan or an authority scope)."""
NEW_TRADE: Final = "NEW"
"""``trade_ref`` of an entry that opens a new trade (GLOSSARY 2.13)."""
NO_TARGET: Final = "NONE"
"""``target_ref`` of every action that does not name an order (GLOSSARY 2.13)."""
PLAN_ID_PREFIX: Final = "pln_"
"""GLOSSARY 2.13 and P10 plan 4.2: a plan id is ``pln_`` + 26 Crockford characters. The trigger
vocabulary (``plan_vocab.PLAN_ID_PREFIX``) imports this module, so the prefix is restated here and
a test pins that both agree."""
GENESIS_ADAPT_SET: Final = "genesis"
"""The adaptation set in force before any learned set (learning plan, ``adapt.active_set``)."""
ADAPT_SET_PREFIX: Final = "ads_"
"""The id prefix of an AdaptationSet (learning plan LE5)."""

_ULID: Final = "[0-9A-HJKMNP-TV-Z]{26}"
_STRATEGY_VERSION_RE: Final = re.compile(
    r"^[a-z][a-z0-9_]{2,39}@v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)#[0-9a-f]{8}$"
)
_DECISION_RE: Final = re.compile(rf"^(?:dec|arm)_{_ULID}$")
_OPPORTUNITY_RE: Final = re.compile(rf"^opp_{_ULID}$")
_TRADE_RE: Final = re.compile(rf"^trd_{_ULID}$")
_CLIENT_ORDER_RE: Final = re.compile(rf"^[a-z]{{3}}-{_ULID}$")
_REF_RE: Final = re.compile(r"^[!-~]+$")
_PLAIN_DECIMAL: Final = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")
_CLUSTER_NAME_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_LINEAGE_RE: Final = re.compile(r"^[a-z][a-z0-9_]{2,39}$")
"""A catalogue lineage id such as ``crp1_pump_follow`` (``plan_vocab.is_lineage_id``, restated
for the import direction; a test pins that both agree)."""
_PLAN_ID_RE: Final = re.compile(rf"^{PLAN_ID_PREFIX}{_ULID}$")
_ADAPT_SET_RE: Final = re.compile(rf"^(?:{GENESIS_ADAPT_SET}|{ADAPT_SET_PREFIX}{_ULID})$")


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class RiskBook(StrEnum):
    """Where the effects of an intent land (plan decision D-22)."""

    BACKTEST = "BACKTEST"
    SIMULATION = "SIMULATION"
    PAPER = "PAPER"
    LIVE = "LIVE"


class LiveStage(StrEnum):
    """The stage of a LIVE book: CONTROLLED sizes on a capped share of equity (D-22)."""

    CONTROLLED = "CONTROLLED"
    FULL = "FULL"


class IntentOrigin(StrEnum):
    """Whose decision an intent carries (plan amendment 3).

    AI: a decision of the program (brain plans, fast rules, code rule plans, lab lineages); an
    entry or increase needs a covering decision of the brains. MANUAL: the user's own order from
    the Trade page; it needs no brain authority and passes every other rule.
    """

    AI = "AI"
    MANUAL = "MANUAL"


class IntentAction(StrEnum):
    """What an intent asks for (plan task R2; GLOSSARY 2.8 with the entry-order actions named)."""

    ENTER_LONG = "ENTER_LONG"
    ENTER_SHORT = "ENTER_SHORT"
    ADD = "ADD"
    REDUCE = "REDUCE"
    CLOSE = "CLOSE"
    MOVE_PROTECTION = "MOVE_PROTECTION"
    CANCEL_ENTRY = "CANCEL_ENTRY"
    REPLACE_ENTRY = "REPLACE_ENTRY"


class IntentEffect(StrEnum):
    """What an intent does to the risk of the book (RK-11); the engine classifies, never the AI."""

    RISK_INCREASING = "RISK_INCREASING"
    RISK_REDUCING = "RISK_REDUCING"


class OrderKind(StrEnum):
    """The kind of the order an intent places (TOOLS 5.1 ``order_type``)."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"


class TimeInForce(StrEnum):
    """Time in force of a LIMIT order (TOOLS 5.1: GTD and RPI are excluded, BX-ORD-02)."""

    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"
    GTX = "GTX"


class SizingBasis(StrEnum):
    """How ``sizing.value`` is meant (TOOLS 5.1).

    RISK_FRACTION: the share of equity lost if the stop fills; NOTIONAL_FRACTION: the notional as a
    share of equity. The engine converts either to a quantity and never sizes above its caps.
    """

    RISK_FRACTION = "RISK_FRACTION"
    NOTIONAL_FRACTION = "NOTIONAL_FRACTION"


class WorkingType(StrEnum):
    """Which price triggers a stop (BX-ALG-03)."""

    MARK_PRICE = "MARK_PRICE"
    CONTRACT_PRICE = "CONTRACT_PRICE"


class AuthorityKind(StrEnum):
    """The kind of brain decision that covers an entry (plan amendment 3).

    ``LAB_ASSUMED_ARMED`` (hand-off H-5 and conflict C4 of the Phase 12-13 plan): the lab assumes
    that the brains armed a code rule, because past brain decisions cannot be replayed on history
    (its reports label such a run ASSUMES_ARMING). It is admissible only in BACKTEST and SIMULATION
    (``risk_inputs.authority_admissible``); in PAPER and LIVE nothing trades without the brains.
    """

    PLAN = "PLAN"
    ARMING = "ARMING"
    LAB_ASSUMED_ARMED = "LAB_ASSUMED_ARMED"


AUTHORITY_PREFIX: Final = MappingProxyType(
    {
        AuthorityKind.PLAN: "dec_",
        AuthorityKind.ARMING: "arm_",
        AuthorityKind.LAB_ASSUMED_ARMED: "arm_",
    }
)
"""The id prefix of each authority kind: a conditional plan ``dec_``, an arming ``arm_``; the lab's
assumed arming stands for an arming and carries its prefix."""


class BudgetClass(StrEnum):
    """Which budget an entry draws on (Phase 10 plan OP2 item 1, K38).

    FAST: the smaller budget of the user's hard limits ``risk.limits.fast.*`` (brain plan
    AMENDMENT 4: half the risk, at most two open trades, a daily loss cap); every ARMING-authorized
    entry draws on it (K38, the conservative reading: all code rule plans). NORMAL: every other
    entry (a brain conditional plan, authority PLAN).
    """

    NORMAL = "NORMAL"
    FAST = "FAST"


BUDGET_CLASS_OF: Final = MappingProxyType(
    {
        AuthorityKind.PLAN: BudgetClass.NORMAL,
        AuthorityKind.ARMING: BudgetClass.FAST,
        AuthorityKind.LAB_ASSUMED_ARMED: BudgetClass.FAST,
    }
)
"""The budget class Core derives from each authority kind (K38); the lab's assumed arming stands
for an arming, so it draws on the FAST budget too."""


REGISTERED_KIND: Final = MappingProxyType(
    {
        AuthorityKind.PLAN: "PLAN",
        AuthorityKind.ARMING: "ARMING",
        AuthorityKind.LAB_ASSUMED_ARMED: "ARMING",
    }
)
"""The kind (a ``guard_wire.AuthorityKind`` value) of the registered authority that covers each
authority kind. The guard's registry has no kind for the lab's assumption (hand-off H-5): the
arming it assumes is registered as an ARMING, and only BACKTEST and SIMULATION admit it
(``risk_inputs.authority_admissible``)."""

NEW_TRADE_ACTIONS: Final = frozenset({IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT})
"""The actions that open a new trade (``trade_ref`` NEW, ``leg`` 0)."""
TARGETED_ACTIONS: Final = frozenset({IntentAction.CANCEL_ENTRY, IntentAction.REPLACE_ENTRY})
"""The actions that name a working entry order (``target_ref`` is its client order id)."""
ENTRY_ACTIONS: Final = frozenset(
    {
        IntentAction.ENTER_LONG,
        IntentAction.ENTER_SHORT,
        IntentAction.ADD,
        IntentAction.REPLACE_ENTRY,
    }
)
"""The actions that place an entry order with a sizing request and a protection block."""


# ---------------------------------------------------------------------------------------------
# Field types
# ---------------------------------------------------------------------------------------------


def _decimal_of_text(value: object) -> Decimal:
    """A plain decimal string ("82760.1", "-0.5") as a Decimal; anything else is refused.

    A JSON number (int, float, or the Decimal that ``parse_float=Decimal`` makes) is refused, and
    so are an exponent, a leading plus or zero, white space, NaN and infinity.
    """
    if not isinstance(value, str) or _PLAIN_DECIMAL.fullmatch(value) is None:
        raise ValueError('a price, quantity or fraction is a decimal string such as "0.25"')
    return _bounded(Decimal(value))


def _recorded_number(value: object) -> Decimal:
    """A recorded-only number: a decimal string, an int or an exact Decimal; never a float."""
    if isinstance(value, bool | float):
        raise PydanticCustomError(
            "float_refused", "a float or a bool is refused; numbers are exact"
        )
    if isinstance(value, int):
        return _bounded(Decimal(value))
    if isinstance(value, Decimal):
        return _bounded(value)
    return _decimal_of_text(value)


def _bounded(number: Decimal) -> Decimal:
    if not number.is_finite():
        raise ValueError("the number is not finite")
    digits = len(number.as_tuple().digits)
    exponent = abs(number.adjusted()) if number else 0
    if digits > DECIMAL_MAX_DIGITS or exponent > DECIMAL_MAX_EXPONENT:
        raise ValueError("the number is not finite or out of range")
    return number


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("must be greater than zero")
    return value


def _not_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise ValueError("must not be negative")
    return value


def _share(value: Decimal) -> Decimal:
    if not 0 < value <= 1:
        raise ValueError("must lie in (0, 1]")
    return value


def _below_one(value: Decimal) -> Decimal:
    if not 0 < value < 1:
        raise ValueError("must lie in (0, 1)")
    return value


def _unit_interval(value: Decimal) -> Decimal:
    if not 0 <= value <= 1:
        raise ValueError("must lie in [0, 1]")
    return value


def _matching(pattern: re.Pattern[str], what: str) -> AfterValidator:
    def check(value: str) -> str:
        if pattern.fullmatch(value) is None or len(value) > MAX_REF_CHARS:
            raise ValueError(f"not a valid {what}")
        return value

    return AfterValidator(check)


_FINITE = Field(allow_inf_nan=False)
PriceText = Annotated[
    Decimal, BeforeValidator(_decimal_of_text), AfterValidator(_positive), _FINITE
]
"""A price as a decimal string, above zero."""
ShareText = Annotated[Decimal, BeforeValidator(_decimal_of_text), AfterValidator(_share), _FINITE]
"""A fraction as a decimal string, in (0, 1]."""
PartText = Annotated[
    Decimal, BeforeValidator(_decimal_of_text), AfterValidator(_below_one), _FINITE
]
"""A strict part of a whole as a decimal string, in (0, 1)."""
Probability = Annotated[
    Decimal, BeforeValidator(_recorded_number), AfterValidator(_unit_interval), _FINITE
]
"""A recorded probability in [0, 1] (raw AI confidence: recorded, never sized on)."""
RecordedRatio = Annotated[
    Decimal, BeforeValidator(_recorded_number), AfterValidator(_not_negative), _FINITE
]
"""A recorded ratio of zero or more (the AI's reward to risk)."""
RecordedNumber = Annotated[Decimal, BeforeValidator(_recorded_number), _FINITE]
"""A recorded number of either sign (the AI's expected value in R)."""
NonNegativeInt = Annotated[StrictInt, Field(ge=0)]
Leverage = Annotated[StrictInt, Field(ge=1, le=MAX_LEVERAGE_REQUEST)]
StrategyVersionId = Annotated[StrictStr, _matching(_STRATEGY_VERSION_RE, "strategy version id")]
DecisionRef = Annotated[StrictStr, _matching(_DECISION_RE, "decision id (dec_ or arm_)")]
OpportunityId = Annotated[StrictStr, _matching(_OPPORTUNITY_RE, "opportunity id")]
TriggerRef = Annotated[StrictStr, _matching(_REF_RE, "trigger reference")]
EvidenceRef = Annotated[StrictStr, _matching(_REF_RE, "evidence reference")]
AuthorityRefText = Annotated[StrictStr, _matching(_REF_RE, "authority reference")]
"""Any short printable reference: a malformed one reaches the engine, which rejects it with
``RISK.NO_BRAIN_AUTHORITY`` (``authority_ref_valid``)."""
LineageId = Annotated[StrictStr, _matching(_LINEAGE_RE, "lineage id")]
PlanId = Annotated[StrictStr, _matching(_PLAN_ID_RE, "plan id (pln_)")]
AdaptSetId = Annotated[StrictStr, _matching(_ADAPT_SET_RE, "adaptation set id")]


def _absent(value: object) -> bool:
    """True for None: a field of the recorded block (module docstring) is left out of the dump."""
    return value is None


def _trade_ref(value: str) -> str:
    if value != NEW_TRADE and _TRADE_RE.fullmatch(value) is None:
        raise ValueError("trade_ref is NEW or a trd_ id")
    return value


def _target_ref(value: str) -> str:
    if value != NO_TARGET and _CLIENT_ORDER_RE.fullmatch(value) is None:
        raise ValueError("target_ref is NONE or a client order id <role3>-<ULID>")
    return value


def _dash_free(value: str) -> str:
    if REFERENCE_SYMBOL_SEPARATOR in value:
        raise ValueError("a reference symbol has no dash")
    return value


TradeRef = Annotated[StrictStr, AfterValidator(_trade_ref)]
TargetRef = Annotated[StrictStr, AfterValidator(_target_ref)]
ReferenceSymbol = Annotated[Symbol, AfterValidator(_dash_free)]
"""The symbol a coin is known by to the brains, plans, armings and authority scopes (multi-venue
plan 4.1): an exchange symbol without a dash. Non-ASCII names pass as ``Symbol`` lets them (the
plan's ADDENDUM on Chinese-named perpetuals)."""
DECISION_TIMEFRAMES: Final = frozenset({Timeframe.M15, Timeframe.H1, Timeframe.H4})
"""The timeframes a decision is taken on (plan task R2: 15m, 1h or 4h)."""


def _member_of[E: StrEnum](allowed: frozenset[E], what: str) -> AfterValidator:
    def check(value: E) -> E:
        if value not in allowed:
            raise ValueError(f"not a valid {what}")
        return value

    return AfterValidator(check)


Side = Annotated[
    PositionDirection,
    _member_of(frozenset({PositionDirection.LONG, PositionDirection.SHORT}), "side"),
]
"""The direction of a position an authority allows: LONG or SHORT, never FLAT."""
MarginPreference = Annotated[
    MarginType, _member_of(frozenset({MarginType.ISOLATED, MarginType.CROSSED}), "margin type")
]
"""A margin type preference, ISOLATED or CROSSED; it can only narrow what the limits allow."""
IntentTimeframe = Annotated[Timeframe, _member_of(DECISION_TIMEFRAMES, "decision timeframe")]
"""A decision timeframe (15m, 1h or 4h)."""


class _Spec(BaseModel):
    """Base of every part of an intent: frozen, no unknown field, no default."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


def _distinct[T](values: tuple[T, ...], what: str) -> tuple[T, ...]:
    if len(set(values)) != len(values):
        raise ValueError(f"{what} must not repeat")
    return values


# ---------------------------------------------------------------------------------------------
# Specs
# ---------------------------------------------------------------------------------------------


class SizingSpec(_Spec):
    """The size an entry asks for: a share of equity at risk or of notional (TOOLS 5.1)."""

    basis: SizingBasis
    value: ShareText


class StopSpec(_Spec):
    """The protective stop: a trigger price and the price that triggers it (TOOLS 5.1)."""

    trigger_price: PriceText
    working_type: WorkingType


class TakeProfitSpec(_Spec):
    """One take-profit level: a trigger price and the share of the position it closes."""

    trigger_price: PriceText
    fraction_of_position: ShareText


class TrailingSpec(_Spec):
    """A trailing stop: an optional activation price and the callback as a fraction (GL 0.5)."""

    activation_price: PriceText | None
    callback_rate: ShareText


class ProtectionSpec(_Spec):
    """The protection block of an intent: the stop, up to three take-profits, a trailing stop.

    ``stop`` may be null here: the engine rejects an entry without one (``RISK.NO_STOP``). The
    take-profit levels together close at most the whole position.
    """

    stop: StopSpec | None
    take_profits: Annotated[tuple[TakeProfitSpec, ...], Field(max_length=MAX_TAKE_PROFITS)]
    trailing: TrailingSpec | None

    @model_validator(mode="after")
    def _within_the_position(self) -> Self:
        if (
            sum((Fraction(level.fraction_of_position) for level in self.take_profits), Fraction(0))
            > 1
        ):
            raise ValueError("the take-profit levels together close more than the position")
        return self


class ScopeCluster(_Spec):
    """A named group of symbols as the brains wrote it, with its members."""

    name: Annotated[StrictStr, _matching(_CLUSTER_NAME_RE, "cluster name")]
    symbols: Annotated[tuple[Symbol, ...], Field(min_length=1, max_length=MAX_SCOPE_SYMBOLS)]

    @model_validator(mode="after")
    def _distinct_members(self) -> Self:
        _distinct(self.symbols, "cluster symbols")
        return self


class AuthorityScope(_Spec):
    """What a covering decision of the brains allows (plan amendment 3): where and which sides.

    It covers a symbol when the symbol is listed, is a member of a listed cluster, or belongs to a
    listed family, and is not excluded; and a side when the side is listed. A family list with all
    the families is a global scope. The symbols the brains write are REFERENCE symbols (multi-venue
    plan 4.1): ``covers`` is asked with the intent's ``reference_symbol``, never with the symbol of
    the segment it was routed to (``TradeIntent.authority_covers``).
    """

    symbols: Annotated[tuple[Symbol, ...], Field(max_length=MAX_SCOPE_SYMBOLS)]
    clusters: Annotated[tuple[ScopeCluster, ...], Field(max_length=MAX_SCOPE_CLUSTERS)]
    families: tuple[ContractFamily, ...]
    excluded_symbols: Annotated[tuple[Symbol, ...], Field(max_length=MAX_SCOPE_SYMBOLS)]
    sides: Annotated[tuple[Side, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _well_formed(self) -> Self:
        if not (self.symbols or self.clusters or self.families):
            raise ValueError("a scope covers at least one symbol, cluster or family")
        if ContractFamily.UNKNOWN in self.families:
            raise ValueError("UNKNOWN is not a family a scope can cover")
        _distinct(self.symbols, "scope symbols")
        _distinct(self.families, "scope families")
        _distinct(self.sides, "scope sides")
        _distinct(tuple(cluster.name for cluster in self.clusters), "cluster names")
        return self

    def covers(
        self, reference_symbol: str, family: ContractFamily, side: PositionDirection
    ) -> bool:
        """True when this scope allows an entry on the coin named ``reference_symbol``, of
        ``family``, in ``side``."""
        symbol = reference_symbol
        if side not in self.sides or symbol in self.excluded_symbols:
            return False
        listed = symbol in self.symbols or any(symbol in item.symbols for item in self.clusters)
        return listed or (family.is_known and family in self.families)


# ---------------------------------------------------------------------------------------------
# The shape of each action
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Shape:
    """Which fields an action uses; a field it does not use must be null.

    ``order`` is "any" (MARKET or LIMIT), "limit" (LIMIT only) or "none".
    """

    order: Literal["any", "limit", "none"]
    sizing: bool
    reduce_fraction: bool
    protection: bool
    entry_options: bool
    timeframe: bool


_ENTRY_SHAPE: Final = _Shape(
    order="any",
    sizing=True,
    reduce_fraction=False,
    protection=True,
    entry_options=True,
    timeframe=True,
)
_EXIT_SHAPE: Final = _Shape(
    order="any",
    sizing=False,
    reduce_fraction=False,
    protection=False,
    entry_options=False,
    timeframe=False,
)
_SHAPES: Final = MappingProxyType(
    {
        IntentAction.ENTER_LONG: _ENTRY_SHAPE,
        IntentAction.ENTER_SHORT: _ENTRY_SHAPE,
        IntentAction.ADD: _ENTRY_SHAPE,
        IntentAction.REPLACE_ENTRY: _Shape(
            order="limit",
            sizing=True,
            reduce_fraction=False,
            protection=True,
            entry_options=True,
            timeframe=True,
        ),
        IntentAction.REDUCE: _Shape(
            order="any",
            sizing=False,
            reduce_fraction=True,
            protection=False,
            entry_options=False,
            timeframe=False,
        ),
        IntentAction.CLOSE: _EXIT_SHAPE,
        IntentAction.MOVE_PROTECTION: _Shape(
            order="none",
            sizing=False,
            reduce_fraction=False,
            protection=True,
            entry_options=False,
            timeframe=True,
        ),
        IntentAction.CANCEL_ENTRY: _Shape(
            order="none",
            sizing=False,
            reduce_fraction=False,
            protection=False,
            entry_options=False,
            timeframe=False,
        ),
    }
)
"""The shape of every action (a REPLACE_ENTRY is LIMIT only, BX-CXL-04)."""


# ---------------------------------------------------------------------------------------------
# Ids (GLOSSARY 2.13)
# ---------------------------------------------------------------------------------------------


class IntentKey(_Spec):
    """The inputs of ``trade_intent_id`` (GLOSSARY 2.13): strings and integers only.

    Size, prices, the decision id and the timestamps are left out on purpose, so a re-run of the
    same decision maps to the same intent and a different size is a revision. ``venue`` (the
    listing segment, multi-venue task MV1) is in: two segments list ``BTCUSDT``, and the same
    decision routed to each of them is two intents. The reference symbol is not an input: it is a
    function of the segment and its symbol (the coin map), so it adds no identity.
    """

    strategy_version_id: StrategyVersionId
    book: RiskBook
    venue: ContractVenue
    symbol: Symbol
    action: IntentAction
    trade_ref: TradeRef
    target_ref: TargetRef
    trigger_ref: TriggerRef
    leg: NonNegativeInt


def trade_intent_id(key: IntentKey) -> str:
    """``ti_`` + the first 26 Crockford base32 characters of the SHA-256 of the canonical key.

    The canonical text is GLOSSARY 0.5's: the object ``{v, strategy_version_id, book, venue,
    symbol, action, trade_ref, target_ref, trigger_ref, leg}`` (``v`` = 2) with sorted keys, no
    white space, non-ASCII escaped, encoded as ASCII: ``canonical_json.content_id``, the one
    encoder and id formula of the program (GL 4.1 single definition; the merge of the early brain
    and Phase 4, 2026-10-16).
    """
    fields = {
        "v": INTENT_ID_VERSION,
        "strategy_version_id": key.strategy_version_id,
        "book": key.book.value,
        "venue": key.venue.value,
        "symbol": key.symbol,
        "action": key.action.value,
        "trade_ref": key.trade_ref,
        "target_ref": key.target_ref,
        "trigger_ref": key.trigger_ref,
        "leg": key.leg,
    }
    return content_id(INTENT_ID_PREFIX, fields)


def authority_ref_valid(ref: str | None, kind: AuthorityKind | None) -> bool:
    """True when ``ref`` is a well-formed id of the brain decision kind ``kind``.

    A conditional plan is ``dec_`` + ULID, an arming ``arm_`` + ULID (GLOSSARY 2.13; brain plan
    amendment 4), the lab's assumed arming too. Whether the decision exists is checked by Core
    before the engine (plan task R11); whether the book admits the kind is
    ``risk_inputs.authority_admissible``.
    """
    if ref is None or kind is None:
        return False
    return ref.startswith(AUTHORITY_PREFIX[kind]) and _DECISION_RE.fullmatch(ref) is not None


# ---------------------------------------------------------------------------------------------
# The intent
# ---------------------------------------------------------------------------------------------


class TradeIntent(_Spec):
    """One Trade Intent as the engine receives it (plan task R2 and amendment 3).

    Fields, grouped: who and where (``book``, ``origin``, ``strategy_version_id``, ``decision_id``,
    ``opportunity_id``, ``venue`` = the listing segment, ``symbol`` = that segment's symbol,
    ``reference_symbol`` = the coin's reference symbol); what (``action``, ``trade_ref``,
    ``target_ref``,
    ``trigger_ref``, ``leg``); the order (``order_kind``, ``entry_price`` = the LIMIT price of the
    order the intent places, ``time_in_force``); the size (``sizing`` for an entry,
    ``reduce_fraction`` for a REDUCE: the share of the position it closes, below 1; a CLOSE closes
    all); the account settings it would like (``leverage_request``, ``margin_type_pref``: requests
    only, the engine chooses); ``protection``; recorded analysis (``invalidation_price``,
    ``timeframe``, ``raw_confidence``, ``risk_reward``, ``expected_value_r``,
    ``evidence_refs``); the brains' authority (plan amendment 3); ``created_utc_ns``; and the
    recorded block of Phase 10 task OP2 (module docstring: optional, left out of the dump when
    None, never an input of the id).
    """

    book: RiskBook
    origin: IntentOrigin
    strategy_version_id: StrategyVersionId
    decision_id: DecisionRef | None
    opportunity_id: OpportunityId | None
    venue: ContractVenue
    symbol: Symbol
    reference_symbol: ReferenceSymbol
    action: IntentAction
    trade_ref: TradeRef
    target_ref: TargetRef
    trigger_ref: TriggerRef
    leg: NonNegativeInt
    order_kind: OrderKind | None
    entry_price: PriceText | None
    time_in_force: TimeInForce | None
    sizing: SizingSpec | None
    reduce_fraction: PartText | None
    leverage_request: Leverage | None
    margin_type_pref: MarginPreference | None
    protection: ProtectionSpec | None
    invalidation_price: PriceText | None
    timeframe: IntentTimeframe | None
    raw_confidence: Probability | None
    risk_reward: RecordedRatio | None
    expected_value_r: RecordedNumber | None
    evidence_refs: Annotated[tuple[EvidenceRef, ...], Field(max_length=MAX_EVIDENCE_REFS)]
    authority_ref: AuthorityRefText | None
    authority_kind: AuthorityKind | None
    authority_valid_until_utc_ns: NonNegativeInt | None
    authority_scope: AuthorityScope | None
    created_utc_ns: NonNegativeInt
    # The recorded block (Phase 10 task OP2; LEGACY BYTES, module docstring).
    lineage_id: LineageId | None = Field(default=None, exclude_if=_absent)
    plan_id: PlanId | None = Field(default=None, exclude_if=_absent)
    budget_class: BudgetClass | None = Field(default=None, exclude_if=_absent)
    authority_size_factor: ShareText | None = Field(default=None, exclude_if=_absent)
    not_after_utc_ns: NonNegativeInt | None = Field(default=None, exclude_if=_absent)
    fire_ref_price: PriceText | None = Field(default=None, exclude_if=_absent)
    adapt_set_id: AdaptSetId | None = Field(default=None, exclude_if=_absent)

    @model_validator(mode="after")
    def _shaped_for_its_action(self) -> Self:
        problems = [
            *self._identity_problems(),
            *self._shape_problems(_SHAPES[self.action]),
            *self._recorded_problems(),
        ]
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _recorded_problems(self) -> list[str]:
        """The recorded block agrees with the authority it was derived from (OP2, K38, K39)."""
        problems: list[str] = []
        kind = self.authority_kind
        if self.budget_class is not None and (
            kind is None or BUDGET_CLASS_OF[kind] is not self.budget_class
        ):
            problems.append("budget_class is the class of the authority kind (K38)")
        if self.authority_size_factor is not None and kind is None:
            problems.append("authority_size_factor belongs to a brain authority")
        until = self.authority_valid_until_utc_ns
        if (
            self.not_after_utc_ns is not None
            and until is not None
            and self.not_after_utc_ns > until
        ):
            problems.append("not_after_utc_ns is at most the authority's valid_until (K39)")
        return problems

    def _identity_problems(self) -> list[str]:
        problems: list[str] = []
        new_trade = self.action in NEW_TRADE_ACTIONS
        if (self.trade_ref == NEW_TRADE) != new_trade:
            problems.append("trade_ref is NEW exactly for ENTER_LONG and ENTER_SHORT")
        if new_trade and self.leg != 0:
            problems.append("an entry that opens a trade has leg 0")
        if (self.target_ref != NO_TARGET) != (self.action in TARGETED_ACTIONS):
            problems.append("target_ref names an order exactly for CANCEL_ENTRY and REPLACE_ENTRY")
        if self.origin is IntentOrigin.AI and self.decision_id is None:
            problems.append("an AI intent carries its decision_id")
        return problems

    def _shape_problems(self, shape: _Shape) -> list[str]:
        problems = _order_problems(self, shape)
        uses = {
            "sizing": (self.sizing, shape.sizing),
            "reduce_fraction": (self.reduce_fraction, shape.reduce_fraction),
            "protection": (self.protection, shape.protection),
            "timeframe": (self.timeframe, shape.timeframe),
            "leverage_request": (self.leverage_request, shape.entry_options),
            "margin_type_pref": (self.margin_type_pref, shape.entry_options),
            "invalidation_price": (self.invalidation_price, shape.entry_options),
        }
        optional = {"leverage_request", "margin_type_pref", "invalidation_price"}
        for name, (value, used) in uses.items():
            if not used and value is not None:
                problems.append(f"{name} must be null for {self.action.value}")
            elif used and value is None and name not in optional:
                problems.append(f"{name} is required for {self.action.value}")
        return problems

    @property
    def intent_key(self) -> IntentKey:
        """The inputs of the intent id (GLOSSARY 2.13)."""
        return IntentKey(
            strategy_version_id=self.strategy_version_id,
            book=self.book,
            venue=self.venue,
            symbol=self.symbol,
            action=self.action,
            trade_ref=self.trade_ref,
            target_ref=self.target_ref,
            trigger_ref=self.trigger_ref,
            leg=self.leg,
        )

    @property
    def intent_id(self) -> str:
        """The deterministic ``ti_`` id of this intent (GLOSSARY 2.13)."""
        return trade_intent_id(self.intent_key)

    @property
    def instrument_key(self) -> InstrumentKey:
        """The instrument the intent trades: its listing segment and that segment's symbol."""
        return InstrumentKey(self.venue, self.symbol)

    def authority_covers(self, family: ContractFamily, side: PositionDirection) -> bool:
        """True when the brains' scope of this intent allows ``side`` on its coin (amendment 3).

        The scope is asked with ``reference_symbol``, the name the brains wrote, never with the
        symbol of the segment the intent was routed to (multi-venue plan task MV1); ``family`` is
        the family of the routed instrument. No scope covers nothing. Whether the authority is
        well formed and still valid is checked beside this (``authority_ref_valid``, the time).
        """
        scope = self.authority_scope
        return scope is not None and scope.covers(self.reference_symbol, family, side)

    @property
    def entry_direction(self) -> PositionDirection | None:
        """LONG for ENTER_LONG, SHORT for ENTER_SHORT; None for every other action (the
        direction of an ADD is the trade's, which only the position says)."""
        return _ENTRY_DIRECTIONS.get(self.action)

    @property
    def derived_budget_class(self) -> BudgetClass:
        """The budget class in force (OP2, K38): the one Core derives from the authority kind,
        FAST for an ARMING and for the lab's assumed arming that stands for one, NORMAL for a brain
        PLAN and for an intent without a brain authority. The recorded ``budget_class`` is only a
        record of it (the schema refuses one that differs), so omitting it changes nothing."""
        kind = self.authority_kind
        return BudgetClass.NORMAL if kind is None else BUDGET_CLASS_OF[kind]

    @property
    def fast_budget(self) -> bool:
        """True when the intent draws on the FAST budget (``derived_budget_class``): the engine
        then applies the FAST hard limits ``risk.limits.fast.*`` to a risk-increasing intent."""
        return self.derived_budget_class is BudgetClass.FAST


_ENTRY_DIRECTIONS: Final[Mapping[IntentAction, PositionDirection]] = MappingProxyType(
    {
        IntentAction.ENTER_LONG: PositionDirection.LONG,
        IntentAction.ENTER_SHORT: PositionDirection.SHORT,
    }
)


def _order_problems(intent: TradeIntent, shape: _Shape) -> list[str]:
    """The order fields: a kind when the action places an order, a LIMIT price and time in force
    exactly when the order is LIMIT."""
    action = intent.action.value
    if shape.order == "none":
        fields = (intent.order_kind, intent.entry_price, intent.time_in_force)
        return [] if fields == (None, None, None) else [f"{action} places no order"]
    if intent.order_kind is None:
        return [f"order_kind is required for {action}"]
    limit = intent.order_kind is OrderKind.LIMIT
    problems: list[str] = []
    if shape.order == "limit" and not limit:
        problems.append(f"{action} is LIMIT only")
    if (intent.entry_price is not None) != limit:
        problems.append("entry_price is given exactly for a LIMIT order")
    if (intent.time_in_force is not None) != limit:
        problems.append("time_in_force is given exactly for a LIMIT order")
    return problems


# ---------------------------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------------------------


class IntentSchemaError(ValueError):
    """An intent document that is not a valid ``TradeIntent``; the message names the fields."""


def _refuse_constant(name: str) -> object:
    raise ValueError(f"the JSON constant {name} is refused")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    document: dict[str, object] = {}
    for key, value in pairs:
        if key in document:
            raise ValueError("a key repeats in a JSON object")
        document[key] = value
    return document


def _summary(error: ValidationError) -> str:
    """The failing locations and error types, never the values (ASCII)."""
    parts = [
        ".".join(str(part) for part in item["loc"]) + ": " + item["type"]
        for item in error.errors(include_url=False, include_context=False, include_input=False)
    ]
    text = "; ".join(parts) or "invalid intent"
    return text.encode("ascii", "replace").decode("ascii")


def parse_intent_json(text: str | bytes) -> TradeIntent:
    """Parse an intent document with ``parse_float=Decimal`` and validate it strictly.

    NaN and the infinities are refused, a repeated key is refused, and a float never exists (a
    JSON number becomes an exact ``Decimal``, which a money field still refuses: plan D-26).

    Raises:
        IntentSchemaError: the document is too long, not JSON, or not a valid ``TradeIntent``.
    """
    if len(text) > MAX_INTENT_JSON_CHARS:
        raise IntentSchemaError("the intent document is too long")
    try:
        document = json.loads(
            text,
            parse_float=Decimal,
            parse_constant=_refuse_constant,
            object_pairs_hook=_unique_keys,
        )
    except (ValueError, UnicodeDecodeError) as error:
        raise IntentSchemaError("the intent document is not valid JSON") from error
    try:
        return TradeIntent.model_validate(document)
    except ValidationError as error:
        raise IntentSchemaError(_summary(error)) from None
