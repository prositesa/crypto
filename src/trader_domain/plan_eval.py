"""The trigger evaluator: when does an admitted plan FIRE, and what stops it (L0)?

"Given what the market said up to this event, does this plan fire, wait, skip, expire or die?"
``evaluate`` answers for one plan and one event, purely: the same plan, state, tape and event give
the same ``Evaluation`` on every machine. ``run_plans`` replays a list of events over a list of
plans (goldens, the Phase 12 lab). Nothing here reads a clock: time is the exchange event time E
of each event on the exchange-corrected clock, and its receipt time on the same clock.

The inputs (``TriggerTape``): last trades, strict book tops (their mid), marks (with funding and
the next funding time), CLOSED bars (a forming bar is never stored), stream gaps, numeric facts
and state tokens published by the feature layer (with their unit and coordinates), and the guard
states. Prices are exact (``Fraction`` from ``Decimal``); ``ln`` and ``sqrt`` are never rounded
into a decision: the ``Decimal`` results, correctly rounded, are widened by one unit in the last
place and refined until the comparison is decided (``ln_vs_scaled_root``).

Semantics (plan 6.6; the readings of the trigger oracle, R-n, where the plan is silent):

* Three-valued logic (Kleene). UNKNOWN is a missing input, an input older than its max age
  (never a cross side: R-2), unfinished warm-up, an undecided comparison, or a state token outside
  its kind's closed vocabulary (a producer's fail-closed UNKNOWN included). In ARM or TRIGGER,
  UNKNOWN never fires.
* R-1 Edge: a plan fires only on the FALSE-to-TRUE step of its whole TRIGGER between two
  evaluations; UNKNOWN in between breaks the edge, and a plan activated while TRUE waits for
  FALSE first. At the start of a judged stretch (the first evaluation after activation, or after
  the ARM window opened) the TRIGGER counts as FALSE when a PRICE_CROSS of its ALL part, or every
  member of an ANY group made only of crosses, was FALSE at the previous evaluation (at
  activation: a known side with no gap after it, however old), so a cross on the first evaluated
  event fires whatever was evaluated before it; any other TRIGGER waits for a FALSE first.
  ``max_entries`` is 1: the first FIRE ends the plan.
* R-2 CROSS_UP and CROSS_DOWN are TRUE exactly at the observation that takes the price from one
  side of the level to the other, relative to the side known at activation. A known side on a
  continuous stream does not age: the slot is UNKNOWN only while no side is known (no
  observation yet, or a gap after the one that gave it), else TRUE at its own crossing
  observation and FALSE at every other evaluation, however long the stream was silent. After a
  gap of the stream the side is forgotten: the first observation sets it, never counts as a
  cross, and is a MISSED_GAP when it lies on the other side; a gap at or after the observation
  that gave the side at activation counts so too, whenever it arrived. A late observation (older
  than the stream's newest) is kept for windows and never counts as a cross.
* R-3 A window reference is the last observation with E <= t - w (no interpolation).
* R-4 A plan EXPIREs at the first event with max(E, receipt) >= valid_until (exclusive) and stays
  expired; an event with E before the activation is not evaluated.
* R-5 INVALIDATION (pre-entry ANY): TRUE kills the plan and beats a fire on the same event;
  UNKNOWN SUSPENDS this event (no fire, the edge memory becomes UNKNOWN, the ARM's value is not
  used).
* R-6 Every evaluation where the ARM is TRUE opens the TRIGGER window until E + arm_window_s;
  outside it the TRIGGER is not judged and the edge memory is cleared. Every block (ARM included)
  is read at every evaluation, so a cross is consumed at its own observation and never counted
  later.
* R-7 Guards on an edge of an ENTRY, in order; the first that fails gives SKIP with its code and
  consumes the edge: G1 data verdicts (symbol and global), G2 execution state, G3 flat, a known
  receipt clock (CLOCK_UNKNOWN), G4 ``max(E, receipt) < valid_until - plans.fire_margin_ms``, G5
  the AdaptView cell not OFF, G6 BTC shock against the side (non-BTC symbols: the down latch
  vetoes LONG, the up latch SHORT, an unknown or stale state both), G7 the liquidity pre-check,
  G8 the cost gate ``TP1 >= kappa x C_rt`` and ``C_rt <= 0.25 x d_stop``, G9 the authority (an
  arming's coverage for a code rule, valid at the receipt too) and G10 the timeframe rule. A
  REDUCE or CLOSE passes only the clock and G4 (plan L3: it never waits for a brain, data, a trip
  or an arming; reduce-only and the delivery cutoff are exactly when it must go).
* The S1 token of the tape is OP7's BtcState, or SHOCK_BOTH while both latches hold
  (``btc_shock_token``); S1 and S2 are read for one 1m bar plus the grace, a state of a timeframe
  for one bar of it plus the grace, any other state for 2 h.
* Decisions carry the event's ``seq``; SKIP and FIRE are stamped with the plan's ``rv`` and the
  cell's ``adapt_set_id`` (T-SEQ-09). ``decisions_digest`` is the SHA-256 of the canonical rows
  ``[seq, plan_id, kind, code, rv, adapt_set_id]``.

Decisions taken here where the oracle is lenient (fail closed; each pinned by a test): a missing
cost (G8) or a missing timeframe verdict (G10) SKIPs an entry; a bar series whose newest closed
bar is older than one bar plus ``bar_grace_ms`` is UNKNOWN; a next funding time already past is
UNKNOWN; a late observation never counts as a cross; two gaps in a row keep the side from before
the first.

Lead readings of 2026-10-29 (PLAN amendment LR-7 items 1 and 4 as corrected by LR-10), part 1:

* A LOWER-BOUND fact decides only what its bound b proves, in every block: ``GE x`` is TRUE when
  ``b >= x`` and UNKNOWN otherwise; ``LE x`` is FALSE when ``b > x`` and UNKNOWN otherwise. V6
  LIQ_FLOW is always a lower bound (a SAMPLE); V5 DEPTH is one unless its ``FactUpdate`` says
  ``exact``, and then it is read as any level. A FALSE or a TRUE drawn from the bound alone would
  fail open (in an INVALIDATION a FALSE means "do not kill").
* C5 EVENT_WINDOW is read against a calendar that states the end of its coverage
  (``PlanContext.covered_until_ms``): with no coverage, or at and after its end, both ``IS 1`` and
  ``IS 0`` are UNKNOWN; an empty calendar with future coverage IS outside every window.
* An observation at or before the plan's activation only updates a cross slot's side; it never
  counts as a cross (it can enter the in-order log after the slot's first evaluation).
* The BTC state's max age is at most ``MAX_BTC_STATE_AGE_MS``.

Lead readings, part 2 (PLAN amendment LR-5 with LR-10 item 4 (a) and (b); LR-7 item 4 (a)):

* LR-5, the stale-symbol cross cadence: a cross side does not age (R-1, R-2), so whether a
  cross on an illiquid symbol fires never depends on what was evaluated during its silence (a
  clock tick, a GLOBAL state, the S1/S2 republish). Every LEVEL read keeps its max age: P2, P3's
  newest endpoint (its window reference has none, R-3), V4, the marks, the facts and the states.
  Its safety rests on the CONTINUITY RULE of OP4 and OP11: every loss of continuity of a source
  is published as a gap, and G1 judges a silent symbol's health at the fire. So LR-10 item 4 (b)
  binds the wiring: plan_eval is not wired into the TriggerEngine until the OP4 continuity tests
  and OP11's demotion-gap test are green.
* LR-7 item 4 (a): a fact is read in the unit it was published in, and between BPS and FRACTION
  through the exact factor 10,000 (``BPS_PER_UNIT``) when the predicate's kind takes both units
  (among the kinds read from a fact, V7 OI_CHANGE alone; D1 FUNDING takes both but is read from
  the mark row); every other unit mismatch is UNKNOWN. The lower-bound rule applies to the value
  so read.

Owner document: the Phase 10-11 plan of 2026-10-15 (``.cache/p10-design/PLAN.md``) section 6.6
    (semantics, implicit guards G1-G10), 6.6b (coverage), 4.2 (``plan_eval``), L7 (determinism),
    L10 (Fraction oracles) and lane E of task OP6; its amendment 1 (authority); the trigger
    oracle's readings R-1..R-9 (``.cache/p10-design/oracles/README.md``).
Filled in: Phase 10 (AR-P-10), lane E of task OP6 (2026-10-23); review round 2 (2026-10-23):
    the edge at the start of a judged stretch, gaps before the first evaluation, the ARM read at
    every evaluation, reduces past G1, G2 and G5, closed state vocabularies, the BTC state's age
    and both latches, the fire margin as a parameter. ``intent_of_plan`` and the ParamSpec
    bindings of the max ages and kappa come with OP6 itself. OP6-R part 1 (2026-11-12): the
    lower-bound rule, the C5 coverage, the pre-activation observation and the BTC age's bound.
    With OP7-C (PLAN amendment LR-10 item 2 (d)): S5's closed token set UP, DOWN and INSIDE,
    INSIDE reading FALSE for both refs. OP6-R part 2b (2026-11-12): LR-5 (a cross side does not
    age) and LR-7 item 4 (a) (V7 read between BPS and FRACTION).

Pure L0: no I/O, no clock, no randomness.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final

from pydantic import Field

from trader_domain.arming import (
    ArmingParams,
    ArmingSheet,
    Authority,
    CoverageMiss,
    NotCovered,
    coverage,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.plan_intent import (
    PlanAuthority,
    PlanIntentIds,
    PlanIntentInputs,
    PlanIntentSeed,
    check_plan_entry_economics,
    check_plan_intent,
    plan_authority_kind,
)
from trader_domain.plan_vocab import (
    BPS_PER_UNIT,
    GLOBAL_SCOPE,
    MS_PER_S,
    NONE,
    STATE_IS,
    AdmittedPlan,
    BarFrame,
    Block,
    KindScope,
    PlanAction,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
)
from trader_domain.risk_inputs import authority_admissible
from trader_domain.risk_intent import (
    BUDGET_CLASS_OF,
    NEW_TRADE,
    NO_TARGET,
    REGISTERED_KIND,
    AuthorityKind,
    IntentAction,
    IntentOrigin,
    RiskBook,
    TradeIntent,
    authority_ref_valid,
)
from trader_domain.scan_vocab import DonchianToken
from trader_domain.venues import InstrumentKey, venue_of

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

BTC_REFERENCE_SYMBOL: Final = "BTCUSDT"
"""Plan 6.6 G6: the BTC filter applies to every other symbol."""
HOLDS: Final = "TRUE"
NOT_HOLDS: Final = "FALSE"
"""The tokens of a boolean state (SURGE_ALARM, COMPRESSION, BTC_CALM, CHANGE_ALARM); any other
token of such a state, UNKNOWN included, is no reading."""
DONCHIAN_TOKENS: Final = frozenset(
    token.value for token in DonchianToken if token is not DonchianToken.UNKNOWN
)
"""PLAN amendment LR-10 item 2 (d): S5 DONCHIAN_BREAK's closed token set, UP, DOWN and INSIDE
(its producer's ``scan_vocab.DonchianToken`` without the fail-closed UNKNOWN). Its refs stay UP
and DOWN; INSIDE is a known token that reads FALSE for both, so an INVALIDATION on S5 does not
suspend its plan on an INSIDE bar. UNKNOWN or any other token reads UNKNOWN."""
SHOCK_DOWN: Final = "SHOCK_DOWN"
SHOCK_UP: Final = "SHOCK_UP"
SHOCK_BOTH: Final = "SHOCK_BOTH"
"""The tape's S1 token when both of OP7's latches hold (a whipsaw): OP7 shows only the more recent
one, but its veto applies both, so the tape carries both."""
BTC_LATCHES: Final[Mapping[str, tuple[bool, bool]]] = MappingProxyType(
    {
        "CALM": (False, False),
        "NORMAL": (False, False),
        SHOCK_DOWN: (True, False),
        SHOCK_UP: (False, True),
        SHOCK_BOTH: (True, True),
    }
)
"""The S1 (BTC_SHOCK) tokens the evaluator knows, as (down latch, up latch). OP7's fail-closed
UNKNOWN, and any token not listed, is no reading: S1 predicates are UNKNOWN and G6 skips."""
BASELINE_BARS: Final = 60
"""Oracle reading V1: VOLUME_RATIO's baseline is the median quote volume of the 60 closed bars
before the window."""
COST_STOP_SHARE: Final = Fraction(1, 4)
"""Plan 6.6 G8: the round-trip cost is at most 0.25 x the stop distance."""
MIN_KAPPA: Final = Decimal(2)
MAX_KAPPA: Final = Decimal(6)
DEFAULT_KAPPA: Final = Decimal(3)
"""Plan 6.6 G8: kappa is a ParamSpec 2..6, default 3 (plain until OP6 binds it)."""
MAX_BTC_STATE_AGE_MS: Final = 70_000
"""PLAN amendment LR-10 item 3 (b): the S1 and S2 BTC state is never read older than one 1m bar
plus the grace, whatever the parameters say (a longer age lets G6 trust a stopped publisher)."""
DEFAULT_FIRE_MARGIN_MS: Final = 500
"""Plan 6.6 G4 and the OP11 key table: ``plans.fire_margin_ms`` defaults to 500."""
RETENTION_MS: Final = 18_000_000
"""Engineering bound, no document id: observations are kept for the longest window (14,400 s)
plus one hour of margin; one older observation is always kept as a window reference."""
TRIM_BATCH: Final = 4096
"""Engineering bound, no document id: old observations are dropped in batches of this size."""
BAR_KEEP: Final = 320
"""Engineering bound: the longest VOLUME_RATIO window (240 one-minute bars) plus the 60 baseline
bars, rounded up."""
LN_DIGITS: Final = (40, 80, 160, 320, 640)
"""Engineering bound, no document id: the precisions tried before a comparison of ``ln`` stays
undecided (then UNKNOWN; never seen outside a constructed case)."""
MS_PER_MIN: Final = 60_000
MS_PER_HOUR: Final = 3_600_000
MS_PER_DAY: Final = 86_400_000
DAYS_PER_WEEK: Final = 7
EPOCH_WEEKDAY_SHIFT: Final = 3
"""1970-01-01 was a Thursday (ISO 4): ``(day + 3) % 7 + 1`` is the ISO weekday."""
SECONDS_PER_SIGMA_STEP: Final = 60
"""Plan 6.6 P3: ``z = r_w / (sigma_60 x sqrt(w / 60))``."""
_MEDIAN_PAIR: Final = (BASELINE_BARS // 2 - 1, BASELINE_BARS // 2)


class Tri(StrEnum):
    """The three values of plan 6.6."""

    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


class PlanStatus(StrEnum):
    """Where a plan stands; only WAITING is evaluated."""

    WAITING = "WAITING"
    FIRED = "FIRED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


class DecisionKind(StrEnum):
    """Plan 4.2's decisions, plus MISSED_GAP (plan 6.6) as a recorded note."""

    WAIT = "WAIT"
    FIRE = "FIRE"
    SKIP = "SKIP"
    EXPIRE = "EXPIRE"
    INVALIDATE = "INVALIDATE"
    SUSPEND = "SUSPEND"
    MISSED_GAP = "MISSED_GAP"


class SkipCode(StrEnum):
    """Why an edge was skipped (the implicit guards G1-G10 of plan 6.6)."""

    G1_DATA = "G1_DATA"
    G2_EXEC = "G2_EXEC"
    G3_NOT_FLAT = "G3_NOT_FLAT"
    CLOCK_UNKNOWN = "CLOCK_UNKNOWN"
    G4_MARGIN = "G4_MARGIN"
    G5_CELL_OFF = "G5_CELL_OFF"
    G6_BTC_UNKNOWN = "G6_BTC_UNKNOWN"
    G6_BTC_SHOCK = "G6_BTC_SHOCK"
    G7_LIQUIDITY = "G7_LIQUIDITY"
    G8_COST = "G8_COST"
    G9_UNKNOWN_LINEAGE = "G9_UNKNOWN_LINEAGE"
    G9_EXCLUDED = "G9_EXCLUDED"
    G9_DISARMED = "G9_DISARMED"
    G9_DISARM_ALL = "G9_DISARM_ALL"
    G9_NOT_ARMED = "G9_NOT_ARMED"
    G9_ARMING_EXPIRED = "G9_ARMING_EXPIRED"
    G10_TIMEFRAME = "G10_TIMEFRAME"


_COVERAGE_SKIPS: Final = MappingProxyType(
    {
        CoverageMiss.UNKNOWN_LINEAGE: SkipCode.G9_UNKNOWN_LINEAGE,
        CoverageMiss.EXCLUDED: SkipCode.G9_EXCLUDED,
        CoverageMiss.DISARMED: SkipCode.G9_DISARMED,
        CoverageMiss.DISARM_ALL: SkipCode.G9_DISARM_ALL,
        CoverageMiss.NOT_ARMED: SkipCode.G9_NOT_ARMED,
    }
)


class GuardName(StrEnum):
    """The guard states the evaluator reads (each TRUE or FALSE, held until the next update).

    DATA_OK is the Phase 3 SymbolVerdict (and, at GLOBAL scope, the global verdict); EXEC_OK the
    SymbolExecState of P5 (not frozen, quarantined, manual-locked, reduce-only, in the delivery
    cutoff or TradFi-closed); FLAT one-way flat on the symbol; LIQ_OK P4 amendment 1's liquidity
    pre-check (the SAME function as P4's); TF_OK the timeframe and cost rule (K11).
    """

    DATA_OK = "DATA_OK"
    EXEC_OK = "EXEC_OK"
    FLAT = "FLAT"
    LIQ_OK = "LIQ_OK"
    TF_OK = "TF_OK"


class FactName(StrEnum):
    """The numeric inputs the feature layer publishes: the input-fact kinds and SIGMA_60."""

    HOUR_TO_DATE = "HOUR_TO_DATE"
    RANGE_POSITION = "RANGE_POSITION"
    BOOK_IMBALANCE = "BOOK_IMBALANCE"
    DEPTH = "DEPTH"
    LIQ_FLOW = "LIQ_FLOW"
    OI_CHANGE = "OI_CHANGE"
    BASIS = "BASIS"
    BREADTH = "BREADTH"
    LIQ_CLUSTER_DIST = "LIQ_CLUSTER_DIST"
    SIGMA_60 = "SIGMA_60"


class CellState(StrEnum):
    """The AdaptView cell of the plan's lineage (learning task LE5): OFF stops every fire."""

    ON = "ON"
    OFF = "OFF"


_STATE_AGE_KINDS: Final = frozenset({PredicateKind.BREADTH, PredicateKind.LIQ_CLUSTER_DIST})
"""Numeric STATE-group kinds: read at the state max age (they change at bar close)."""
_BTC_STATE_KINDS: Final = frozenset({PredicateKind.BTC_SHOCK, PredicateKind.BTC_CALM})
"""The BTC states of task OP7 (S1 and S2), read at ``btc_state_max_age_ms``."""
ALWAYS_LOWER_BOUND_KINDS: Final = frozenset({PredicateKind.LIQ_FLOW})
"""V6: a sample of the liquidations, so its fact is a lower bound whatever its publisher says."""
EXACT_OR_LOWER_BOUND_KINDS: Final = frozenset({PredicateKind.DEPTH})
"""V5: a lower bound of the depth unless its fact is published ``exact``."""
_BPS_AND_FRACTION: Final = frozenset({PredicateUnit.BPS, PredicateUnit.FRACTION})
"""PLAN amendment LR-7 item 4 (a): the two units a fact is read across, through the exact factor
``BPS_PER_UNIT``, for a kind whose rule takes both (among the kinds read from a fact, V7
OI_CHANGE alone; D1 FUNDING takes both but is read from the mark row)."""


# ---------------------------------------------------------------------------------------------
# Parameters and context
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TriggerParams:
    """Max ages, the G4 fire margin and the G8 kappa (plain until OP6 and OP11 bind them).

    The source, fact and state ages are the trigger oracle's defaults. ``state_max_age_ms`` (2 h)
    is for a state published without a timeframe; a state of a timeframe is read for one bar
    plus ``bar_grace_ms``, like the bars. ``btc_state_max_age_ms`` (engineering bound, no document
    id) is the S1 and S2 BTC state's: one 1m bar plus the grace (plan 6.6: states change at a bar
    close, and OP7 evaluates the BTC state at every mid), so G6 never trusts a stopped publisher.
    ``fire_margin_ms`` is the key ``plans.fire_margin_ms`` (default 500, OP11; class H): no plan
    author can lower it.

    Raises:
        ValueError: an age that is not a positive int, a BTC state age above
            ``MAX_BTC_STATE_AGE_MS``, a fire margin that is not an int >= 0, or kappa outside
            2..6.
    """

    last_max_age_ms: int = 5_000
    mid_max_age_ms: int = 2_000
    mark_max_age_ms: int = 3_000
    book_max_age_ms: int = 1_000
    fact_max_age_ms: int = 60_000
    state_max_age_ms: int = 7_200_000
    btc_state_max_age_ms: int = MAX_BTC_STATE_AGE_MS
    bar_grace_ms: int = 10_000
    fire_margin_ms: int = DEFAULT_FIRE_MARGIN_MS
    kappa: Decimal = DEFAULT_KAPPA

    def __post_init__(self) -> None:
        ages = (
            self.last_max_age_ms,
            self.mid_max_age_ms,
            self.mark_max_age_ms,
            self.book_max_age_ms,
            self.fact_max_age_ms,
            self.state_max_age_ms,
            self.btc_state_max_age_ms,
            self.bar_grace_ms,
        )
        loose: tuple[object, ...] = ages
        if any(type(age) is not int for age in loose) or min(ages) <= 0:
            raise ValueError("every max age is a positive int")
        if self.btc_state_max_age_ms > MAX_BTC_STATE_AGE_MS:
            raise ValueError("the BTC state max age is at most 70,000 ms")
        margin: object = self.fire_margin_ms
        if type(margin) is not int or self.fire_margin_ms < 0:
            raise ValueError("the fire margin is an int >= 0")
        if not MIN_KAPPA <= self.kappa <= MAX_KAPPA:
            raise ValueError("kappa lies in 2..6")

    def source_age_ms(self, source: PriceSource) -> int:
        """The max age of an observation of ``source`` read as a level (P2, P3's newest
        endpoint); a cross side has none (PLAN amendment LR-5)."""
        if source is PriceSource.LAST:
            return self.last_max_age_ms
        if source is PriceSource.MID:
            return self.mid_max_age_ms
        return self.mark_max_age_ms

    def state_age_ms(self, kind: PredicateKind, frame: BarFrame) -> int:
        """The max age of a state of ``kind`` published at ``frame``."""
        if kind in _BTC_STATE_KINDS:
            return self.btc_state_max_age_ms
        if frame is not BarFrame.NONE:
            return frame.milliseconds + self.bar_grace_ms
        return self.state_max_age_ms


DEFAULT_TRIGGER_PARAMS: Final = TriggerParams()
DEFAULT_ARMING_PARAMS: Final = ArmingParams()


@dataclass(frozen=True, slots=True)
class AdaptCell:
    """The AdaptView answer for the plan's lineage: the cell state and the adapt set in force."""

    state: CellState
    adapt_set_id: str


@dataclass(frozen=True, slots=True)
class CostFacts:
    """The G8 inputs at the planned quantity, all as fractions of the entry price.

    ``round_trip_cost`` is C_rt: fees in and out at the real commission rate, the book walk on
    both sides and the expected funding over the hold (PM-6).

    Raises:
        ValueError: a negative value.
    """

    tp1_distance: Decimal
    round_trip_cost: Decimal
    stop_distance: Decimal

    def __post_init__(self) -> None:
        if min(self.tp1_distance, self.round_trip_cost, self.stop_distance) < 0:
            raise ValueError("cost facts are not negative")


@dataclass(frozen=True, slots=True)
class CoverageFacts:
    """What G9 needs to ask ``arming.coverage``: the sheets, the catalogue and the symbol's
    family and cluster names (as the pack names them)."""

    sheets: tuple[ArmingSheet, ...]
    catalogue: frozenset[str]
    family: str
    cluster: str
    params: ArmingParams = DEFAULT_ARMING_PARAMS


@dataclass(frozen=True, slots=True)
class EventWindow:
    """One interval of the static event calendar (C5): start inclusive, end exclusive.

    Raises:
        ValueError: ``start_ms >= end_ms``.
    """

    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        if not 0 <= self.start_ms < self.end_ms:
            raise ValueError("an event window has start < end")


@dataclass(frozen=True, slots=True)
class VirtualRuleAuthority:
    """An actual registered BACKTEST assumption, never a live ArmingSheet.

    Core binds this original PlanAuthority and native instrument to the registered
    BACKTEST job. PAPER/SIMULATION keep their original evaluator paths. This DATA
    cannot authenticate an issuer or replace the later original financial gate.
    """

    book: RiskBook
    kind: AuthorityKind
    authority: PlanAuthority
    key: InstrumentKey
    family: ContractFamily

    def __post_init__(self) -> None:
        if (
            self.book is not RiskBook.BACKTEST
            or self.kind is not AuthorityKind.LAB_ASSUMED_ARMED
            or not authority_admissible(self.book, self.kind)
            or not authority_ref_valid(self.authority.reference, self.kind)
            or self.authority.registered.kind.value != REGISTERED_KIND[self.kind]
            or self.authority.coverage is not None
        ):
            raise ValueError(
                "virtual rule authority retains the original registered BACKTEST grant"
            )


@dataclass(frozen=True, slots=True)
class PlanContext:
    """Everything one plan's evaluation needs besides the tape and the event.

    ``calendar`` is the static event calendar of C5 and ``covered_until_ms`` the end (exclusive)
    of what it covers: C5 is UNKNOWN at and after it, and always when it is None (no calendar was
    given, so "outside every window" is not known).

    Raises:
        ValueError: a coverage end that is neither None nor a non-negative int.
    """

    cell: AdaptCell
    cost: CostFacts | None
    coverage: CoverageFacts
    calendar: tuple[EventWindow, ...] = ()
    params: TriggerParams = DEFAULT_TRIGGER_PARAMS
    covered_until_ms: int | None = None
    virtual_rule_authority: Annotated[
        VirtualRuleAuthority | None, Field(exclude_if=lambda value: value is None)
    ] = None

    def __post_init__(self) -> None:
        covered = self.covered_until_ms
        loose: object = covered
        if covered is not None and (type(loose) is not int or covered < 0):
            raise ValueError("the calendar's coverage end is None or a non-negative int")


# ---------------------------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------------------------


def _check_head(seq: int, exch_ms: int, receipt_ms: int | None) -> None:
    numbers: tuple[object, ...] = (seq, exch_ms)
    receipt: object = receipt_ms
    if any(type(value) is not int for value in numbers) or exch_ms < 0:
        raise ValueError("an event has an int seq and a non-negative int exchange time")
    if receipt is not None and type(receipt) is not int:
        raise ValueError("a receipt time is an int or None (unknown clock offset)")


def _check_prices(*prices: Decimal) -> None:
    loose: tuple[object, ...] = prices
    if not all(isinstance(price, Decimal) for price in loose):
        raise TypeError("a price is a Decimal")
    if any(not price.is_finite() or price <= 0 for price in prices):
        raise ValueError("a price is a finite Decimal above zero")


@dataclass(frozen=True, slots=True)
class LastTrade:
    """A strict trade of the hot lane: one LAST observation."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    symbol: str
    price: Decimal

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)
        _check_prices(self.price)


@dataclass(frozen=True, slots=True)
class BookTop:
    """A book top; only a STRICT top (the hot lane's own bookTicker) gives a MID and a SPREAD."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    symbol: str
    bid: Decimal
    ask: Decimal
    strict: bool

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)
        _check_prices(self.bid, self.ask)


@dataclass(frozen=True, slots=True)
class MarkUpdate:
    """A mark-price row: mark (a MARK observation), index, funding rate and next funding time."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    symbol: str
    mark: Decimal
    index: Decimal
    funding_rate: Decimal
    next_funding_ms: int

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)
        _check_prices(self.mark, self.index)
        if not self.funding_rate.is_finite():
            raise ValueError("a funding rate is finite")


@dataclass(frozen=True, slots=True)
class BarUpdate:
    """A kline push; only a CLOSED bar (``closed``, kline x = true) is ever read."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    symbol: str
    frame: BarFrame
    open_ms: int
    close_ms: int
    quote_volume: Decimal
    taker_buy_quote: Decimal
    closed: bool

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)
        if self.frame is BarFrame.NONE or not self.open_ms < self.close_ms:
            raise ValueError("a bar has a timeframe and open < close")
        if not 0 <= self.taker_buy_quote <= self.quote_volume:
            raise ValueError("0 <= taker buy quote <= quote volume")


