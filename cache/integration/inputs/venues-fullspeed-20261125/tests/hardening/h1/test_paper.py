"""P5 H1 PAPER: scripted wire faults well above 10x the configured rate, resends, restart.

Owner document: .cache/p5-design/PLAN.md H1 ("PAPER fault injection at 10x the rate") and E15
(PaperVenue: injected deterministic wire faults; its own durable dispatch identity, so an
operation that already has a durable outcome answers that outcome and never runs again).
Written by an adversary who did not write the code.

The real PaperVenue over the real PaperRepository/WriterThread in a pytest temporary directory
(tests/unit/paper.rig). Its fault source is SCRIPTED so that two writes in three meet a wire
fault (a lost reply after the commit, or a refusal before the send), well above ten times the
configured ``fault_rate``; the product's rate-driven HashFaultSource is not used here (it is pinned
by tests/unit/paper/test_wire.py, and at 10x the default rate it would fault only a few of these
writes, some with event faults that never touch the submit). Every dispatch key is then sent again,
twice, and once more after a restart of the venue over the same repository. The oracle is the
venue's own order list: never two orders under one client id, never an order for a dispatch
whose first answer was "not sent", and every resend answers the first outcome.
"""

import asyncio
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Final

from tests.unit.paper import DEADLINE, order
from tests.unit.paper import rig as paper_rig
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import Fault
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult
from trader_domain.venue_ports import DispatchToken

TEN_TIMES: Final = 10
RESENDS: Final = 2
SERIALS: Final = range(1, 10)
"""One digit each: the paper fixture's intent id is ``ti_`` + 25 zeros + the serial."""
RESTING_PRICE: Final = "100"
"""Below the fixture's best ask (101): every accepted order rests, no liquidity is consumed."""
SCHEDULE: Final[tuple[Fault, ...]] = ("AFTER_LOST_REPLY", "BEFORE_NOT_SENT", "NONE") * 3


async def _send(venue: PaperVenue, request: OrderRequest) -> VenueResult[VenueOrder] | None:
    """One submit; None when the venue raised instead of answering (never acceptable)."""
    try:
        return await venue.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
        )
    except Exception:  # noqa: BLE001 - a raised resend is recorded as a lost guard
        return None


def paper_faults_never_execute_a_dispatch_twice(directory: Path) -> None:
    async def scenario() -> None:
        with paper_rig(directory, faults=SCHEDULE) as r:
            profile = r.settings.profiles[0]
            requests = [order(profile, serial=serial, price=RESTING_PRICE) for serial in SERIALS]
            first: dict[str, VenueResult[VenueOrder] | None] = {}
            resent: dict[str, list[VenueResult[VenueOrder] | None]] = {}
            for request in requests:
                first[request.client_id] = await _send(r.venue, request)
                resent[request.client_id] = [await _send(r.venue, request) for _ in range(RESENDS)]
            restarted = r.restart()
            for request in requests:
                resent[request.client_id].append(await _send(restarted, request))
            listing = await restarted.orders_since(
                profile.key, 0, until_ms=None, deadline_ns=DEADLINE
            )
            assert listing.snapshot is not None
            orders = listing.snapshot
            fault_rate = r.settings.fault_rate

        classes = Counter(
            None if result is None else result.outcome.outcome_class for result in first.values()
        )
        assert None not in classes
        # The schedule fired both wire faults on two writes in three, well above ten times
        # the configured rate.
        assert classes[OutcomeClass.INDETERMINATE] >= 1
        assert classes[OutcomeClass.NOT_SENT] >= 1
        faulted = classes[OutcomeClass.INDETERMINATE] + classes[OutcomeClass.NOT_SENT]
        assert Decimal(faulted) / Decimal(len(requests)) >= TEN_TIMES * fault_rate
        rows = Counter(item.client_id for item in orders)
        for request in requests:
            cid = request.client_id
            outcome = first[cid]
            assert outcome is not None
            again = resent[cid]
            assert len(again) == RESENDS + 1
            assert all(item is not None for item in again)
            if outcome.outcome.outcome_class is OutcomeClass.NOT_SENT:
                # Never sent: no order, and no resend of that dispatch ever executes.
                assert rows[cid] == 0
                assert all(
                    item is not None and item.outcome.outcome_class is OutcomeClass.NOT_SENT
                    for item in again
                )
                continue
            assert rows[cid] == 1  # one order under the cid, a lost reply included
            (placed,) = (item for item in orders if item.client_id == cid)
            for item in again:
                assert item is not None
                assert item.outcome.outcome_class is OutcomeClass.ACCEPTED
                assert item.snapshot is not None
                assert item.snapshot.order_id == placed.order_id
        assert sum(rows.values()) == len(requests) - classes[OutcomeClass.NOT_SENT]

    asyncio.run(scenario())


def test_paper_faults_at_ten_times_the_rate_never_execute_a_dispatch_twice(
    tmp_path: Path,
) -> None:
    paper_faults_never_execute_a_dispatch_twice(tmp_path / "paper")
