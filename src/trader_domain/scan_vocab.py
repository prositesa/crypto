"""The closed vocabulary of the universe scan: tiers, scan families, shortlist reasons, surge kinds
and outcomes, feature states and value labels, the missed-opportunity reasons, and the ids ``srg_``
and ``shl_`` (L0).

"Which words does the scanner record with, so that a surge, a shortlist change or a missed move
means the same thing in the scout, in core, in the journal and in a replay?" The answers are
closed ``StrEnum`` sets; a member is appended, never renamed or removed.

* ``Tier``: the stream tiers of plan section 4.1 (U scout universe, C core universe, W warm, H hot).
* ``ScanFamily``: the four quota families of the hot set and of the brain candidates (crypto
  perpetuals, TradFi, COIN-M, quarterlies). ``scan_family_of`` maps the Phase 3
  ``ContractFamily`` onto them by a total table; ``UNKNOWN`` (and any family appended later that
  no row names) maps to None: such a contract is never scanned for entry.
* ``ShortlistAction`` and ``ShortlistReason``: why a symbol entered, left or was kept out of the
  hot set.
* ``SurgeKind`` (PUMP, DUMP) and ``SurgeOutcome`` (OPEN, TRADED, SKIPPED).
* ``FeatureState``: OK, INSUFFICIENT_DATA (warm-up), STALE (input older than its age bound),
  MISSING (no input). A value that is not OK never counts as present.
* ``ValueLabel``: the honesty labels of plan law L15.
* ``DonchianToken``: the closed token set of the S5 DONCHIAN_BREAK state (LR-2, LR-10 2(d)): UP,
  DOWN and INSIDE, plus UNKNOWN when the token cannot be formed. The refs of S5 are UP and DOWN
  only; INSIDE is a known token, never a ref.
* The closed-bar candle and bar primitives of OP7-C knowledge part 1 (NIS-C00 7.0 A, W5-P04 =
  VSA-P0 + HS1-P01; zero-weight DATA, measurements only): ``BarState`` (OK, INSUFFICIENT warm-up,
  UNKNOWN hygiene void), ``CandleColour``, ``CandleSize`` (DOJI, SMALL, LONG, XLONG: predicates, a
  bar may meet several or none), ``CandleShape`` (UMBRELLA, INV_UMBRELLA), ``RangeClass``
  (NARROW, NORMAL, WIDE), ``CloseClass`` (LOW, MID, HIGH) and ``BarDirection``. They are this
  project's classes with the card's numbers, never TradeGuider's (VSA-P0 condition).
* The bar context of OP7-C knowledge part 6 (NIS-C01 7.0 B, primary T1; zero-weight DATA, read at
  the evaluated bar s from the closed bars up to s - 1): ``MarketContext`` (CTX_UP, CTX_DN, RANGE,
  NEITHER), ``ExtensionArm`` (the EXT components measured here: RSI, EMA_GAP) and ``MajorTrend``
  (MAJ_UP, MAJ_DN, MAJ_FLAT from the last completed higher-timeframe bar).
* The open-interest conventions of OP7-C knowledge part 7 (B4-R04; zero-weight DATA):
  ``OiScope`` (AGG, PERP_ONLY, fixed per underlying), ``OiBucketStamp`` (START, END: what an
  openInterestHist stamp marks, declared by the caller), ``OiReadingState`` (OK, NO_TRADE,
  INSUFFICIENT), ``OiChangeClass`` (RISING, FALLING, FLAT by the rank q) and ``OiExclusion``
  (DELIVERY_DRAIN, NEW_LISTING, LIQ).
* ``MissReason`` and ``MissGroup``: the FULL closed list of task OP14, pinned and append-only from
  this task on (law PLN-8), so every later task records with it. The OP14 table first, in its
  order; then NO_ROUTE (P10 AMENDMENT 2, multi-venue routing at FIRE) and GATE_REFUSED and
  GUARD_BLOCKED (P10 AMENDMENT 3, the safe box; counted on LIVE only, ``LIVE_ONLY_MISS_REASONS``).
  RISK_REJECTED carries the risk code in the record, not in the reason.
* Ids (GLOSSARY 2.13 formula, ``canonical_json.content_id``): ``surge_id_of`` gives ``srg_`` + 26
  Crockford characters of the SHA-256 of {v, symbol, kind, first qualifying E}; one move of one
  symbol has one id in every process (OP14 O-1: exactly one record per symbol and move).
  ``shortlist_change_id_of`` gives ``shl_`` from {v, as_of, symbol, action, reason}.

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), section 4.1 (tiers, hot
    membership), 4.2 (scan_vocab.py), task OP7 (scan_vocab.MissReason holds the full closed list of
    OP14), task OP14 (the MissReason table), task OP0 law PLN-8 (pinned and append-only), law L15
    (labels), P10 AMENDMENT 2 (NO_ROUTE) and AMENDMENT 3 (GATE_REFUSED, GUARD_BLOCKED, LIVE only);
    GLOSSARY.md 2.13 (ids).
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Decision taken here: a COIN-M
    delivery contract is in the COINM family (its user group is "COIN-M" and its margin asset is
    the coin), not in QUARTERLY.
    OP7-C (S5 producer): ``DonchianToken`` appended, LR-2 and LR-10 item 2(d).
    OP7-C knowledge part 1: the bar primitive enums appended (BATCH-3.md 7.0 A, BATCH-5.md 6.4,
    BATCH-2.md VSA-P0 and HS1-P01, CANON.md E11).
    OP7-C knowledge part 6: the NIS-C01 context enums appended (BATCH-3.md 7.0 B); BarState
    UNKNOWN now says that a bar beside a series bar at the same open time is refused, not voided
    (review r3b).
    OP7-C knowledge part 7: the B4-R04 open-interest enums appended (BATCH-4.md B4-R04); BarState
    UNKNOWN now says that a bar opening strictly between s - 1 and s voids a context reading
    (review r4d, option (a)).

Pure L0: no I/O, no clock, no randomness.
"""