@dataclass(frozen=True, slots=True)
class StreamGap:
    """A gap or a resubscribe of the symbol's streams of the named sources."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    symbol: str
    sources: frozenset[PriceSource]

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)


@dataclass(frozen=True, slots=True)
class FactUpdate:
    """A numeric fact of the feature layer at its coordinates (scope, timeframe, window).

    ``exact`` says the value is the true value and not a lower bound of it. Only V5 DEPTH reads
    it (task OP2's DepthFact.exact): a DEPTH fact published without it is a lower bound, the
    fail-closed default. V6 LIQ_FLOW is a lower bound whatever the flag says; every other fact is
    a level.

    Raises:
        ValueError: a value that is not finite, or an ``exact`` that is not a bool.
    """

    seq: int
    exch_ms: int
    receipt_ms: int | None
    scope: str
    fact: FactName
    frame: BarFrame
    window_s: int
    value: Decimal
    unit: PredicateUnit
    exact: bool = False

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)
        if not self.value.is_finite():
            raise ValueError("a fact value is finite")
        flag: object = self.exact
        if type(flag) is not bool:
            raise ValueError("a fact's exact flag is a bool")


@dataclass(frozen=True, slots=True)
class StateUpdate:
    """A state token of a STATE-group kind or C6 (``TRUE``, ``SHOCK_DOWN``, ``UP``)."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    scope: str
    kind: PredicateKind
    frame: BarFrame
    token: str

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)


