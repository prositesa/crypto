"""The brains' answers: three output schemas, their strict models and the parser (L0).

"Which answer of a brain counts, and what becomes of every other text?" A brain answers in one of
three schemas (brain plan C7, the quant trio): ``brain.forecast.v1`` (FORECASTER and SCREENER: one
batched call per brain and cycle covering every symbol of the pack), ``brain.advisor.v1`` (BULL,
BEAR, RISK, PORTFOLIO: one symbol of a candidate) and ``brain.decision.v1`` (FINAL: the decision
for one symbol, written as a CONDITIONAL PLAN, brain plan AMENDMENT 1). Probabilities are integer
percents; prices are decimal STRINGS (a JSON number in a price field is refused, P4 D-26); ``""``
means not applicable.

``PORTABLE_SCHEMAS`` are the hand-written JSON schemas the CLIs receive, in the portable subset
every schema mode is expected to take: root ``type: object``, every object closed
(``additionalProperties: false``) with every property required, and only ``type``, ``properties``,
``required``, ``items``, ``enum``, ``minimum``, ``maximum``, ``maxLength``, ``minItems`` and
``maxItems`` (no ``$ref``, ``oneOf``, ``anyOf``, ``pattern`` or ``format``). The pydantic models
below carry the same properties, enumerations and bounds (pinned by a structural-equivalence
test) and add what a portable schema cannot say: sums, sides and grounding.

``parse_output`` turns the text a CLI gave into ``Parsed`` (a validated model) or ``Abstain`` (a
``BrainReason`` and the exact validator message, which the single repair call quotes and the
self-review keeps; brain plan C24 and AMENDMENT 3). It never raises for any text; it raises
``ValueError`` only when the CALLER passes a request and a pack that do not belong together.

* Size and encoding: at most 64 KiB of UTF-8 (OUTPUT_TOO_LARGE); a byte order mark, bytes that
  are not UTF-8 and a NUL character (UTF-16 text) are INVALID_OUTPUT.
* NATIVE mode (a CLI with a schema flag): the trimmed text is one JSON object. EXTRACT mode (a
  CLI without one): the trimmed text is one JSON object, optionally inside exactly one ```json
  fence; prose around it is AMBIGUOUS_OUTPUT. Prose is never scanned for ``{``. Text after the
  object is AMBIGUOUS_OUTPUT in both modes.
* Strict JSON: nesting deeper than 8 is refused before parsing (ten thousand brackets give no
  ``RecursionError``), numbers with a fraction are read as ``Decimal`` (never a float), ``NaN``
  and ``Infinity`` are refused, a key that occurs twice is refused: INVALID_OUTPUT.
* The strict model (INVALID_OUTPUT): every field present, no unknown field at any depth, the right
  JSON type, every bound, percent triplets summing to 100 plus or minus 2 (renormalised by
  ``Triplet.probabilities``), stops and take-profits on the correct side, the closed trigger
  vocabulary of a conditional plan (a free-text trigger has nowhere to go).
* Grounding (UNGROUNDED_OUTPUT): ``pack_hash`` equals the request's ``pack_ref``; the forecast
  covers exactly the pack's symbols, an advisor or decision names a symbol of the pack; every
  cited id (``data_used``, ``ref``) is a section id of the pack; every entry price and trigger
  level is inside the symbol's PERCENT_PRICE band and within ``max_entry_deviation`` of the mark.
* Free text (thesis, rationale, claims, list items) is capped (thesis 2000, rationale 1000, items
  200, at most 8 items: brain plan task B2) and control and format characters are stripped. It
  never feeds a number or an enumeration: ``structured_view`` is the answer without its free
  text, and nothing in a decision reads anything else.

Owner document: the brain plan of 2026-10-15, task B2 (outputs and strict validation), C7 (the
    quant trio), C20 (ABSTAIN), C24 (one repair), C25 (``pk_`` echo), section 6 (fail closed) and
    AMENDMENT 1 (conditional plans with a closed trigger vocabulary); the quant schemas of
    2026-10-15 (field sets); the Phase 4 plan D-26 (decimal strings, ``parse_float=Decimal``);
    GLOSSARY.md 0.5 (no float for money) and 2.12 (MALFORMED_AI_RESPONSE).
Filled in: the early brain (brain plan task B2, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from types import MappingProxyType
from typing import Annotated, ClassVar, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError

from trader_domain.brain_catalog import Role
from trader_domain.brain_pack import MAX_MESSAGE_CHARS, EvidencePack, SymbolFacts
from trader_domain.brain_wire import (
    MAX_OUTPUT_JSON_BYTES,
    BrainCallRequest,
    BrainReason,
    CallPurpose,
    WorkCallRequestV2,
)
from trader_domain.canonical_json import canonical_bytes, nesting_depth
from trader_domain.contract_family import ContractFamily, decimal_text
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.guard_wire import AuthorityKind, AuthoritySide
from trader_domain.manage_review import (
    ReviewRefusal,
    ReviewV2,
    review_schema_bytes,
    review_v2_of_bytes,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

MAX_OUTPUT_BYTES: Final = MAX_OUTPUT_JSON_BYTES
"""Brain plan section 5.2 and task B2: an answer is at most 64 KiB of UTF-8."""
MAX_OUTPUT_NESTING: Final = 8
"""Engineering bound, no document id: the schemas nest 4 deep; 8 leaves room for appends."""
THESIS_MAX: Final = 2000
"""Brain plan task B2: a thesis is capped at 2000 characters."""
RATIONALE_MAX: Final = 1000
"""Brain plan task B2: a rationale (and the other paragraph fields) at 1000 characters."""
ITEM_MAX: Final = 200
"""Brain plan task B2: a free-text list item (and a short condition or reason) at 200."""
LIST_MAX: Final = 8
"""Brain plan task B2: a free-text list holds at most 8 items."""
CRITIQUE_REASON_MAX: Final = 300


FIRST_ROUND: Final = 1


LAST_ROUND: Final = 2


PRICE_TEXT_MAX: Final = 32
"""Quant schemas: a decimal price string is at most 32 characters."""
RATIO_TEXT_MAX: Final = 16
"""Quant schemas: a decimal ratio string (sizing, risk-reward, EV in R) at most 16 characters."""
REF_MAX: Final = 40
"""Quant schemas: a cited section id is at most 40 characters (brain_pack.MAX_SECTION_ID_CHARS)."""
DATA_USED_MAX: Final = 12
"""Quant schemas: at most 12 cited ids per answer or forecast row."""
SYMBOL_TEXT_MAX: Final = 32
"""Brain plan task B2: pack symbols match ``^[A-Z0-9]{2,32}$`` (the quant draft said 24)."""
PACK_HASH_TEXT_MAX: Final = 19
"""Brain plan C25: the echo is ``pk_`` plus 16 hex characters."""
MAX_FORECAST_ROWS: Final = 8
"""Brain plan section 5.4: a pack holds at most 8 symbols, so a forecast at most 8 rows."""
MAX_TAKE_PROFITS: Final = 3
"""Quant schemas: at most 3 take-profits (the Phase 4 TradeIntent bound)."""
MAX_TRIGGERS: Final = 4
"""Engineering bound, no document id: the conditions of one plan, all of which must hold."""
MAX_SCENARIOS: Final = 7
"""Quant schemas: the seven stress scenarios, each at most once."""
MIN_HOLD_MIN: Final = 15
MAX_HOLD_MIN: Final = 1440
"""Quant schemas: a horizon holds 15 minutes to one day."""
MAX_TTL_MIN: Final = 240
"""Quant schemas: an entry order lives at most 240 minutes."""
MAX_VALID_FOR_MIN: Final = 240
"""Brain plan AMENDMENT 1 and 4: a plan is valid at most four hours (an arming at most one)."""
MAX_WINDOW_MIN: Final = 1440
"""Engineering bound, no document id: a TIME_WINDOW offset is within one day of the pack."""
MAX_LEVERAGE: Final = 20
"""Quant schemas: a decision requests leverage 0 (no trade) or 1 to 20; the Risk Engine decides."""
PERCENT: Final = 100
PERCENT_SUM_LOW: Final = 98
PERCENT_SUM_HIGH: Final = 102
"""Brain plan task B2: a percent triplet sums to 100 plus or minus 2, then is renormalised."""
MIN_VOLUME_RATIO: Final = Decimal(1)
MAX_VOLUME_RATIO: Final = Decimal(50)
"""Engineering bound, no document id: a VOLUME_RATIO trigger asks for 1 to 50 times the mean."""
MAX_TRIGGER_FUNDING: Final = Decimal("0.05")
"""Engineering bound, no document id: a FUNDING_RANGE bound is within plus or minus 5 percent."""
MAX_SIZING_FRACTION: Final = Decimal(1)
"""A sizing value is a fraction of equity above 0 and at most 1 (the Risk Engine caps it)."""
DEFAULT_MAX_ENTRY_DEVIATION: Final = Decimal("0.03")
MIN_MAX_ENTRY_DEVIATION: Final = Decimal("0.001")
MAX_MAX_ENTRY_DEVIATION: Final = Decimal("0.2")
"""Brain plan section 5.4: ``ai.grounding.max_entry_deviation`` default 0.03, range 0.001..0.2."""
SAMPLE_CHARS: Final = 40
"""Engineering bound, no document id: how much of an answered value a message quotes."""

_EXACT: Final = Context(prec=4 * DECIMAL_MAX_DIGITS)
_PRICE_TEXT: Final = re.compile(r"(?:0|[1-9][0-9]{0,19})(?:\.[0-9]{1,20})?")
_RATIO_TEXT: Final = re.compile(r"-?(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,12})?")
_FENCE: Final = "```"
_JSON_FENCE: Final = "```json"
_FENCED_MIN_LINES: Final = 3
"""The opening fence line, at least one line of JSON, the closing fence line."""
_BYTE_ORDER_MARKS: Final = (b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")
_BOM: Final = "\ufeff"
_NUL: Final = "\x00"
_SPACE_CATEGORIES: Final = frozenset({"Zl", "Zp"})
_SPACE_CONTROLS: Final = frozenset("\t\n\r\x0b\x0c\x85")
_DROPPED_CATEGORIES: Final = frozenset({"Cc", "Cf", "Cs"})
_PRINTABLE_LOW: Final = 0x20
_PRINTABLE_HIGH: Final = 0x7E
_ELLIPSIS: Final = "..."
_VALUE_ERROR_PREFIX: Final = "Value error, "


# --- vocabularies -------------------------------------------------------------------------------


class OutputSchemaId(StrEnum):
    """The three output schemas (brain plan C7)."""

    FORECAST = "brain.forecast.v1"
    ADVISOR = "brain.advisor.v1"
    DECISION = "brain.decision.v1"
    ORDER_DECISION = "brain.decision.v2"
    MANAGEMENT_REVIEW = "review.v2"


class SchemaMode(StrEnum):
    """How a CLI returns its answer: through a schema flag (NATIVE) or as plain text (EXTRACT)."""

    NATIVE = "NATIVE"
    EXTRACT = "EXTRACT"


class ForecastStatus(StrEnum):
    """A forecast row is a FORECAST or the brain's own ABSTAIN for that symbol."""

    FORECAST = "FORECAST"
    ABSTAIN = "ABSTAIN"


