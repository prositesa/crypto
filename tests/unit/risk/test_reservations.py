"""H-1 native-unit oracles; fill receipt never stands for actual reconciliation."""

from dataclasses import FrozenInstanceError, replace
from decimal import ROUND_DOWN, Context, Decimal, localcontext
from fractions import Fraction
from typing import cast

import pytest

from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.support import TRADE_ID
from trader.risk.reservations import (
    Dispatch,
    Fill,
    LifecycleEvent,
    Revoke,
    Terminal,
    Unknown,
    lifecycle_transition,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationConflict,
    ReservationEvent,
    ReservationEventKind,
    ReservationFaultCode,
    ReservationInputError,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    ReservationProjection,
    ReservationProjectionError,
    ReservationSpec,
    ReservationTransition,
    apply_fill,
    confirm_terminal,
    empty_ledger,
    expire,
    mark_dispatched,
    mark_unknown,
    reservation_views,
    reserve,
    revoke,
)
from trader_domain.venues import InstrumentKey, VenueId, venue_of

D = Decimal


def _spec(**overrides: object) -> ReservationSpec:
    fields: dict[str, object] = {"quantity": D("1.25"), "margin": D("100.25")}
    fields.update(overrides)
    original = make_reservation(**fields)
    return ReservationSpec(original, RiskScope.of_venue(venue_of(original.venue)))


def _binding(spec: ReservationSpec, client: str = "client-a") -> OrderBinding:
    original = spec.original
    return OrderBinding(original.book, original.key, original.trade_ref, client)


def _event(
    spec: ReservationSpec,
    kind: ReservationEventKind,
    event_id: str,
    units: Fraction | None = None,
) -> ReservationEvent:
    return ReservationEvent(kind, event_id, _binding(spec), units, "a" * 64)


def _reserved(spec: ReservationSpec) -> ReservationLedger:
    return reserve(empty_ledger(spec.original.book), spec).ledger


def _dispatched(spec: ReservationSpec) -> ReservationLedger:
    return mark_dispatched(
        _reserved(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.DISPATCH, "send"),
    ).ledger


def test_original_snapshot_and_book_wide_native_identity_are_immutable() -> None:
    first = _spec(reservation_id="one")
    second = _spec(reservation_id="two", venue=ContractVenue.BYBIT_LINEAR)
    original = first.original.model_dump()
    before = _reserved(first)
    ledger = reserve(before, second).ledger
    projection = reservation_views(ledger)
    assert [view.reservation_id for view in projection.views] == ["one", "two"]
    assert [view.symbol for view in projection.views] == ["BTCUSDT", "BTCUSDT"]
    assert [view.venue for view in projection.views] == [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
    ]
    assert sum((Fraction(view.quantity) for view in projection.views), Fraction(0)) == Fraction(
        5, 2
    )
    assert sum((Fraction(view.margin) for view in projection.views), Fraction(0)) == Fraction(
        401, 2
    )
    assert not projection.blocks_new_increases  # admission is still an application responsibility
    assert first.original.model_dump() == original
    assert len(before.items) == 1
    field_name = "revision"
    with pytest.raises(FrozenInstanceError):
        setattr(ledger, field_name, 99)


def test_reservation_id_retries_and_conflicts_keep_original_even_after_expiry() -> None:
    spec = _spec()
    ledger = expire(_reserved(spec), spec.original.valid_until_utc_ns).ledger
    duplicate = reserve(ledger, spec)
    assert duplicate.ledger is ledger
    assert duplicate.duplicate
    assert not duplicate.changed
    changed = replace(spec, original=spec.original.model_copy(update={"margin": D("101.25")}))
    conflict = reserve(ledger, changed)
    assert conflict.faults[0].code is ReservationFaultCode.CONTENT_CONFLICT
    assert conflict.ledger.items[0].phase is ReservationPhase.UNKNOWN
    assert conflict.ledger.items[0].expired_at_ns == spec.original.valid_until_utc_ns
    view = reservation_views(conflict.ledger).views[0]
    assert view.quantity == D("1.25")
    assert view.margin == D("100.25")
    assert not view.dispatched
    assert reservation_views(conflict.ledger).blocks_new_increases
    assert conflict.ledger.items[0].spec is spec
    again = reserve(conflict.ledger, changed)
    assert again.ledger is conflict.ledger
    assert again.duplicate


