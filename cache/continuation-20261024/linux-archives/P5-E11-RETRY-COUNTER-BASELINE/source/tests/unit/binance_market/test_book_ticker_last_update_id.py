"""``BookTicker.last_update_id`` (Phase 3, task T8): the Phase 2 model learns the stream's counter.

The REST ``bookTicker`` row of both hosts carries ``lastUpdateId``, the same counter as the ``u`` of
the ``bookTicker`` stream (plan decision D12). The Phase 2 parser keeps it when it is there and
leaves it None when it is not, so every Phase 2 caller and test works as before.
"""

import asyncio

import pytest
from pydantic import ValidationError

from tests.unit.binance_market.rest_support import decoded, raw_body, scripted_market
from tests.unit.binance_read import fixtures
from tests.unit.binance_read.scripted import response
from trader.adapters.binance.parse_market import parse_book_tickers
from trader_domain.exchange_models import BookTicker

AS_OF = 1_791_619_800_000_000_000


@pytest.mark.parametrize("name", ["book_tickers_fapi.json", "book_tickers_dapi.json"])
def test_the_update_id_of_each_captured_row_is_kept(name: str) -> None:
    rows = decoded(name)
    parsed = parse_book_tickers(rows, AS_OF)
    assert parsed.skipped == ()
    assert [row.last_update_id for row in parsed.book.rows] == [row["lastUpdateId"] for row in rows]
    assert all(isinstance(row.last_update_id, int) for row in parsed.book.rows)


def test_a_row_without_the_update_id_has_none() -> None:
    parsed = parse_book_tickers(fixtures.book_ticker_body("ABCUSDT", "XYZUSDT"), AS_OF)
    assert [row.last_update_id for row in parsed.book.rows] == [None, None]


@pytest.mark.parametrize("value", ["11781065283009", True, -1, 1.5, [1], {"a": 1}])
def test_a_row_with_a_bad_update_id_is_left_out_like_any_malformed_row(value: object) -> None:
    rows = decoded("book_tickers_fapi.json")
    rows[0]["lastUpdateId"] = value
    parsed = parse_book_tickers(rows, AS_OF)
    assert len(parsed.book.rows) == len(rows) - 1
    assert len(parsed.skipped) == 1


def test_the_model_default_is_none_and_the_field_is_a_strict_non_negative_integer() -> None:
    row = fixtures.book_ticker_row("ABCUSDT")
    assert (
        BookTicker.model_validate(
            {
                "symbol": row["symbol"],
                "bid_price": row["bidPrice"],
                "bid_quantity": row["bidQty"],
                "ask_price": row["askPrice"],
                "ask_quantity": row["askQty"],
                "time_ms": row["time"],
            }
        ).last_update_id
        is None
    )
    for bad in (-1, True, "5", 1.5):
        with pytest.raises(ValidationError):
            BookTicker.model_validate(
                {
                    "symbol": "ABCUSDT",
                    "bid_price": "1",
                    "bid_quantity": "1",
                    "ask_price": "2",
                    "ask_quantity": "1",
                    "time_ms": 1,
                    "last_update_id": bad,
                }
            )


def test_the_adapter_hands_the_update_id_to_its_caller() -> None:
    rig = scripted_market()
    rig.scripted.on("/fapi/v1/ticker/bookTicker", response(raw_body("book_tickers_fapi.json")))
    book = asyncio.run(rig.adapter.book_tickers())
    assert book.rows[0].last_update_id == decoded("book_tickers_fapi.json")[0]["lastUpdateId"]