class AbstainReason(StrEnum):
    """Why a forecast row abstains (NONE for a FORECAST row)."""

    NONE = "NONE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    CONFLICTING_SIGNALS = "CONFLICTING_SIGNALS"
    DATA_QUALITY = "DATA_QUALITY"
    SESSION_CLOSED = "SESSION_CLOSED"
    OTHER = "OTHER"


class RegimeView(StrEnum):
    """The regime as the brain reads it (M§10 regimes; not the code's regime bucket)."""

    STRONG_UPTREND = "STRONG_UPTREND"
    UPTREND = "UPTREND"
    RANGE = "RANGE"
    BREAKOUT = "BREAKOUT"
    DOWNTREND = "DOWNTREND"
    STRONG_DOWNTREND = "STRONG_DOWNTREND"
    CHAOTIC = "CHAOTIC"
    PANIC = "PANIC"
    UNKNOWN = "UNKNOWN"


class PlanSide(StrEnum):
    """The side of a forecaster's plan; NONE when it proposes none."""

    LONG = "LONG"
    SHORT = "SHORT"
    NONE = "NONE"


class EntryKind(StrEnum):
    """How an entry would be made: at market, at a limit price, or not at all."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"
    NONE = "NONE"


class HorizonFrame(StrEnum):
    """The timeframe a plan is meant for."""

    M15 = "15m"
    H1 = "1h"
    H4 = "4h"


class AdvisorRole(StrEnum):
    """The roles that answer in ``brain.advisor.v1`` (the names of ``Role``)."""

    BULL = "BULL"
    BEAR = "BEAR"
    RISK = "RISK"
    PORTFOLIO = "PORTFOLIO"


class Stance(StrEnum):
    """An advisor's stance. ABSTAIN is never read as LONG, SHORT or HOLD (brain plan section 6)."""

    LONG = "LONG"
    SHORT = "SHORT"
    HOLD = "HOLD"
    NO_TRADE = "NO_TRADE"
    ABSTAIN = "ABSTAIN"


class ObjectionLevel(StrEnum):
    """How strongly an advisor objects; BLOCKING from RISK is a veto (task B4)."""

    NONE = "NONE"
    MINOR = "MINOR"
    MATERIAL = "MATERIAL"
    BLOCKING = "BLOCKING"


class Scenario(StrEnum):
    """The stress scenarios an advisor may name."""

    VOL_EXPANSION = "VOL_EXPANSION"
    LIQUIDITY_VANISH = "LIQUIDITY_VANISH"
    GAP_THROUGH_STOP = "GAP_THROUGH_STOP"
    CORRELATION_SPIKE = "CORRELATION_SPIKE"
    NEWS_SHOCK = "NEWS_SHOCK"
    FUNDING_FLIP = "FUNDING_FLIP"
    SESSION_GAP = "SESSION_GAP"


class PortfolioEffect(StrEnum):
    """What the candidate does to the book (NOT_APPLICABLE while the early brain has no book)."""

    NOT_APPLICABLE = "NOT_APPLICABLE"
    REDUCES = "REDUCES"
    NEUTRAL = "NEUTRAL"
    ADDS = "ADDS"
    CONCENTRATES = "CONCENTRATES"


class DecisionAction(StrEnum):
    """What the FINAL moderator decides for the symbol."""

    ENTER_LONG = "ENTER_LONG"
    ENTER_SHORT = "ENTER_SHORT"
    NO_TRADE = "NO_TRADE"


class NoTradeReason(StrEnum):
    """Why a decision is NO_TRADE (NONE for an entry)."""

    NONE = "NONE"
    NO_EDGE = "NO_EDGE"
    RISK_OBJECTION = "RISK_OBJECTION"
    DATA_QUALITY = "DATA_QUALITY"
    ADVISOR_CONFLICT = "ADVISOR_CONFLICT"
    BETTER_TO_WAIT = "BETTER_TO_WAIT"
    SESSION = "SESSION"
    OTHER = "OTHER"


class EntryTimeInForce(StrEnum):
    """The time in force of a LIMIT entry (NONE for MARKET or no entry)."""

    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"
    GTX = "GTX"
    NONE = "NONE"


class StopWorking(StrEnum):
    """Which price triggers the stop (NONE when there is no entry)."""

    MARK_PRICE = "MARK_PRICE"
    CONTRACT_PRICE = "CONTRACT_PRICE"
    NONE = "NONE"


class SizingBasis(StrEnum):
    """What the sizing value is a fraction of (the Risk Engine sizes; this is a request)."""

    RISK_FRACTION = "RISK_FRACTION"
    NOTIONAL_FRACTION = "NOTIONAL_FRACTION"
    NONE = "NONE"


class TriggerKind(StrEnum):
    """The closed, code-evaluable trigger vocabulary of a conditional plan (AMENDMENT 1)."""

    PRICE_CROSS = "PRICE_CROSS"
    VOLUME_RATIO = "VOLUME_RATIO"
    BTC_STATE = "BTC_STATE"
    FUNDING_RANGE = "FUNDING_RANGE"
    TIME_WINDOW = "TIME_WINDOW"


class CrossDirection(StrEnum):
    """PRICE_CROSS: the price crosses the level upwards (ABOVE) or downwards (BELOW)."""

    ABOVE = "ABOVE"
    BELOW = "BELOW"
    NONE = "NONE"


class PriceSource(StrEnum):
    """PRICE_CROSS: which price is watched."""

    LAST = "LAST"
    MARK = "MARK"
    NONE = "NONE"


class CrossConfirm(StrEnum):
    """PRICE_CROSS: a touch, or a bar close beyond the level."""

    TOUCH = "TOUCH"
    CLOSE_1M = "CLOSE_1M"
    CLOSE_5M = "CLOSE_5M"
    CLOSE_15M = "CLOSE_15M"
    NONE = "NONE"


class VolumeFrame(StrEnum):
    """VOLUME_RATIO: the bar whose volume is compared with its recent mean."""

    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    NONE = "NONE"


class BtcState(StrEnum):
    """BTC_STATE: the state of BTC that must hold (as the core's code defines calm and shock)."""

    CALM = "CALM"
    NO_SHOCK = "NO_SHOCK"
    SHOCK_UP = "SHOCK_UP"
    SHOCK_DOWN = "SHOCK_DOWN"
    NONE = "NONE"


# --- field types --------------------------------------------------------------------------------


def _clean_text(value: object) -> object:
    """Free text with control, format and surrogate characters dropped and line breaks as spaces.

    A value that is not text is returned unchanged, so the strict string check refuses it.
    """
    if not isinstance(value, str):
        return value
    kept: list[str] = []
    for char in value:
        category = unicodedata.category(char)
        if char in _SPACE_CONTROLS or category in _SPACE_CATEGORIES:
            kept.append(" ")
        elif category not in _DROPPED_CATEGORIES:
            kept.append(char)
    return "".join(kept)


def _decimal_text_only(value: object) -> object:
    """A price or a ratio travels as a decimal STRING; a JSON number is refused (P4 D-26)."""
    if not isinstance(value, str):
        raise PydanticCustomError(
            "decimal_text_only",
            'a price or ratio is a decimal string such as "67250.5", never a JSON number',
        )
    return value


def _price_or_empty(value: str) -> str:
    if value and (_PRICE_TEXT.fullmatch(value) is None or Decimal(value) <= 0):
        raise ValueError('a price is "" or a plain decimal above zero such as "67250.5"')
    return value


def _ratio_or_empty(value: str) -> str:
    if value and _RATIO_TEXT.fullmatch(value) is None:
        raise ValueError('a ratio is "" or a plain decimal such as "0.005" or "-0.2"')
    return value


ThesisText = Annotated[StrictStr, Field(max_length=THESIS_MAX), BeforeValidator(_clean_text)]
RationaleText = Annotated[StrictStr, Field(max_length=RATIONALE_MAX), BeforeValidator(_clean_text)]
ItemText = Annotated[StrictStr, Field(max_length=ITEM_MAX), BeforeValidator(_clean_text)]
ReasonText = Annotated[
    StrictStr, Field(max_length=CRITIQUE_REASON_MAX), BeforeValidator(_clean_text)
]


