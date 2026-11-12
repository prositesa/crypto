"""Fraction reference re-evaluator of TV v1 (plan 6.6 and 6.6b), with arming coverage (plan L10).

The independent oracle of task OP6: expected decisions come from here, never from product output.
It is the lane P0-5 draft (``.cache/p10-design/oracles/fraction_eval.py``, 58 self-checks) with
typed records instead of dictionaries; its semantics and readings are unchanged. Stdlib only, and
it imports nothing of the project. Every price, size and threshold is a ``Fraction`` built from a
decimal STRING (a float or a JSON number is refused); ``ln`` and ``sqrt`` are compared with
certified bounds (an atanh series with its remainder bound and integer square roots), a method
unrelated to the product's. Sorted iteration everywhere; no clock: time is the event time E on
the exchange-corrected clock and the receipt ``rx`` on the same clock.

Readings R-1..R-9 (from the draft): R-1 the edge needs FALSE at the previous evaluation; R-2
CROSS semantics and MISSED_GAP; R-3 the window reference is the last observation with E <= t - w;
R-4 expiry on max(E, rx), sticky; R-5 an UNKNOWN invalidation suspends; R-6 the ARM window; R-7
the guard order; R-8 NOT is ``IS`` with value "0"; R-9 the ANY group counts as one term; V1's
baseline is the median of 60 bars.

Readings changed after the review of task OP6 lane E (round 2, 2026-10-23), each written here
without reading the product's code:

* R-1: when a judged stretch starts (first evaluation after activation, or the ARM window
  opening) the previous value is FALSE if a PRICE_CROSS of TRIGGER.all was FALSE at the previous
  evaluation, or the ANY group holds only crosses that were all FALSE (at activation: a side
  known from an observation, of any age, with no gap at or after it; LR-5 below).
* R-2: a gap whose E is at or after the observation giving the side at activation forgets that
  side, even if it arrived before the slot's first evaluation.
* R-6: the ARM block is evaluated on every event, before the invalidation checks; its value is
  dropped while the plan is suspended.
* R-7: a REDUCE or CLOSE is checked only for a known rx and G4 (plan L3); the fire margin is the
  evaluator's ``fire_margin_ms`` (the key plans.fire_margin_ms), not a plan field.
* States: a token outside its kind's list (UNKNOWN included) is UNKNOWN; the S1 predicate and G6
  read the same BTC_STATE token (SHOCK_BOTH holds both latches) for at most 70 s; G6 passes only
  a known token with no latch against the side. A ref outside its kind's list is refused; S5
  counts as a market condition.

Readings of the lead (PLAN amendment 2026-10-29, LR-7 items 1 and 4 with the corrections of
LR-10), written here from the amendment's text, not from the product:

* Lower bounds: a LIQ_FLOW fact is always a lower bound of the true flow, a DEPTH fact is one
  unless its event says ``exact``. A lower bound b answers GE x with TRUE when b >= x and LE x
  with FALSE when b > x; every other case is UNKNOWN. LIQ_FLOW takes GE only and is refused in
  an INVALIDATION.
* EVENT_WINDOW: the calendar says until when it is complete (``covered_until``). Without that
  moment, or from it on, IS 1 and IS 0 are both UNKNOWN.
* CROSS: an observation whose E is not after the plan's activation moves the side and is never a
  cross. The old filter on observations newer than the evaluated event is gone: an event is
  stored and then evaluated at once, so no stored observation is newer than it.

Vocabulary readings of the lead (the same amendment, LR-1, LR-2 and LR-6), written here from its
text, not from the product:

* Every kind that takes a ref needs one. SESSION_STATE names a session type: PRE_MARKET,
  REGULAR, AFTER_MARKET, OVERNIGHT or NO_TRADING (never UNKNOWN). DONCHIAN_BREAK names UP or
  DOWN and needs a timeframe; its tokens are UP, DOWN and INSIDE, and INSIDE says FALSE for both
  refs (LR-10 item 2 (d)): any other token, UNKNOWN included, is UNKNOWN. TREND_STATE,
  RANGE_STATE and VOL_REGIME have no admissible ref yet, so a plan naming one is refused with or
  without a ref.
* A SAMPLE or ESTIMATE kind is a market condition whatever its group: an ARM of LIQ_CLUSTER_DIST
  alone, or beside clock or state kinds only, is refused.
* B2's VOLUME_RATIO is V1 (the median of the 60 closed bars before the window); this oracle has
  no B2 form, so nothing else changes here.

Readings of the lead, part 2 (PLAN amendment LR-5 with LR-10 item 4, and LR-7 item 4 (a)), written
here from the amendment's text, not from the product:

* LR-5: a side once known stays known on a continuous stream, however long the stream is silent.
  A cross is UNKNOWN only when no side is known: nothing observed yet, or a gap at or after the
  observation that gave the side. Otherwise it is TRUE at its own crossing observation and FALSE
  at every other evaluation (a tick, a GLOBAL state, the BTC republish). The max ages still apply
  to every level read: PRICE_LEVEL, RETURN's newest point, SPREAD, the marks, facts and states.
* LR-7 item 4 (a): a fact remembers the unit it was published in. A predicate in that unit reads
  it as published. A kind that takes both BPS and FRACTION (OI_CHANGE today) reads a fact
  published in the other one of the two through 10,000 bps = 1, exactly. Any other unit is no
  reading (UNKNOWN). A lower bound stays a lower bound in either unit.

Readings of the coordinates and the state ages (round 5, OP6-R), spelled from the plan's text
(6.6 at PLAN:1093-1112, LR-2 at PLAN:2620-2631 and LR-4 at PLAN:2662-2675); nothing of the
product is imported:

* Coordinates: a state is published at a timeframe (``Event.tf``; empty is NONE) and a fact at a
  timeframe and a window (``Event.window_s``; 0 is none). A predicate reads only the row at its
  own ``tf`` (and ``window_s``, for a fact); a row at another timeframe or window is no reading
  of it (UNKNOWN). The guards, the BTC state of G6 and SIGMA_60 are read at NONE (window 0).
* State ages: 6.6 evaluates every STATE kind at a bar close, never per tick, and LR-2 gives S5
  one token per closed bar of its tf. LR-4 reads S1 and S2, which are republished at every 1m
  bar close, for "one 1m bar plus bar_grace_ms 10 s" (70 s), because the generic 2 h state age
  would trust a stopped publisher. So a state of a timeframe is read for one bar of it plus the
  same 10 s grace (a 1h token for 3,610,000 ms); S1 and S2 keep 70 s; a state without a
  timeframe keeps the generic 2 h (LR-4, and LR-2's C6 "inside the 2 h state age"). The
  numeric state kinds S10 and S11 follow the same rule. Every age is inclusive: a row exactly
  its max age old is read, one ms older is not.
* Bar series: the plan gives a bar series no max age (6.6 reads CLOSED bars only), so this
  oracle reads the newest closed bars however old they are; the product makes a series whose
  newest closed bar is older than one bar plus the grace UNKNOWN (fail closed), which is not
  restated here.

One helper differs from the draft: ``ok_guards`` also publishes ``TF_OK`` TRUE, because the
product fails closed on a missing G10 verdict while this oracle passes it (the draft's lenient
default).
"""

