"""Already matched T0/T1 fills retain original request, prices, time and financial booking."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Literal

import pytest

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import (
    CoreMarkObservation,
    CoreMatchedEnd,
    CoreMatchedFill,
    VenueCore,
    VenueRefusal,
)
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_profile import ExternalMatchPolicy, VenueProfile

D = Decimal


def external_profile(*, inverse: bool = False) -> VenueProfile:
    original = profile(inverse=inverse, latency_ns=9_000_000_000)
    return VenueProfile.model_validate(
        {**dict(original), "external_match": ExternalMatchPolicy(tier="T1", profile="BASE")},
        strict=True,
    )


def matched(
    request: OrderRequest,
    *,
    ref: str = "original-fill-1",
    now: int = NOW,
    price: str = "100.12345",
    quantity: str = "1",
    final: bool = False,
) -> CoreMatchedFill:
    return CoreMatchedFill(
        match_ref=ref,
        source_event_ref="recorded-print:17",
        key=request.key,
        side=request.side,
        dispatch_key=request.dispatch_key,
        decision_ns=NOW - 20,
        arrival_ns=NOW - 10,
        match_ns=now,
        price=D(price),
        quantity=D(quantity),
        maker=True,
        final=final,
        decision_price=D(100),
        arrival_price=D(price),
        latency_model_version="latency-model:original",
        latency_source="PLANNED_UNMEASURED",
        cost_model_version="cost-model:exact-ref",
        paired_result_ref="paired-original-result:1",
        labels=("PLANNED_UNMEASURED",),
    )


def test_exact_matched_price_time_and_native_fees_without_book_or_second_latency() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    original = matched(request)
    row = engine.book_matched(request, original)
    assert row.status is OrderStatus.PARTIALLY_FILLED
    assert row.ready_ns == NOW - 10
    assert row.updated_ns == row.fills[0].utc_ns == NOW
    assert Fraction(row.fills[0].price) == Fraction(10_012_345, 100_000)
    assert Fraction(row.fills[0].commission) == Fraction(2_002_469, 100_000_000)
    assert Fraction(engine.wallet) == Fraction(9_999_997_997_531, 100_000_000)
    assert Fraction(engine.collateral) == Fraction(999_997_997_531, 100_000_000)
    state = engine.export_state()
    assert state.frame is None
    assert state.book_sequence is state.trade_sequence is None
    assert state.maker_queues == ()
    assert state.fill_audits == ()
    assert state.matched_fill_audits[0].matched == original
    assert state.matched_fill_audits[0].tier == "T1"
    assert state.matched_fill_audits[0].matched.latency_source == "PLANNED_UNMEASURED"
    assert state.matched_fill_audits[0].matched.latency_sample_ref is None


def test_partial_external_order_does_not_rematch_on_quote_and_resumes_once_after_snapshot() -> None:
    p = external_profile()
    engine, clock = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    first = matched(request)
    row = engine.book_matched(request, first)
    clock.advance_ns(20)
    engine.observe(frame(now=clock.now_utc_ns(), bids=(("79", "100"),), asks=(("80", "100"),)))
    assert len(engine.fills) == 1
    assert engine.orders[row.order_id].executed_quantity == 1
    saved = engine.export_state()
    restored = VenueCore.restore_snapshot(
        saved, clock, initial_wallet=D(100000), initial_collateral=D(10000), initial_leverage=10
    )
    assert restored.export_state() == saved
    assert restored.book_matched(request, first) == restored.orders[row.order_id]
    assert restored.export_state() == saved
    second = matched(
        request, ref="original-fill-2", now=clock.now_utc_ns(), price="100.5", final=True
    )
    completed = restored.book_matched(request, second)
    assert completed.status is OrderStatus.FILLED
    assert completed.executed_quantity == 2
    assert len(restored.fills) == len(restored.matched_fill_audits) == 2
    assert Fraction(restored.wallet) == Fraction(9_999_995_987_531, 100_000_000)


def test_changed_duplicate_overfill_and_wrong_side_leave_original_state_unchanged() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    first = matched(request)
    engine.book_matched(request, first)
    original = engine.export_state()
    with pytest.raises(ValueError, match="identity changed"):
        engine.book_matched(request, replace(first, price=D("100.2")))
    assert engine.export_state() == original
    with pytest.raises(ValueError, match="remaining order"):
        engine.book_matched(request, matched(request, ref="overfill", quantity="2"))
    assert engine.export_state() == original
    with pytest.raises(ValueError, match="instrument/side/dispatch"):
        engine.book_matched(request, replace(matched(request, ref="wrong-side"), side=Side.SELL))
    assert engine.export_state() == original


def test_original_margin_preflight_refuses_matched_fill_without_financial_mutation() -> None:
    p = external_profile()
    engine, _ = core(p, collateral="1")
    request = order(p, price="101", tif=TimeInForce.GTC)
    row = engine.book_matched(request, matched(request, final=True))
    assert row.status is OrderStatus.REJECTED
    assert row.rejection_code == -2019
    assert engine.wallet == 100000
    assert engine.collateral == 1
    assert engine.quantity == 0
    assert engine.fills == []
    assert engine.matched_fill_audits == []
    assert engine.export_state().serial == 1


def test_original_reduce_only_cannot_overclose_and_books_actual_realized_pnl() -> None:
    p = external_profile()
    engine, _ = core(p)
    entry = order(p, price="101", tif=TimeInForce.GTC)
    engine.book_matched(entry, matched(entry, final=True))
    snapshot = engine.export_state()
    too_large = order(
        p, serial=2, quantity="2", side=Side.SELL, price="98", reduce_only=True, tif=TimeInForce.GTC
    )
    with pytest.raises(VenueRefusal) as refused:
        engine.book_matched(
            too_large, matched(too_large, ref="overclose", price="99", quantity="2")
        )
    assert refused.value.code == -2022
    assert engine.export_state() == snapshot
    close = order(p, serial=3, side=Side.SELL, price="98", reduce_only=True, tif=TimeInForce.GTC)
    row = engine.book_matched(
        close, replace(matched(close, ref="close", price="99", final=True), maker=False)
    )
    assert engine.quantity == 0
    assert Fraction(row.fills[0].realized_pnl) == Fraction(-112_345, 100_000)
    assert Fraction(engine.wallet) == Fraction(9_999_880_702_531, 100_000_000)


def test_matched_inverse_fills_use_original_coin_accounting() -> None:
    p = external_profile(inverse=True)
    engine, _ = core(p)
    entry = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    engine.book_matched(entry, matched(entry, price="100", quantity="2"))
    assert Fraction(engine.fills[0].commission) == Fraction(1, 2500)
    assert Fraction(engine.wallet) == Fraction(249_999_999, 2500)
    close = order(
        p,
        serial=2,
        quantity="2",
        side=Side.SELL,
        price="199",
        reduce_only=True,
        tif=TimeInForce.GTC,
    )
    row = engine.book_matched(
        close, matched(close, ref="inverse-close", price="200", quantity="2", final=True)
    )
    assert engine.quantity == 0
    assert row.fills[0].realized_pnl == 1
    assert Fraction(engine.wallet) == Fraction(500_004_997, 5000)


def test_external_orders_are_not_placed_or_amended_via_regular_matcher() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    with pytest.raises(ValueError, match="original matched booking"):
        engine.accept(request)
    assert engine.export_state().serial == 0
    row = engine.book_matched(request, matched(request))
    saved = engine.export_state()
    with pytest.raises(ValueError, match="external matcher"):
        engine.revise(row.order_id, quantity=D(3), price=D(102))
    assert engine.export_state() == saved


def test_paper_profile_cannot_select_external_matching_and_v1_bytes_omit_new_policy() -> None:
    p = profile()
    assert "external_match" not in p.model_dump(mode="json")
    caps = p.capabilities.model_copy(
        update={"scope": p.capabilities.scope.model_copy(update={"book": RiskBook.PAPER})}
    )
    with pytest.raises(ValueError, match="isolated from PAPER"):
        VenueProfile.model_validate(
            {
                **dict(p),
                "capabilities": caps,
                "external_match": ExternalMatchPolicy(tier="T0", profile="BASE"),
            },
            strict=True,
        )


def test_gtd_and_future_match_inputs_do_not_mutate_original_engine() -> None:
    p = external_profile()
    engine, clock = core(p)
    request = order(p, price="101", tif=TimeInForce.GTD)
    initial = engine.export_state()
    with pytest.raises(ValueError, match="captured replay"):
        engine.book_matched(request, matched(request, now=NOW + 1))
    assert engine.export_state() == initial
    clock.advance_ns(1_000_000)
    with pytest.raises(ValueError, match="GTD"):
        engine.book_matched(request, matched(request, now=clock.now_utc_ns()))
    assert engine.export_state() == initial


@pytest.mark.parametrize("change", ["decision", "cost", "latency"])
def test_partial_fill_keeps_original_decision_and_model_facts(
    change: Literal["decision", "cost", "latency"],
) -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    engine.book_matched(request, matched(request))
    snapshot = engine.export_state()
    later = matched(request, ref="original-fill-2")
    if change == "decision":
        changed = replace(later, decision_ns=NOW - 21)
    elif change == "cost":
        changed = replace(later, cost_model_version="different-cost-model")
    else:
        changed = replace(later, latency_model_version="different-latency-model")
    with pytest.raises(ValueError, match="decision/model"):
        engine.book_matched(request, changed)
    assert engine.export_state() == snapshot


def test_original_match_is_not_rebooked_under_a_new_request_or_dispatch_identity() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    original = matched(request)
    engine.book_matched(request, original)
    snapshot = engine.export_state()
    other = order(p, serial=2, quantity="2", price="101", tif=TimeInForce.GTC)
    with pytest.raises(ValueError, match="dispatch"):
        engine.book_matched(other, original)
    assert engine.export_state() == snapshot
    with pytest.raises(ValueError, match="identity changed"):
        engine.book_matched(other, replace(original, dispatch_key=other.dispatch_key))
    assert engine.export_state() == snapshot


def ended(request: OrderRequest, *, now: int = NOW) -> CoreMatchedEnd:
    original = matched(request)
    return CoreMatchedEnd(
        end_ref="original-terminal:1",
        source_event_ref="recorded-window:end",
        key=request.key,
        side=request.side,
        dispatch_key=request.dispatch_key,
        decision_ns=original.decision_ns,
        arrival_ns=original.arrival_ns,
        end_ns=now,
        status=OrderStatus.EXPIRED,
        reason="IOC_NO_ELIGIBLE_FILL",
        rejection_code=None,
        decision_price=original.decision_price,
        latency_model_version=original.latency_model_version,
        latency_source=original.latency_source,
        cost_model_version=original.cost_model_version,
        paired_result_ref=original.paired_result_ref,
    )


def test_no_fill_ioc_is_durable_terminal_without_zero_fill_or_financial_booking() -> None:
    p = external_profile()
    engine, clock = core(p)
    request = order(p, price="101", tif=TimeInForce.IOC)
    outcome = ended(request)
    row = engine.book_matched_terminal(request, outcome)
    assert row.status is OrderStatus.EXPIRED
    assert row.expiry_reason == "IOC_NO_ELIGIBLE_FILL"
    assert row.ready_ns == NOW - 10
    assert row.fills == ()
    assert engine.wallet == 100000
    assert engine.collateral == 10000
    assert engine.quantity == 0
    assert engine.fills == []
    saved = engine.export_state()
    assert saved.frame is None
    assert saved.book_sequence is None
    assert saved.matched_end_audits[0].ended == outcome
    clock.advance_ns(20)
    restored = VenueCore.restore_snapshot(
        saved, clock, initial_wallet=D(100000), initial_collateral=D(10000), initial_leverage=10
    )
    assert restored.book_matched_terminal(request, outcome) == row
    assert restored.export_state() == saved
    with pytest.raises(ValueError, match="identity changed"):
        restored.book_matched_terminal(request, replace(outcome, reason="CHANGED_REASON"))
    assert restored.export_state() == saved
    with pytest.raises(ValueError, match="original order decision/model facts"):
        restored.book_matched(request, matched(request, now=clock.now_utc_ns()))
    assert restored.export_state() == saved


def test_original_partial_ioc_terminal_preserves_booked_financial_slice() -> None:
    p = external_profile()
    engine, clock = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.IOC)
    first = engine.book_matched(request, matched(request))
    financial = engine.wallet, engine.collateral, engine.quantity, tuple(engine.fills)
    clock.advance_ns(20)
    row = engine.book_matched_terminal(request, ended(request, now=clock.now_utc_ns()))
    assert row.status is OrderStatus.EXPIRED
    assert row.fills == first.fills
    assert row.executed_quantity == 1
    assert (engine.wallet, engine.collateral, engine.quantity, tuple(engine.fills)) == financial
    assert engine.export_state().matched_end_audits[0].order_id == row.order_id


def test_terminal_original_rejection_retains_code_without_execution() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, price="101", tif=TimeInForce.GTX)
    original = replace(
        ended(request),
        status=OrderStatus.REJECTED,
        reason="ORIGINAL_POST_ONLY_REJECT",
        rejection_code=-5022,
    )
    row = engine.book_matched_terminal(request, original)
    assert row.status is OrderStatus.REJECTED
    assert row.rejection_code == -5022
    assert engine.quantity == 0
    assert engine.fills == []
    assert engine.export_state().matched_end_audits[0].ended.reason == "ORIGINAL_POST_ONLY_REJECT"


def test_mark_only_uses_original_availability_and_no_book_or_fake_sequence() -> None:
    p = external_profile()
    engine, clock = core(p)
    observation = CoreMarkObservation("mark-bar:original", p.key, NOW - 30, NOW + 10, D(100))
    original = engine.export_state()
    with pytest.raises(ValueError, match="not yet available"):
        engine.observe_matched_mark(observation)
    assert engine.export_state() == original
    clock.advance_ns(20)
    assert engine.observe_matched_mark(observation)
    state = engine.export_state()
    assert state.frame is None
    assert state.budget == ()
    assert state.book_sequence is state.trade_sequence is None
    assert state.external_mark is not None
    assert state.external_mark.observation == observation
    assert state.external_mark.observation.source_sequence is None
    assert state.external_mark.observation.event_utc_ns == NOW - 30
    assert state.external_mark.observation.available_utc_ns == NOW + 10
    assert state.external_mark.applied_utc_ns == NOW + 20
    restored = VenueCore.restore_snapshot(
        state, clock, initial_wallet=D(100000), initial_collateral=D(10000), initial_leverage=10
    )
    assert not restored.observe_matched_mark(observation)
    assert restored.export_state() == state
    with pytest.raises(ValueError, match="identity changed"):
        restored.observe_matched_mark(replace(observation, mark_price=D(101)))
    assert restored.export_state() == state


def test_original_mark_only_liquidation_cancels_pending_and_reuses_native_financial_close() -> None:
    p = external_profile()
    engine, clock = core(p, collateral="21")
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTC)
    pending = engine.book_matched(request, matched(request, price="100"))
    clock.advance_ns(20)
    observation = CoreMarkObservation("mark:adverse", p.key, NOW + 10, NOW + 20, D(50), 17)
    assert engine.observe_matched_mark(observation)
    assert engine.quantity == 0
    assert engine.orders[pending.order_id].status is OrderStatus.CANCELED
    closing = engine.fills[-1]
    assert closing.liquidation
    assert not closing.adl
    assert closing.liquidation_reason == "SYNTHETIC_COMPUTED_BOUNDARY"
    assert closing.liquidation_price_source == "COMPUTED_BOUNDARY"
    assert closing.utc_ns == NOW + 20
    saved = engine.export_state()
    assert saved.frame is None
    assert len(saved.matched_fill_audits) == 1
    assert not engine.observe_matched_mark(observation)
    assert engine.export_state() == saved


@pytest.mark.parametrize("scenario", ["BASE", "STRESS"])
def test_original_adverse_funding_window_needs_only_original_mark(
    scenario: Literal["BASE", "STRESS"],
) -> None:
    original = external_profile()
    p = VenueProfile.model_validate(
        {**dict(original), "external_match": ExternalMatchPolicy(tier="T1", profile=scenario)},
        strict=True,
    )
    engine, clock = core(p, collateral="11")
    request = order(p, price="101", tif=TimeInForce.GTC)
    engine.book_matched(request, matched(request, price="100", final=True))
    clock.advance_ns(20)
    assert engine.observe_matched_mark(
        CoreMarkObservation("mark:funding", p.key, NOW + 10, NOW + 20, D(100))
    )
    income = engine.funding("funding:original-adverse", D("0.11"), utc_ns=NOW + 20)
    assert income.amount == -11
    assert engine.quantity == 0
    assert engine.fills[-1].liquidation
    assert engine.fills[-1].liquidation_reason == "SYNTHETIC_COMPUTED_BOUNDARY"
    saved = engine.export_state()
    with pytest.raises(ValueError, match="twice"):
        engine.funding("funding:original-adverse", D("0.11"), utc_ns=NOW + 20)
    assert engine.export_state() == saved


def test_original_listing_rejection_does_not_invent_exchange_reject_code() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, price="101", tif=TimeInForce.IOC)
    outcome = replace(ended(request), status=OrderStatus.REJECTED, reason="BEFORE_ONBOARD")
    row = engine.book_matched_terminal(request, outcome)
    assert row.status is OrderStatus.REJECTED
    assert row.rejection_code is None
    assert row.fills == ()
    assert engine.export_state().matched_end_audits[0].ended == outcome


def test_partial_gtd_mark_expiry_retains_original_terminal_without_reopening_order() -> None:
    p = external_profile()
    engine, clock = core(p)
    request = order(p, quantity="2", price="101", tif=TimeInForce.GTD)
    partial = engine.book_matched(request, matched(request))
    clock.advance_ns(1_000_000)
    assert engine.observe_matched_mark(
        CoreMarkObservation("mark:gtd", p.key, NOW + 500_000, NOW + 1_000_000, D(100))
    )
    expired = engine.orders[partial.order_id]
    assert expired.status is OrderStatus.CANCELED
    assert expired.expiry_reason == "GTD"
    financial = engine.wallet, engine.collateral, engine.quantity, tuple(engine.fills)
    clock.advance_ns(10)
    outcome = replace(ended(request, now=clock.now_utc_ns()), reason="GTD_WINDOW_EXPIRED")
    row = engine.book_matched_terminal(request, outcome)
    assert row == expired
    assert (engine.wallet, engine.collateral, engine.quantity, tuple(engine.fills)) == financial
    state = engine.export_state()
    assert state.matched_end_audits[0].ended == outcome
    restored = VenueCore.restore_snapshot(
        state, clock, initial_wallet=D(100000), initial_collateral=D(10000), initial_leverage=10
    )
    assert restored.book_matched_terminal(request, outcome) == expired
    assert restored.export_state() == state


def test_causal_liquidation_mark_survives_later_mark_and_snapshot_restart() -> None:
    p = external_profile()
    engine, clock = core(p, collateral="11")
    request = order(p, price="101", tif=TimeInForce.GTC)
    engine.book_matched(request, matched(request, price="100", final=True))
    clock.advance_ns(20)
    causal = CoreMarkObservation("mark:liquidation-cause", p.key, NOW + 10, NOW + 20, D(50), 17)
    assert engine.observe_matched_mark(causal)
    clock.advance_ns(20)
    later = CoreMarkObservation("mark:after-close", p.key, NOW + 30, NOW + 40, D(100), 18)
    assert engine.observe_matched_mark(later)
    state = engine.export_state()
    assert state.external_mark is not None
    assert state.external_mark.observation == later
    assert state.fills[-1].mark_state is not None
    assert state.fills[-1].mark_state.observation == causal
    assert state.fills[-1].mark_state.applied_utc_ns == NOW + 20
    restored = VenueCore.restore_snapshot(
        state, clock, initial_wallet=D(100000), initial_collateral=D(11), initial_leverage=10
    )
    assert restored.export_state() == state
