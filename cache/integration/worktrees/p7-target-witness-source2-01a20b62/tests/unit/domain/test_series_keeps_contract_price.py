"""SERIES-KEEPS-EQUAL-CONTRACT-PRICE-20261122: a series pass keeps the installed raw1m price.

Measured DIAG-PATHNEXT-d35bfb51-B: the candle store's series pass rebuilt the 1m row with a
provenance-free copy of the held price, so the issued price the store records was no longer
the row's object and the first PAPER observation refused it. These controls run the original
``_copy_series_pass`` on concrete rows and compare the actual installed object.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import BarLookup, SeriesFacts
from trader_domain.market_source import (
    _SERIES_FIELDS,
    OwnedContractPrice,
    OwnedSeries,
    _copy_series_pass,
    _series_with_contract_price,
    _SeriesPassUpdate,
)
from trader_domain.venues import InstrumentKey

_KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
_OPEN = 1_795_215_360_000


def _price(event_ms: int = _OPEN + 2_465, text: str = "100.10") -> OwnedContractPrice:
    return OwnedContractPrice(
        key=_KEY,
        price=Decimal(text),
        event_ms=event_ms,
        received_mono_ns=5_000,
        received_utc_ns=event_ms * 1_000_000,
        open_time_ms=_OPEN,
        closed=False,
    )


def _installed(price: OwnedContractPrice) -> OwnedSeries:
    facts = SeriesFacts(
        timeframe=Timeframe.M1,
        latest_closed_open_ms=None,
        lookup=BarLookup.NOT_ASKED,
        hole_since_mono_ns=None,
        rest_mismatch=False,
    )
    empty = _SeriesPassUpdate(
        key=_KEY,
        timeframe=Timeframe.M1,
        closed=(),
        count=0,
        first_open_ms=None,
        last_open_ms=None,
        gaps=(),
        incomplete=False,
        facts=facts,
        original_observed_mono_ns=None,
        contract_price=None,
    )
    base = _copy_series_pass({}, empty).value
    assert type(base) is OwnedSeries
    attached = replace(price, connection="fstream/market", generation=1, frame_sequence=7)
    return _series_with_contract_price(base, attached)


def _pass(row: OwnedSeries, price: OwnedContractPrice | None) -> OwnedContractPrice | None:
    values = {name: getattr(row, name) for name in _SERIES_FIELDS}
    values["contract_price"] = price
    update = _copy_series_pass({(_KEY, Timeframe.M1): row}, _SeriesPassUpdate(**values))
    assert type(update.value) is OwnedSeries
    return update.value.contract_price


def test_an_equal_held_price_keeps_the_installed_object_with_its_provenance() -> None:
    row = _installed(_price())
    held = row.contract_price
    assert held is not None
    assert held.connection == "fstream/market"
    assert _pass(row, _price()) is held


def test_a_different_price_or_reception_is_a_new_checked_copy() -> None:
    row = _installed(_price())
    held = row.contract_price
    moved = _pass(row, _price(event_ms=_OPEN + 3_000))
    assert moved is not held
    assert moved == _price(event_ms=_OPEN + 3_000)
    assert moved is not None
    assert moved.connection is None
    repriced = _pass(row, _price(text="100.11"))
    assert repriced is not held
    assert repriced == _price(text="100.11")


def test_same_value_other_decimal_text_or_other_provenance_is_not_kept() -> None:
    row = _installed(_price())
    held = row.contract_price
    assert _pass(row, _price(text="100.100")) is not held
    other = replace(_price(), connection="fstream/other", generation=1, frame_sequence=7)
    assert _pass(row, other) is not held


def test_no_held_price_clears_the_row() -> None:
    row = _installed(_price())
    assert _pass(row, None) is None
