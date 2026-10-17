"""FX-3: the pump-shape DSL tables and their expander (lane P0-5 draft of tests/unit/trigger/support/streams.py).

Label: SYNTHETIC. Shape sizes are anchored on the seven CAPTURED pump minutes of the sibling capture (see
calibration.json: moves of 555-1626 bps, 1 s moves up to 1021 bps, busiest seconds 255-1255 trades and 80-365 k USD),
but every stream below is scripted, not recorded.

A shape is a TABLE of segments. One segment row:
    (t0_ms, t1_ms, bps0, bps1, trades_per_s, quote_usd_per_trade, taker_buy_pct, spread_bps)
  - the mid moves LINEARLY in basis points from bps0 at t0 to bps1 at t1 (relative to the shape's base price); a jump
    is a short segment (tens of ms), a hold has bps0 == bps1;
  - trades are spaced evenly inside the segment (rate * duration / 1000 of them, rounded half-even), each at the mid
    of its instant rounded half-even to the tick; quantity = quote / price rounded to the step; the taker side
    follows taker_buy_pct with an exact Bresenham pattern (no random numbers anywhere);
  - the strict top (bid, ask) is emitted every 100 ms around the mid with the segment's spread (bid rounded down,
    ask rounded up, at least one tick apart).
Shape-level fields: symbol, base, tick, step, hot_from_ms (strict hot streams for the symbol start there: before it
the trigger sees no trade and no top of this symbol, which is how "cold" symbols are modelled), lag_ms (receipt =
E + lag), funding rate, extra BTC segments, timed states (SURGE_ALARM from scout, BTC_STATE from OP7) and guard
values. Marks come every 1000 ms (mark = index = last trade price; the mark array is universal, so marks exist
before hot_from).

Every shape row carries the decision class a careful reader expects for the two reference plans below, written by
hand from the shape (FIRE, SKIP:<guard code>, LATE, NO_FIRE). The self-test runs the Fraction re-evaluator
(oracles/fraction_eval.py) on the expanded stream and checks that it agrees with the hand-written class and timing
window: two independent views must agree before any golden is pinned (plan L10).

REFERENCE PLANS (draft, SYNTHETIC; the real FAST rule specs are OP12's RULE_CATALOGUE):
  PUMP_LONG  : ENTRY LONG, authority ARMING (lineage lin_pump_ref, GLOBAL arming 60 min)
               ARM      SURGE_ALARM IS 1                                      (window 60 s)
               TRIGGER  all: RETURN(LAST, 1 s) GE 0 bps ; SPREAD LE 10 bps
                        any: RETURN(LAST, 5 s) GE 150 bps ; RETURN(LAST, 30 s) GE 300 bps
  PUMP_REDUCE: the same trigger with action REDUCE (a risk-reducing action: no BTC, liquidity or authority guard)

DESIGN OBSERVATION shown by SPIKE_REVERT_2S (for the lead): a RETURN window needs a strict observation at E <= t - w.
A symbol promoted to the hot lane at hot_from has none until hot_from + w, so every RETURN predicate of a freshly
promoted symbol is UNKNOWN for its window length (5 s here). Scan-grade (scout) prices may not fill it (TRIGGER needs
STRICT data). Either the FastLane seeds the window (for example from the strict REST aggTrades or the hot kline's
open) or FAST rules on promoted symbols must lean on PRICE_CROSS of a level fixed at arming or alarm time.

Run the self-test:  C:/Python314/python.exe -I pump_shapes.py
"""

from __future__ import annotations

import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True  # importing ../../oracles/fraction_eval.py must not leave a __pycache__ there

EPOCH = 1_792_000_020_000  # a whole minute (UTC 2026-10-14 20:27:00), SYNTHETIC time axis

# ---------------------------------------------------------------------------------------------------------------
# THE TABLES
# ---------------------------------------------------------------------------------------------------------------
#                 t0_ms   t1_ms   bps0  bps1  trades/s  usd/trade  buy%  spread_bps
CALM_BTC = [(0, 90_000, 0, 0, 20, 5_000, 50, 1)]