@pytest.mark.parametrize(("offset", "expired"), [(-1, False), (0, True), (1, True)])
def test_only_never_dispatched_approval_expires_at_inclusive_ttl(
    offset: int, *, expired: bool
) -> None:
    spec = _spec()
    ledger = expire(_reserved(spec), spec.original.valid_until_utc_ns + offset).ledger
    assert (ledger.items[0].phase is ReservationPhase.EXPIRED) is expired
    assert (reservation_views(ledger).views == ()) is expired


@pytest.mark.parametrize("unknown", [False, True])
def test_possible_send_and_unknown_survive_ttl_with_whole_margin(*, unknown: bool) -> None:
    spec = _spec()
    ledger = _dispatched(spec)
    if unknown:
        ledger = mark_unknown(
            ledger,
            spec.original.reservation_id,
            _event(spec, ReservationEventKind.UNKNOWN, "unknown"),
        ).ledger
    unchanged = expire(ledger, spec.original.valid_until_utc_ns + 1)
    assert unchanged.ledger is ledger
    assert not unchanged.changed
    projected = reservation_views(ledger)
    assert projected.views[0].quantity == D("1.25")
    assert projected.views[0].margin == D("100.25")
    assert projected.views[0].dispatched
    assert projected.blocks_new_increases
    assert projected.coverage_pending_ids == (spec.original.reservation_id,)


def test_partial_and_all_fill_receipts_never_release_before_actual_terminal() -> None:
    spec = _spec()
    ledger = _dispatched(spec)
    for name, amount, known in (
        ("part", Fraction(1, 2), Fraction(1, 2)),
        ("rest", Fraction(3, 4), Fraction(5, 4)),
    ):
        event = _event(spec, ReservationEventKind.FILL, name, amount)
        ledger = apply_fill(ledger, spec.original.reservation_id, event).ledger
        assert ledger.items[0].known_filled_units == known
        assert ledger.items[0].retained_units == Fraction(5, 4)
        assert reservation_views(ledger).views[0].margin == D("100.25")
        duplicate = apply_fill(ledger, spec.original.reservation_id, event)
        assert duplicate.ledger is ledger
        assert duplicate.duplicate
    assert ledger.items[0].unfilled_units == 0
    assert reservation_views(ledger).blocks_new_increases


def test_terminal_cumulative_before_late_fill_ids_is_max_not_sum_or_reconciled() -> None:
    spec = _spec()
    terminal = _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(3, 4))
    ledger = confirm_terminal(_dispatched(spec), spec.original.reservation_id, terminal).ledger
    assert ledger.items[0].known_filled_units == Fraction(3, 4)
    for name, amount in (("later-b", Fraction(1, 4)), ("older-a", Fraction(1, 2))):
        ledger = apply_fill(
            ledger,
            spec.original.reservation_id,
            _event(spec, ReservationEventKind.FILL, name, amount),
        ).ledger
        assert ledger.items[0].known_filled_units == Fraction(3, 4)
        assert ledger.items[0].retained_units == Fraction(3, 4)
        assert ledger.items[0].unfilled_units == 0
    assert ledger.items[0].phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION
    projection = reservation_views(ledger)
    assert projection.views[0].quantity == D("0.75")
    assert projection.views[0].margin == D("100.25")  # never100.25 * .75 /1.25
    assert projection.blocks_new_increases
    for event in (terminal, _event(spec, ReservationEventKind.DISPATCH, "send")):
        result = (
            confirm_terminal(ledger, spec.original.reservation_id, event)
            if event.kind is ReservationEventKind.TERMINAL
            else mark_dispatched(ledger, spec.original.reservation_id, event)
        )
        assert result.ledger is ledger
        assert result.duplicate


