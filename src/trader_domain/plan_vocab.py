"""The trigger vocabulary TV v1: the 34 predicate kinds, the flat predicate record, the
conditional plan, its validator and its id (L0).

"In which words may a plan say WHEN to act, and which plan is well formed?" One module answers
for the brains' conditional plans (brain task B2), the code rules (task OP12) and the evaluator
(``plan_eval``), so the three can never drift apart (plan K21; hand-off HB-01).

* A ``Predicate`` is one flat, strict record ``{kind, symbol, source, tf, window_s, op, value,
  unit, ref}``: every field is present and an unused one holds ``NONE`` or 0, so the record fits
  the brains' portable schema (no ``oneOf``, ``anyOf``, ``$ref`` or ``pattern``). ``value`` is a
  decimal STRING in a record; a JSON number is refused (Phase 4 D-26).
* ``KIND_RULES`` pins, per kind, its code (P1..S12), group, data grade, the operators and units it
  takes, which of source, timeframe, window and ref it uses, where it may stand and its technical
  bounds. The 34 kinds are pinned and append-only.
* A ``PlanSpec`` holds an ARM (an ALL of at most 3), a TRIGGER (an ALL of at most 6 terms with at
  most one ANY group of at most 3, the group counting as one term) and an INVALIDATION (an ANY of
  at most 4). ``validate_plan`` returns every fault as a value: NOT only on S1, S3 and S9; every
  TRIGGER holds a DATA price predicate (P1, P3, P4 or S5) in its ALL part; SAMPLE and ESTIMATE
  kinds are never the only market condition (every DATA price predicate, S5 included, and every
  SAMPLE or ESTIMATE kind, S11 included, is one whatever its group);
  SURGE_ALARM stands in ARM only; ``max_entries`` is 1; a brain plan lives 60..14,400 s and a
  code-rule instance at most an arming's longest validity (K39); a code rule is authorized by an
  ARMING and a brain plan by its own PLAN decision (P10 amendment 1: nothing trades without the
  brains). The G4 fire margin is the configured key ``plans.fire_margin_ms``, never a plan field.
* A ``ref`` names a token of its kind's closed state enum (``KindRule.refs``): S1 SHOCK_UP or
  SHOCK_DOWN (task OP7), S3 the regime groups of K13, C6 the Phase 3 session types without
  UNKNOWN, S5 UP or DOWN (PLAN amendment LR-2). S4, S6 and S8 need a ref but no task has pinned
  their enums yet, so every ref of them is refused (``REF_NOT_FOR_KIND``): a misspelled or
  invented token would otherwise never match, and a NOT or an INVALIDATION holding it would fail
  open. S5 DONCHIAN_BREAK needs its ref and a timeframe (``REF_REQUIRED`` and
  ``FRAME_REQUIRED`` without them); it is admitted with both since the function that defines
  its tokens, ``scan_features.donchian_break``, landed with task OP7-C. Its third token, INSIDE,
  is never a ref (the evaluator reads it as FALSE for both refs, LR-10 item 2 (d)).
* ``plan_spec_of`` and ``predicate_of`` read a record (the decoded strict JSON) and refuse an
  unknown field: free text has nowhere to go (T-SEQ-11). ``plan_id_of`` is ``pln_`` plus 26
  Crockford characters of the SHA-256 of the canonical record (``canonical_json.content_id``).
* ``grounding_faults`` checks a price level against its symbol: on the tick, inside the
  PERCENT_PRICE band and within ``ai.grounding.max_entry_deviation`` of the mark.
* ``migrate_b2_triggers`` reads the plan form that brain task B2 landed first
  (``brain_outputs.Trigger``: PRICE_CROSS, VOLUME_RATIO, BTC_STATE, FUNDING_RANGE, TIME_WINDOW)
  into TV v1 predicates, so the B2 form is migrated here and never forked (HB-01). TIME_WINDOW is
  not a predicate kind of TV v1: it narrows the plan's activation instead. VOLUME_RATIO becomes
  V1 over one bar of its timeframe: one meaning of the word, the median quote volume of the 60
  closed bars before the window (PLAN amendment LR-1).

Readings taken where the plan text is silent (the lead confirms; each is pinned by a test):

* R-8 NOT is ``op IS`` with value ``"0"``. C5 EVENT_WINDOW also takes ``"0"`` ("outside every
  event window"), as the trigger oracle does: it is a clock condition, not the negation of a
  state.
* S9 CHANGE_ALARM is "gate only": its positive form stands in INVALIDATION only, its NOT form
  anywhere. S11 LIQ_CLUSTER_DIST is "context and invalidation only": ARM and INVALIDATION.
* V6 LIQ_FLOW is a SAMPLE, so its fact is a LOWER BOUND of the true flow (PLAN amendment LR-10
  item 5): it takes GE only (LE could never be TRUE: ``OP_NOT_FOR_KIND``) and stands in ARM and
  TRIGGER only (``KIND_NOT_IN_BLOCK`` in an INVALIDATION: GE would suspend the plan whenever the
  sample is below the level, and LE would never kill).
* S1 BTC_SHOCK names its direction in ``ref`` (SHOCK_UP or SHOCK_DOWN, the BTC state of task
  OP7); a ref-less S1 would be ambiguous.
* A kind's unused fields must hold ``NONE`` or 0 (the portable-schema rule of B2); state and
  input-fact kinds that are computed per timeframe may name ``tf``, and flow facts measured over a
  window may name ``window_s``: the evaluator reads the fact published at exactly those
  coordinates.
* P1's closed-bar confirm (``tf`` on PRICE_CROSS) needs the filter ``max(k_f x ATR14_tf, 1
  tick)``, whose ``k_f`` is a ParamSpec (LE2). Until OP6 binds it, a confirm is refused
  (``CONFIRM_NOT_BOUND``); a touch cross (``tf`` NONE) is complete.
* V1 VOLUME_RATIO and V2 TAKER_IMBALANCE read closed bars (``tf`` required); their hot-aggTrade
  forms need task OP4's AggTradeEvent and are not part of TV v1's first build. A VOLUME_RATIO
  window is a whole number of bars.

Owner document: the Phase 10-11 plan of 2026-10-15 (``.cache/p10-design/PLAN.md``) section 6.6
    (the vocabulary, hand-off HB-01), 4.2 (``plan_vocab``), K21, K39, lane E of section 6.0 and
    task OP6; its amendment 1 (authority); the brain plan task B2 and AMENDMENT 1 (the plan form
    of ``brain_outputs``); the Phase 4 plan D-26 (decimal strings); GLOSSARY.md 2.13 (content
    ids).
Filled in: Phase 10 (AR-P-10), lane E of task OP6 (2026-10-23): vocabulary, validator, plan id,
    grounding and the B2 migration; review round 2 (2026-10-23): closed ref enums, S5 as a
    market condition, the fire margin out of the record, an empty enum text refused with a
    reason, the B2 VOLUME_RATIO refusal. OP6-R part 2a (PLAN amendment LR-1, LR-2, LR-6):
    the B2 VOLUME_RATIO migration to V1 (the median baseline), C6's session refs pinned, S5's
    ref and timeframe required with S5 refused until its producer, and every SAMPLE or ESTIMATE
    kind a market condition. OP6-R part 2a with OP7-C (LR-2, LR-10 item 2 (d)): S5 admitted
    with ref UP or DOWN and a timeframe once its producer landed. ParamSpec bindings, the entry
    spec and ``intent_of_plan`` come with OP6 itself.

Pure L0: no I/O, no clock, no randomness.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Protocol

from trader_domain.canonical_json import content_id
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH, PositionDirection
from trader_domain.market_models import SessionType
from trader_domain.risk_intent import AuthorityKind

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

NONE: Final = "NONE"
"""The value of an unused text field of a record (plan 6.6: "NONE" or 0 when unused)."""
GLOBAL_SCOPE: Final = "GLOBAL"
"""The scope of a market-wide input (BTC state, breadth, the global data verdict)."""
PLAN_ID_PREFIX: Final = "pln_"
"""Plan 4.2: ``plan_id()`` is "pln_" + 26 Crockford characters of a SHA-256."""
PLAN_ID_VERSION: Final = 1
"""The ``v`` of the hashed plan object; a change of the hashed fields is a new version."""
WINDOWS_S: Final = (0, 1, 5, 10, 30, 60, 300, 900, 3600, 14400)
"""Plan 6.6: the windows a predicate may name, in seconds (0 = no window)."""
MAX_ARM: Final = 3
MAX_TRIGGER_TERMS: Final = 6
MAX_ANY: Final = 3
MAX_INVALIDATION: Final = 4
"""Plan 6.6 grammar: ARM at most 3; TRIGGER at most 6 terms (the ANY group is one term) with an
ANY group of at most 3; INVALIDATION at most 4."""
MAX_ENTRIES: Final = 1
"""Plan 6.6: ``max_entries = 1``."""
BRAIN_PLAN_MIN_LIFE_MS: Final = 60_000
BRAIN_PLAN_MAX_LIFE_MS: Final = 14_400_000
"""Plan K39: a brain plan is valid 60..14,400 s after its creation."""
RULE_PLAN_MAX_LIFE_MS: Final = 3_600_000
"""Plan K39: a code-rule instance is valid at most until its arming's valid_until, and an arming
is valid at most ``arming.max_valid_s`` (at most 3600 s, plan 6.10)."""
MAX_ARM_WINDOW_S: Final = 14_400
"""Engineering bound, no document id: an ARM opens its TRIGGER window for at most the longest
predicate window."""
SIGMA_LOW: Final = Decimal("0.5")
SIGMA_HIGH: Final = Decimal(20)
"""Plan 6.6: a SIGMA threshold lies in [0.5, 20] (by magnitude)."""
VALUE_TEXT_MAX: Final = 32
"""Engineering bound (the brain schemas' price text): a value string is at most 32 characters."""
REF_TEXT_MAX: Final = 40
"""Engineering bound, no document id: a state token is at most 40 characters."""
BPS_PER_UNIT: Final = 10_000
MS_PER_S: Final = 1000
MS_PER_MIN: Final = 60_000
STATE_IS: Final = Decimal(1)
STATE_IS_NOT: Final = Decimal(0)
"""R-8: ``op IS`` takes value 1 (is) or 0 (is not)."""
B2_SHOCK_REFS: Final = ("SHOCK_UP", "SHOCK_DOWN")
"""The BTC state tokens of task OP7 that S1 names."""
REGIME_REFS: Final = ("TREND_UP", "TREND_DOWN", "RANGE", "EXPANSION", "STRESS", "EVENT", "THIN")
"""Plan K13: the regime groups S3 names (UNKNOWN is the producer's fail-closed state, never a
ref: a plan cannot ask for it)."""
SESSION_REFS: Final = tuple(
    session.value for session in SessionType if session is not SessionType.UNKNOWN
)
"""PLAN amendment LR-2: the session types C6 names, the Phase 3 ``SessionType`` without its
fail-closed UNKNOWN (a symbol without a session group, crypto, reads UNKNOWN)."""
DONCHIAN_REFS: Final = ("UP", "DOWN")
"""PLAN amendment LR-2: the directions S5 names (its third token, INSIDE, is never a ref)."""

_DECIMAL_TEXT: Final = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
_REF_TEXT: Final = re.compile(r"[A-Z][A-Z0-9_]*")
_LINEAGE_ID: Final = re.compile(r"[a-z][a-z0-9_]{2,39}")
"""A lineage id of the rule catalogue (``crp1_pump_follow``); the name part of a P4 strategy
version id."""
_RV_TEXT: Final = re.compile(r"rv_[0-9A-Za-z_]{1,60}")
"""A rule version reference (``rv_``, learning task LE2)."""
_REFERENCE_SEPARATOR: Final = "-"


# ---------------------------------------------------------------------------------------------
# Vocabularies
# ---------------------------------------------------------------------------------------------


class PredicateKind(StrEnum):
    """The 34 kinds of TV v1, in their pinned order (append-only; codes in ``KIND_RULES``)."""

    PRICE_CROSS = "PRICE_CROSS"
    PRICE_LEVEL = "PRICE_LEVEL"
    RETURN = "RETURN"
    HOUR_TO_DATE = "HOUR_TO_DATE"
    RANGE_POSITION = "RANGE_POSITION"
    VOLUME_RATIO = "VOLUME_RATIO"
    TAKER_IMBALANCE = "TAKER_IMBALANCE"
    BOOK_IMBALANCE = "BOOK_IMBALANCE"
    SPREAD = "SPREAD"
    DEPTH = "DEPTH"
    LIQ_FLOW = "LIQ_FLOW"
    OI_CHANGE = "OI_CHANGE"
    FUNDING = "FUNDING"
    TIME_TO_FUNDING = "TIME_TO_FUNDING"
    PREMIUM = "PREMIUM"
    BASIS = "BASIS"
    MINUTE_OF_HOUR = "MINUTE_OF_HOUR"
    HOUR_OF_DAY = "HOUR_OF_DAY"
    DAY_OF_WEEK = "DAY_OF_WEEK"
    TIME_TO_HOUR_CLOSE = "TIME_TO_HOUR_CLOSE"
    EVENT_WINDOW = "EVENT_WINDOW"
    SESSION_STATE = "SESSION_STATE"
    BTC_SHOCK = "BTC_SHOCK"
    BTC_CALM = "BTC_CALM"
    REGIME_IS = "REGIME_IS"
    TREND_STATE = "TREND_STATE"
    DONCHIAN_BREAK = "DONCHIAN_BREAK"
    RANGE_STATE = "RANGE_STATE"
    COMPRESSION = "COMPRESSION"
    VOL_REGIME = "VOL_REGIME"
    CHANGE_ALARM = "CHANGE_ALARM"
    BREADTH = "BREADTH"
    LIQ_CLUSTER_DIST = "LIQ_CLUSTER_DIST"
    SURGE_ALARM = "SURGE_ALARM"


class KindGroup(StrEnum):
    """The five groups of plan 6.6."""

    PRICE = "PRICE"
    FLOW = "FLOW"
    DERIVATIVES = "DERIVATIVES"
    CLOCK = "CLOCK"
    STATE = "STATE"


class DataGrade(StrEnum):
    """How far a kind's input can be trusted (plan L15): DATA is strict, the others are labels."""

    DATA = "DATA"
    ESTIMATE = "ESTIMATE"
    SAMPLE = "SAMPLE"
    SCAN = "SCAN"


class PriceSource(StrEnum):
    """Which price a price predicate reads: the last trade, the strict mid, or the mark."""

    LAST = "LAST"
    MID = "MID"
    MARK = "MARK"
    NONE = "NONE"


class BarFrame(StrEnum):
    """The timeframe a bar-based predicate reads (plan 6.6)."""

    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    NONE = "NONE"

    @property
    def milliseconds(self) -> int:
        """The length of one bar (0 for NONE)."""
        return _FRAME_MS[self]


_FRAME_MS: Final = MappingProxyType(
    {
        BarFrame.M1: 60_000,
        BarFrame.M5: 300_000,
        BarFrame.M15: 900_000,
        BarFrame.H1: 3_600_000,
        BarFrame.H4: 14_400_000,
        BarFrame.D1: 86_400_000,
        BarFrame.NONE: 0,
    }
)


class PredicateOp(StrEnum):
    """The five operators of plan 6.6."""

    GE = "GE"
    LE = "LE"
    CROSS_UP = "CROSS_UP"
    CROSS_DOWN = "CROSS_DOWN"
    IS = "IS"


class PredicateUnit(StrEnum):
    """The unit of a predicate's value (plan 6.6)."""

    PRICE = "PRICE"
    BPS = "BPS"
    SIGMA = "SIGMA"
    RATIO = "RATIO"
    FRACTION = "FRACTION"
    USD = "USD"
    SECONDS = "SECONDS"
    STATE = "STATE"


class Block(StrEnum):
    """Where a predicate stands in a plan; the value is the record path used in a fault."""

    ARM = "arm"
    ALL = "trigger.all"
    ANY = "trigger.any"
    INVALIDATION = "invalidation"

    @property
    def slot_prefix(self) -> str:
        """The one-letter prefix of a slot label (``a0`` is the first predicate of TRIGGER.all)."""
        return _SLOT_PREFIX[self]


_SLOT_PREFIX: Final = MappingProxyType(
    {Block.ARM: "r", Block.ALL: "a", Block.ANY: "y", Block.INVALIDATION: "i"}
)
_EVERY_BLOCK: Final = frozenset(Block)
_TRIGGER_BLOCKS: Final = frozenset({Block.ALL, Block.ANY})
_ARM_AND_TRIGGER: Final = _TRIGGER_BLOCKS | {Block.ARM}


class FieldUse(StrEnum):
    """Whether a kind uses an optional field of the flat record."""

    REQUIRED = "REQUIRED"
    OPTIONAL = "OPTIONAL"
    UNUSED = "UNUSED"


class KindScope(StrEnum):
    """What a kind is about: a symbol, the whole market, or the clock (no symbol at all)."""

    SYMBOL = "SYMBOL"
    MARKET = "MARKET"
    CLOCK = "CLOCK"


class PlanOrigin(StrEnum):
    """Who wrote a plan (plan 4.2)."""

    BRAIN_PLAN = "BRAIN_PLAN"
    RULE = "RULE"
    FAST = "FAST"


class PlanAction(StrEnum):
    """What a plan does when it fires: open an entry, or reduce or close a held position."""

    ENTRY = "ENTRY"
    REDUCE = "REDUCE"
    CLOSE = "CLOSE"


class FaultCode(StrEnum):
    """Why a predicate, a plan or a B2 trigger is refused (refusals are values)."""

    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    MISSING_FIELD = "MISSING_FIELD"
    WRONG_TYPE = "WRONG_TYPE"
    UNKNOWN_KIND = "UNKNOWN_KIND"
    OUTSIDE_ENUM = "OUTSIDE_ENUM"
    VALUE_NOT_DECIMAL_TEXT = "VALUE_NOT_DECIMAL_TEXT"
    SYMBOL_MALFORMED = "SYMBOL_MALFORMED"
    SYMBOL_UNUSED = "SYMBOL_UNUSED"
    REF_MALFORMED = "REF_MALFORMED"
    REF_REQUIRED = "REF_REQUIRED"
    REF_UNUSED = "REF_UNUSED"
    OP_NOT_FOR_KIND = "OP_NOT_FOR_KIND"
    UNIT_NOT_FOR_KIND = "UNIT_NOT_FOR_KIND"
    SOURCE_REQUIRED = "SOURCE_REQUIRED"
    SOURCE_UNUSED = "SOURCE_UNUSED"
    FRAME_REQUIRED = "FRAME_REQUIRED"
    FRAME_UNUSED = "FRAME_UNUSED"
    CONFIRM_NOT_BOUND = "CONFIRM_NOT_BOUND"
    WINDOW_REQUIRED = "WINDOW_REQUIRED"
    WINDOW_UNUSED = "WINDOW_UNUSED"
    WINDOW_NOT_WHOLE_BARS = "WINDOW_NOT_WHOLE_BARS"
    VALUE_OUT_OF_BOUNDS = "VALUE_OUT_OF_BOUNDS"
    VALUE_NOT_WHOLE = "VALUE_NOT_WHOLE"
    STATE_VALUE = "STATE_VALUE"
    NOT_NOT_ALLOWED = "NOT_NOT_ALLOWED"
    KIND_NOT_IN_BLOCK = "KIND_NOT_IN_BLOCK"
    ARM_TOO_LONG = "ARM_TOO_LONG"
    TRIGGER_TOO_LONG = "TRIGGER_TOO_LONG"
    ANY_TOO_LONG = "ANY_TOO_LONG"
    INVALIDATION_TOO_LONG = "INVALIDATION_TOO_LONG"
    NO_DATA_PRICE_PREDICATE = "NO_DATA_PRICE_PREDICATE"
    ONLY_SAMPLE_OR_ESTIMATE = "ONLY_SAMPLE_OR_ESTIMATE"
    MAX_ENTRIES = "MAX_ENTRIES"
    SIDE = "SIDE"
    LINEAGE_MALFORMED = "LINEAGE_MALFORMED"
    RV_MALFORMED = "RV_MALFORMED"
    AUTHORITY_FOR_ORIGIN = "AUTHORITY_FOR_ORIGIN"
    TIME_ORDER = "TIME_ORDER"
    PLAN_LIFE = "PLAN_LIFE"
    ARM_WINDOW = "ARM_WINDOW"
    PRICE_UNGROUNDED = "PRICE_UNGROUNDED"
    PRICE_OFF_TICK = "PRICE_OFF_TICK"
    PRICE_OUTSIDE_BAND = "PRICE_OUTSIDE_BAND"
    PRICE_FAR_FROM_MARK = "PRICE_FAR_FROM_MARK"
    B2_KIND_UNKNOWN = "B2_KIND_UNKNOWN"
    B2_FIELD = "B2_FIELD"
    B2_EMPTY_WINDOW = "B2_EMPTY_WINDOW"
    REF_NOT_FOR_KIND = "REF_NOT_FOR_KIND"


@dataclass(frozen=True, slots=True)
class Fault:
    """One refusal: its code and the record path it concerns (``trigger.all[0].value``)."""

    code: FaultCode
    where: str


@dataclass(frozen=True, slots=True)
class PlanRefusal:
    """A record, a plan or a B2 trigger list that is refused, with every fault found."""

    faults: tuple[Fault, ...]

    @property
    def codes(self) -> frozenset[FaultCode]:
        """The fault codes, for a quick membership test."""
        return frozenset(fault.code for fault in self.faults)


# ---------------------------------------------------------------------------------------------
# The kind table
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class KindRule:
    """What one kind of TV v1 takes (plan 6.6) and where it may stand.

    ``blocks`` lists where the positive form may stand; ``not_blocks`` where the NOT form (``IS``
    with value 0) may stand (empty: NOT is refused). ``low`` and ``high`` bound a GE/LE value
    (inclusive; None = open); ``whole`` asks for an integer value. ``refs`` is the closed list of
    the state enum a ``ref`` may name (plan 6.6: "a state enum or NONE"); a kind that takes a
    ref but whose enum is not pinned yet has none, so every ref of it is refused.
    """

    code: str
    group: KindGroup
    grade: DataGrade
    ops: frozenset[PredicateOp]
    units: frozenset[PredicateUnit]
    scope: KindScope = KindScope.SYMBOL
    source: FieldUse = FieldUse.UNUSED
    frame: FieldUse = FieldUse.UNUSED
    window: FieldUse = FieldUse.UNUSED
    ref: FieldUse = FieldUse.UNUSED
    blocks: frozenset[Block] = _EVERY_BLOCK
    not_blocks: frozenset[Block] = frozenset()
    low: Decimal | None = None
    high: Decimal | None = None
    whole: bool = False
    refs: frozenset[str] = frozenset()


_LEVEL_OPS: Final = frozenset({PredicateOp.GE, PredicateOp.LE})
_LOWER_BOUND_OPS: Final = frozenset({PredicateOp.GE})
"""A kind whose fact is always a lower bound of the true value: only GE can ever be TRUE."""
_CROSS_OPS: Final = frozenset({PredicateOp.CROSS_UP, PredicateOp.CROSS_DOWN})
_IS_OPS: Final = frozenset({PredicateOp.IS})
_STATE_UNIT: Final = frozenset({PredicateUnit.STATE})


def _units(*units: PredicateUnit) -> frozenset[PredicateUnit]:
    return frozenset(units)


_P: Final = KindGroup.PRICE
_F: Final = KindGroup.FLOW
_D: Final = KindGroup.DERIVATIVES
_C: Final = KindGroup.CLOCK
_S: Final = KindGroup.STATE
_DATA: Final = DataGrade.DATA
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_REQ: Final = FieldUse.REQUIRED
_OPT: Final = FieldUse.OPTIONAL

KIND_RULES: Final[Mapping[PredicateKind, KindRule]] = MappingProxyType(
    {
        PredicateKind.PRICE_CROSS: KindRule(
            "P1", _P, _DATA, _CROSS_OPS, _units(PredicateUnit.PRICE), source=_REQ
        ),
        PredicateKind.PRICE_LEVEL: KindRule(
            "P2", _P, _DATA, _LEVEL_OPS, _units(PredicateUnit.PRICE), source=_REQ
        ),
        PredicateKind.RETURN: KindRule(
            "P3",
            _P,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.BPS, PredicateUnit.SIGMA),
            source=_REQ,
            window=_REQ,
        ),
        PredicateKind.HOUR_TO_DATE: KindRule(
            "P4", _P, _DATA, _LEVEL_OPS, _units(PredicateUnit.BPS)
        ),
        PredicateKind.RANGE_POSITION: KindRule(
            "P5",
            _P,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.FRACTION),
            frame=_OPT,
            window=_OPT,
            low=_ZERO,
            high=_ONE,
        ),
        PredicateKind.VOLUME_RATIO: KindRule(
            "V1",
            _F,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.RATIO),
            frame=_REQ,
            window=_REQ,
            low=_ZERO,
        ),
        PredicateKind.TAKER_IMBALANCE: KindRule(
            "V2",
            _F,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.RATIO),
            frame=_REQ,
            low=-_ONE,
            high=_ONE,
        ),
        PredicateKind.BOOK_IMBALANCE: KindRule(
            "V3",
            _F,
            DataGrade.ESTIMATE,
            _LEVEL_OPS,
            _units(PredicateUnit.RATIO),
            low=-_ONE,
            high=_ONE,
        ),
        PredicateKind.SPREAD: KindRule(
            "V4", _F, _DATA, _LEVEL_OPS, _units(PredicateUnit.BPS), low=_ZERO
        ),
        PredicateKind.DEPTH: KindRule(
            "V5", _F, _DATA, _LEVEL_OPS, _units(PredicateUnit.USD), low=_ZERO
        ),
        PredicateKind.LIQ_FLOW: KindRule(
            "V6",
            _F,
            DataGrade.SAMPLE,
            _LOWER_BOUND_OPS,
            _units(PredicateUnit.USD),
            window=_OPT,
            blocks=_ARM_AND_TRIGGER,
            low=_ZERO,
        ),
        PredicateKind.OI_CHANGE: KindRule(
            "V7",
            _F,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.BPS, PredicateUnit.FRACTION),
            window=_OPT,
        ),
        PredicateKind.FUNDING: KindRule(
            "D1",
            _D,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.BPS, PredicateUnit.FRACTION),
        ),
        PredicateKind.TIME_TO_FUNDING: KindRule(
            "D2", _D, _DATA, _LEVEL_OPS, _units(PredicateUnit.SECONDS), low=_ZERO
        ),
        PredicateKind.PREMIUM: KindRule("D3", _D, _DATA, _LEVEL_OPS, _units(PredicateUnit.BPS)),
        PredicateKind.BASIS: KindRule("D4", _D, _DATA, _LEVEL_OPS, _units(PredicateUnit.BPS)),
        PredicateKind.MINUTE_OF_HOUR: KindRule(
            "C1",
            _C,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.RATIO),
            scope=KindScope.CLOCK,
            low=_ZERO,
            high=Decimal(59),
            whole=True,
        ),
        PredicateKind.HOUR_OF_DAY: KindRule(
            "C2",
            _C,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.RATIO),
            scope=KindScope.CLOCK,
            low=_ZERO,
            high=Decimal(23),
            whole=True,
        ),
        PredicateKind.DAY_OF_WEEK: KindRule(
            "C3",
            _C,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.RATIO),
            scope=KindScope.CLOCK,
            low=_ONE,
            high=Decimal(7),
            whole=True,
        ),
        PredicateKind.TIME_TO_HOUR_CLOSE: KindRule(
            "C4",
            _C,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.SECONDS),
            scope=KindScope.CLOCK,
            low=_ZERO,
            high=Decimal(3600),
        ),
        PredicateKind.EVENT_WINDOW: KindRule(
            "C5",
            _C,
            _DATA,
            _IS_OPS,
            _STATE_UNIT,
            scope=KindScope.CLOCK,
            not_blocks=_EVERY_BLOCK,
        ),
        PredicateKind.SESSION_STATE: KindRule(
            "C6", _C, _DATA, _IS_OPS, _STATE_UNIT, ref=_REQ, refs=frozenset(SESSION_REFS)
        ),
        PredicateKind.BTC_SHOCK: KindRule(
            "S1",
            _S,
            _DATA,
            _IS_OPS,
            _STATE_UNIT,
            scope=KindScope.MARKET,
            ref=_REQ,
            not_blocks=_EVERY_BLOCK,
            refs=frozenset(B2_SHOCK_REFS),
        ),
        PredicateKind.BTC_CALM: KindRule(
            "S2", _S, _DATA, _IS_OPS, _STATE_UNIT, scope=KindScope.MARKET
        ),
        PredicateKind.REGIME_IS: KindRule(
            "S3",
            _S,
            _DATA,
            _IS_OPS,
            _STATE_UNIT,
            frame=_OPT,
            ref=_REQ,
            not_blocks=_EVERY_BLOCK,
            refs=frozenset(REGIME_REFS),
        ),
        PredicateKind.TREND_STATE: KindRule(
            "S4", _S, _DATA, _IS_OPS, _STATE_UNIT, frame=_OPT, ref=_REQ
        ),
        PredicateKind.DONCHIAN_BREAK: KindRule(
            "S5",
            _S,
            _DATA,
            _IS_OPS,
            _STATE_UNIT,
            frame=_REQ,
            ref=_REQ,
            refs=frozenset(DONCHIAN_REFS),
        ),
        PredicateKind.RANGE_STATE: KindRule(
            "S6", _S, _DATA, _IS_OPS, _STATE_UNIT, frame=_OPT, ref=_REQ
        ),
        PredicateKind.COMPRESSION: KindRule("S7", _S, _DATA, _IS_OPS, _STATE_UNIT, frame=_OPT),
        PredicateKind.VOL_REGIME: KindRule(
            "S8", _S, _DATA, _IS_OPS, _STATE_UNIT, frame=_OPT, ref=_REQ
        ),
        PredicateKind.CHANGE_ALARM: KindRule(
            "S9",
            _S,
            _DATA,
            _IS_OPS,
            _STATE_UNIT,
            blocks=frozenset({Block.INVALIDATION}),
            not_blocks=_EVERY_BLOCK,
        ),
        PredicateKind.BREADTH: KindRule(
            "S10",
            _S,
            _DATA,
            _LEVEL_OPS,
            _units(PredicateUnit.FRACTION),
            scope=KindScope.MARKET,
            low=_ZERO,
            high=_ONE,
        ),
        PredicateKind.LIQ_CLUSTER_DIST: KindRule(
            "S11",
            _S,
            DataGrade.ESTIMATE,
            _LEVEL_OPS,
            _units(PredicateUnit.BPS),
            blocks=frozenset({Block.ARM, Block.INVALIDATION}),
            low=_ZERO,
        ),
        PredicateKind.SURGE_ALARM: KindRule(
            "S12", _S, DataGrade.SCAN, _IS_OPS, _STATE_UNIT, blocks=frozenset({Block.ARM})
        ),
    }
)
"""Plan 6.6: the 34 kinds, their codes, groups and grades, and what each takes."""

