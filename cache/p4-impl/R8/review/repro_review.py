from dataclasses import replace
from decimal import Decimal as D

from tests.unit.risk.state_support import NOW, guard, observation, outcome, state
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import (
    DAY_NS, KillCommand, NavLedger, RiskPolicy, TripKind, TripSource,
    WorkingLimits, evaluate_trips, mirror_guard,
)
from trader_domain.venues import VenueId

policy = RiskPolicy()

# F1: Automatic GUARD clear never applies the amended next-five-trades brake.
facts = guard()
active = replace(facts, venues={**facts.venues, VenueId.BINANCE:
    replace(facts.venues[VenueId.BINANCE], daily_latch=True)})
held = mirror_guard(state(book=RiskBook.LIVE), active, now_ns=NOW).state
cleared = mirror_guard(held, replace(facts, facts_seq=2, as_of_ns=NOW+1), now_ns=NOW+1)
assert cleared.state.trip(TripKind.DAILY_LOSS, TripSource.GUARD) is None
assert cleared.state.resume_remaining == 0
print('F1: GUARD daily clear resume_remaining=0 (required 5)')

# F2: A fast latch must reset the global fast ladder, G17 current line 641.
raised = state(book=RiskBook.LIVE).model_copy(update={'working': WorkingLimits(fast=D('.10'))})
fast_facts = replace(facts, venues={**facts.venues, VenueId.BINANCE:
    replace(facts.venues[VenueId.BINANCE], fast_latch=True)})
fast = mirror_guard(raised, fast_facts, now_ns=NOW)
assert fast.state.working.fast == D('.10')
assert fast.step_resets == (raised.scope,)
print('F2: GUARD fast latch working.fast=.10; no global-fast reset described')

# F3: Stale equity can establish the drawdown resume HWM and cause another flatten.
stopped = evaluate_trips(state(), observation(equity=D(169), positions_open=True), policy).state
resumed = evaluate_trips(stopped, observation(now_ns=NOW+DAY_NS, equity=D(400), estimated=True), policy)
assert resumed.state.trip(TripKind.DRAWDOWN) is None
assert resumed.state.ledger.hwm_nav.fraction == 2
fresh = evaluate_trips(resumed.state, observation(now_ns=NOW+DAY_NS+1, equity=D(169)), policy)
assert fresh.state.trip(TripKind.DRAWDOWN) is not None
assert any(command.kind is KillCommand.FLATTEN for command in fresh.commands)
print('F3: stale400 resumes/rebases HWM2; fresh169 causes a second FLATTEN without a new loss')

# F4: A permitted zero-equity snapshot poisons the day ledger at the next UTC day.
zero = evaluate_trips(state(now_ns=DAY_NS-2), observation(now_ns=DAY_NS-1, equity=D(0)), policy).state
try:
    evaluate_trips(zero, observation(now_ns=DAY_NS, equity=D(0)), policy)
except ValueError as exc:
    print('F4: zero-equity midnight raises', type(exc).__name__, str(exc))
else:
    raise AssertionError('expected current bug: zero-equity day start')

# F5: Realized profits may be withdrawn even when F leaves R non-positive.
profit = NavLedger.start(D(200)).mark(D(300))
try:
    profit.flow(D(-250))
except ValueError as exc:
    print('F5: withdrawing250 from300 (leaving50) fails:', type(exc).__name__)
else:
    raise AssertionError('expected current positive-reference constraint')

# F6: Changing arrival order of already-closed trades changes the loss streak.
win = outcome(1, '1')
loss = outcome(2, '-1')
chronological = evaluate_trips(state(), observation(now_ns=NOW+10, outcomes=(win, loss)), policy).state
delayed = evaluate_trips(state(), observation(now_ns=NOW+10, outcomes=(loss,)), policy).state
delayed = evaluate_trips(delayed, observation(now_ns=NOW+11, outcomes=(win,)), policy).state
assert chronological.consecutive_losses == 1
assert delayed.consecutive_losses == 0
assert len(chronological.last_losses) == 1
assert len(delayed.last_losses) == 0
print('F6: late delivery of earlier win erases latest loss streak and reentry-loss history')