@dataclass(frozen=True, slots=True)
class GuardUpdate:
    """A guard state (TRUE or FALSE) of a symbol or of the GLOBAL scope."""

    seq: int
    exch_ms: int
    receipt_ms: int | None
    scope: str
    guard: GuardName
    holds: bool

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)


@dataclass(frozen=True, slots=True)
class ClockTick:
    """A tick of the exchange-corrected clock: every plan is looked at (expiry, clock kinds)."""

    seq: int
    exch_ms: int
    receipt_ms: int | None

    def __post_init__(self) -> None:
        _check_head(self.seq, self.exch_ms, self.receipt_ms)


type TriggerEvent = (
    LastTrade
    | BookTop
    | MarkUpdate
    | BarUpdate
    | StreamGap
    | FactUpdate
    | StateUpdate
    | GuardUpdate
    | ClockTick
)


def touched_symbols(event: TriggerEvent) -> frozenset[str] | None:
    """The symbols an event concerns; None when it concerns every plan (a GLOBAL input or a
    clock tick); empty for a forming bar, which is never read."""
    if isinstance(event, ClockTick):
        return None
    if isinstance(event, FactUpdate | StateUpdate | GuardUpdate):
        return None if event.scope == GLOBAL_SCOPE else frozenset({event.scope})
    if isinstance(event, BarUpdate) and not event.closed:
        return frozenset()
    return frozenset({event.symbol})