PriceText = Annotated[
    StrictStr,
    Field(max_length=PRICE_TEXT_MAX),
    BeforeValidator(_decimal_text_only),
    AfterValidator(_price_or_empty),
]
RatioText = Annotated[
    StrictStr,
    Field(max_length=RATIO_TEXT_MAX),
    BeforeValidator(_decimal_text_only),
    AfterValidator(_ratio_or_empty),
]
RefText = Annotated[StrictStr, Field(max_length=REF_MAX)]
SymbolText = Annotated[StrictStr, Field(max_length=SYMBOL_TEXT_MAX)]
PackHashText = Annotated[StrictStr, Field(max_length=PACK_HASH_TEXT_MAX)]
Pct98 = Annotated[StrictInt, Field(ge=1, le=98)]
Pct99 = Annotated[StrictInt, Field(ge=1, le=99)]
Pct100 = Annotated[StrictInt, Field(ge=0, le=PERCENT)]
HoldMinutes = Annotated[StrictInt, Field(ge=MIN_HOLD_MIN, le=MAX_HOLD_MIN)]
DataUsed = Annotated[tuple[RefText, ...], Field(max_length=DATA_USED_MAX)]
ItemList = Annotated[tuple[ItemText, ...], Field(max_length=LIST_MAX)]
ItemListOne = Annotated[tuple[ItemText, ...], Field(min_length=1, max_length=LIST_MAX)]


def price_value(text: str) -> Decimal | None:
    """The Decimal of a validated price or ratio text, or None for ``""`` (not applicable)."""
    return Decimal(text) if text else None


def _price(text: str) -> Decimal:
    """The Decimal of a price text that a check has already found non-empty."""
    return Decimal(text)


def _text_of_number(value: Decimal) -> str:
    return decimal_text(value)


class OutputModel(BaseModel):
    """Base of every answer model: frozen, strict, no unknown field at any depth.

    ``free_text`` names the fields that are free text: ``structured_view`` leaves them out, and
    nothing in a decision may read them. ``appended`` names fields appended after a schema's
    first version with a default: ``structured_view`` leaves such a field out while it holds its
    default, so the view (and every digest of it already recorded) of an answer that does not
    use the appended fields stays byte for byte what it was before the append.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)

    free_text: ClassVar[frozenset[str]] = frozenset()
    appended: ClassVar[frozenset[str]] = frozenset()


# --- shared parts -------------------------------------------------------------------------------


class Triplet(OutputModel):
    """Up, flat and down in integer percents for one horizon; they sum to 100 plus or minus 2."""

    up_pct: Pct98
    flat_pct: Pct98
    down_pct: Pct98

    @model_validator(mode="after")
    def _sums_to_100(self) -> Self:
        total = self.up_pct + self.flat_pct + self.down_pct
        if not PERCENT_SUM_LOW <= total <= PERCENT_SUM_HIGH:
            raise ValueError(
                f"up_pct + flat_pct + down_pct must be {PERCENT_SUM_LOW} to {PERCENT_SUM_HIGH};"
                f" you answered {total}"
            )
        return self

    def probabilities(self) -> tuple[Fraction, Fraction, Fraction]:
        """Up, flat and down renormalised to sum to exactly 1 (exact fractions)."""
        total = self.up_pct + self.flat_pct + self.down_pct
        return (
            Fraction(self.up_pct, total),
            Fraction(self.flat_pct, total),
            Fraction(self.down_pct, total),
        )


class Invalidation(OutputModel):
    """The price at which the thesis is wrong (``""`` if none) and its condition in words."""

    free_text: ClassVar[frozenset[str]] = frozenset({"condition"})

    price: PriceText
    condition: ItemText


class Claim(OutputModel):
    """A claim of an advisor and the pack section it rests on."""

    free_text: ClassVar[frozenset[str]] = frozenset({"claim"})

    ref: RefText
    claim: ItemText


class Factor(OutputModel):
    """A decisive factor of a decision and the pack section it rests on."""

    free_text: ClassVar[frozenset[str]] = frozenset({"why"})

    ref: RefText
    why: ItemText


def _side_fault(
    *, long: bool, entry: Decimal, stop: Decimal, target: Decimal, invalidation: Decimal | None
) -> str | None:
    """Stop, target and invalidation on the correct sides of the entry, or what is wrong."""
    if long and not stop < entry < target:
        return "a LONG plan needs stop < entry < take_profit"
    if not long and not target < entry < stop:
        return "a SHORT plan needs take_profit < entry < stop"
    if invalidation is not None and (invalidation >= entry if long else invalidation <= entry):
        side = "below" if long else "above"
        return f"invalidation.price must be {side} the entry"
    return None


# --- brain.forecast.v1 ------------------------------------------------------------------------


class ForecastPlan(OutputModel):
    """The plan a forecaster would trade for the symbol, or side NONE."""

    side: PlanSide
    order_kind: EntryKind
    entry: PriceText
    stop: PriceText
    take_profit: PriceText
    timeframe: HorizonFrame
    max_hold_min: HoldMinutes
    p_tp_first_pct: Pct99

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        prices = (self.entry, self.stop, self.take_profit)
        if self.side is PlanSide.NONE:
            if self.order_kind is not EntryKind.NONE or any(prices):
                raise ValueError('side NONE has order_kind NONE and entry, stop, take_profit ""')
            return self
        if self.order_kind is EntryKind.NONE or not all(prices):
            raise ValueError("a LONG or SHORT plan has an order_kind and entry, stop, take_profit")
        fault = _side_fault(
            long=self.side is PlanSide.LONG,
            entry=_price(self.entry),
            stop=_price(self.stop),
            target=_price(self.take_profit),
            invalidation=None,
        )
        if fault is not None:
            raise ValueError(
                f"{fault}; you answered stop {self.stop}, entry {self.entry},"
                f" take_profit {self.take_profit}"
            )
        return self


class SymbolForecast(OutputModel):
    """One symbol of a forecast: probabilities for 1h and 4h, a plan, or the brain's ABSTAIN."""

    free_text: ClassVar[frozenset[str]] = frozenset({"rationale"})

    symbol: SymbolText
    status: ForecastStatus
    abstain_reason: AbstainReason
    h1: Triplet
    h4: Triplet
    regime_view: RegimeView
    plan: ForecastPlan
    confidence_pct: Pct100
    rationale: RationaleText
    invalidation: Invalidation
    data_used: DataUsed

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        abstains = self.status is ForecastStatus.ABSTAIN
        if abstains == (self.abstain_reason is AbstainReason.NONE):
            raise ValueError("an ABSTAIN row names its abstain_reason; a FORECAST row has NONE")
        if abstains and self.plan.side is not PlanSide.NONE:
            raise ValueError("an ABSTAIN row has plan side NONE")
        invalid = self.invalidation.price
        if self.plan.side is not PlanSide.NONE and invalid:
            fault = _side_fault(
                long=self.plan.side is PlanSide.LONG,
                entry=_price(self.plan.entry),
                stop=_price(self.plan.stop),
                target=_price(self.plan.take_profit),
                invalidation=_price(invalid),
            )
            if fault is not None:
                raise ValueError(f"{fault}; you answered {invalid}")
        return self


class ForecastV1(OutputModel):
    """``brain.forecast.v1``: one row per symbol of the pack."""

    schema_id: Literal["brain.forecast.v1"]
    pack_hash: PackHashText
    forecasts: Annotated[
        tuple[SymbolForecast, ...], Field(min_length=1, max_length=MAX_FORECAST_ROWS)
    ]

    @model_validator(mode="after")
    def _one_row_per_symbol(self) -> Self:
        names = [row.symbol for row in self.forecasts]
        if len(set(names)) != len(names):
            raise ValueError("each symbol has exactly one row")
        return self


# --- brain.advisor.v1 ---------------------------------------------------------------------------


class Critique(OutputModel):
    """An advisor's verdict on one peer answer it read in round 2 (brain plan task B9).

    ``ref`` is the peer's label in ``peer_answers`` (one of ``AdvisorV1.peer_refs``); ``agree``
    is the structured verdict; ``reason`` is free text, so ``structured_view`` leaves it out.
    """

    free_text: ClassVar[frozenset[str]] = frozenset({"reason"})

    ref: RefText
    agree: StrictBool
    reason: ReasonText


class AdvisorV1(OutputModel):
    """``brain.advisor.v1``: one advisor's view of one candidate symbol.

    Brain plan task B9 APPENDS ``round``, ``peer_refs`` and ``critiques`` (after B2's fields).
    Their defaults are a round-1 answer (round 1, no peer, no critique), so an answer written
    before the append still validates; the portable schema lists them as required, like every
    other property, so a CLI always states them. A round-1 answer names no peer and critiques
    nothing; every critique is of a named peer; peers and critiqued peers are each unique.
    A round-1 answer's ``structured_view`` is therefore exactly its B2 view (``appended``); a
    round-2 answer's view carries the round, the peers and each critique's ``ref`` and ``agree``.
    """

    free_text: ClassVar[frozenset[str]] = frozenset({"thesis"})
    appended: ClassVar[frozenset[str]] = frozenset({"round", "peer_refs", "critiques"})

    schema_id: Literal["brain.advisor.v1"]
    pack_hash: PackHashText
    role: AdvisorRole
    symbol: SymbolText
    stance: Stance
    thesis: ThesisText
    supporting: Annotated[tuple[Claim, ...], Field(max_length=LIST_MAX)]
    contradicting: Annotated[tuple[Claim, ...], Field(max_length=LIST_MAX)]
    invalidation: Invalidation
    target: PriceText
    max_hold_min: HoldMinutes
    p_scenario_pct: Pct99
    objection_level: ObjectionLevel
    scenarios: Annotated[tuple[Scenario, ...], Field(max_length=MAX_SCENARIOS)]
    portfolio_effect: PortfolioEffect
    data_used: DataUsed
    round: Annotated[StrictInt, Field(ge=FIRST_ROUND, le=LAST_ROUND)] = FIRST_ROUND
    peer_refs: Annotated[tuple[RefText, ...], Field(max_length=LIST_MAX)] = ()
    critiques: Annotated[tuple[Critique, ...], Field(max_length=LIST_MAX)] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if len(set(self.scenarios)) != len(self.scenarios):
            raise ValueError("each scenario is named at most once")
        directional = self.stance in {Stance.LONG, Stance.SHORT}
        if directional and not (self.target and self.invalidation.price):
            raise ValueError("a LONG or SHORT stance has a target and an invalidation.price")
        fault = _critique_fault(self)
        if fault is not None:
            raise ValueError(fault)
        return self


