"""Shared helpers of the venue book tests (multi-venue task MV6): captures, builders and an oracle.

The captures are public Bybit and OKX WebSocket frames (tests/unit/domain/data/ws_book, described
in its README), stored as the venues sent them. This module turns one wire frame into the frame type
of ``trader_domain.ws_book`` the way the venue stream codecs will (tasks MV7 and MV8), builds
synthetic frames for the rules the captures do not show, and keeps a deliberately naive dictionary
book (``OracleBook``) that judges the sync against something other than the code under test.
"""

import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from trader_domain.order_book import BookView, Level
from trader_domain.ws_book import (
    BybitBookFrame,
    BybitFrameKind,
    OkxBookAction,
    OkxBookChannel,
    OkxBookFrame,
)

DATA_DIR: Final = Path(__file__).resolve().parent / "data" / "ws_book"
README: Final = DATA_DIR / "README.md"
CAPTURE_FILES: Final = (
    "bybit_orderbook50_btcusdt.json",
    "bybit_orderbook1_btcusdt.json",
    "okx_books_btc.json",
    "okx_books5_btc.json",
    "okx_bbo_tbt_btc.json",
)

TEST_SYMBOL: Final = "TESTUSDT"
TEST_INST_ID: Final = "TEST-USDT-SWAP"


@dataclass(frozen=True)
class Capture:
    """One capture file: its header and the venue frames (``msg``) in arrival order."""

    header: dict[str, Any]
    frames: tuple[dict[str, Any], ...]


def load_capture(name: str) -> Capture:
    """A capture file of DATA_DIR."""
    raw = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    frames = tuple(entry["msg"] for entry in raw["frames"] if entry.get("dir") != "out")
    return Capture(header=raw["header"], frames=frames)


def wire_levels(raw: list[list[str]]) -> tuple[Level, ...]:
    """Wire levels (Bybit ``[price, size]``, OKX ``[price, size, "0", count]``) as Decimal pairs."""
    return tuple((Decimal(row[0]), Decimal(row[1])) for row in raw)


def bybit_frame(message: dict[str, Any]) -> BybitBookFrame:
    """One Bybit ``orderbook.{depth}.{symbol}`` message as a ``BybitBookFrame``."""
    kind, depth, symbol = message["topic"].split(".")
    assert kind == "orderbook"
    data = message["data"]
    assert data["s"] == symbol
    return BybitBookFrame(
        symbol=symbol,
        depth=int(depth),
        kind=BybitFrameKind(message["type"]),
        update_id=data["u"],
        ts_ms=message["ts"],
        bids=wire_levels(data["b"]),
        asks=wire_levels(data["a"]),
    )


def okx_frame(message: dict[str, Any]) -> OkxBookFrame:
    """One OKX order book push as an ``OkxBookFrame`` (``checksum`` is dropped: it is not used)."""
    (data,) = message["data"]
    action = message.get("action")
    return OkxBookFrame(
        channel=OkxBookChannel(message["arg"]["channel"]),
        inst_id=message["arg"]["instId"],
        action=None if action is None else OkxBookAction(action),
        seq_id=data["seqId"],
        prev_seq_id=data.get("prevSeqId"),
        ts_ms=int(data["ts"]),
        bids=wire_levels(data["bids"]),
        asks=wire_levels(data["asks"]),
    )


# --- synthetic frames ------------------------------------------------------------------------


def levels(*pairs: tuple[str, str]) -> tuple[Level, ...]:
    """``("100.5", "2")`` pairs as Decimal levels, in the order given."""
    return tuple((Decimal(price), Decimal(quantity)) for price, quantity in pairs)


BIDS: Final = levels(("100", "1"), ("99", "2"), ("98", "3"))
ASKS: Final = levels(("101", "1"), ("102", "2"), ("103", "3"))


def bybit_snapshot(
    update_id: int,
    bids: tuple[Level, ...] = BIDS,
    asks: tuple[Level, ...] = ASKS,
    *,
    depth: int = 50,
    ts_ms: int = 1_000,
    symbol: str = TEST_SYMBOL,
) -> BybitBookFrame:
    return BybitBookFrame(symbol, depth, BybitFrameKind.SNAPSHOT, update_id, ts_ms, bids, asks)


def bybit_delta(
    update_id: int,
    bids: tuple[Level, ...] = (),
    asks: tuple[Level, ...] = (),
    *,
    depth: int = 50,
    ts_ms: int = 1_000,
    symbol: str = TEST_SYMBOL,
) -> BybitBookFrame:
    return BybitBookFrame(symbol, depth, BybitFrameKind.DELTA, update_id, ts_ms, bids, asks)


def okx_snapshot(
    seq_id: int,
    bids: tuple[Level, ...] = BIDS,
    asks: tuple[Level, ...] = ASKS,
    *,
    ts_ms: int = 1_000,
    inst_id: str = TEST_INST_ID,
) -> OkxBookFrame:
    return OkxBookFrame(
        OkxBookChannel.BOOKS, inst_id, OkxBookAction.SNAPSHOT, seq_id, -1, ts_ms, bids, asks
    )


def okx_update(
    prev_seq_id: int,
    seq_id: int,
    bids: tuple[Level, ...] = (),
    asks: tuple[Level, ...] = (),
    *,
    ts_ms: int = 1_000,
    inst_id: str = TEST_INST_ID,
) -> OkxBookFrame:
    return OkxBookFrame(
        OkxBookChannel.BOOKS, inst_id, OkxBookAction.UPDATE, seq_id, prev_seq_id, ts_ms, bids, asks
    )


def okx_push(
    channel: OkxBookChannel,
    seq_id: int,
    bids: tuple[Level, ...],
    asks: tuple[Level, ...],
    *,
    ts_ms: int = 1_000,
    inst_id: str = TEST_INST_ID,
) -> OkxBookFrame:
    """A push of a snapshot channel (``books5``, ``bbo-tbt``): no action, no prevSeqId."""
    return OkxBookFrame(channel, inst_id, None, seq_id, None, ts_ms, bids, asks)


# --- the oracle ------------------------------------------------------------------------------


@dataclass
class OracleBook:
    """A plain dictionary book: a snapshot replaces it, a level with quantity 0 is removed."""

    bids: dict[Decimal, Decimal] = field(default_factory=dict)
    asks: dict[Decimal, Decimal] = field(default_factory=dict)

    def replace(self, bids: tuple[Level, ...], asks: tuple[Level, ...]) -> None:
        self.bids = dict(bids)
        self.asks = dict(asks)

    def change(self, bids: tuple[Level, ...], asks: tuple[Level, ...]) -> None:
        for side, rows in ((self.bids, bids), (self.asks, asks)):
            for price, quantity in rows:
                if quantity == 0:
                    side.pop(price, None)
                else:
                    side[price] = quantity

    def sides(self) -> tuple[list[Level], list[Level]]:
        """Bids best first (descending), asks best first (ascending)."""
        return (
            sorted(self.bids.items(), reverse=True),
            sorted(self.asks.items()),
        )


def view_sides(view: BookView) -> tuple[list[Level], list[Level]]:
    """The two sides of a view as lists, for comparison with ``OracleBook.sides``."""
    return list(view.bids), list(view.asks)