def test_final_zero_releases_only_unfilled_and_retains_event_tombstones() -> None:
    spec = _spec()
    terminal = _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(0))
    ledger = confirm_terminal(_dispatched(spec), spec.original.reservation_id, terminal).ledger
    assert ledger.items[0].phase is ReservationPhase.RELEASED
    assert reservation_views(ledger).views == ()
    assert not reservation_views(ledger).blocks_new_increases
    assert len(ledger.items[0].events) == 2
    assert confirm_terminal(ledger, spec.original.reservation_id, terminal).ledger is ledger
    assert expire(ledger, spec.original.valid_until_utc_ns + 1).ledger is ledger


@pytest.mark.parametrize(
    "kind", [ReservationEventKind.FILL, ReservationEventKind.UNKNOWN, ReservationEventKind.DISPATCH]
)
def test_new_contradictory_fact_after_final_zero_reholds_full_commitment(
    kind: ReservationEventKind,
) -> None:
    spec = _spec()
    ledger = confirm_terminal(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(0)),
    ).ledger
    event = _event(
        spec, kind, "new-fact", Fraction(1, 4) if kind is ReservationEventKind.FILL else None
    )
    operation = {
        ReservationEventKind.FILL: apply_fill,
        ReservationEventKind.UNKNOWN: mark_unknown,
        ReservationEventKind.DISPATCH: mark_dispatched,
    }[kind]
    transition = operation(ledger, spec.original.reservation_id, event)
    assert transition.faults
    assert event not in transition.ledger.items[0].events
    assert transition.ledger.items[0].conflicts[-1].event is event
    expected = Fraction(1, 4) if kind is ReservationEventKind.FILL else Fraction(0)
    assert transition.ledger.items[0].known_filled_units == expected
    projected = reservation_views(transition.ledger)
    assert projected.views[0].quantity == D("1.25")
    assert projected.views[0].margin == D("100.25")
    assert projected.blocks_new_increases


@pytest.mark.parametrize("amount", [Fraction(1, 4), Fraction(1), Fraction(3, 2)])
def test_lower_or_changed_final_and_impossible_quantity_never_reduce_known_lower_bound(
    amount: Fraction,
) -> None:
    spec = _spec()
    ledger = confirm_terminal(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(3, 4)),
    ).ledger
    bad = _event(spec, ReservationEventKind.TERMINAL, "different-final", amount)
    transition = confirm_terminal(ledger, spec.original.reservation_id, bad)
    assert transition.faults
    expected = Fraction(1) if amount == 1 else Fraction(3, 4)
    assert transition.ledger.items[0].known_filled_units == expected
    assert transition.ledger.items[0].retained_units == Fraction(5, 4)
    assert reservation_views(transition.ledger).blocks_new_increases


def test_fill_above_original_or_final_stays_separate_and_projection_still_reholds() -> None:
    spec = _spec()
    ledger = apply_fill(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.FILL, "first", Fraction(1, 2)),
    ).ledger
    for amount in (Fraction(1), Fraction(2)):
        event = _event(spec, ReservationEventKind.FILL, "too-much", amount)
        transition = apply_fill(ledger, spec.original.reservation_id, event)
        assert transition.faults[0].code is ReservationFaultCode.QUANTITY_CONFLICT
        assert transition.ledger.items[0].known_filled_units == Fraction(1, 2)
        assert transition.ledger.items[0].events == ledger.items[0].events
        assert reservation_views(transition.ledger).views[0].quantity == D("1.25")


def test_changed_fill_id_content_and_client_binding_are_not_overwritten() -> None:
    spec = _spec()
    event = _event(spec, ReservationEventKind.FILL, "fill", Fraction(1, 4))
    ledger = apply_fill(_dispatched(spec), spec.original.reservation_id, event).ledger
    changed = replace(event, units=Fraction(1, 2))
    result = apply_fill(ledger, spec.original.reservation_id, changed)
    assert result.faults[0].code is ReservationFaultCode.CONTENT_CONFLICT
    assert result.ledger.items[0].known_filled_units == Fraction(1, 2)
    assert event in result.ledger.items[0].events
    assert changed not in result.ledger.items[0].events
    assert apply_fill(result.ledger, spec.original.reservation_id, changed).ledger is result.ledger
    other = replace(event, event_id="other", binding=_binding(spec, "other-order"))
    bound = apply_fill(ledger, spec.original.reservation_id, other)
    assert bound.faults[0].code is ReservationFaultCode.BINDING_CONFLICT
    assert bound.ledger.items[0].binding == _binding(spec)


