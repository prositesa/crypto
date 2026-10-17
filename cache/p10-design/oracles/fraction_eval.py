"""Fraction reference re-evaluator of the trigger vocabulary TV v1 (plan 6.6, 6.6b), with arming coverage.

Lane P0-5 draft for tests/unit/trigger/oracles/fraction_eval.py (OP6; plan L10: goldens come from an independent
reference, never from product output). Stdlib only. Every price, size and threshold is a fractions.Fraction built
from a decimal STRING; a JSON number or a float is refused. Irrational quantities (ln, sqrt) are never rounded: they
are compared against rationals with certified bounds (interval refinement), so a comparison is exact or reported
UNDECIDED (never seen in practice). Sorted iteration everywhere; nothing reads a clock: time is the event time E on
the exchange-corrected clock and the receipt time rx on the same clock, both carried by the events.

WHAT IS EXACT HERE (computed by the oracle from raw events):
  P1 PRICE_CROSS  P2 PRICE_LEVEL  P3 RETURN (BPS and SIGMA)  V1 VOLUME_RATIO (closed bars; READING V1 below)
  V2 TAKER_IMBALANCE (closed bar)  V4 SPREAD (strict top only)  D1 FUNDING  D2 TIME_TO_FUNDING  D3 PREMIUM
  C1 MINUTE_OF_HOUR  C2 HOUR_OF_DAY  C3 DAY_OF_WEEK  C4 TIME_TO_HOUR_CLOSE  C5 EVENT_WINDOW
WHAT IS AN INPUT FACT (the feature layer's job; the oracle checks only the predicate on the given value and age):
  P4 HOUR_TO_DATE P5 RANGE_POSITION V3 BOOK_IMBALANCE V5 DEPTH V6 LIQ_FLOW V7 OI_CHANGE D4 BASIS C6 SESSION_STATE and the
  twelve STATE kinds S1..S12, plus SIGMA_60 for P3 in SIGMA units.

SEMANTICS (plan 6.6) and the READINGS this oracle takes where the plan is silent (marked R-n; the lead confirms):
  - Three-valued logic (Kleene): TRUE, FALSE, UNKNOWN. UNKNOWN = missing input, input older than its max age,
    unfinished warm-up. In ARM or TRIGGER, UNKNOWN never fires.
  - R-1 Edge: a plan FIREs only when its whole TRIGGER is TRUE and its value at the PREVIOUS evaluation was FALSE.
    UNKNOWN in between breaks the edge (FALSE, UNKNOWN, TRUE does not fire). The first evaluation after activation
    (or after an ARM window opens) only records the value, so a plan activated while TRUE waits for FALSE first.
  - R-2 CROSS_UP / CROSS_DOWN are per-observation events of the predicate's source on its symbol: TRUE exactly at the
    observation that moves the price from strictly below to strictly above the level (from the last non-equal side),
    FALSE at every other evaluation once a side is known, UNKNOWN while no side is known. The side at activation is
    the last observation at or before activation. After a gap or resubscribe of that stream the side is forgotten;
    the first observation after it sets the side and never counts as a cross; if it lies on the other side of the
    level than before the gap, the oracle records MISSED_GAP for the plan.
  - R-3 Window reference: for window w, the last observation of the same source with E <= t - w*1000 (no
    interpolation). None -> UNKNOWN.
  - R-4 Expiry: a plan EXPIREs at the first event with max(E, rx) >= valid_until (valid_until is exclusive); it stays
    expired (a later event with an earlier clock never revives it). A FIRE also needs max(E, rx) < valid_until -
    fire_margin_ms (G4) and a known rx (an UNKNOWN clock offset gives SKIP CLOCK_UNKNOWN).
  - R-5 Pre-entry INVALIDATION (ANY of at most 4): TRUE -> INVALIDATE (terminal; beats a fire on the same event);
    UNKNOWN -> SUSPEND for this event: no fire, and the trigger's previous value is set to UNKNOWN.
  - R-6 ARM (ALL of at most 3): every evaluation where ARM is TRUE sets the window end to E + arm_window_s*1000; the
    TRIGGER is evaluated only while E < window end; when the window is closed the previous trigger value is cleared.
  - R-7 Guards on an edge, in order G1..G10; the first failing guard gives SKIP(code) and the edge is consumed:
    G1 DATA_OK (symbol and GLOBAL facts, missing = not ok), G2 EXEC_OK, G3 FLAT (entries only), G4 time margin and
    known clock, G5 cell not OFF (lineage), G6 BTC shock against the side (non-BTC symbols, ENTRY only: SHOCK_DOWN
    vetoes LONG, SHOCK_UP vetoes SHORT), G7 liquidity pre-check fact, G8 cost gate (TP1 >= kappa*C_rt and C_rt <=
    d_stop/4), G9 authority (coverage() of the arming sheets, or a PLAN authority until valid_until), G10 timeframe rule
    fact. REDUCE and CLOSE plans skip G3, G6, G7, G8 and G9 (risk-reducing actions never wait, plan L3).
  - R-8 NOT is written as op IS with value "0" (STATE unit) and is allowed only on S1 BTC_SHOCK, S3 REGIME_IS,
    S9 CHANGE_ALARM. IS with value "1" is the positive form.
  - R-9 Counts: ARM <= 3; TRIGGER all <= 6 counting the ANY group as one, ANY <= 3; INVALIDATION <= 4. The DATA price
    predicate required by the grammar (P1, P3, P4 or S5) must sit in TRIGGER.all.
  - V1 READING: VOLUME_RATIO (tf bars, window_s = k bars of tf) = sum of q over the last k closed bars divided by
    (k * median q of the 60 closed bars before them). Fewer than 60 baseline bars -> UNKNOWN (warm-up).
  - D-units: FUNDING in BPS (r * 1e4) or FRACTION (r); PREMIUM in BPS (p/i - 1)*1e4; TIME_TO_FUNDING and
    TIME_TO_HOUR_CLOSE in SECONDS (exact rationals of ms / 1000); DAY_OF_WEEK ISO 1 (Monday)..7.
  - Time windows: a window [a, b) is written as GE a AND LE b-1 on the integer clock kinds (C1..C3), or as C5
    EVENT_WINDOW over a calendar of [start, end) intervals in ms (start inclusive, end exclusive).

Self-test: C:/Python314/python.exe -I fraction_eval.py
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from math import isqrt

TRUE, FALSE, UNKNOWN = "TRUE", "FALSE", "UNKNOWN"

# ---------------------------------------------------------------------------------------------------------------
# vocabulary (plan 6.6): 34 kinds, pinned and append-only
# ---------------------------------------------------------------------------------------------------------------

KINDS: dict[str, tuple[str, str, str]] = {  # name -> (code, group, label)
    "PRICE_CROSS": ("P1", "PRICE", "DATA"), "PRICE_LEVEL": ("P2", "PRICE", "DATA"), "RETURN": ("P3", "PRICE", "DATA"),
    "HOUR_TO_DATE": ("P4", "PRICE", "DATA"), "RANGE_POSITION": ("P5", "PRICE", "DATA"),
    "VOLUME_RATIO": ("V1", "FLOW", "DATA"), "TAKER_IMBALANCE": ("V2", "FLOW", "DATA"),
    "BOOK_IMBALANCE": ("V3", "FLOW", "ESTIMATE"), "SPREAD": ("V4", "FLOW", "DATA"), "DEPTH": ("V5", "FLOW", "DATA"),
    "LIQ_FLOW": ("V6", "FLOW", "SAMPLE"), "OI_CHANGE": ("V7", "FLOW", "DATA"),
    "FUNDING": ("D1", "DERIV", "DATA"), "TIME_TO_FUNDING": ("D2", "DERIV", "DATA"), "PREMIUM": ("D3", "DERIV", "DATA"),
    "BASIS": ("D4", "DERIV", "DATA"),
    "MINUTE_OF_HOUR": ("C1", "CLOCK", "DATA"), "HOUR_OF_DAY": ("C2", "CLOCK", "DATA"),
    "DAY_OF_WEEK": ("C3", "CLOCK", "DATA"), "TIME_TO_HOUR_CLOSE": ("C4", "CLOCK", "DATA"),
    "EVENT_WINDOW": ("C5", "CLOCK", "DATA"), "SESSION_STATE": ("C6", "CLOCK", "DATA"),
    "BTC_SHOCK": ("S1", "STATE", "DATA"), "BTC_CALM": ("S2", "STATE", "DATA"), "REGIME_IS": ("S3", "STATE", "DATA"),
    "TREND_STATE": ("S4", "STATE", "DATA"), "DONCHIAN_BREAK": ("S5", "STATE", "DATA"),
    "RANGE_STATE": ("S6", "STATE", "DATA"), "COMPRESSION": ("S7", "STATE", "DATA"), "VOL_REGIME": ("S8", "STATE", "DATA"),
    "CHANGE_ALARM": ("S9", "STATE", "DATA"), "BREADTH": ("S10", "STATE", "DATA"),
    "LIQ_CLUSTER_DIST": ("S11", "STATE", "ESTIMATE"), "SURGE_ALARM": ("S12", "STATE", "SCAN"),
}
assert len(KINDS) == 34
SOURCES = ("LAST", "MID", "MARK", "NONE")
TFS = ("1m", "5m", "15m", "1h", "4h", "1d", "NONE")
TF_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
WINDOWS = (0, 1, 5, 10, 30, 60, 300, 900, 3600, 14400)
OPS = ("GE", "LE", "CROSS_UP", "CROSS_DOWN", "IS")
UNITS = ("PRICE", "BPS", "SIGMA", "RATIO", "FRACTION", "USD", "SECONDS", "STATE")
NOT_ALLOWED = ("BTC_SHOCK", "REGIME_IS", "CHANGE_ALARM")
PRICE_DATA = ("PRICE_CROSS", "RETURN", "HOUR_TO_DATE", "DONCHIAN_BREAK")
PRED_KEYS = ("kind", "symbol", "source", "tf", "window_s", "op", "value", "unit", "ref")
PLAN_KEYS = {"plan_id", "origin", "lineage", "symbol", "side", "action", "created_at", "activated_at", "valid_until",
             "fire_margin_ms", "max_entries", "arm", "arm_window_s", "trigger", "invalidation", "cost", "rv",
             "adapt_set_id", "authority"}
DEC_RE = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")
# per-kind allowed (ops, units, needs source, needs window)
_KSPEC = {
    "PRICE_CROSS": ({"CROSS_UP", "CROSS_DOWN"}, {"PRICE"}, True, False),
    "PRICE_LEVEL": ({"GE", "LE"}, {"PRICE"}, True, False),
    "RETURN": ({"GE", "LE"}, {"BPS", "SIGMA"}, True, True),
    "VOLUME_RATIO": ({"GE", "LE"}, {"RATIO"}, False, True),
    "TAKER_IMBALANCE": ({"GE", "LE"}, {"RATIO"}, False, False),
    "SPREAD": ({"GE", "LE"}, {"BPS"}, False, False),
    "FUNDING": ({"GE", "LE"}, {"BPS", "FRACTION"}, False, False),
    "TIME_TO_FUNDING": ({"GE", "LE"}, {"SECONDS"}, False, False),
    "PREMIUM": ({"GE", "LE"}, {"BPS"}, False, False),
    "MINUTE_OF_HOUR": ({"GE", "LE"}, {"RATIO"}, False, False),
    "HOUR_OF_DAY": ({"GE", "LE"}, {"RATIO"}, False, False),
    "DAY_OF_WEEK": ({"GE", "LE"}, {"RATIO"}, False, False),
    "TIME_TO_HOUR_CLOSE": ({"GE", "LE"}, {"SECONDS"}, False, False),
    "EVENT_WINDOW": ({"IS"}, {"STATE"}, False, False),
}
SIGMA_BOUNDS = (Fraction(1, 2), Fraction(20))


def dec(x: object) -> Fraction:
    """A decimal STRING to an exact Fraction. Numbers (int, float, bool) are refused: the vocabulary's value is a
    string (P4 D-26); internal callers pass Fractions."""
    if isinstance(x, Fraction):
        return x
    if not isinstance(x, str) or not DEC_RE.match(x):
        raise TypeError(f"refused non-decimal-string value {x!r}")
    return Fraction(x)


# ---------------------------------------------------------------------------------------------------------------
# certified comparisons for ln and sqrt (no rounding ever decides a predicate)
# ---------------------------------------------------------------------------------------------------------------

def _atanh_bounds(y: Fraction, terms: int) -> tuple[Fraction, Fraction]:
    """2*atanh(y) for |y| < 1: partial sum and its remainder bound."""
    s = Fraction(0)
    p = y
    y2 = y * y
    for j in range(terms):
        s += p / (2 * j + 1)
        p *= y2
    s *= 2
    bound = 2 * abs(p) / ((2 * terms + 1) * (1 - y2))
    if y >= 0:
        return s, s + bound
    return s - bound, s


def ln_bounds(x: Fraction, terms: int) -> tuple[Fraction, Fraction]:
    if x <= 0:
        raise ValueError("ln of a non-positive number")
    if x == 1:
        return Fraction(0), Fraction(0)
    m = 0
    while x > 2:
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
    S = 10 ** digits
    n = b * S * S
    r = isqrt(n.numerator // n.denominator)
    lo = Fraction(r, S)
    hi = Fraction(r + 1, S)
    if lo * lo == b:
        return lo, lo
    return lo, hi


class Undecided(Exception):
    pass


def cmp_ln_vs(x: Fraction, op: str, a: Fraction, b: Fraction = Fraction(1)) -> bool:
    """Decide ln(x) OP a*sqrt(b) exactly (OP in GE, LE)."""
    if x == 1 and (a == 0 or b == 0):
        return True  # 0 >= 0 and 0 <= 0
    for k in (24, 48, 96, 192, 384):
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
    raise Undecided(f"ln({x}) {op} {a}*sqrt({b})")


# ---------------------------------------------------------------------------------------------------------------
# validation (T-SEQ-11: free text or an unknown kind is refused)
# ---------------------------------------------------------------------------------------------------------------

def validate_predicate(p: dict, where: str) -> list[str]:
    errs = []
    if not isinstance(p, dict) or set(p) != set(PRED_KEYS):
        return [f"{where}: a predicate must have exactly the keys {PRED_KEYS}"]
    k = p["kind"]
    if k not in KINDS:
        return [f"{where}: unknown kind {k!r}"]
    if p["source"] not in SOURCES or p["tf"] not in TFS or p["window_s"] not in WINDOWS or p["op"] not in OPS \
            or p["unit"] not in UNITS:
        errs.append(f"{where}: {k} has a field outside its enum")
    if not isinstance(p["value"], str) or not DEC_RE.match(p["value"]):
        errs.append(f"{where}: {k} value must be a decimal string (a JSON number is refused)")
    if not isinstance(p["symbol"], str) or not re.match(r"^[A-Z0-9_]{2,40}$|^NONE$", p["symbol"]):
        errs.append(f"{where}: {k} symbol is not a symbol")
    if not isinstance(p["ref"], str) or not re.match(r"^[A-Z0-9_]{1,40}$", p["ref"]):
        errs.append(f"{where}: {k} ref must be an enum token or NONE")
    spec = _KSPEC.get(k)
    if spec:
        ops, units, need_src, need_win = spec
        if p["op"] not in ops or p["unit"] not in units:
            errs.append(f"{where}: {k} does not take op {p['op']} with unit {p['unit']}")
        if need_src and p["source"] == "NONE":
            errs.append(f"{where}: {k} needs a source")
        if need_win and p["window_s"] == 0:
            errs.append(f"{where}: {k} needs a window")
        if k == "RETURN" and p["unit"] == "SIGMA" and not errs:
            v = abs(dec(p["value"]))
            if not (SIGMA_BOUNDS[0] <= v <= SIGMA_BOUNDS[1]):
                errs.append(f"{where}: SIGMA outside [0.5, 20]")
    if KINDS[k][1] == "STATE" or k in ("SESSION_STATE", "EVENT_WINDOW"):
        if p["op"] == "IS":
            if p["value"] not in ("0", "1"):
                errs.append(f"{where}: IS takes value 1 (is) or 0 (is not)")
            elif p["value"] == "0" and k not in NOT_ALLOWED and k != "EVENT_WINDOW":
                errs.append(f"{where}: NOT is allowed only on {NOT_ALLOWED}")
    return errs


def validate_plan(plan: dict) -> list[str]:
    errs: list[str] = []
    extra = set(plan) - PLAN_KEYS
    if extra:
        errs.append(f"unknown plan fields (free text refused): {sorted(extra)}")
    if plan.get("max_entries") != 1:
        errs.append("max_entries must be 1")
    if plan.get("side") not in ("LONG", "SHORT"):
        errs.append("side must be LONG or SHORT")
    if plan.get("action", "ENTRY") not in ("ENTRY", "REDUCE", "CLOSE"):
        errs.append("action must be ENTRY, REDUCE or CLOSE")
    arm = plan.get("arm", [])
    trig = plan.get("trigger", {})
    inv = plan.get("invalidation", [])
    if len(arm) > 3:
        errs.append("ARM holds at most 3 predicates")
    if set(trig) - {"all", "any"}:
        errs.append("TRIGGER has only 'all' and 'any'")
    t_all, t_any = trig.get("all", []), trig.get("any", [])
    if len(t_all) + (1 if t_any else 0) > 6 or len(t_any) > 3:
        errs.append("TRIGGER: at most 6 terms with one ANY group of at most 3")
    if len(inv) > 4:
        errs.append("INVALIDATION holds at most 4 predicates")
    for where, preds in (("arm", arm), ("trigger.all", t_all), ("trigger.any", t_any), ("invalidation", inv)):
        for i, p in enumerate(preds):
            errs += validate_predicate(p, f"{where}[{i}]")
    if errs:
        return errs
    if not any(p["kind"] in PRICE_DATA and KINDS[p["kind"]][2] == "DATA" for p in t_all):
        errs.append("TRIGGER.all must hold a DATA price predicate (P1, P3, P4 or S5)")
    for where, preds in (("arm", arm), ("trigger", t_all + t_any)):
        market = [p for p in preds if KINDS[p["kind"]][1] in ("PRICE", "FLOW", "DERIV")]
        if market and all(KINDS[p["kind"]][2] in ("SAMPLE", "ESTIMATE") for p in market):
            errs.append(f"{where}: SAMPLE or ESTIMATE kinds are the only market condition")
    if any(p["kind"] == "SURGE_ALARM" for p in t_all + t_any + inv):
        errs.append("SURGE_ALARM is usable in ARM only")
    if plan.get("origin") == "BRAIN_PLAN":
        life = plan["valid_until"] - plan["created_at"]
        if not (60_000 <= life <= 14_400_000):
            errs.append("a brain plan lives 60..14,400 s")
    return errs


# ---------------------------------------------------------------------------------------------------------------
# arming coverage (6.6b)
# ---------------------------------------------------------------------------------------------------------------

SCOPE_RANK = {"SYMBOL": 0, "CLUSTER": 1, "FAMILY": 2, "GLOBAL": 3}
SIZE_FACTORS = {Fraction(1, 4), Fraction(1, 2), Fraction(3, 4), Fraction(1)}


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


def coverage(sheets: list[dict], catalogue: set, lineage: str, symbol: str, side: str, now: int, *,
             family: str, cluster: str, max_valid_s: int = 3600) -> Authority | NotCovered:
    """READINGS: an ARMED entry is void when any disarm_all sheet or any DISARMED entry of the same lineage that
    matches the symbol and side was decided at or after it (and at or before now); exclusions apply from every sheet
    decided at or before now and within max_valid_s of now; among the newest entry per (lineage, scope) the matching
    ARMED ones give the smallest size factor, the most specific scope names the arm_id, and valid_until is the
    EARLIEST valid_until of the matching entries (conservative); valid_until is exclusive."""
    if lineage not in catalogue:
        return NotCovered("UNKNOWN_LINEAGE")
    live = sorted((s for s in sheets if s["decided_at_exch"] <= now), key=lambda s: (s["decided_at_exch"], s["arm_id"]))
    for s in live:
        if now - s["decided_at_exch"] < max_valid_s * 1000 and any(x["symbol"] == symbol for x in s.get("excluded", [])):
            return NotCovered("EXCLUDED")

    def matches(e: dict) -> bool:
        sk, sv = e["scope_kind"], e["scope_value"]
        scope_ok = (sk == "GLOBAL") or (sk == "FAMILY" and sv == family) or (sk == "CLUSTER" and sv == cluster) or \
            (sk == "SYMBOL" and sv == symbol)
        return scope_ok and e["lineage_id"] == lineage and e["sides"] in (side, "BOTH")

    newest: dict[tuple, tuple[dict, dict]] = {}
    for s in live:
        for e in s["entries"]:
            newest[(e["lineage_id"], e["scope_kind"], e["scope_value"])] = (s, e)
    armed = []
    for (lin, sk, sv), (s, e) in sorted(newest.items()):
        if not matches(e):
            continue
        if e["state"] == "DISARMED":
            return NotCovered("DISARMED")
        fac = dec(e["size_factor"])
        if fac not in SIZE_FACTORS or not (5 <= e["valid_minutes"] <= 60):
            return NotCovered("MALFORMED_ENTRY")
        until = s["decided_at_exch"] + min(e["valid_minutes"] * 60_000, max_valid_s * 1000)
        if now >= until:
            continue
        if any(t.get("disarm_all") and t["decided_at_exch"] >= s["decided_at_exch"] for t in live):
            return NotCovered("DISARM_ALL")
        armed.append((SCOPE_RANK[sk], s["arm_id"], sk, sv, fac, until))
    if not armed:
        return NotCovered("NOT_ARMED")
    armed.sort()
    best = armed[0]
    return Authority(best[1], min(a[5] for a in armed), best[2], best[3], min(a[4] for a in armed))


# ---------------------------------------------------------------------------------------------------------------
# the re-evaluator
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class _PlanState:
    status: str = "WAITING"           # WAITING | FIRED | EXPIRED | INVALIDATED
    prev: str | None = None           # previous TRIGGER value
    arm_until: int | None = None
    entries: int = 0
    cross_side: dict = field(default_factory=dict)   # pred index -> last non-zero side (+1/-1) or None
    cross_gap: dict = field(default_factory=dict)    # pred index -> gap counter seen
    cross_seen: dict = field(default_factory=dict)   # pred index -> count of observations consumed


@dataclass(frozen=True)
class Decision:
    seq: int
    plan_id: str
    kind: str          # FIRE | SKIP | EXPIRE | INVALIDATE | SUSPEND | MISSED_GAP
    code: str = ""
    rv: str = ""
    adapt_set_id: str = ""


# Max ages (ms) per input class. GUARD facts (verdicts, exec state, flat, cell, liquidity) are STATES that hold until
# the next update, so they never age out here; the product's own freshness rules for them are Phase 3/4/5 matters.
DEFAULT_MAX_AGE_MS = {"LAST": 5_000, "MID": 2_000, "MARK": 3_000, "MARKDATA": 3_000, "BOOK": 1_000, "FACT": 60_000,
                      "STATE": 7_200_000, "GUARD": 10 ** 15}


class Evaluator:
    def __init__(self, plans: list[dict], *, sheets: list[dict] | None = None, catalogue: set | None = None,
                 families: dict | None = None, clusters: dict | None = None, event_windows: list | None = None,
                 max_age_ms: dict | None = None, validate: bool = True):
        for p in plans:
            if validate:
                errs = validate_plan(p)
                if errs:
                    raise ValueError(f"plan {p.get('plan_id')}: {errs}")
        self.plans = sorted(plans, key=lambda p: p["plan_id"])
        self.ps = {p["plan_id"]: _PlanState() for p in self.plans}
        self.sheets = sheets or []
        self.catalogue = catalogue or set()
        self.families = families or {}
        self.clusters = clusters or {}
        self.event_windows = sorted(event_windows or [])
        self.max_age = dict(DEFAULT_MAX_AGE_MS, **(max_age_ms or {}))
        self.obs: dict[tuple, list] = {}       # (symbol, source) -> [(E, price)]
        self.gaps: dict[tuple, int] = {}       # (symbol, source) -> gap counter
        self.book: dict[str, tuple] = {}       # symbol -> (E, bid, ask, strict)
        self.mark: dict[str, tuple] = {}       # symbol -> (E, p, i, r, T)
        self.bars: dict[tuple, list] = {}      # (symbol, tf) -> [bar dict]
        self.facts: dict[tuple, tuple] = {}    # (scope, name) -> (E, value)
        self.log: list[Decision] = []
        self.last_E: int | None = None

    # ----- inputs -----
    def _ingest(self, ev: dict) -> set:
        """Store the event; return the set of symbols it touches ('*' for global)."""
        t = ev["type"]
        E = ev["E"]
        if t == "trade":
            self._add_obs(ev["symbol"], "LAST", E, dec(ev["p"]))
            return {ev["symbol"]}
        if t == "book":
            bid, ask = dec(ev["bid"]), dec(ev["ask"])
            self.book[ev["symbol"]] = (E, bid, ask, bool(ev.get("strict", False)))
            if ev.get("strict", False):
                self._add_obs(ev["symbol"], "MID", E, (bid + ask) / 2)
            return {ev["symbol"]}
        if t == "mark":
            p = dec(ev["p"])
            self.mark[ev["symbol"]] = (E, p, dec(ev["i"]), dec(ev["r"]), int(ev["T"]))
            self._add_obs(ev["symbol"], "MARK", E, p)
            return {ev["symbol"]}
        if t == "bar":
            b = {k: (dec(ev[k]) if k in ("o", "h", "l", "c", "q", "Q") else ev[k]) for k in
                 ("open_ms", "close_ms", "o", "h", "l", "c", "q", "Q")}
            if not ev.get("closed", True):
                return set()  # a forming bar is never read
            self.bars.setdefault((ev["symbol"], ev["tf"]), []).append(b)
            return {ev["symbol"]}
        if t == "gap":
            for src in (ev.get("sources") or ("LAST", "MID", "MARK")):
                key = (ev["symbol"], src)
                self.gaps[key] = self.gaps.get(key, 0) + 1
            return {ev["symbol"]}
        if t in ("fact", "state", "guard"):
            scope = ev.get("symbol", "GLOBAL")
            v = ev["value"]
            self.facts[(scope, ev["name"])] = (E, dec(v) if t == "fact" else v)
            return {"*"} if scope == "GLOBAL" else {scope}
        if t == "tick":
            return {"*"}
        raise ValueError(f"unknown event type {t}")

    def _add_obs(self, sym: str, src: str, E: int, price: Fraction) -> None:
        lst = self.obs.setdefault((sym, src), [])
        i = len(lst)
        while i > 0 and lst[i - 1][0] > E:
            i -= 1
        lst.insert(i, (E, price))

    def _last_obs(self, sym: str, src: str, t: int, *, before: int | None = None):
        lst = self.obs.get((sym, src), [])
        lim = t if before is None else before
        for E, p in reversed(lst):
            if E <= lim:
                return E, p
        return None

    # ----- predicate evaluation -----
    def _fresh(self, E_obs: int, t: int, key: str) -> bool:
        return t - E_obs <= self.max_age[key]

    def _cmp(self, x: Fraction, op: str, v: Fraction) -> str:
        if op == "GE":
            return TRUE if x >= v else FALSE
        if op == "LE":
            return TRUE if x <= v else FALSE
        raise ValueError(op)

    def _fact(self, scope: str, name: str, t: int, age_key: str = "FACT"):
        f = self.facts.get((scope, name))
        if f is None or f[0] > t or not self._fresh(f[0], t, age_key):
            return None
        return f[1]

    def _eval(self, plan: dict, idx: str, p: dict, t: int, ev: dict) -> str:
        k = p["kind"]
        sym = plan["symbol"] if p["symbol"] == "NONE" else p["symbol"]
        v = dec(p["value"])
        if k == "PRICE_CROSS":
            return self._eval_cross(plan, idx, p, sym, t, ev)
        if k == "PRICE_LEVEL":
            o = self._last_obs(sym, p["source"], t)
            if o is None or not self._fresh(o[0], t, p["source"]):
                return UNKNOWN
            return self._cmp(o[1], p["op"], v)
        if k == "RETURN":
            o = self._last_obs(sym, p["source"], t)
            ref = self._last_obs(sym, p["source"], t, before=t - p["window_s"] * 1000)
            if o is None or ref is None or not self._fresh(o[0], t, p["source"]):
                return UNKNOWN
            x = o[1] / ref[1]
            if p["unit"] == "BPS":
                return TRUE if cmp_ln_vs(x, p["op"], v / 10_000) else FALSE
            sigma = self._fact(sym, "SIGMA_60", t)
            if sigma is None or sigma <= 0:
                return UNKNOWN
            return TRUE if cmp_ln_vs(x, p["op"], v * sigma, Fraction(p["window_s"], 60)) else FALSE
        if k == "VOLUME_RATIO":
            bars = [b for b in self.bars.get((sym, p["tf"]), []) if b["close_ms"] < t + 1]
            kbars = max(1, p["window_s"] * 1000 // TF_MS[p["tf"]])
            if len(bars) < kbars + 60:
                return UNKNOWN
            recent = bars[-kbars:]
            base = sorted(b["q"] for b in bars[-kbars - 60:-kbars])
            med = (base[29] + base[30]) / 2
            if med == 0:
                return UNKNOWN
            return self._cmp(sum(b["q"] for b in recent) / (kbars * med), p["op"], v)
        if k == "TAKER_IMBALANCE":
            bars = [b for b in self.bars.get((sym, p["tf"]), []) if b["close_ms"] < t + 1]
            if not bars or bars[-1]["q"] == 0:
                return UNKNOWN
            b = bars[-1]
            return self._cmp((2 * b["Q"] - b["q"]) / b["q"], p["op"], v)
        if k == "SPREAD":
            bk = self.book.get(sym)
            if bk is None or not bk[3] or bk[0] > t or not self._fresh(bk[0], t, "BOOK"):
                return UNKNOWN
            _, bid, ask, _ = bk
            mid = (bid + ask) / 2
            return self._cmp((ask - bid) / mid * 10_000, p["op"], v)
        if k in ("FUNDING", "TIME_TO_FUNDING", "PREMIUM"):
            m = self.mark.get(sym)
            if m is None or m[0] > t or not self._fresh(m[0], t, "MARKDATA"):
                return UNKNOWN
            _, mp, ip, r, T = m
            if k == "FUNDING":
                return self._cmp(r * 10_000 if p["unit"] == "BPS" else r, p["op"], v)
            if k == "TIME_TO_FUNDING":
                return self._cmp(Fraction(T - t, 1000), p["op"], v)
            return self._cmp((mp / ip - 1) * 10_000, p["op"], v)
        if k in ("MINUTE_OF_HOUR", "HOUR_OF_DAY", "DAY_OF_WEEK", "TIME_TO_HOUR_CLOSE"):
            if k == "MINUTE_OF_HOUR":
                x = Fraction((t % 3_600_000) // 60_000)
            elif k == "HOUR_OF_DAY":
                x = Fraction((t % 86_400_000) // 3_600_000)
            elif k == "DAY_OF_WEEK":
                x = Fraction(_dt.datetime.fromtimestamp(t // 1000, _dt.timezone.utc).isoweekday())
            else:
                x = Fraction(3_600_000 - t % 3_600_000, 1000)
            return self._cmp(x, p["op"], v)
        if k == "EVENT_WINDOW":
            inside = any(a <= t < b for a, b in self.event_windows)
            want = p["value"] == "1"
            return TRUE if inside == want else FALSE
        # input facts and states
        if KINDS[k][1] == "STATE" or k == "SESSION_STATE":
            scope = "GLOBAL" if k in ("BTC_SHOCK", "BTC_CALM", "BREADTH") else sym
            st = self._fact(scope, k, t, "STATE")
            if st is None:
                return UNKNOWN
            if p["op"] == "IS":
                hit = (st == p["ref"]) if p["ref"] != "NONE" else (st == "TRUE")
                return TRUE if hit == (p["value"] == "1") else FALSE
            return self._cmp(dec(st) if isinstance(st, str) else st, p["op"], v)
        fv = self._fact(sym, k, t)
        if fv is None:
            return UNKNOWN
        return self._cmp(fv, p["op"], v)

    def _eval_cross(self, plan: dict, idx: str, p: dict, sym: str, t: int, ev: dict) -> str:
        st = self.ps[plan["plan_id"]]
        src = p["source"]
        level = dec(p["value"])
        key = (sym, src)
        gapc = self.gaps.get(key, 0)
        lst = self.obs.get(key, [])
        if idx not in st.cross_side:  # first evaluation after activation: side at activation
            st.cross_side[idx] = None
            st.cross_gap[idx] = gapc
            st.cross_seen[idx] = 0
            o = self._last_obs(sym, src, plan["activated_at"])
            if o is not None and o[1] != level:
                st.cross_side[idx] = 1 if o[1] > level else -1
            st.cross_seen[idx] = sum(1 for E, _ in lst if E <= plan["activated_at"])
        result = FALSE if st.cross_side[idx] is not None else UNKNOWN
        if gapc != st.cross_gap[idx]:
            st.cross_gap[idx] = gapc
            st.cross_side[idx] = ("GAP", st.cross_side[idx])
        new = lst[st.cross_seen[idx]:]
        st.cross_seen[idx] = len(lst)
        is_obs_event = ev["type"] in ("trade", "book", "mark") and ev.get("symbol") == sym and \
            {"trade": "LAST", "book": "MID", "mark": "MARK"}[ev["type"]] == src
        crossed = False
        for E, price in new:
            if E > t:
                continue
            side = 0 if price == level else (1 if price > level else -1)
            cur = st.cross_side[idx]
            if isinstance(cur, tuple):  # first observation after a gap: sets the side, never a cross
                before = cur[1]
                if side != 0:
                    st.cross_side[idx] = side
                    if before is not None and side != before:
                        self.log.append(Decision(ev["seq"], plan["plan_id"], "MISSED_GAP", f"{p['kind']}#{idx}"))
                else:
                    st.cross_side[idx] = ("GAP", before)
                continue
            if side == 0:
                continue
            if cur is not None and cur != side:
                want = 1 if p["op"] == "CROSS_UP" else -1
                if side == want:
                    crossed = True
            st.cross_side[idx] = side
        cur = st.cross_side[idx]
        if isinstance(cur, tuple) or cur is None:
            return UNKNOWN
        o = self._last_obs(sym, src, t)
        if o is None or not self._fresh(o[0], t, src):
            return UNKNOWN
        return TRUE if (crossed and is_obs_event) else FALSE

    @staticmethod
    def _and(vals: list[str]) -> str:
        if any(v == FALSE for v in vals):
            return FALSE
        if any(v == UNKNOWN for v in vals):
            return UNKNOWN
        return TRUE

    @staticmethod
    def _or(vals: list[str]) -> str:
        if any(v == TRUE for v in vals):
            return TRUE
        if any(v == UNKNOWN for v in vals):
            return UNKNOWN
        return FALSE

    def _relevant(self, plan: dict, touched: set) -> bool:
        if "*" in touched:
            return True
        syms = {plan["symbol"]}
        for blk in (plan.get("arm", []), plan["trigger"].get("all", []), plan["trigger"].get("any", []),
                    plan.get("invalidation", [])):
            for p in blk:
                if p["symbol"] != "NONE":
                    syms.add(p["symbol"])
        return bool(syms & touched)

    def _guards(self, plan: dict, t: int, rx: int | None) -> str | None:
        sym = plan["symbol"]
        entry = plan.get("action", "ENTRY") == "ENTRY"
        if self._fact(sym, "DATA_OK", t, "GUARD") != "TRUE" or self._fact("GLOBAL", "DATA_OK", t, "GUARD") != "TRUE":
            return "G1_DATA"
        if self._fact(sym, "EXEC_OK", t, "GUARD") != "TRUE":
            return "G2_EXEC"
        if entry and self._fact(sym, "FLAT", t, "GUARD") != "TRUE":
            return "G3_NOT_FLAT"
        if rx is None:
            return "CLOCK_UNKNOWN"
        if max(t, rx) >= plan["valid_until"] - plan.get("fire_margin_ms", 0):
            return "G4_MARGIN"
        if self._fact(plan.get("lineage", ""), "CELL", t, "GUARD") == "OFF":
            return "G5_CELL_OFF"
        if entry and sym != "BTCUSDT":
            shock = self._fact("GLOBAL", "BTC_STATE", t, "STATE")
            if shock is None:
                return "G6_BTC_UNKNOWN"
            if (shock == "SHOCK_DOWN" and plan["side"] == "LONG") or (shock == "SHOCK_UP" and plan["side"] == "SHORT"):
                return "G6_BTC_SHOCK"
        if entry:
            if self._fact(sym, "LIQ_OK", t, "GUARD") != "TRUE":
                return "G7_LIQUIDITY"
            c = plan.get("cost")
            if c is not None:
                tp1, crt, dstop, kappa = (dec(c[x]) for x in ("tp1_dist", "c_rt", "d_stop", "kappa"))
                if not (tp1 >= kappa * crt and 4 * crt <= dstop):
                    return "G8_COST"
            auth = plan.get("authority", "ARMING")
            if auth == "ARMING":
                cov = coverage(self.sheets, self.catalogue, plan.get("lineage", ""), sym, plan["side"], t,
                               family=self.families.get(sym, "CRYPTO"), cluster=self.clusters.get(sym, "NONE"))
                if isinstance(cov, NotCovered):
                    return "G9_" + cov.reason
                if max(t, rx) >= cov.valid_until:
                    return "G9_ARMING_EXPIRED"
            if self._fact(sym, "TF_OK", t, "GUARD") == "FALSE":
                return "G10_TIMEFRAME"
        return None

    def on_event(self, ev: dict) -> list[Decision]:
        start = len(self.log)
        touched = self._ingest(ev)
        t, rx = ev["E"], ev.get("rx")
        clock = t if rx is None else max(t, rx)
        for plan in self.plans:
            pid = plan["plan_id"]
            st = self.ps[pid]
            if st.status != "WAITING":
                continue
            if t < plan["activated_at"]:
                continue
            if clock >= plan["valid_until"]:
                st.status = "EXPIRED"
                self.log.append(Decision(ev["seq"], pid, "EXPIRE"))
                continue
            if not self._relevant(plan, touched):
                continue
            inv = self._or([self._eval(plan, f"i{i}", p, t, ev) for i, p in enumerate(plan.get("invalidation", []))])
            trig_all = [self._eval(plan, f"a{i}", p, t, ev) for i, p in enumerate(plan["trigger"].get("all", []))]
            trig_any = [self._eval(plan, f"y{i}", p, t, ev) for i, p in enumerate(plan["trigger"].get("any", []))]
            if inv == TRUE:
                st.status = "INVALIDATED"
                self.log.append(Decision(ev["seq"], pid, "INVALIDATE"))
                continue
            if inv == UNKNOWN and plan.get("invalidation"):
                st.prev = UNKNOWN
                self.log.append(Decision(ev["seq"], pid, "SUSPEND"))
                continue
            if plan.get("arm"):
                a = self._and([self._eval(plan, f"r{i}", p, t, ev) for i, p in enumerate(plan["arm"])])
                if a == TRUE:
                    st.arm_until = t + plan.get("arm_window_s", 0) * 1000
                if st.arm_until is None or t >= st.arm_until:
                    st.prev = None
                    continue
            vals = trig_all + ([self._or(trig_any)] if trig_any else [])
            v = self._and(vals)
            edge = st.prev == FALSE and v == TRUE
            st.prev = v
            if not edge:
                continue
            code = self._guards(plan, t, rx)
            if code is not None:
                self.log.append(Decision(ev["seq"], pid, "SKIP", code, plan.get("rv", ""), plan.get("adapt_set_id", "")))
                continue
            st.entries += 1
            self.log.append(Decision(ev["seq"], pid, "FIRE", "", plan.get("rv", ""), plan.get("adapt_set_id", "")))
            if st.entries >= plan.get("max_entries", 1):
                st.status = "FIRED"
        return self.log[start:]

    def run(self, events: list[dict]) -> list[Decision]:
        for ev in events:
            self.on_event(ev)
        return list(self.log)


def decisions_hash(decs: list[Decision]) -> str:
    rows = [[d.seq, d.plan_id, d.kind, d.code, d.rv, d.adapt_set_id] for d in decs]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------------------------------------------------------
# helpers to build plans and events in tests
# ---------------------------------------------------------------------------------------------------------------

def pred(kind: str, op: str, value: str, unit: str, *, symbol: str = "NONE", source: str = "NONE", tf: str = "NONE",
         window_s: int = 0, ref: str = "NONE") -> dict:
    return {"kind": kind, "symbol": symbol, "source": source, "tf": tf, "window_s": window_s, "op": op,
            "value": value, "unit": unit, "ref": ref}


def plan(pid: str, symbol: str, side: str, trigger_all: list, *, any_: list | None = None, inv: list | None = None,
         arm: list | None = None, arm_window_s: int = 0, created: int = 0, activated: int = 0, until: int = 3_600_000,
         lineage: str = "lin_test", action: str = "ENTRY", authority: str = "PLAN", origin: str = "RULE",
         margin: int = 0, cost: dict | None = None, rv: str = "rv_test", adapt: str = "as_test") -> dict:
    p = {"plan_id": pid, "origin": origin, "lineage": lineage, "symbol": symbol, "side": side, "action": action,
         "created_at": created, "activated_at": activated, "valid_until": until, "fire_margin_ms": margin,
         "max_entries": 1, "arm": arm or [], "arm_window_s": arm_window_s,
         "trigger": {"all": trigger_all, **({"any": any_} if any_ else {})}, "invalidation": inv or [],
         "rv": rv, "adapt_set_id": adapt, "authority": authority}
    if cost is not None:
        p["cost"] = cost
    return p


def ok_guards(symbols: list[str], E: int, seq0: int = 0, btc: str = "NORMAL", lineage: str = "lin_test") -> list[dict]:
    evs = [{"type": "guard", "name": "DATA_OK", "symbol": "GLOBAL", "value": "TRUE", "E": E, "rx": E},
           {"type": "state", "name": "BTC_STATE", "symbol": "GLOBAL", "value": btc, "E": E, "rx": E},
           {"type": "guard", "name": "CELL", "symbol": lineage, "value": "ON", "E": E, "rx": E}]
    for s in symbols:
        for n in ("DATA_OK", "EXEC_OK", "FLAT", "LIQ_OK"):
            evs.append({"type": "guard", "name": n, "symbol": s, "value": "TRUE", "E": E, "rx": E})
    for i, e in enumerate(evs):
        e["seq"] = seq0 + i
    return evs


# ---------------------------------------------------------------------------------------------------------------
# self-test
# ---------------------------------------------------------------------------------------------------------------

def _self_test() -> int:  # noqa: C901 - a flat list of named cases
    fails = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not cond:
            fails += 1

    def kinds(decs: list[Decision], pid: str | None = None) -> list[str]:
        return [d.kind + (":" + d.code if d.code else "") for d in decs if pid is None or d.plan_id == pid]

    # certified math
    lo, hi = ln_bounds(Fraction(2), 40)
    check("ln 2 bracketed inside (0.693147180559945309417232121458, ...459)",
          Fraction("0.693147180559945309417232121458") <= lo <= hi <= Fraction("0.693147180559945309417232121459"))
    lo, hi = ln_bounds(Fraction("0.05"), 60)
    check("ln 0.05 (range reduction) bracketed inside (-2.99573227355399099343522357615, ...614)",
          Fraction("-2.99573227355399099343522357615") <= lo <= hi <= Fraction("-2.99573227355399099343522357614"))
    check("ln(1.01) >= 99.5 bps is TRUE; >= 99.6 bps is FALSE (ln 1.01 = 99.503 bps)",
          cmp_ln_vs(Fraction("1.01"), "GE", Fraction("0.00995")) and not cmp_ln_vs(Fraction("1.01"), "GE", Fraction("0.00996")))
    check("ln of a crash ratio 0.3 is bracketed", cmp_ln_vs(Fraction("0.3"), "LE", Fraction("-1.2039"))
          and not cmp_ln_vs(Fraction("0.3"), "LE", Fraction("-1.2040")))
    check("z test: ln(1.002) >= 2.0 * 0.0004 * sqrt(5/60)", cmp_ln_vs(Fraction("1.002"), "GE", Fraction("0.0008"), Fraction(5, 60)))

    # validation
    good = plan("p0", "ETHUSDT", "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2000", "PRICE", source="LAST")])
    check("a valid plan validates", validate_plan(good) == [])
    bad = dict(good, note="buy the dip")
    check("T-SEQ-11 free text field refused", any("free text" in e for e in validate_plan(bad)))
    bad = plan("p0", "ETHUSDT", "LONG", [dict(pred("PRICE_CROSS", "CROSS_UP", "2000", "PRICE", source="LAST"), kind="MOON")])
    check("T-SEQ-11 unknown kind refused", any("unknown kind" in e for e in validate_plan(bad)))
    bad = plan("p0", "ETHUSDT", "LONG", [dict(pred("PRICE_CROSS", "CROSS_UP", "2000", "PRICE", source="LAST"), value=2000)])
    check("a JSON number value is refused", any("decimal string" in e for e in validate_plan(bad)))
    bad = plan("p0", "ETHUSDT", "LONG", [pred("VOLUME_RATIO", "GE", "3", "RATIO", tf="1m", window_s=60)])
    check("TRIGGER without a DATA price predicate refused", any("price predicate" in e for e in validate_plan(bad)))
    bad = plan("p0", "ETHUSDT", "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2000", "PRICE", source="LAST"),
                                         pred("TREND_STATE", "IS", "0", "STATE", ref="UP")])
    check("NOT on a kind outside S1/S3/S9 refused", any("NOT is allowed" in e for e in validate_plan(bad)))
    bad = plan("p0", "ETHUSDT", "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2000", "PRICE", source="LAST"),
                                         pred("SURGE_ALARM", "IS", "1", "STATE")])
    check("SURGE_ALARM in TRIGGER refused", any("ARM only" in e for e in validate_plan(bad)))
    bad = dict(good, max_entries=2)
    check("max_entries 2 refused", any("max_entries" in e for e in validate_plan(bad)))
    bad = plan("p0", "ETHUSDT", "LONG", [pred("RETURN", "GE", "25", "SIGMA", source="LAST", window_s=60)])
    check("SIGMA outside [0.5, 20] refused", any("SIGMA" in e for e in validate_plan(bad)))

    # G-T01 style: PRICE_CROSS with VOLUME_RATIO fires exactly once
    sym = "ETHUSDT"
    T0 = 1_792_000_000_000 - (1_792_000_000_000 % 60_000)
    evs = ok_guards([sym], T0 - 1)
    seq = len(evs)

    def bar(i: int, q: str, Q: str = "0") -> dict:
        nonlocal seq
        seq += 1
        o = T0 + (i - 70) * 60_000
        return {"seq": seq, "type": "bar", "symbol": sym, "tf": "1m", "open_ms": o, "close_ms": o + 59_999, "o": "2000",
                "h": "2001", "l": "1999", "c": "2000", "q": q, "Q": Q, "closed": True, "E": o + 60_000, "rx": o + 60_100}

    def trade(E: int, p: str, rx: int | None = None) -> dict:
        nonlocal seq
        seq += 1
        return {"seq": seq, "type": "trade", "symbol": sym, "p": p, "E": E, "rx": E + 100 if rx is None else rx}

    for i in range(70):
        evs.append(bar(i, "1000"))
    evs.append(bar(70, "5000"))  # closes at T0 + 60,000: VOLUME_RATIO 5
    p1 = plan("g01", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST"),
                                   pred("VOLUME_RATIO", "GE", "3", "RATIO", tf="1m", window_s=60)],
              activated=T0 + 60_000, until=T0 + 600_000)
    evs += [trade(T0 + 60_500, "2005"), trade(T0 + 61_000, "2009"), trade(T0 + 62_000, "2011"),
            trade(T0 + 63_000, "2008"), trade(T0 + 64_000, "2012")]
    out = Evaluator([p1]).run(evs)
    check("G-T01 PRICE_CROSS + VOLUME_RATIO fires once (second cross ignored: max_entries 1)",
          kinds(out, "g01") == ["FIRE"] and [d.seq for d in out if d.kind == "FIRE"] == [evs[-3]["seq"]])
    evs_low = [e if not (e.get("type") == "bar" and e["open_ms"] == T0 + 0 * 60_000 + (70 - 70) * 60_000 and False) else e
               for e in evs]
    evs_low = [dict(e, q="2000") if e.get("type") == "bar" and e["E"] == T0 + 60_000 else e for e in evs_low]
    check("G-T01 counter-case: VOLUME_RATIO 2 < 3 gives no fire", kinds(Evaluator([p1]).run(evs_low), "g01") == [])

    # activated while TRUE waits for FALSE (level predicate)
    p_lvl = plan("lvl", sym, "LONG", [pred("PRICE_LEVEL", "GE", "2010", "PRICE", source="LAST"),
                                      pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1)],
                 activated=T0 + 60_000, until=T0 + 600_000)
    seq = 10_000
    e2 = ok_guards([sym], T0) + [trade(T0 + 60_000, "2011"), trade(T0 + 61_000, "2012"), trade(T0 + 62_000, "2009"),
                                 trade(T0 + 63_000, "2013")]
    out = Evaluator([p_lvl]).run(e2)
    check("a plan activated while TRUE waits for FALSE first (fires on the later edge)",
          kinds(out, "lvl") == ["FIRE"] and out[-1].seq == e2[-1]["seq"])

    # G-T02: BTC shock gives SKIP for an alt long; a REDUCE passes
    seq = 20_000
    base = ok_guards([sym], T0, btc="SHOCK_DOWN", seq0=seq)
    seq += len(base) + 1
    pr = plan("g02e", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST")],
              activated=T0 + 1, until=T0 + 600_000)
    rd = plan("g02r", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST")],
              activated=T0 + 1, until=T0 + 600_000, action="REDUCE")
    e3 = base + [trade(T0 + 1_000, "2000"), trade(T0 + 2_000, "2011")]
    out = Evaluator([pr, rd]).run(e3)
    check("G-T02 BTC SHOCK_DOWN: entry SKIP G6_BTC_SHOCK, reduce FIRE",
          kinds(out, "g02e") == ["SKIP:G6_BTC_SHOCK"] and kinds(out, "g02r") == ["FIRE"])

    # G-T03 late arrival and G-T04 skew at valid_until
    U = T0 + 10_000
    seq = 30_000
    pl = plan("g03", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST")],
              activated=T0 + 1, until=U)
    e4 = ok_guards([sym], T0, seq0=seq)
    seq += len(e4) + 1
    e4 += [trade(T0 + 1_000, "2000"), trade(U - 1, "2011", rx=U + 200)]
    out = Evaluator([pl]).run(e4)
    check("G-T03 late arrival (E before valid_until, receipt after) gives no fire", "FIRE" not in kinds(out, "g03")
          and kinds(out, "g03") == ["EXPIRE"])
    e5 = ok_guards([sym], T0, seq0=seq + 100)
    seq += 200
    e5 += [trade(T0 + 1_000, "2000"), trade(U, "2011", rx=U - 50)]
    out = Evaluator([dict(pl, plan_id="g04")]).run(e5)
    check("G-T04 skew (receipt before E, E exactly at valid_until) gives no fire", kinds(out, "g04") == ["EXPIRE"])
    e6 = ok_guards([sym], T0, seq0=seq + 300)
    seq += 400
    e6 += [trade(T0 + 1_000, "2000"), trade(U - 1, "2011", rx=U - 1)]
    out = Evaluator([dict(pl, plan_id="g04b")]).run(e6)
    check("valid_until exclusive: E = rx = valid_until - 1 fires", kinds(out, "g04b") == ["FIRE"])
    out = Evaluator([dict(pl, plan_id="g04m", fire_margin_ms=5)]).run(e6)
    check("fire margin 5 ms turns the same event into SKIP G4_MARGIN", kinds(out, "g04m") == ["SKIP:G4_MARGIN"])

    # T-SEQ-05 a backward clock step after expiry: the plan stays expired
    seq = 40_000
    e7 = ok_guards([sym], T0, seq0=seq)
    seq += len(e7) + 1
    e7 += [trade(T0 + 1_000, "2000"), trade(U + 1, "2000"), trade(U - 500, "2000", rx=U - 400), trade(U - 300, "2011", rx=U - 200)]
    out = Evaluator([dict(pl, plan_id="s05")]).run(e7)
    check("T-SEQ-05 a backward clock step after expiry does not revive the plan", kinds(out, "s05") == ["EXPIRE"])

    # T-SEQ-06 UNKNOWN clock offset gives SKIP
    seq = 50_000
    e8 = ok_guards([sym], T0, seq0=seq)
    seq += len(e8) + 1
    e8 += [trade(T0 + 1_000, "2000"), dict(trade(T0 + 2_000, "2011"), rx=None)]
    out = Evaluator([dict(pl, plan_id="s06")]).run(e8)
    check("T-SEQ-06 an UNKNOWN clock offset gives SKIP CLOCK_UNKNOWN", kinds(out, "s06") == ["SKIP:CLOCK_UNKNOWN"])

    # T-SEQ-07 invalidation and entry in the same event: invalidation wins
    pinv = plan("s07", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST")],
                inv=[pred("PRICE_LEVEL", "GE", "2011", "PRICE", source="LAST")], activated=T0 + 1, until=T0 + 600_000)
    seq = 60_000
    e9 = ok_guards([sym], T0, seq0=seq)
    seq += len(e9) + 1
    e9 += [trade(T0 + 1_000, "2000"), trade(T0 + 2_000, "2012")]
    out = Evaluator([pinv]).run(e9)
    check("T-SEQ-07 invalidation and entry on the same event: INVALIDATE", kinds(out, "s07") == ["INVALIDATE"])
    pinv2 = dict(pinv, plan_id="s07u", invalidation=[pred("FUNDING", "GE", "10", "BPS")])
    out = Evaluator([pinv2]).run(e9)
    check("R-5 an UNKNOWN pre-entry invalidation SUSPENDS (no fire)", "FIRE" not in kinds(out, "s07u")
          and "SUSPEND" in kinds(out, "s07u"))

    # T-SEQ-09 an OFF cell gives SKIP with rv and adapt_set_id stamped
    seq = 70_000
    e10 = ok_guards([sym], T0, seq0=seq)
    e10.append({"seq": seq + 50, "type": "guard", "name": "CELL", "symbol": "lin_test", "value": "OFF", "E": T0, "rx": T0})
    seq += 60
    e10 += [trade(T0 + 1_000, "2000"), trade(T0 + 2_000, "2011")]
    out = Evaluator([dict(pl, plan_id="s09", valid_until=T0 + 600_000, rv="rv_X1", adapt_set_id="as_Y2")]).run(e10)
    check("T-SEQ-09 OFF cell: SKIP G5_CELL_OFF stamped rv_X1 and as_Y2",
          [(d.kind, d.code, d.rv, d.adapt_set_id) for d in out if d.plan_id == "s09"] == [("SKIP", "G5_CELL_OFF", "rv_X1", "as_Y2")])

    # G-T05 FUNDING across a funding time; TIME_TO_FUNDING
    pf = plan("g05", sym, "SHORT", [pred("PRICE_CROSS", "CROSS_DOWN", "2000", "PRICE", source="MARK"),
                                    pred("FUNDING", "GE", "1", "BPS"), pred("TIME_TO_FUNDING", "LE", "300", "SECONDS")],
              activated=T0, until=T0 + 3_600_000)
    TF = T0 + 1_200_000
    seq = 80_000

    def mk(E: int, p: str, r: str, T: int) -> dict:
        nonlocal seq
        seq += 1
        return {"seq": seq, "type": "mark", "symbol": sym, "p": p, "i": "2000", "r": r, "T": T, "E": E, "rx": E + 100}

    for name, at, nextT, want in (("cross at T-300 s (inclusive) fires", TF - 300_000, TF, ["FIRE"]),
                                  ("cross at T-301 s does not fire", TF - 301_000, TF, []),
                                  ("cross 1 s after the funding time (T moved 8 h on) does not fire", TF + 1_000,
                                   TF + 28_800_000, [])):
        e11 = ok_guards([sym], T0, seq0=seq)
        seq += len(e11) + 1
        e11 += [mk(at - 2_000, "2001", "0.00012", TF if at < TF else nextT),
                mk(at, "1999", "0.00012", TF if at < TF else nextT)]
        res = kinds(Evaluator([pf]).run(e11), "g05")
        check(f"G-T05 FUNDING >= 1 bps and TIME_TO_FUNDING <= 300 s: {name}", res == want, f"{res}")

    # G-T06 time window [50, 59) minutes, start inclusive and end exclusive
    hour = T0 - T0 % 3_600_000 + 3_600_000
    ptw = lambda pid: plan(pid, sym, "LONG", [pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1),  # noqa: E731
                                              pred("MINUTE_OF_HOUR", "GE", "50", "RATIO"),
                                              pred("MINUTE_OF_HOUR", "LE", "58", "RATIO")],
                           activated=hour, until=hour + 3_600_000)
    seq = 90_000
    for name, at, want in (("start inclusive 10:50:00.000", 50 * 60_000, ["FIRE"]),
                           ("inside 10:58:59.999", 58 * 60_000 + 59_999, ["FIRE"]),
                           ("end exclusive 10:59:00.000", 59 * 60_000, [])):
        evx = ok_guards([sym], hour, seq0=seq)
        seq += len(evx) + 1
        evx += [trade(hour + at - 2_000, "2000"), trade(hour + at - 1_500, "1999"), trade(hour + at - 1_000, "1999"),
                trade(hour + at, "2001")]
        res = kinds(Evaluator([ptw("g06")]).run(evx), "g06")
        check(f"G-T06 time window {name}", res == want, f"{res}")
    pew = plan("g06e", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST"),
                                     pred("EVENT_WINDOW", "IS", "0", "STATE")], activated=T0, until=T0 + 600_000)
    seq = 95_000
    evw = ok_guards([sym], T0, seq0=seq)
    seq += len(evw) + 1
    evw += [trade(T0 + 1_000, "2000"), trade(T0 + 5_000, "2011")]
    check("C5 EVENT_WINDOW [start, end): the end instant is outside", kinds(Evaluator([pew], event_windows=[(T0, T0 + 5_000)]).run(evw), "g06e") == ["FIRE"])
    check("C5 EVENT_WINDOW: one ms earlier is inside (no fire)",
          kinds(Evaluator([pew], event_windows=[(T0, T0 + 5_001)]).run(evw), "g06e") == [])

    # G-T07 SPREAD on a thin pair needs the strict top
    psp = plan("g07", sym, "LONG", [pred("PRICE_CROSS", "CROSS_UP", "2010", "PRICE", source="LAST"),
                                    pred("SPREAD", "LE", "5", "BPS")], activated=T0, until=T0 + 600_000)
    seq = 100_000
    e12 = ok_guards([sym], T0, seq0=seq)
    seq += len(e12) + 1
    bk = lambda E, b, a, strict: {"seq": E - T0 + seq, "type": "book", "symbol": sym, "bid": b, "ask": a,  # noqa: E731
                                  "strict": strict, "E": E, "rx": E + 50}
    e12a = e12 + [bk(T0 + 900, "2009", "2010", False), trade(T0 + 1_000, "2000"), trade(T0 + 1_200, "2011")]
    check("G-T07 SPREAD from !bookTicker (not strict) is UNKNOWN: no fire", kinds(Evaluator([psp]).run(e12a), "g07") == [])
    e12b = e12 + [bk(T0 + 900, "2009", "2010", True), trade(T0 + 1_000, "2000"), trade(T0 + 1_200, "2011")]
    check("G-T07 SPREAD from the strict top 4.98 bps <= 5: fires", kinds(Evaluator([psp]).run(e12b), "g07") == ["FIRE"])
    e12c = e12 + [bk(T0 + 900, "2008", "2010", True), trade(T0 + 1_000, "2000"), trade(T0 + 1_200, "2011")]
    check("G-T07 SPREAD 9.96 bps > 5: no fire", kinds(Evaluator([psp]).run(e12c), "g07") == [])

    # G-T08 gap then reconnect gives MISSED_GAP, and a later real cross still fires
    seq = 110_000
    e13 = ok_guards([sym], T0, seq0=seq)
    seq += len(e13) + 1
    e13 += [trade(T0 + 1_000, "2000"), {"seq": seq + 1, "type": "gap", "symbol": sym, "sources": ["LAST"], "E": T0 + 1_500,
                                        "rx": T0 + 1_600}]
    seq += 2
    e13 += [trade(T0 + 5_000, "2015"), trade(T0 + 6_000, "2016")]
    out = Evaluator([dict(pl, plan_id="g08", valid_until=T0 + 600_000)]).run(e13)
    check("G-T08 the first event after a gap is not a cross: MISSED_GAP, no fire",
          kinds(out, "g08") == ["MISSED_GAP:PRICE_CROSS#a0"])
    e13b = e13 + [trade(T0 + 7_000, "2005"), trade(T0 + 8_000, "2012")]
    out = Evaluator([dict(pl, plan_id="g08", valid_until=T0 + 600_000)]).run(e13b)
    check("G-T08 a real cross after the gap fires", kinds(out, "g08") == ["MISSED_GAP:PRICE_CROSS#a0", "FIRE"])

    # RETURN in SIGMA units (z) with a SIGMA_60 fact
    pz = plan("z1", sym, "LONG", [pred("RETURN", "GE", "3", "SIGMA", source="LAST", window_s=5)], activated=T0, until=T0 + 600_000)
    seq = 120_000
    e14 = ok_guards([sym], T0, seq0=seq) + [{"seq": seq + 90, "type": "fact", "name": "SIGMA_60", "symbol": sym,
                                             "value": "0.001", "E": T0, "rx": T0}]
    seq += 100
    # z = ln(P_t/P_ref) / (0.001 * sqrt(5/60)); threshold 3 -> ln >= 0.000866 -> P_t/P_ref >= 1.000866
    e14 += [trade(T0 + 1_000, "2000"), trade(T0 + 2_000, "2000"), trade(T0 + 7_000, "2001.7"), trade(T0 + 7_500, "2001.8")]
    out = Evaluator([pz]).run(e14)
    check("P3 RETURN z: 2001.7/2000 (z 2.94) does not fire, 2001.8/2000 (z 3.11) fires",
          kinds(out, "z1") == ["FIRE"] and out[-1].seq == e14[-1]["seq"])

    # arming coverage goldens (6.6b)
    cat = {"lin_pump"}
    S = lambda aid, at, entries, excl=(), dall=False: {"arm_id": aid, "decided_at_exch": at, "discussion_ref": "d",  # noqa: E731
                                                        "entries": entries, "excluded": list(excl), "disarm_all": dall}
    Ent = lambda sk, sv, state="ARMED", sides="BOTH", f="1.0", vm=60: {"lineage_id": "lin_pump", "scope_kind": sk,  # noqa: E731
                                                                       "scope_value": sv, "state": state, "sides": sides,
                                                                       "size_factor": f, "valid_minutes": vm,
                                                                       "rationale_code": "R"}
    kw = dict(family="CRYPTO", cluster="L1")
    a1 = S("arm_1", 0, [Ent("GLOBAL", "ALL", f="1.0"), Ent("SYMBOL", "ETHUSDT", f="0.5")])
    c = coverage([a1], cat, "lin_pump", "ETHUSDT", "LONG", 1_000, **kw)
    check("arming: the smallest factor of the matching entries; SYMBOL names the scope",
          isinstance(c, Authority) and c.size_factor == Fraction(1, 2) and c.scope_kind == "SYMBOL")
    check("arming: expiry is exclusive", isinstance(coverage([a1], cat, "lin_pump", "ETHUSDT", "LONG", 3_599_999, **kw), Authority)
          and coverage([a1], cat, "lin_pump", "ETHUSDT", "LONG", 3_600_000, **kw) == NotCovered("NOT_ARMED"))
    a2 = S("arm_2", 10, [Ent("FAMILY", "CRYPTO", state="DISARMED")])
    check("arming: DISARM wins over ARMED", coverage([a1, a2], cat, "lin_pump", "ETHUSDT", "LONG", 1_000, **kw)
          == NotCovered("DISARMED"))
    a3 = S("arm_3", 20, [], excl=[{"symbol": "ETHUSDT", "reason": "NEWS"}])
    check("arming: an exclusion beats GLOBAL", coverage([a1, a3], cat, "lin_pump", "ETHUSDT", "LONG", 1_000, **kw)
          == NotCovered("EXCLUDED"))
    check("arming: an unknown lineage is not covered", coverage([a1], cat, "lin_other", "ETHUSDT", "LONG", 1_000, **kw)
          == NotCovered("UNKNOWN_LINEAGE"))
    a4 = S("arm_4", 30, [], dall=True)
    check("arming: disarm_all wins", coverage([a1, a4], cat, "lin_pump", "ETHUSDT", "LONG", 1_000, **kw)
          == NotCovered("DISARM_ALL"))
    check("arming: size_factor 1.5 is malformed", coverage([S("arm_5", 0, [Ent("GLOBAL", "ALL", f="1.5")])], cat,
                                                            "lin_pump", "ETHUSDT", "LONG", 1, **kw) == NotCovered("MALFORMED_ENTRY"))
    check("arming: a side mismatch is not covered", coverage([S("arm_6", 0, [Ent("GLOBAL", "ALL", sides="SHORT")])], cat,
                                                              "lin_pump", "ETHUSDT", "LONG", 1, **kw) == NotCovered("NOT_ARMED"))
    # TP-7: no coverage means no intent (G9)
    seq = 130_000
    e15 = ok_guards([sym], T0, seq0=seq, lineage="lin_pump")
    seq += len(e15) + 1
    e15 += [trade(T0 + 1_000, "2000"), trade(T0 + 2_000, "2011")]
    parm = dict(pl, plan_id="tp7", lineage="lin_pump", authority="ARMING", valid_until=T0 + 600_000)
    check("TP-7 no arming sheet: SKIP G9_NOT_ARMED", kinds(Evaluator([parm], catalogue=cat).run(e15), "tp7") == ["SKIP:G9_NOT_ARMED"])
    sheet = S("arm_7", T0, [Ent("GLOBAL", "ALL")])
    check("TP-7 with a covering arming: FIRE", kinds(Evaluator([parm], sheets=[sheet], catalogue=cat).run(e15), "tp7") == ["FIRE"])

    # G-T09-like calm stream: 20k events, 50 plans; properties TP-1, TP-4, TP-5, TP-6, TP-8, TP-9
    syms = ["S%02dUSDT" % i for i in range(10)]
    x = 12345

    def rnd() -> int:
        nonlocal x
        x = (1103515245 * x + 12345) % (2 ** 31)
        return x

    price = {s: 10_000 for s in syms}
    stream = []
    seqn = 200_000
    for s in syms:
        for g in ok_guards([s], T0, seq0=seqn):
            stream.append(g)
            seqn += 1
    E = T0 + 1
    for _ in range(20_000):
        E += rnd() % 7
        s = syms[rnd() % 10]
        price[s] += (rnd() % 7) - 3
        seqn += 1
        stream.append({"seq": seqn, "type": "trade", "symbol": s, "p": f"{price[s] / 100:.2f}", "E": E,
                       "rx": E + 100 + rnd() % 80})
    plans50 = []
    for i in range(50):
        s = syms[i % 10]
        lvl = f"{(10_000 + (i % 7) - 3) / 100:.2f}"
        op = "CROSS_UP" if i % 2 == 0 else "CROSS_DOWN"
        plans50.append(plan(f"c{i:02d}", s, "LONG" if i % 2 == 0 else "SHORT",
                            [pred("PRICE_CROSS", op, lvl, "PRICE", source="LAST")],
                            activated=T0 + (i * 997) % 20_000, until=T0 + 30_000 + (i * 7919) % 40_000))
    d1 = Evaluator(plans50).run(stream)
    d2 = Evaluator(plans50).run(stream)
    fires = [d for d in d1 if d.kind == "FIRE"]
    check("G-T09-like calm window: 20k events, 50 plans, some fires", 0 < len(fires) <= 50, f"{len(fires)} fires")
    check("TP-4 determinism (same hash twice)", decisions_hash(d1) == decisions_hash(d2), decisions_hash(d1)[:16])
    seq_of = {e["seq"]: e for e in stream}
    tp1 = all(max(seq_of[d.seq]["E"], seq_of[d.seq]["rx"]) < next(p for p in plans50 if p["plan_id"] == d.plan_id)["valid_until"]
              for d in fires)
    check("TP-1 no FIRE at or after valid_until", tp1)
    only = [p for p in plans50 if p["symbol"] == "S03USDT"]
    other = [e for e in stream if e.get("symbol") not in ("S03USDT",) and e["type"] == "trade"]
    other_removed = [e for e in stream if e not in other]
    f_all = [d for d in Evaluator(only).run(stream) if d.kind == "FIRE"]
    f_cut = [d for d in Evaluator(only).run(other_removed) if d.kind == "FIRE"]
    check("TP-5 events of unrelated symbols change no fire", f_all == f_cut, f"{len(f_all)} fires")
    drop = [p for p in plans50 if p["plan_id"] != "c00"]
    f_drop = {(d.seq, d.plan_id) for d in Evaluator(drop).run(stream) if d.kind == "FIRE"}
    check("TP-6 removing a plan never creates a fire", f_drop <= {(d.seq, d.plan_id) for d in fires})
    cut = stream[len(stream) // 2]["E"]
    pert = [dict(e, p=f"{(int(float(e['p']) * 100) + 5) / 100:.2f}") if e["type"] == "trade" and e["E"] > cut else e
            for e in stream]
    before = [d for d in d1 if seq_of[d.seq]["E"] <= cut]
    after_p = [d for d in Evaluator(plans50).run(pert) if seq_of[d.seq]["E"] <= cut]
    check("TP-9 perturbing events after t never changes a decision at or before t", before == after_p)
    unk = [dict(p, plan_id=p["plan_id"] + "u", trigger={"all": p["trigger"]["all"] + [pred("FUNDING", "GE", "0", "BPS")]})
           for p in plans50[:10]]
    check("TP-8 UNKNOWN never fires (no mark data -> FUNDING UNKNOWN)",
          not [d for d in Evaluator(unk).run(stream) if d.kind == "FIRE"])

    print("fraction_eval self-test:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_self_test())