from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import TypeAdapter, ValidationError

from trader_domain.canonical_json import CONTENT_ID_CHARS, content_id
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import Symbol

ID_SCHEME_VERSION: Final = 1
"""The ``v`` of every hashed scan id object. A change of the inputs of an id is a new version."""
SURGE_ID_PREFIX: Final = "srg_"
SHORTLIST_ID_PREFIX: Final = "shl_"
MAX_TIME_MS: Final = 2**63 - 1
"""Engineering bound, no document id: the largest exchange time accepted in an id."""

_CROCKFORD_CLASS: Final = "[0-9A-HJKMNP-TV-Z]"
SURGE_ID_PATTERN: Final = f"^{SURGE_ID_PREFIX}{_CROCKFORD_CLASS}{{{CONTENT_ID_CHARS}}}$"
SHORTLIST_ID_PATTERN: Final = f"^{SHORTLIST_ID_PREFIX}{_CROCKFORD_CLASS}{{{CONTENT_ID_CHARS}}}$"

_SYMBOL: Final = TypeAdapter(Symbol)


# ---------------------------------------------------------------------------------------------
# Tiers and families
# ---------------------------------------------------------------------------------------------


class Tier(StrEnum):
    """The stream tiers of plan section 4.1; the value is the plan's letter."""

    UNIVERSE = "U"
    """Scout: every pair, the all-market arrays and kline_1m, scan-grade float decode."""
    CORE = "C"
    """Core, Phase 3: every pair, strict decode."""
    WARM = "W"
    """Core: entry-eligible pairs, partial depth kept raw, strict decode on demand."""
    HOT = "H"
    """Core: at most ``hot.max_symbols`` pairs with per-symbol strict streams."""


class ScanFamily(StrEnum):
    """The quota families of ``select_hot`` and ``brain_candidates`` (plan 4.1 and OP7)."""

    CRYPTO = "CRYPTO"
    TRADFI = "TRADFI"
    COINM = "COINM"
    QUARTERLY = "QUARTERLY"


SCAN_FAMILY_OF: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: ScanFamily.CRYPTO,
        ContractFamily.TRADIFI_PERPETUAL: ScanFamily.TRADFI,
        ContractFamily.COIN_M_PERPETUAL: ScanFamily.COINM,
        ContractFamily.COIN_M_DELIVERY: ScanFamily.COINM,
        ContractFamily.QUARTERLY_DELIVERY: ScanFamily.QUARTERLY,
    }
)
"""ContractFamily -> ScanFamily. UNKNOWN has no row on purpose (fail closed)."""


