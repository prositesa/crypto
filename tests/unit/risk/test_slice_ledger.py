"""P5 E14 TWAP schedules on the L0 reservation ledger: every slice under ONE reservation.

One approval keeps one reservation item. Slice 0's DISPATCH binds its order as for any entry,
the opening SLICE declares slice 0's share before the order can leave, and each later SLICE binds
one more client id and share under the same reservation. A share's TERMINAL 0 (a NOT_SENT or
REJECTED slice) frees it; the END releases the unsent remainder. The shares held never exceed
the approval, and the ledger's canonical data restores to the same ledger (a restart replays
it). A plain entry's history and data are unchanged.
"""

from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.risk.input_support import make_reservation
from trader.risk.reservations import End, Slice, Terminal, lifecycle_transition
from trader.store.repos.reservations import ledger_data, ledger_from_data
from trader_domain.canonical_json import loads_strict
from trader_domain.risk_book import RiskScope
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationFaultCode,
    ReservationInputError,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    ReservationSpec,
    ReservationTransition,
    apply_fill,
    confirm_terminal,
    empty_ledger,
    end_schedule,
    mark_dispatched,
    mark_slice,
    mark_unknown,
    reservation_views,
    reserve,
    schedule_view,
)
from trader_domain.venues import VenueId

D = Decimal
Q = D("0.030")
SHARE = D("0.005")
ORIGINAL = make_reservation(quantity=Q)
SPEC = ReservationSpec(ORIGINAL, RiskScope.of_venue(VenueId.BINANCE))
RID = ORIGINAL.reservation_id
KIND = ReservationEventKind


def binding(cid: str) -> OrderBinding:
    return OrderBinding(ORIGINAL.book, ORIGINAL.key, ORIGINAL.trade_ref, cid)


def fact(
    kind: ReservationEventKind, name: str, cid: str, units: D | None = None
) -> ReservationEvent:
    return ReservationEvent(
        kind, name, binding(cid), None if units is None else Fraction(units), "a" * 64
    )


def item(ledger: ReservationLedger) -> ReservationItem:
    (only,) = ledger.items
    return only


def accepted(step: ReservationTransition) -> ReservationLedger:
    assert step.changed
    assert not step.duplicate
    assert step.faults == ()
    return step.ledger


def dispatched(cid: str = "slice-0") -> ReservationLedger:
    ledger = reserve(empty_ledger(ORIGINAL.book), SPEC).ledger
    return accepted(mark_dispatched(ledger, RID, fact(KIND.DISPATCH, "dispatch", cid)))


def opened(first: D = SHARE) -> ReservationLedger:
    return accepted(mark_slice(dispatched(), RID, fact(KIND.SLICE, "slice-0", "slice-0", first)))


def sliced(ledger: ReservationLedger, index: int, units: D = SHARE) -> ReservationLedger:
    name = f"slice-{index}"
    return accepted(mark_slice(ledger, RID, fact(KIND.SLICE, name, name, units)))


def settled(ledger: ReservationLedger, index: int, units: D) -> ReservationLedger:
    name = f"slice-{index}"
    return accepted(confirm_terminal(ledger, RID, fact(KIND.TERMINAL, f"t-{name}", name, units)))


def ended(ledger: ReservationLedger) -> ReservationLedger:
    return accepted(end_schedule(ledger, RID, fact(KIND.END, "end", "slice-0")))


def fault(step: ReservationTransition) -> ReservationFaultCode:
    (only,) = step.faults
    return only.code


def test_every_slice_binds_under_the_one_reservation() -> None:
    ledger = sliced(sliced(opened(), 1), 2)
    held = item(ledger)
    assert len(ledger.items) == 1
    assert held.binding == binding("slice-0")
    view = schedule_view(held)
    assert view is not None
    assert view.shares == (
        ("slice-0", D("0.005")),
        ("slice-1", D("0.005")),
        ("slice-2", D("0.005")),
    )
    assert (view.held, view.ended) == (D("0.015"), False)
    # While the schedule is open the whole approval stays reserved, one dispatched view.
    assert held.retained_units == Fraction(Q)
    assert held.phase is ReservationPhase.DISPATCHED
    projection = reservation_views(ledger)
    assert [(v.reservation_id, v.quantity, v.dispatched) for v in projection.views] == [
        (RID, Q, True)
    ]
    assert projection.blocks_new_increases