DATA_PRICE_KINDS: Final = frozenset(
    {
        PredicateKind.PRICE_CROSS,
        PredicateKind.RETURN,
        PredicateKind.HOUR_TO_DATE,
        PredicateKind.DONCHIAN_BREAK,
    }
)
"""Plan 6.6: every TRIGGER holds at least one of P1, P3, P4 or S5 on strict data."""
MARKET_GROUPS: Final = frozenset({KindGroup.PRICE, KindGroup.FLOW, KindGroup.DERIVATIVES})
"""The groups whose kinds are market conditions (SAMPLE and ESTIMATE never stand alone); every
DATA price predicate (S5 included) and every SAMPLE or ESTIMATE kind (S11 included, PLAN
amendment LR-6) is one too."""
LABELLED_GRADES: Final = frozenset({DataGrade.SAMPLE, DataGrade.ESTIMATE})
UNPINNED_REF_KINDS: Final = frozenset(
    kind for kind, rule in KIND_RULES.items() if rule.ref is FieldUse.REQUIRED and not rule.refs
)
"""The kinds that need a ref no plan may name yet (S4, S6 and S8, whose state enums no task has
pinned, PLAN amendment LR-2): every plan naming one is refused, with a ref (REF_NOT_FOR_KIND)
and without one (REF_REQUIRED). S5 left this set when its producer landed (OP7-C). The refusal
follows from their empty ``refs`` alone (``_text_faults`` tests no membership of this set: a kind
given refs leaves it by construction); the set names them for the census tests."""


