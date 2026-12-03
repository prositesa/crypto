"""Already matched T0/T1 fills retain original request, prices, time and financial booking."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Literal

import pytest

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import CoreMatchedFill, VenueCore, VenueRefusal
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
    request = order(p, quantity="2", price="101")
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
    request = order(p, quantity="2", price="101")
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
    request = order(p, quantity="2", price="101")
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
    request = order(p, price="101")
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
    entry = order(p, price="101")
    engine.book_matched(entry, matched(entry, final=True))
    snapshot = engine.export_state()
    too_large = order(p, serial=2, quantity="2", side=Side.SELL, price="98", reduce_only=True)
    with pytest.raises(VenueRefusal) as refused:
        engine.book_matched(
            too_large, matched(too_large, ref="overclose", price="99", quantity="2")
        )
    assert refused.value.code == -2022
    assert engine.export_state() == snapshot
    close = order(p, serial=3, side=Side.SELL, price="98", reduce_only=True)
    row = engine.book_matched(
        close, replace(matched(close, ref="close", price="99", final=True), maker=False)
    )
    assert engine.quantity == 0
    assert Fraction(row.fills[0].realized_pnl) == Fraction(-112_345, 100_000)
    assert Fraction(engine.wallet) == Fraction(9_999_880_702_531, 100_000_000)


def test_matched_inverse_fills_use_original_coin_accounting() -> None:
    p = external_profile(inverse=True)
    engine, _ = core(p)
    entry = order(p, quantity="2", price="101")
    engine.book_matched(entry, matched(entry, price="100", quantity="2"))
    assert Fraction(engine.fills[0].commission) == Fraction(1, 2500)
    assert Fraction(engine.wallet) == Fraction(249_999_999, 2500)
    close = order(p, serial=2, quantity="2", side=Side.SELL, price="199", reduce_only=True)
    row = engine.book_matched(
        close, matched(close, ref="inverse-close", price="200", quantity="2", final=True)
    )
    assert engine.quantity == 0
    assert row.fills[0].realized_pnl == 1
    assert Fraction(engine.wallet) == Fraction(500_004_997, 5000)


def test_external_orders_are_not_placed_or_amended_via_regular_matcher() -> None:
    p = external_profile()
    engine, _ = core(p)
    request = order(p, quantity="2", price="101")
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
    request = order(p, quantity="2", price="101")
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
    request = order(p, quantity="2", price="101")
    original = matched(request)
    engine.book_matched(request, original)
    snapshot = engine.export_state()
    other = order(p, serial=2, quantity="2", price="101")
    with pytest.raises(ValueError, match="dispatch"):
        engine.book_matched(other, original)
    assert engine.export_state() == snapshot
    with pytest.raises(ValueError, match="identity changed"):
        engine.book_matched(other, replace(original, dispatch_key=other.dispatch_key))
    assert engine.export_state() == snapshot
