"""Original H6 source selection; no wallet, delist authority or settlement execution claim."""

from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Literal

import pytest

from tests.unit.lab import FAMILY, HASH_A, KEY, make_candle
from trader_domain.candles import CandleKind, Timeframe, bar_close_ms
from trader_domain.clock import NS_PER_MS
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.lab_vocab import LabLabel
from trader_domain.replay_events import BarClosed, CandleData
from trader_domain.venue_delivery import (
    DeliveryPriceSelection,
    DeliverySource,
    select_delivery_price,
)

D = Decimal
SETTLEMENT = 3_600_000_000_000


def _checkpoint() -> None:
    pass


def _source(
    *,
    basis: Literal["DELIVERY_DATE", "LAST_TRADED_BAR"] = "DELIVERY_DATE",
    available_ns: int = 3_540_000_000_000,
    epoch_end_ns: int = SETTLEMENT,
) -> DeliverySource:
    return DeliverySource(
        epoch=InstrumentEpoch(
            key=KEY,
            family=FAMILY,
            epoch_id="epoch-1",
            listed_from_ns=0,
            listed_to_ns=epoch_end_ns,
            contract_multiplier=D(1),
            source_ref="original epoch source",
            source_sha256=HASH_A,
        ),
        basis=basis,
        settlement_ns=SETTLEMENT,
        available_ns=available_ns,
        source_ref="original termination announcement",
        source_sha256=HASH_A,
        model_version="h6-delivery-original",
    )


def _bar(
    opening: int,
    *,
    kind: CandleKind = CandleKind.INDEX,
    close: str = "100",
    available_ns: int | None = None,
    timeframe: Timeframe = Timeframe.M1,
    volume: str = "1",
    trades: int = 1,
) -> BarClosed:
    closing = bar_close_ms(opening, timeframe)
    candle = replace(
        make_candle(),
        timeframe=timeframe,
        kind=kind,
        open_time_ms=opening,
        close_time_ms=closing,
        open=D(close),
        high=D(close),
        low=D(close),
        close=D(close),
        volume=D(volume),
        trades=trades,
    )
    return BarClosed(
        exchange_ns=closing * NS_PER_MS,
        available_ns=(closing + 1) * NS_PER_MS if available_ns is None else available_ns,
        key=KEY,
        family=FAMILY,
        epoch_id="epoch-1",
        source_ref="original closed-bar fixture",
        seq=opening,
        candle=CandleData.from_candle(candle),
    )


def _index() -> tuple[BarClosed, ...]:
    return tuple(_bar(1_800_000 + minute * 60_000) for minute in range(30))


def _select(
    source: DeliverySource | None,
    index: tuple[BarClosed, ...] = (),
    trade: tuple[BarClosed, ...] = (),
    *,
    now_ns: int = SETTLEMENT,
) -> DeliveryPriceSelection:
    return select_delivery_price(
        source,
        now_ns=now_ns,
        index_bars=index,
        trade_bars=trade,
        max_source_bars=128,
        checkpoint=_checkpoint,
    )


def test_delivery_uses_thirty_closed_index_prices_exactly_without_decimal_rounding() -> None:
    bars = (*_index()[:-1], _bar(3_540_000, close="101"))
    with localcontext() as context:
        context.prec = 2
        result = _select(_source(), bars)
    assert result.status == "SELECTED"
    assert result.price is not None
    assert result.price.fraction() == Fraction(3001, 30)
    assert result.observations == bars
    assert result.labels == (LabLabel.APPROX,)
    assert result.close_reason == "DELIVERY"
    assert result.price_available_ns == 3_600_000_000_000
    assert not result.missing


def test_input_order_and_identical_duplicate_do_not_change_the_original_thirty_minutes() -> None:
    bars = _index()
    original = _select(_source(), bars)
    replayed = _select(_source(), (*reversed(bars), bars[4]))
    assert replayed == original
    assert len(replayed.observations) == 30


def test_delivery_announced_before_economic_time_waits_without_consuming_prices() -> None:
    result = _select(_source(), _index(), now_ns=SETTLEMENT - 1)
    assert result.status == "NOT_DUE"
    assert result.price is None
    assert not result.observations
    assert result.missing == ("SETTLEMENT_NOT_DUE",)
    assert _select(_source(), _index()).status == "SELECTED"


def test_future_announcement_does_not_become_available_at_economic_time() -> None:
    source = _source(available_ns=SETTLEMENT + 1000)
    result = _select(source, _index())
    assert result.status == "UNKNOWN"
    assert result.price is None
    assert result.missing == ("TERMINATION_NOT_AVAILABLE",)
    actual = _select(source, _index(), now_ns=SETTLEMENT + 1000)
    assert actual.status == "SELECTED"
    assert actual.price_available_ns == SETTLEMENT + 1000


def test_future_index_observation_is_not_retimed_or_replaced_with_an_old_price() -> None:
    bars = (*_index()[:-1], _bar(3_540_000, available_ns=SETTLEMENT + 1234))
    pending = _select(_source(), bars)
    assert pending.status == "UNKNOWN"
    assert pending.price is None
    assert pending.missing == ("INDEX_30M_WINDOW_MISSING",)
    actual = _select(_source(), bars, now_ns=SETTLEMENT + 1234)
    assert actual.status == "SELECTED"
    assert actual.price_available_ns == SETTLEMENT + 1234
    assert actual.observations[-1].available_ns == SETTLEMENT + 1234


