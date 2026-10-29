"""Reviewer probes of P10-2-OP2 (read-only; run from the worktree root with PYTHONPATH)."""

from decimal import Decimal as D

from tests.unit.risk.op2_support import authorised, fast_use, fast_limits, with_partial_depth
from trader_domain.risk_evaluate import decide, evaluate_gates
from trader_domain.risk_intent import AuthorityKind, TradeIntent
from trader_domain.risk_verify import verify_approval


def show(label, case):
    a = decide(*case)
    v = a.verdict
    print(f"{label}: {v.decision.value} q={v.approved_quantity} codes={[c.value for c in v.reason_codes]} bind={v.binding_constraint}")
    return a


print("== Probe A: ARMING intent, budget_class omitted, FAST limits known ==")
show("ARMING recorded FAST", authorised(AuthorityKind.ARMING))
show("ARMING class omitted", authorised(AuthorityKind.ARMING, budget=False))
show("ARMING omitted, budget exhausted (9 open, loss 10000)", authorised(
    AuthorityKind.ARMING, budget=False, use=fast_use(open_trades=9, day_loss_usd=D(10_000))))

print("== Probe B: stale DepthSample (6 s, past depth_snapshot 5 s, inside price age 10 s) + fresh lower bound ==")
base = authorised()
intent, inputs, limits, state, derived, policy = base
(market,) = inputs.markets
sample = market.liquidity.depth
print("sample ask_notional", sample.ask_notional, "band", sample.band_fraction)
NOW = inputs.now_utc_ns


def with_sample(case, *, age_ns, ask_notional=None, band=None, facts=None):
    intent, inputs, limits, state, derived, policy = case
    (market,) = inputs.markets
    s = market.liquidity.depth
    upd = {"as_of_utc_ns": NOW - age_ns}
    if ask_notional is not None:
        upd["ask_notional"] = ask_notional
    if band is not None:
        upd["band_fraction"] = band
    s = s.model_copy(update=upd)
    liq = market.liquidity.model_copy(update={"depth": s})
    market = market.model_copy(update={"liquidity": liq})
    inputs = inputs.model_copy(update={"markets": (market,)})
    return intent, inputs, limits, state, derived, policy


# P4 behaviour: stale sample, no facts -> refused LIQUIDITY_UNKNOWN
show("stale sample alone (P4 reading)", with_sample(base, age_ns=6_000_000_000))
# OP2: add fresh partial facts (lower bound 1000 USD -> depth cap 100 USD -> 0.001 BTC), keep the stale sample
withfacts = with_partial_depth(base, ask_usd=D(1000), keep_sample=True)
stale = with_sample(withfacts, age_ns=6_000_000_000)
a = show("stale sample + fresh lower bound 1000 USD", stale)
print("  verifier accepts:", a.approval is not None)
fresh_facts_only = with_partial_depth(base, ask_usd=D(1000))
show("fresh lower bound 1000 USD only (expected sizing)", fresh_facts_only)

print("== Probe C: fresh sample with a 2% band (P4 refuses) + fresh facts ==")
show("wide-band sample alone (P4 reading)", with_sample(base, age_ns=0, band=D("0.02")))
wide = with_sample(withfacts, age_ns=0, band=D("0.02"))
show("wide-band sample + fresh lower bound 1000 USD", wide)

print("== Probe D: max_open_positions 0, ADD on a FAST trade ==")
intent, inputs, limits, state, derived, policy = authorised(limits=fast_limits(max_open_positions=0))
add = TradeIntent.model_validate(
    intent.model_dump(mode="json") | {"action": "ADD", "trade_ref": "trd-01JABCDEFGHJKMNPQRSTVWXYZ0"[:0] or __import__("tests.unit.risk.support", fromlist=["TRADE_ID"]).TRADE_ID, "leg": 1}
)
print("ADD gate codes with fast max 0:", [c.value for c in evaluate_gates(add, inputs, limits, state, policy).codes])
