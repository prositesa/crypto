"""Fraction reference oracle: OP7 ranking (attention_score, rank, select_hot, brain_candidates).

Lane P0-5 draft for tests/unit/scanner/oracles/ranker.py (plan OP7 "Ranking", 4.1 hot membership, L7, L10).
Stdlib only, exact Fractions, sorted iteration, ties broken by the symbol string. Nothing here reads a clock: every
function takes now_ms. Field names bench, balance, target, goal, objective and pnl are REFUSED as inputs (SP-9).

The plan fixes the rules but not every number or tie rule. Where it is silent this oracle states its reading in the
docstring (marked READING); the lead confirms or changes each before goldens are pinned. Readings:
  R1 attention_score = sum(w_i * c_i over PRESENT components) / sum(w_i over ALL components). Components are already
     oriented "higher is better" and lie in [0, 1]. A missing component adds 0 and is flagged: never imputed, never
     renormalised away, so INSUFFICIENT_DATA can never raise a score (SP-8) and "a missing component imputed as 1" is
     a visible mutation. The score is UNCALIBRATED and not a probability.
  R2 rank order: score descending, then symbol ascending. Rank 1 is best.
  R3 pins (BTCUSDT, ETHUSDT, held, admitted-plan and watch symbols) are always hot and never shed, even when they are
     not eligible for entry (a held symbol on a frozen pair stays watched). SP-1 applies to non-pinned members.
  R4 enter: an alarm (when alarm_enter) or rank <= rank_enter held continuously for >= enter_after_ms; leave: rank >
     rank_leave (or unranked) held continuously for >= leave_after_ms, with no plan and no position; an ineligible
     non-pinned member leaves at once.
  R5 capacity: when full, an entrant (alarm first, then by rank, then symbol) evicts the worst evictable member
     (largest rank, unranked worst, then symbol) only if it is an alarm or ranks strictly better; never a pin and never
     a symbol with a plan or position.
  R6 family limits: crypto >= crypto_min is a RESERVE (a non-crypto entrant may not evict a crypto member that would
     take crypto below it); TradFi <= tradfi_max and only while its session is open; COIN-M <= coinm_max; quarterly
     <= quarterly_max. Pins count toward the totals but are never removed for them.
  R7 churn: at most max_adds_per_s additions in any 1000 ms (sliding), pins first.
  R8 brain_candidates: deficit round-robin over the families that have an admissible candidate this cycle (weights
     renormalised over them: the "unused share rolls over"); a family's deficit carries across cycles while it has
     candidates and resets to 0 when it has none; filters: dedupe_s per symbol unless the side flips, at most
     sector_cap per underlyingSubType per pack, BTC shock against the side (non-BTC only), families whose margin asset
     has zero available balance consume no quota; within a family the order is score descending, then symbol.

Self-test: C:/Python314/python.exe -I ranker.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from fractions import Fraction

COMPONENTS = ("EV", "RR", "LIQUIDITY", "VOLATILITY", "REGIME", "EXEC_QUALITY", "SETUP_HISTORY", "FUNDING", "OI",
              "VOLUME", "CORRELATION", "EXPOSURE", "INVALIDATION")  # M§15, plan OP7 "Ranking"
FORBIDDEN = frozenset({"bench", "balance", "target", "goal", "objective", "pnl"})
FAMILIES = ("CRYPTO", "TRADFI", "COINM", "QUARTERLY")


def fr(x: object) -> Fraction:
    if isinstance(x, (bool, float)):
        raise TypeError(f"refused non-exact number {x!r}")
    if isinstance(x, (int, Fraction)):
        return Fraction(x)
    if isinstance(x, str):
        return Fraction(x)
    raise TypeError(type(x).__name__)


def _refuse_forbidden(names) -> None:
    for n in names:
        low = str(n).lower()
        if any(f in low for f in FORBIDDEN):
            raise ValueError(f"forbidden input field {n!r} (SP-9)")


# ---------------------------------------------------------------------------------------------------------------
# attention_score and rank
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Score:
    value: Fraction
    missing: tuple[str, ...]


def attention_score(components: dict, weights: dict) -> Score:
    _refuse_forbidden(components)
    _refuse_forbidden(weights)
    for k in components:
        if k not in COMPONENTS:
            raise ValueError(f"unknown component {k!r}")
    w = {k: fr(weights[k]) for k in COMPONENTS}
    if any(v < 0 for v in w.values()) or sum(w.values()) <= 0:
        raise ValueError("weights must be >= 0 with a positive total")
    total = Fraction(0)
    missing = []
    for k in COMPONENTS:
        v = components.get(k)
        if v is None:
            missing.append(k)
            continue
        c = fr(v)
        if not (0 <= c <= 1):
            raise ValueError(f"component {k} outside [0, 1]: {c}")
        total += w[k] * c
    return Score(total / sum(w.values()), tuple(missing))


def rank(scores: dict[str, Fraction]) -> list[str]:
    return [s for s, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))]


# ---------------------------------------------------------------------------------------------------------------
# select_hot (stepped)
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class HotConfig:
    max_symbols: int = 40
    rank_enter: int = 30
    rank_leave: int = 60
    enter_after_ms: int = 3_000
    leave_after_ms: int = 120_000
    max_adds_per_s: int = 4
    alarm_enter: bool = True
    crypto_min: int = 14
    tradfi_max: int = 6
    coinm_max: int = 2
    quarterly_max: int = 2


@dataclass
class HotState:
    hot: set = field(default_factory=set)
    top_since: dict = field(default_factory=dict)      # symbol -> first ms of the current run with rank <= enter
    out_since: dict = field(default_factory=dict)      # symbol -> first ms of the current run with rank > leave
    adds: list = field(default_factory=list)           # ms of recent additions


def select_hot_step(st: HotState, cfg: HotConfig, now_ms: int, ranking: list[str], family: dict[str, str],
                    eligible: set, pins: set, alarms: set, engaged: set, tradfi_open: set) -> dict:
    """One evaluation at now_ms. engaged = symbols with an admitted plan or a position (never removed).
    Returns {"added": [...], "removed": [...], "skipped": {symbol: reason}}; st is updated in place."""
    pos = {s: i + 1 for i, s in enumerate(ranking)}
    big = len(ranking) + 10 ** 9
    r = lambda s: pos.get(s, big)  # noqa: E731
    for s in set(st.top_since) | set(ranking):
        if r(s) <= cfg.rank_enter:
            st.top_since.setdefault(s, now_ms)
        else:
            st.top_since.pop(s, None)
    for s in st.hot | set(st.out_since):
        if r(s) > cfg.rank_leave:
            st.out_since.setdefault(s, now_ms)
        else:
            st.out_since.pop(s, None)
    removed: list[str] = []
    skipped: dict[str, str] = {}
    protected = pins | engaged
    for s in sorted(st.hot):
        if s in protected:
            continue
        fam = family.get(s, "CRYPTO")
        if s not in eligible or (fam == "TRADFI" and s not in tradfi_open):
            removed.append(s)
        elif s in st.out_since and now_ms - st.out_since[s] >= cfg.leave_after_ms:
            removed.append(s)
    for s in removed:
        st.hot.discard(s)
    st.adds = [t for t in st.adds if now_ms - t < 1000]

    def fam_count(f: str) -> int:
        return sum(1 for x in st.hot if family.get(x, "CRYPTO") == f)

    def fam_cap(f: str) -> int | None:
        return {"TRADFI": cfg.tradfi_max, "COINM": cfg.coinm_max, "QUARTERLY": cfg.quarterly_max}.get(f)

    added: list[str] = []
    pin_queue = sorted(p for p in pins if p not in st.hot)
    cand = []
    for s in ranking + sorted(alarms - set(ranking)):
        if s in st.hot or s in pins or s not in eligible:
            continue
        fam = family.get(s, "CRYPTO")
        if fam == "TRADFI" and s not in tradfi_open:
            skipped[s] = "SESSION_CLOSED"
            continue
        is_alarm = cfg.alarm_enter and s in alarms
        if is_alarm or (s in st.top_since and now_ms - st.top_since[s] >= cfg.enter_after_ms):
            cand.append((0 if is_alarm else 1, r(s), s))
    cand.sort()
    queue = [(p, True) for p in pin_queue] + [(s, False) for _, _, s in cand]
    for s, is_pin in queue:
        if len(st.adds) >= cfg.max_adds_per_s:
            skipped[s] = "CHURN"
            continue
        fam = family.get(s, "CRYPTO")
        cap = fam_cap(fam)
        if not is_pin and cap is not None and fam_count(fam) >= cap:
            skipped[s] = f"FAMILY_MAX_{fam}"
            continue
        if not is_pin and len(st.hot) >= cfg.max_symbols:
            is_alarm = cfg.alarm_enter and s in alarms
            victims = sorted((x for x in st.hot if x not in protected), key=lambda x: (-r(x), x))
            victim = None
            for v in victims:
                vf = family.get(v, "CRYPTO")
                if vf == "CRYPTO" and fam != "CRYPTO" and fam_count("CRYPTO") <= cfg.crypto_min:
                    continue
                victim = v
                break
            if victim is None or not (is_alarm or r(s) < r(victim)):
                skipped[s] = "FULL"
                continue
            st.hot.discard(victim)
            removed.append(victim)
        st.hot.add(s)
        st.adds.append(now_ms)
        added.append(s)
    return {"added": added, "removed": removed, "skipped": skipped}


# ---------------------------------------------------------------------------------------------------------------
# brain_candidates (deficit round-robin)
# ---------------------------------------------------------------------------------------------------------------

DEFAULT_WEIGHTS = {"CRYPTO": Fraction(6, 10), "TRADFI": Fraction(25, 100), "COINM": Fraction(1, 10),
                   "QUARTERLY": Fraction(5, 100)}


@dataclass
class CandState:
    deficit: dict = field(default_factory=lambda: {f: Fraction(0) for f in FAMILIES})
    last_sent: dict = field(default_factory=dict)  # symbol -> (ms, side)


def brain_candidates(st: CandState, now_ms: int, rows: list[dict], *, per_cycle: int = 3, sector_cap: int = 2,
                     dedupe_ms: int = 3_600_000, weights: dict | None = None, btc_state: str = "NORMAL",
                     tradfi_open: bool = True, zero_balance_families: frozenset = frozenset()) -> list[dict]:
    """rows: {"symbol", "side" LONG|SHORT, "score" (decimal string or Fraction), "family", "sector"}.
    Returns the picked rows in pick order; st (deficits, last_sent) is updated."""
    weights = {k: fr(v) for k, v in (weights or DEFAULT_WEIGHTS).items()}
    for row in rows:
        _refuse_forbidden(row)

    def admissible(row: dict) -> bool:
        s, side = row["symbol"], row["side"]
        if row["family"] == "TRADFI" and not tradfi_open:
            return False
        if row["family"] in zero_balance_families:
            return False
        if s != "BTCUSDT":
            if btc_state == "SHOCK_DOWN" and side == "LONG":
                return False
            if btc_state == "SHOCK_UP" and side == "SHORT":
                return False
        prev = st.last_sent.get(s)
        if prev is not None and now_ms - prev[0] < dedupe_ms and prev[1] == side:
            return False
        return True

    queues: dict[str, list[dict]] = {f: [] for f in FAMILIES}
    best_per_symbol: dict[str, dict] = {}
    for row in sorted(rows, key=lambda x: (-fr(x["score"]), x["symbol"], x["side"])):
        if row["symbol"] in best_per_symbol or not admissible(row):
            continue
        best_per_symbol[row["symbol"]] = row
        queues[row["family"]].append(row)
    picked: list[dict] = []
    sectors: dict[str, int] = {}

    def head(f: str) -> dict | None:
        q = queues[f]
        while q and sectors.get(q[0]["sector"], 0) >= sector_cap:
            q.pop(0)
        return q[0] if q else None

    while len(picked) < per_cycle:
        active = [f for f in FAMILIES if head(f) is not None]
        for f in FAMILIES:
            if f not in active:
                st.deficit[f] = Fraction(0)
        if not active:
            break
        wsum = sum(weights[f] for f in active)
        for f in active:
            st.deficit[f] += weights[f] / wsum
            while st.deficit[f] >= 1 and len(picked) < per_cycle and head(f) is not None:
                row = queues[f].pop(0)
                sectors[row["sector"]] = sectors.get(row["sector"], 0) + 1
                picked.append(row)
                st.last_sent[row["symbol"]] = (now_ms, row["side"])
                st.deficit[f] -= 1
    return picked


# ---------------------------------------------------------------------------------------------------------------
# self-test
# ---------------------------------------------------------------------------------------------------------------

def _self_test() -> int:
    fails = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not cond:
            fails += 1

    W = {k: 1 for k in COMPONENTS}
    full = {k: "0.5" for k in COMPONENTS}
    s_full = attention_score(full, W)
    check("score of all 0.5 with equal weights is 1/2", s_full.value == Fraction(1, 2) and s_full.missing == ())
    part = dict(full)
    part["OI"] = None
    s_part = attention_score(part, W)
    check("SP-8 a missing component lowers the score and is flagged", s_part.value < s_full.value
          and s_part.missing == ("OI",), f"{s_part.value}")
    worst = dict(full)
    worst["OI"] = "0"
    check("SP-8 missing never beats the worst present value (equal, not higher)",
          s_part.value == attention_score(worst, W).value)
    imputed_one = dict(full)
    imputed_one["OI"] = "1"
    check("mutation 'missing imputed as 1' would change the score", attention_score(imputed_one, W).value != s_part.value)
    for bad in ({"bench_bps": "1"}, {"balance": "1"}):
        try:
            attention_score({**full, **bad}, W)
            check(f"SP-9 field {list(bad)[0]} refused", False)
        except ValueError:
            check(f"SP-9 field {list(bad)[0]} refused", True)
    try:
        attention_score({**full, "EV": 0.5}, W)
        check("a float component is refused", False)
    except TypeError:
        check("a float component is refused", True)
    check("rank: score desc then symbol asc", rank({"BBB": Fraction(1), "AAA": Fraction(1), "CCC": Fraction(2)})
          == ["CCC", "AAA", "BBB"])
    check("SP-3 rank is permutation invariant", rank(dict(reversed(list({"X": Fraction(1), "A": Fraction(1)}.items()))))
          == rank({"X": Fraction(1), "A": Fraction(1)}))

    # select_hot
    cfg = HotConfig()
    syms = [f"C{i:03d}USDT" for i in range(100)]
    fam = {s: "CRYPTO" for s in syms}
    fam.update({"BTCUSDT": "CRYPTO", "ETHUSDT": "CRYPTO"})
    elig = set(syms) | {"BTCUSDT", "ETHUSDT"}
    pins = {"BTCUSDT", "ETHUSDT"}
    st = HotState()
    out = select_hot_step(st, cfg, 0, syms, fam, elig, pins, set(), set(), set())
    check("pins enter first; nobody enters before 3 s in the top 30", out["added"] == ["BTCUSDT", "ETHUSDT"]
          and st.hot == pins)
    out = select_hot_step(st, cfg, 2_999, syms, fam, elig, pins, set(), set(), set())
    check("2,999 ms in the top 30 is not enough", out["added"] == [])
    out = select_hot_step(st, cfg, 3_000, syms, fam, elig, pins, set(), set(), set())
    check("at 3,000 ms the best 4 enter (churn 4 per second)", out["added"] == syms[:4]
          and out["skipped"].get(syms[4]) == "CHURN")
    t = 3_000
    for _ in range(10):
        t += 1000
        select_hot_step(st, cfg, t, syms, fam, elig, pins, set(), set(), set())
    check("after the churn drains the top 30 plus pins are hot", st.hot == pins | set(syms[:30]), f"{len(st.hot)}")
    out = select_hot_step(st, cfg, t + 1, syms, fam, elig, pins, {syms[90]}, set(), set())
    check("an alarm enters at once", syms[90] in out["added"])
    moved = syms[30:] + syms[:30]  # the old top 30 fall to ranks 71-100
    base = t + 1
    select_hot_step(st, cfg, base, moved, fam, elig, pins, set(), set(), set())
    out = select_hot_step(st, cfg, base + 119_999, moved, fam, elig, pins, set(), {syms[0]}, set())
    check("119,999 ms outside the top 60 is not enough to leave", not (set(out["removed"]) & set(syms[:30])))
    out = select_hot_step(st, cfg, base + 120_000, moved, fam, elig, pins, set(), {syms[0]}, set())
    check("at 120,000 ms the old top leave, except the engaged one and the pins",
          syms[0] in st.hot and pins <= st.hot and not (set(syms[1:30]) & st.hot), f"removed {len(out['removed'])}")
    # capacity, eviction and quotas
    cfg2 = HotConfig(max_symbols=4, max_adds_per_s=100, crypto_min=2, tradfi_max=1)
    fam2 = {"BTCUSDT": "CRYPTO", "ETHUSDT": "CRYPTO", "A": "CRYPTO", "B": "CRYPTO", "T1": "TRADFI", "T2": "TRADFI",
            "Q1": "QUARTERLY"}
    st2 = HotState()
    order = ["A", "B", "T1", "T2", "Q1"]
    elig2 = set(fam2)
    select_hot_step(st2, cfg2, 0, order, fam2, elig2, pins, set(), set(), {"T1", "T2"})
    select_hot_step(st2, cfg2, 3_000, order, fam2, elig2, pins, set(), set(), {"T1", "T2"})
    check("full at 4 with pins and the two best crypto", st2.hot == pins | {"A", "B"})
    out = select_hot_step(st2, cfg2, 3_001, order, fam2, elig2, pins, {"T1"}, set(), {"T1", "T2"})
    check("an alarm on a full set evicts the worst evictable member", "T1" in out["added"] and "B" in out["removed"])
    out = select_hot_step(st2, cfg2, 3_002, order, fam2, elig2, pins, {"T2"}, set(), {"T1", "T2"})
    check("TradFi max 1 blocks a second TradFi entrant", out["skipped"].get("T2") == "FAMILY_MAX_TRADFI")
    st3 = HotState(hot={"BTCUSDT", "ETHUSDT", "A", "T1"})
    out = select_hot_step(st3, cfg2, 10, order, fam2, elig2, pins, set(), set(), set())
    check("a TradFi member leaves when its session closes", "T1" in out["removed"])
    st4 = HotState(hot={"BTCUSDT", "ETHUSDT", "A", "B"})
    cfg4 = HotConfig(max_symbols=4, max_adds_per_s=100, crypto_min=4)
    out = select_hot_step(st4, cfg4, 0, ["A", "B", "Q1"], fam2, elig2, pins, {"Q1"}, set(), set())
    check("the crypto reserve: a quarterly alarm cannot evict crypto below crypto_min",
          out["skipped"].get("Q1") == "FULL" and st4.hot == {"BTCUSDT", "ETHUSDT", "A", "B"})
    st5 = HotState(hot={"BTCUSDT", "ETHUSDT", "A"})
    out = select_hot_step(st5, cfg2, 0, order, fam2, elig2 - {"BTCUSDT", "A"}, pins, set(), set(), set())
    check("R3 a pinned ineligible symbol stays; an ineligible member leaves",
          "BTCUSDT" in st5.hot and "A" in out["removed"])
    # SP-4: raising one symbol's score never removes it
    stA, stB = HotState(), HotState()
    base_rank = syms[:50]
    up = [syms[35]] + [s for s in base_rank if s != syms[35]]
    for tt in (0, 3_000, 4_000, 5_000, 6_000, 7_000, 8_000, 9_000, 10_000):
        select_hot_step(stA, cfg, tt, base_rank, fam, elig, pins, set(), set(), set())
        select_hot_step(stB, cfg, tt, up, fam, elig, pins, set(), set(), set())
    check("SP-4 a higher score never removes the symbol", (syms[35] in stA.hot) <= (syms[35] in stB.hot)
          and syms[35] in stB.hot)

    # brain_candidates
    rows = []
    for i in range(10):
        rows.append({"symbol": f"C{i}USDT", "side": "LONG", "score": str(Fraction(100 - i)), "family": "CRYPTO",
                     "sector": f"S{i % 3}"})
    for i in range(5):
        rows.append({"symbol": f"T{i}USDT", "side": "LONG", "score": "50", "family": "TRADFI", "sector": "TradFi"})
    rows.append({"symbol": "BTCUSD_PERP", "side": "SHORT", "score": "10", "family": "COINM", "sector": "PoW"})
    rows.append({"symbol": "BTCUSDT_261225", "side": "LONG", "score": "9", "family": "QUARTERLY", "sector": "Q"})
    cs = CandState()
    counts = {f: 0 for f in FAMILIES}
    for cyc in range(96):  # a day at 900 s
        for row in brain_candidates(cs, cyc * 900_000, rows):
            counts[row["family"]] += 1
    tot = sum(counts.values())
    check("96 cycles x 3 picks are all filled", tot == 288, f"{counts}")
    check("SP-2 no family starves over a simulated day", all(counts[f] > 0 for f in FAMILIES), f"{counts}")
    share_ok = abs(Fraction(counts["CRYPTO"], tot) - Fraction(6, 10)) <= Fraction(5, 100)
    check("long-run crypto share near 0.6 (within 0.05)", share_ok, f"{counts['CRYPTO']}/{tot}")
    cs2 = CandState()
    p = brain_candidates(cs2, 0, rows, per_cycle=8)
    check("dedupe: the same symbols are not sent again within 3600 s on the same side",
          not (set(r["symbol"] for r in brain_candidates(cs2, 1_000, rows, per_cycle=8)) & set(r["symbol"] for r in p)))
    flipped = [dict(r, side="SHORT") for r in rows if r["symbol"] == p[0]["symbol"]]
    check("dedupe: a side flip is sent again", brain_candidates(cs2, 2_000, flipped, per_cycle=1)[0]["symbol"]
          == p[0]["symbol"])
    sec = brain_candidates(CandState(), 0, [r for r in rows if r["family"] == "CRYPTO"], per_cycle=8)
    per_sector: dict[str, int] = {}
    for r in sec:
        per_sector[r["sector"]] = per_sector.get(r["sector"], 0) + 1
    check("sector cap 2 per pack", max(per_sector.values()) <= 2 and len(sec) == 6, f"{per_sector}")
    shock = brain_candidates(CandState(), 0, rows + [{"symbol": "BTCUSDT", "side": "LONG", "score": "1",
                                                      "family": "CRYPTO", "sector": "PoW"}],
                             per_cycle=20, btc_state="SHOCK_DOWN")
    check("BTC SHOCK_DOWN vetoes non-BTC longs only", all(r["side"] == "SHORT" or r["symbol"] == "BTCUSDT"
                                                          for r in shock) and any(r["symbol"] == "BTCUSDT" for r in shock))
    zb = brain_candidates(CandState(), 0, rows, per_cycle=20, zero_balance_families=frozenset({"COINM"}))
    check("a zero-balance family consumes no quota", all(r["family"] != "COINM" for r in zb))
    shuffled = list(reversed(rows))
    check("SP-3 candidates are permutation invariant",
          [r["symbol"] for r in brain_candidates(CandState(), 0, rows)] ==
          [r["symbol"] for r in brain_candidates(CandState(), 0, shuffled)])
    try:
        brain_candidates(CandState(), 0, [dict(rows[0], target_pnl="1")])
        check("SP-9 a target field in a candidate row is refused", False)
    except ValueError:
        check("SP-9 a target field in a candidate row is refused", True)

    print("ranker self-test:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_self_test())
