"""Synthetic native economic DATA, never evidence of live ownership or restored inventory."""

import json
from dataclasses import replace
from decimal import Inexact, localcontext
from fractions import Fraction

import pytest

from trader_safebox.guard.closed_results import (
    AllocationHold,
    AllocatorState,
    ClosedFill,
    Funding,
    Instrument,
    apply_fill,
    apply_funding,
    apply_settlement,
    decode_state,
    encode_state,
    normalize_bybit_settlement,
    normalize_fill,
    normalize_funding,
    normalize_kraken_fill,
    normalize_kraken_funding,
)
from trader_safebox.wire import Family, Venue

F = Fraction


def instrument(venue: Venue, asset: str = "USDT") -> Instrument:
    return Instrument(
        venue=venue,
        segment="PUBLIC-LINEAR-PERP",
        symbol="BTC-" + asset,
        settle_asset=asset,
        quantity_multiplier=F(1),
        family=Family.CRYPTO_PERPETUAL,
    )


def fill(
    subject: Instrument,
    identity: str,
    quantity: str,
    price: str,
    fee: str,
    *,
    arming: bool = True,
) -> ClosedFill:
    return ClosedFill(
        instrument=subject,
        stream="PUBLIC-OWNED-EXECUTION",
        source_id=identity,
        utc_ns=int(identity),
        signed_qty=F(quantity),
        price=F(price),
        fee=F(fee),
        usd_price=F(1),
        arming=arming,
    )


@pytest.mark.parametrize("venue", list(Venue))
@pytest.mark.parametrize("asset", ["USDT", "USDC"])
def test_partial_net_and_immediate_fast_cash_reconcile_after_exact_checkpoint_restore(
    venue: Venue,
    asset: str,
) -> None:
    subject = instrument(venue, asset)
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        opened = apply_fill(
            AllocatorState(venue=venue, inventory_complete=True),
            fill(subject, "1", "3", "100", "-1.2"),
        )
        assert opened.closes == ()
        assert opened.fast_costs[0].net_usd == F("-1.2")
        funded = apply_funding(
            opened.state,
            Funding(
                instrument=subject,
                stream="PUBLIC-FUNDING",
                source_id="2",
                utc_ns=2,
                amount=F("-0.9"),
                usd_price=F(1),
            ),
        )
        assert funded.closes == ()
        assert funded.fast_costs[0].net_usd == F("-0.9")
        restored = decode_state(json.loads(json.dumps(encode_state(funded.state))))
        first = apply_fill(restored, fill(subject, "3", "-1", "90", "-0.3", arming=False))
        assert first.closes[0].net_usd == -11
        assert first.closes[0].fast_cash_usd == F("-10.3")
        assert first.state.positions[0].open_cost == F("-1.4")
        assert first.state.positions[0].signed_qty == 2
        replay = apply_fill(first.state, fill(subject, "3", "-1", "90", "-0.3", arming=False))
        assert replay.state == first.state
        assert replay.closes == ()
        assert replay.fast_costs == ()
        last = apply_fill(first.state, fill(subject, "4", "-2", "110", "-0.6"))
        assert last.state.positions == ()
        assert last.closes[0].net_usd == 18
        assert last.closes[0].fast_cash_usd == F("19.4")
        assert first.closes[0].net_usd + last.closes[0].net_usd == 7
        assert (
            sum(
                (
                    opened.fast_costs[0].net_usd,
                    funded.fast_costs[0].net_usd,
                    first.closes[0].fast_cash_usd or F(0),
                    last.closes[0].fast_cash_usd or F(0),
                ),
                F(0),
            )
            == 7
        )