import datetime as _dt
import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from math import isqrt
from typing import Final

TRUE: Final = "TRUE"
FALSE: Final = "FALSE"
UNKNOWN: Final = "UNKNOWN"

KINDS: Final = {
    "PRICE_CROSS": ("P1", "PRICE", "DATA"),
    "PRICE_LEVEL": ("P2", "PRICE", "DATA"),
    "RETURN": ("P3", "PRICE", "DATA"),
    "HOUR_TO_DATE": ("P4", "PRICE", "DATA"),
    "RANGE_POSITION": ("P5", "PRICE", "DATA"),
    "VOLUME_RATIO": ("V1", "FLOW", "DATA"),
    "TAKER_IMBALANCE": ("V2", "FLOW", "DATA"),
    "BOOK_IMBALANCE": ("V3", "FLOW", "ESTIMATE"),
    "SPREAD": ("V4", "FLOW", "DATA"),
    "DEPTH": ("V5", "FLOW", "DATA"),
    "LIQ_FLOW": ("V6", "FLOW", "SAMPLE"),
    "OI_CHANGE": ("V7", "FLOW", "DATA"),
    "FUNDING": ("D1", "DERIV", "DATA"),
    "TIME_TO_FUNDING": ("D2", "DERIV", "DATA"),
    "PREMIUM": ("D3", "DERIV", "DATA"),
    "BASIS": ("D4", "DERIV", "DATA"),
    "MINUTE_OF_HOUR": ("C1", "CLOCK", "DATA"),
    "HOUR_OF_DAY": ("C2", "CLOCK", "DATA"),
    "DAY_OF_WEEK": ("C3", "CLOCK", "DATA"),
    "TIME_TO_HOUR_CLOSE": ("C4", "CLOCK", "DATA"),
    "EVENT_WINDOW": ("C5", "CLOCK", "DATA"),
    "SESSION_STATE": ("C6", "CLOCK", "DATA"),
    "BTC_SHOCK": ("S1", "STATE", "DATA"),
    "BTC_CALM": ("S2", "STATE", "DATA"),
    "REGIME_IS": ("S3", "STATE", "DATA"),
    "TREND_STATE": ("S4", "STATE", "DATA"),
    "DONCHIAN_BREAK": ("S5", "STATE", "DATA"),
    "RANGE_STATE": ("S6", "STATE", "DATA"),
    "COMPRESSION": ("S7", "STATE", "DATA"),
    "VOL_REGIME": ("S8", "STATE", "DATA"),
    "CHANGE_ALARM": ("S9", "STATE", "DATA"),
    "BREADTH": ("S10", "STATE", "DATA"),
    "LIQ_CLUSTER_DIST": ("S11", "STATE", "ESTIMATE"),
    "SURGE_ALARM": ("S12", "STATE", "SCAN"),
}
SOURCES: Final = ("LAST", "MID", "MARK", "NONE")
TFS: Final = ("1m", "5m", "15m", "1h", "4h", "1d", "NONE")
TF_MS: Final = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
}
WINDOWS: Final = (0, 1, 5, 10, 30, 60, 300, 900, 3600, 14400)
OPS: Final = ("GE", "LE", "CROSS_UP", "CROSS_DOWN", "IS")
UNITS: Final = ("PRICE", "BPS", "SIGMA", "RATIO", "FRACTION", "USD", "SECONDS", "STATE")
NOT_ALLOWED: Final = ("BTC_SHOCK", "REGIME_IS", "CHANGE_ALARM")
PRICE_DATA: Final = ("PRICE_CROSS", "RETURN", "HOUR_TO_DATE", "DONCHIAN_BREAK")
REF_KINDS: Final = (
    "SESSION_STATE",
    "BTC_SHOCK",
    "REGIME_IS",
    "TREND_STATE",
    "DONCHIAN_BREAK",
    "RANGE_STATE",
    "VOL_REGIME",
)
"""The kinds whose ``ref`` may name a state token."""
REF_LISTS: Final = {
    "BTC_SHOCK": ("SHOCK_DOWN", "SHOCK_UP"),
    "REGIME_IS": ("EVENT", "EXPANSION", "RANGE", "STRESS", "THIN", "TREND_DOWN", "TREND_UP"),
    "SESSION_STATE": ("AFTER_MARKET", "NO_TRADING", "OVERNIGHT", "PRE_MARKET", "REGULAR"),
    "DONCHIAN_BREAK": ("DOWN", "UP"),
}
"""The pinned enums (task OP7's shock directions, plan K13's groups, the Phase 3 session types
without UNKNOWN, the two Donchian break directions); the other ref kinds have none yet, so every
ref of them is refused."""
STATE_TOKENS: Final = {
    "DONCHIAN_BREAK": ("DOWN", "INSIDE", "UP"),
}
"""The kinds whose tokens are more than their refs (LR-10 item 2 (d): INSIDE is a DONCHIAN_BREAK
token, never a ref, and says FALSE for UP and for DOWN). Any other ref kind's tokens are its
refs."""
FRAME_KINDS: Final = ("DONCHIAN_BREAK",)
"""The ref kinds that also need a timeframe (LR-2: S5 reads the closed bars of one tf)."""
SHOCK_LATCHES: Final = {
    "CALM": "",
    "NORMAL": "",
    "SHOCK_DOWN": "D",
    "SHOCK_UP": "U",
    "SHOCK_BOTH": "DU",
}
"""The BTC_STATE tokens this oracle reads, with the latches each holds (D down, U up)."""
BTC_STATE_MAX_AGE_MS: Final = 70_000
BTC_STATE_KINDS: Final = ("BTC_SHOCK", "BTC_CALM")
"""S1 and S2: read for ``BTC_STATE_MAX_AGE_MS`` whatever their timeframe (LR-4)."""
BAR_GRACE_MS: Final = 10_000
"""LR-4 (PLAN:2663): the grace after one bar, "one 1m bar plus bar_grace_ms 10 s"; a state of a
timeframe is read for one bar of it plus this grace."""
BOUND_ALWAYS: Final = ("LIQ_FLOW",)
"""Facts that are a lower bound of the true value, whatever their event says (a sample)."""
BOUND_UNLESS_EXACT: Final = ("DEPTH",)
"""Facts that are a lower bound of the true value unless their event is marked exact."""
FACT_KIND_UNITS: Final = {
    "HOUR_TO_DATE": ("BPS",),
    "RANGE_POSITION": ("FRACTION",),
    "BOOK_IMBALANCE": ("RATIO",),
    "DEPTH": ("USD",),
    "LIQ_FLOW": ("USD",),
    "OI_CHANGE": ("BPS", "FRACTION"),
    "BASIS": ("BPS",),
    "BREADTH": ("FRACTION",),
    "LIQ_CLUSTER_DIST": ("BPS",),
}
"""The units each input-fact kind takes, spelled from PLAN amendment LR-7 item 4 (P4 BPS; P5
FRACTION; V3 RATIO; V5 and V6 USD; V7 BPS or FRACTION; D4 BPS; S10 FRACTION; S11 BPS)."""
UNIT_SCALE: Final = {"FRACTION": Fraction(1), "BPS": Fraction(10_000)}
"""How many of each unit make one whole: 1 FRACTION is 10,000 BPS (LR-7 item 4 (a))."""
DEFAULT_FIRE_MARGIN_MS: Final = 500
DEC_RE: Final = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")
SYMBOL_RE: Final = re.compile(r"^[A-Z0-9_]{2,40}$|^NONE$")
REF_RE: Final = re.compile(r"^[A-Z0-9_]{1,40}$")
# per-kind allowed (ops, units, needs source, needs window)
KSPEC: Final = {
    "PRICE_CROSS": (frozenset({"CROSS_UP", "CROSS_DOWN"}), frozenset({"PRICE"}), True, False),
    "PRICE_LEVEL": (frozenset({"GE", "LE"}), frozenset({"PRICE"}), True, False),
    "RETURN": (frozenset({"GE", "LE"}), frozenset({"BPS", "SIGMA"}), True, True),
    "VOLUME_RATIO": (frozenset({"GE", "LE"}), frozenset({"RATIO"}), False, True),
    "TAKER_IMBALANCE": (frozenset({"GE", "LE"}), frozenset({"RATIO"}), False, False),
    "SPREAD": (frozenset({"GE", "LE"}), frozenset({"BPS"}), False, False),
    "FUNDING": (frozenset({"GE", "LE"}), frozenset({"BPS", "FRACTION"}), False, False),
    "TIME_TO_FUNDING": (frozenset({"GE", "LE"}), frozenset({"SECONDS"}), False, False),
    "PREMIUM": (frozenset({"GE", "LE"}), frozenset({"BPS"}), False, False),
    "MINUTE_OF_HOUR": (frozenset({"GE", "LE"}), frozenset({"RATIO"}), False, False),
    "HOUR_OF_DAY": (frozenset({"GE", "LE"}), frozenset({"RATIO"}), False, False),
    "DAY_OF_WEEK": (frozenset({"GE", "LE"}), frozenset({"RATIO"}), False, False),
    "TIME_TO_HOUR_CLOSE": (frozenset({"GE", "LE"}), frozenset({"SECONDS"}), False, False),
    "EVENT_WINDOW": (frozenset({"IS"}), frozenset({"STATE"}), False, False),
}
SIGMA_BOUNDS: Final = (Fraction(1, 2), Fraction(20))
MAX_ARM: Final = 3
MAX_TERMS: Final = 6
MAX_ANY: Final = 3
MAX_INV: Final = 4
BRAIN_LIFE_MS: Final = (60_000, 14_400_000)
BPS: Final = 10_000
MS: Final = 1000
MEDIAN_BARS: Final = 60
SERIES_TERMS: Final = (24, 48, 96, 192, 384)
TWO: Final = 2
COST_SHARE: Final = 4