def test_a_released_share_frees_its_quantity_and_the_end_releases_the_remainder() -> None:
    ledger = sliced(sliced(opened(), 1), 2)
    # Slice 1 was never sent (O2) and slice 2 was refused by the venue: both shares are freed.
    ledger = settled(settled(ledger, 1, D(0)), 2, D(0))
    view = schedule_view(item(ledger))
    assert view is not None
    assert view.held == D("0.005")
    # The freed shares go back to the schedule: slices may now take 0.025 more, not more.
    ledger = sliced(ledger, 3, D("0.025"))
    over = mark_slice(ledger, RID, fact(KIND.SLICE, "slice-4", "slice-4", D("0.001")))
    assert fault(over) is ReservationFaultCode.QUANTITY_CONFLICT
    # Slice 0 filled 0.004 of its 0.005 (an IOC remainder expired); slice 3 is still working.
    ledger = settled(ledger, 0, D("0.004"))
    assert item(ledger).retained_units == Fraction(Q)
    done = ended(ledger)
    held = item(done)
    assert held.retained_units == Fraction(D("0.029"))
    assert held.known_filled_units == Fraction(D("0.004"))
    assert held.unfilled_units == Fraction(D("0.025"))
    assert held.phase is ReservationPhase.DISPATCHED
    final = settled(done, 3, D("0.010"))
    assert item(final).retained_units == Fraction(D("0.014"))
    assert item(final).phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION
    assert reservation_views(final).views[0].quantity == D("0.014")
    # A schedule that left nothing releases everything at its end.
    nothing = ended(settled(opened(), 0, D(0)))
    assert item(nothing).retained_units == 0
    assert item(nothing).phase is ReservationPhase.RELEASED
    assert reservation_views(nothing).views == ()


def test_no_slice_is_ever_bound_above_the_approval() -> None:
    ledger = sliced(opened(D("0.020")), 1, D("0.010"))
    for name, units in (("slice-2", D("0.001")), ("slice-3", D("0.030"))):
        step = mark_slice(ledger, RID, fact(KIND.SLICE, name, name, units))
        assert fault(step) is ReservationFaultCode.QUANTITY_CONFLICT
    too_big = mark_slice(dispatched(), RID, fact(KIND.SLICE, "slice-0", "slice-0", D("0.031")))
    assert fault(too_big) is ReservationFaultCode.QUANTITY_CONFLICT
    # A recorded fault would hold the whole approval and block new increases.
    assert item(too_big.ledger).retained_units == Fraction(Q)
    assert reservation_views(too_big.ledger).blocks_new_increases
    # An accepted history above the approval cannot even be built.
    events = item(ledger).events
    over = fact(KIND.SLICE, "slice-9", "slice-9", D("0.001"))
    with pytest.raises(ReservationInputError, match="above the approval"):
        ReservationItem(SPEC, binding("slice-0"), (*events, over))


def test_a_schedule_opens_only_on_slice_zero_before_any_outcome() -> None:
    foreign = mark_slice(dispatched(), RID, fact(KIND.SLICE, "open", "another", D("0.005")))
    assert fault(foreign) is ReservationFaultCode.BINDING_CONFLICT
    filled = accepted(apply_fill(dispatched(), RID, fact(KIND.FILL, "f", "slice-0", D("0.001"))))
    late = mark_slice(filled, RID, fact(KIND.SLICE, "open", "slice-0", D("0.005")))
    assert fault(late) is ReservationFaultCode.LIFECYCLE_CONFLICT
    undispatched = reserve(empty_ledger(ORIGINAL.book), SPEC).ledger
    never = mark_slice(undispatched, RID, fact(KIND.SLICE, "open", "slice-0", D("0.005")))
    assert fault(never) is ReservationFaultCode.LIFECYCLE_CONFLICT
    # A plain entry never ends as a schedule, and an exact retry changes nothing.
    plain = mark_slice(dispatched(), RID, fact(KIND.SLICE, "s", "slice-0", D("0.005")))
    retry = mark_slice(plain.ledger, RID, fact(KIND.SLICE, "s", "slice-0", D("0.005")))
    assert (retry.duplicate, retry.changed, retry.ledger) == (True, False, plain.ledger)
    no_end = end_schedule(dispatched(), RID, fact(KIND.END, "end", "slice-0"))
    assert fault(no_end) is ReservationFaultCode.LIFECYCLE_CONFLICT
    # After its END a schedule binds no further slice, and its END names slice 0's order.
    closed = ended(opened())
    after = mark_slice(closed, RID, fact(KIND.SLICE, "slice-1", "slice-1", D("0.005")))
    assert fault(after) is ReservationFaultCode.LIFECYCLE_CONFLICT
    wrong = end_schedule(opened(), RID, fact(KIND.END, "end", "slice-1"))
    assert fault(wrong) is ReservationFaultCode.BINDING_CONFLICT
    again = sliced(opened(), 1)
    reused = mark_slice(again, RID, fact(KIND.SLICE, "slice-x", "slice-1", D("0.005")))
    assert fault(reused) is ReservationFaultCode.BINDING_CONFLICT