def test_bybit_native_closed_net_does_not_subtract_paid_costs_twice() -> None:
    subject = instrument(Venue.BYBIT)
    opened = apply_fill(
        AllocatorState(venue=Venue.BYBIT, inventory_complete=True),
        fill(subject, "1", "3", "100", "-1.2"),
    )
    funded = apply_funding(
        opened.state,
        Funding(
            instrument=subject,
            stream="PUBLIC-FUNDING",
            source_id="2",
            utc_ns=2,
            amount=F("-0.9"),
            usd_price=F(1),
        ),
    )
    exit_fill = replace(
        fill(subject, "3", "-1", "90", "-0.3"),
        direct_closed_net=F(-11),
        closed_qty=F(1),
    )
    closed = apply_fill(funded.state, exit_fill)
    assert closed.closes[0].net_usd == -11
    assert closed.closes[0].fast_cash_usd == F("-10.3")
    assert closed.state.positions[0].open_cost == F("-1.4")


def test_sign_flip_splits_fee_and_original_fast_lineage_between_closed_and_open_quantity() -> None:
    subject = instrument(Venue.BINANCE)
    opened = apply_fill(
        AllocatorState(venue=Venue.BINANCE, inventory_complete=True),
        fill(subject, "1", "2", "100", "-0.2"),
    )
    flipped = apply_fill(opened.state, fill(subject, "2", "-3", "90", "-0.3", arming=False))
    assert flipped.closes[0].net_usd == F("-20.4")
    assert flipped.closes[0].fast_cash_usd == F("-20.2")
    assert flipped.closes[0].arming
    assert flipped.fast_costs == ()
    assert flipped.state.positions[0].signed_qty == -1
    assert flipped.state.positions[0].entry_price == 90
    assert flipped.state.positions[0].open_cost == F("-0.1")
    assert not flipped.state.positions[0].arming
    closed = apply_fill(flipped.state, fill(subject, "3", "1", "80", "-0.1"))
    assert closed.closes[0].net_usd == F("9.8")
    assert closed.closes[0].fast_cash_usd is None


def test_proven_usdc_session_rebases_entry_and_defers_daily_pnl_until_partial_exits() -> None:
    subject = instrument(Venue.BYBIT, "USDC")
    opened = apply_fill(
        AllocatorState(venue=Venue.BYBIT, inventory_complete=True),
        fill(subject, "1", "2", "100", "-0.2"),
    )
    row = {
        "id": "session",
        "symbol": subject.symbol,
        "currency": "USDC",
        "type": "SETTLEMENT",
        "category": "linear",
        "transactionTime": "2",
        "cashFlow": "20",
        "change": "19.6",
        "funding": "-0.4",
        "fee": "0",
        "size": "2",
    }
    settlement = normalize_bybit_settlement(
        row,
        instrument=subject,
        usd_price=F(1),
        position_qty=F(2),
        entry_price=F(110),
        basis_utc_ns=2_000_000,
    )
    session = apply_settlement(opened.state, settlement)
    assert session.closes == ()
    assert session.fast_costs[0].net_usd == F("19.6")
    assert session.state.positions[0].entry_price == 110
    assert session.state.positions[0].open_cost == F("19.4")
    first_fill = replace(fill(subject, "3", "-1", "115", "-0.1"), utc_ns=3_000_000)
    first = apply_fill(decode_state(encode_state(session.state)), first_fill)
    assert first.closes[0].net_usd == F("14.6")
    assert first.closes[0].fast_cash_usd == F("4.9")
    last = apply_fill(
        first.state, replace(fill(subject, "4", "-1", "105", "-0.1"), utc_ns=4_000_000)
    )
    assert last.closes[0].net_usd == F("4.6")
    assert last.closes[0].fast_cash_usd == F("-5.1")
    with pytest.raises(AllocationHold, match="RESET_BASIS"):
        normalize_bybit_settlement(
            row,
            instrument=subject,
            usd_price=F(1),
            position_qty=F(2),
            entry_price=F(110),
            basis_utc_ns=0,
        )
    with pytest.raises(AllocationHold, match="CASH_COMPONENTS"):
        normalize_bybit_settlement(
            {**row, "change": "20"},
            instrument=subject,
            usd_price=F(1),
            position_qty=F(2),
            entry_price=F(110),
            basis_utc_ns=2_000_000,
        )


