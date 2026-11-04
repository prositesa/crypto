"""KR5: generated per-level deltas reproduce an independent dictionary book exactly."""

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from trader_domain.order_book import BookView
from trader_domain.ws_book import KrakenBookFrame, KrakenBookSync, KrakenFrameKind


@given(st.lists(st.tuples(st.booleans(), st.integers(10, 90), st.integers(0, 9)), max_size=100))
def test_contiguous_deltas_match_plain_dict_after_every_update(
    operations: list[tuple[bool, int, int]],
) -> None:
    bids, asks = {Decimal(100): Decimal(1)}, {Decimal(101): Decimal(1)}
    sync = KrakenBookSync("PF_XBTUSD")
    view = sync.apply(
        KrakenBookFrame(
            "PF_XBTUSD",
            KrakenFrameKind.SNAPSHOT,
            10,
            1000,
            tuple(bids.items()),
            tuple(asks.items()),
        )
    )
    assert isinstance(view, BookView)
    for seq, (buy, offset, raw_quantity) in enumerate(operations, start=11):
        price = Decimal(offset if buy else 200 - offset)
        side = bids if buy else asks
        quantity = Decimal(raw_quantity if raw_quantity or price in side else 1)
        if quantity == 0:
            del side[price]
        else:
            side[price] = quantity
        level = ((price, quantity),)
        view = sync.apply(
            KrakenBookFrame(
                "PF_XBTUSD",
                KrakenFrameKind.DELTA,
                seq,
                1000 + seq,
                level if buy else (),
                () if buy else level,
            )
        )
        assert isinstance(view, BookView)
        assert view.bids == tuple(sorted(bids.items(), reverse=True))
        assert view.asks == tuple(sorted(asks.items()))
        assert view.last_update_id == seq
        assert view.complete_bid
        assert view.complete_ask
        assert sync.last_confirmed_ms == 1000 + seq
