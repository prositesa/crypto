"""Passive original print times persist without changing matching or financial results."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.paper_queue import QueuePolicy
from trader_domain.venue_core import (
    CoreExecutionTimes,
    CoreFill,
    CoreSnapshot,
    CoreTrade,
    VenueCore,
)
from trader_domain.venue_profile import VenueProfile

D = Decimal


def _profile() -> VenueProfile:
    original = profile()
    return VenueProfile.model_validate(
        {**dict(original), "maker_queue": QueuePolicy("BASE", D(1), D("0.001"))},
        strict=True,
    )


def _filled(*, available_ns: int | None, post_offset_ns: int = 41) -> tuple[VenueCore, ManualClock]:
    engine, clock = core(_profile())
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    request = order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX)
    accepted = engine.accept(request)
    assert not accepted.fills
    clock.advance_ns(post_offset_ns)
    engine.observe_trade(
        CoreTrade(
            7,
            NOW + 11,
            D(99),
            D(4),
            Side.SELL,
            "original:7",
            available_utc_ns=available_ns,
        )
    )
    return engine, clock


@pytest.mark.parametrize("post_offset_ns", [41, 83])
def test_actual_event_available_and_posting_domains_are_retained_separately(
    post_offset_ns: int,
) -> None:
    engine, _ = _filled(available_ns=NOW + 41, post_offset_ns=post_offset_ns)
    fill = engine.fills[0]
    assert fill.execution_times == CoreExecutionTimes(NOW + 11, NOW + 41, NOW + post_offset_ns)
    assert fill.utc_ns == NOW + post_offset_ns
    assert engine.fill_audits[0].execution_times is fill.execution_times
    assert engine.fill_audits[0].source_event_ref == "original:7"
    assert engine.fill_audits[0].trade_sequence == 7


def test_known_metadata_preserves_the_original_queue_fill_fee_and_money() -> None:
    known, _ = _filled(available_ns=NOW + 41)
    unknown, _ = _filled(available_ns=None)
    assert replace(known.fills[0], execution_times=None) == unknown.fills[0]
    assert replace(known.fill_audits[0], execution_times=None) == unknown.fill_audits[0]
    assert known.quantity == unknown.quantity == 1
    assert Fraction(known.fills[0].commission) == Fraction(99, 5000)
    assert Fraction(known.wallet) == Fraction(unknown.wallet) == Fraction(499_999_901, 5000)
    assert Fraction(known.collateral) == Fraction(unknown.collateral) == Fraction(49_999_901, 5000)
    assert known.entry_price == unknown.entry_price == 99


def test_original_snapshot_codec_reopens_actual_timing_metadata(tmp_path: Path) -> None:
    engine, clock = _filled(available_ns=NOW + 41)
    original = engine.export_state()
    codec = TypeAdapter(CoreSnapshot)
    data = codec.dump_json(original)
    path = tmp_path / "original-core-snapshot.json"
    path.write_bytes(data)
    loaded = codec.validate_json(path.read_bytes(), strict=True)
    reopened = VenueCore.restore_snapshot(
        loaded,
        clock,
        initial_wallet=D(100000),
        initial_collateral=D(10000),
        initial_leverage=10,
    )
    assert reopened.export_state() == original
    assert reopened.fills[0].execution_times == CoreExecutionTimes(NOW + 11, NOW + 41, NOW + 41)
    assert reopened.fill_audits[0].execution_times == reopened.fills[0].execution_times
    assert codec.dump_json(reopened.export_state()) == data


def test_old_model2_unknown_availability_stays_absent_through_the_existing_codec() -> None:
    engine, _ = _filled(available_ns=None)
    assert engine.fills[0].execution_times is None
    assert engine.fill_audits[0].execution_times is None
    codec = TypeAdapter(CoreSnapshot)
    original = codec.dump_json(engine.export_state())
    assert b'"execution_times"' not in original
    assert codec.dump_json(codec.validate_json(original, strict=True)) == original
    trade = CoreTrade(7, NOW + 11, D(99), D(4), Side.SELL, "original:7")
    trade_codec = TypeAdapter(CoreTrade)
    assert trade_codec.dump_json(trade) == (
        b'{"sequence":7,"event_utc_ns":1800000000000000011,"price":"99",'
        b'"quantity":"4","aggressor":"SELL","source_event_ref":"original:7"}'
    )


def test_legacy_model1_fill_retains_its_exact_original_json_bytes() -> None:
    codec = TypeAdapter(CoreFill)
    original = (
        b'{"order_id":"original-order","quantity":"1","price":"99","maker":true,'
        b'"commission":"0.0198","realized_pnl":"0","utc_ns":123,"liquidation":false,'
        b'"adl":false,"model_version":1,"calibration":"UNCALIBRATED",'
        b'"liquidation_reason":null,"liquidation_price_source":null,"gap_replay":false}'
    )
    fill = codec.validate_json(original, strict=True)
    assert fill.execution_times is None
    assert codec.dump_json(fill) == original


def test_book_only_model2_fill_does_not_infer_public_print_availability() -> None:
    engine, _ = core(_profile())
    engine.observe(frame(), book_sequence=500)
    filled = engine.accept(order(engine.profile))
    assert filled.fills[0].execution_times is None
    assert engine.fill_audits[0].execution_times is None
    assert filled.fills[0].price == 101


def test_passive_timestamp_data_adds_no_cross_domain_ordering_decision() -> None:
    times = CoreExecutionTimes(event_utc_ns=3, available_utc_ns=1, posted_utc_ns=2)
    assert (times.event_utc_ns, times.available_utc_ns, times.posted_utc_ns) == (3, 1, 2)


@pytest.mark.parametrize("bad_time", [-1, True])
def test_timestamp_data_uses_the_original_native_time_domain_validation(bad_time: int) -> None:
    with pytest.raises(ValueError, match="native nonnegative integer"):
        CoreExecutionTimes(event_utc_ns=bad_time, available_utc_ns=1, posted_utc_ns=2)