# ---------------------------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------------------------


def is_reference_symbol(text: str) -> bool:
    """True for a reference symbol (multi-venue plan 4.1): upper case, printable, no white space,
    no dash, at most the exchange's length; never the reserved ``NONE`` or ``GLOBAL``."""
    return (
        0 < len(text) <= SYMBOL_MAX_LENGTH
        and text == text.upper()
        and all(char.isprintable() and not char.isspace() for char in text)
        and _REFERENCE_SEPARATOR not in text
        and text not in {NONE, GLOBAL_SCOPE}
    )


def is_lineage_id(text: str) -> bool:
    """True for a catalogue lineage id such as ``crp1_pump_follow``."""
    return _LINEAGE_ID.fullmatch(text) is not None


def is_state_token(text: str) -> bool:
    """True for a state token (``UP``, ``SHOCK_DOWN``): upper case, digits and underscores."""
    return len(text) <= REF_TEXT_MAX and _REF_TEXT.fullmatch(text) is not None


@dataclass(frozen=True, slots=True)
class Predicate:
    """One condition: the flat record of plan 6.6 with typed fields.

    ``symbol`` is ``NONE`` for the plan's own symbol; ``ref`` is ``NONE`` or a state token.
    Construction checks the types only; ``validate_predicate`` checks the grammar.
    """

    kind: PredicateKind
    symbol: str
    source: PriceSource
    tf: BarFrame
    window_s: int
    op: PredicateOp
    value: Decimal
    unit: PredicateUnit
    ref: str

    def __post_init__(self) -> None:
        loose: tuple[tuple[object, type], ...] = (
            (self.kind, PredicateKind),
            (self.symbol, str),
            (self.source, PriceSource),
            (self.tf, BarFrame),
            (self.op, PredicateOp),
            (self.value, Decimal),
            (self.unit, PredicateUnit),
            (self.ref, str),
        )
        if any(not isinstance(value, kind) for value, kind in loose):
            raise TypeError("a predicate field has the wrong type")
        window: object = self.window_s
        if type(window) is not int:
            raise TypeError("window_s is an int")
        if not self.value.is_finite():
            raise ValueError("a predicate value is finite")

    @property
    def rule(self) -> KindRule:
        """The kind's rule."""
        return KIND_RULES[self.kind]


