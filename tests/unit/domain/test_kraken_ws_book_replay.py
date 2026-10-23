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

FIXTURE = Path(__file__).resolve().parent / "data/ws_book/kraken_sol_sample.json"


def _levels(rows: list[dict[str, Any]]) -> tuple[Level, ...]:
    return tuple((Decimal(row["price"]), Decimal(row["qty"])) for row in rows)


def test_recorded_sol_sample_ids_levels_and_gap_on_an_explicit_synthetic_book() -> None:
    document = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(document["source_sha256"]) == 64
    frames = document["frames"]
    original_depths = frames[0]["_trimmed_to_25_levels_from"]
    assert all(depth > 25 for depth in original_depths)
    sync = KrakenBookSync("PF_SOLUSD")
    bids: dict[Decimal, Decimal] = {}
    asks: dict[Decimal, Decimal] = {}
    last_seq: int | None = None
    good, gaps = 0, 0
    for raw in frames:
        kind = KrakenFrameKind(raw["feed"])
        if kind is KrakenFrameKind.SNAPSHOT:
            left, right = _levels(raw["bids"]), _levels(raw["asks"])
            bids, asks = dict(left), dict(right)
        else:
            level = ((Decimal(raw["price"]), Decimal(raw["qty"])),)
            left, right = (level, ()) if raw["side"] == "buy" else ((), level)
        frame = KrakenBookFrame(raw["product_id"], kind, raw["seq"], raw["timestamp"], left, right)
        result = sync.apply(frame)
        if last_seq is not None and frame.seq != last_seq + 1:
            assert isinstance(result, Resync)
            assert result.reason is ResyncReason.SEQUENCE_GAP
            assert result.resubscribe
            assert sync.view() is None
            gaps += 1
            continue
        if kind is KrakenFrameKind.DELTA:
            side = bids if raw["side"] == "buy" else asks
            price, quantity = level[0]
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
        last_seq = frame.seq
        good += 1
    assert good == 40
    assert gaps == 1
    assert last_seq == 9609421
    assert sync.last_confirmed_ms == 1792123260961