def scan_family_of(family: ContractFamily) -> ScanFamily | None:
    """The scan family of a Phase 3 contract family; None for UNKNOWN or any unlisted family.

    Raises:
        TypeError: ``family`` is not a ``ContractFamily``.
    """
    value: object = family
    if not isinstance(value, ContractFamily):
        raise TypeError("family must be a ContractFamily")
    return SCAN_FAMILY_OF.get(value)


# ---------------------------------------------------------------------------------------------
# Shortlist (hot set) changes
# ---------------------------------------------------------------------------------------------


class ShortlistAction(StrEnum):
    """What happened to a symbol at one ``select_hot`` evaluation."""

    ADDED = "ADDED"
    REMOVED = "REMOVED"
    SKIPPED = "SKIPPED"


class ShortlistReason(StrEnum):
    """Why a symbol entered, left or was kept out of the hot set (plan 4.1)."""

    PIN = "PIN"
    """Entered as a pin (BTCUSDT, ETHUSDT, a position, an admitted plan, a watch symbol)."""
    ALARM = "ALARM"
    """Entered on a surge alarm."""
    TOP_RANK = "TOP_RANK"
    """Entered after ``rank_enter`` ranks held for ``enter_after_ms``."""
    OUT_OF_TOP = "OUT_OF_TOP"
    """Left after ``leave_after_ms`` outside the top ``rank_leave`` with no plan and no position."""
    INELIGIBLE = "INELIGIBLE"
    """Left (or kept out) because it is not eligible or its family is not known."""
    SESSION_CLOSED = "SESSION_CLOSED"
    """A TradFi symbol left (or was kept out) because its session is closed."""
    EVICTED = "EVICTED"
    """Left to make room for an alarm or a better ranked entrant."""
    CHURN = "CHURN"
    """Kept out by the churn cap (``max_adds_per_s`` in any 1000 ms)."""
    FAMILY_MAX = "FAMILY_MAX"
    """Kept out by its family's maximum (TradFi, COIN-M, quarterly)."""
    FULL = "FULL"
    """Kept out: the set is full and no member may be evicted for it."""


# ---------------------------------------------------------------------------------------------
# Surges
# ---------------------------------------------------------------------------------------------


class SurgeKind(StrEnum):
    """The direction of a surge: the sign of its 60 s return."""

    PUMP = "PUMP"
    DUMP = "DUMP"


class SurgeOutcome(StrEnum):
    """Where a SurgeRecord stands: OPEN until it is TRADED or SKIPPED with a MissReason."""

    OPEN = "OPEN"
    TRADED = "TRADED"
    SKIPPED = "SKIPPED"


# ---------------------------------------------------------------------------------------------
# Feature states and labels
# ---------------------------------------------------------------------------------------------


class FeatureState(StrEnum):
    """The state of one feature or ranking component; anything but OK is not a value."""

    OK = "OK"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    """Warm-up: not enough history yet (the plan's warm-up UNKNOWN)."""
    STALE = "STALE"
    """The input is older than its age bound."""
    MISSING = "MISSING"
    """There is no input at all."""


class ValueLabel(StrEnum):
    """Honesty labels (plan law L15): what a number is, never what we wish it were."""

    EXACT = "EXACT"
    SCAN_GRADE = "SCAN_GRADE"
    """A float feature of the scout's scan decode (dimensionless; plan 4.1 tier U)."""
    APPROXIMATE = "APPROXIMATE"
    SAMPLE = "SAMPLE"
    """forceOrder data: at most one print per symbol and second reaches the stream."""
    ESTIMATE = "ESTIMATE"
    MODEL_ESTIMATE = "MODEL_ESTIMATE"
    PROXY = "PROXY"
    """A stand-in that is never an entry input (the !bookTicker spread)."""
    UNCALIBRATED = "UNCALIBRATED"
    """A model output before its M§72 calibration (scores, regime memberships)."""


# ---------------------------------------------------------------------------------------------
# State tokens
# ---------------------------------------------------------------------------------------------