def _bounds_faults(pred: Predicate, rule: KindRule, where: str) -> list[Fault]:
    value = pred.value
    if pred.op is PredicateOp.IS:
        return [] if value in {STATE_IS, STATE_IS_NOT} else [Fault(FaultCode.STATE_VALUE, where)]
    if pred.unit is PredicateUnit.PRICE:
        return [] if value > 0 else [Fault(FaultCode.VALUE_OUT_OF_BOUNDS, where)]
    if pred.unit is PredicateUnit.SIGMA and not SIGMA_LOW <= abs(Fraction(value)) <= SIGMA_HIGH:
        return [Fault(FaultCode.VALUE_OUT_OF_BOUNDS, where)]
    faults: list[Fault] = []
    if (rule.low is not None and value < rule.low) or (rule.high is not None and value > rule.high):
        faults.append(Fault(FaultCode.VALUE_OUT_OF_BOUNDS, where))
    if rule.whole and Fraction(value).denominator != 1:
        faults.append(Fault(FaultCode.VALUE_NOT_WHOLE, where))
    return faults


def _use_faults(
    use: FieldUse, *, used: bool, required: FaultCode, unused: FaultCode, where: str
) -> list[Fault]:
    if use is FieldUse.REQUIRED and not used:
        return [Fault(required, where)]
    if use is FieldUse.UNUSED and used:
        return [Fault(unused, where)]
    return []


