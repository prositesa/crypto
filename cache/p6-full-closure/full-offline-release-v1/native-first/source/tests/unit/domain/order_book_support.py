"""Shared helpers of the order book tests (Phase 3, task T4): captured cases and small builders.

The captured cases are public Binance Futures data trimmed to a few events around a snapshot
(tests/unit/domain/data, described in its README). They are stored as the exchange sent them: the
REST depth body (``lastUpdateId``, ``E``, ``T``, ``bids``, ``asks``) and the ``data`` object of each
``depthUpdate`` frame. This module turns them into the domain objects, and nothing else.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from trader_domain.order_book import (
    BookState,
    DepthDelta,
    DepthSnapshot,
    Level,
    LocalOrderBook,
)

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
README: Final = DATA_DIR / "README.md"

CASE_NAMES: Final = (
    "btcusdt_straddle",
    "btcusdt_261225_equal_end",
    "xauusdt_chain",
    "nvdausdt_equal_end",
    "naverusdt_single_id",
    "btcusd_perp_coinm",
    "lgelectronicsusdt_prev_id",
)

TEST_SYMBOL: Final = "TESTUSDT"
NEXT_SNAPSHOT_LIMIT: Final = 100
"""The later snapshot of a case is stored as the top 100 levels per side (a limit=100 snapshot)."""
DEFAULT_BUFFER: Final = 1000
DEFAULT_MIN_LEVELS: Final = 3


def parse_levels(raw: list[list[str]]) -> tuple[Level, ...]:
    """Wire levels (``[price, quantity]`` strings) as exact Decimal pairs."""
    return tuple((Decimal(price), Decimal(quantity)) for price, quantity in raw)


def delta_from_wire(data: dict[str, Any]) -> DepthDelta:
    """The ``data`` object of one depthUpdate frame as a ``DepthDelta``."""
    return DepthDelta(
        symbol=data["s"],
        first_id=data["U"],
        last_id=data["u"],
        prev_id=data["pu"],
        event_ms=data["E"],
        tx_ms=data["T"],
        bids=parse_levels(data["b"]),
        asks=parse_levels(data["a"]),
    )


def snapshot_from_wire(body: dict[str, Any], requested_limit: int | None) -> DepthSnapshot:
    """A REST depth body as a ``DepthSnapshot``."""
    return DepthSnapshot(
        last_update_id=body["lastUpdateId"],
        event_ms=body["E"],
        tx_ms=body["T"],
        bids=parse_levels(body["bids"]),
        asks=parse_levels(body["asks"]),
        requested_limit=requested_limit,
    )


@dataclass(frozen=True, slots=True)
class Case:
    """One captured sequence: a snapshot, the events around it and where the snapshot arrived."""

    name: str
    symbol: str
    stream: str
    requested_limit: int
    source: str
    raw_snapshot: dict[str, Any]
    raw_events: tuple[dict[str, Any], ...]
    snapshot: DepthSnapshot
    deltas: tuple[DepthDelta, ...]
    snapshot_after: int
    """How many events had arrived when the snapshot response did (they were buffered)."""
    next_snapshot: DepthSnapshot | None
    """A later snapshot (top 100 levels) that equals the book after ``deltas``, or None."""

    @property
    def snapshot_id(self) -> int:
        return self.snapshot.last_update_id


def load_case(name: str) -> Case:
    """Read ``data/ob_<name>.json``."""
    path = DATA_DIR / f"ob_{name}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    events = tuple(raw["events"])
    next_raw = raw.get("next_snapshot")
    return Case(
        name=raw["case"],
        symbol=raw["symbol"],
        stream=raw["stream"],
        requested_limit=raw["requested_limit"],
        source=raw["source"],
        raw_snapshot=raw["snapshot"],
        raw_events=events,
        snapshot=snapshot_from_wire(raw["snapshot"], raw["requested_limit"]),
        deltas=tuple(delta_from_wire(event) for event in events),
        snapshot_after=raw["snapshot_after_events"],
        next_snapshot=(
            None if next_raw is None else snapshot_from_wire(next_raw, NEXT_SNAPSHOT_LIMIT)
        ),
    )


def number(text: str | int) -> Decimal:
    """Short spelling of a Decimal in test tables."""
    return Decimal(text)


def make_delta(
    first_id: int,
    last_id: int,
    prev_id: int,
    bids: tuple[tuple[str, str], ...] = (),
    asks: tuple[tuple[str, str], ...] = (),
    symbol: str = TEST_SYMBOL,
) -> DepthDelta:
    """A depth event from short text levels."""
    return DepthDelta(
        symbol=symbol,
        first_id=first_id,
        last_id=last_id,
        prev_id=prev_id,
        event_ms=1_000,
        tx_ms=1_000,
        bids=tuple((Decimal(price), Decimal(quantity)) for price, quantity in bids),
        asks=tuple((Decimal(price), Decimal(quantity)) for price, quantity in asks),
    )


def make_snapshot(
    last_update_id: int,
    bids: tuple[tuple[str, str], ...],
    asks: tuple[tuple[str, str], ...],
    requested_limit: int | None = None,
) -> DepthSnapshot:
    """A snapshot from short text levels (bids best first, asks best first)."""
    return DepthSnapshot(
        last_update_id=last_update_id,
        event_ms=1_000,
        tx_ms=1_000,
        bids=tuple((Decimal(price), Decimal(quantity)) for price, quantity in bids),
        asks=tuple((Decimal(price), Decimal(quantity)) for price, quantity in asks),
        requested_limit=requested_limit,
    )


# A small book that most unit tests start from: bids 100, 99, 98, 97 and asks 101, 102, 103, 104.
BASE_BIDS: Final = (("100", "5"), ("99", "4"), ("98", "3"), ("97", "2"))
BASE_ASKS: Final = (("101", "5"), ("102", "4"), ("103", "3"), ("104", "2"))


def base_snapshot(last_update_id: int = 100, requested_limit: int | None = None) -> DepthSnapshot:
    """The small book at ``last_update_id``."""
    return make_snapshot(last_update_id, BASE_BIDS, BASE_ASKS, requested_limit)


def new_book(
    max_buffer_events: int = DEFAULT_BUFFER, min_levels: int = DEFAULT_MIN_LEVELS
) -> LocalOrderBook:
    """An EMPTY book for ``TESTUSDT``."""
    return LocalOrderBook(TEST_SYMBOL, max_buffer_events, min_levels)


def seeded_book(last_update_id: int = 100, requested_limit: int | None = None) -> LocalOrderBook:
    """A SEEDED book holding the small book at ``last_update_id``."""
    book = new_book()
    book.load_snapshot(base_snapshot(last_update_id, requested_limit))
    return book


def state_of(book: LocalOrderBook) -> BookState:
    """The state, read through a call so that a type checker does not narrow it after an assert."""
    return book.state


def known_levels(book: LocalOrderBook) -> tuple[dict[Decimal, Decimal], dict[Decimal, Decimal]]:
    """Every level the book holds, whatever its state (bids, asks), for exact comparisons."""
    return dict(book._bids.quantities), dict(book._asks.quantities)