class DonchianToken(StrEnum):
    """The token of S5 DONCHIAN_BREAK for one closed bar of one timeframe (LR-2, LR-10 2(d)).

    Close-based, never wick-based; the channel is the 20 closed bars before the evaluated bar
    (``regime_v1.DONCHIAN_BARS``), never the evaluated bar itself.
    """

    UP = "UP"
    """The close is strictly above the highest high of the channel."""
    DOWN = "DOWN"
    """The close is strictly below the lowest low of the channel."""
    INSIDE = "INSIDE"
    """Neither: a known token that reads FALSE for both refs."""
    UNKNOWN = "UNKNOWN"
    """The token cannot be formed (warm-up, a missing bar, a forming bar, mixed series)."""


# ---------------------------------------------------------------------------------------------
# Closed-bar candle and bar primitives (OP7-C knowledge part 1; zero-weight DATA)
# ---------------------------------------------------------------------------------------------


class BarState(StrEnum):
    """Whether the primitives of one closed bar could be formed (NIS-C00 7.0 A data hygiene)."""

    OK = "OK"
    INSUFFICIENT = "INSUFFICIENT"
    """Warm-up: the input's history starts too late for the reference window."""
    UNKNOWN = "UNKNOWN"
    """Void: the evaluated bar is absent, or it or a bar of its reference window is missing (a
    gap), forming, of another symbol or timeframe, or not a trade bar, where that bar takes the
    series' slot. A bar of another symbol or kind beside a series bar at the same open time is not
    voided but refused (ValueError: open times must be strictly ascending; review r3b). A context
    reading (``bar_context`` at s) is void too when any bar opens strictly between s - 1 and s, as
    that bar voids ``bar_primitives`` at s (review r4d, option (a))."""


class CandleColour(StrEnum):
    """NIS-C00 7.0 A: white if C > O, black if C < O, neither when they are equal."""

    WHITE = "WHITE"
    BLACK = "BLACK"
    NEITHER = "NEITHER"


class CandleSize(StrEnum):
    """NIS-C00 7.0 A size classes. Each is a predicate of its own: a bar may meet several (LONG
    and XLONG) or none."""

    DOJI = "DOJI"
    SMALL = "SMALL"
    LONG = "LONG"
    XLONG = "XLONG"


class CandleShape(StrEnum):
    """NIS-C00 7.0 A shared shapes."""

    UMBRELLA = "UMBRELLA"
    INV_UMBRELLA = "INV_UMBRELLA"


class RangeClass(StrEnum):
    """W5-P04: the percentile of the bar's true range among the 20 bars before it."""

    NARROW = "NARROW"
    """At most 0.2."""
    NORMAL = "NORMAL"
    WIDE = "WIDE"
    """At least 0.8."""


class CloseClass(StrEnum):
    """W5-P04: where the bar closes, from the close location in use (CLV_TR on a jump bar, CLV
    otherwise)."""

    LOW = "LOW"
    """Close location at most 0.33."""
    MID = "MID"
    HIGH = "HIGH"
    """Close location at least 0.67."""


class BarDirection(StrEnum):
    """W5-P04: the close against the close of the bar before."""

    UP = "UP"
    DOWN = "DOWN"
    UNCHANGED = "UNCHANGED"


# ---------------------------------------------------------------------------------------------
# Bar context (OP7-C knowledge part 6, NIS-C01; zero-weight DATA)
# ---------------------------------------------------------------------------------------------


class MarketContext(StrEnum):
    """NIS-C01 7.0 B, primary T1: the context at the evaluated bar s, from the closed bars up to
    s - 1 only. CTX_UP and CTX_DN exclude each other; RANGE needs neither of them."""

    CTX_UP = "CTX_UP"
    """(C[s-1] - C[s-8]) / ATRr >= 1.0 and C[s-1] > EMA20[s-1]."""
    CTX_DN = "CTX_DN"
    """(C[s-1] - C[s-8]) / ATRr <= -1.0 and C[s-1] < EMA20[s-1]."""
    RANGE = "RANGE"
    """Neither CTX, and the efficiency ratio over 20 bars below 0.30."""
    NEITHER = "NEITHER"
    """Neither CTX nor RANGE."""