def _field_faults(pred: Predicate, rule: KindRule, where: str) -> list[Fault]:
    faults = _use_faults(
        rule.source,
        used=pred.source is not PriceSource.NONE,
        required=FaultCode.SOURCE_REQUIRED,
        unused=FaultCode.SOURCE_UNUSED,
        where=where,
    )
    frame_unused = (
        FaultCode.CONFIRM_NOT_BOUND
        if pred.kind is PredicateKind.PRICE_CROSS
        else FaultCode.FRAME_UNUSED
    )
    faults += _use_faults(
        rule.frame,
        used=pred.tf is not BarFrame.NONE,
        required=FaultCode.FRAME_REQUIRED,
        unused=frame_unused,
        where=where,
    )
    faults += _use_faults(
        rule.window,
        used=pred.window_s != 0,
        required=FaultCode.WINDOW_REQUIRED,
        unused=FaultCode.WINDOW_UNUSED,
        where=where,
    )
    faults += _use_faults(
        rule.ref,
        used=pred.ref != NONE,
        required=FaultCode.REF_REQUIRED,
        unused=FaultCode.REF_UNUSED,
        where=where,
    )
    if pred.kind is PredicateKind.VOLUME_RATIO and pred.tf is not BarFrame.NONE:
        frame_ms, window_ms = pred.tf.milliseconds, pred.window_s * MS_PER_S
        if window_ms < frame_ms or window_ms % frame_ms:
            faults.append(Fault(FaultCode.WINDOW_NOT_WHOLE_BARS, where))
    return faults


def _text_faults(pred: Predicate, rule: KindRule, where: str) -> list[Fault]:
    faults: list[Fault] = []
    if pred.symbol != NONE:
        if rule.scope is not KindScope.SYMBOL:
            faults.append(Fault(FaultCode.SYMBOL_UNUSED, where))
        elif not is_reference_symbol(pred.symbol):
            faults.append(Fault(FaultCode.SYMBOL_MALFORMED, where))
    if pred.ref != NONE:
        if not is_state_token(pred.ref):
            faults.append(Fault(FaultCode.REF_MALFORMED, where))
        elif rule.ref is not FieldUse.UNUSED and pred.ref not in rule.refs:
            faults.append(Fault(FaultCode.REF_NOT_FOR_KIND, where))
    if pred.window_s not in WINDOWS_S:
        faults.append(Fault(FaultCode.OUTSIDE_ENUM, where))
    return faults


def _placement_faults(pred: Predicate, rule: KindRule, block: Block, where: str) -> list[Fault]:
    negated = pred.op is PredicateOp.IS and pred.value == STATE_IS_NOT
    if negated:
        allowed = block in rule.not_blocks
        return [] if allowed else [Fault(FaultCode.NOT_NOT_ALLOWED, where)]
    return [] if block in rule.blocks else [Fault(FaultCode.KIND_NOT_IN_BLOCK, where)]


def validate_predicate(pred: Predicate, block: Block, where: str) -> tuple[Fault, ...]:
    """Every fault of ``pred`` standing in ``block`` (empty: well formed). ``where`` names it."""
    rule = pred.rule
    faults: list[Fault] = []
    if pred.op not in rule.ops:
        faults.append(Fault(FaultCode.OP_NOT_FOR_KIND, where))
    if pred.unit not in rule.units:
        faults.append(Fault(FaultCode.UNIT_NOT_FOR_KIND, where))
    faults += _field_faults(pred, rule, where)
    faults += _text_faults(pred, rule, where)
    if not faults:
        faults += _bounds_faults(pred, rule, where)
        faults += _placement_faults(pred, rule, block, where)
    return tuple(faults)


# ---------------------------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PlanSpec:
    """A conditional plan: who wrote it, on what, when it is valid, and its three blocks.

    Times are exchange milliseconds on the exchange-corrected clock. ``authority`` is PLAN for a
    brain plan (its own ``dec_`` decision covers it until ``valid_until_ms``) and ARMING for a
    code rule (``arming.coverage`` must cover it at fire). ``rv`` is the rule or plan-family
    version stamped on every decision. The G4 fire margin is not a plan field: it is the
    configured key ``plans.fire_margin_ms`` (plan_eval's ``TriggerParams``), which no author of a
    plan can lower.
    """

    origin: PlanOrigin
    lineage_id: str
    symbol: str
    side: PositionDirection
    action: PlanAction
    authority: AuthorityKind
    created_at_ms: int
    activated_at_ms: int
    valid_until_ms: int
    max_entries: int
    arm: tuple[Predicate, ...]
    arm_window_s: int
    trigger_all: tuple[Predicate, ...]
    trigger_any: tuple[Predicate, ...]
    invalidation: tuple[Predicate, ...]
    rv: str

    def __post_init__(self) -> None:
        enums: tuple[tuple[object, type], ...] = (
            (self.origin, PlanOrigin),
            (self.side, PositionDirection),
            (self.action, PlanAction),
            (self.authority, AuthorityKind),
        )
        if any(not isinstance(value, kind) for value, kind in enums):
            raise TypeError("a plan enumeration field has the wrong type")
        numbers: tuple[object, ...] = (
            self.created_at_ms,
            self.activated_at_ms,
            self.valid_until_ms,
            self.max_entries,
            self.arm_window_s,
        )
        if any(type(value) is not int for value in numbers):
            raise TypeError("plan times and counts are int")
        blocks: tuple[object, ...] = (
            self.arm,
            self.trigger_all,
            self.trigger_any,
            self.invalidation,
        )
        if any(
            not isinstance(block, tuple) or not all(isinstance(p, Predicate) for p in block)
            for block in blocks
        ):
            raise TypeError("plan blocks are tuples of predicates")

    def blocks(self) -> Iterator[tuple[Block, tuple[Predicate, ...]]]:
        """The four blocks with their predicates, in evaluation order of the record."""
        yield Block.ARM, self.arm
        yield Block.ALL, self.trigger_all
        yield Block.ANY, self.trigger_any
        yield Block.INVALIDATION, self.invalidation

    def symbols(self) -> frozenset[str]:
        """The symbols whose events can change this plan: its own and every one it names."""
        named = {pred.symbol for _, preds in self.blocks() for pred in preds if pred.symbol != NONE}
        return frozenset({self.symbol, *named})


