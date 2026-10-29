"""Verifier probes of P10-2-OP2 round 2 (read-only; run from the worktree root with PYTHONPATH)."""

from dataclasses import replace
from decimal import Decimal as D

from tests.unit.risk.engine_support import management_case, on_book
from tests.unit.risk.op2_support import (
    NS_PER_S,
    authorised,
    fast_limits,
    fast_use,
    with_partial_depth,
)
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.risk_verify import verify_approval


def show(label, case):
    a = decide(*case)
    v = a.verdict
    ok = None
    if a.approval is not None or a.protection_approval is not None:
        ok = verify_approval(*case, a)
    print(
        f"{label}: {v.decision.value} q={v.approved_quantity} "
        f"codes={[c.value for c in v.reason_codes]} bind={v.binding_constraint} verified={ok}"
    )
    return a


def liq(case, **changes):
    intent, inputs, limits, state, derived, policy = case
    (market,) = inputs.markets
    liquidity = market.liquidity.model_copy(update=changes)
    market = market.model_copy(update={"liquidity": liquidity})
    return intent, inputs.model_copy(update={"markets": (market,)}), limits, state, derived, policy


def sample_at(case, *, age_ns, band=None):
    s = case[1].markets[0].liquidity.depth
    upd = {"as_of_utc_ns": case[1].now_utc_ns - age_ns}
    if band is not None:
        upd["band_fraction"] = band
    return liq(case, depth=s.model_copy(update=upd))


def judged_book(case, flag):
    intent, inputs, limits, state, derived, policy = case
    (market,) = inputs.markets
    q = market.quality.model_copy(update={"book_judged": flag})
    market = market.model_copy(update={"quality": q})
    return intent, inputs.model_copy(update={"markets": (market,)}), limits, state, derived, policy


def price_age(case, ns):
    intent, inputs, limits, state, derived, policy = case
    return (
        intent,
        inputs,
        limits,
        state,
        derived,
        replace(policy, book_terms=replace(policy.book_terms, max_price_age_ns=ns)),
    )


base = authorised()
facts1000 = with_partial_depth(base, ask_usd=D(1000), keep_sample=True)

print("== Finding 3/8 (Probe A): ARMING class omitted ==")
show("ARMING recorded FAST", authorised(AuthorityKind.ARMING))
show("ARMING class omitted", authorised(AuthorityKind.ARMING, budget=False))
show(
    "ARMING omitted, budget exhausted (9 open, loss 10000)",
    authorised(
        AuthorityKind.ARMING, budget=False, use=fast_use(open_trades=9, day_loss_usd=D(10_000))
    ),
)
show("ARMING omitted, fast limits None", authorised(AuthorityKind.ARMING, budget=False, limits=None))
show("PLAN, fast limits None", authorised(AuthorityKind.PLAN, budget=False, limits=None))
lab = authorised(budget=False, book="SIMULATION", authority_kind="LAB_ASSUMED_ARMED")
show("LAB_ASSUMED_ARMED on SIMULATION omitted", on_book(lab, RiskBook.SIMULATION))
lab_none = authorised(
    budget=False, book="SIMULATION", authority_kind="LAB_ASSUMED_ARMED", limits=None
)
show("LAB_ASSUMED_ARMED on SIMULATION, fast limits None", on_book(lab_none, RiskBook.SIMULATION))

print("== Finding 1 (Probe B/C): sample the gate refuses + fresh lower bound ==")
show("stale sample alone (6 s)", sample_at(base, age_ns=6 * NS_PER_S))
show("stale sample 6 s + lower bound 1000", sample_at(facts1000, age_ns=6 * NS_PER_S))
show("lower bound 1000 only", with_partial_depth(base, ask_usd=D(1000)))
show("wide-band sample alone", sample_at(base, age_ns=0, band=D("0.02")))
show("wide-band sample + lower bound 1000", sample_at(facts1000, age_ns=0, band=D("0.02")))
show("counting sample + lower bound 1000", sample_at(facts1000, age_ns=0))

print("== Extra: price age 3 s < snapshot age 5 s; sample 4 s (gate counts, size does not) ==")
show("no facts", price_age(sample_at(base, age_ns=4 * NS_PER_S), 3 * NS_PER_S))
show(
    "facts both sides 1000",
    price_age(sample_at(facts1000, age_ns=4 * NS_PER_S), 3 * NS_PER_S),
)
show(
    "ask fact only (bid fact missing)",
    price_age(liq(sample_at(facts1000, age_ns=4 * NS_PER_S), bid_depth=None), 3 * NS_PER_S),
)
show(
    "counting sample 2 s + ask fact only (bid fact missing)",
    liq(sample_at(facts1000, age_ns=2 * NS_PER_S), bid_depth=None),
)

print("== Finding 2 (probe3): warm pair (book_judged False) ==")
for flag in (True, False):
    show(
        f"book_judged={flag}, facts only 5000",
        judged_book(with_partial_depth(base, ask_usd=D(5000)), flag),
    )
show(
    "book_judged=False, stale sample + facts 5000",
    judged_book(
        sample_at(with_partial_depth(base, ask_usd=D(5000), keep_sample=True), age_ns=6 * NS_PER_S),
        False,
    ),
)
show(
    "book_judged=False, wide-band fresh sample + facts 5000",
    judged_book(
        sample_at(
            with_partial_depth(base, ask_usd=D(5000), keep_sample=True), age_ns=0, band=D("0.02")
        ),
        False,
    ),
)
show(
    "book_judged=False, no sample no facts",
    judged_book(liq(base, depth=None), False),
)
show(
    "book_judged=False, PLAN facts 5000",
    judged_book(with_partial_depth(authorised(AuthorityKind.PLAN), ask_usd=D(5000)), False),
)

print("== Reductions under an ARMING with fast limits unknown ==")
intent, inputs, limits_set, state, derived, policy = management_case()
print("management_case action:", intent.action.value)
