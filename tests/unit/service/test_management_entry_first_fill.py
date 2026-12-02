"""Native matching DATA for exact first-fill extraction, without a Store receipt.

VenueCore produces both fills and native_facts preserves their original UTC ns.
MODEL Saved coordinates below convey no FULL, protection or factory authority.
The protected-primary producer still requires the actual verified Store getter
and first-fill hook in the service composition.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.unit.paper import Intents, order, profile
from tests.unit.sim import NOW, core, frame
from trader.adapters.paper.state import capture_engine
from trader.sys.service.management_entry import _first_primary_fill
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import Ownership
from trader_domain.paper_ports import PaperSaved, PaperState, PaperTransition, native_facts

if TYPE_CHECKING:
    from trader_domain.paper_ports import PaperFillFacts
    from trader_domain.venue_models import OrderRequest


def _matching_data() -> tuple[PaperSaved, OrderRequest, tuple[PaperFillFacts, ...]]:
    p = profile()
    request = order(p, price="101")
    # Two actual partial fills of the same original request; its first quantity
    # stays distinct from the later cumulative quantity.
    request = request.model_copy(update={"quantity": request.quantity + request.quantity})
    engine, clock = core(p)
    clock.advance_ns(1)
    engine.observe(frame(now=clock.now_utc_ns(), asks=(("101", "1"),)))
    engine.accept(request)
    engine.advance()
    clock.advance_ns(NS_PER_MS)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), asks=(("101", "1"),)))
    record = capture_engine(
        engine, book_update_id=2, mark_event_ms=None, captured_utc_ns=clock.now_utc_ns()
    )
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=p.capabilities.scope,
        engines=(record,),
        contexts=(Intents().context(request.dispatch_key),),
        wire_counter=0,
    )
    orders, fills = native_facts(state)
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="MODEL-first-fill",
        operation="MARKET",
        input_digest="MODEL-no-FULL-receipt",
        expected_revision=0,
        utc_ns=clock.now_utc_ns(),
        state=state,
        orders=orders,
        fills=fills,
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    return (
        PaperSaved(
            transition=transition,
            revision=1,
            sequence=1,
            audit_sequence=1,
            event_id="MODEL-no-publication",
        ),
        request,
        fills,
    )


def test_original_core_fill_ns_and_first_quantity_survive_later_cumulative_data() -> None:
    saved, request, fills = _matching_data()
    assert len(fills) == 2
    opening = _first_primary_fill(saved, request, tuple(row.fill for row in fills))
    assert opening == fills[0]
    assert opening.utc_ns == NOW + 1
    assert opening.fill.event_time_ms * NS_PER_MS == NOW
    assert opening.utc_ns != opening.fill.event_time_ms * NS_PER_MS
    assert opening.fill.quantity < request.quantity
    assert sum(row.fill.quantity for row in fills) == request.quantity


@pytest.mark.parametrize("changed", ["empty", "client", "side", "ownership", "window", "time"])
def test_first_fill_requires_original_native_fact_and_identity(changed: str) -> None:
    saved, request, facts = _matching_data()
    fills = tuple(row.fill for row in facts)
    if changed == "empty":
        request = request.model_copy(update={"client_id": "MODEL-absent-client"})
    elif changed == "client":
        request = request.model_copy(update={"client_id": "MODEL-other-client"})
    elif changed == "side":
        request = request.model_copy(update={"side": Side.SELL})
    elif changed == "ownership":
        first = facts[0].fill.model_copy(update={"ownership": Ownership.FOREIGN})
        facts = (facts[0].model_copy(update={"fill": first}), *facts[1:])
        saved = saved.model_copy(
            update={"transition": saved.transition.model_copy(update={"fills": facts})}
        )
    elif changed == "window":
        fills = fills[1:]
    else:
        facts = (facts[0].model_copy(update={"utc_ns": facts[0].utc_ns + NS_PER_MS}), *facts[1:])
        saved = saved.model_copy(
            update={"transition": saved.transition.model_copy(update={"fills": facts})}
        )
    with pytest.raises(ValueError, match="MANAGEMENT_FIRST_FILL"):
        _first_primary_fill(saved, request, fills)
