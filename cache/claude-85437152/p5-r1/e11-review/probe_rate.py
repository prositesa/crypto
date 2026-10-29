"""Read-only probe of three suspected RateGovernor defects (no network, no store)."""

from trader.adapters.binance.budget import WeightBudget
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader_domain.clock import ManualClock
from trader_domain.rate_budget import (
    BudgetRefusal,
    Lane,
    RateLimitHeaders,
    RateLimitKind,
    RateLimitReading,
)
from trader_domain.venues import VenueId

clock = ManualClock(0, 0)
gov = RateGovernor({VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget)
try:
    gov.admit(VenueId.BINANCE, Lane.EXEC, 0, counts_as_order=True)
    print("1 EXEC weight-0 order: admitted")
except ValueError as e:
    print("1 EXEC weight-0 order: ValueError", e)

gov.record_throttle(VenueId.BINANCE, 418, 120)
try:
    gov.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=False)
    print("2 PROTECT weight-0 non-order during 418 ban: ADMITTED")
except BudgetRefusal as e:
    print("2 refused", e.reason)
try:
    gov.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
    print("2b PROTECT order during ban: admitted")
except BudgetRefusal as e:
    print("2b PROTECT order during ban: refused", e.reason)


def hdr(orders: int) -> RateLimitHeaders:
    return RateLimitHeaders(
        readings=(
            RateLimitReading(
                kind=RateLimitKind.ORDER_COUNT,
                interval_number=1,
                interval_unit="M",
                window_s=60,
                value=orders,
            ),
        ),
        malformed=(),
    )


clock2 = ManualClock(0, 0)
g = RateGovernor({VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 20, 0.5)}, clock2, WeightBudget)
t_exec = g.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
p1 = g.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
p2 = g.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
g.record_response(t_exec, hdr(5))
print("3 ticket numbers", t_exec.budget_ticket.number, p1.budget_ticket.number, p2.budget_ticket.number)
print(
    "3 orders_used_estimate (exchange said 5 at ticket 1, then 2 later PROTECT orders):",
    g.snapshot(VenueId.BINANCE).orders_used_estimate,
)
g.record_response(p2, hdr(7))
g.record_response(p1, hdr(6))
print("3b after replies p2=7 (newest) then p1=6 (older):", g.snapshot(VenueId.BINANCE).orders_observed_used)