class ExtensionArm(StrEnum):
    """NIS-C01 7.0 B: the EXT_UP / EXT_DN components measured from the bars up to s - 1. EXT_UP is
    CTX_UP with at least one of them or the pattern's high at or above the 50-bar high; that last
    component is the pattern consumer's (no pattern exists in L0). EXT_DN mirrors it."""

    RSI = "RSI"
    """RSI14 (Wilder) >= 70 on the up side, <= 30 on the down side."""
    EMA_GAP = "EMA_GAP"
    """(C[s-1] - EMA20[s-1]) / ATRr >= 2 on the up side, <= -2 on the down side."""


class MajorTrend(StrEnum):
    """NIS-C01 7.0 B: the major trend from the last completed higher-timeframe bar h only."""

    MAJ_UP = "MAJ_UP"
    """C[h] > EMA50[h] and EMA50 rising over 3 HTF bars (EMA50[h] > EMA50[h-3])."""
    MAJ_DN = "MAJ_DN"
    """C[h] < EMA50[h] and EMA50 falling over 3 HTF bars (EMA50[h] < EMA50[h-3])."""
    MAJ_FLAT = "MAJ_FLAT"
    """Neither."""


# ---------------------------------------------------------------------------------------------
# Open-interest conventions (OP7-C knowledge part 7, B4-R04; zero-weight DATA)
# ---------------------------------------------------------------------------------------------


class OiScope(StrEnum):
    """B4-R04: which contracts of one underlying an open-interest reading sums, fixed by the caller
    per underlying before any test (there is no default)."""

    AGG = "AGG"
    """The perpetual plus its delivery contracts (the quarterlies), summed in base units (Murphy's
    "total OI")."""
    PERP_ONLY = "PERP_ONLY"
    """The perpetual alone."""


class OiBucketStamp(StrEnum):
    """B4-R04: what the time stamp of an openInterestHist bucket marks, declared by the caller (no
    default). Verifying Binance's stamp against live polls is OPEN: it needs the network or the
    router."""

    START = "START"
    """The stamp is the bucket's start: the bucket ends one tape step (5 min) later."""
    END = "END"
    """The stamp is the bucket's end."""


class OiReadingState(StrEnum):
    """Whether an open-interest reading could be formed (B4-R04)."""

    OK = "OK"
    NO_TRADE = "NO_TRADE"
    """A gap or a stale poll in the OI tape (B4-R04: NO_TRADE for every OI rule): no usable
    perpetual bucket, a stale one, a missing component at t (never imputed), a gap at t - W or
    inside the trend span, a zero OI at t - W, or no forceOrder bar at t (the LIQ exclusion cannot
    be checked)."""
    INSUFFICIENT = "INSUFFICIENT"
    """Warm-up: the tape starts after t - W or after the first point of the trend span, or fewer
    complete changes (or trailing forceOrder bars) than the stated minimum lie in the window."""


class OiChangeClass(StrEnum):
    """B4-R04: the class of the change dOI_W by its rank q in its trailing 90-day distribution."""

    RISING = "RISING"
    """q >= 0.7 (the card's search range 0.6 .. 0.8)."""
    FALLING = "FALLING"
    """q <= 0.3 (the card's search range 0.4 .. 0.2)."""
    FLAT = "FLAT"
    """Neither."""


class OiExclusion(StrEnum):
    """B4-R04 exclusions: a tagged reading is excluded from every OI rule by its consumer; a tag
    never changes a measured value."""

    DELIVERY_DRAIN = "DELIVERY_DRAIN"
    """A contract of the reading is in its final 14 days before its delivery (drain, not
    direction)."""
    NEW_LISTING = "NEW_LISTING"
    """A contract of the reading is in its first 14 days after its listing."""
    LIQ = "LIQ"
    """The bar's forceOrder notional exceeds q99 of its trailing distribution: the fall in OI was
    forced."""


# ---------------------------------------------------------------------------------------------
# Missed-opportunity reasons (OP14; pinned and append-only, PLN-8)
# ---------------------------------------------------------------------------------------------