# --- brain.decision.v1 --------------------------------------------------------------------------


def _critique_fault(answer: AdvisorV1) -> str | None:
    """What is wrong with the B9 critique fields of ``answer``, or None."""
    critiqued = [critique.ref for critique in answer.critiques]
    return _first_fault(
        (
            (
                answer.round != FIRST_ROUND or not (answer.peer_refs or answer.critiques),
                "a round 1 answer has no peer_refs and no critiques",
            ),
            (len(set(answer.peer_refs)) == len(answer.peer_refs), "each peer_ref is unique"),
            (len(set(critiqued)) == len(critiqued), "each peer is critiqued at most once"),
            (set(critiqued) <= set(answer.peer_refs), "each critique ref is one of peer_refs"),
        )
    )


class Entry(OutputModel):
    """How to enter once the triggers hold: kind, reference price and the accepted price zone."""

    order_kind: EntryKind
    price: PriceText
    price_low: PriceText
    price_high: PriceText
    time_in_force: EntryTimeInForce
    ttl_min: Annotated[StrictInt, Field(ge=0, le=MAX_TTL_MIN)]


class Stop(OutputModel):
    """The protective stop."""

    price: PriceText
    working_type: StopWorking


class TakeProfit(OutputModel):
    """One take-profit and the percent of the position it closes."""

    price: PriceText
    fraction_pct: Annotated[StrictInt, Field(ge=1, le=PERCENT)]


class Horizon(OutputModel):
    """The timeframe of the decision and the longest hold."""

    timeframe: HorizonFrame
    max_hold_min: HoldMinutes


class Sizing(OutputModel):
    """The requested size as a fraction (the Risk Engine sizes; this is a request)."""

    basis: SizingBasis
    value: RatioText


class AdvisorUse(OutputModel):
    """Which advisors the moderator followed, and why it deviated."""

    free_text: ClassVar[frozenset[str]] = frozenset({"deviation_reason"})

    followed_bull: StrictBool
    followed_bear: StrictBool
    followed_risk: StrictBool
    deviation_reason: ItemText


class SelfCritique(OutputModel):
    """The moderator's check of itself (M§16)."""

    free_text: ClassVar[frozenset[str]] = frozenset(
        {"assumptions", "contradicting_evidence", "what_makes_it_wrong", "why"}
    )

    assumptions: ItemListOne
    contradicting_evidence: ItemList
    what_makes_it_wrong: ItemListOne
    overconfident: StrictBool
    reacting_to_recent_losses: StrictBool
    revenge_trade: StrictBool
    better_than_nothing: StrictBool
    why: ItemText


_TRIGGER_NEUTRAL: Final[Mapping[str, object]] = MappingProxyType(
    {
        "direction": CrossDirection.NONE,
        "level": "",
        "price_source": PriceSource.NONE,
        "confirm": CrossConfirm.NONE,
        "timeframe": VolumeFrame.NONE,
        "ratio_min": "",
        "btc_state": BtcState.NONE,
        "funding_min": "",
        "funding_max": "",
        "start_min": 0,
        "end_min": 0,
    }
)
"""The value of every trigger field that the trigger's kind does not use."""
_TRIGGER_FIELDS: Final[Mapping[TriggerKind, frozenset[str]]] = MappingProxyType(
    {
        TriggerKind.PRICE_CROSS: frozenset({"direction", "level", "price_source", "confirm"}),
        TriggerKind.VOLUME_RATIO: frozenset({"timeframe", "ratio_min"}),
        TriggerKind.BTC_STATE: frozenset({"btc_state"}),
        TriggerKind.FUNDING_RANGE: frozenset({"funding_min", "funding_max"}),
        TriggerKind.TIME_WINDOW: frozenset({"start_min", "end_min"}),
    }
)
"""The fields each trigger kind uses; each must be set (``start_min`` may be 0)."""
_MAY_BE_NEUTRAL: Final = frozenset({"start_min"})


class Trigger(OutputModel):
    """One condition of a conditional plan, in the closed vocabulary of AMENDMENT 1.

    Every field is present (a portable schema has no ``oneOf``); the fields the kind does not use
    hold their neutral value (``NONE``, ``""`` or 0). TIME_WINDOW offsets are minutes after the
    pack's ``as_of``.
    """

    kind: TriggerKind
    direction: CrossDirection
    level: PriceText
    price_source: PriceSource
    confirm: CrossConfirm
    timeframe: VolumeFrame
    ratio_min: RatioText
    btc_state: BtcState
    funding_min: RatioText
    funding_max: RatioText
    start_min: Annotated[StrictInt, Field(ge=0, le=MAX_WINDOW_MIN)]
    end_min: Annotated[StrictInt, Field(ge=0, le=MAX_WINDOW_MIN)]

    @model_validator(mode="after")
    def _closed_vocabulary(self) -> Self:
        used = _TRIGGER_FIELDS[self.kind]
        for name, neutral in _TRIGGER_NEUTRAL.items():
            is_neutral = getattr(self, name) == neutral
            if name in used and is_neutral and name not in _MAY_BE_NEUTRAL:
                raise ValueError(f"a {self.kind.value} trigger sets {name}")
            if name not in used and not is_neutral:
                shown = neutral.value if isinstance(neutral, StrEnum) else neutral
                raise ValueError(f"a {self.kind.value} trigger leaves {name} at {_sample(shown)}")
        fault = _trigger_value_fault(self)
        if fault is not None:
            raise ValueError(fault)
        return self


def _trigger_value_fault(trigger: Trigger) -> str | None:
    """The range checks of the kinds that carry numbers."""
    if trigger.kind is TriggerKind.VOLUME_RATIO:
        ratio = _price(trigger.ratio_min)
        if not MIN_VOLUME_RATIO <= ratio <= MAX_VOLUME_RATIO:
            return (
                f"ratio_min must be {MIN_VOLUME_RATIO} to {MAX_VOLUME_RATIO}; you answered {ratio}"
            )
    if trigger.kind is TriggerKind.FUNDING_RANGE:
        low, high = _price(trigger.funding_min), _price(trigger.funding_max)
        if not -MAX_TRIGGER_FUNDING <= low <= high <= MAX_TRIGGER_FUNDING:
            return f"funding_min <= funding_max, both within plus or minus {MAX_TRIGGER_FUNDING}"
    if trigger.kind is TriggerKind.TIME_WINDOW and trigger.start_min >= trigger.end_min:
        return "a TIME_WINDOW needs start_min < end_min"
    return None


