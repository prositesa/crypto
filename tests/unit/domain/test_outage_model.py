"""FN24/FN25 boot and outage data contracts; all timestamps, ids and prices are synthetic.

The local times follow the plan's order: ALIVE_MS (alive.ts) <= CONTAINER_MS <= START_MS (this
process started, FN24's "now") <= PROTECTED_MS (S7) <= RECOVERED_MS (S11).
"""

import ast
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import ValidationError

from tests.conftest import PROJECT_ROOT
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exec_ids import Ownership
from trader_domain.outage_model import (
    CLOCK_SKEW_TOLERANCE_MS,
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
    PositionState,
    ProtectionState,
    classify_boot,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    MarginType,
    OrderSide,
    VenueFill,
    VenueIncome,
    VenuePosition,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId, venue_of

D = Decimal
BOOT_A = "123e4567-e89b-12d3-a456-426614174000"
BOOT_B = "123e4567-e89b-12d3-a456-426614174001"

ALIVE_MS = 1_800_000_000_000
CONTAINER_MS = ALIVE_MS + 30_000
START_MS = ALIVE_MS + 60_000
PROTECTED_MS = START_MS + 5_000
RECOVERED_MS = START_MS + 8_000
WINDOW = OutageWindow(start_ms=ALIVE_MS, end_ms=START_MS)
FLOOR_MS = ALIVE_MS - 10_000 - CLOCK_SKEW_TOLERANCE_MS

USD_M = ContractVenue.USD_M
BYBIT = ContractVenue.BYBIT_LINEAR
SYMBOLS = {
    ContractVenue.USD_M: "BTCUSDT",
    ContractVenue.COIN_M: "BTCUSD_PERP",
    ContractVenue.BYBIT_LINEAR: "BTCUSDT",
    ContractVenue.OKX_SWAP: "BTC-USDT-SWAP",
    ContractVenue.KRAKEN_PF: "PF_XBTUSD",
}
FILL_OWNER = {
    OutageEventKind.FILL: Ownership.OWN,
    OutageEventKind.STOP_HIT: Ownership.OWN,
    OutageEventKind.TAKE_PROFIT: Ownership.OWN,
    OutageEventKind.TRAILING: Ownership.OWN,
    OutageEventKind.LIQUIDATION: Ownership.EXCHANGE_LIQUIDATION,
    OutageEventKind.ADL: Ownership.EXCHANGE_ADL,
    OutageEventKind.DELIVERY_SETTLEMENT: Ownership.EXCHANGE_SETTLEMENT,
    OutageEventKind.EXTERNAL_CLOSE: Ownership.FOREIGN,
}


def _scope(segment: ContractVenue = USD_M, book: RiskBook = RiskBook.LIVE) -> VenueScope:
    return VenueScope(book=book, venue_id=venue_of(segment), segment=segment)


def _position_values(
    segment: ContractVenue = USD_M,
    *,
    book: RiskBook = RiskBook.LIVE,
    symbol: str | None = None,
    **changes: object,
) -> dict[str, Any]:
    values: dict[str, Any] = {
        "scope": _scope(segment, book),
        "key": InstrumentKey(segment, symbol or SYMBOLS[segment]),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "signed_quantity": D("0.5"),
        "qty_unit": quantity_unit_of(segment),
        "entry_price": D("40000"),
        "mark_price": D("41000"),
        "liquidation_price": D("20000"),
        "leverage": 5,
        "margin_type": MarginType.ISOLATED,
        "margin_asset": "USDT",
        "unrealized_pnl": D("500"),
        "update_time_ms": ALIVE_MS,
    }
    values.update(changes)
    return values


def _venue_position(segment: ContractVenue = USD_M, **changes: Any) -> VenuePosition:
    return VenuePosition.model_validate(_position_values(segment, **changes))


def _position(
    protection: ProtectionState = ProtectionState.VERIFIED,
    *,
    verified_at_ms: int = PROTECTED_MS,
    **position: Any,
) -> PositionState:
    return PositionState(
        position=_venue_position(**position),
        protection=protection,
        verified_at_ms=verified_at_ms if protection is ProtectionState.VERIFIED else None,
    )


def _fill(
    *,
    trade_id: str = "7001",
    at: int = START_MS,
    ownership: Ownership = Ownership.OWN,
    segment: ContractVenue = USD_M,
    symbol: str | None = None,
    book: RiskBook = RiskBook.LIVE,
) -> VenueFill:
    return VenueFill(
        scope=_scope(segment, book),
        key=InstrumentKey(segment, symbol or SYMBOLS[segment]),
        trade_id=trade_id,
        order_id="9001",
        client_id=None,
        side=OrderSide.SELL,
        quantity=D("0.5"),
        price=D("39000"),
        commission=D("-0.01"),
        commission_asset="USDT",
        realized_pnl=D("-500"),
        event_time_ms=at,
        ownership=ownership,
    )


def _income(
    *, transaction_id: str = "5001", at: int = START_MS, income_type: str = "FUNDING_FEE"
) -> VenueIncome:
    return VenueIncome(
        scope=_scope(),
        key=InstrumentKey(USD_M, "BTCUSDT"),
        transaction_id=transaction_id,
        income_type=income_type,
        asset="USDT",
        amount=D("-1.25"),
        event_time_ms=at,
    )


def _event(kind: OutageEventKind, *, at: int = START_MS, trade_id: str = "7001") -> OutageEvent:
    if kind is OutageEventKind.FUNDING:
        return OutageEvent(kind=kind, fact=_income(transaction_id=trade_id, at=at))
    return OutageEvent(kind=kind, fact=_fill(trade_id=trade_id, at=at, ownership=FILL_OWNER[kind]))


def _record(**changes: Any) -> OutageRecord:
    values: dict[str, Any] = {"boot_class": BootClass.HOST_REBOOT, "window": WINDOW}
    values.update(changes)
    return OutageRecord(**values)


# --- boot class -------------------------------------------------------------------------------


def test_boot_classification_process_and_host() -> None:
    assert classify_boot(BOOT_A, BOOT_A) is BootClass.PROCESS_RESTART
    assert classify_boot(BOOT_A, BOOT_B) is BootClass.HOST_REBOOT


@pytest.mark.parametrize("bad", ["", "not-a-uuid", BOOT_A.upper(), 1, None])
def test_invalid_boot_ids_are_refused(bad: object) -> None:
    with pytest.raises(ValueError, match="previous_boot_id must be a canonical"):
        classify_boot(cast("Any", bad), BOOT_A)
    with pytest.raises(ValueError, match="current_boot_id must be a canonical"):
        classify_boot(BOOT_A, cast("Any", bad))


# --- the window -------------------------------------------------------------------------------


def test_window_is_closed_and_has_explicit_precision() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000, precision_s=10)
    assert window.duration_ms == 1_000
    assert window.precision_ms == 10_000
    assert window.contains(1_000)
    assert window.contains(2_000)
    assert not window.contains(999)
    assert not window.contains(2_001)