def _grammar_faults(plan: PlanSpec) -> list[Fault]:
    faults: list[Fault] = []
    if len(plan.arm) > MAX_ARM:
        faults.append(Fault(FaultCode.ARM_TOO_LONG, Block.ARM.value))
    terms = len(plan.trigger_all) + (1 if plan.trigger_any else 0)
    if terms > MAX_TRIGGER_TERMS:
        faults.append(Fault(FaultCode.TRIGGER_TOO_LONG, "trigger"))
    if len(plan.trigger_any) > MAX_ANY:
        faults.append(Fault(FaultCode.ANY_TOO_LONG, Block.ANY.value))
    if len(plan.invalidation) > MAX_INVALIDATION:
        faults.append(Fault(FaultCode.INVALIDATION_TOO_LONG, Block.INVALIDATION.value))
    return faults


def _only_labelled(preds: Sequence[Predicate]) -> bool:
    """True when the market conditions among ``preds`` exist and are all SAMPLE or ESTIMATE (a
    DATA price predicate and every SAMPLE or ESTIMATE kind are market conditions whatever their
    group: PLAN amendment LR-6, so an ARM of S11 alone, or with clock or state kinds only, is
    refused)."""
    market = [
        pred.rule
        for pred in preds
        if pred.rule.group in MARKET_GROUPS
        or pred.kind in DATA_PRICE_KINDS
        or pred.rule.grade in LABELLED_GRADES
    ]
    return bool(market) and all(rule.grade in LABELLED_GRADES for rule in market)


def _content_faults(plan: PlanSpec) -> list[Fault]:
    faults: list[Fault] = []
    data_price = any(
        pred.kind in DATA_PRICE_KINDS and pred.rule.grade is DataGrade.DATA
        for pred in plan.trigger_all
    )
    if not data_price:
        faults.append(Fault(FaultCode.NO_DATA_PRICE_PREDICATE, Block.ALL.value))
    if _only_labelled(plan.arm):
        faults.append(Fault(FaultCode.ONLY_SAMPLE_OR_ESTIMATE, Block.ARM.value))
    if _only_labelled(plan.trigger_all + plan.trigger_any):
        faults.append(Fault(FaultCode.ONLY_SAMPLE_OR_ESTIMATE, "trigger"))
    return faults


def _header_faults(plan: PlanSpec) -> list[Fault]:
    checks = (
        (plan.max_entries == MAX_ENTRIES, FaultCode.MAX_ENTRIES, "max_entries"),
        (plan.side is not PositionDirection.FLAT, FaultCode.SIDE, "side"),
        (is_lineage_id(plan.lineage_id), FaultCode.LINEAGE_MALFORMED, "lineage_id"),
        (is_reference_symbol(plan.symbol), FaultCode.SYMBOL_MALFORMED, "symbol"),
        (_RV_TEXT.fullmatch(plan.rv) is not None, FaultCode.RV_MALFORMED, "rv"),
        (
            plan.authority is _AUTHORITY_OF_ORIGIN[plan.origin],
            FaultCode.AUTHORITY_FOR_ORIGIN,
            "authority",
        ),
    )
    return [Fault(code, where) for holds, code, where in checks if not holds]


_AUTHORITY_OF_ORIGIN: Final = MappingProxyType(
    {
        PlanOrigin.BRAIN_PLAN: AuthorityKind.PLAN,
        PlanOrigin.RULE: AuthorityKind.ARMING,
        PlanOrigin.FAST: AuthorityKind.ARMING,
    }
)
"""P10 amendment 1: a brain plan is covered by its own decision (``dec_``); a code rule only by an
arming of the brains (``arm_``)."""


def _time_faults(plan: PlanSpec) -> list[Fault]:
    faults: list[Fault] = []
    created, activated, until = plan.created_at_ms, plan.activated_at_ms, plan.valid_until_ms
    if not 0 <= created <= activated < until:
        faults.append(Fault(FaultCode.TIME_ORDER, "valid_until_ms"))
    life = until - created
    if plan.origin is PlanOrigin.BRAIN_PLAN:
        life_ok = BRAIN_PLAN_MIN_LIFE_MS <= life <= BRAIN_PLAN_MAX_LIFE_MS
    else:
        life_ok = 0 < life <= RULE_PLAN_MAX_LIFE_MS
    if not life_ok:
        faults.append(Fault(FaultCode.PLAN_LIFE, "valid_until_ms"))
    window_ok = 0 < plan.arm_window_s <= MAX_ARM_WINDOW_S if plan.arm else plan.arm_window_s == 0
    if not window_ok:
        faults.append(Fault(FaultCode.ARM_WINDOW, "arm_window_s"))
    return faults


def validate_plan(plan: PlanSpec) -> tuple[Fault, ...]:
    """Every fault of ``plan`` (empty: the plan is well formed and may be admitted)."""
    faults = _header_faults(plan) + _time_faults(plan) + _grammar_faults(plan)
    predicate_faults = [
        fault
        for block, preds in plan.blocks()
        for index, pred in enumerate(preds)
        for fault in validate_predicate(pred, block, f"{block.value}[{index}]")
    ]
    faults += predicate_faults
    if not predicate_faults:
        faults += _content_faults(plan)
    return tuple(faults)


# ---------------------------------------------------------------------------------------------
# Records: the decoded strict JSON a brain, a rule or the store hands over
# ---------------------------------------------------------------------------------------------

PREDICATE_KEYS: Final = ("kind", "symbol", "source", "tf", "window_s", "op", "value", "unit", "ref")
"""Plan 6.6: the nine fields of the flat record, every one required."""
PLAN_KEYS: Final = (
    "origin",
    "lineage_id",
    "symbol",
    "side",
    "action",
    "authority",
    "created_at_ms",
    "activated_at_ms",
    "valid_until_ms",
    "max_entries",
    "arm",
    "arm_window_s",
    "trigger",
    "invalidation",
    "rv",
)
"""The fields of a plan record, every one required; any other field is free text and refused."""
TRIGGER_KEYS: Final = ("all", "any")


class _Reader:
    """Collects the faults of one record while its fields are read."""

    def __init__(self, record: Mapping[str, object], where: str) -> None:
        self.record = record
        self.where = where
        self.faults: list[Fault] = []

    def at(self, key: str) -> str:
        return f"{self.where}.{key}" if self.where else key

    def keys(self, expected: Sequence[str]) -> bool:
        present = set(self.record)
        self.faults += [
            Fault(FaultCode.UNKNOWN_FIELD, self.at(str(key)))
            for key in sorted(present - set(expected), key=str)
        ]
        self.faults += [
            Fault(FaultCode.MISSING_FIELD, self.at(key)) for key in expected if key not in present
        ]
        return not self.faults

    def text(self, key: str) -> str:
        value = self.record[key]
        if isinstance(value, str):
            return value
        self.faults.append(Fault(FaultCode.WRONG_TYPE, self.at(key)))
        return ""

    def whole(self, key: str) -> int:
        value = self.record[key]
        if type(value) is int:
            return value
        self.faults.append(Fault(FaultCode.WRONG_TYPE, self.at(key)))
        return 0

    def member[E: StrEnum](self, key: str, enum: type[E]) -> E | None:
        """The member named at ``key``; None with one fault: WRONG_TYPE for a non-string, else
        UNKNOWN_KIND (a kind) or OUTSIDE_ENUM, the empty string included."""
        value = self.record[key]
        if not isinstance(value, str):
            self.faults.append(Fault(FaultCode.WRONG_TYPE, self.at(key)))
            return None
        try:
            return enum(value)
        except ValueError:
            code = FaultCode.UNKNOWN_KIND if enum is PredicateKind else FaultCode.OUTSIDE_ENUM
            self.faults.append(Fault(code, self.at(key)))
            return None

    def decimal(self, key: str) -> Decimal | None:
        value = self.record[key]
        if (
            not isinstance(value, str)
            or len(value) > VALUE_TEXT_MAX
            or _DECIMAL_TEXT.fullmatch(value) is None
        ):
            self.faults.append(Fault(FaultCode.VALUE_NOT_DECIMAL_TEXT, self.at(key)))
            return None
        return Decimal(value)


