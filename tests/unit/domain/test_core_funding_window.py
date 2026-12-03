"""Original native H6 booking over a finite, explicitly covered fixture tape.

Coverage is an input of this unit contract; source/application producer wiring
and real PAPER custody remain separate acceptance obligations. No source hash
or this fixture's type is execution authority.
"""

import hashlib
from dataclasses import asdict, replace
from decimal import Decimal, localcontext
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_records import plain_object
from trader_domain.venue_content import core_content
from trader_domain.venue_core import CoreIncome, CoreSnapshot, CoreTrade, VenueCore
from trader_domain.venue_funding_policy import FundingPolicy
from trader_domain.venue_funding_source import (
    CoreFundingAppliedCut,
    CoreFundingCoverage,
    CoreFundingGapHistory,
    CoreFundingRatePoint,
    CoreFundingSource,
    FundingSourceUnavailableError,
)
from trader_domain.venue_profile import VenueProfile

D = Decimal
_SECOND = 1_000_000_000
_FUNDING = NOW + 30 * _SECOND
_LAST = _FUNDING + 15 * _SECOND


def _native(*, inverse: bool = False) -> tuple[VenueCore, ManualClock, list[object]]:
    original = profile(inverse=inverse, fee="0")
    selected = VenueProfile.model_validate(
        {**dict(original), "maker_queue": QueuePolicy("STRESS", D(1), original.quantity_step)},
        strict=True,
    )
    engine, clock = core(selected)
    return engine, clock, []


def _fill(
    engine: VenueCore,
    clock: ManualClock,
    tape: list[object],
    *,
    at: int,
    side: Side,
    quantity: str,
    sequence: int,
) -> None:
    clock.advance_ns(at - 1 - clock.now_utc_ns())
    observed = frame(sequence=sequence, now=clock.now_utc_ns())
    engine.observe(observed, book_sequence=sequence)
    tape.append(asdict(observed))
    price = "99" if side is Side.BUY else "101"
    accepted = engine.accept(
        order(
            engine.profile,
            serial=sequence,
            quantity=quantity,
            side=side,
            price=price,
            tif=TimeInForce.GTX,
        )
    )
    assert accepted.fills == ()
    clock.advance_ns(2)
    trade = CoreTrade(
        sequence=sequence,
        event_utc_ns=at,
        price=D("98.99") if side is Side.BUY else D("101.01"),
        quantity=D(1000),
        aggressor=Side.SELL if side is Side.BUY else Side.BUY,
        source_event_ref=f"native-fixture:trade:{sequence}",
        available_utc_ns=clock.now_utc_ns(),
    )
    tape.append(asdict(trade))
    engine.observe_trade(trade)
    assert engine.orders[accepted.order_id].executed_quantity == D(quantity)


def _covered(engine: VenueCore, clock: ManualClock, tape: list[object]) -> CoreFundingAppliedCut:
    engine.advance()
    snapshot = engine.export_state()
    assert snapshot.genesis_utc_ns is not None
    digest = hashlib.sha256(canonical_bytes(plain_object({"events": tuple(tape)}))).hexdigest()
    return CoreFundingAppliedCut(
        key=engine.profile.key,
        processed_ns=clock.now_utc_ns(),
        source_ref="native-fixture:drained-tape",
        source_available_ns=clock.now_utc_ns(),
        fill_count=len(snapshot.fills),
        income_count=len(snapshot.income),
        book_sequence=snapshot.book_sequence,
        trade_sequence=snapshot.trade_sequence,
        coverage=(
            CoreFundingCoverage(
                key=engine.profile.key,
                first_ns=NOW,
                end_ns=_LAST + 1,
                available_ns=clock.now_utc_ns(),
                source_ref="native-fixture:declared-range",
                source_sha256=digest,
            ),
        ),
    )