SHAPES: dict[str, dict] = {
    # Every move starts at 40 s: the longest window of the reference plans is 30 s, and a branch still warming up is
    # UNKNOWN, which (Kleene OR, then the FALSE-to-TRUE edge rule) blocks every edge until it is warm. A first draft
    # that moved at 20 s never fired; see the README, observation O-2.
    "STEP": {
        "about": "+700 bps in 800 ms, then holds (anchor: AGTUSDT 2026-10-15 16:50, 555 bps, 450 bps in 1 s)",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 0, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 40_800, 0, 700, 400, 400, 90, 6),
            (40_800, 80_000, 700, 700, 40, 300, 60, 6),
        ],
        "btc": CALM_BTC,
        "states": [(40_050, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {},
        "expect": {"PUMP_LONG": ("FIRE", 40_150, 40_250), "PUMP_REDUCE": ("FIRE", 40_150, 40_250)},
    },
    "RAMP": {
        "about": "+800 bps over 40 s (20 bps/s): only the 30 s branch reaches its bar (anchor: NXPCUSDT 16:45, 790 bps)",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 0, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 80_000, 0, 800, 60, 300, 70, 5),
            (80_000, 90_000, 800, 800, 20, 300, 55, 5),
        ],
        "btc": CALM_BTC,
        "states": [(41_000, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {},
        "expect": {"PUMP_LONG": ("FIRE", 54_800, 55_600), "PUMP_REDUCE": ("FIRE", 54_800, 55_600)},
    },
    "SPIKE_REVERT_2S": {
        "about": "+300 bps in 200 ms, back to base by 1.5 s; COLD symbol (hot streams start 1.6 s after the move)",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 41_600, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 40_200, 0, 300, 300, 400, 95, 8),
            (40_200, 41_500, 300, 0, 200, 400, 10, 8),
            (41_500, 60_000, 0, 0, 10, 200, 50, 4),
        ],
        "btc": CALM_BTC,
        "states": [(40_050, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {},
        "expect": {"PUMP_LONG": ("LATE", None, None), "PUMP_REDUCE": ("LATE", None, None)},
    },
    "SPIKE_REVERT_2S_HOT": {
        "about": "the same spike on a symbol already hot: the 5 s branch fires inside the spike",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 0, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 40_200, 0, 300, 300, 400, 95, 8),
            (40_200, 41_500, 300, 0, 200, 400, 10, 8),
            (41_500, 60_000, 0, 0, 10, 200, 50, 4),
        ],
        "btc": CALM_BTC,
        "states": [(40_010, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {},
        "expect": {"PUMP_LONG": ("FIRE", 40_090, 40_130), "PUMP_REDUCE": ("FIRE", 40_090, 40_130)},
    },
    "THIN_BOOK_PUMP": {
        "about": "the STEP move on a thin book: spread 8 bps passes the trigger, the liquidity pre-check (G7) fails",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 0, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 2, 50, 50, 8),
            (40_000, 40_800, 0, 700, 100, 80, 90, 8),
            (40_800, 80_000, 700, 700, 5, 50, 60, 8),
        ],
        "btc": CALM_BTC,
        "states": [(40_050, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {"LIQ_OK": "FALSE"},
        "expect": {"PUMP_LONG": ("SKIP:G7_LIQUIDITY", 40_150, 40_350), "PUMP_REDUCE": ("FIRE", 40_150, 40_350)},
    },
    "THIN_BOOK_WIDE": {
        "about": "the STEP move with a 30 bps spread: SPREAD <= 10 bps keeps the trigger FALSE",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 0, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 2, 50, 50, 30),
            (40_000, 40_800, 0, 700, 100, 80, 90, 30),
            (40_800, 80_000, 700, 700, 5, 50, 60, 30),
        ],
        "btc": CALM_BTC,
        "states": [(40_050, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {},
        "expect": {"PUMP_LONG": ("NO_FIRE", None, None), "PUMP_REDUCE": ("NO_FIRE", None, None)},
    },
    "BTC_SHOCK": {
        "about": "BTC -250 bps over 60 s (BTC_STATE SHOCK_DOWN from 30 s, as OP7 would latch it), then an alt STEP at 40 s",
        "symbol": "ALTUSDT", "base": "1.0000", "tick": "0.0001", "step": "1", "hot_from_ms": 0, "lag_ms": 150,
        "segments": [
            (0, 40_000, 0, 0, 5, 200, 50, 4),
            (40_000, 40_800, 0, 700, 400, 400, 90, 6),
            (40_800, 80_000, 700, 700, 40, 300, 60, 6),
        ],
        "btc": [(0, 10_000, 0, 0, 20, 5_000, 50, 1), (10_000, 70_000, 0, -250, 80, 20_000, 20, 1),
                (70_000, 90_000, -250, -250, 20, 5_000, 50, 1)],
        "states": [(30_000, "GLOBAL", "BTC_STATE", "SHOCK_DOWN"), (40_050, "ALTUSDT", "SURGE_ALARM", "TRUE")],
        "guards": {},
        "expect": {"PUMP_LONG": ("SKIP:G6_BTC_SHOCK", 40_150, 40_250), "PUMP_REDUCE": ("FIRE", 40_150, 40_250)},
    },
}