@pytest.mark.parametrize(
    ("start", "end", "precision", "message"),
    [
        (2_000, 1_000, 10, "after start_ms"),
        (1_000, 1_000, 10, "after start_ms"),
        (-1, 2_000, 10, "start_ms must be a non-negative native integer"),
        (True, 2_000, 10, "start_ms must be a non-negative native integer"),
        (1_000, -1, 10, "end_ms must be a non-negative native integer"),
        (1_000, 2_000, 0, "precision_s"),
        (1_000, 2_000, -10, "precision_s"),
        (1_000, 2_000, 10.0, "precision_s"),
        (1_000, 2_000, True, "precision_s"),
    ],
)
def test_window_refuses_reversed_empty_or_negative_time_and_bad_precision(
    start: object, end: object, precision: object, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        OutageWindow(
            start_ms=cast("Any", start), end_ms=cast("Any", end), precision_s=cast("Any", precision)
        )


# --- the plan's order of events ---------------------------------------------------------------


def test_record_follows_the_plan_order_of_events() -> None:
    backlog = OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="1", at=FLOOR_MS - 1))
    unprocessed = OutageEvent(
        kind=OutageEventKind.FILL, fact=_fill(trade_id="2", at=ALIVE_MS - 3_000)
    )
    stop = OutageEvent(
        kind=OutageEventKind.STOP_HIT, fact=_fill(trade_id="3", at=ALIVE_MS + 20_000)
    )
    funding = OutageEvent(kind=OutageEventKind.FUNDING, fact=_income(at=ALIVE_MS + 30_000))
    booting = OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="4", at=START_MS + 1_000))
    last = OutageEvent(
        kind=OutageEventKind.FILL,
        fact=_fill(trade_id="5", at=RECOVERED_MS + CLOCK_SKEW_TOLERANCE_MS),
    )
    events = (backlog, unprocessed, stop, funding, booting, last)
    before = _position(verified_at_ms=ALIVE_MS - 5_000)
    record = _record(
        nvme_wait_ms=4_000,
        container_start_ms=CONTAINER_MS,
        protected_ms=PROTECTED_MS,
        recovered_ms=RECOVERED_MS,
        gap_events=events,
        positions_before=(before,),
        positions_after=(
            _position(verified_at_ms=START_MS),
            _position(segment=BYBIT, verified_at_ms=RECOVERED_MS),
        ),
    )
    assert record.window.duration_ms == START_MS - ALIVE_MS
    assert record.is_recovered
    assert record.all_protected
    assert record.protected_in(RiskBook.LIVE)
    assert record.gap_events == events
    assert record.positions_before == (before,)
    assert record.backlog_floor_exch_ms == FLOOR_MS
    assert record.backlog_events == (backlog,)
    assert stop.at_exch_ms == ALIVE_MS + 20_000
    assert stop.scope == _scope()
    assert stop.key == InstrumentKey(USD_M, "BTCUSDT")
    assert isinstance(stop.fact, VenueFill)
    assert stop.fact.quantity == D("0.5")
    assert isinstance(funding.fact, VenueIncome)
    assert funding.fact.amount == D("-1.25")