def test_share_facts_settle_only_their_own_share() -> None:
    ledger = sliced(sliced(opened(), 1), 2)
    ledger = accepted(apply_fill(ledger, RID, fact(KIND.FILL, "f1", "slice-1", D("0.002"))))
    ledger = accepted(mark_unknown(ledger, RID, fact(KIND.UNKNOWN, "u2", "slice-2")))
    held = item(ledger)
    assert held.known_filled_units == Fraction(D("0.002"))
    assert held.phase is ReservationPhase.UNKNOWN
    # A fact above its own share, or for an order no slice bound, is a conflict.
    above = apply_fill(ledger, RID, fact(KIND.FILL, "f9", "slice-1", D("0.004")))
    assert fault(above) is ReservationFaultCode.QUANTITY_CONFLICT
    stray = confirm_terminal(ledger, RID, fact(KIND.TERMINAL, "t9", "stray", D(0)))
    assert fault(stray) is ReservationFaultCode.BINDING_CONFLICT
    below = confirm_terminal(ledger, RID, fact(KIND.TERMINAL, "t1", "slice-1", D("0.001")))
    assert fault(below) is ReservationFaultCode.TERMINAL_CONFLICT
    redispatch = mark_dispatched(ledger, RID, fact(KIND.DISPATCH, "d1", "slice-1"))
    assert fault(redispatch) is ReservationFaultCode.LIFECYCLE_CONFLICT
    # Slice 2's terminal ends its UNKNOWN; slice 0's own terminal settles only slice 0.
    ledger = settled(settled(ledger, 2, D("0.005")), 0, D(0))
    ledger = settled(ledger, 1, D("0.002"))
    done = item(ended(ledger))
    assert done.retained_units == Fraction(D("0.007"))
    assert done.known_filled_units == Fraction(D("0.007"))
    assert done.unfilled_units == 0
    assert done.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION


def test_restart_restores_and_replays_the_same_ledger() -> None:
    ledger = sliced(sliced(opened(), 1), 2)
    ledger = settled(settled(ledger, 1, D(0)), 0, D("0.005"))
    ledger = ended(ledger)
    # The Store keeps the canonical snapshot; a restart rebuilds the ledger from its bytes.
    stored = canonical_json(ledger_data(ledger))
    restored = ledger_from_data(plain_object(loads_strict(stored.encode("ascii"))))
    assert restored == ledger
    assert canonical_json(ledger_data(restored)) == stored
    view = schedule_view(item(restored))
    assert view is not None
    assert (view.held, view.ended) == (D("0.010"), True)
    # Every fact handed again after the restart is an exact retry: nothing changes.
    for event in item(ledger).events[1:]:
        step = lifecycle_transition(
            restored,
            Slice(RID, event)
            if event.kind is KIND.SLICE
            else End(RID, event)
            if event.kind is KIND.END
            else Terminal(RID, event),
        )
        assert (step.duplicate, step.changed, step.ledger) == (True, False, restored)


def test_a_plain_entry_keeps_its_data_and_values() -> None:
    plain = accepted(
        confirm_terminal(dispatched(), RID, fact(KIND.TERMINAL, "t", "slice-0", D("0.010")))
    )
    held = item(plain)
    assert schedule_view(held) is None
    assert held.retained_units == Fraction(D("0.010"))
    assert held.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION
    data = ledger_data(held)
    assert isinstance(data, dict)
    assert set(data) == {"spec", "binding", "events", "expired_at_ns", "conflicts"}
    assert [event.kind for event in held.events] == [KIND.DISPATCH, KIND.TERMINAL]
    with pytest.raises(ReservationInputError, match="only an opened schedule can end"):
        ReservationItem(SPEC, binding("slice-0"), (*held.events, fact(KIND.END, "e", "slice-0")))


@settings(max_examples=150, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["slice", "release", "fill", "end"]),
            st.integers(min_value=1, max_value=40),
            st.integers(min_value=0, max_value=12),
        ),
        max_size=25,
    )
)
def test_shares_held_never_exceed_the_approval(steps: list[tuple[str, int, int]]) -> None:
    """Whatever the order of slices, releases, fills and the end, an accepted ledger never
    holds slice shares above the approval, and its END retains exactly what the shares hold."""
    ledger = opened(D("0.001"))
    count = 1
    for kind, size, pick in steps:
        held = item(ledger)
        view = schedule_view(held)
        assert view is not None
        names = [cid for cid, _ in view.shares]
        name = names[pick % len(names)]
        if kind == "slice":
            step = mark_slice(
                ledger, RID, fact(KIND.SLICE, f"slice-{count}", f"slice-{count}", D(size) / 1000)
            )
            count += 1
        elif kind == "release":
            step = confirm_terminal(ledger, RID, fact(KIND.TERMINAL, f"t-{name}", name, D(0)))
        elif kind == "fill":
            step = apply_fill(ledger, RID, fact(KIND.FILL, f"f-{count}", name, D(size) / 10_000))
            count += 1
        else:
            step = end_schedule(ledger, RID, fact(KIND.END, "end", "slice-0"))
        if step.faults or step.duplicate:
            continue
        ledger = step.ledger
        view = schedule_view(item(ledger))
        assert view is not None
        assert view.held <= Q
        assert item(ledger).retained_units <= Fraction(Q)
        if view.ended:
            assert item(ledger).retained_units == Fraction(view.held)