class MissGroup(StrEnum):
    """The groups of the OP14 MissReason table."""

    AUTHORITY = "AUTHORITY"
    """Authority and brains."""
    DETECTION = "DETECTION"
    """Detection and data."""
    MARKET = "MARKET"
    """Liquidity and market gates."""
    LINEAGE = "LINEAGE"
    EXECUTION = "EXECUTION"
    """Risk and execution (and, appended, routing and the safe box)."""


class MissReason(StrEnum):
    """Why a qualifying move was not traded (OP14), closed, pinned and append-only (PLN-8)."""

    # Authority and brains
    NOT_ARMED = "NOT_ARMED"
    ARMING_EXPIRED = "ARMING_EXPIRED"
    NO_AUTHORITY = "NO_AUTHORITY"
    AI_UNAVAILABLE = "AI_UNAVAILABLE"
    QUOTA = "QUOTA"
    # Detection and data
    NOT_SHORTLISTED = "NOT_SHORTLISTED"
    NOT_HOT = "NOT_HOT"
    NO_BOOK = "NO_BOOK"
    DATA_QUALITY = "DATA_QUALITY"
    DATA_GAP = "DATA_GAP"
    SCOUT_DOWN = "SCOUT_DOWN"
    ROUTER_DOWN = "ROUTER_DOWN"
    UNDETECTED = "UNDETECTED"
    # Liquidity and market gates
    BELOW_VOLUME_FLOOR = "BELOW_VOLUME_FLOOR"
    SPREAD = "SPREAD"
    LISTING_COOLDOWN = "LISTING_COOLDOWN"
    SESSION_CLOSED = "SESSION_CLOSED"
    BTC_SHOCK_VETO = "BTC_SHOCK_VETO"
    REGIME_BLOCK = "REGIME_BLOCK"
    # Lineage
    LINEAGE_OFF = "LINEAGE_OFF"
    STAGE_SIMULATION = "STAGE_SIMULATION"
    COST_GATE = "COST_GATE"
    # Risk and execution
    RISK_REJECTED = "RISK_REJECTED"
    FAST_BUDGET = "FAST_BUDGET"
    SLIPPAGE_CAP = "SLIPPAGE_CAP"
    IOC_NOT_FILLED = "IOC_NOT_FILLED"
    LATE = "LATE"
    CAPACITY = "CAPACITY"
    ALGO_SLOTS = "ALGO_SLOTS"
    MANUAL_LOCK = "MANUAL_LOCK"
    POSITION_CONFLICT = "POSITION_CONFLICT"
    MAX_POSITIONS = "MAX_POSITIONS"
    # Appended: P10 AMENDMENT 2 (multi-venue routing at FIRE)
    NO_ROUTE = "NO_ROUTE"
    # Appended: P10 AMENDMENT 3 (the safe box; counted on LIVE only)
    GATE_REFUSED = "GATE_REFUSED"
    GUARD_BLOCKED = "GUARD_BLOCKED"