def test_record_written_at_process_start_has_explicit_unknowns() -> None:
    unknown = _record(boot_class=BootClass.PROCESS_RESTART)
    assert not unknown.is_recovered
    assert not unknown.all_protected
    assert not unknown.protected_in(RiskBook.LIVE)
    assert unknown.backlog_events is None
    flat = _record(positions_after=(), gap_events=())
    assert flat.all_protected
    assert flat.protected_in(RiskBook.LIVE)
    assert flat.backlog_events == ()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {"container_start_ms": ALIVE_MS - 1},
            "container_start_ms must be inside the outage window",
        ),
        (
            {"container_start_ms": START_MS + 1},
            "container_start_ms must be inside the outage window",
        ),
        ({"container_start_ms": -1}, "container_start_ms must be a non-negative native integer"),
        ({"protected_ms": START_MS - 1}, "protected_ms cannot precede this process start"),
        ({"recovered_ms": START_MS - 1}, "recovered_ms cannot precede this process start"),
        ({"recovered_ms": ALIVE_MS}, "recovered_ms cannot precede this process start"),
        ({"protected_ms": -1}, "protected_ms must be a non-negative native integer"),
        ({"recovered_ms": True}, "recovered_ms must be a non-negative native integer"),
        (
            {"protected_ms": PROTECTED_MS, "recovered_ms": PROTECTED_MS - 1},
            "recovered_ms cannot precede protected_ms",
        ),
        ({"nvme_wait_ms": -1}, "nvme_wait_ms must be a non-negative native integer"),
        ({"nvme_wait_ms": True}, "nvme_wait_ms must be a non-negative native integer"),
    ],
)
def test_record_times_outside_the_plan_order_are_refused(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _record(**changes)


def test_record_time_boundaries_are_inclusive() -> None:
    for container in (ALIVE_MS, START_MS):
        assert _record(container_start_ms=container).container_start_ms == container
    edge = _record(container_start_ms=START_MS, protected_ms=START_MS, recovered_ms=START_MS)
    assert edge.is_recovered


# --- stale protection evidence ----------------------------------------------------------------


def test_evidence_from_the_crashed_process_is_stale_after_a_process_restart() -> None:
    """Probe P4: the old core may run up to precision after alive.ts; it never proves recovery."""
    for stale in (ALIVE_MS + 5_000, START_MS - 1):
        with pytest.raises(ValueError, match="cannot precede this process start"):
            _record(
                boot_class=BootClass.PROCESS_RESTART,
                positions_after=(_position(verified_at_ms=stale),),
            )
    fresh = _record(
        boot_class=BootClass.PROCESS_RESTART, positions_after=(_position(verified_at_ms=START_MS),)
    )
    assert fresh.all_protected


def test_an_unverified_row_does_not_hide_a_later_stale_row() -> None:
    with pytest.raises(ValueError, match="cannot precede this process start"):
        _record(
            positions_after=(
                _position(ProtectionState.UNKNOWN),
                _position(segment=BYBIT, verified_at_ms=START_MS - 1),
            )
        )


def test_protection_evidence_cannot_postdate_recovery() -> None:
    with pytest.raises(ValueError, match=r"verified_at_ms cannot be after recovered_ms"):
        _record(
            recovered_ms=RECOVERED_MS,
            positions_after=(_position(verified_at_ms=RECOVERED_MS + 1),),
        )
    edge = _record(
        recovered_ms=RECOVERED_MS, positions_after=(_position(verified_at_ms=RECOVERED_MS),)
    )
    assert edge.all_protected
    unbounded = _record(positions_after=(_position(verified_at_ms=RECOVERED_MS + 1),))
    assert unbounded.all_protected


# --- protection verdicts ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "state", [ProtectionState.PENDING, ProtectionState.UNKNOWN, ProtectionState.MISSING]
)
def test_every_after_position_must_be_verified(state: ProtectionState) -> None:
    record = _record(positions_after=(_position(), _position(state, segment=BYBIT)))
    assert not record.all_protected
    assert not record.protected_in(RiskBook.LIVE)