# The first-draft STEP (move at 20 s, before the 30 s branch is warm) kept as a NAMED counter-example: the oracle
# gives no decision at all, which is what the edge rule implies; OP6/OP13 should pin it as a golden too.
STEP_COLD_WINDOW = dict(SHAPES["STEP"], about="STEP with the move at 20 s, inside the 30 s warm-up: no edge, no fire",
                        segments=[(0, 20_000, 0, 0, 5, 200, 50, 4), (20_000, 20_800, 0, 700, 400, 400, 90, 6),
                                  (20_800, 60_000, 700, 700, 40, 300, 60, 6)],
                        states=[(20_050, "ALTUSDT", "SURGE_ALARM", "TRUE")],
                        expect={"PUMP_LONG": ("NO_FIRE", None, None), "PUMP_REDUCE": ("NO_FIRE", None, None)})
SHAPES["STEP_IN_WARMUP"] = STEP_COLD_WINDOW

# ---------------------------------------------------------------------------------------------------------------
# THE EXPANDER
# ---------------------------------------------------------------------------------------------------------------


def _round_tick(x: Fraction, tick: Fraction, mode: str = "even") -> Fraction:
    n = x / tick
    if mode == "down":
        k = n.numerator // n.denominator
    elif mode == "up":
        k = -((-n.numerator) // n.denominator)
    else:
        k = round(n)  # exact half-even on a Fraction
    return k * tick


def _fmt(x: Fraction, tick: Fraction) -> str:
    places = 0
    while (tick * 10 ** places).denominator != 1:
        places += 1
    n = x * 10 ** places
    assert n.denominator == 1, (x, tick)
    s = str(abs(n.numerator)).rjust(places + 1, "0")
    out = s[:-places] + "." + s[-places:] if places else s
    return ("-" if n < 0 else "") + out


def _dec_str(tick: str) -> Fraction:
    return Fraction(tick)


def _mid_bps(segments: list[tuple], t: int) -> Fraction | None:
    for t0, t1, b0, b1, *_ in segments:
        if t0 <= t < t1:
            return Fraction(b0) + Fraction(b1 - b0) * Fraction(t - t0, t1 - t0)
    return None


def _seg_at(segments: list[tuple], t: int) -> tuple | None:
    for seg in segments:
        if seg[0] <= t < seg[1]:
            return seg
    return None


def _trades(symbol: str, segments: list[tuple], base: Fraction, tick: Fraction, step: Fraction) -> list[tuple]:
    out = []
    for t0, t1, b0, b1, rate, usd, buy_pct, _spread in segments:
        dur = t1 - t0
        n = round(Fraction(rate * dur, 1000))
        acc = 0
        for k in range(n):
            t = t0 + int(Fraction(dur) * (2 * k + 1) / (2 * n))
            mid = base * (1 + _mid_bps(segments, t) / 10_000)
            px = _round_tick(mid, tick)
            qty = max(step, _round_tick(Fraction(usd) / px, step))
            acc += buy_pct
            buyer_taker = acc >= 100
            if buyer_taker:
                acc -= 100
            out.append((t, symbol, px, qty, buyer_taker))
    return out


def expand(shape: dict) -> list[dict]:
    """The event list in the fraction_eval schema, ordered by (E, kind order, symbol), seq from 1."""
    sym = shape["symbol"]
    base, tick, step = Fraction(shape["base"]), _dec_str(shape["tick"]), _dec_str(shape["step"])
    hot = shape["hot_from_ms"]
    lag = shape["lag_ms"]
    segs = shape["segments"]
    end = max(s[1] for s in segs)
    raw: list[tuple] = []  # (t, order, symbol, event dict without seq/E/rx)
    for t, s, px, qty, buy in _trades(sym, segs, base, tick, step):
        if t >= hot:
            raw.append((t, 3, s, {"type": "trade", "symbol": s, "p": _fmt(px, tick), "q": _fmt(qty, step),
                                  "buyer_taker": buy}))
    btick = Fraction("0.1")
    bbase = Fraction(100000)
    for t, s, px, qty, buy in _trades("BTCUSDT", shape["btc"], bbase, btick, Fraction("0.001")):
        raw.append((t, 3, s, {"type": "trade", "symbol": s, "p": _fmt(px, btick), "q": _fmt(qty, Fraction("0.001")),
                              "buyer_taker": buy}))
    for t in range(0, end, 100):
        if t < hot:
            continue
        seg = _seg_at(segs, t)
        mid = base * (1 + _mid_bps(segs, t) / 10_000)
        half = mid * Fraction(seg[7], 20_000)
        bid = _round_tick(mid - half, tick, "down")
        ask = max(bid + tick, _round_tick(mid + half, tick, "up"))
        raw.append((t, 2, sym, {"type": "book", "symbol": sym, "bid": _fmt(bid, tick), "ask": _fmt(ask, tick),
                                "strict": True}))
    last_px = base
    trades_sorted = sorted((t, px) for t, s, px, _, _ in _trades(sym, segs, base, tick, step))
    j = 0
    funding_T = (EPOCH // 28_800_000 + 1) * 28_800_000
    for t in range(0, end, 1000):
        while j < len(trades_sorted) and trades_sorted[j][0] <= t:
            last_px = trades_sorted[j][1]
            j += 1
        raw.append((t, 1, sym, {"type": "mark", "symbol": sym, "p": _fmt(last_px, tick), "i": _fmt(last_px, tick),
                                "r": shape.get("funding", "0.00010000"), "T": funding_T}))
    for t, scope, name, value in shape["states"]:
        raw.append((t, 0, scope, {"type": "state", "symbol": scope, "name": name, "value": value}))
    guards = {"DATA_OK": "TRUE", "EXEC_OK": "TRUE", "FLAT": "TRUE", "LIQ_OK": "TRUE"}
    guards.update(shape["guards"])
    pre = [{"type": "guard", "symbol": "GLOBAL", "name": "DATA_OK", "value": "TRUE"},
           {"type": "state", "symbol": "GLOBAL", "name": "BTC_STATE", "value": "NORMAL"},
           {"type": "guard", "symbol": "lin_pump_ref", "name": "CELL", "value": "ON"}]
    pre += [{"type": "guard", "symbol": sym, "name": k, "value": v} for k, v in sorted(guards.items())]
    events = []
    seq = 0
    for e in pre:
        seq += 1
        events.append(dict(e, seq=seq, E=EPOCH - 1, rx=EPOCH - 1))
    for t, order, s, e in sorted(raw, key=lambda x: (x[0], x[1], x[2], x[3].get("p", ""))):
        seq += 1
        events.append(dict(e, seq=seq, E=EPOCH + t, rx=EPOCH + t + lag))
    return events


def reference_plans() -> list[dict]:
    from fraction_eval import plan, pred  # noqa: PLC0415 - path set by the caller
    trig_all = [pred("RETURN", "GE", "0", "BPS", source="LAST", window_s=1), pred("SPREAD", "LE", "10", "BPS")]
    trig_any = [pred("RETURN", "GE", "150", "BPS", source="LAST", window_s=5),
                pred("RETURN", "GE", "300", "BPS", source="LAST", window_s=30)]
    arm = [pred("SURGE_ALARM", "IS", "1", "STATE")]
    common = dict(any_=trig_any, arm=arm, arm_window_s=60, created=EPOCH, activated=EPOCH, until=EPOCH + 3_000_000,
                  lineage="lin_pump_ref", origin="FAST")
    return [plan("PUMP_LONG", "ALTUSDT", "LONG", trig_all, authority="ARMING", **common),
            plan("PUMP_REDUCE", "ALTUSDT", "LONG", trig_all, action="REDUCE", authority="ARMING", **common)]


def arming_sheet() -> dict:
    return {"arm_id": "arm_ref_1", "decided_at_exch": EPOCH - 1, "discussion_ref": "dsc_ref", "disarm_all": False,
            "excluded": [], "entries": [{"lineage_id": "lin_pump_ref", "scope_kind": "GLOBAL", "scope_value": "ALL",
                                         "state": "ARMED", "sides": "BOTH", "size_factor": "0.5", "valid_minutes": 60,
                                         "rationale_code": "REF"}]}


def run_shape(name: str):
    import fraction_eval as fe  # noqa: PLC0415
    ev = fe.Evaluator(reference_plans(), sheets=[arming_sheet()], catalogue={"lin_pump_ref"},
                      families={"ALTUSDT": "CRYPTO"})
    events = expand(SHAPES[name])
    return events, ev.run(events)


def classify(events: list[dict], decs: list, plan_id: str) -> tuple[str, int | None]:
    by_seq = {e["seq"]: e for e in events}
    mine = [d for d in decs if d.plan_id == plan_id and d.kind in ("FIRE", "SKIP")]
    if not mine:
        return "NONE", None
    d = mine[0]
    return (d.kind if d.kind == "FIRE" else f"SKIP:{d.code}"), by_seq[d.seq]["E"] - EPOCH


# ---------------------------------------------------------------------------------------------------------------
# self-test
# ---------------------------------------------------------------------------------------------------------------

def _self_test() -> int:
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here.parent.parent / "oracles"))  # .cache/p10-design/oracles (this lane's own code)
    fails = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not cond:
            fails += 1

    import fraction_eval as fe  # noqa: PLC0415
    for p in reference_plans():
        check(f"reference plan {p['plan_id']} validates against TV v1", fe.validate_plan(p) == [], str(fe.validate_plan(p)))
    a = expand(SHAPES["STEP"])
    b = expand(SHAPES["STEP"])
    check("expansion is deterministic", a == b and len(a) > 1000, f"{len(a)} events")
    check("events are in E order with unique seq", all(x["E"] <= y["E"] for x, y in zip(a, a[1:]))
          and len({e["seq"] for e in a}) == len(a))
    tops = [e for e in a if e["type"] == "book"]
    check("every strict top has bid < ask", all(Fraction(e["bid"]) < Fraction(e["ask"]) for e in tops))
    peak = max(Fraction(e["p"]) for e in a if e["type"] == "trade" and e["symbol"] == "ALTUSDT")  # noqa
    check("STEP peaks at +700 bps on the tick", peak == Fraction("1.0700"), str(peak))
    cold = expand(SHAPES["SPIKE_REVERT_2S"])
    check("a cold symbol has no strict trade or top before hot_from",
          all(e["E"] - EPOCH >= 41_600 for e in cold if e["type"] in ("trade", "book") and e["symbol"] == "ALTUSDT"))
    for name, shape in SHAPES.items():
        events, decs = run_shape(name)
        for pid, (want, lo, hi) in shape["expect"].items():
            got, at = classify(events, decs, pid)
            if want in ("LATE", "NO_FIRE"):
                ok = got == "NONE"
            else:
                ok = got == want and lo <= at <= hi
            check(f"{name} / {pid}: expected {want}" + (f" in [{lo}, {hi}] ms" if lo is not None else ""), ok,
                  f"oracle {got}" + (f" at {at} ms" if at is not None else ""))
        h = fe.decisions_hash(decs)
        check(f"{name}: oracle decision hash is stable", h == fe.decisions_hash(run_shape(name)[1]), h[:16])
    print("pump_shapes self-test:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    return 1 if fails else 0


def dump_expected(path: Path) -> None:
    """Write the oracle's decisions per shape (DRAFT goldens, SYNTHETIC; regenerated by the oracle, never by product
    code) with the hand-written class beside each, the event count and the decision hash."""
    import json  # noqa: PLC0415
    import fraction_eval as fe  # noqa: PLC0415
    out = {"label": "SYNTHETIC (DRAFT goldens from oracles/fraction_eval.py)", "epoch_ms": EPOCH, "shapes": {}}
    for name, shape in SHAPES.items():
        events, decs = run_shape(name)
        by_seq = {e["seq"]: e for e in events}
        out["shapes"][name] = {
            "about": shape["about"], "events": len(events), "decision_hash": fe.decisions_hash(decs),
            "expected_by_hand": {k: list(v) for k, v in shape["expect"].items()},
            "decisions": [{"seq": d.seq, "t_ms": by_seq[d.seq]["E"] - EPOCH, "plan": d.plan_id, "kind": d.kind,
                           "code": d.code} for d in decs],
        }
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--dump":
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "oracles"))
        dump_expected(Path(sys.argv[2]))
        sys.exit(0)
    sys.exit(_self_test())
