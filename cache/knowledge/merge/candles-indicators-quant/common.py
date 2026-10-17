"""Shared helpers for the candles-indicators-quant consolidation (scratch, not product code)."""
import json
import os

KDIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FAMILY = "candles-indicators-quant"
VERDICTS = {"ADOPT", "ALREADY PLANNED", "STRATEGY-LAB CANDIDATE", "KNOWLEDGE ONLY", "REJECT"}

CARDS = {}
for _b in range(1, 9):
    with open(os.path.join(KDIR, f"cards-batch-{_b}.json"), encoding="utf-8") as _f:
        for _c in json.load(_f):
            if _c["id"] in CARDS:
                raise SystemExit(f"duplicate card id {_c['id']}")
            CARDS[_c["id"]] = (_b, _c)

USED = {}  # card id -> list of canonical ids that cite it


def S(cid, role="merged", pages=None, verdict=None, batch=None, note=None):
    """Source entry. Card ids are looked up; protocol or item ids need batch/pages/verdict."""
    if cid in CARDS:
        b, c = CARDS[cid]
        entry = {
            "batch": b,
            "id": cid,
            "pages": pages or c["source"].get("pages", ""),
            "batch_verdict": c["verdict"],
            "batch_evidence": c["evidence_quality"],
            "role": role,
        }
    else:
        if batch is None or pages is None or verdict is None:
            raise SystemExit(f"non-card source {cid} needs batch, pages and verdict")
        entry = {"batch": batch, "id": cid, "pages": pages, "batch_verdict": verdict, "role": role,
                 "card": False}
    if note:
        entry["note"] = note
    return entry


def V(name, setting, source, status="counted arm"):
    return {"name": name, "setting": setting, "source": source, "status": status}


RULES = []


def R(cid, sub, title, inputs, units, rule, guard, sources, ledger, variants, verdict, reason,
      evidence, comparators, costs, risk, phase, open_issues=None):
    assert verdict in VERDICTS, (cid, verdict)
    for s in sources:
        USED.setdefault(s["id"], []).append(cid)
    RULES.append({
        "canonical_id": cid,
        "family": FAMILY,
        "subfamily": sub,
        "title": title,
        "definition": {"inputs": inputs, "units": units, "rule": rule, "look_ahead_guard": guard},
        "sources": sources,
        "ledger": ledger,
        "variants": variants,
        "verdict": verdict,
        "verdict_reason": reason,
        "evidence_quality": evidence,
        "comparators": comparators,
        "costs": costs,
        "risk_guard": risk,
        "phase": phase,
        "open_issues": open_issues or [],
    })


# ---------------------------------------------------------------- shared texts
COST = ("CM-1 (BATCH-7 §6.8, used by batches 2, 4, 5, 6, 7, 8 and BATCH-1 §7.0): taker fee from commissionRate "
        "(default 5 bps per side), slippage bucket BTC/ETH 1 bp, top-50 5 bps, median perpetual 12 bps, tail 30+ bps "
        "(or the T012 book walk). Round trip about 12 bps on BTC and about 35 bps on the median pair at 10k notional, "
        "plus funding at every funding timestamp held, signed by side. Stops: MARK trigger, fill at the worse of trigger "
        "and next last-price trade plus 2x slippage (10x in crash replay). Report gross beside net, cost per trade in R by "
        "timeframe and liquidity tier, cost share of gross profit and the break-even cost per trade.")
COST_TF = (" Rough cost in R (BATCH-5 §4.4): 15m 0.15-0.25R BTC / 0.4-0.7R median (top tier only); 1h about 0.1R / 0.2R; "
           "4h about 0.05R / 0.1R; 1d 0.02-0.05R plus funding. A timeframe whose median cost exceeds 0.15R for a tier is "
           "dropped for that tier (VSA-D01).")
COST_FULL = COST + COST_TF
COST_NA = "Not a trading rule; no cost hurdle of its own. Any rule that consumes it pays the CM-1 costs (CIQ-VAL-06)."
COST_FEATURE = "Feature only, no trade of its own. Consumers pay CM-1: about 12 bps BTC and 35 bps median pair per round trip plus funding."

C_CASH = "cash / NO_TRADE at 0R"
C_HOLD = "buy-and-hold and short-and-hold of the same perpetual at matched volatility, with fees and funding (ratia-08)"
C_RAND = ("matched random entries: same side mix, frequency, time in market, holding time, stop/target geometry, symbol, "
          "hour-of-week and ATR decile; at least 1,000 seeds; baseline sanity check per symbol (ratia-08, B8-R00)")
C_T162 = "T162 Donchian breakout with identical stops, targets and time exits (CIQ-TRD-01)"
C_TSMOM = "COMP-TSMOM: volatility-scaled sign(r_28d) and the sign of the 20- and 60-bar return; must beat both (CIQ-MOM-01)"
C_PMA = "COMP-PMA: price-to-moving-average sign rule (CIQ-MOM-02)"
COMP_STD = [C_CASH, C_HOLD, C_RAND, C_T162, C_TSMOM, C_PMA]
COMP_CANDLE = COMP_STD + [
    "stage-1 matched controls (same context, volatility decile, symbol, timeframe and period, no pattern), random bars "
    "and a label-permutation null (NIS-C04)",
    "TA-Lib-equivalent reference definition and, for three-bar patterns, the Caginalp-Laurent definition (NIS-C04)",
    "ungated arm (context gate off) and two-sided reporting (a reversed sign is a counted trial, not a discovery)",
]
COMP_OVERLAY = [
    "same base strategy with no overlay",
    "plain ATR trailing stop on identical entries",
    "single-component arms (indicator-only, candle-only) where the overlay combines two",
    C_RAND,
]
COMP_GATE = [
    "ungated arm of every consumer rule",
    "random veto with the same block rate (T007-style)",
]
COMP_FEATURE = [
    "information test against the existing MI-F01 feature stack (permutation importance or lift out of sample) before "
    "the feature is shown to the brains",
]

RISK = ("Single entry with an exchange-side STOP_MARKET on MARK (M§24), never widened; size only from the Phase 4 chain "
        "(lab.ref_risk_fraction in the Lab), never from the rule; no adds to a losing position, no martingale or "
        "averaging down (M§26); NO_TRADE on bad data (M§55); no user-owned limit touched.")
RISK_FEATURE = ("Measurement or label only: it can block, reduce or tighten, never open a trade or raise size; "
                "no user-owned limit touched; M§26 and M§55 unaffected.")
RISK_EXIT = ("Exit or tighten only: it never widens a stop, never opens the opposite side, and the fixed exchange-side "
             "stop stays (T006, M§24). No adds (M§26).")