def test_protection_is_judged_per_book() -> None:
    record = _record(
        positions_after=(_position(), _position(ProtectionState.MISSING, book=RiskBook.PAPER))
    )
    assert not record.all_protected
    assert record.protected_in(RiskBook.LIVE)
    assert not record.protected_in(RiskBook.PAPER)
    assert record.protected_in(RiskBook.SIMULATION)
    with pytest.raises(ValueError, match="book must be a RiskBook"):
        record.protected_in(cast("Any", "LIVE"))


# --- position identity ------------------------------------------------------------------------


def test_positions_are_keyed_by_book_venue_segment_and_instrument() -> None:
    """Probe P7: Binance and Bybit both list BTCUSDT; LIVE and PAPER are separate books."""
    binance = _position()
    bybit = _position(segment=BYBIT)
    paper = _position(book=RiskBook.PAPER)
    record = _record(
        positions_before=(binance, bybit, paper), positions_after=(binance, bybit, paper)
    )
    assert binance.identity == (_scope(), InstrumentKey(USD_M, "BTCUSDT"))
    assert bybit.position.scope.venue_id is VenueId.BYBIT
    assert paper.position.scope.book is RiskBook.PAPER
    assert binance.position.qty_unit is quantity_unit_of(USD_M)
    assert record.all_protected
    for name in ("positions_before", "positions_after"):
        with pytest.raises(ValueError, match=f"{name} must not repeat"):
            _record(**{name: (binance, bybit, _position(verified_at_ms=RECOVERED_MS))})


@pytest.mark.parametrize("segment", list(SYMBOLS))
def test_every_listing_segment_keeps_its_native_symbol_and_unit(segment: ContractVenue) -> None:
    row = _position(segment=segment)
    assert row.position.key == InstrumentKey(segment, SYMBOLS[segment])
    assert row.position.qty_unit is quantity_unit_of(segment)


def test_a_non_ascii_binance_symbol_is_a_position() -> None:
    """Probe P8 and BX-ENV-07: Binance lists USD-M perpetuals named in Chinese."""
    row = _position(symbol="币安人生USDT")
    assert row.position.key.symbol == "币安人生USDT"
    assert _record(positions_after=(row, _position())).all_protected