def test_conflicting_late_fill_preserves_witness_without_claiming_reconciliation() -> None:
    spec = _spec(quantity=D(10))
    ledger = confirm_terminal(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(4)),
    ).ledger
    late = _event(spec, ReservationEventKind.FILL, "late", Fraction(5))
    ledger = apply_fill(ledger, spec.original.reservation_id, late).ledger
    assert ledger.items[0].known_filled_units == 5
    assert ledger.items[0].conflicts[0].witnessed_lower_bound == 5
    assert late not in ledger.items[0].events
    for event in (
        _event(spec, ReservationEventKind.TERMINAL, "later-final", Fraction(3)),
        _event(spec, ReservationEventKind.TERMINAL, "last-final", Fraction(5)),
    ):
        ledger = confirm_terminal(ledger, spec.original.reservation_id, event).ledger
        assert ledger.items[0].known_filled_units == 5
        assert ledger.items[0].retained_units == 10
        projection = reservation_views(ledger)
        assert projection.views[0].margin == D("100.25")
        assert projection.blocks_new_increases


def test_conflicting_fills_witness_prefix_without_summing_conflicting_histories() -> None:
    spec = _spec(quantity=D(10))
    ledger = apply_fill(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.FILL, "accepted", Fraction(3)),
    ).ledger
    ledger = confirm_terminal(
        ledger,
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(4)),
    ).ledger
    accepted = ledger.items[0].events
    for event_id in ("conflict-a", "conflict-b"):
        ledger = apply_fill(
            ledger,
            spec.original.reservation_id,
            _event(spec, ReservationEventKind.FILL, event_id, Fraction(3)),
        ).ledger
        assert ledger.items[0].known_filled_units == 6  # not 3+3+3 across conflicts
        assert ledger.items[0].events == accepted
        assert ledger.items[0].retained_units == 10


def test_same_fill_id_larger_conflict_is_replacement_lower_bound_not_double_count() -> None:
    spec = _spec(quantity=D(10))
    original = _event(spec, ReservationEventKind.FILL, "fill", Fraction(3))
    ledger = apply_fill(_dispatched(spec), spec.original.reservation_id, original).ledger
    ledger = apply_fill(
        ledger, spec.original.reservation_id, replace(original, units=Fraction(5))
    ).ledger
    assert ledger.items[0].known_filled_units == 5  # not 3+5
    assert ledger.items[0].events[-1] == original
    assert ledger.items[0].retained_units == 10
    ledger = apply_fill(
        ledger, spec.original.reservation_id, replace(original, units=Fraction(2))
    ).ledger
    assert ledger.items[0].known_filled_units == 5


@pytest.mark.parametrize("untrusted", ["above-original", "other-order", "unbound"])
def test_impossible_foreign_or_unbound_facts_cannot_create_a_credible_floor(untrusted: str) -> None:
    spec = _spec(quantity=D(10))
    ledger = _reserved(spec) if untrusted == "unbound" else _dispatched(spec)
    event = _event(
        spec,
        ReservationEventKind.FILL,
        "untrusted",
        Fraction(11 if untrusted == "above-original" else 5),
    )
    if untrusted == "other-order":
        event = replace(event, binding=_binding(spec, "other-order"))
    result = apply_fill(ledger, spec.original.reservation_id, event)
    assert result.faults[0].witnessed_lower_bound is None
    assert result.ledger.items[0].known_filled_units == 0
    projection = reservation_views(result.ledger)
    assert projection.views[0].quantity == D(10)
    assert projection.blocks_new_increases
    if untrusted == "unbound":
        assert not projection.views[0].dispatched
        assert projection.coverage_pending_ids == ()
        assert projection.conflict_ids == (spec.original.reservation_id,)