# ---------------------------------------------------------------------------------------------
# The tape
# ---------------------------------------------------------------------------------------------

type Observation = tuple[int, Fraction]
"""An observation: its exchange time and its exact price."""


class _Stream:
    """The observations of one (symbol, source): all of them by E, and the in-order log; the
    number of gaps seen and the latest E of one."""

    __slots__ = ("es", "gaps", "last_gap_ms", "log_base", "log_es", "log_prices", "prices")

    def __init__(self) -> None:
        self.es: list[int] = []
        self.prices: list[Fraction] = []
        self.log_es: list[int] = []
        self.log_prices: list[Fraction] = []
        self.log_base = 0
        self.gaps = 0
        self.last_gap_ms: int | None = None

    def gap(self, exch_ms: int) -> None:
        """Count a gap or a resubscribe at ``exch_ms``."""
        self.gaps += 1
        if self.last_gap_ms is None or exch_ms > self.last_gap_ms:
            self.last_gap_ms = exch_ms

    def add(self, exch_ms: int, price: Fraction) -> None:
        index = bisect_right(self.es, exch_ms)
        self.es.insert(index, exch_ms)
        self.prices.insert(index, price)
        if not self.log_es or exch_ms >= self.log_es[-1]:
            self.log_es.append(exch_ms)
            self.log_prices.append(price)
        self._trim()

    def _trim(self) -> None:
        horizon = self.es[-1] - RETENTION_MS
        old = bisect_left(self.es, horizon) - 1
        if old >= TRIM_BATCH:
            del self.es[:old], self.prices[:old]
        old_log = bisect_left(self.log_es, horizon) - 1
        if old_log >= TRIM_BATCH:
            del self.log_es[:old_log], self.log_prices[:old_log]
            self.log_base += old_log

    def at_or_before(self, exch_ms: int) -> Observation | None:
        index = bisect_right(self.es, exch_ms) - 1
        return None if index < 0 else (self.es[index], self.prices[index])

    @property
    def log_total(self) -> int:
        return self.log_base + len(self.log_es)

    def log_count_through(self, exch_ms: int) -> int:
        return self.log_base + bisect_right(self.log_es, exch_ms)

    def log_from(self, consumed: int) -> list[Observation]:
        start = max(consumed - self.log_base, 0)
        return list(zip(self.log_es[start:], self.log_prices[start:], strict=True))


@dataclass(frozen=True, slots=True)
class _Top:
    exch_ms: int
    bid: Fraction
    ask: Fraction
    strict: bool


@dataclass(frozen=True, slots=True)
class _Mark:
    exch_ms: int
    mark: Fraction
    index: Fraction
    rate: Fraction
    next_funding_ms: int


@dataclass(frozen=True, slots=True)
class ClosedBar:
    """A closed bar as the tape keeps it: its times and its quote volumes."""

    open_ms: int
    close_ms: int
    quote_volume: Fraction
    taker_buy_quote: Fraction


def closed_bar_condition(
    pred: Predicate,
    bars: Sequence[ClosedBar],
    now_ms: int,
    *,
    bar_grace_ms: int,
) -> Tri:
    """The original V1/V2 closed-bar reader, shared by plans and code-rule setup.

    Future closes never enter the supplied window. The existing tape already
    supplies that prefix; callers with original closed Candles use this same body.
    """
    if pred.kind not in (PredicateKind.VOLUME_RATIO, PredicateKind.TAKER_IMBALANCE):
        raise ValueError("closed_bar_condition reads original V1 or V2 predicates")
    bars = tuple(bar for bar in bars if bar.close_ms <= now_ms)
    frame_ms = pred.tf.milliseconds
    if not bars or now_ms - bars[-1].close_ms > frame_ms + bar_grace_ms:
        return Tri.UNKNOWN
    value = Fraction(pred.value)
    if pred.kind is PredicateKind.TAKER_IMBALANCE:
        last = bars[-1]
        if last.quote_volume == 0:
            return Tri.UNKNOWN
        imbalance = (2 * last.taker_buy_quote - last.quote_volume) / last.quote_volume
        return _compare(imbalance, pred.op, value)
    count = pred.window_s * MS_PER_S // frame_ms
    if len(bars) < count + BASELINE_BARS:
        return Tri.UNKNOWN
    baseline = sorted(bar.quote_volume for bar in bars[-count - BASELINE_BARS : -count])
    median = (baseline[_MEDIAN_PAIR[0]] + baseline[_MEDIAN_PAIR[1]]) / 2
    if median == 0:
        return Tri.UNKNOWN
    recent = sum((bar.quote_volume for bar in bars[-count:]), Fraction(0))
    return _compare(recent / (count * median), pred.op, value)


@dataclass(frozen=True, slots=True)
class _Fact:
    exch_ms: int
    value: Fraction
    unit: PredicateUnit
    exact: bool


@dataclass(frozen=True, slots=True)
class _Token:
    exch_ms: int
    token: str


@dataclass(frozen=True, slots=True)
class _Guard:
    exch_ms: int
    holds: bool


type _FactKey = tuple[str, FactName, BarFrame, int]
type _StateKey = tuple[str, PredicateKind, BarFrame]