# --- position validation ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"signed_quantity": D(0)}, "a flat row is not a position"),
        ({"entry_price": D(0)}, "entry_price must be above zero"),
        ({"mark_price": D(0)}, "mark_price"),
        ({"mark_price": D("-1")}, "mark_price"),
        ({"signed_quantity": D("NaN")}, "signed_quantity"),
        ({"qty_unit": quantity_unit_of(ContractVenue.COIN_M)}, "quantity unit"),
    ],
)
def test_position_values_are_checked(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _position(**changes)


def test_a_position_snapshot_is_revalidated() -> None:
    forged = VenuePosition.model_construct(
        **_position_values(qty_unit=quantity_unit_of(ContractVenue.COIN_M))
    )
    with pytest.raises(ValidationError, match="quantity unit"):
        PositionState(position=forged, protection=ProtectionState.UNKNOWN)


def test_unknown_prices_and_a_short_position_are_kept() -> None:
    row = _position(
        ProtectionState.UNKNOWN, entry_price=None, mark_price=None, signed_quantity=D("-2")
    )
    assert row.position.entry_price is None
    assert row.position.signed_quantity == D("-2")


@pytest.mark.parametrize(
    ("protection", "verified_at_ms", "message"),
    [
        (ProtectionState.VERIFIED, None, "VERIFIED protection requires verified_at_ms"),
        (ProtectionState.PENDING, PROTECTED_MS, "only VERIFIED protection carries"),
        (ProtectionState.MISSING, PROTECTED_MS, "only VERIFIED protection carries"),
        (ProtectionState.VERIFIED, -1, "verified_at_ms must be a non-negative native integer"),
        (ProtectionState.VERIFIED, True, "verified_at_ms must be a non-negative native integer"),
        ("VERIFIED", None, "protection must be a ProtectionState"),
        ("VERIFIED", PROTECTED_MS, "protection must be a ProtectionState"),
    ],
)
def test_protection_evidence_shape(
    protection: object, verified_at_ms: object, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        PositionState(
            position=_venue_position(),
            protection=cast("Any", protection),
            verified_at_ms=cast("Any", verified_at_ms),
        )


def test_a_position_needs_the_native_snapshot() -> None:
    with pytest.raises(ValueError, match="position must be a VenuePosition"):
        PositionState(position=cast("Any", _position_values()), protection=ProtectionState.UNKNOWN)


# --- gap events -------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(OutageEventKind))
def test_every_event_kind_carries_its_native_fact(kind: OutageEventKind) -> None:
    event = _event(kind)
    assert event.kind is kind
    assert event.scope == _scope()
    assert event.key == InstrumentKey(USD_M, "BTCUSDT")
    assert event.at_exch_ms == START_MS
    assert _record(gap_events=(event,)).gap_events == (event,)


def test_delivery_settlement_may_be_an_income_row() -> None:
    row = _income(income_type="DELIVERED_SETTELMENT")
    event = OutageEvent(kind=OutageEventKind.DELIVERY_SETTLEMENT, fact=row)
    assert event.fact == row
    assert event.identity == ("INCOME", _scope(), row.key, row.income_type, row.transaction_id)


@pytest.mark.parametrize(
    ("kind", "fact", "message"),
    [
        (OutageEventKind.LIQUIDATION, _fill(), "cannot be a fill owned OWN"),
        (OutageEventKind.ADL, _fill(ownership=Ownership.EXCHANGE_LIQUIDATION), "cannot be a fill"),
        (OutageEventKind.EXTERNAL_CLOSE, _fill(), "cannot be a fill owned OWN"),
        (OutageEventKind.DELIVERY_SETTLEMENT, _fill(), "cannot be a fill owned OWN"),
        (OutageEventKind.STOP_HIT, _fill(ownership=Ownership.FOREIGN), "cannot be a fill"),
        (OutageEventKind.TAKE_PROFIT, _fill(ownership=Ownership.FOREIGN), "cannot be a fill"),
        (OutageEventKind.TRAILING, _fill(ownership=Ownership.FOREIGN), "cannot be a fill"),
        (OutageEventKind.FILL, _fill(ownership=Ownership.EXCHANGE_ADL), "cannot be a fill"),
        (OutageEventKind.FUNDING, _fill(), "a FUNDING event cannot be a fill"),
        (OutageEventKind.STOP_HIT, _income(), "a STOP_HIT event cannot be an income row"),
        (OutageEventKind.LIQUIDATION, _income(), "cannot be an income row"),
        ("FILL", _fill(), "kind must be an OutageEventKind"),
        (OutageEventKind.FILL, _position_values(), "fact must be a VenueFill or a VenueIncome"),
    ],
)
def test_event_kind_and_native_fact_must_agree(kind: object, fact: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        OutageEvent(kind=cast("Any", kind), fact=cast("Any", fact))


def test_a_foreign_fill_is_an_external_fill() -> None:
    event = OutageEvent(kind=OutageEventKind.FILL, fact=_fill(ownership=Ownership.FOREIGN))
    assert isinstance(event.fact, VenueFill)
    assert event.fact.ownership is Ownership.FOREIGN


def test_an_event_fact_is_revalidated() -> None:
    values = {name: getattr(_fill(), name) for name in VenueFill.model_fields}
    forged = VenueFill.model_construct(**{**values, "quantity": D(0)})
    with pytest.raises(ValidationError, match="quantity"):
        OutageEvent(kind=OutageEventKind.FILL, fact=forged)
    income = {name: getattr(_income(), name) for name in VenueIncome.model_fields}
    forged_income = VenueIncome.model_construct(**{**income, "event_time_ms": -1})
    with pytest.raises(ValidationError, match="event_time_ms"):
        OutageEvent(kind=OutageEventKind.FUNDING, fact=forged_income)


def test_one_exchange_fact_is_one_event() -> None:
    fill = _fill()
    with pytest.raises(ValueError, match="must not repeat one exchange fact"):
        _record(
            gap_events=(
                OutageEvent(kind=OutageEventKind.FILL, fact=fill),
                OutageEvent(kind=OutageEventKind.STOP_HIT, fact=fill),
            )
        )
    with pytest.raises(ValueError, match="must not repeat one exchange fact"):
        _record(gap_events=(_event(OutageEventKind.FUNDING), _event(OutageEventKind.FUNDING)))
    distinct = (
        OutageEvent(kind=OutageEventKind.FILL, fact=fill),
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(segment=BYBIT)),
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(book=RiskBook.PAPER)),
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(symbol="ETHUSDT")),
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="7002")),
        OutageEvent(kind=OutageEventKind.FUNDING, fact=_income(transaction_id="7001")),
    )
    assert _record(gap_events=distinct).gap_events == distinct