@pytest.mark.parametrize(
    "forgery", ["floor", "prefix", "bool", "missing", "unbound", "both", "floor-only"]
)
def test_conflict_floor_is_revalidated_against_event_and_accepted_prefix(forgery: str) -> None:
    spec = _spec(quantity=D(10))
    ledger = confirm_terminal(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(4)),
    ).ledger
    ledger = apply_fill(
        ledger,
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.FILL, "late", Fraction(5)),
    ).ledger
    conflict = ledger.items[0].conflicts[0]
    if forgery == "floor":
        object.__setattr__(conflict, "witnessed_lower_bound", Fraction(6))
    elif forgery == "prefix":
        object.__setattr__(conflict, "accepted_prefix_count", len(ledger.items[0].events) + 1)
    elif forgery == "bool":
        object.__setattr__(conflict, "accepted_prefix_count", True)
    elif forgery == "missing":
        object.__setattr__(conflict, "accepted_prefix_count", None)
    elif forgery == "both":
        object.__setattr__(conflict, "accepted_prefix_count", None)
        object.__setattr__(conflict, "witnessed_lower_bound", None)
    elif forgery == "floor-only":
        object.__setattr__(conflict, "witnessed_lower_bound", None)
    else:
        object.__setattr__(conflict, "accepted_prefix_count", 0)
    with pytest.raises(ReservationInputError):
        reservation_views(ledger)
    with pytest.raises(ReservationInputError):
        ReservationConflict(
            spec.original.reservation_id,
            ReservationFaultCode.CONTENT_CONFLICT,
            proposed_spec=spec,
            witnessed_lower_bound=Fraction(5),
        )


def test_unbound_conflict_prefix_stays_untrusted_after_later_accepted_dispatch() -> None:
    spec = _spec(quantity=D(10))
    ledger = apply_fill(
        _reserved(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.FILL, "before-binding", Fraction(5)),
    ).ledger
    conflict = ledger.items[0].conflicts[0]
    assert conflict.accepted_prefix_count == 0
    assert conflict.witnessed_lower_bound is None
    ledger = mark_dispatched(
        ledger,
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.DISPATCH, "later-binding"),
    ).ledger
    assert ledger.items[0].binding == _binding(spec)
    assert ledger.items[0].known_filled_units == 0
    assert ledger.items[0].conflicts == (conflict,)
    projection = reservation_views(ledger)
    assert projection.views[0].quantity == D(10)
    assert projection.views[0].margin == D("100.25")
    assert projection.blocks_new_increases