def _mapping(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value):
        return value
    return None


def predicate_of(
    record: object, block: Block = Block.ALL, where: str = ""
) -> Predicate | PlanRefusal:
    """The predicate a record describes, or every fault found (grammar included, for ``block``)."""
    mapping = _mapping(record)
    if mapping is None:
        return PlanRefusal((Fault(FaultCode.WRONG_TYPE, where or "predicate"),))
    reader = _Reader(mapping, where)
    if not reader.keys(PREDICATE_KEYS):
        return PlanRefusal(tuple(reader.faults))
    kind = reader.member("kind", PredicateKind)
    source = reader.member("source", PriceSource)
    frame = reader.member("tf", BarFrame)
    op = reader.member("op", PredicateOp)
    unit = reader.member("unit", PredicateUnit)
    symbol, ref = reader.text("symbol"), reader.text("ref")
    window = reader.whole("window_s")
    value = reader.decimal("value")
    if (
        reader.faults
        or kind is None
        or source is None
        or frame is None
        or op is None
        or unit is None
        or value is None
    ):
        return PlanRefusal(tuple(reader.faults))
    pred = Predicate(kind, symbol, source, frame, window, op, value, unit, ref)
    faults = validate_predicate(pred, block, where or "predicate")
    return PlanRefusal(faults) if faults else pred


def _predicates_of(
    value: object, block: Block, where: str
) -> tuple[tuple[Predicate, ...], list[Fault]]:
    if not isinstance(value, list | tuple):
        return (), [Fault(FaultCode.WRONG_TYPE, where)]
    preds: list[Predicate] = []
    faults: list[Fault] = []
    for index, item in enumerate(value):
        parsed = predicate_of(item, block, f"{where}[{index}]")
        if isinstance(parsed, PlanRefusal):
            faults += parsed.faults
        else:
            preds.append(parsed)
    return tuple(preds), faults


def _trigger_of(
    value: object,
) -> tuple[tuple[Predicate, ...], tuple[Predicate, ...], list[Fault]]:
    mapping = _mapping(value)
    if mapping is None:
        return (), (), [Fault(FaultCode.WRONG_TYPE, "trigger")]
    reader = _Reader(mapping, "trigger")
    if not reader.keys(TRIGGER_KEYS):
        return (), (), reader.faults
    all_preds, all_faults = _predicates_of(mapping["all"], Block.ALL, Block.ALL.value)
    any_preds, any_faults = _predicates_of(mapping["any"], Block.ANY, Block.ANY.value)
    return all_preds, any_preds, all_faults + any_faults


def plan_spec_of(record: object) -> PlanSpec | PlanRefusal:
    """The plan a record describes, or every fault found (T-SEQ-11: free text is refused)."""
    mapping = _mapping(record)
    if mapping is None:
        return PlanRefusal((Fault(FaultCode.WRONG_TYPE, "plan"),))
    reader = _Reader(mapping, "")
    if not reader.keys(PLAN_KEYS):
        return PlanRefusal(tuple(reader.faults))
    origin = reader.member("origin", PlanOrigin)
    side = reader.member("side", PositionDirection)
    action = reader.member("action", PlanAction)
    authority = reader.member("authority", AuthorityKind)
    texts = {key: reader.text(key) for key in ("lineage_id", "symbol", "rv")}
    numbers = {
        key: reader.whole(key)
        for key in (
            "created_at_ms",
            "activated_at_ms",
            "valid_until_ms",
            "max_entries",
            "arm_window_s",
        )
    }
    arm, arm_faults = _predicates_of(mapping["arm"], Block.ARM, Block.ARM.value)
    trigger_all, trigger_any, trigger_faults = _trigger_of(mapping["trigger"])
    invalidation, inv_faults = _predicates_of(
        mapping["invalidation"], Block.INVALIDATION, Block.INVALIDATION.value
    )
    faults = reader.faults + arm_faults + trigger_faults + inv_faults
    if faults or origin is None or side is None or action is None or authority is None:
        return PlanRefusal(tuple(faults))
    plan = PlanSpec(
        origin=origin,
        lineage_id=texts["lineage_id"],
        symbol=texts["symbol"],
        side=side,
        action=action,
        authority=authority,
        arm=arm,
        trigger_all=trigger_all,
        trigger_any=trigger_any,
        invalidation=invalidation,
        rv=texts["rv"],
        **numbers,
    )
    plan_faults = validate_plan(plan)
    return PlanRefusal(plan_faults) if plan_faults else plan


def predicate_record(pred: Predicate) -> dict[str, object]:
    """The flat record of ``pred`` (``value`` as its canonical decimal text)."""
    return {
        "kind": pred.kind.value,
        "symbol": pred.symbol,
        "source": pred.source.value,
        "tf": pred.tf.value,
        "window_s": pred.window_s,
        "op": pred.op.value,
        "value": decimal_text(pred.value),
        "unit": pred.unit.value,
        "ref": pred.ref,
    }


def plan_record(plan: PlanSpec) -> dict[str, object]:
    """The record of ``plan``; ``plan_spec_of(plan_record(plan)) == plan`` for a valid plan."""
    return {
        "origin": plan.origin.value,
        "lineage_id": plan.lineage_id,
        "symbol": plan.symbol,
        "side": plan.side.value,
        "action": plan.action.value,
        "authority": plan.authority.value,
        "created_at_ms": plan.created_at_ms,
        "activated_at_ms": plan.activated_at_ms,
        "valid_until_ms": plan.valid_until_ms,
        "max_entries": plan.max_entries,
        "arm": [predicate_record(pred) for pred in plan.arm],
        "arm_window_s": plan.arm_window_s,
        "trigger": {
            "all": [predicate_record(pred) for pred in plan.trigger_all],
            "any": [predicate_record(pred) for pred in plan.trigger_any],
        },
        "invalidation": [predicate_record(pred) for pred in plan.invalidation],
        "rv": plan.rv,
    }


def plan_id_of(plan: PlanSpec) -> str:
    """``pln_`` + 26 Crockford characters of the SHA-256 of the canonical record (plan 4.2)."""
    return content_id(PLAN_ID_PREFIX, {"v": PLAN_ID_VERSION, "plan": plan_record(plan)})


@dataclass(frozen=True, slots=True)
class AdmittedPlan:
    """A valid plan with its id and the symbols whose events concern it."""

    plan_id: str
    spec: PlanSpec
    symbols: frozenset[str]


def admit_plan(plan: PlanSpec) -> AdmittedPlan | PlanRefusal:
    """The plan with its id when it is well formed; otherwise every fault."""
    faults = validate_plan(plan)
    if faults:
        return PlanRefusal(faults)
    return AdmittedPlan(plan_id_of(plan), plan, plan.symbols())


# ---------------------------------------------------------------------------------------------
# Grounding of price levels (plan 6.6: on a tick, inside PERCENT_PRICE, near the mark)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PriceGround:
    """What a price level of one symbol is checked against.

    ``band_low`` and ``band_high`` are the PERCENT_PRICE band (None when the venue has none);
    ``max_entry_deviation`` is ``ai.grounding.max_entry_deviation`` (a fraction of the mark).
    """

    tick: Decimal
    band_low: Decimal | None
    band_high: Decimal | None
    mark: Decimal
    max_entry_deviation: Decimal

    def __post_init__(self) -> None:
        if self.tick <= 0 or self.mark <= 0 or not 0 < self.max_entry_deviation < 1:
            raise ValueError("a tick and a mark above zero, a deviation in (0, 1)")


def _price_fault(value: Decimal, ground: PriceGround) -> FaultCode | None:
    """Exact in fractions, whatever the decimal context of the caller."""
    price, mark = Fraction(value), Fraction(ground.mark)
    if price % Fraction(ground.tick) != 0:
        return FaultCode.PRICE_OFF_TICK
    low, high = ground.band_low, ground.band_high
    if (low is not None and value < low) or (high is not None and value > high):
        return FaultCode.PRICE_OUTSIDE_BAND
    if abs(price - mark) > Fraction(ground.max_entry_deviation) * mark:
        return FaultCode.PRICE_FAR_FROM_MARK
    return None