def _source(engine: VenueCore, *, rate: str = "-0.001") -> CoreFundingSource:
    return CoreFundingSource(
        transaction_id="original-funding-event",
        key=engine.profile.key,
        policy=FundingPolicy(
            model_version="H6-MAX-PER-DIRECTION-V1", profile="STRESS", boundary_ns=15 * _SECOND
        ),
        funding_ns=_FUNDING,
        rate_available_ns=_FUNDING,
        rate_source_ref="native-fixture:funding-row",
        history_rate=D(rate),
        gap_history=None,
        mark_price=D(100),
        mark_event_ns=_FUNDING,
        mark_available_ns=_FUNDING,
        mark_source="HISTORY_ROW",
        mark_source_ref="native-fixture:historical-funding-mark",
    )


def _position_tape(*, inverse: bool = False) -> tuple[VenueCore, ManualClock, list[object]]:
    engine, clock, tape = _native(inverse=inverse)
    for sequence, (offset, side, quantity) in enumerate(
        [
            (-20, Side.BUY, "2"),
            (-10, Side.BUY, "3"),
            (-5, Side.SELL, "4"),
            (1, Side.BUY, "2"),
            (5, Side.SELL, "3"),
            (10, Side.SELL, "4"),
            (15, Side.BUY, "4"),
        ],
        start=1,
    ):
        _fill(
            engine,
            clock,
            tape,
            at=_FUNDING + offset * _SECOND,
            side=side,
            quantity=quantity,
            sequence=sequence,
        )
    assert engine.quantity == 0
    return engine, clock, tape


def test_actual_largest_direction_is_charged_once_even_after_native_close() -> None:
    engine, clock, tape = _position_tape()
    before = engine.wallet
    source, applied = _source(engine), _covered(engine, clock, tape)
    row = engine.funding_window(source, applied, checkpoint=lambda: None)
    assert row.amount == D("-0.9")
    assert engine.wallet == before - D("0.9")
    assert row.utc_ns == clock.now_utc_ns() == _LAST + 1
    assert row.fill_count_at_income == 7
    assert row.funding_settlement is not None
    assert row.funding_settlement.source.funding_ns == _FUNDING
    assert row.funding_settlement.exposure.long_max == 5
    assert row.funding_settlement.exposure.short_max == 4
    assert row.funding_settlement.exposure.long_max_fill_prefixes == (2,)
    assert row.funding_settlement.exposure.short_max_fill_prefixes == (6,)
    assert row.funding_settlement.long_amount == D("-0.5")
    assert row.funding_settlement.short_amount == D("-0.4")
    assert len(engine.income) == 1
    with pytest.raises(ValueError, match="twice"):
        engine.funding_window(source, applied, checkpoint=lambda: None)