@pytest.mark.parametrize(
    "fault", ["unknown", "mixed", "duplicate_conflict", "order", "position", "quantity"]
)
def test_unknown_foreign_mixed_or_conflicting_source_never_partially_updates_state(
    fault: str,
) -> None:
    subject = instrument(Venue.OKX)
    opened = apply_fill(
        AllocatorState(venue=Venue.OKX, inventory_complete=True),
        fill(subject, "2", "3", "100", "-1.2"),
    )
    state = opened.state
    candidate = fill(subject, "3", "-1", "90", "-0.3")
    if fault == "unknown":
        state = replace(state, inventory_complete=False)
    elif fault == "mixed":
        candidate = fill(subject, "3", "1", "100", "-0.1", arming=False)
    elif fault == "duplicate_conflict":
        candidate = replace(fill(subject, "2", "3", "100", "-1.2"), fee=F(-2))
    elif fault == "order":
        candidate = fill(subject, "1", "-1", "90", "-0.3")
    elif fault == "position":
        candidate = replace(candidate, position_before=F(4))
    else:
        candidate = replace(candidate, closed_qty=F(2))
    before = encode_state(state)
    with pytest.raises(AllocationHold):
        apply_fill(state, candidate)
    assert encode_state(state) == before


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT, Venue.OKX])
def test_native_fill_fields_keep_signed_fees_original_event_time_and_contract_units(
    venue: Venue,
) -> None:
    subject = instrument(venue)
    if venue is Venue.BINANCE:
        row: dict[str, object] = {
            "id": 71,
            "symbol": subject.symbol,
            "qty": "2",
            "price": "100",
            "commission": "0.2",
            "commissionAsset": "USDT",
            "realizedPnl": "0",
            "side": "BUY",
            "time": 1234,
        }
    elif venue is Venue.BYBIT:
        row = {
            "execId": "71",
            "symbol": subject.symbol,
            "execQty": "2",
            "execPrice": "100",
            "execFee": "0.2",
            "feeCurrency": "USDT",
            "side": "Buy",
            "execTime": "1234",
            "execType": "Trade",
            "closedSize": "0",
        }
    else:
        subject = replace(subject, quantity_multiplier=F("0.01"))
        row = {
            "tradeId": "71",
            "instId": subject.symbol,
            "fillSz": "200",
            "fillPx": "100",
            "fee": "-0.2",
            "feeCcy": "USDT",
            "fillPnl": "0",
            "side": "buy",
            "fillTime": "1234",
            "ts": "9999",
        }
    actual = normalize_fill(venue, row, instrument=subject, usd_price=F(1), arming=False)
    assert actual.signed_qty == 2
    assert actual.fee == F("-0.2")
    assert actual.utc_ns == 1_234_000_000
    assert actual.gross_realized_pnl == (None if venue is Venue.BYBIT else F(0))
    row["qty" if venue is Venue.BINANCE else "execQty" if venue is Venue.BYBIT else "fillSz"] = 0.1
    with pytest.raises(AllocationHold, match="FIELD_REQUIRED"):
        normalize_fill(venue, row, instrument=subject, usd_price=F(1), arming=False)