def grounding_faults(plan: PlanSpec, grounds: Mapping[str, PriceGround]) -> tuple[Fault, ...]:
    """Every price level of ``plan`` that is not grounded in its symbol (``grounds`` by symbol)."""
    faults: list[Fault] = []
    for block, preds in plan.blocks():
        for index, pred in enumerate(preds):
            if pred.unit is not PredicateUnit.PRICE:
                continue
            where = f"{block.value}[{index}].value"
            ground = grounds.get(plan.symbol if pred.symbol == NONE else pred.symbol)
            code = (
                FaultCode.PRICE_UNGROUNDED if ground is None else _price_fault(pred.value, ground)
            )
            if code is not None:
                faults.append(Fault(code, where))
    return tuple(faults)


# ---------------------------------------------------------------------------------------------
# The B2 plan form (brain_outputs.Trigger), migrated into TV v1 (HB-01)
# ---------------------------------------------------------------------------------------------


class B2Trigger(Protocol):
    """The fields of one ``brain_outputs.Trigger`` (B2's closed trigger vocabulary)."""

    @property
    def kind(self) -> str: ...
    @property
    def direction(self) -> str: ...
    @property
    def level(self) -> str: ...
    @property
    def price_source(self) -> str: ...
    @property
    def confirm(self) -> str: ...
    @property
    def timeframe(self) -> str: ...
    @property
    def ratio_min(self) -> str: ...
    @property
    def btc_state(self) -> str: ...
    @property
    def funding_min(self) -> str: ...
    @property
    def funding_max(self) -> str: ...
    @property
    def start_min(self) -> int: ...
    @property
    def end_min(self) -> int: ...


@dataclass(frozen=True, slots=True)
class B2Migration:
    """The TV v1 form of a B2 trigger list.

    ``predicates`` go into TRIGGER.all. ``window_start_min`` and ``window_end_min`` are the
    intersection of every TIME_WINDOW (minutes after the pack's ``as_of``; ``window_end_min`` None
    when the list has none): the plan is activated at the start and is valid until the end at
    the latest.
    """

    predicates: tuple[Predicate, ...]
    window_start_min: int
    window_end_min: int | None


_B2_CROSS_OPS: Final = MappingProxyType(
    {"ABOVE": PredicateOp.CROSS_UP, "BELOW": PredicateOp.CROSS_DOWN}
)
_B2_SOURCES: Final = MappingProxyType({"LAST": PriceSource.LAST, "MARK": PriceSource.MARK})
_B2_TOUCH: Final = "TOUCH"
_B2_FRAMES: Final = MappingProxyType(
    {"1m": BarFrame.M1, "5m": BarFrame.M5, "15m": BarFrame.M15, "1h": BarFrame.H1}
)
"""``brain_outputs.VolumeFrame`` to the bar frame V1 reads (NONE has none)."""


def _flat(
    kind: PredicateKind,
    op: PredicateOp,
    value: Decimal,
    unit: PredicateUnit,
    *,
    ref: str = NONE,
) -> Predicate:
    """A predicate on the plan's own symbol with no price source, timeframe or window."""
    return Predicate(kind, NONE, PriceSource.NONE, BarFrame.NONE, 0, op, value, unit, ref)


def _b2_decimal(text: str) -> Decimal | None:
    if len(text) > VALUE_TEXT_MAX or _DECIMAL_TEXT.fullmatch(text) is None:
        return None
    return Decimal(text)


def _b2_cross(trigger: B2Trigger) -> tuple[Predicate, ...] | FaultCode:
    op, source = _B2_CROSS_OPS.get(trigger.direction), _B2_SOURCES.get(trigger.price_source)
    level = _b2_decimal(trigger.level)
    if op is None or source is None or level is None:
        return FaultCode.B2_FIELD
    if trigger.confirm != _B2_TOUCH:
        return FaultCode.CONFIRM_NOT_BOUND
    cross = Predicate(
        PredicateKind.PRICE_CROSS,
        NONE,
        source,
        BarFrame.NONE,
        0,
        op,
        level,
        PredicateUnit.PRICE,
        NONE,
    )
    return (cross,)


def _b2_volume(trigger: B2Trigger) -> tuple[Predicate, ...] | FaultCode:
    """V1 GE ``ratio_min`` over one bar of the B2 timeframe (PLAN amendment LR-1). B2's
    VOLUME_RATIO compares the bar's quote volume with the median quote volume of the 60 closed
    bars before it, which is V1's baseline (``plan_eval.BASELINE_BARS``, OP7's VR_60): one
    meaning of the word, migrated and never forked (HB-01)."""
    frame, ratio = _B2_FRAMES.get(trigger.timeframe), _b2_decimal(trigger.ratio_min)
    if frame is None or ratio is None:
        return FaultCode.B2_FIELD
    volume = Predicate(
        PredicateKind.VOLUME_RATIO,
        NONE,
        PriceSource.NONE,
        frame,
        frame.milliseconds // MS_PER_S,
        PredicateOp.GE,
        ratio,
        PredicateUnit.RATIO,
        NONE,
    )
    return (volume,)


def _b2_btc(trigger: B2Trigger) -> tuple[Predicate, ...] | FaultCode:
    state = trigger.btc_state
    if state == "CALM":
        return (_flat(PredicateKind.BTC_CALM, PredicateOp.IS, STATE_IS, PredicateUnit.STATE),)
    if state == "NO_SHOCK":
        return tuple(
            _flat(
                PredicateKind.BTC_SHOCK, PredicateOp.IS, STATE_IS_NOT, PredicateUnit.STATE, ref=ref
            )
            for ref in B2_SHOCK_REFS
        )
    if state in B2_SHOCK_REFS:
        return (
            _flat(
                PredicateKind.BTC_SHOCK, PredicateOp.IS, STATE_IS, PredicateUnit.STATE, ref=state
            ),
        )
    return FaultCode.B2_FIELD


def _b2_funding(trigger: B2Trigger) -> tuple[Predicate, ...] | FaultCode:
    low, high = _b2_decimal(trigger.funding_min), _b2_decimal(trigger.funding_max)
    if low is None or high is None or low > high:
        return FaultCode.B2_FIELD
    unit = PredicateUnit.FRACTION
    return (
        _flat(PredicateKind.FUNDING, PredicateOp.GE, low, unit),
        _flat(PredicateKind.FUNDING, PredicateOp.LE, high, unit),
    )


_B2_TRANSLATIONS: Final = MappingProxyType(
    {
        "PRICE_CROSS": _b2_cross,
        "VOLUME_RATIO": _b2_volume,
        "BTC_STATE": _b2_btc,
        "FUNDING_RANGE": _b2_funding,
    }
)
_B2_TIME_WINDOW: Final = "TIME_WINDOW"


def migrate_b2_triggers(triggers: Sequence[B2Trigger]) -> B2Migration | PlanRefusal:
    """The TV v1 predicates of a B2 trigger list, or every fault (HB-01: one vocabulary).

    PRICE_CROSS becomes P1 (ABOVE = CROSS_UP; a bar-close confirm is refused until OP6 binds its
    filter); VOLUME_RATIO becomes V1 GE ratio_min with tf the B2 timeframe and window_s one bar
    of it (the median of the 60 closed bars before it, PLAN amendment LR-1); BTC_STATE CALM
    becomes S2, SHOCK_UP and SHOCK_DOWN become S1 IS with that ref, NO_SHOCK becomes NOT S1 for
    both refs; FUNDING_RANGE becomes D1 GE min and D1 LE max (FRACTION); TIME_WINDOW narrows the
    activation. Every predicate is validated for TRIGGER.all.
    """
    preds: list[Predicate] = []
    faults: list[Fault] = []
    start, end = 0, None
    for index, trigger in enumerate(triggers):
        where = f"triggers[{index}]"
        if trigger.kind == _B2_TIME_WINDOW:
            start = max(start, trigger.start_min)
            end = trigger.end_min if end is None else min(end, trigger.end_min)
            continue
        translate = _B2_TRANSLATIONS.get(trigger.kind)
        result = FaultCode.B2_KIND_UNKNOWN if translate is None else translate(trigger)
        if isinstance(result, FaultCode):
            faults.append(Fault(result, where))
            continue
        for pred in result:
            faults += validate_predicate(pred, Block.ALL, where)
            preds.append(pred)
    if end is not None and start >= end:
        faults.append(Fault(FaultCode.B2_EMPTY_WINDOW, "triggers"))
    if faults:
        return PlanRefusal(tuple(faults))
    return B2Migration(tuple(preds), start, end)