class TriggerTape:
    """What the market said, as the evaluator reads it (plan 4.2: TriggerInputs).

    ``ingest`` stores one event; the readers answer for an exchange time ``t``. A newer input
    (by E) replaces an older one; a late one never replaces a newer one.
    """

    def __init__(self) -> None:
        self._streams: dict[tuple[str, PriceSource], _Stream] = {}
        self._tops: dict[str, _Top] = {}
        self._marks: dict[str, _Mark] = {}
        self._bars: dict[tuple[str, BarFrame], list[ClosedBar]] = {}
        self._facts: dict[_FactKey, _Fact] = {}
        self._states: dict[_StateKey, _Token] = {}
        self._guards: dict[tuple[str, GuardName], _Guard] = {}

    def stream(self, symbol: str, source: PriceSource) -> _Stream:
        """The observation stream of ``symbol`` and ``source`` (created empty when new)."""
        key = (symbol, source)
        found = self._streams.get(key)
        if found is None:
            found = self._streams[key] = _Stream()
        return found

    def ingest(self, event: TriggerEvent) -> None:
        """Store ``event``."""
        if isinstance(event, LastTrade):
            self.stream(event.symbol, PriceSource.LAST).add(event.exch_ms, Fraction(event.price))
        elif isinstance(event, BookTop):
            self._top(event)
        elif isinstance(event, MarkUpdate):
            self._mark(event)
        elif isinstance(event, BarUpdate):
            self._bar(event)
        elif isinstance(event, StreamGap):
            for source in sorted(event.sources):
                self.stream(event.symbol, source).gap(event.exch_ms)
        else:
            self._held(event)

    def _held(self, event: FactUpdate | StateUpdate | GuardUpdate | ClockTick) -> None:
        """Store a fact, a state or a guard (newest by E); a clock tick stores nothing."""
        if isinstance(event, FactUpdate):
            key = (event.scope, event.fact, event.frame, event.window_s)
            if _newer(self._facts.get(key), event.exch_ms):
                self._facts[key] = _Fact(
                    event.exch_ms, Fraction(event.value), event.unit, event.exact
                )
        elif isinstance(event, StateUpdate):
            state_key = (event.scope, event.kind, event.frame)
            if _newer(self._states.get(state_key), event.exch_ms):
                self._states[state_key] = _Token(event.exch_ms, event.token)
        elif isinstance(event, GuardUpdate):
            guard_key = (event.scope, event.guard)
            if _newer(self._guards.get(guard_key), event.exch_ms):
                self._guards[guard_key] = _Guard(event.exch_ms, event.holds)

    def _top(self, event: BookTop) -> None:
        bid, ask = Fraction(event.bid), Fraction(event.ask)
        if _newer(self._tops.get(event.symbol), event.exch_ms):
            self._tops[event.symbol] = _Top(event.exch_ms, bid, ask, event.strict)
        if event.strict:
            self.stream(event.symbol, PriceSource.MID).add(event.exch_ms, (bid + ask) / 2)

    def _mark(self, event: MarkUpdate) -> None:
        mark = Fraction(event.mark)
        if _newer(self._marks.get(event.symbol), event.exch_ms):
            self._marks[event.symbol] = _Mark(
                event.exch_ms,
                mark,
                Fraction(event.index),
                Fraction(event.funding_rate),
                event.next_funding_ms,
            )
        self.stream(event.symbol, PriceSource.MARK).add(event.exch_ms, mark)

    def _bar(self, event: BarUpdate) -> None:
        if not event.closed:
            return
        bars = self._bars.setdefault((event.symbol, event.frame), [])
        bar = ClosedBar(
            event.open_ms,
            event.close_ms,
            Fraction(event.quote_volume),
            Fraction(event.taker_buy_quote),
        )
        closes = [item.close_ms for item in bars]
        index = bisect_left(closes, bar.close_ms)
        if index < len(bars) and bars[index].open_ms == bar.open_ms:
            bars[index] = bar
        else:
            bars.insert(index, bar)
        if len(bars) > BAR_KEEP:
            del bars[: len(bars) - BAR_KEEP]

    def top(self, symbol: str) -> _Top | None:
        """The newest book top of ``symbol``."""
        return self._tops.get(symbol)

    def mark(self, symbol: str) -> _Mark | None:
        """The newest mark row of ``symbol``."""
        return self._marks.get(symbol)

    def closed_bars(self, symbol: str, frame: BarFrame, exch_ms: int) -> list[ClosedBar]:
        """The closed bars of ``symbol`` and ``frame`` that closed at or before ``exch_ms``."""
        bars = self._bars.get((symbol, frame), [])
        closes = [bar.close_ms for bar in bars]
        return bars[: bisect_right(closes, exch_ms)]

    def fact(self, key: _FactKey, exch_ms: int, max_age_ms: int) -> _Fact | None:
        """The fact at ``key`` if it is known at ``exch_ms`` and not older than its max age."""
        found = self._facts.get(key)
        return found if found is not None and _fresh(found.exch_ms, exch_ms, max_age_ms) else None

    def state(self, key: _StateKey, exch_ms: int, max_age_ms: int) -> str | None:
        """The state token at ``key`` if it is known at ``exch_ms`` and fresh."""
        found = self._states.get(key)
        if found is None or not _fresh(found.exch_ms, exch_ms, max_age_ms):
            return None
        return found.token

    def guard_holds(self, scope: str, guard: GuardName, exch_ms: int) -> bool:
        """True when the guard is known at ``exch_ms`` and holds (a guard is a state: no age)."""
        found = self._guards.get((scope, guard))
        return found is not None and found.exch_ms <= exch_ms and found.holds


def _newer(current: _Top | _Mark | _Fact | _Token | _Guard | None, exch_ms: int) -> bool:
    return current is None or current.exch_ms <= exch_ms


def _fresh(seen_ms: int, exch_ms: int, max_age_ms: int) -> bool:
    return seen_ms <= exch_ms and exch_ms - seen_ms <= max_age_ms


# ---------------------------------------------------------------------------------------------
# Exact comparisons of ln and sqrt
# ---------------------------------------------------------------------------------------------


def _sign(value: Fraction) -> int:
    return (value > 0) - (value < 0)


def _ulp(value: Decimal, digits: int) -> Fraction:
    exponent = value.adjusted() if value else 0
    return Fraction(10) ** (exponent - digits + 1)


def _ln_interval(x: Fraction, digits: int) -> tuple[Fraction, Fraction]:
    context = Context(prec=digits, rounding=ROUND_HALF_EVEN)
    top = context.ln(Decimal(x.numerator))
    bottom = context.ln(Decimal(x.denominator))
    centre = Fraction(top) - Fraction(bottom)
    error = _ulp(top, digits) + _ulp(bottom, digits)
    return centre - error, centre + error


def _root_interval(scale: Fraction, square: Fraction, digits: int) -> tuple[Fraction, Fraction]:
    context = Context(prec=digits, rounding=ROUND_HALF_EVEN)
    root = context.sqrt(Decimal(square.numerator * square.denominator))
    error = _ulp(root, digits)
    low = max((Fraction(root) - error) / square.denominator, Fraction(0))
    high = (Fraction(root) + error) / square.denominator
    return (scale * low, scale * high) if scale >= 0 else (scale * high, scale * low)


def ln_vs_scaled_root(x: Fraction, scale: Fraction, square: Fraction) -> int | None:
    """The sign of ``ln(x) - scale x sqrt(square)``, decided exactly; None if still undecided.

    ``ln`` and ``sqrt`` of integers come from ``decimal`` (correctly rounded) and are widened by
    one unit in the last place, at ``LN_DIGITS`` precisions in turn. ``ln(x)`` of a rational
    ``x != 1`` is transcendental, so only ``x == 1`` with a zero right side can be equal, and that
    case is decided first.

    Raises:
        ValueError: ``x <= 0`` or ``square < 0``.
    """
    if x <= 0 or square < 0:
        raise ValueError("ln needs x > 0 and sqrt a square >= 0")
    if scale == 0 or square == 0:
        return _sign(x - 1)
    if x == 1:
        return -_sign(scale)
    for digits in LN_DIGITS:
        low, high = _ln_interval(x, digits)
        root_low, root_high = _root_interval(scale, square, digits)
        if low > root_high:
            return 1
        if high < root_low:
            return -1
    return None


# ---------------------------------------------------------------------------------------------
# Plan state and decisions
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CrossMemory:
    """What a PRICE_CROSS slot remembers: the known side (+1 above, -1 below, 0 unknown), the
    stream's gap count it has seen, whether it waits for the first observation after a gap (and
    the side before it), how many in-order observations it has consumed, and its value at the
    last evaluation (at activation for a new slot)."""

    slot: str
    side: int
    gap_count: int
    after_gap: bool
    side_before_gap: int
    consumed: int
    value: Tri


@dataclass(frozen=True, slots=True)
class PlanState:
    """The evaluator's memory of one plan."""

    status: PlanStatus = PlanStatus.WAITING
    previous: Tri | None = None
    arm_until_ms: int | None = None
    entries: int = 0
    crosses: tuple[CrossMemory, ...] = ()


INITIAL_STATE: Final = PlanState()


@dataclass(frozen=True, slots=True)
class Decision:
    """One decision about one plan at one event (``seq``).

    ``code`` is the SkipCode of a SKIP and ``<kind>#<slot>`` of a MISSED_GAP; ``authority`` is the
    arming that covered a FIRE of a code rule (None for a brain plan, whose ``dec_`` covers it).
    """

    seq: int
    plan_id: str
    kind: DecisionKind
    code: str = ""
    rv: str = ""
    adapt_set_id: str = ""
    authority: Authority | None = None

    def row(self) -> list[object]:
        """The hashed row: ``[seq, plan_id, kind, code, rv, adapt_set_id]``."""
        return [self.seq, self.plan_id, self.kind.value, self.code, self.rv, self.adapt_set_id]


@dataclass(frozen=True, slots=True)
class Evaluation:
    """The plan's next state, the decisions of this event (empty: WAIT) and the main outcome."""

    state: PlanState
    decisions: tuple[Decision, ...]

    @property
    def outcome(self) -> DecisionKind:
        """The last decision that is not a MISSED_GAP note, or WAIT."""
        kinds = [d.kind for d in self.decisions if d.kind is not DecisionKind.MISSED_GAP]
        return kinds[-1] if kinds else DecisionKind.WAIT


def decisions_digest(decisions: Sequence[Decision]) -> str:
    """The SHA-256 (hex) of the canonical rows of ``decisions`` (plan L7)."""
    return canonical_sha256([decision.row() for decision in decisions])


# ---------------------------------------------------------------------------------------------
# Predicates
# ---------------------------------------------------------------------------------------------


def _compare(x: Fraction, op: PredicateOp, value: Fraction) -> Tri:
    if op is PredicateOp.GE:
        return Tri.TRUE if x >= value else Tri.FALSE
    return Tri.TRUE if x <= value else Tri.FALSE


def _compare_bound(bound: Fraction, op: PredicateOp, value: Fraction) -> Tri:
    """What a LOWER BOUND of the true value proves: ``GE value`` when the bound reaches it,
    ``not LE value`` when the bound is above it, and nothing else."""
    if op is PredicateOp.GE:
        return Tri.TRUE if bound >= value else Tri.UNKNOWN
    return Tri.FALSE if bound > value else Tri.UNKNOWN


def _is_lower_bound(kind: PredicateKind, fact: _Fact) -> bool:
    if kind in ALWAYS_LOWER_BOUND_KINDS:
        return True
    return kind in EXACT_OR_LOWER_BOUND_KINDS and not fact.exact


def _fact_value(pred: Predicate, fact: _Fact) -> Fraction | None:
    """The fact's value in the unit of ``pred``, or None when it has no reading in it.

    The published unit is read as is; a BPS fact is read by a FRACTION predicate through
    division by 10,000 and a FRACTION fact by a BPS predicate through multiplication, exactly,
    when the predicate's kind takes both units (PLAN amendment LR-7 item 4 (a)). Any other unit
    mismatch, of V7 too, has no reading.
    """
    if fact.unit is pred.unit:
        return fact.value
    if {fact.unit, pred.unit} != _BPS_AND_FRACTION or not pred.rule.units >= _BPS_AND_FRACTION:
        return None
    if pred.unit is PredicateUnit.BPS:
        return fact.value * BPS_PER_UNIT
    return fact.value / BPS_PER_UNIT