def dec(x: object) -> Fraction:
    """A decimal STRING to an exact Fraction; a number other than a Fraction is refused."""
    if isinstance(x, Fraction):
        return x
    if not isinstance(x, str) or not DEC_RE.match(x):
        raise TypeError(f"refused non-decimal-string value {x!r}")
    return Fraction(x)


# --- certified comparisons for ln and sqrt -------------------------------------------------------


def _atanh_bounds(y: Fraction, terms: int) -> tuple[Fraction, Fraction]:
    """2 x atanh(y) for |y| < 1: the partial sum and its remainder bound."""
    total = Fraction(0)
    power = y
    square = y * y
    for j in range(terms):
        total += power / (2 * j + 1)
        power *= square
    total *= 2
    bound = 2 * abs(power) / ((2 * terms + 1) * (1 - square))
    return (total, total + bound) if y >= 0 else (total - bound, total)


def ln_bounds(x: Fraction, terms: int) -> tuple[Fraction, Fraction]:
    if x <= 0:
        raise ValueError("ln of a non-positive number")
    if x == 1:
        return Fraction(0), Fraction(0)
    m = 0
    while x > TWO:
        x /= 2
        m += 1
    while x < Fraction(1, 2):
        x *= 2
        m -= 1
    lo, hi = _atanh_bounds((x - 1) / (x + 1), terms)
    if m:
        l2lo, l2hi = _atanh_bounds(Fraction(1, 3), terms)
        if m > 0:
            lo, hi = lo + m * l2lo, hi + m * l2hi
        else:
            lo, hi = lo + m * l2hi, hi + m * l2lo
    return lo, hi