@pytest.mark.parametrize("foreign", ["book", "key", "trade"])
def test_foreign_identity_is_invalid_without_mutating_original(foreign: str) -> None:
    spec = _spec(trade_ref=None)
    ledger = _dispatched(spec)
    binding = _binding(spec)
    if foreign == "book":
        binding = replace(binding, book=RiskBook.LIVE)
    elif foreign == "key":
        binding = replace(binding, key=InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"))
    else:
        binding = replace(binding, trade_ref=TRADE_ID)
    event = replace(
        _event(spec, ReservationEventKind.FILL, "foreign", Fraction(1, 4)), binding=binding
    )
    with pytest.raises(ReservationInputError):
        apply_fill(ledger, spec.original.reservation_id, event)
    assert ledger.items[0].events == (_event(spec, ReservationEventKind.DISPATCH, "send"),)
    assert ledger.items[0].spec.original.trade_ref is None


@pytest.mark.parametrize("bad", [True, False, -1, 1 << 64])
def test_expiry_rejects_bool_or_out_of_range_time(bad: int) -> None:
    spec = _spec()
    ledger = _reserved(spec)
    with pytest.raises(ReservationInputError):
        expire(ledger, bad)
    assert ledger.items[0].phase is ReservationPhase.RESERVED


@pytest.mark.parametrize(
    "forgery", ["list", "revision", "scope", "snapshot", "extra", "event", "units", "pair"]
)
def test_public_operations_revalidate_nested_frozen_objects_and_model_copy(forgery: str) -> None:
    spec = _spec()
    ledger = _dispatched(spec)
    event = _event(spec, ReservationEventKind.FILL, "next", Fraction(1, 4))
    if forgery == "list":
        object.__setattr__(ledger, "items", list(ledger.items))
    elif forgery == "revision":
        object.__setattr__(ledger, "revision", True)
    elif forgery == "scope":
        object.__setattr__(spec.scope, "kind", "VENUE")
    elif forgery == "snapshot":
        object.__setattr__(spec, "original", spec.original.model_copy(update={"quantity": "1.25"}))
    elif forgery == "extra":
        object.__setattr__(
            spec, "original", spec.original.model_copy(update={"unexpected": "field"})
        )
    elif forgery == "event":
        object.__setattr__(event, "kind", "FILL")
    elif forgery == "units":
        object.__setattr__(event, "units", D("0.25"))
    else:
        object.__setattr__(cast("Fraction", event.units), "_denominator", 0)
    with pytest.raises(ReservationInputError):
        apply_fill(ledger, spec.original.reservation_id, event)


@pytest.mark.parametrize(
    "quantity", [Fraction(1, 3), Fraction(1, 10**31), Fraction(10**40 + 1, 10**40)]
)
def test_projection_refuses_nonterminating_or_overflow_without_rounding(quantity: Fraction) -> None:
    spec = _spec()
    ledger = confirm_terminal(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", quantity),
    ).ledger
    with pytest.raises(ReservationProjectionError):
        reservation_views(ledger)
    assert ledger.items[0].retained_units == quantity


def test_projection_is_exact_under_hostile_decimal_context_without_proration() -> None:
    spec = _spec()
    ledger = confirm_terminal(
        _dispatched(spec),
        spec.original.reservation_id,
        _event(spec, ReservationEventKind.TERMINAL, "final", Fraction(3, 8)),
    ).ledger
    hostile = Context(prec=2, rounding=ROUND_DOWN, Emin=-1, Emax=1)
    for signal in hostile.traps:
        hostile.traps[signal] = True
    with localcontext(hostile):
        projection = reservation_views(ledger)
    assert projection.views[0].quantity.as_tuple() == D("0.375").as_tuple()
    assert projection.views[0].margin.as_tuple() == D("100.25").as_tuple()
    assert spec.original.quantity == D("1.25")


def test_structural_constructors_and_rational_work_bound_fail_closed() -> None:
    spec = _spec()
    with pytest.raises(ReservationInputError):
        ReservationSpec(spec.original, RiskScope.aggregate())
    with pytest.raises(ReservationInputError):
        ReservationSpec(spec.original.model_copy(update={"dispatched": True}), spec.scope)
    with pytest.raises(ReservationInputError):
        ReservationLedger(cast("RiskBook", "PAPER"))
    with pytest.raises(ReservationInputError):
        ReservationItem(spec, events=cast("tuple[ReservationEvent, ...]", []))
    with pytest.raises(ReservationInputError):
        _event(spec, ReservationEventKind.FILL, "huge", Fraction(1, 1 << 20000))
    with pytest.raises(ReservationInputError):
        ReservationSpec(spec.original, RiskScope.of_venue(VenueId.OKX))


def test_projection_cannot_omit_its_own_pending_admission_obligation() -> None:
    spec = _spec()
    projected = reservation_views(_dispatched(spec))
    with pytest.raises(ReservationInputError):
        ReservationProjection(projected.views, (), (), blocks_new_increases=False)
    with pytest.raises(ReservationInputError):
        ReservationProjection(
            projected.views, projected.coverage_pending_ids, (), blocks_new_increases=False
        )


def test_revoke_tombstones_a_reserved_approval_before_its_ttl_and_never_revives_it() -> None:
    spec = _spec()
    ledger = _reserved(spec)
    now = spec.original.valid_until_utc_ns - 1  # a recheck replacement before the TTL
    revoked = revoke(ledger, spec.original.reservation_id, now)
    assert revoked.changed
    assert not revoked.duplicate
    assert revoked.faults == ()
    assert revoked.ledger.revision == ledger.revision + 1
    item = revoked.ledger.items[0]
    assert item.phase is ReservationPhase.EXPIRED  # the expiry tombstone; no new phase
    assert item.expired_at_ns == now
    assert item.retained_units == 0
    assert item.spec is spec
    assert reservation_views(revoked.ledger).views == ()
    assert not reservation_views(revoked.ledger).blocks_new_increases
    retry = revoke(revoked.ledger, spec.original.reservation_id, now + 7)
    assert retry.ledger is revoked.ledger
    assert retry.duplicate
    assert not retry.changed
    assert expire(revoked.ledger, spec.original.valid_until_utc_ns).ledger is revoked.ledger
    again = reserve(revoked.ledger, spec)
    assert again.ledger is revoked.ledger
    assert again.duplicate
    assert ledger.items[0].phase is ReservationPhase.RESERVED  # the input ledger is unchanged


@pytest.mark.parametrize("kind", [ReservationEventKind.DISPATCH, ReservationEventKind.FILL])
def test_late_fact_after_revoke_holds_the_whole_commitment_again(
    kind: ReservationEventKind,
) -> None:
    spec = _spec()
    revoked = revoke(
        _reserved(spec), spec.original.reservation_id, spec.original.valid_until_utc_ns - 1
    ).ledger
    units = Fraction(1, 4) if kind is ReservationEventKind.FILL else None
    operation = mark_dispatched if kind is ReservationEventKind.DISPATCH else apply_fill
    late = operation(revoked, spec.original.reservation_id, _event(spec, kind, "late", units))
    assert late.faults[0].code is ReservationFaultCode.LIFECYCLE_CONFLICT
    assert late.ledger.items[0].phase is ReservationPhase.UNKNOWN
    projection = reservation_views(late.ledger)
    assert projection.views[0].quantity == D("1.25")
    assert projection.views[0].margin == D("100.25")
    assert projection.blocks_new_increases
    assert projection.conflict_ids == (spec.original.reservation_id,)
    # A revived tombstone may have been sent: a recheck retry is refused, never
    # told that its revoke succeeded.
    with pytest.raises(ReservationInputError, match="never-dispatched RESERVED"):
        revoke(late.ledger, spec.original.reservation_id, spec.original.valid_until_utc_ns)
    assert late.ledger.items[0].phase is ReservationPhase.UNKNOWN
    assert late.ledger.items[0].retained_units == Fraction(5, 4)


@pytest.mark.parametrize(
    "state", ["dispatched", "unknown", "filled", "terminal", "released", "conflict"]
)
def test_revoke_refuses_every_possible_send_terminal_or_conflicted_item(state: str) -> None:
    spec = _spec()
    identity = spec.original.reservation_id
    if state == "conflict":
        changed = replace(spec, original=spec.original.model_copy(update={"margin": D(1)}))
        ledger = reserve(_reserved(spec), changed).ledger  # an unbound CONTENT_CONFLICT
    else:
        ledger = _dispatched(spec)
    if state == "unknown":
        ledger = mark_unknown(
            ledger, identity, _event(spec, ReservationEventKind.UNKNOWN, "lost")
        ).ledger
    elif state == "filled":
        ledger = apply_fill(
            ledger, identity, _event(spec, ReservationEventKind.FILL, "part", Fraction(1, 4))
        ).ledger
    elif state in {"terminal", "released"}:
        units = Fraction(3, 4) if state == "terminal" else Fraction(0)
        ledger = confirm_terminal(
            ledger, identity, _event(spec, ReservationEventKind.TERMINAL, "final", units)
        ).ledger
    held = ledger.items[0].retained_units
    phase = ledger.items[0].phase
    with pytest.raises(ReservationInputError, match="never-dispatched RESERVED"):
        revoke(ledger, identity, spec.original.valid_until_utc_ns - 1)
    assert ledger.items[0].expired_at_ns is None
    assert ledger.items[0].retained_units == held
    assert ledger.items[0].phase is phase


def test_tombstone_may_precede_the_ttl_but_never_rides_on_a_dispatch_binding() -> None:
    spec = _spec()
    early = ReservationItem(spec, expired_at_ns=spec.original.valid_until_utc_ns - 1)
    assert early.phase is ReservationPhase.EXPIRED
    assert early.retained_units == 0
    dispatched = _dispatched(spec).items[0]
    for when in (spec.original.valid_until_utc_ns - 1, spec.original.valid_until_utc_ns + 1):
        with pytest.raises(ReservationInputError, match="never-dispatched items carry"):
            ReservationItem(spec, dispatched.binding, dispatched.events, when)
        with pytest.raises(ReservationInputError, match="never-dispatched items carry"):
            replace(dispatched, expired_at_ns=when)


@pytest.mark.parametrize("tombstoned", [False, True])
@pytest.mark.parametrize("bad", [True, False, -1, 1 << 64])
def test_revoke_rejects_bool_or_out_of_range_time(bad: int, *, tombstoned: bool) -> None:
    spec = _spec()
    identity = spec.original.reservation_id
    ledger = _reserved(spec)
    if tombstoned:  # the retry path answers before any item revalidation of the time
        ledger = revoke(ledger, identity, spec.original.valid_until_utc_ns - 1).ledger
    phase = ledger.items[0].phase
    with pytest.raises(ReservationInputError, match=r"strict integer|outside its bounds"):
        revoke(ledger, identity, bad)
    assert ledger.items[0].phase is phase


def test_revoke_of_an_unknown_identity_is_refused() -> None:
    spec = _spec()
    with pytest.raises(ReservationInputError, match="not found"):
        revoke(_reserved(spec), "another-reservation", spec.original.valid_until_utc_ns)


def _lifecycle_cases(spec: ReservationSpec) -> list[tuple[ReservationLedger, LifecycleEvent]]:
    identity = spec.original.reservation_id
    dispatched = _dispatched(spec)
    zero = Fraction(0)
    return [
        (_reserved(spec), Dispatch(identity, _event(spec, ReservationEventKind.DISPATCH, "s"))),
        (dispatched, Fill(identity, _event(spec, ReservationEventKind.FILL, "f", Fraction(1, 4)))),
        (dispatched, Unknown(identity, _event(spec, ReservationEventKind.UNKNOWN, "u"))),
        (dispatched, Terminal(identity, _event(spec, ReservationEventKind.TERMINAL, "t", zero))),
        (_reserved(spec), Revoke(identity, spec.original.valid_until_utc_ns - 1)),
    ]


def _direct(ledger: ReservationLedger, event: LifecycleEvent) -> ReservationTransition:
    """The independent oracle: the named L0 call with the event's own arguments."""
    if isinstance(event, Revoke):
        return revoke(ledger, event.reservation_id, event.now_utc_ns)
    operation = {
        Dispatch: mark_dispatched,
        Fill: apply_fill,
        Unknown: mark_unknown,
        Terminal: confirm_terminal,
    }[type(event)]
    return operation(ledger, event.reservation_id, event.event)


def test_each_lifecycle_event_is_exactly_its_one_l0_transition() -> None:
    spec = _spec()
    phases = []
    for ledger, event in _lifecycle_cases(spec):
        result = lifecycle_transition(ledger, event)
        assert result == _direct(ledger, event)
        assert result.changed
        assert result.faults == ()
        phases.append(result.ledger.items[0].phase)
    assert phases == [
        ReservationPhase.DISPATCHED,
        ReservationPhase.DISPATCHED,
        ReservationPhase.UNKNOWN,
        ReservationPhase.RELEASED,
        ReservationPhase.EXPIRED,
    ]


def test_lifecycle_shell_refuses_a_mislabelled_or_inexact_event() -> None:
    spec = _spec()
    identity = spec.original.reservation_id
    sent = _event(spec, ReservationEventKind.DISPATCH, "send")
    with pytest.raises(ReservationInputError, match="wrong event kind"):
        lifecycle_transition(_dispatched(spec), Fill(identity, sent))

    class Relabelled(Dispatch):
        __slots__ = ()

    with pytest.raises(ReservationInputError, match="exact lifecycle event"):
        lifecycle_transition(_reserved(spec), Relabelled(identity, sent))
