from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "src/trader/execution/rate.py"
s = p.read_text(encoding="utf-8")
rep = [
    (
        "from threading import Lock\n",
        "from threading import Lock\nfrom typing import Final\n",
    ),
    (
        "_WINDOW_NS = 60 * NS_PER_S\n",
        '''_WINDOW_NS = 60 * NS_PER_S
CORE_REDUCE_WEIGHT_PER_MINUTE: Final = 300
"""si-design G18 / P5 AMENDMENT 5 E11: the gate's frozen CORE_REDUCE lane for core's
weight-bearing risk-reducing requests (DELETE order and algoOrder), fapi and dapi one pool.
Core refuses locally, retryable, before the gate would; the PROTECT lane stays uncapped."""
''',
    ),
    (
        """    venue: VenueId
    budget_ticket: Ticket
    counts_as_order: bool
""",
        """    venue: VenueId
    budget_ticket: Ticket
    counts_as_order: bool
    core_reduce: bool = False
""",
    ),
    (
        """    orders_observed_used: int | None
    open_tickets: int
""",
        """    orders_observed_used: int | None
    open_tickets: int
    core_reduce_used: int = 0
""",
    ),
    (
        """@dataclass(slots=True)
class _VenueBudget:
    weight: WeightBudget
    orders: _OrderBudget
""",
        """class _ReduceBudget:
    \"\"\"CORE_REDUCE: the 60 s sliding sum of core's weight-bearing risk-reducing requests.\"\"\"

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._charges: deque[tuple[int, int, int]] = deque()

    def check(self, weight: int) -> None:
        now = self._clock.monotonic_ns()
        self._expire(now)
        if self.used() + weight > CORE_REDUCE_WEIGHT_PER_MINUTE:
            relief = self._charges[0][2] + _WINDOW_NS - now if self._charges else 0
            raise BudgetRefusal(RefusalReason.WEIGHT_CAP, relief)

    def add(self, ticket: Ticket) -> None:
        self._charges.append((ticket.number, ticket.weight, ticket.admitted_mono_ns))

    def refund(self, number: int) -> None:
        self._charges = deque(charge for charge in self._charges if charge[0] != number)

    def used(self) -> int:
        self._expire(self._clock.monotonic_ns())
        return sum(charge[1] for charge in self._charges)

    def _expire(self, now: int) -> None:
        while self._charges and now - self._charges[0][2] >= _WINDOW_NS:
            self._charges.popleft()


@dataclass(slots=True)
class _VenueBudget:
    weight: WeightBudget
    orders: _OrderBudget
    reduce: _ReduceBudget
""",
    ),
    (
        """                _OrderBudget(
                    clock,
                    limit_per_minute=policy.order_limit_per_minute,
                    fraction=policy.order_fraction,
                ),
            )
""",
        """                _OrderBudget(
                    clock,
                    limit_per_minute=policy.order_limit_per_minute,
                    fraction=policy.order_fraction,
                ),
                _ReduceBudget(clock),
            )
""",
    ),
    (
        """    def admit(
        self, venue: VenueId, lane: Lane, weight: int, *, counts_as_order: bool
    ) -> GovernorTicket:
        \"\"\"Admit one request or refuse it without granting any send authority.\"\"\"
        route = self._route(venue)
        if type(lane) is not Lane:
            raise ValueError("a native Lane is required")
        if type(weight) is not int or weight < 0:
            raise ValueError("request weight must be a non-negative integer")
        if type(counts_as_order) is not bool:
            raise ValueError("order accounting must be explicitly boolean")
        if weight == 0 and lane is not Lane.PROTECT:
            raise ValueError("only PROTECT has a weight-zero placement")
        with route.lock:
            if weight:
""",
        """    def admit(
        self,
        venue: VenueId,
        lane: Lane,
        weight: int,
        *,
        counts_as_order: bool,
        core_reduce: bool = False,
    ) -> GovernorTicket:
        \"\"\"Admit one request or refuse it without granting any send authority.

        ``core_reduce`` marks a weight-bearing risk-reducing write: PROTECT for the shared
        pool, and also charged to the CORE_REDUCE sub-budget, refused locally above 300.
        \"\"\"
        route = self._route(venue)
        if type(lane) is not Lane:
            raise ValueError("a native Lane is required")
        if type(weight) is not int or weight < 0:
            raise ValueError("request weight must be a non-negative integer")
        if type(counts_as_order) is not bool or type(core_reduce) is not bool:
            raise ValueError("order accounting must be explicitly boolean")
        if weight == 0 and lane is not Lane.PROTECT:
            raise ValueError("only PROTECT has a weight-zero placement")
        if core_reduce and (lane is not Lane.PROTECT or weight == 0):
            raise ValueError("CORE_REDUCE is a weight-bearing PROTECT request")
        with route.lock:
            if core_reduce:
                route.reduce.check(weight)
            if weight:
""",
    ),
    (
        """            if counts_as_order:
                route.orders.add(ticket)
            admitted = GovernorTicket(venue, ticket, counts_as_order)
""",
        """            if counts_as_order:
                route.orders.add(ticket)
            if core_reduce:
                route.reduce.add(ticket)
            admitted = GovernorTicket(venue, ticket, counts_as_order, core_reduce)
""",
    ),
    (
        """            if ticket.counts_as_order:
                route.orders.refund(ticket.budget_ticket.number)
            del route.tickets[ticket.budget_ticket.number]

    def record_response(""",
        """            if ticket.counts_as_order:
                route.orders.refund(ticket.budget_ticket.number)
            if ticket.core_reduce:
                route.reduce.refund(ticket.budget_ticket.number)
            del route.tickets[ticket.budget_ticket.number]

    def record_response(""",
    ),
    (
        """            return VenueRateSnapshot(
                route.weight.snapshot(), used, cap, observed, len(route.tickets)
            )
""",
        """            return VenueRateSnapshot(
                route.weight.snapshot(),
                used,
                cap,
                observed,
                len(route.tickets),
                route.reduce.used(),
            )
""",
    ),
]
for a, b in rep:
    assert s.count(a) == 1, a[:80]
    s = s.replace(a, b)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