@pytest.mark.parametrize("offset", [-15, 15])
def test_both_original_window_endpoints_include_actual_open_quantity(offset: int) -> None:
    engine, clock, tape = _native()
    _fill(
        engine, clock, tape, at=_FUNDING + offset * _SECOND, side=Side.BUY, quantity="2", sequence=1
    )
    clock.advance_ns(max(0, _LAST + 1 - clock.now_utc_ns()))
    row = engine.funding_window(
        _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert row.amount == D("-0.2")


@pytest.mark.parametrize("offset", [-16, 16])
def test_position_never_open_in_the_window_is_not_a_fabricated_charge(offset: int) -> None:
    engine, clock, tape = _native()
    if offset < 0:
        _fill(
            engine, clock, tape, at=_FUNDING - 20 * _SECOND, side=Side.BUY, quantity="2", sequence=1
        )
        _fill(
            engine,
            clock,
            tape,
            at=_FUNDING + offset * _SECOND,
            side=Side.SELL,
            quantity="2",
            sequence=2,
        )
    else:
        _fill(
            engine,
            clock,
            tape,
            at=_FUNDING + offset * _SECOND,
            side=Side.BUY,
            quantity="2",
            sequence=1,
        )
    clock.advance_ns(max(0, _LAST + 1 - clock.now_utc_ns()))
    row = engine.funding_window(
        _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert row.amount == 0


@pytest.mark.parametrize("rate", ["-0.003", "0.003"])
def test_favorable_original_rate_never_creates_a_stress_credit(rate: str) -> None:
    engine, clock, tape = _position_tape()
    row = engine.funding_window(
        _source(engine, rate=rate), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert row.amount == D("-2.7")


@pytest.mark.parametrize("missing", ["coverage", "prefix", "genesis", "future-coverage"])
def test_source_read_or_unmatched_prefix_never_closes_a_funding_window(missing: str) -> None:
    engine, clock, tape = _position_tape()
    applied = _covered(engine, clock, tape)
    if missing == "coverage":
        applied = applied.model_copy(update={"coverage": ()})
    elif missing == "prefix":
        # A real later native effect changes the physical prefix after this cut.
        _fill(
            engine, clock, tape, at=_FUNDING + 16 * _SECOND, side=Side.BUY, quantity="1", sequence=8
        )
    elif missing == "genesis":
        original = replace(engine.export_state(), genesis_utc_ns=None)
        engine = VenueCore.restore_snapshot(
            original,
            clock,
            initial_wallet=D(100000),
            initial_collateral=D(10000),
            initial_leverage=10,
        )
    else:
        coverage = applied.coverage[0].model_copy(update={"available_ns": clock.now_utc_ns() + 1})
        applied = applied.model_copy(update={"coverage": (coverage,)})
    before = engine.export_state()
    with pytest.raises(ValueError, match="funding"):
        engine.funding_window(_source(engine), applied, checkpoint=lambda: None)
    assert engine.export_state() == before


def test_unknown_original_fill_time_is_not_replaced_by_its_posting_clock() -> None:
    engine, clock, tape = _native()
    observed = frame()
    engine.observe(observed, book_sequence=1)
    engine.accept(order(engine.profile))
    tape.append(asdict(observed))
    assert engine.fills[0].execution_times is None
    clock.advance_ns(_LAST + 1 - clock.now_utc_ns())
    before = engine.export_state()
    with pytest.raises(ValueError, match="economic/availability"):
        engine.funding_window(
            _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
        )
    assert engine.export_state() == before


def test_economic_t_is_independent_of_late_original_available_and_posting_time() -> None:
    engine, clock, tape = _native()
    _fill(engine, clock, tape, at=_FUNDING - 10 * _SECOND, side=Side.BUY, quantity="3", sequence=1)
    clock.advance_ns(_LAST + 1000 - clock.now_utc_ns())
    source = _source(engine).model_copy(update={"mark_available_ns": clock.now_utc_ns()})
    row = engine.funding_window(source, _covered(engine, clock, tape), checkpoint=lambda: None)
    assert row.amount == D("-0.3")
    assert row.utc_ns == _LAST + 1000
    assert row.funding_settlement is not None
    assert row.funding_settlement.source.funding_ns == _FUNDING
    assert row.funding_settlement.source.mark_available_ns == _LAST + 1000


def test_original_outer_native_transaction_rolls_back_and_same_event_can_retry() -> None:
    engine, clock, tape = _position_tape()
    source, applied = _source(engine), _covered(engine, clock, tape)
    before = engine.export_state()

    def record_native() -> None:
        with engine.funding_transaction():
            engine.funding_window(source, applied, checkpoint=lambda: None)
            raise RuntimeError("original native recording failed")

    with pytest.raises(RuntimeError, match="original native recording failed"):
        record_native()
    assert engine.export_state() == before
    assert engine.funding_window(source, applied, checkpoint=lambda: None).amount == D("-0.9")


def test_original_deadline_checkpoint_aborts_before_any_native_money_effect() -> None:
    engine, clock, tape = _position_tape()
    before = engine.export_state()

    def stopped() -> None:
        raise TimeoutError("original immutable budget")

    with pytest.raises(TimeoutError, match="original immutable budget"):
        engine.funding_window(_source(engine), _covered(engine, clock, tape), checkpoint=stopped)
    assert engine.export_state() == before


def test_native_source_metadata_and_genesis_reopen_in_original_snapshot_codec(
    tmp_path: Path,
) -> None:
    engine, clock, tape = _position_tape()
    engine.funding_window(_source(engine), _covered(engine, clock, tape), checkpoint=lambda: None)
    codec = TypeAdapter(CoreSnapshot)
    path = tmp_path / "actual-native-funding.json"
    original = engine.export_state()
    path.write_bytes(codec.dump_json(original))
    loaded = codec.validate_json(path.read_bytes(), strict=True)
    restored = VenueCore.restore_snapshot(
        loaded, clock, initial_wallet=D(100000), initial_collateral=D(10000), initial_leverage=10
    )
    assert restored.export_state() == original
    assert restored.income[0].funding_settlement == engine.income[0].funding_settlement
    assert restored.export_state().genesis_utc_ns == NOW
    assert codec.dump_json(restored.export_state()) == path.read_bytes()


def test_base_original_funding_wire_and_legacy_absence_are_unchanged() -> None:
    engine, _ = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile))
    row = engine.funding("legacy-h6", D("0.001"), utc_ns=NOW)
    assert row.amount == D("-0.100")
    assert TypeAdapter(CoreIncome).dump_json(row) == (
        b'{"transaction_id":"legacy-h6","amount":"-0.100","utc_ns":1800000000000000000,'
        b'"income_type":"FUNDING_FEE","model_version":1,"calibration":"UNCALIBRATED"}'
    )
    assert row.funding_settlement is None
    assert engine.export_state().genesis_utc_ns is None
    assert "genesis_utc_ns" not in core_content(engine.export_state())
    assert "funding_settlement" not in core_content(row)
    assert core_content(row)["mark_state"] is None


def test_gap_uses_actual_thirty_day_rows_and_original_adverse_rate_selection() -> None:
    engine, clock, tape = _position_tape()
    applied = _covered(engine, clock, tape)
    first = _FUNDING - 30 * 86_400 * _SECOND
    coverage = CoreFundingCoverage(
        key=engine.profile.key,
        first_ns=first,
        end_ns=_FUNDING,
        available_ns=_FUNDING,
        source_ref="native-fixture:actual-thirty-day-source",
        source_sha256=hashlib.sha256(b"original bounded fixture funding rows").hexdigest(),
    )
    history = CoreFundingGapHistory(
        coverage=(coverage,),
        rows=(
            CoreFundingRatePoint(
                funding_ns=first,
                available_ns=first,
                rate=D("0.002"),
                source_ref="native-fixture:rate-first",
            ),
            CoreFundingRatePoint(
                funding_ns=_FUNDING - 1,
                available_ns=_FUNDING - 1,
                rate=D("-0.003"),
                source_ref="native-fixture:rate-last",
            ),
        ),
    )
    source = _source(engine).model_copy(update={"history_rate": None, "gap_history": history})
    income = engine.funding_window(source, applied, checkpoint=lambda: None)
    assert income.amount == D("-2.7")
    assert income.funding_settlement is not None
    retained = income.funding_settlement.source
    assert retained.input_sha256 == source.digest()
    assert retained.gap_history_sha256 == history.digest()
    assert retained.gap_history_coverage == history.coverage
    assert retained.gap_history_row_count == 2
    assert retained.gap_max_abs_rate == D("0.003")
    assert "gap_history" not in retained.model_dump(mode="python")
    assert "rows" not in retained.model_dump(mode="python")
    missing = history.model_copy(update={"coverage": ()})
    engine, clock, tape = _position_tape()
    source = _source(engine).model_copy(update={"history_rate": None, "gap_history": missing})
    with pytest.raises(ValueError, match="thirty-day coverage"):
        engine.funding_window(source, _covered(engine, clock, tape), checkpoint=lambda: None)


def test_clock_movement_keeps_an_actual_unchanged_drained_cut_without_retiming() -> None:
    engine, clock, tape = _position_tape()
    source, applied = _source(engine), _covered(engine, clock, tape)
    clock.advance_ns(123)
    row = engine.funding_window(source, applied, checkpoint=lambda: None)
    assert row.amount == D("-0.9")
    assert row.utc_ns == _LAST + 124
    assert row.funding_settlement is not None
    assert row.funding_settlement.applied == applied
    assert row.funding_settlement.applied.processed_ns == _LAST + 1


def test_a_caller_future_cut_does_not_replace_actual_native_processing() -> None:
    engine, clock, tape = _position_tape()
    applied = _covered(engine, clock, tape)
    clock.advance_ns(123)
    unapplied_time = applied.model_copy(update={"processed_ns": clock.now_utc_ns()})
    before = engine.export_state()
    with pytest.raises(ValueError, match="actual drained native financial prefix"):
        engine.funding_window(_source(engine), unapplied_time, checkpoint=lambda: None)
    assert engine.export_state() == before


def test_native_funding_components_ignore_the_ambient_decimal_precision() -> None:
    engine, clock, tape = _position_tape()
    source, applied = _source(engine), _covered(engine, clock, tape)
    with localcontext() as context:
        context.prec = 2
        row = engine.funding_window(source, applied, checkpoint=lambda: None)
    assert row.amount == D("-0.9")
    assert row.funding_settlement is not None
    assert row.funding_settlement.exposure.long_max == 5
    assert row.funding_settlement.exposure.short_max == 4


def test_same_original_funding_time_cannot_be_charged_with_another_transaction_label() -> None:
    engine, clock, tape = _position_tape()
    source = _source(engine)
    engine.funding_window(source, _covered(engine, clock, tape), checkpoint=lambda: None)
    before = engine.export_state()
    same_event = source.model_copy(update={"transaction_id": "same-event-another-label"})
    with pytest.raises(ValueError, match="original funding event cannot be booked twice"):
        engine.funding_window(same_event, _covered(engine, clock, tape), checkpoint=lambda: None)
    assert engine.export_state() == before


def test_original_inverse_contract_funding_stays_in_native_coin_units() -> None:
    engine, clock, tape = _position_tape(inverse=True)
    before = engine.wallet
    row = engine.funding_window(
        _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert engine.profile.margin_asset == "BTC"
    assert row.amount == D("-0.009")
    assert engine.wallet == before - D("0.009")


def test_historical_funding_mark_is_not_replaced_by_the_later_observed_book_mark() -> None:
    engine, clock, tape = _position_tape()
    clock.advance_ns(1)
    observed = frame(sequence=8, now=clock.now_utc_ns(), mark="110")
    engine.observe(observed, book_sequence=8)
    tape.append(asdict(observed))
    row = engine.funding_window(
        _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert engine.frame is not None
    assert engine.frame.mark_price == 110
    assert row.amount == D("-0.9")
    assert row.funding_settlement is not None
    assert row.funding_settlement.source.mark_price == 100


@pytest.mark.parametrize(
    ("first_offset", "second_offset", "ambiguous"), [(16, -10, True), (-16, -20, False)]
)
def test_actual_native_prefix_is_not_resorted_to_invent_window_exposure(
    first_offset: int, second_offset: int, ambiguous: bool
) -> None:
    engine, clock, tape = _native()
    observed = frame()
    engine.observe(observed, book_sequence=1)
    tape.append(asdict(observed))
    first = engine.accept(order(engine.profile, serial=1, price="99", tif=TimeInForce.GTX))
    second = engine.accept(order(engine.profile, serial=2, price="98", tif=TimeInForce.GTX))
    clock.advance_ns(_FUNDING + 20 * _SECOND - clock.now_utc_ns())
    first_trade = CoreTrade(
        1,
        _FUNDING + first_offset * _SECOND,
        D("98.99"),
        D(1000),
        Side.SELL,
        "native-fixture:first-late-print",
        available_utc_ns=clock.now_utc_ns(),
    )
    engine.observe_trade(first_trade)
    tape.append(asdict(first_trade))
    assert engine.orders[first.order_id].executed_quantity == 1
    assert engine.orders[second.order_id].executed_quantity == 0
    clock.advance_ns(_SECOND)
    second_trade = CoreTrade(
        2,
        _FUNDING + second_offset * _SECOND,
        D("97.99"),
        D(1000),
        Side.SELL,
        "native-fixture:second-late-print",
        available_utc_ns=clock.now_utc_ns() - 2 * _SECOND,
    )
    engine.observe_trade(second_trade)
    tape.append(asdict(second_trade))
    assert engine.orders[second.order_id].executed_quantity == 1
    assert engine.quantity == 2
    before = engine.export_state()
    source, applied = _source(engine), _covered(engine, clock, tape)
    if ambiguous:
        with pytest.raises(ValueError, match="original economic window order is ambiguous"):
            engine.funding_window(source, applied, checkpoint=lambda: None)
        assert engine.export_state() == before
    else:
        row = engine.funding_window(source, applied, checkpoint=lambda: None)
        assert row.amount == D("-0.2")
        assert row.funding_settlement is not None
        assert row.funding_settlement.exposure.long_max == 2


@pytest.mark.parametrize(
    "unavailable",
    ["future-rate", "future-mark", "missing-mark", "missing-mark-ref", "wrong-mark-time"],
)
def test_unknown_original_funding_operands_have_a_typed_no_money_result(unavailable: str) -> None:
    engine, clock, tape = _position_tape()
    updates: dict[str, object]
    if unavailable == "future-rate":
        updates = {"rate_available_ns": clock.now_utc_ns() + 1}
    elif unavailable == "future-mark":
        updates = {"mark_available_ns": clock.now_utc_ns() + 1}
    elif unavailable == "missing-mark":
        updates = {"mark_price": None}
    elif unavailable == "missing-mark-ref":
        updates = {"mark_source_ref": None}
    else:
        updates = {"mark_event_ns": _FUNDING + 1}
    source = _source(engine).model_copy(update=updates)
    applied = _covered(engine, clock, tape)
    before = engine.export_state()
    with pytest.raises(FundingSourceUnavailableError):
        engine.funding_window(source, applied, checkpoint=lambda: None)
    assert engine.export_state() == before


def test_all_native_maximum_prefix_ties_are_retained_without_multiple_charges() -> None:
    engine, clock, tape = _native()
    for sequence, (offset, side, quantity) in enumerate(
        [(-20, Side.BUY, "2"), (-10, Side.SELL, "1"), (-5, Side.BUY, "1"), (5, Side.SELL, "2")],
        start=1,
    ):
        _fill(
            engine,
            clock,
            tape,
            at=_FUNDING + offset * _SECOND,
            side=side,
            quantity=quantity,
            sequence=sequence,
        )
    clock.advance_ns(_LAST + 1 - clock.now_utc_ns())
    row = engine.funding_window(
        _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert row.amount == D("-0.2")
    assert row.fill_count_at_income == 4
    assert row.funding_settlement is not None
    assert row.funding_settlement.exposure.long_max == 2
    assert row.funding_settlement.exposure.long_max_fill_prefixes == (1, 3)
    assert row.funding_settlement.exposure.short_max_fill_prefixes == ()
    assert len(engine.income) == 1


def test_passive_event_and_receipt_clock_skew_does_not_invent_a_funding_refusal() -> None:
    engine, clock, tape = _native()
    observed = frame()
    engine.observe(observed, book_sequence=1)
    tape.append(asdict(observed))
    native = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    clock.advance_ns(_FUNDING + 1_000_000 - clock.now_utc_ns())
    trade = CoreTrade(
        1,
        _FUNDING,
        D("98.99"),
        D(1000),
        Side.SELL,
        "native-fixture:distinct-original-clocks",
        available_utc_ns=_FUNDING - 1_000_000,
    )
    engine.observe_trade(trade)
    tape.append(asdict(trade))
    original = engine.orders[native.order_id].fills[0]
    assert original.execution_times is not None
    assert original.execution_times.event_utc_ns == _FUNDING
    assert original.execution_times.available_utc_ns == _FUNDING - 1_000_000
    assert original.execution_times.posted_utc_ns == _FUNDING + 1_000_000
    clock.advance_ns(_LAST + 1 - clock.now_utc_ns())
    row = engine.funding_window(
        _source(engine), _covered(engine, clock, tape), checkpoint=lambda: None
    )
    assert row.amount == D("-0.2")
    assert engine.fills[0] == original