def test_kraken_requires_execution_position_and_funding_booking_joins() -> None:
    subject = instrument(Venue.KRAKEN, "USD")
    date = "2026-11-30T00:00:00.123456789Z"
    cash = {
        "id": 71,
        "date": date,
        "asset": "usd",
        "execution": "own-execution",
        "fee": "0.2",
        "realized_pnl": "0",
        "realized_funding": "0",
        "booking_uid": "booking",
        "old_balance": "100",
        "new_balance": "99.8",
    }
    position = {
        "asset": subject.symbol,
        "collateral": "usd",
        "execution": "own-execution",
        "date": date,
        "old_balance": "0",
        "new_balance": "2",
        "trade_price": "100",
        "booking_uid": "booking",
    }
    native = normalize_kraken_fill(
        cash,
        position,
        instrument=subject,
        usd_price=F(1),
        arming=True,
        client_id="PUBLIC-JOURNAL-JOINED",
    )
    assert native.signed_qty == 2
    assert native.fee == F("-0.2")
    assert native.position_before == 0
    assert native.utc_ns % 1_000_000_000 == 123456789
    funding = {
        **cash,
        "info": "funding rate change",
        "realized_funding": "-0.9",
        "new_balance": "99.1",
    }
    with pytest.raises(AllocationHold, match="POSITION_JOIN"):
        normalize_funding(Venue.KRAKEN, funding, instrument=subject, usd_price=F(1))
    joined = normalize_kraken_funding(funding, position, instrument=subject, usd_price=F(1))
    assert joined.amount == F("-0.9")
    with pytest.raises(AllocationHold, match="CASH_COMPONENTS"):
        normalize_kraken_funding(
            {**funding, "new_balance": "100"}, position, instrument=subject, usd_price=F(1)
        )
    with pytest.raises(AllocationHold, match="CASH_COMPONENTS"):
        normalize_kraken_fill(
            {**cash, "new_balance": "100"},
            position,
            instrument=subject,
            usd_price=F(1),
            arming=True,
            client_id="PUBLIC-JOURNAL-JOINED",
        )
    with pytest.raises(AllocationHold, match="EXECUTION_JOIN"):
        normalize_kraken_fill(
            cash,
            {**position, "execution": "foreign"},
            instrument=subject,
            usd_price=F(1),
            arming=True,
            client_id="PUBLIC-JOURNAL-JOINED",
        )


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT, Venue.OKX])
def test_only_actual_funding_rows_are_normalized(venue: Venue) -> None:
    subject = instrument(venue)
    if venue is Venue.BINANCE:
        row: dict[str, object] = {
            "tranId": 7,
            "time": 100,
            "symbol": subject.symbol,
            "asset": "USDT",
            "incomeType": "FUNDING_FEE",
            "income": "-0.9",
        }
    elif venue is Venue.BYBIT:
        row = {
            "id": "7",
            "transactionTime": "100",
            "symbol": subject.symbol,
            "currency": "USDT",
            "category": "linear",
            "type": "SETTLEMENT",
            "funding": "-0.9",
            "cashFlow": "0",
            "change": "-0.9",
            "fee": "0",
        }
    else:
        row = {
            "billId": "7",
            "ts": "100",
            "instId": subject.symbol,
            "ccy": "USDT",
            "subType": "173",
            "pnl": "-0.9",
        }
    actual = normalize_funding(venue, row, instrument=subject, usd_price=F(1))
    assert actual.amount == F("-0.9")
    assert actual.utc_ns == 100_000_000
    if venue is Venue.BYBIT:
        with pytest.raises(AllocationHold, match="CASH_COMPONENTS"):
            normalize_funding(venue, {**row, "change": "0"}, instrument=subject, usd_price=F(1))


def test_checkpoint_rejects_unknown_fields_and_noncanonical_ratio_without_losing_saved_state() -> (
    None
):
    subject = instrument(Venue.BINANCE)
    opened = apply_fill(
        AllocatorState(venue=Venue.BINANCE, inventory_complete=True),
        fill(subject, "1", "1", "100", "-0.1"),
    )
    original = encode_state(opened.state)
    assert decode_state(original) == opened.state
    with pytest.raises(AllocationHold, match="FIELDS_CHANGED"):
        decode_state({**original, "invented": True})
    bad = json.loads(json.dumps(original))
    bad["positions"][0]["signed_qty"] = [2, 2]
    with pytest.raises(AllocationHold, match="NOT_CANONICAL"):
        decode_state(bad)
    assert encode_state(opened.state) == original