def test_known_delivery_date_can_follow_the_trading_epoch_end() -> None:
    result = _select(_source(epoch_end_ns=3_540_000_000_000), _index())
    assert result.status == "SELECTED"
    assert result.source is not None
    assert result.source.epoch.listed_to_ns == 3_540_000_000_000
    assert result.source.settlement_ns == 3_600_000_000_000


def test_index_gap_never_uses_the_last_trade_fallback_for_a_known_delivery() -> None:
    result = _select(_source(), _index()[:-1], (_bar(3_540_000, kind=CandleKind.TRADE),))
    assert result.status == "UNKNOWN"
    assert result.price is None
    assert result.missing == ("INDEX_30M_WINDOW_MISSING",)


def test_conflicting_same_minute_is_unknown_instead_of_a_second_candle_merge() -> None:
    result = _select(_source(), (*_index(), _bar(3_540_000, close="102")))
    assert result.status == "UNKNOWN"
    assert result.price is None
    assert result.missing == ("INDEX_30M_MINUTE_AMBIGUOUS",)


def test_foreign_epoch_is_unbound_but_unavailable_future_data_is_not_consumed() -> None:
    wrong = BarClosed.model_validate(
        {**_bar(3_540_000).model_dump(), "key": KEY, "epoch_id": "foreign-epoch"}
    )
    result = _select(_source(), (*_index()[:-1], wrong))
    assert result.missing == ("INDEX_30M_SCOPE_MISMATCH",)
    future = BarClosed.model_validate(
        {**wrong.model_dump(), "key": KEY, "available_ns": SETTLEMENT + 1}
    )
    assert _select(_source(), (*_index(), future)) == _select(_source(), _index())


def test_last_traded_fallback_uses_the_original_bar_interval_and_derived_epoch_end() -> None:
    original = _bar(3_300_000, kind=CandleKind.TRADE, timeframe=Timeframe.M5, close="99.125")
    result = _select(_source(basis="LAST_TRADED_BAR"), trade=(original,))
    assert result.status == "SELECTED"
    assert result.price is not None
    assert result.price.fraction() == Fraction(793, 8)
    assert result.observations == (original,)
    assert result.labels == (LabLabel.APPROX,)
    assert result.close_reason == "DELISTED_CLOSE"


def test_last_traded_eligibility_reuses_original_positive_volume_rule() -> None:
    original = _bar(3_540_000, kind=CandleKind.TRADE, trades=0)
    result = _select(_source(basis="LAST_TRADED_BAR"), trade=(original,))
    assert result.status == "SELECTED"
    assert result.observations == (original,)


@pytest.mark.parametrize(
    ("basis", "bar", "reason"),
    [
        ("DELIVERY_DATE", _bar(3_540_000, close="0"), "INDEX_30M_PRICE_UNAVAILABLE"),
        (
            "LAST_TRADED_BAR",
            _bar(3_540_000, kind=CandleKind.TRADE, close="0"),
            "LAST_TRADED_PRICE_UNAVAILABLE",
        ),
        (
            "LAST_TRADED_BAR",
            _bar(3_540_000, kind=CandleKind.TRADE, volume="0", trades=0),
            "LAST_TRADED_BAR_DEAD",
        ),
    ],
)
def test_missing_price_and_dead_bar_never_supply_a_settlement_price(
    basis: Literal["DELIVERY_DATE", "LAST_TRADED_BAR"], bar: BarClosed, reason: str
) -> None:
    result = _select(_source(basis=basis), (*_index()[:-1], bar), (bar,))
    assert result.status == "UNKNOWN"
    assert result.price is None
    assert result.missing == (reason,)


def test_last_trade_must_bind_the_original_derived_epoch_end_and_have_a_bar() -> None:
    unbound = _select(_source(basis="LAST_TRADED_BAR", epoch_end_ns=3_540_000_000_000))
    assert unbound.missing == ("LAST_TRADED_EPOCH_END_UNBOUND",)
    missing = _select(_source(basis="LAST_TRADED_BAR"))
    assert missing.price is None
    assert missing.missing == ("LAST_TRADED_BAR_MISSING",)
    unknown = _select(None, _index())
    assert unknown.price is None
    assert unknown.missing == ("TERMINATION_SOURCE_MISSING",)


def test_independent_source_allocation_and_checkpoint_precede_source_consumption() -> None:
    with pytest.raises(ValueError, match="admitted bar allocation"):
        select_delivery_price(
            _source(),
            now_ns=SETTLEMENT,
            index_bars=_index(),
            trade_bars=(),
            max_source_bars=29,
            checkpoint=_checkpoint,
        )

    def expired() -> None:
        raise TimeoutError("original caller deadline")

    with pytest.raises(TimeoutError, match="original caller deadline"):
        select_delivery_price(
            _source(),
            now_ns=SETTLEMENT,
            index_bars=_index(),
            trade_bars=(),
            max_source_bars=128,
            checkpoint=expired,
        )