def sqrt_bounds(b: Fraction, digits: int) -> tuple[Fraction, Fraction]:
    if b < 0:
        raise ValueError("sqrt of a negative number")
    scale = 10**digits
    n = b * scale * scale
    r = isqrt(n.numerator // n.denominator)
    lo = Fraction(r, scale)
    if lo * lo == b:
        return lo, lo
    return lo, Fraction(r + 1, scale)


class UndecidedError(Exception):
    pass


def cmp_ln_vs(x: Fraction, op: str, a: Fraction, b: Fraction = Fraction(1)) -> bool:
    """Decide ln(x) OP a x sqrt(b) exactly (OP is GE or LE)."""
    if x == 1 and (a == 0 or b == 0):
        return True
    for k in SERIES_TERMS:
        llo, lhi = ln_bounds(x, k)
        slo, shi = sqrt_bounds(b, k // 2 + 8)
        rlo, rhi = (a * slo, a * shi) if a >= 0 else (a * shi, a * slo)
        if op == "GE":
            if llo >= rhi:
                return True
            if lhi < rlo:
                return False
        else:
            if lhi <= rlo:
                return True
            if llo > rhi:
                return False
    raise UndecidedError(f"ln({x}) {op} {a}*sqrt({b})")


# --- records -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pred:
    kind: str
    op: str
    value: str
    unit: str
    symbol: str = "NONE"
    source: str = "NONE"
    tf: str = "NONE"
    window_s: int = 0
    ref: str = "NONE"


@dataclass(frozen=True)
class Cost:
    tp1_dist: str
    c_rt: str
    d_stop: str
    kappa: str


@dataclass(frozen=True)
class Plan:
    plan_id: str
    symbol: str
    side: str
    trig_all: tuple[Pred, ...]
    trig_any: tuple[Pred, ...] = ()
    inv: tuple[Pred, ...] = ()
    arm: tuple[Pred, ...] = ()
    arm_window_s: int = 0
    origin: str = "RULE"
    lineage: str = "lin_test"
    action: str = "ENTRY"
    created_at: int = 0
    activated_at: int = 0
    valid_until: int = 3_600_000
    max_entries: int = 1
    cost: Cost | None = None
    rv: str = "rv_test"
    adapt_set_id: str = "as_test"
    authority: str = "PLAN"


@dataclass(frozen=True)
class Event:
    """One event of the oracle's schema; the fields a type does not use keep their defaults."""

    seq: int
    type: str
    E: int
    rx: int | None
    symbol: str = "GLOBAL"
    p: str = ""
    q: str = ""
    buyer_taker: bool = False
    bid: str = ""
    ask: str = ""
    strict: bool = False
    i: str = ""
    r: str = ""
    T: int = 0
    tf: str = ""
    """A bar's timeframe; for a fact or a state, the timeframe it is published at (empty is
    NONE): a predicate reads only the row at its own ``tf``."""
    open_ms: int = 0
    close_ms: int = 0
    Q: str = ""
    closed: bool = True
    sources: tuple[str, ...] = ()
    name: str = ""
    value: str = ""
    exact: bool = False
    """A fact only: the value is the true value, not a lower bound of it (DEPTH reads it)."""
    unit: str = ""
    """A fact only: the unit it is published in (one of ``UNITS``); empty is no unit, which no
    predicate reads (LR-7 item 4). SIGMA_60 is read by RETURN in SIGMA whatever its unit."""
    window_s: int = 0
    """A fact only: the window it is measured over (0 is none); a predicate reads only the fact
    at its own ``window_s``."""


@dataclass(frozen=True)
class Entry:
    lineage_id: str
    scope_kind: str
    scope_value: str
    state: str = "ARMED"
    sides: str = "BOTH"
    size_factor: str = "1.0"
    valid_minutes: int = 60
    rationale_code: str = "OTHER"


@dataclass(frozen=True)
class Sheet:
    arm_id: str
    decided_at_exch: int
    entries: tuple[Entry, ...] = ()
    excluded: tuple[tuple[str, str], ...] = ()
    disarm_all: bool = False
    discussion_ref: str = "epi_ref"


# --- validation (T-SEQ-11: free text or an unknown kind is refused) ------------------------------


def validate_predicate(p: Pred, where: str) -> list[str]:  # noqa: C901, PLR0912 - the draft's
    errs: list[str] = []
    k = p.kind
    if k not in KINDS:
        return [f"{where}: unknown kind {k!r}"]
    if (
        p.source not in SOURCES
        or p.tf not in TFS
        or p.window_s not in WINDOWS
        or p.op not in OPS
        or p.unit not in UNITS
    ):
        errs.append(f"{where}: {k} has a field outside its enum")
    if not DEC_RE.match(p.value):
        errs.append(f"{where}: {k} value must be a decimal string")
    if not SYMBOL_RE.match(p.symbol):
        errs.append(f"{where}: {k} symbol is not a symbol")
    if not REF_RE.match(p.ref):
        errs.append(f"{where}: {k} ref must be an enum token or NONE")
    elif k in REF_KINDS and p.ref == "NONE":
        errs.append(f"{where}: {k} needs a ref")
    elif k in REF_KINDS and p.ref not in REF_LISTS.get(k, ()):
        errs.append(f"{where}: {k} ref {p.ref} is not in its pinned enum")
    if k in FRAME_KINDS and p.tf == "NONE":
        errs.append(f"{where}: {k} needs a timeframe")
    if k in BOUND_ALWAYS and p.op != "GE":
        errs.append(f"{where}: {k} is a lower bound and takes GE only")
    spec = KSPEC.get(k)
    if spec:
        ops, units, need_src, need_win = spec
        if p.op not in ops or p.unit not in units:
            errs.append(f"{where}: {k} does not take op {p.op} with unit {p.unit}")
        if need_src and p.source == "NONE":
            errs.append(f"{where}: {k} needs a source")
        if need_win and p.window_s == 0:
            errs.append(f"{where}: {k} needs a window")
        if k == "RETURN" and p.unit == "SIGMA" and not errs:
            v = abs(dec(p.value))
            if not SIGMA_BOUNDS[0] <= v <= SIGMA_BOUNDS[1]:
                errs.append(f"{where}: SIGMA outside [0.5, 20]")
    if (KINDS[k][1] == "STATE" or k in {"SESSION_STATE", "EVENT_WINDOW"}) and p.op == "IS":
        if p.value not in {"0", "1"}:
            errs.append(f"{where}: IS takes value 1 (is) or 0 (is not)")
        elif p.value == "0" and k not in NOT_ALLOWED and k != "EVENT_WINDOW":
            errs.append(f"{where}: NOT is allowed only on {NOT_ALLOWED}")
    return errs


def validate_plan(plan: Plan) -> list[str]:  # noqa: C901, PLR0912 - the draft's
    errs: list[str] = []
    if plan.max_entries != 1:
        errs.append("max_entries must be 1")
    if plan.side not in {"LONG", "SHORT"}:
        errs.append("side must be LONG or SHORT")
    if plan.action not in {"ENTRY", "REDUCE", "CLOSE"}:
        errs.append("action must be ENTRY, REDUCE or CLOSE")
    if len(plan.arm) > MAX_ARM:
        errs.append("ARM holds at most 3 predicates")
    if len(plan.trig_all) + (1 if plan.trig_any else 0) > MAX_TERMS or len(plan.trig_any) > MAX_ANY:
        errs.append("TRIGGER: at most 6 terms with one ANY group of at most 3")
    if len(plan.inv) > MAX_INV:
        errs.append("INVALIDATION holds at most 4 predicates")
    blocks = (
        ("arm", plan.arm),
        ("trigger.all", plan.trig_all),
        ("trigger.any", plan.trig_any),
        ("invalidation", plan.inv),
    )
    for where, preds in blocks:
        for i, p in enumerate(preds):
            errs += validate_predicate(p, f"{where}[{i}]")
    if errs:
        return errs
    if not any(p.kind in PRICE_DATA and KINDS[p.kind][2] == "DATA" for p in plan.trig_all):
        errs.append("TRIGGER.all must hold a DATA price predicate (P1, P3, P4 or S5)")
    for where, chosen in (("arm", plan.arm), ("trigger", plan.trig_all + plan.trig_any)):
        market = [
            p
            for p in chosen
            if KINDS[p.kind][1] in {"PRICE", "FLOW", "DERIV"}
            or p.kind in PRICE_DATA
            or KINDS[p.kind][2] in {"SAMPLE", "ESTIMATE"}
        ]
        if market and all(KINDS[p.kind][2] in {"SAMPLE", "ESTIMATE"} for p in market):
            errs.append(f"{where}: SAMPLE or ESTIMATE kinds are the only market condition")
    if any(p.kind == "SURGE_ALARM" for p in plan.trig_all + plan.trig_any + plan.inv):
        errs.append("SURGE_ALARM is usable in ARM only")
    for p in plan.inv:
        if p.kind in BOUND_ALWAYS:
            errs.append(f"{p.kind} is a lower bound: usable in ARM and TRIGGER only")
    if plan.origin == "BRAIN_PLAN":
        life = plan.valid_until - plan.created_at
        if not BRAIN_LIFE_MS[0] <= life <= BRAIN_LIFE_MS[1]:
            errs.append("a brain plan lives 60..14,400 s")
    return errs


# --- arming coverage (6.6b) ----------------------------------------------------------------------

SCOPE_RANK: Final = {"SYMBOL": 0, "CLUSTER": 1, "FAMILY": 2, "GLOBAL": 3}
SIZE_FACTORS: Final = frozenset({Fraction(1, 4), Fraction(1, 2), Fraction(3, 4), Fraction(1)})
VALID_MINUTES: Final = (5, 60)


@dataclass(frozen=True)
class Authority:
    arm_id: str
    valid_until: int
    scope_kind: str
    scope_value: str
    size_factor: Fraction


@dataclass(frozen=True)
class NotCovered:
    reason: str


@dataclass(frozen=True)
class Scope:
    family: str = "CRYPTO"
    cluster: str = "NONE"
    max_valid_s: int = 3600


def coverage(  # noqa: C901, PLR0911 - the draft's coverage
    sheets: Sequence[Sheet],
    catalogue: frozenset[str],
    lineage: str,
    symbol: str,
    side: str,
    now: int,
    scope: Scope = Scope(),  # noqa: B008 - a frozen value
) -> Authority | NotCovered:
    """The draft's coverage (readings in its docstring; the code is what counts)."""
    if lineage not in catalogue:
        return NotCovered("UNKNOWN_LINEAGE")
    live = sorted(
        (s for s in sheets if s.decided_at_exch <= now), key=lambda s: (s.decided_at_exch, s.arm_id)
    )
    for s in live:
        recent = now - s.decided_at_exch < scope.max_valid_s * MS
        if recent and any(sym == symbol for sym, _ in s.excluded):
            return NotCovered("EXCLUDED")

    def matches(e: Entry) -> bool:
        sk, sv = e.scope_kind, e.scope_value
        scope_ok = (
            sk == "GLOBAL"
            or (sk == "FAMILY" and sv == scope.family)
            or (sk == "CLUSTER" and sv == scope.cluster)
            or (sk == "SYMBOL" and sv == symbol)
        )
        return scope_ok and e.lineage_id == lineage and e.sides in {side, "BOTH"}

    newest: dict[tuple[str, str, str], tuple[Sheet, Entry]] = {}
    for s in live:
        for e in s.entries:
            newest[e.lineage_id, e.scope_kind, e.scope_value] = (s, e)
    armed: list[tuple[int, str, str, str, Fraction, int]] = []
    for key in sorted(newest):
        s, e = newest[key]
        if not matches(e):
            continue
        if e.state == "DISARMED":
            return NotCovered("DISARMED")
        fac = dec(e.size_factor)
        if fac not in SIZE_FACTORS or not VALID_MINUTES[0] <= e.valid_minutes <= VALID_MINUTES[1]:
            return NotCovered("MALFORMED_ENTRY")
        until = s.decided_at_exch + min(e.valid_minutes * 60_000, scope.max_valid_s * MS)
        if now >= until:
            continue
        if any(t.disarm_all and t.decided_at_exch >= s.decided_at_exch for t in live):
            return NotCovered("DISARM_ALL")
        armed.append((SCOPE_RANK[e.scope_kind], s.arm_id, e.scope_kind, e.scope_value, fac, until))
    if not armed:
        return NotCovered("NOT_ARMED")
    armed.sort()
    best = armed[0]
    return Authority(best[1], min(a[5] for a in armed), best[2], best[3], min(a[4] for a in armed))


# --- the re-evaluator ----------------------------------------------------------------------------

GAP: Final = "GAP"
type Side = int | tuple[str, Side] | None
type FactKey = tuple[str, str, str, int]
"""Where a fact is held: (scope, name, tf, window_s)."""
type StateKey = tuple[str, str, str]
"""Where a state token or a guard state is held: (scope, name, tf)."""


@dataclass
class _PlanState:
    status: str = "WAITING"
    prev: str | None = None
    arm_until: int | None = None
    entries: int = 0
    cross_side: dict[str, Side] = field(default_factory=dict)
    cross_gap: dict[str, int] = field(default_factory=dict)
    cross_seen: dict[str, int] = field(default_factory=dict)
    cross_last: dict[str, str] = field(default_factory=dict)
    """Each cross slot's value at the latest evaluation (at activation before the first)."""
    cross_before: dict[str, str] = field(default_factory=dict)
    """Each cross slot's value at the evaluation before the current one."""


@dataclass(frozen=True)
class Decision:
    seq: int
    plan_id: str
    kind: str
    code: str = ""
    rv: str = ""
    adapt_set_id: str = ""


DEFAULT_MAX_AGE_MS: Final = {
    "LAST": 5_000,
    "MID": 2_000,
    "MARK": 3_000,
    "MARKDATA": 3_000,
    "BOOK": 1_000,
    "FACT": 60_000,
    "STATE": 7_200_000,
    "BTC": BTC_STATE_MAX_AGE_MS,
    "GUARD": 10**15,
}


@dataclass(frozen=True)
class _Bar:
    open_ms: int
    close_ms: int
    q: Fraction
    big_q: Fraction


class Evaluator:
    def __init__(  # noqa: PLR0913 - the draft's options and the fire margin
        self,
        plans: Sequence[Plan],
        *,
        sheets: Sequence[Sheet] = (),
        catalogue: frozenset[str] = frozenset(),
        families: dict[str, str] | None = None,
        clusters: dict[str, str] | None = None,
        event_windows: Sequence[tuple[int, int]] = (),
        covered_until: int | None = None,
        validate: bool = True,
        fire_margin_ms: int = DEFAULT_FIRE_MARGIN_MS,
    ) -> None:
        if validate:
            for p in plans:
                errs = validate_plan(p)
                if errs:
                    raise ValueError(f"plan {p.plan_id}: {errs}")
        self.plans = sorted(plans, key=lambda p: p.plan_id)
        self.ps = {p.plan_id: _PlanState() for p in self.plans}
        self.sheets = list(sheets)
        self.catalogue = catalogue
        self.families = families or {}
        self.clusters = clusters or {}
        self.event_windows = sorted(event_windows)
        self.covered_until = covered_until
        self.max_age = dict(DEFAULT_MAX_AGE_MS)
        self.fire_margin_ms = fire_margin_ms
        self.obs: dict[tuple[str, str], list[tuple[int, Fraction]]] = {}
        self.gaps: dict[tuple[str, str], int] = {}
        self.gap_es: dict[tuple[str, str], list[int]] = {}
        self.book: dict[str, tuple[int, Fraction, Fraction, bool]] = {}
        self.mark: dict[str, tuple[int, Fraction, Fraction, Fraction, int]] = {}
        self.bars: dict[tuple[str, str], list[_Bar]] = {}
        self.facts: dict[FactKey, tuple[int, Fraction]] = {}
        self.exact_facts: dict[FactKey, bool] = {}
        self.fact_units: dict[FactKey, str] = {}
        self.states: dict[StateKey, tuple[int, str]] = {}
        """The state tokens and the guard states (a guard is a state that never ages)."""
        self.log: list[Decision] = []

    # ----- inputs -----
    def _ingest(self, ev: Event) -> set[str]:  # noqa: PLR0911 - one return per event type
        """Store the event; return the symbols it touches ('*' for global)."""
        t = ev.type
        if t == "trade":
            self._add_obs(ev.symbol, "LAST", ev.E, dec(ev.p))
            return {ev.symbol}
        if t == "book":
            bid, ask = dec(ev.bid), dec(ev.ask)
            self.book[ev.symbol] = (ev.E, bid, ask, ev.strict)
            if ev.strict:
                self._add_obs(ev.symbol, "MID", ev.E, (bid + ask) / 2)
            return {ev.symbol}
        if t == "mark":
            p = dec(ev.p)
            self.mark[ev.symbol] = (ev.E, p, dec(ev.i), dec(ev.r), ev.T)
            self._add_obs(ev.symbol, "MARK", ev.E, p)
            return {ev.symbol}
        if t == "bar":
            if not ev.closed:
                return set()  # a forming bar is never read
            bar = _Bar(ev.open_ms, ev.close_ms, dec(ev.q), dec(ev.Q))
            self.bars.setdefault((ev.symbol, ev.tf), []).append(bar)
            return {ev.symbol}
        if t == "gap":
            for src in ev.sources or ("LAST", "MID", "MARK"):
                key = (ev.symbol, src)
                self.gaps[key] = self.gaps.get(key, 0) + 1
                self.gap_es.setdefault(key, []).append(ev.E)
            return {ev.symbol}
        if t == "fact":
            held = (ev.symbol, ev.name, ev.tf or "NONE", ev.window_s)
            self.facts[held] = (ev.E, dec(ev.value))
            self.exact_facts[held] = ev.exact
            self.fact_units[held] = ev.unit
            return {"*"} if ev.symbol == "GLOBAL" else {ev.symbol}
        if t in {"state", "guard"}:
            self.states[ev.symbol, ev.name, ev.tf or "NONE"] = (ev.E, ev.value)
            return {"*"} if ev.symbol == "GLOBAL" else {ev.symbol}
        if t == "tick":
            return {"*"}
        raise ValueError(f"unknown event type {t}")

    def _add_obs(self, sym: str, src: str, e: int, price: Fraction) -> None:
        lst = self.obs.setdefault((sym, src), [])
        i = len(lst)
        while i > 0 and lst[i - 1][0] > e:
            i -= 1
        lst.insert(i, (e, price))

    def _last_obs(
        self, sym: str, src: str, t: int, *, before: int | None = None
    ) -> tuple[int, Fraction] | None:
        lim = t if before is None else before
        for e, p in reversed(self.obs.get((sym, src), [])):
            if e <= lim:
                return e, p
        return None

    # ----- predicate evaluation -----
    def _fresh(self, e_obs: int, t: int, key: str) -> bool:
        return t - e_obs <= self.max_age[key]

    @staticmethod
    def _cmp(x: Fraction, op: str, v: Fraction) -> str:
        if op == "GE":
            return TRUE if x >= v else FALSE
        if op == "LE":
            return TRUE if x <= v else FALSE
        raise ValueError(op)

    @staticmethod
    def _within(e_obs: int, t: int, max_age_ms: int) -> bool:
        """Known at ``t`` and at most ``max_age_ms`` old (inclusive)."""
        return e_obs <= t and t - e_obs <= max_age_ms

    def _fact(self, key: FactKey, t: int, max_age_ms: int) -> Fraction | None:
        """The fact held at exactly ``key`` (scope, name, tf, window_s), if fresh at ``t``."""
        f = self.facts.get(key)
        return f[1] if f is not None and self._within(f[0], t, max_age_ms) else None

    def _token(self, key: StateKey, t: int, max_age_ms: int) -> str | None:
        """The state or guard held at exactly ``key`` (scope, name, tf), if fresh at ``t``."""
        s = self.states.get(key)
        return s[1] if s is not None and self._within(s[0], t, max_age_ms) else None

    def _guard(self, scope: str, name: str, t: int) -> str | None:
        return self._token((scope, name, "NONE"), t, self.max_age["GUARD"])

    def _state_age(self, kind: str, tf: str) -> int:
        """The max age of a state of ``kind`` read at ``tf`` (module docstring, round 5): S1 and
        S2 70 s; a state of a timeframe one bar of it plus ``BAR_GRACE_MS``; else 2 h."""
        if kind in BTC_STATE_KINDS:
            return self.max_age["BTC"]
        if tf in TF_MS:
            return TF_MS[tf] + BAR_GRACE_MS
        return self.max_age["STATE"]

    def _eval(self, plan: Plan, idx: str, p: Pred, t: int, ev: Event) -> str:  # noqa: C901, PLR0911, PLR0912
        k = p.kind
        sym = plan.symbol if p.symbol == "NONE" else p.symbol
        v = dec(p.value)
        if k == "PRICE_CROSS":
            return self._eval_cross(plan, idx, p, sym, ev)
        if k == "PRICE_LEVEL":
            o = self._last_obs(sym, p.source, t)
            if o is None or not self._fresh(o[0], t, p.source):
                return UNKNOWN
            return self._cmp(o[1], p.op, v)
        if k == "RETURN":
            return self._eval_return(p, sym, t, v)
        if k in {"VOLUME_RATIO", "TAKER_IMBALANCE"}:
            return self._eval_bars(p, sym, t, v)
        if k == "SPREAD":
            bk = self.book.get(sym)
            if bk is None or not bk[3] or bk[0] > t or not self._fresh(bk[0], t, "BOOK"):
                return UNKNOWN
            _, bid, ask, _ = bk
            mid = (bid + ask) / 2
            return self._cmp((ask - bid) / mid * BPS, p.op, v)
        if k in {"FUNDING", "TIME_TO_FUNDING", "PREMIUM"}:
            m = self.mark.get(sym)
            if m is None or m[0] > t or not self._fresh(m[0], t, "MARKDATA"):
                return UNKNOWN
            _, mp, ip, r, big_t = m
            if k == "FUNDING":
                return self._cmp(r * BPS if p.unit == "BPS" else r, p.op, v)
            if k == "TIME_TO_FUNDING":
                return self._cmp(Fraction(big_t - t, MS), p.op, v)
            return self._cmp((mp / ip - 1) * BPS, p.op, v)
        if k in {"MINUTE_OF_HOUR", "HOUR_OF_DAY", "DAY_OF_WEEK", "TIME_TO_HOUR_CLOSE"}:
            return self._cmp(_clock(k, t), p.op, v)
        if k == "EVENT_WINDOW":
            if self.covered_until is None or not t < self.covered_until:
                return UNKNOWN  # the calendar does not say what holds at t
            inside = any(a <= t < b for a, b in self.event_windows)
            return TRUE if inside == (p.value == "1") else FALSE
        if KINDS[k][1] == "STATE" or k == "SESSION_STATE":
            scope = "GLOBAL" if k in {"BTC_SHOCK", "BTC_CALM", "BREADTH"} else sym
            age = self._state_age(k, p.tf)
            if p.op == "IS":
                name = "BTC_STATE" if k == "BTC_SHOCK" else k
                st = self._token((scope, name, p.tf), t, age)
                hit = None if st is None else _state_hit(k, p.ref, st)
                if hit is None:
                    return UNKNOWN
                return TRUE if hit == (p.value == "1") else FALSE
            held = (scope, k, p.tf, p.window_s)
            num = self._fact(held, t, age)
            level = None if num is None else _read_in(k, num, self.fact_units[held], p.unit)
            return UNKNOWN if level is None else self._cmp(level, p.op, v)
        key = (sym, k, p.tf, p.window_s)
        fv = self._fact(key, t, self.max_age["FACT"])
        x = None if fv is None else _read_in(k, fv, self.fact_units[key], p.unit)
        if x is None:
            return UNKNOWN
        if k in BOUND_ALWAYS or (k in BOUND_UNLESS_EXACT and not self.exact_facts[key]):
            return _from_lower_bound(x, p.op, v)
        return self._cmp(x, p.op, v)

    def _eval_return(self, p: Pred, sym: str, t: int, v: Fraction) -> str:
        o = self._last_obs(sym, p.source, t)
        ref = self._last_obs(sym, p.source, t, before=t - p.window_s * MS)
        if o is None or ref is None or not self._fresh(o[0], t, p.source):
            return UNKNOWN
        x = o[1] / ref[1]
        if p.unit == "BPS":
            return TRUE if cmp_ln_vs(x, p.op, v / BPS) else FALSE
        sigma = self._fact((sym, "SIGMA_60", "NONE", 0), t, self.max_age["FACT"])
        if sigma is None or sigma <= 0:
            return UNKNOWN
        scaled = v * sigma
        return TRUE if cmp_ln_vs(x, p.op, scaled, Fraction(p.window_s, 60)) else FALSE

    def _eval_bars(self, p: Pred, sym: str, t: int, v: Fraction) -> str:
        bars = [b for b in self.bars.get((sym, p.tf), []) if b.close_ms < t + 1]
        if p.kind == "TAKER_IMBALANCE":
            if not bars or bars[-1].q == 0:
                return UNKNOWN
            b = bars[-1]
            return self._cmp((2 * b.big_q - b.q) / b.q, p.op, v)
        kbars = max(1, p.window_s * MS // TF_MS[p.tf])
        if len(bars) < kbars + MEDIAN_BARS:
            return UNKNOWN
        recent = bars[-kbars:]
        base = sorted(b.q for b in bars[-kbars - MEDIAN_BARS : -kbars])
        med = (base[29] + base[30]) / 2
        if med == 0:
            return UNKNOWN
        return self._cmp(sum((b.q for b in recent), Fraction(0)) / (kbars * med), p.op, v)

    def _eval_cross(self, plan: Plan, idx: str, p: Pred, sym: str, ev: Event) -> str:
        """The slot's value now; it remembers the value of the previous evaluation."""
        st = self.ps[plan.plan_id]
        if idx not in st.cross_side:
            self._cross_at_activation(plan, idx, p, sym)
        st.cross_before[idx] = st.cross_last[idx]
        value = self._cross_now(plan, idx, p, sym, ev)
        st.cross_last[idx] = value
        return value

    def _cross_at_activation(self, plan: Plan, idx: str, p: Pred, sym: str) -> None:
        """First evaluation: the side at activation, lost to a gap at or after its observation,
        and the slot's value at activation (FALSE with a known side of any age, LR-5)."""
        st = self.ps[plan.plan_id]
        level = dec(p.value)
        key = (sym, p.source)
        o = self._last_obs(sym, p.source, plan.activated_at)
        side: int | None = None
        if o is not None and o[1] != level:
            side = 1 if o[1] > level else -1
        gapped = o is not None and any(g >= o[0] for g in self.gap_es.get(key, []))
        st.cross_side[idx] = (GAP, side) if gapped else side
        st.cross_gap[idx] = self.gaps.get(key, 0)
        st.cross_last[idx] = FALSE if side is not None and not gapped else UNKNOWN
        lst = self.obs.get(key, [])
        st.cross_seen[idx] = sum(1 for e, _ in lst if e <= plan.activated_at)

    def _cross_now(self, plan: Plan, idx: str, p: Pred, sym: str, ev: Event) -> str:
        st = self.ps[plan.plan_id]
        src = p.source
        level = dec(p.value)
        key = (sym, src)
        gapc = self.gaps.get(key, 0)
        lst = self.obs.get(key, [])
        if gapc != st.cross_gap[idx]:
            st.cross_gap[idx] = gapc
            st.cross_side[idx] = (GAP, st.cross_side[idx])
        new = lst[st.cross_seen[idx] :]
        st.cross_seen[idx] = len(lst)
        kinds = {"trade": "LAST", "book": "MID", "mark": "MARK"}
        is_obs_event = ev.type in kinds and ev.symbol == sym and kinds[ev.type] == src
        crossed = False
        for e, price in new:
            after_activation = e > plan.activated_at
            side = 0 if price == level else (1 if price > level else -1)
            cur = st.cross_side[idx]
            if isinstance(
                cur, tuple
            ):  # first observation after a gap: sets the side, never a cross
                before = cur[1]
                if side != 0:
                    st.cross_side[idx] = side
                    if before is not None and side != before:
                        code = f"{p.kind}#{idx}"
                        self.log.append(Decision(ev.seq, plan.plan_id, "MISSED_GAP", code))
                else:
                    st.cross_side[idx] = (GAP, before)
                continue
            if side == 0:
                continue
            if after_activation and cur is not None and cur != side:
                want = 1 if p.op == "CROSS_UP" else -1
                if side == want:
                    crossed = True
            st.cross_side[idx] = side
        cur = st.cross_side[idx]
        if isinstance(cur, tuple) or cur is None:
            return UNKNOWN  # LR-5: no known side; a known one never goes stale
        return TRUE if (crossed and is_obs_event) else FALSE

    @staticmethod
    def _and(vals: Sequence[str]) -> str:
        if any(v == FALSE for v in vals):
            return FALSE
        if any(v == UNKNOWN for v in vals):
            return UNKNOWN
        return TRUE

    @staticmethod
    def _or(vals: Sequence[str]) -> str:
        if any(v == TRUE for v in vals):
            return TRUE
        if any(v == UNKNOWN for v in vals):
            return UNKNOWN
        return FALSE

    @staticmethod
    def _relevant(plan: Plan, touched: set[str]) -> bool:
        if "*" in touched:
            return True
        syms = {plan.symbol}
        for blk in (plan.arm, plan.trig_all, plan.trig_any, plan.inv):
            syms |= {p.symbol for p in blk if p.symbol != "NONE"}
        return bool(syms & touched)

    def _guards(self, plan: Plan, t: int, rx: int | None) -> str | None:  # noqa: C901, PLR0911, PLR0912
        sym = plan.symbol
        entry = plan.action == "ENTRY"
        if entry:
            data = (self._guard(sym, "DATA_OK", t), self._guard("GLOBAL", "DATA_OK", t))
            if data != (TRUE, TRUE):
                return "G1_DATA"
            if self._guard(sym, "EXEC_OK", t) != TRUE:
                return "G2_EXEC"
            if self._guard(sym, "FLAT", t) != TRUE:
                return "G3_NOT_FLAT"
        if rx is None:
            return "CLOCK_UNKNOWN"
        if max(t, rx) >= plan.valid_until - self.fire_margin_ms:
            return "G4_MARGIN"
        if not entry:  # plan L3: a reduce waits for nothing else
            return None
        if self._guard(plan.lineage, "CELL", t) == "OFF":
            return "G5_CELL_OFF"
        if sym != "BTCUSDT":
            shock = self._token(("GLOBAL", "BTC_STATE", "NONE"), t, self.max_age["BTC"])
            if shock not in SHOCK_LATCHES:
                return "G6_BTC_UNKNOWN"
            if ("D" if plan.side == "LONG" else "U") in SHOCK_LATCHES[str(shock)]:
                return "G6_BTC_SHOCK"
        if self._guard(sym, "LIQ_OK", t) != TRUE:
            return "G7_LIQUIDITY"
        c = plan.cost
        if c is not None:
            tp1, crt, dstop, kappa = (dec(x) for x in (c.tp1_dist, c.c_rt, c.d_stop, c.kappa))
            if not (tp1 >= kappa * crt and COST_SHARE * crt <= dstop):
                return "G8_COST"
        if plan.authority == "ARMING":
            scope = Scope(self.families.get(sym, "CRYPTO"), self.clusters.get(sym, "NONE"))
            cov = coverage(self.sheets, self.catalogue, plan.lineage, sym, plan.side, t, scope)
            if isinstance(cov, NotCovered):
                return "G9_" + cov.reason
            if max(t, rx) >= cov.valid_until:
                return "G9_ARMING_EXPIRED"
        if self._guard(sym, "TF_OK", t) == FALSE:
            return "G10_TIMEFRAME"
        return None

    def on_event(self, ev: Event) -> list[Decision]:  # noqa: C901, PLR0912 - the draft's loop
        start = len(self.log)
        touched = self._ingest(ev)
        t, rx = ev.E, ev.rx
        clock = t if rx is None else max(t, rx)
        for plan in self.plans:
            pid = plan.plan_id
            st = self.ps[pid]
            if st.status != "WAITING" or t < plan.activated_at:
                continue
            if clock >= plan.valid_until:
                st.status = "EXPIRED"
                self.log.append(Decision(ev.seq, pid, "EXPIRE"))
                continue
            if not self._relevant(plan, touched):
                continue
            inv = self._or([self._eval(plan, f"i{i}", p, t, ev) for i, p in enumerate(plan.inv)])
            trig_all = [self._eval(plan, f"a{i}", p, t, ev) for i, p in enumerate(plan.trig_all)]
            trig_any = [self._eval(plan, f"y{i}", p, t, ev) for i, p in enumerate(plan.trig_any)]
            arm = [self._eval(plan, f"r{i}", p, t, ev) for i, p in enumerate(plan.arm)]
            if inv == TRUE:
                st.status = "INVALIDATED"
                self.log.append(Decision(ev.seq, pid, "INVALIDATE"))
                continue
            if inv == UNKNOWN and plan.inv:
                st.prev = UNKNOWN
                self.log.append(Decision(ev.seq, pid, "SUSPEND"))
                continue
            if plan.arm:
                if self._and(arm) == TRUE:
                    st.arm_until = t + plan.arm_window_s * MS
                if st.arm_until is None or t >= st.arm_until:
                    st.prev = None
                    continue
            vals = trig_all + ([self._or(trig_any)] if trig_any else [])
            v = self._and(vals)
            prev = st.prev
            if prev is None and self._trigger_was_false(plan):
                prev = FALSE  # R-1: known-FALSE crosses at the start of a judged stretch
            edge = prev == FALSE and v == TRUE
            st.prev = v
            if not edge:
                continue
            code = self._guards(plan, t, rx)
            if code is not None:
                self.log.append(Decision(ev.seq, pid, "SKIP", code, plan.rv, plan.adapt_set_id))
                continue
            st.entries += 1
            self.log.append(Decision(ev.seq, pid, "FIRE", "", plan.rv, plan.adapt_set_id))
            if st.entries >= plan.max_entries:
                st.status = "FIRED"
        return self.log[start:]

    def _trigger_was_false(self, plan: Plan) -> bool:
        """At the previous evaluation, a cross of TRIGGER.all was FALSE, or the ANY group was
        made of crosses only and every one of them was FALSE."""
        before = self.ps[plan.plan_id].cross_before
        if any(
            p.kind == "PRICE_CROSS" and before.get(f"a{i}") == FALSE
            for i, p in enumerate(plan.trig_all)
        ):
            return True
        return bool(plan.trig_any) and all(
            p.kind == "PRICE_CROSS" and before.get(f"y{i}") == FALSE
            for i, p in enumerate(plan.trig_any)
        )

    def run(self, events: Sequence[Event]) -> list[Decision]:
        for ev in events:
            self.on_event(ev)
        return list(self.log)


def _read_in(kind: str, value: Fraction, published: str, wanted: str) -> Fraction | None:
    """The published ``value`` in the predicate's unit ``wanted``, or None (no reading): as
    published in the same unit; else, for a kind that takes both units, through their scales
    (``UNIT_SCALE``: 1 FRACTION is 10,000 BPS)."""
    if published == wanted:
        return value
    takes = FACT_KIND_UNITS.get(kind, ())
    scaled = published in UNIT_SCALE and wanted in UNIT_SCALE
    if scaled and published in takes and wanted in takes:
        return value / UNIT_SCALE[published] * UNIT_SCALE[wanted]
    return None


def _from_lower_bound(b: Fraction, op: str, v: Fraction) -> str:
    """The true value is at least ``b``: that proves GE v (b >= v) or refutes LE v (b > v)."""
    if op == "GE":
        return TRUE if b >= v else UNKNOWN
    if op == "LE":
        return FALSE if b > v else UNKNOWN
    raise ValueError(op)


def _state_hit(kind: str, ref: str, token: str) -> bool | None:
    """Does ``token`` say what ``ref`` names? None when the token is no reading of the kind."""
    if kind == "BTC_SHOCK":
        if token not in SHOCK_LATCHES:
            return None
        return ("U" if ref == "SHOCK_UP" else "D") in SHOCK_LATCHES[token]
    if ref == "NONE":
        return {"TRUE": True, "FALSE": False}.get(token)
    if token not in STATE_TOKENS.get(kind, REF_LISTS.get(kind, ())):
        return None
    return token == ref


def _clock(kind: str, t: int) -> Fraction:
    if kind == "MINUTE_OF_HOUR":
        return Fraction((t % 3_600_000) // 60_000)
    if kind == "HOUR_OF_DAY":
        return Fraction((t % 86_400_000) // 3_600_000)
    if kind == "DAY_OF_WEEK":
        return Fraction(_dt.datetime.fromtimestamp(t // MS, _dt.UTC).isoweekday())
    return Fraction(3_600_000 - t % 3_600_000, MS)


def decision_rows(decs: Sequence[Decision]) -> list[list[object]]:
    return [[d.seq, d.plan_id, d.kind, d.code, d.rv, d.adapt_set_id] for d in decs]


def decisions_hash(decs: Sequence[Decision]) -> str:
    text = json.dumps(decision_rows(decs), separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


# --- helpers to build events in tests ------------------------------------------------------------


def ok_guards(
    symbols: Sequence[str], e: int, seq0: int = 0, btc: str = "NORMAL", lineage: str = "lin_test"
) -> list[Event]:
    """The guard facts of a healthy market, with ``TF_OK`` (see the module docstring)."""
    rows: list[tuple[str, str, str, str]] = [
        ("guard", "GLOBAL", "DATA_OK", TRUE),
        ("state", "GLOBAL", "BTC_STATE", btc),
        ("guard", lineage, "CELL", "ON"),
    ]
    for s in symbols:
        rows += [
            ("guard", s, name, TRUE) for name in ("DATA_OK", "EXEC_OK", "FLAT", "LIQ_OK", "TF_OK")
        ]
    return [
        Event(seq0 + i, kind, e, e, symbol=scope, name=name, value=value)
        for i, (kind, scope, name, value) in enumerate(rows)
    ]