def test_gap_events_are_dated_on_the_exchange_clock() -> None:
    """Probe P3: an unprocessed fill before alive.ts is kept, never refused."""
    early = (
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="1", at=FLOOR_MS - 1)),
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="2", at=FLOOR_MS)),
        OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="3", at=ALIVE_MS - 3_000)),
    )
    record = _record(gap_events=early)
    assert record.backlog_events == early[:1]
    late = OutageEvent(kind=OutageEventKind.FILL, fact=_fill(trade_id="9", at=RECOVERED_MS * 2))
    assert _record(gap_events=(late,)).backlog_events == ()
    edge = _event(OutageEventKind.FILL, at=RECOVERED_MS + CLOCK_SKEW_TOLERANCE_MS)
    assert _record(recovered_ms=RECOVERED_MS, gap_events=(edge,)).is_recovered
    beyond = _event(OutageEventKind.FILL, at=RECOVERED_MS + CLOCK_SKEW_TOLERANCE_MS + 1)
    with pytest.raises(ValueError, match="cannot postdate recovered_ms"):
        _record(recovered_ms=RECOVERED_MS, gap_events=(beyond,))


def test_gap_events_are_chronological_and_may_share_a_moment() -> None:
    first = _event(OutageEventKind.FILL, trade_id="1", at=ALIVE_MS + 1)
    same = _event(OutageEventKind.FUNDING, trade_id="2", at=ALIVE_MS + 1)
    assert _record(gap_events=(first, same)).gap_events == (first, same)
    earlier = _event(OutageEventKind.FILL, trade_id="3", at=ALIVE_MS)
    with pytest.raises(ValueError, match="chronologically ordered"):
        _record(gap_events=(first, earlier))


# --- shapes -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"boot_class": "HOST_REBOOT"}, "boot_class must be a BootClass"),
        ({"window": (ALIVE_MS, START_MS)}, "window must be an OutageWindow"),
        ({"gap_events": [_event(OutageEventKind.FILL)]}, "gap_events must be a tuple"),
        ({"gap_events": (_fill(),)}, "gap_events must contain only OutageEvent rows"),
        ({"positions_before": [_position()]}, "positions_before must be a tuple"),
        ({"positions_after": [_position()]}, "positions_after must be a tuple"),
        ({"positions_before": (_venue_position(),)}, "positions_before must contain only"),
        ({"positions_after": (_venue_position(),)}, "positions_after must contain only"),
    ],
)
def test_record_shapes_are_checked(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _record(**changes)


def test_outage_model_imports_only_stdlib_and_the_l0_venue_vocabulary() -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / "outage_model.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported <= {
        "re",
        "dataclasses",
        "enum",
        "types",
        "typing",
        "trader_domain.exec_ids",
        "trader_domain.risk_intent",
        "trader_domain.venue_models",
        "trader_domain.venues",
    }
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )
