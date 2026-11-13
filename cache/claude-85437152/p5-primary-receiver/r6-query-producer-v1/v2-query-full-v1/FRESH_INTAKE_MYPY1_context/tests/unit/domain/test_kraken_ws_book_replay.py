"""KR5: recorded SOL prices/ids on a synthetic sample book, plus the real terminal gap.

The saved snapshot was already trimmed to 25 levels. It is NOT a full exchange-book replay;
the DTO below deliberately treats that subset as a synthetic whole book to exercise sequence
and level operations on recorded prices. Full captured-replay acceptance remains missing.
"""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from trader_domain.order_book import BookView, Level
from trader_domain.ws_book import (
    KrakenBookFrame,
    KrakenBookSync,
    KrakenFrameKind,
    Resync,
    ResyncReason,
)

FIXTURE = Path(__file__).resolve().parent / "data/ws_book/kraken/sol_sample.json"


def _levels(rows: list[dict[str, Any]]) -> tuple[Level, ...]:
    return tuple((Decimal(row["price"]), Decimal(row["qty"])) for row in rows)


def test_trimmed_capture_cannot_reconstruct_a_whole_book_and_refuses_an_unseen_delete() -> None:
    document = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(document["source_sha256"]) == 64
    frames = document["frames"]
    original_depths = frames[0]["_trimmed_to_25_levels_from"]
    assert all(depth > 25 for depth in original_depths)
    sync = KrakenBookSync("PF_SOLUSD")
    bids: dict[Decimal, Decimal] = {}
    asks: dict[Decimal, Decimal] = {}
    for good, raw in enumerate(frames):
        kind = KrakenFrameKind(raw["feed"])
        if kind is KrakenFrameKind.SNAPSHOT:
            left, right = _levels(raw["bids"]), _levels(raw["asks"])
            bids, asks = dict(left), dict(right)
        else:
            level = ((Decimal(raw["price"]), Decimal(raw["qty"])),)
            left, right = (level, ()) if raw["side"] == "buy" else ((), level)
        frame = KrakenBookFrame(raw["product_id"], kind, raw["seq"], raw["timestamp"], left, right)
        result = sync.apply(frame)
        if kind is KrakenFrameKind.DELTA:
            side = bids if raw["side"] == "buy" else asks
            price, quantity = Decimal(raw["price"]), Decimal(raw["qty"])
            if quantity == 0 and price not in side:
                assert price == Decimal("105.53")
                assert isinstance(result, Resync)
                assert result.reason is ResyncReason.UNKNOWN_LEVEL
                assert result.resubscribe
                assert sync.view() is None
                assert good > 0
                return
            if quantity == 0:
                del side[price]
            else:
                side[price] = quantity
        assert isinstance(result, BookView)
        assert result.bids == tuple(sorted(bids.items(), reverse=True))
        assert result.asks == tuple(sorted(asks.items()))
        assert result.complete_bid
        assert result.complete_ask
        assert result.last_update_id == frame.seq
        assert sync.last_confirmed_ms == frame.ts_ms
    raise AssertionError("the saved sample must expose its missing full-depth levels")


def test_actual_terminal_sequence_gap_is_refused_before_applying_its_level() -> None:
    frames = json.loads(FIXTURE.read_text(encoding="utf-8"))["frames"]
    previous, lost = frames[-2:]
    assert previous["seq"] == 9609421
    assert lost["seq"] == 9610355
    # Synthetic full book with a recorded prior id, not a recovered complete capture.
    sync = KrakenBookSync("PF_SOLUSD")
    installed = sync.apply(
        KrakenBookFrame(
            "PF_SOLUSD",
            KrakenFrameKind.SNAPSHOT,
            previous["seq"],
            previous["timestamp"],
            ((Decimal("105.01"), Decimal(1)),),
            ((Decimal("105.11"), Decimal(1)),),
        )
    )
    assert isinstance(installed, BookView)
    result = sync.apply(
        KrakenBookFrame(
            "PF_SOLUSD",
            KrakenFrameKind.DELTA,
            lost["seq"],
            lost["timestamp"],
            ((Decimal(lost["price"]), Decimal(lost["qty"])),),
            (),
        )
    )
    assert isinstance(result, Resync)
    assert result.reason is ResyncReason.SEQUENCE_GAP
    assert result.resubscribe
    assert sync.view() is None
    assert sync.last_confirmed_ms == previous["timestamp"]