def _of_sign(sign: int | None, op: PredicateOp) -> Tri:
    if sign is None:
        return Tri.UNKNOWN
    holds = sign >= 0 if op is PredicateOp.GE else sign <= 0
    return Tri.TRUE if holds else Tri.FALSE


def _all_of(values: Sequence[Tri]) -> Tri:
    if Tri.FALSE in values:
        return Tri.FALSE
    return Tri.UNKNOWN if Tri.UNKNOWN in values else Tri.TRUE


def _any_of(values: Sequence[Tri]) -> Tri:
    if Tri.TRUE in values:
        return Tri.TRUE
    return Tri.UNKNOWN if Tri.UNKNOWN in values else Tri.FALSE


def _clock_value(kind: PredicateKind, exch_ms: int) -> Fraction:
    if kind is PredicateKind.MINUTE_OF_HOUR:
        return Fraction(exch_ms % MS_PER_HOUR // MS_PER_MIN)
    if kind is PredicateKind.HOUR_OF_DAY:
        return Fraction(exch_ms % MS_PER_DAY // MS_PER_HOUR)
    if kind is PredicateKind.DAY_OF_WEEK:
        return Fraction((exch_ms // MS_PER_DAY + EPOCH_WEEKDAY_SHIFT) % DAYS_PER_WEEK + 1)
    return Fraction(MS_PER_HOUR - exch_ms % MS_PER_HOUR, MS_PER_S)


_BOOLEAN_TOKENS: Final = MappingProxyType({HOLDS: True, NOT_HOLDS: False})
_STATE_TOKENS: Final[Mapping[PredicateKind, frozenset[str]]] = MappingProxyType(
    {PredicateKind.DONCHIAN_BREAK: DONCHIAN_TOKENS}
)
"""The kinds whose closed token set is wider than their refs; every other kind with a ref reads
only its refs as known tokens (the S3 and C6 producers also publish a fail-closed UNKNOWN, which
reads UNKNOWN like any token outside the refs)."""


def _token_holds(pred: Predicate, token: str) -> bool | None:
    """Whether the published ``token`` is the state ``pred`` names; None when the token is no
    reading of the kind (UNKNOWN, or outside the kind's closed vocabulary).

    S1 holds for the latch its ref names (both latch in SHOCK_BOTH); a ref-less state is a
    boolean (TRUE or FALSE); a state with a ref compares within the kind's closed token set,
    its pinned refs unless ``_STATE_TOKENS`` names a wider one (S5: INSIDE is FALSE for UP and
    for DOWN).
    """
    if pred.kind is PredicateKind.BTC_SHOCK:
        latches = BTC_LATCHES.get(token)
        if latches is None:
            return None
        down, up = latches
        return up if pred.ref == SHOCK_UP else down
    if pred.ref == NONE:
        return _BOOLEAN_TOKENS.get(token)
    tokens = _STATE_TOKENS.get(pred.kind, pred.rule.refs)
    return token == pred.ref if token in tokens else None


_OBSERVATION_SOURCES: Final = MappingProxyType(
    {LastTrade: PriceSource.LAST, BookTop: PriceSource.MID, MarkUpdate: PriceSource.MARK}
)
"""The source whose observation each event type carries."""


class _Pass:
    """One evaluation of one plan: reads the tape and collects the slot memories and notes."""

    def __init__(
        self,
        plan: AdmittedPlan,
        state: PlanState,
        tape: TriggerTape,
        event: TriggerEvent,
        context: PlanContext,
    ) -> None:
        self.plan = plan
        self.tape = tape
        self.event = event
        self.now = event.exch_ms
        self.crosses = {memory.slot: memory for memory in state.crosses}
        self.priors: dict[str, Tri] = {}
        """Each cross slot's value at the previous evaluation (at activation for a new slot)."""
        self.notes: list[Decision] = []
        self.params = context.params
        self.calendar = context.calendar
        self.covered_until_ms = context.covered_until_ms

    def block(self, block: Block, preds: Sequence[Predicate]) -> list[Tri]:
        values: list[Tri] = []
        for index, pred in enumerate(preds):
            fallback = _Pass.state if pred.op is PredicateOp.IS else _Pass.fact
            read = _READERS.get(pred.kind, fallback)
            values.append(read(self, f"{block.slot_prefix}{index}", pred))
        return values

    def symbol_of(self, pred: Predicate) -> str:
        if pred.rule.scope is KindScope.MARKET:
            return GLOBAL_SCOPE
        return self.plan.spec.symbol if pred.symbol == NONE else pred.symbol

    # -- prices -------------------------------------------------------------------------------

    def fresh_last(self, stream: _Stream, source: PriceSource) -> Observation | None:
        found = stream.at_or_before(self.now)
        if found is None or self.now - found[0] > self.params.source_age_ms(source):
            return None
        return found

    def price(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        stream = self.tape.stream(self.symbol_of(pred), pred.source)
        last = self.fresh_last(stream, pred.source)
        if last is None:
            return Tri.UNKNOWN
        value = Fraction(pred.value)
        if pred.kind is PredicateKind.PRICE_LEVEL:
            return _compare(last[1], pred.op, value)
        reference = stream.at_or_before(self.now - pred.window_s * MS_PER_S)
        if reference is None:
            return Tri.UNKNOWN
        ratio = last[1] / reference[1]
        if pred.unit is PredicateUnit.BPS:
            return _of_sign(ln_vs_scaled_root(ratio, value / BPS_PER_UNIT, Fraction(1)), pred.op)
        key = (self.symbol_of(pred), FactName.SIGMA_60, BarFrame.NONE, 0)
        sigma = self.tape.fact(key, self.now, self.params.fact_max_age_ms)
        if sigma is None or sigma.value <= 0:
            return Tri.UNKNOWN
        square = Fraction(pred.window_s, SECONDS_PER_SIGMA_STEP)
        return _of_sign(ln_vs_scaled_root(ratio, value * sigma.value, square), pred.op)

    def cross(self, slot: str, pred: Predicate) -> Tri:
        stream = self.tape.stream(self.symbol_of(pred), pred.source)
        memory = self.crosses.get(slot) or self.first_memory(slot, pred, stream)
        self.priors[slot] = memory.value
        value = self.advance(slot, pred, stream, memory)
        self.crosses[slot] = replace(self.crosses[slot], value=value)
        return value

    def advance(self, slot: str, pred: Predicate, stream: _Stream, memory: CrossMemory) -> Tri:
        """Consume the new observations of ``stream`` into ``memory`` and give the slot's value.

        An observation at or before the plan's activation only sets the side (plan 6.6: crosses
        are relative to the side at activation): it can enter the log after the slot's first
        evaluation, when its E is newer than the log's last but older than the activation.
        No observation of the log is newer than the event: ``run_plans`` ingests an event and
        evaluates every concerned plan at it, and a late observation never enters the log, so
        there is nothing to filter (PLAN amendment LR-10 item 6 (a); mutant P14 is equivalent).
        The slot is UNKNOWN only while no side is known (none yet, or a gap after it); a known
        side does not age (PLAN amendment LR-5), so an evaluation during a long silence of the
        stream reads FALSE and the next crossing observation is an edge.
        """
        level = Fraction(pred.value)
        if stream.gaps != memory.gap_count:
            before = memory.side_before_gap if memory.after_gap else memory.side
            memory = replace(
                memory, gap_count=stream.gaps, after_gap=True, side_before_gap=before, side=0
            )
        crossed = False
        wanted = 1 if pred.op is PredicateOp.CROSS_UP else -1
        activated = self.plan.spec.activated_at_ms
        for seen_ms, price in stream.log_from(memory.consumed):
            side = _sign(price - level)
            if side == 0:
                continue
            if memory.after_gap:
                if memory.side_before_gap not in {0, side}:
                    self.notes.append(self.note(DecisionKind.MISSED_GAP, f"{pred.kind}#{slot}"))
                memory = replace(memory, after_gap=False, side=side)
                continue
            if seen_ms > activated and memory.side not in {0, side} and side == wanted:
                crossed = True
            memory = replace(memory, side=side)
        memory = replace(memory, consumed=stream.log_total)
        self.crosses[slot] = memory
        if memory.after_gap or memory.side == 0:
            return Tri.UNKNOWN
        observed = _OBSERVATION_SOURCES.get(type(self.event)) is pred.source and (
            getattr(self.event, "symbol", None) == self.symbol_of(pred)
        )
        return Tri.TRUE if crossed and observed else Tri.FALSE

    def first_memory(self, slot: str, pred: Predicate, stream: _Stream) -> CrossMemory:
        """The slot as it stood at activation: the side of the last observation at or before
        it, forgotten when a gap of the stream came at or after that observation (whenever the
        gap arrived: before activation or before this first evaluation), and the slot's value
        then: FALSE with a known side, however old (PLAN amendment LR-5 and LR-3 R-1), else
        UNKNOWN."""
        activated = self.plan.spec.activated_at_ms
        found = stream.at_or_before(activated)
        side = 0 if found is None else _sign(found[1] - Fraction(pred.value))
        gapped = (
            found is not None and stream.last_gap_ms is not None and stream.last_gap_ms >= found[0]
        )
        known = side != 0 and not gapped
        return CrossMemory(
            slot=slot,
            side=0 if gapped else side,
            gap_count=stream.gaps,
            after_gap=gapped,
            side_before_gap=side if gapped else 0,
            consumed=stream.log_count_through(activated),
            value=Tri.FALSE if known else Tri.UNKNOWN,
        )

    # -- bars, book, mark ---------------------------------------------------------------------

    def bars(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        bars = self.tape.closed_bars(self.symbol_of(pred), pred.tf, self.now)
        return closed_bar_condition(pred, bars, self.now, bar_grace_ms=self.params.bar_grace_ms)

    def spread(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        top = self.tape.top(self.symbol_of(pred))
        if (
            top is None
            or not top.strict
            or not _fresh(top.exch_ms, self.now, self.params.book_max_age_ms)
        ):
            return Tri.UNKNOWN
        mid = (top.bid + top.ask) / 2
        spread_bps = (top.ask - top.bid) / mid * BPS_PER_UNIT
        return _compare(spread_bps, pred.op, Fraction(pred.value))

    def marked(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        row = self.tape.mark(self.symbol_of(pred))
        if row is None or not _fresh(row.exch_ms, self.now, self.params.mark_max_age_ms):
            return Tri.UNKNOWN
        if pred.kind is PredicateKind.FUNDING:
            scale = BPS_PER_UNIT if pred.unit is PredicateUnit.BPS else 1
            x = row.rate * scale
        elif pred.kind is PredicateKind.TIME_TO_FUNDING:
            if row.next_funding_ms < self.now:
                return Tri.UNKNOWN
            x = Fraction(row.next_funding_ms - self.now, MS_PER_S)
        else:
            x = (row.mark / row.index - 1) * BPS_PER_UNIT
        return _compare(x, pred.op, Fraction(pred.value))

    # -- facts and states ---------------------------------------------------------------------

    def state(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        key = (self.symbol_of(pred), pred.kind, pred.tf)
        token = self.tape.state(key, self.now, self.params.state_age_ms(pred.kind, pred.tf))
        holds = None if token is None else _token_holds(pred, token)
        if holds is None:
            return Tri.UNKNOWN
        return Tri.TRUE if holds == (pred.value == STATE_IS) else Tri.FALSE

    def fact(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        age = (
            self.params.state_age_ms(pred.kind, pred.tf)
            if pred.kind in _STATE_AGE_KINDS
            else self.params.fact_max_age_ms
        )
        key = (self.symbol_of(pred), FactName(pred.kind.value), pred.tf, pred.window_s)
        found = self.tape.fact(key, self.now, age)
        if found is None:
            return Tri.UNKNOWN
        value = _fact_value(pred, found)
        if value is None:
            return Tri.UNKNOWN
        if _is_lower_bound(pred.kind, found):
            return _compare_bound(value, pred.op, Fraction(pred.value))
        return _compare(value, pred.op, Fraction(pred.value))

    def clock(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        return _compare(_clock_value(pred.kind, self.now), pred.op, Fraction(pred.value))

    def event_window(self, slot: str, pred: Predicate) -> Tri:  # noqa: ARG002 - one shape
        covered = self.covered_until_ms
        if covered is None or self.now >= covered:
            return Tri.UNKNOWN
        inside = any(window.start_ms <= self.now < window.end_ms for window in self.calendar)
        return Tri.TRUE if inside == (pred.value == STATE_IS) else Tri.FALSE

    def note(self, kind: DecisionKind, code: str = "") -> Decision:
        return Decision(self.event.seq, self.plan.plan_id, kind, code)

    def memories(self) -> tuple[CrossMemory, ...]:
        return tuple(self.crosses[slot] for slot in sorted(self.crosses))


type _Reader = Callable[[_Pass, str, Predicate], Tri]
_READERS: Final[Mapping[PredicateKind, _Reader]] = MappingProxyType(
    {
        PredicateKind.PRICE_CROSS: _Pass.cross,
        PredicateKind.PRICE_LEVEL: _Pass.price,
        PredicateKind.RETURN: _Pass.price,
        PredicateKind.VOLUME_RATIO: _Pass.bars,
        PredicateKind.TAKER_IMBALANCE: _Pass.bars,
        PredicateKind.SPREAD: _Pass.spread,
        PredicateKind.FUNDING: _Pass.marked,
        PredicateKind.TIME_TO_FUNDING: _Pass.marked,
        PredicateKind.PREMIUM: _Pass.marked,
        PredicateKind.MINUTE_OF_HOUR: _Pass.clock,
        PredicateKind.HOUR_OF_DAY: _Pass.clock,
        PredicateKind.DAY_OF_WEEK: _Pass.clock,
        PredicateKind.TIME_TO_HOUR_CLOSE: _Pass.clock,
        PredicateKind.EVENT_WINDOW: _Pass.event_window,
    }
)
"""The reader of each kind computed from raw inputs; every other kind is a published state
(``op IS``) or a numeric fact."""


# ---------------------------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------------------------


def _general_skip(
    plan: AdmittedPlan, tape: TriggerTape, event: TriggerEvent, context: PlanContext
) -> SkipCode | None:
    """G1-G5 of an entry; a REDUCE or CLOSE passes only the clock and G4 (plan L3: it never
    waits for data, the execution state's entry block or the learning cell)."""
    spec, now, receipt = plan.spec, event.exch_ms, event.receipt_ms
    entry = spec.action is PlanAction.ENTRY
    clock_checks = (
        (receipt is not None, SkipCode.CLOCK_UNKNOWN),
        (
            receipt is not None
            and max(now, receipt) < spec.valid_until_ms - context.params.fire_margin_ms,
            SkipCode.G4_MARGIN,
        ),
    )
    if not entry:
        return next((code for holds, code in clock_checks if not holds), None)
    checks = (
        (
            tape.guard_holds(spec.symbol, GuardName.DATA_OK, now)
            and tape.guard_holds(GLOBAL_SCOPE, GuardName.DATA_OK, now),
            SkipCode.G1_DATA,
        ),
        (tape.guard_holds(spec.symbol, GuardName.EXEC_OK, now), SkipCode.G2_EXEC),
        (tape.guard_holds(spec.symbol, GuardName.FLAT, now), SkipCode.G3_NOT_FLAT),
        *clock_checks,
        (context.cell.state is not CellState.OFF, SkipCode.G5_CELL_OFF),
    )
    return next((code for holds, code in checks if not holds), None)


def btc_shock_token(state: str, *, down_latched: bool, up_latched: bool) -> str:
    """The S1 token the tape holds for one reading of task OP7's BtcState: the state's own
    token, except SHOCK_BOTH while both latches hold (OP7 shows only the more recent one)."""
    return SHOCK_BOTH if down_latched and up_latched else state


def _btc_skip(
    plan: AdmittedPlan, tape: TriggerTape, now: int, context: PlanContext
) -> SkipCode | None:
    """G6: an entry on another symbol is vetoed by the latch against its side; a missing, stale
    or unknown BTC state (OP7's fail-closed UNKNOWN included) vetoes both sides."""
    spec = plan.spec
    if spec.symbol == BTC_REFERENCE_SYMBOL:
        return None
    key = (GLOBAL_SCOPE, PredicateKind.BTC_SHOCK, BarFrame.NONE)
    token = tape.state(key, now, context.params.btc_state_max_age_ms)
    latches = None if token is None else BTC_LATCHES.get(token)
    if latches is None:
        return SkipCode.G6_BTC_UNKNOWN
    down, up = latches
    against = down if spec.side is PositionDirection.LONG else up
    return SkipCode.G6_BTC_SHOCK if against else None


def _cost_skip(context: PlanContext) -> SkipCode | None:
    cost = context.cost
    if cost is None:
        return SkipCode.G8_COST
    round_trip = Fraction(cost.round_trip_cost)
    passes = Fraction(cost.tp1_distance) >= Fraction(context.params.kappa) * round_trip and (
        round_trip <= COST_STOP_SHARE * Fraction(cost.stop_distance)
    )
    return None if passes else SkipCode.G8_COST


def _virtual_rule_cover(
    plan: AdmittedPlan,
    event: TriggerEvent,
    context: PlanContext,
    virtual: VirtualRuleAuthority,
) -> SkipCode | None:
    spec, grant = plan.spec, virtual.authority
    if (
        spec.lineage_id not in context.coverage.catalogue
        or not grant.scope.covers(spec.symbol, virtual.family, spec.side)
        or venue_of(virtual.key.segment) in grant.registered.exclude_venues
    ):
        return SkipCode.G9_NOT_ARMED
    if _event_clock(event) * NS_PER_MS >= grant.not_after(plan):
        return SkipCode.G9_ARMING_EXPIRED
    return None


def _authority(
    plan: AdmittedPlan, event: TriggerEvent, context: PlanContext
) -> Authority | SkipCode | None:
    spec = plan.spec
    if spec.authority is not AuthorityKind.ARMING:
        return None
    virtual = context.virtual_rule_authority
    if virtual is not None:
        return _virtual_rule_cover(plan, event, context, virtual)
    facts = context.coverage
    found = coverage(
        facts.sheets,
        catalogue=facts.catalogue,
        lineage_id=spec.lineage_id,
        symbol=spec.symbol,
        side=spec.side,
        now_exch_ms=event.exch_ms,
        family=facts.family,
        cluster=facts.cluster,
        params=facts.params,
    )
    if isinstance(found, NotCovered):
        return _COVERAGE_SKIPS[found.reason]
    receipt = event.exch_ms if event.receipt_ms is None else event.receipt_ms
    if max(event.exch_ms, receipt) >= found.valid_until_ms:
        return SkipCode.G9_ARMING_EXPIRED
    return found


def _entry_skip(
    plan: AdmittedPlan, tape: TriggerTape, event: TriggerEvent, context: PlanContext
) -> Authority | SkipCode | None:
    now, symbol = event.exch_ms, plan.spec.symbol
    btc = _btc_skip(plan, tape, now, context)
    if btc is not None:
        return btc
    if not tape.guard_holds(symbol, GuardName.LIQ_OK, now):
        return SkipCode.G7_LIQUIDITY
    cost = _cost_skip(context)
    if cost is not None:
        return cost
    authority = _authority(plan, event, context)
    if isinstance(authority, SkipCode):
        return authority
    if not tape.guard_holds(symbol, GuardName.TF_OK, now):
        return SkipCode.G10_TIMEFRAME
    return authority


# ---------------------------------------------------------------------------------------------
# evaluate and run_plans
# ---------------------------------------------------------------------------------------------


def _event_clock(event: TriggerEvent) -> int:
    return event.exch_ms if event.receipt_ms is None else max(event.exch_ms, event.receipt_ms)


def _armed(pass_: _Pass, state: PlanState, arm: Tri | None) -> tuple[bool, int | None]:
    """Whether the TRIGGER is judged now, and the ARM window's end after this evaluation (``arm``
    is the ARM block's value now, None for a plan without one)."""
    spec = pass_.plan.spec
    if arm is None:
        return True, state.arm_until_ms
    until = state.arm_until_ms
    if arm is Tri.TRUE:
        until = pass_.now + spec.arm_window_s * MS_PER_S
    return until is not None and pass_.now < until, until


def _edge_memory(pass_: _Pass, state: PlanState) -> Tri | None:
    """The TRIGGER's value before this evaluation, for the edge.

    Inside a judged stretch it is the value of the last evaluation. At the start of one (the
    first evaluation after activation, or after the ARM window opened) it is FALSE when the
    TRIGGER's PRICE_CROSS slots prove it was FALSE at the previous evaluation (at activation for
    the first): a cross of the ALL part was FALSE, or the ANY group holds only crosses and all
    were FALSE. A cross is TRUE only at the observation that crosses, so it cannot be a standing
    condition the plan would chase. Otherwise the value stays unknown and the plan waits for a
    FALSE first (R-1). Crosses of the ARM or the INVALIDATION say nothing about the TRIGGER.
    """
    if state.previous is not None:
        return state.previous
    spec = pass_.plan.spec
    every = _cross_priors(pass_, Block.ALL, spec.trigger_all)
    group = _cross_priors(pass_, Block.ANY, spec.trigger_any)
    only_crosses = len(group) == len(spec.trigger_any) > 0
    if Tri.FALSE in every or (only_crosses and all(value is Tri.FALSE for value in group)):
        return Tri.FALSE
    return None


def _cross_priors(pass_: _Pass, block: Block, preds: Sequence[Predicate]) -> list[Tri | None]:
    """The previous values of the PRICE_CROSS slots of ``block``."""
    return [
        pass_.priors.get(f"{block.slot_prefix}{index}")
        for index, pred in enumerate(preds)
        if pred.kind is PredicateKind.PRICE_CROSS
    ]


def _stamped(
    pass_: _Pass,
    kind: DecisionKind,
    context: PlanContext,
    code: str = "",
    authority: Authority | None = None,
) -> Decision:
    return Decision(
        pass_.event.seq,
        pass_.plan.plan_id,
        kind,
        code,
        pass_.plan.spec.rv,
        context.cell.adapt_set_id,
        authority,
    )


def _judge(
    pass_: _Pass,
    state: PlanState,
    context: PlanContext,
    triggers: tuple[list[Tri], list[Tri]],
    arm: Tri | None,
) -> Evaluation:
    """The ARM window, the edge and the guards, once the invalidation let the plan live."""
    judged, until = _armed(pass_, state, arm)
    if not judged:
        cleared = replace(state, previous=None, arm_until_ms=until, crosses=pass_.memories())
        return Evaluation(cleared, tuple(pass_.notes))
    every, group = triggers
    value = _all_of(every + ([_any_of(group)] if group else []))
    edge = _edge_memory(pass_, state) is Tri.FALSE and value is Tri.TRUE
    after = replace(state, previous=value, arm_until_ms=until, crosses=pass_.memories())
    if not edge:
        return Evaluation(after, tuple(pass_.notes))
    guard: Authority | SkipCode | None = _general_skip(pass_.plan, pass_.tape, pass_.event, context)
    if guard is None and pass_.plan.spec.action is PlanAction.ENTRY:
        guard = _entry_skip(pass_.plan, pass_.tape, pass_.event, context)
    if isinstance(guard, SkipCode):
        decision = _stamped(pass_, DecisionKind.SKIP, context, guard.value)
        return Evaluation(after, (*pass_.notes, decision))
    entries = after.entries + 1
    status = PlanStatus.FIRED if entries >= pass_.plan.spec.max_entries else PlanStatus.WAITING
    fired = replace(after, entries=entries, status=status)
    decision = _stamped(pass_, DecisionKind.FIRE, context, authority=guard)
    return Evaluation(fired, (*pass_.notes, decision))


def evaluate(
    plan: AdmittedPlan,
    state: PlanState,
    tape: TriggerTape,
    event: TriggerEvent,
    context: PlanContext,
) -> Evaluation:
    """The plan's next state and decisions at ``event``; ``tape`` already holds ``event``."""
    spec = plan.spec
    if state.status is not PlanStatus.WAITING or event.exch_ms < spec.activated_at_ms:
        return Evaluation(state, ())
    if _event_clock(event) >= spec.valid_until_ms:
        expired = replace(state, status=PlanStatus.EXPIRED)
        return Evaluation(expired, (Decision(event.seq, plan.plan_id, DecisionKind.EXPIRE),))
    touched = touched_symbols(event)
    if touched is not None and touched.isdisjoint(plan.symbols):
        return Evaluation(state, ())
    pass_ = _Pass(plan, state, tape, event, context)
    invalidation = _any_of(pass_.block(Block.INVALIDATION, spec.invalidation))
    triggers = (pass_.block(Block.ALL, spec.trigger_all), pass_.block(Block.ANY, spec.trigger_any))
    arm = _all_of(pass_.block(Block.ARM, spec.arm)) if spec.arm else None
    if invalidation is Tri.TRUE:
        dead = replace(state, status=PlanStatus.INVALIDATED, crosses=pass_.memories())
        return Evaluation(dead, (*pass_.notes, pass_.note(DecisionKind.INVALIDATE)))
    if invalidation is Tri.UNKNOWN:
        held = replace(state, previous=Tri.UNKNOWN, crosses=pass_.memories())
        return Evaluation(held, (*pass_.notes, pass_.note(DecisionKind.SUSPEND)))
    return _judge(pass_, state, context, triggers, arm)


def run_plans(
    plans: Sequence[AdmittedPlan],
    events: Iterable[TriggerEvent],
    contexts: Mapping[str, PlanContext],
) -> tuple[Decision, ...]:
    """Replay ``events`` over ``plans`` (sorted by plan id) and return every decision in order.

    A plan is handed to ``evaluate`` only when the event can change it (activated, and expiring
    or concerning one of its symbols): the same decisions as evaluating every plan each time.

    Raises:
        ValueError: two plans share an id, or a plan has no context.
    """
    waiting = sorted(plans, key=lambda plan: plan.plan_id)
    ids = [plan.plan_id for plan in waiting]
    if len(set(ids)) != len(ids) or any(plan_id not in contexts for plan_id in ids):
        raise ValueError("plans have distinct ids and one context each")
    tape = TriggerTape()
    states = dict.fromkeys(ids, INITIAL_STATE)
    decisions: list[Decision] = []
    for event in events:
        tape.ingest(event)
        touched, clock = touched_symbols(event), _event_clock(event)
        ended = False
        for plan in waiting:
            spec = plan.spec
            if event.exch_ms < spec.activated_at_ms:
                continue
            concerned = touched is None or not touched.isdisjoint(plan.symbols)
            if clock < spec.valid_until_ms and not concerned:
                continue
            result = evaluate(plan, states[plan.plan_id], tape, event, contexts[plan.plan_id])
            states[plan.plan_id] = result.state
            decisions += result.decisions
            ended = ended or result.state.status is not PlanStatus.WAITING
        if ended:
            waiting = [p for p in waiting if states[p.plan_id].status is PlanStatus.WAITING]
    return tuple(decisions)


def intent_of_plan(
    plan: AdmittedPlan,
    authority: "PlanAuthority",
    inputs: "PlanIntentInputs | PlanIntentSeed",
    ids: "PlanIntentIds",
) -> "TradeIntent":
    """The single normal plan-to-intent DATA producer (PLN-5).

    Entry economics, registered IDs and all seven original OP2 facts are explicit.
    Monetary inputs cross the existing decimal-string codec. Recorded metadata
    never changes the intent key, and no registered grant is restamped. The
    service adapter still refuses dispatch without its actual joint TX1 binding.
    """
    check_plan_intent(plan, authority, inputs, ids)
    source = inputs.template if isinstance(inputs, PlanIntentInputs) else inputs
    kind = plan_authority_kind(plan, source)
    if isinstance(inputs, PlanIntentInputs):
        fields = inputs.template.model_dump(mode="json")
    else:
        fields = inputs.economic_fields()
        fields.update(
            book=inputs.book,
            origin=IntentOrigin.AI,
            venue=inputs.instrument.segment,
            symbol=inputs.instrument.symbol,
            reference_symbol=plan.spec.symbol,
            action=IntentAction.ENTER_LONG
            if plan.spec.side.value == "LONG"
            else IntentAction.ENTER_SHORT,
            authority_ref=authority.reference,
            authority_kind=kind,
            authority_valid_until_utc_ns=authority.registered.valid_until_utc_ns,
            authority_scope=authority.scope,
        )
    fields.update(
        trade_ref=NEW_TRADE,
        target_ref=NO_TARGET,
        leg=0,
        trigger_ref=f"{plan.plan_id}#{ids.occurrence}",
        strategy_version_id=ids.strategy_version_id,
        decision_id=ids.decision_id,
        opportunity_id=ids.opportunity_id,
        created_utc_ns=inputs.now_utc_ns,
        lineage_id=plan.spec.lineage_id,
        plan_id=plan.plan_id,
        budget_class=BUDGET_CLASS_OF[kind],
        authority_size_factor=format(authority.factor, "f"),
        not_after_utc_ns=authority.not_after(plan),
        fire_ref_price=format(inputs.fire_ref_price, "f"),
        adapt_set_id=inputs.adapt_set_id,
    )
    intent = TradeIntent(**fields)
    check_plan_entry_economics(intent)
    return intent