class DecisionV1(OutputModel):
    """``brain.decision.v1``: the FINAL decision for one symbol, as a conditional plan.

    ENTER_LONG and ENTER_SHORT describe a plan the fast layer executes WITHOUT waiting for any brain
    (AMENDMENT 1): it is armed for ``valid_for_min`` minutes after the pack's ``as_of``, fires when
    every trigger holds (none means at once), enters inside ``price_low..price_high`` and carries
    its stop and take-profits. NO_TRADE carries no plan at all.
    """

    free_text: ClassVar[frozenset[str]] = frozenset(
        {"thesis", "bull_case", "bear_case", "rationale", "key_risks", "reasons_not_to_trade"}
    )

    schema_id: Literal["brain.decision.v1"]
    pack_hash: PackHashText
    symbol: SymbolText
    action: DecisionAction
    no_trade_reason: NoTradeReason
    entry: Entry
    stop: Stop
    take_profits: Annotated[tuple[TakeProfit, ...], Field(max_length=MAX_TAKE_PROFITS)]
    horizon: Horizon
    probability_pct: Pct99
    h1: Triplet
    h4: Triplet
    confidence_pct: Pct100
    sizing: Sizing
    leverage_request: Annotated[StrictInt, Field(ge=0, le=MAX_LEVERAGE)]
    thesis: ThesisText
    bull_case: RationaleText
    bear_case: RationaleText
    rationale: RationaleText
    invalidation: Invalidation
    key_risks: ItemList
    reasons_not_to_trade: ItemList
    decisive_factors: Annotated[tuple[Factor, ...], Field(max_length=LIST_MAX)]
    advisors: AdvisorUse
    self_critique: SelfCritique
    stated_risk_reward: RatioText
    stated_ev_r: RatioText
    data_used: DataUsed
    triggers: Annotated[tuple[Trigger, ...], Field(max_length=MAX_TRIGGERS)]
    valid_for_min: Annotated[StrictInt, Field(ge=0, le=MAX_VALID_FOR_MIN)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.action is DecisionAction.NO_TRADE:
            fault = _no_trade_fault(self)
        else:
            fault = _entry_fault(self) or _geometry_fault(self) or _numbers_fault(self)
        if fault is not None:
            raise ValueError(fault)
        return self

    @property
    def is_entry(self) -> bool:
        """True for ENTER_LONG and ENTER_SHORT."""
        return self.action is not DecisionAction.NO_TRADE


def _first_fault(checks: Sequence[tuple[bool, str]]) -> str | None:
    """The message of the first check that does not hold, or None."""
    return next((message for holds, message in checks if not holds), None)


class DecisionAuthority(OutputModel):
    """Explicit BR-AUTH statement. A sizing request is never a size-factor default."""

    kind: Literal[AuthorityKind.PLAN]
    symbols: Annotated[tuple[SymbolText, ...], Field(min_length=1, max_length=64)]
    families: Annotated[tuple[ContractFamily, ...], Field(max_length=16)]
    excluded_symbols: Annotated[tuple[SymbolText, ...], Field(max_length=64)]
    exclude_venues: Annotated[tuple[VenueId, ...], Field(max_length=4)]
    sides: Annotated[tuple[AuthoritySide, ...], Field(min_length=1, max_length=2)]
    size_factor: RatioText
    valid_until_utc_ms: Annotated[StrictInt, Field(ge=0, le=9_223_372_036_854)]

    @model_validator(mode="after")
    def _closed_scope(self) -> Self:
        factor = _price(self.size_factor)
        if not 0 < factor <= 1:
            raise ValueError("authority size_factor must lie in (0, 1]")
        for values in (
            self.symbols,
            self.families,
            self.excluded_symbols,
            self.exclude_venues,
            self.sides,
        ):
            if len(values) != len(set(values)):
                raise ValueError("authority scope has duplicate members")
        return self


class DecisionV2(OutputModel):
    """``brain.decision.v2``: the FINAL decision for one symbol, as a conditional plan.

    ENTER_LONG and ENTER_SHORT describe a plan the fast layer executes WITHOUT waiting for any brain
    (AMENDMENT 1): it is armed for ``valid_for_min`` minutes after the pack's ``as_of``, fires when
    every trigger holds (none means at once), enters inside ``price_low..price_high`` and carries
    its stop and take-profits. NO_TRADE carries no plan at all.
    """

    free_text: ClassVar[frozenset[str]] = frozenset(
        {"thesis", "bull_case", "bear_case", "rationale", "key_risks", "reasons_not_to_trade"}
    )

    schema_id: Literal["brain.decision.v2"]
    book: Literal[RiskBook.PAPER, RiskBook.SIMULATION]
    authority: DecisionAuthority | None
    pack_hash: PackHashText
    symbol: SymbolText
    action: DecisionAction
    no_trade_reason: NoTradeReason
    entry: Entry
    stop: Stop
    take_profits: Annotated[tuple[TakeProfit, ...], Field(max_length=MAX_TAKE_PROFITS)]
    horizon: Horizon
    probability_pct: Pct99
    h1: Triplet
    h4: Triplet
    confidence_pct: Pct100
    sizing: Sizing
    leverage_request: Annotated[StrictInt, Field(ge=0, le=MAX_LEVERAGE)]
    thesis: ThesisText
    bull_case: RationaleText
    bear_case: RationaleText
    rationale: RationaleText
    invalidation: Invalidation
    key_risks: ItemList
    reasons_not_to_trade: ItemList
    decisive_factors: Annotated[tuple[Factor, ...], Field(max_length=LIST_MAX)]
    advisors: AdvisorUse
    self_critique: SelfCritique
    stated_risk_reward: RatioText
    stated_ev_r: RatioText
    data_used: DataUsed
    triggers: Annotated[tuple[Trigger, ...], Field(max_length=MAX_TRIGGERS)]
    valid_for_min: Annotated[StrictInt, Field(ge=0, le=MAX_VALID_FOR_MIN)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.action is DecisionAction.NO_TRADE:
            fault = _no_trade_fault(self)
        else:
            fault = _entry_fault(self) or _geometry_fault(self) or _numbers_fault(self)
        if fault is not None:
            raise ValueError(fault)
        _check_order_authority(self)
        return self

    @property
    def is_entry(self) -> bool:
        """True for ENTER_LONG and ENTER_SHORT."""
        return self.action is not DecisionAction.NO_TRADE


def _check_order_authority(answer: DecisionV2) -> None:
    statement = answer.authority
    if answer.action is DecisionAction.NO_TRADE:
        if statement is not None:
            raise ValueError("NO_TRADE carries no order authority")
        return
    side = AuthoritySide.LONG if answer.action is DecisionAction.ENTER_LONG else AuthoritySide.SHORT
    if (
        statement is None
        or statement.symbols != (answer.symbol,)
        or statement.families
        or statement.sides != (side,)
        or answer.symbol in statement.excluded_symbols
    ):
        raise ValueError("PLAN authority must cover exactly the FINAL symbol and side")


def _no_trade_fault(decision: DecisionV1 | DecisionV2) -> str | None:
    entry, stop, sizing = decision.entry, decision.stop, decision.sizing
    return _first_fault(
        (
            (decision.no_trade_reason is not NoTradeReason.NONE, "NO_TRADE names no_trade_reason"),
            (
                entry.order_kind is EntryKind.NONE
                and not (entry.price or entry.price_low or entry.price_high)
                and entry.time_in_force is EntryTimeInForce.NONE
                and entry.ttl_min == 0,
                'NO_TRADE has entry order_kind NONE, prices "", time_in_force NONE, ttl_min 0',
            ),
            (
                not stop.price and stop.working_type is StopWorking.NONE,
                'NO_TRADE has stop price "" and working_type NONE',
            ),
            (not decision.take_profits, "NO_TRADE has no take_profits"),
            (
                sizing.basis is SizingBasis.NONE and not sizing.value,
                'NO_TRADE has sizing basis NONE and value ""',
            ),
            (decision.leverage_request == 0, "NO_TRADE has leverage_request 0"),
            (
                not decision.triggers and decision.valid_for_min == 0,
                "NO_TRADE has no triggers and valid_for_min 0",
            ),
        )
    )


def _entry_fault(decision: DecisionV1 | DecisionV2) -> str | None:
    entry, stop, sizing = decision.entry, decision.stop, decision.sizing
    limit = entry.order_kind is EntryKind.LIMIT
    return _first_fault(
        (
            (decision.no_trade_reason is NoTradeReason.NONE, "an entry has no_trade_reason NONE"),
            (entry.order_kind is not EntryKind.NONE, "an entry has order_kind MARKET or LIMIT"),
            (
                bool(entry.price and entry.price_low and entry.price_high),
                "an entry has price, price_low and price_high",
            ),
            (
                (entry.time_in_force is not EntryTimeInForce.NONE and entry.ttl_min >= 1)
                if limit
                else (entry.time_in_force is EntryTimeInForce.NONE and entry.ttl_min == 0),
                "a LIMIT entry has a time_in_force and ttl_min >= 1; a MARKET one NONE and 0",
            ),
            (
                bool(stop.price) and stop.working_type is not StopWorking.NONE,
                "an entry has a stop price and a working_type",
            ),
            (bool(decision.take_profits), "an entry has 1 to 3 take_profits"),
            (all(item.price for item in decision.take_profits), "every take_profit has a price"),
            (
                sum(item.fraction_pct for item in decision.take_profits) == PERCENT,
                "the take_profits' fraction_pct sum to 100",
            ),
            (
                sizing.basis is not SizingBasis.NONE and bool(sizing.value),
                "an entry has a sizing basis and value",
            ),
            (decision.leverage_request >= 1, "an entry has leverage_request 1 to 20"),
            (decision.valid_for_min >= 1, "an entry has valid_for_min 1 to 240"),
            (bool(decision.invalidation.price), "an entry has an invalidation.price"),
            (
                bool(decision.stated_risk_reward and decision.stated_ev_r),
                "an entry states stated_risk_reward and stated_ev_r",
            ),
        )
    )


def _geometry_fault(decision: DecisionV1 | DecisionV2) -> str | None:
    """Stop, take-profits and invalidation on the correct sides of the whole entry zone."""
    entry = decision.entry
    low, price, high = _price(entry.price_low), _price(entry.price), _price(entry.price_high)
    if not low <= price <= high:
        return "entry needs price_low <= price <= price_high"
    stop, invalid = _price(decision.stop.price), _price(decision.invalidation.price)
    targets = [_price(item.price) for item in decision.take_profits]
    if decision.action is DecisionAction.ENTER_LONG:
        holds = stop < low and high < targets[0] and invalid < price
        ordered = all(first < second for first, second in pairwise(targets))
        rule = (
            "an ENTER_LONG needs stop < price_low, price_high < take_profits, invalidation < price"
        )
    else:
        holds = high < stop and targets[0] < low and price < invalid
        ordered = all(first > second for first, second in pairwise(targets))
        rule = (
            "an ENTER_SHORT needs take_profits < price_low, price_high < stop, price < invalidation"
        )
    if not holds:
        return rule
    if not ordered:
        return "each take_profit lies farther from the entry than the one before"
    return None


def _numbers_fault(decision: DecisionV1 | DecisionV2) -> str | None:
    value = _price(decision.sizing.value)
    windows = [item for item in decision.triggers if item.kind is TriggerKind.TIME_WINDOW]
    return _first_fault(
        (
            (0 < value <= MAX_SIZING_FRACTION, "sizing value is above 0 and at most 1"),
            (_price(decision.stated_risk_reward) >= 0, "stated_risk_reward is not negative"),
            (
                all(item.end_min <= decision.valid_for_min for item in windows),
                "a TIME_WINDOW ends at or before valid_for_min",
            ),
        )
    )


# --- the portable schemas -----------------------------------------------------------------------


def _text(max_length: int) -> dict[str, object]:
    return {"type": "string", "maxLength": max_length}


def _integer(minimum: int, maximum: int) -> dict[str, object]:
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


def _choice(*values: str) -> dict[str, object]:
    return {"type": "string", "enum": list(values)}


def _boolean() -> dict[str, object]:
    return {"type": "boolean"}


def _array(items: dict[str, object], *, max_items: int, min_items: int = 0) -> dict[str, object]:
    schema: dict[str, object] = {"type": "array", "items": items, "maxItems": max_items}
    if min_items:
        schema["minItems"] = min_items
    return schema


def _closed(**properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": dict(properties),
    }


def _root(title: str, description: str, body: dict[str, object]) -> dict[str, object]:
    return {"title": title, "description": description, **body}


def _triplet() -> dict[str, object]:
    return _closed(up_pct=_integer(1, 98), flat_pct=_integer(1, 98), down_pct=_integer(1, 98))


def _invalidation() -> dict[str, object]:
    return _closed(price=_text(32), condition=_text(200))


def _forecast_schema() -> dict[str, object]:
    row = _closed(
        symbol=_text(32),
        status=_choice("FORECAST", "ABSTAIN"),
        abstain_reason=_choice(
            "NONE",
            "INSUFFICIENT_DATA",
            "CONFLICTING_SIGNALS",
            "DATA_QUALITY",
            "SESSION_CLOSED",
            "OTHER",
        ),
        h1=_triplet(),
        h4=_triplet(),
        regime_view=_choice(
            "STRONG_UPTREND",
            "UPTREND",
            "RANGE",
            "BREAKOUT",
            "DOWNTREND",
            "STRONG_DOWNTREND",
            "CHAOTIC",
            "PANIC",
            "UNKNOWN",
        ),
        plan=_closed(
            side=_choice("LONG", "SHORT", "NONE"),
            order_kind=_choice("MARKET", "LIMIT", "NONE"),
            entry=_text(32),
            stop=_text(32),
            take_profit=_text(32),
            timeframe=_choice("15m", "1h", "4h"),
            max_hold_min=_integer(15, 1440),
            p_tp_first_pct=_integer(1, 99),
        ),
        confidence_pct=_integer(0, 100),
        rationale=_text(1000),
        invalidation=_invalidation(),
        data_used=_array(_text(40), max_items=12),
    )
    return _root(
        "brain.forecast.v1",
        "FORECASTER output: one row per symbol of the evidence pack. Probabilities are integer"
        " percents (each triplet sums to 100); prices are decimal strings; an empty string means"
        " not applicable; data_used cites section ids of the pack.",
        _closed(
            schema_id=_choice("brain.forecast.v1"),
            pack_hash=_text(19),
            forecasts=_array(row, max_items=8, min_items=1),
        ),
    )


def _advisor_schema() -> dict[str, object]:
    claim = _closed(ref=_text(40), claim=_text(200))
    return _root(
        "brain.advisor.v1",
        "BULL, BEAR, RISK or PORTFOLIO view of ONE candidate symbol. p_scenario_pct is scored:"
        " BULL and BEAR give P(target before invalidation within max_hold), RISK gives P(the"
        " candidate's stop before its first take-profit). Prices are decimal strings.",
        _closed(
            schema_id=_choice("brain.advisor.v1"),
            pack_hash=_text(19),
            role=_choice("BULL", "BEAR", "RISK", "PORTFOLIO"),
            symbol=_text(32),
            stance=_choice("LONG", "SHORT", "HOLD", "NO_TRADE", "ABSTAIN"),
            thesis=_text(2000),
            supporting=_array(claim, max_items=8),
            contradicting=_array(claim, max_items=8),
            invalidation=_invalidation(),
            target=_text(32),
            max_hold_min=_integer(15, 1440),
            p_scenario_pct=_integer(1, 99),
            objection_level=_choice("NONE", "MINOR", "MATERIAL", "BLOCKING"),
            scenarios=_array(
                _choice(
                    "VOL_EXPANSION",
                    "LIQUIDITY_VANISH",
                    "GAP_THROUGH_STOP",
                    "CORRELATION_SPIKE",
                    "NEWS_SHOCK",
                    "FUNDING_FLIP",
                    "SESSION_GAP",
                ),
                max_items=7,
            ),
            portfolio_effect=_choice(
                "NOT_APPLICABLE", "REDUCES", "NEUTRAL", "ADDS", "CONCENTRATES"
            ),
            data_used=_array(_text(40), max_items=12),
            round=_integer(1, 2),
            peer_refs=_array(_text(40), max_items=8),
            critiques=_array(
                _closed(ref=_text(40), agree=_boolean(), reason=_text(300)), max_items=8
            ),
        ),
    )


def _trigger_schema() -> dict[str, object]:
    return _closed(
        kind=_choice("PRICE_CROSS", "VOLUME_RATIO", "BTC_STATE", "FUNDING_RANGE", "TIME_WINDOW"),
        direction=_choice("ABOVE", "BELOW", "NONE"),
        level=_text(32),
        price_source=_choice("LAST", "MARK", "NONE"),
        confirm=_choice("TOUCH", "CLOSE_1M", "CLOSE_5M", "CLOSE_15M", "NONE"),
        timeframe=_choice("1m", "5m", "15m", "1h", "NONE"),
        ratio_min=_text(16),
        btc_state=_choice("CALM", "NO_SHOCK", "SHOCK_UP", "SHOCK_DOWN", "NONE"),
        funding_min=_text(16),
        funding_max=_text(16),
        start_min=_integer(0, 1440),
        end_min=_integer(0, 1440),
    )


def _decision_schema() -> dict[str, object]:
    items = _array(_text(200), max_items=8)
    return _root(
        "brain.decision.v1",
        "FINAL decision for ONE symbol, as a conditional plan: when every trigger holds (none"
        " means at once) within valid_for_min minutes of the pack, enter inside"
        " price_low..price_high with the stop and take-profits. NO_TRADE carries no plan. Prices"
        " and ratios are decimal strings; an empty string means not applicable.",
        _closed(
            schema_id=_choice("brain.decision.v1"),
            pack_hash=_text(19),
            symbol=_text(32),
            action=_choice("ENTER_LONG", "ENTER_SHORT", "NO_TRADE"),
            no_trade_reason=_choice(
                "NONE",
                "NO_EDGE",
                "RISK_OBJECTION",
                "DATA_QUALITY",
                "ADVISOR_CONFLICT",
                "BETTER_TO_WAIT",
                "SESSION",
                "OTHER",
            ),
            entry=_closed(
                order_kind=_choice("MARKET", "LIMIT", "NONE"),
                price=_text(32),
                price_low=_text(32),
                price_high=_text(32),
                time_in_force=_choice("GTC", "IOC", "FOK", "GTX", "NONE"),
                ttl_min=_integer(0, 240),
            ),
            stop=_closed(
                price=_text(32), working_type=_choice("MARK_PRICE", "CONTRACT_PRICE", "NONE")
            ),
            take_profits=_array(
                _closed(price=_text(32), fraction_pct=_integer(1, 100)), max_items=3
            ),
            horizon=_closed(timeframe=_choice("15m", "1h", "4h"), max_hold_min=_integer(15, 1440)),
            probability_pct=_integer(1, 99),
            h1=_triplet(),
            h4=_triplet(),
            confidence_pct=_integer(0, 100),
            sizing=_closed(
                basis=_choice("RISK_FRACTION", "NOTIONAL_FRACTION", "NONE"), value=_text(16)
            ),
            leverage_request=_integer(0, 20),
            thesis=_text(2000),
            bull_case=_text(1000),
            bear_case=_text(1000),
            rationale=_text(1000),
            invalidation=_invalidation(),
            key_risks=items,
            reasons_not_to_trade=items,
            decisive_factors=_array(_closed(ref=_text(40), why=_text(200)), max_items=8),
            advisors=_closed(
                followed_bull=_boolean(),
                followed_bear=_boolean(),
                followed_risk=_boolean(),
                deviation_reason=_text(200),
            ),
            self_critique=_closed(
                assumptions=_array(_text(200), max_items=8, min_items=1),
                contradicting_evidence=items,
                what_makes_it_wrong=_array(_text(200), max_items=8, min_items=1),
                overconfident=_boolean(),
                reacting_to_recent_losses=_boolean(),
                revenge_trade=_boolean(),
                better_than_nothing=_boolean(),
                why=_text(200),
            ),
            stated_risk_reward=_text(16),
            stated_ev_r=_text(16),
            data_used=_array(_text(40), max_items=12),
            triggers=_array(_trigger_schema(), max_items=4),
            valid_for_min=_integer(0, 240),
        ),
    )


def _order_decision_schema() -> dict[str, object]:
    schema = _decision_schema()
    # This is a fresh V1-shaped DATA tree, not a retained/modified V1 schema.
    schema["title"] = "brain.decision.v2"
    properties = schema["properties"]
    if not isinstance(properties, dict):
        raise TypeError("decision schema properties required")
    properties["schema_id"] = _choice("brain.decision.v2")
    properties["book"] = _choice("PAPER", "SIMULATION")
    properties["authority"] = {
        "anyOf": [
            {"type": "null"},
            _closed(
                kind=_choice("PLAN"),
                symbols=_array(_text(32), max_items=64, min_items=1),
                families=_array(_choice(*(item.value for item in ContractFamily)), max_items=16),
                excluded_symbols=_array(_text(32), max_items=64),
                exclude_venues=_array(_choice(*(item.value for item in VenueId)), max_items=4),
                sides=_array(_choice("LONG", "SHORT"), max_items=2, min_items=1),
                size_factor=_text(16),
                valid_until_utc_ms=_integer(0, 9_223_372_036_854),
            ),
        ]
    }
    required = schema["required"]
    if not isinstance(required, list):
        raise TypeError("decision schema required fields required")
    required.extend(("book", "authority"))
    return schema


def _frozen(value: object) -> object:
    """``value`` with every dict as a read-only mapping and every list as a tuple."""
    if isinstance(value, dict):
        return MappingProxyType({key: _frozen(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_frozen(item) for item in value)
    return value


def _frozen_schema(build: Callable[[], dict[str, object]]) -> Mapping[str, object]:
    schema = _frozen(build())
    if not isinstance(schema, Mapping):
        raise TypeError("a schema is an object")
    return schema


def _management_review_schema() -> dict[str, object]:
    schema: dict[str, object] = json.loads(review_schema_bytes("review.v2"))
    return schema


PORTABLE_SCHEMAS: Final[Mapping[OutputSchemaId, Mapping[str, object]]] = MappingProxyType(
    {
        OutputSchemaId.FORECAST: _frozen_schema(_forecast_schema),
        OutputSchemaId.ADVISOR: _frozen_schema(_advisor_schema),
        OutputSchemaId.DECISION: _frozen_schema(_decision_schema),
        OutputSchemaId.ORDER_DECISION: _frozen_schema(_order_decision_schema),
        OutputSchemaId.MANAGEMENT_REVIEW: _frozen_schema(_management_review_schema),
    }
)
"""The hand-written portable schemas (read-only), one per output schema id."""


def schema_bytes(schema_id: str) -> bytes:
    """The canonical JSON bytes of a portable schema: what a runner writes for a CLI.

    Raises:
        ValueError: ``schema_id`` is not an output schema id.
    """
    if schema_id == "arming.v1":
        from trader_domain.brain_arming_scope import arming_schema_bytes  # noqa: PLC0415

        return arming_schema_bytes()
    if schema_id == OutputSchemaId.MANAGEMENT_REVIEW:
        return review_schema_bytes(schema_id)
    return canonical_bytes(PORTABLE_SCHEMAS[OutputSchemaId(schema_id)])


# --- parsing ------------------------------------------------------------------------------------

type OutputAnswer = ForecastV1 | AdvisorV1 | DecisionV1 | DecisionV2 | ReviewV2

_MODELS: Final[
    Mapping[
        OutputSchemaId, type[ForecastV1] | type[AdvisorV1] | type[DecisionV1] | type[DecisionV2]
    ]
] = MappingProxyType(
    {
        OutputSchemaId.FORECAST: ForecastV1,
        OutputSchemaId.ADVISOR: AdvisorV1,
        OutputSchemaId.DECISION: DecisionV1,
        OutputSchemaId.ORDER_DECISION: DecisionV2,
    }
)
_ROLES: Final[Mapping[OutputSchemaId, frozenset[Role]]] = MappingProxyType(
    {
        OutputSchemaId.FORECAST: frozenset({Role.FORECASTER, Role.SCREENER}),
        OutputSchemaId.ADVISOR: frozenset({Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO}),
        OutputSchemaId.DECISION: frozenset({Role.FINAL}),
        OutputSchemaId.ORDER_DECISION: frozenset({Role.FINAL}),
        OutputSchemaId.MANAGEMENT_REVIEW: frozenset({Role.FINAL}),
    }
)
"""The roles that answer in each schema."""


@dataclass(frozen=True, slots=True)
class GroundingPolicy:
    """The tolerances of the grounding check (``ai.grounding.max_entry_deviation``, section 5.4).

    Raises:
        ValueError: the deviation is not a Decimal in 0.001..0.2.
    """

    max_entry_deviation: Decimal = DEFAULT_MAX_ENTRY_DEVIATION

    def __post_init__(self) -> None:
        value: object = self.max_entry_deviation
        if (
            not isinstance(value, Decimal)
            or not value.is_finite()
            or not MIN_MAX_ENTRY_DEVIATION <= value <= MAX_MAX_ENTRY_DEVIATION
        ):
            raise ValueError("max_entry_deviation is a Decimal from 0.001 to 0.2")


DEFAULT_GROUNDING: Final = GroundingPolicy()


@dataclass(frozen=True, slots=True)
class Parsed:
    """An answer that passed every check."""

    schema_id: OutputSchemaId
    answer: OutputAnswer


@dataclass(frozen=True, slots=True)
class Abstain:
    """No usable answer: the reason (INVALID, AMBIGUOUS, UNGROUNDED or OUTPUT_TOO_LARGE) and the
    exact validator message (printable ASCII, at most ``MAX_MESSAGE_CHARS``)."""

    reason: BrainReason
    message: str


class _StrictJsonError(ValueError):
    """JSON that is valid for Python's parser but not strict enough for an answer."""


def _refuse_constant(text: str) -> object:
    raise _StrictJsonError(f"{text} is refused")


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _StrictJsonError("a key occurs twice in one object")
    return result


def _ascii(text: str, limit: int) -> str:
    """``text`` as printable ASCII (other characters as ``?``), cut to ``limit`` with ``...``."""
    plain = "".join(
        char if _PRINTABLE_LOW <= ord(char) <= _PRINTABLE_HIGH else "?" for char in text
    )
    if len(plain) <= limit:
        return plain
    return plain[: limit - len(_ELLIPSIS)] + _ELLIPSIS


def _sample(value: object) -> str:
    """A short, printable quote of an answered value for a message."""
    try:
        text = json.dumps(value, ensure_ascii=True, default=str)
    except (TypeError, ValueError):
        text = "a value"
    return _ascii(text, SAMPLE_CHARS)


def _abstain(reason: BrainReason, message: str) -> Abstain:
    return Abstain(reason, _ascii(message, MAX_MESSAGE_CHARS))


def _location(loc: Sequence[int | str]) -> str:
    where = ""
    for part in loc:
        where += f"[{part}]" if isinstance(part, int) else (f".{part}" if where else part)
    return where or "answer"


_SCALARS: Final = (str, int, float, bool, Decimal, type(None))


def _message(error: ValidationError) -> str:
    """The first problem, as the brain will read it in its repair call and its self-review."""
    first = error.errors(include_url=False)[0]
    text = str(first["msg"]).removeprefix(_VALUE_ERROR_PREFIX)
    answered = first.get("input")
    if first["type"] != "value_error" and isinstance(answered, _SCALARS):
        text += f"; you answered {_sample(answered)}"
    more = error.error_count() - 1
    if more:
        text += f" (and {more} more)"
    return f"{_location(first['loc'])}: {text}"


def _decoded(raw: bytes) -> str | Abstain:
    """Bytes as UTF-8 text, or why they are refused (a byte order mark, too large, not UTF-8)."""
    if raw.startswith(_BYTE_ORDER_MARKS):
        return _abstain(BrainReason.INVALID_OUTPUT, "a byte order mark is refused")
    if len(raw) > MAX_OUTPUT_BYTES:
        return _too_large(len(raw))
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return _abstain(BrainReason.INVALID_OUTPUT, "the answer is not UTF-8")


def _sized(raw: str) -> str | Abstain:
    """Text whose UTF-8 form fits the cap, or why not."""
    try:
        size = len(raw.encode("utf-8"))
    except UnicodeEncodeError:
        return _abstain(BrainReason.INVALID_OUTPUT, "the answer is not Unicode text")
    return _too_large(size) if size > MAX_OUTPUT_BYTES else raw


def _text_of(raw: str | bytes) -> str | Abstain:
    """The answer as text, or why it is refused."""
    if isinstance(raw, bytes):
        text = _decoded(raw)
    elif isinstance(raw, str):
        text = _sized(raw)
    else:
        raise TypeError("an answer is text or bytes")
    if isinstance(text, Abstain):
        return text
    if text.startswith(_BOM):
        return _abstain(BrainReason.INVALID_OUTPUT, "a byte order mark is refused")
    if _NUL in text:
        return _abstain(BrainReason.INVALID_OUTPUT, "a NUL character is refused (no UTF-16)")
    return text


def _too_large(size: int) -> Abstain:
    return _abstain(
        BrainReason.OUTPUT_TOO_LARGE, f"the answer is {size} bytes; at most {MAX_OUTPUT_BYTES}"
    )


def _unfenced(body: str) -> str | None:
    """The text inside exactly one ```json fence that is the whole answer, or None."""
    lines = body.split("\n")
    if len(lines) < _FENCED_MIN_LINES or lines[0].rstrip() != _JSON_FENCE or lines[-1] != _FENCE:
        return None
    inner = "\n".join(lines[1:-1]).strip()
    return None if _FENCE in inner else inner


def _extracted(text: str, mode: SchemaMode) -> str | Abstain:
    """The JSON text of the answer: the whole trimmed text, or the inside of one json fence."""
    body = text.strip()
    if mode is SchemaMode.EXTRACT and body.startswith(_FENCE):
        inner = _unfenced(body)
        if inner is None:
            return _abstain(
                BrainReason.AMBIGUOUS_OUTPUT,
                "a fenced answer is exactly one ```json fence holding one JSON object",
            )
        body = inner
    if not body.startswith("{"):
        if mode is SchemaMode.EXTRACT:
            return _abstain(
                BrainReason.AMBIGUOUS_OUTPUT,
                "the answer is one JSON object, alone or in one ```json fence, without prose",
            )
        return _abstain(BrainReason.INVALID_OUTPUT, "the answer is one JSON object")
    return body


def _strict_json(body: str) -> str | Abstain:
    """``body`` cut to its one JSON object, if it is strict JSON; else why not."""
    if nesting_depth(body) > MAX_OUTPUT_NESTING:
        return _abstain(
            BrainReason.INVALID_OUTPUT, f"the answer is nested deeper than {MAX_OUTPUT_NESTING}"
        )
    decoder = json.JSONDecoder(
        parse_float=Decimal, parse_constant=_refuse_constant, object_pairs_hook=_unique_pairs
    )
    try:
        value, end = decoder.raw_decode(body)
    except _StrictJsonError as exc:
        return _abstain(BrainReason.INVALID_OUTPUT, f"the answer is not strict JSON: {exc}")
    except (ValueError, ArithmeticError, RecursionError) as exc:
        return _abstain(BrainReason.INVALID_OUTPUT, f"the answer is not JSON: {exc}")
    if body[end:].strip():
        return _abstain(
            BrainReason.AMBIGUOUS_OUTPUT, "text follows the JSON object; send one object only"
        )
    if not isinstance(value, dict):
        return _abstain(BrainReason.INVALID_OUTPUT, "the answer is one JSON object")
    return body[:end]


def _checked_call(
    schema_id: str,
    request: BrainCallRequest | WorkCallRequestV2,
    pack: EvidencePack,
    symbol: str | None,
) -> OutputSchemaId:
    """The schema of a call whose request, pack and symbol belong together (else the caller erred).

    Raises:
        ValueError: the schema id is unknown, or the request names another schema, another pack,
            a PROBE call or a role that does not answer in this schema, or ``symbol`` is not in
            the pack (or is given for a forecast).
    """
    try:
        target = OutputSchemaId(schema_id)
    except ValueError:
        raise ValueError("not an output schema id") from None
    if target is OutputSchemaId.MANAGEMENT_REVIEW:
        raise ValueError("management requires its original management context")
    if request.output_schema_id != target.value:
        raise ValueError("the request names another output schema")
    if request.purpose is not CallPurpose.DECISION:
        raise ValueError("a PROBE call has no evidence pack to check against")
    if request.pack_sha256 != pack.content_sha256() or request.pack_ref != pack.pack_ref:
        raise ValueError("the request names another evidence pack")
    if request.role not in _ROLES[target]:
        raise ValueError(f"role {request.role.value} does not answer in {target.value}")
    if symbol is not None and (target is OutputSchemaId.FORECAST or pack.facts_of(symbol) is None):
        raise ValueError("symbol names one symbol of the pack, for an advisor or a decision")
    return target


def parse_output(
    raw: str | bytes,
    schema_id: str,
    request: BrainCallRequest | WorkCallRequestV2,
    pack: EvidencePack,
    *,
    mode: SchemaMode = SchemaMode.NATIVE,
    symbol: str | None = None,
    policy: GroundingPolicy = DEFAULT_GROUNDING,
) -> Parsed | Abstain:
    """Check one answer against its schema, its request and its evidence pack.

    ``symbol`` is the candidate of an advisor or decision call (its answer must name it); without
    it any symbol of the pack is accepted. Never raises for any ``raw``.

    Raises:
        ValueError: the caller's request, pack and symbol do not belong together.
        TypeError: ``raw`` is neither text nor bytes.
    """
    target = _checked_call(schema_id, request, pack, symbol)
    text = _text_of(raw)
    if isinstance(text, Abstain):
        return text
    body = _extracted(text, mode)
    if isinstance(body, Abstain):
        return body
    exact = _strict_json(body)
    if isinstance(exact, Abstain):
        return exact
    try:
        answer = _MODELS[target].model_validate_json(exact)
    except ValidationError as exc:
        return _abstain(BrainReason.INVALID_OUTPUT, _message(exc))
    except ArithmeticError:
        # Defence in depth (review BR-MUT-01): decimal.InvalidOperation is not a ValueError, so
        # pydantic lets it out of a check; a number no check can compute on is still an ABSTAIN.
        return _abstain(BrainReason.INVALID_OUTPUT, "a number of the answer could not be checked")
    fault = _grounding_fault(answer, request, pack, symbol, policy)
    return Parsed(target, answer) if fault is None else fault


# --- grounding ----------------------------------------------------------------------------------


def _grounding_fault(
    answer: ForecastV1 | AdvisorV1 | DecisionV1 | DecisionV2,
    request: BrainCallRequest | WorkCallRequestV2,
    pack: EvidencePack,
    symbol: str | None,
    policy: GroundingPolicy,
) -> Abstain | None:
    if answer.pack_hash != request.pack_ref:
        return _abstain(
            BrainReason.UNGROUNDED_OUTPUT,
            f"pack_hash must be {request.pack_ref}; you answered {_sample(answer.pack_hash)}",
        )
    if isinstance(answer, ForecastV1):
        return _forecast_fault(answer, pack, policy)
    if isinstance(answer, AdvisorV1):
        return _advisor_fault(answer, request, pack, symbol)
    if isinstance(answer, DecisionV2) and answer.authority is not None:
        expected = pack.as_of_exch_ms + answer.valid_for_min * 60_000
        if answer.authority.valid_until_utc_ms != expected:
            return _abstain(
                BrainReason.UNGROUNDED_OUTPUT, "authority expiry differs from pack plan"
            )
    return _decision_fault(answer, pack, symbol, policy)


def _refs_fault(refs: Sequence[str], pack: EvidencePack, where: str) -> Abstain | None:
    sections = frozenset(pack.sections)
    unknown = next((ref for ref in refs if ref not in sections), None)
    if unknown is None:
        return None
    return _abstain(
        BrainReason.UNGROUNDED_OUTPUT,
        f"{where}: {_sample(unknown)} is not a section id of the pack",
    )


def _price_fault(value: Decimal, facts: SymbolFacts, policy: GroundingPolicy, where: str) -> str:
    """Why an entry price or trigger level is not grounded in the mark, or ``""``."""
    mark = facts.mark
    low, high = mark.band_low, mark.band_high
    if low is not None and high is not None and not low <= value <= high:
        return (
            f"{where} {_text_of_number(value)} is outside the PERCENT_PRICE band"
            f" {_text_of_number(low)}..{_text_of_number(high)}"
        )
    allowed = _EXACT.multiply(policy.max_entry_deviation, mark.mark)
    if abs(_EXACT.subtract(value, mark.mark)) > allowed:
        return (
            f"{where} {_text_of_number(value)} is more than {policy.max_entry_deviation} of the"
            f" mark {_text_of_number(mark.mark)} away"
        )
    return ""


def _prices_fault(
    prices: Sequence[tuple[str, str]], facts: SymbolFacts, policy: GroundingPolicy
) -> Abstain | None:
    for where, text in prices:
        fault = _price_fault(_price(text), facts, policy, where)
        if fault:
            return _abstain(BrainReason.UNGROUNDED_OUTPUT, fault)
    return None


def _forecast_fault(
    answer: ForecastV1, pack: EvidencePack, policy: GroundingPolicy
) -> Abstain | None:
    answered = {row.symbol for row in answer.forecasts}
    expected = set(pack.symbol_names())
    if answered != expected:
        missing, extra = sorted(expected - answered), sorted(answered - expected)
        return _abstain(
            BrainReason.UNGROUNDED_OUTPUT,
            "forecasts cover exactly the pack's symbols;"
            f" missing {_sample(missing)}, not in the pack {_sample(extra)}",
        )
    for index, row in enumerate(answer.forecasts):
        where = f"forecasts[{index}]"
        fault = _refs_fault(row.data_used, pack, f"{where}.data_used")
        facts = pack.facts_of(row.symbol)
        if fault is None and facts is not None and row.plan.side is not PlanSide.NONE:
            fault = _prices_fault(((f"{where}.plan.entry", row.plan.entry),), facts, policy)
        if fault is not None:
            return fault
    return None


def _subject_fault(answered: str, pack: EvidencePack, symbol: str | None) -> Abstain | None:
    if (symbol is not None and answered != symbol) or pack.facts_of(answered) is None:
        expected = symbol if symbol is not None else "a symbol of the pack"
        return _abstain(
            BrainReason.UNGROUNDED_OUTPUT,
            f"symbol must be {expected}; you answered {_sample(answered)}",
        )
    return None


def _advisor_fault(
    answer: AdvisorV1,
    request: BrainCallRequest | WorkCallRequestV2,
    pack: EvidencePack,
    symbol: str | None,
) -> Abstain | None:
    if answer.role.value != request.role.value:
        return _abstain(
            BrainReason.INVALID_OUTPUT,
            f"role must be {request.role.value}; you answered {answer.role.value}",
        )
    fault = _subject_fault(answer.symbol, pack, symbol)
    refs = [*answer.data_used, *(claim.ref for claim in answer.supporting)]
    refs += [claim.ref for claim in answer.contradicting]
    fault = fault or _refs_fault(refs, pack, "data_used and refs")
    facts = pack.facts_of(answer.symbol)
    if fault is not None or facts is None or answer.stance not in {Stance.LONG, Stance.SHORT}:
        return fault
    mark = facts.mark.mark
    target, invalid = _price(answer.target), _price(answer.invalidation.price)
    holds = invalid < mark < target if answer.stance is Stance.LONG else target < mark < invalid
    if holds:
        return None
    order = (
        "invalidation < mark < target"
        if answer.stance is Stance.LONG
        else ("target < mark < invalidation")
    )
    return _abstain(
        BrainReason.INVALID_OUTPUT,
        f"a {answer.stance.value} stance needs {order} (mark {_text_of_number(mark)});"
        f" you answered target {answer.target}, invalidation {answer.invalidation.price}",
    )


def _decision_fault(
    answer: DecisionV1 | DecisionV2, pack: EvidencePack, symbol: str | None, policy: GroundingPolicy
) -> Abstain | None:
    fault = _subject_fault(answer.symbol, pack, symbol)
    refs = [*answer.data_used, *(factor.ref for factor in answer.decisive_factors)]
    fault = fault or _refs_fault(refs, pack, "data_used and decisive_factors")
    facts = pack.facts_of(answer.symbol)
    if fault is not None or facts is None or not answer.is_entry:
        return fault
    entry = answer.entry
    prices = [
        ("entry.price_low", entry.price_low),
        ("entry.price", entry.price),
        ("entry.price_high", entry.price_high),
    ]
    prices += [
        (f"triggers[{index}].level", trigger.level)
        for index, trigger in enumerate(answer.triggers)
        if trigger.kind is TriggerKind.PRICE_CROSS
    ]
    return _prices_fault(prices, facts, policy)


# --- the answer without its free text -----------------------------------------------------------


def _structured(value: object) -> object:
    if isinstance(value, OutputModel):
        return structured_view(value)
    if isinstance(value, tuple):
        return [_structured(item) for item in value]
    if isinstance(value, StrEnum):
        return value.value
    return value


def structured_view(model: OutputModel) -> dict[str, object]:
    """The answer without any free-text field: every number, enumeration, price and cited id.

    This is all a decision, a pool or a score may read (brain plan task B2: free text never
    changes a decision; property (g) of task B4).
    """
    kind = type(model)
    return {
        name: _structured(getattr(model, name))
        for name, field in kind.model_fields.items()
        if name not in kind.free_text
        and not (name in kind.appended and getattr(model, name) == field.default)
    }


def _recorded_management_output(exact: str) -> Parsed | Abstain:
    review = review_v2_of_bytes(exact.encode("utf-8"))
    if isinstance(review, ReviewRefusal):
        return _abstain(BrainReason.INVALID_OUTPUT, "recorded management answer is invalid")
    return Parsed(OutputSchemaId.MANAGEMENT_REVIEW, review)


def parse_recorded_output(raw: str, schema_id: str, *, mode: SchemaMode) -> Parsed | Abstain:
    """Decode accepted journal answer DATA; alone this grants no registration or authority."""
    target = OutputSchemaId(schema_id)
    text = _text_of(raw)
    if isinstance(text, Abstain):
        return text
    body = _extracted(text, mode)
    if isinstance(body, Abstain):
        return body
    exact = _strict_json(body)
    if isinstance(exact, Abstain):
        return exact
    if target is OutputSchemaId.MANAGEMENT_REVIEW:
        return _recorded_management_output(exact)
    try:
        answer = _MODELS[target].model_validate_json(exact)
    except (ValidationError, ArithmeticError):
        return _abstain(BrainReason.INVALID_OUTPUT, "recorded answer is invalid")
    return Parsed(target, answer)