MISS_REASON_GROUP: Final = MappingProxyType(
    {
        MissReason.NOT_ARMED: MissGroup.AUTHORITY,
        MissReason.ARMING_EXPIRED: MissGroup.AUTHORITY,
        MissReason.NO_AUTHORITY: MissGroup.AUTHORITY,
        MissReason.AI_UNAVAILABLE: MissGroup.AUTHORITY,
        MissReason.QUOTA: MissGroup.AUTHORITY,
        MissReason.NOT_SHORTLISTED: MissGroup.DETECTION,
        MissReason.NOT_HOT: MissGroup.DETECTION,
        MissReason.NO_BOOK: MissGroup.DETECTION,
        MissReason.DATA_QUALITY: MissGroup.DETECTION,
        MissReason.DATA_GAP: MissGroup.DETECTION,
        MissReason.SCOUT_DOWN: MissGroup.DETECTION,
        MissReason.ROUTER_DOWN: MissGroup.DETECTION,
        MissReason.UNDETECTED: MissGroup.DETECTION,
        MissReason.BELOW_VOLUME_FLOOR: MissGroup.MARKET,
        MissReason.SPREAD: MissGroup.MARKET,
        MissReason.LISTING_COOLDOWN: MissGroup.MARKET,
        MissReason.SESSION_CLOSED: MissGroup.MARKET,
        MissReason.BTC_SHOCK_VETO: MissGroup.MARKET,
        MissReason.REGIME_BLOCK: MissGroup.MARKET,
        MissReason.LINEAGE_OFF: MissGroup.LINEAGE,
        MissReason.STAGE_SIMULATION: MissGroup.LINEAGE,
        MissReason.COST_GATE: MissGroup.LINEAGE,
        MissReason.RISK_REJECTED: MissGroup.EXECUTION,
        MissReason.FAST_BUDGET: MissGroup.EXECUTION,
        MissReason.SLIPPAGE_CAP: MissGroup.EXECUTION,
        MissReason.IOC_NOT_FILLED: MissGroup.EXECUTION,
        MissReason.LATE: MissGroup.EXECUTION,
        MissReason.CAPACITY: MissGroup.EXECUTION,
        MissReason.ALGO_SLOTS: MissGroup.EXECUTION,
        MissReason.MANUAL_LOCK: MissGroup.EXECUTION,
        MissReason.POSITION_CONFLICT: MissGroup.EXECUTION,
        MissReason.MAX_POSITIONS: MissGroup.EXECUTION,
        MissReason.NO_ROUTE: MissGroup.EXECUTION,
        MissReason.GATE_REFUSED: MissGroup.EXECUTION,
        MissReason.GUARD_BLOCKED: MissGroup.EXECUTION,
    }
)
"""Every MissReason -> its OP14 group (total; a test keeps it so)."""

LIVE_ONLY_MISS_REASONS: Final = frozenset({MissReason.GATE_REFUSED, MissReason.GUARD_BLOCKED})
"""P10 AMENDMENT 3: these two are counted on LIVE only."""


def miss_group_of(reason: MissReason) -> MissGroup:
    """The OP14 group of ``reason``.

    Raises:
        TypeError: ``reason`` is not a ``MissReason``.
    """
    value: object = reason
    if not isinstance(value, MissReason):
        raise TypeError("reason must be a MissReason")
    return MISS_REASON_GROUP[value]


# ---------------------------------------------------------------------------------------------
# Ids
# ---------------------------------------------------------------------------------------------


def _symbol(value: object) -> str:
    try:
        return _SYMBOL.validate_python(value)
    except ValidationError:
        raise ValueError("not a valid exchange symbol") from None


def _time(value: object, name: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TIME_MS:
        raise ValueError(f"{name} must be an integer in 0..{MAX_TIME_MS}")
    return value


def surge_id_of(symbol: str, kind: SurgeKind, first_event_ms: int) -> str:
    """``srg_`` + the content id of one move: its symbol, direction and first qualifying E.

    Raises:
        ValueError: the symbol is not an exchange symbol or the time is not a plain int.
        TypeError: ``kind`` is not a ``SurgeKind``.
    """
    kind_value: object = kind
    if not isinstance(kind_value, SurgeKind):
        raise TypeError("kind must be a SurgeKind")
    return content_id(
        SURGE_ID_PREFIX,
        {
            "v": ID_SCHEME_VERSION,
            "symbol": _symbol(symbol),
            "kind": kind_value.value,
            "first_event_ms": _time(first_event_ms, "first_event_ms"),
        },
    )


def shortlist_change_id_of(
    as_of_ms: int, symbol: str, action: ShortlistAction, reason: ShortlistReason
) -> str:
    """``shl_`` + the content id of one hot-set change at one evaluation time.

    Raises:
        ValueError: the symbol is not an exchange symbol or the time is not a plain int.
        TypeError: ``action`` or ``reason`` is not of its enum.
    """
    action_value: object = action
    reason_value: object = reason
    if not isinstance(action_value, ShortlistAction):
        raise TypeError("action must be a ShortlistAction")
    if not isinstance(reason_value, ShortlistReason):
        raise TypeError("reason must be a ShortlistReason")
    return content_id(
        SHORTLIST_ID_PREFIX,
        {
            "v": ID_SCHEME_VERSION,
            "as_of_ms": _time(as_of_ms, "as_of_ms"),
            "symbol": _symbol(symbol),
            "action": action_value.value,
            "reason": reason_value.value,
        },
    )
